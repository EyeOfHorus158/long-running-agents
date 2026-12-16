"""Scenario models, the loader for `seed/scenarios.yaml`, and seeding the stub CMS for a run.

A scenario names a firm, client and provider, the CMS task staff create, reactive rules for staff,
the CMS and the provider, and an expect block that `scripts/demo.py` checks (SPEC section 18).
"""

import asyncio
import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

import yaml

from integrations.cms import StubCms
from integrations.cms_routes import put_record
from src.models.common import StrictModel

logger = logging.getLogger(__name__)

Trigger = Literal["approval", "question", "request", "follow_up", "call", "portal_submit", "portal_check", "payment"]


class CmsTaskSpec(StrictModel):
    """The CMS task staff create at the start of a run."""

    type: str
    title: str
    inputs: dict[str, Any]


class StaffRule(StrictModel):
    """A scripted staff reply to the nth pause post of a kind."""

    on: Trigger
    nth: int = 1
    after: str = "0h"
    reply: str


class CmsRule(StrictModel):
    """A scripted CMS edit, fired on the nth occurrence of a trigger."""

    on: Trigger
    nth: int = 1
    do: Literal["patch_task", "patch_matter", "close_task"]
    set: dict[str, Any] = {}


class ProviderRule(StrictModel):
    """A scripted provider reaction: a message, a call answer, a portal state or a payment receipt."""

    on: Trigger
    nth: int = 1
    after: str = "0h"
    do: Literal["email", "fax", "none"] | None = None
    subject: str | None = None
    body: str | None = None
    attach: list[str] = []
    duplicate: bool = False
    answer: dict[str, Any] | None = None


class ExpectBlock(StrictModel):
    """Hard checks fail the run; soft checks print WARN. Interpreted by `scripts/demo.py`."""

    hard: dict[str, Any]
    soft: dict[str, Any] = {}


class Scenario(StrictModel):
    """One scripted run."""

    title: str
    firm: str
    client: str
    provider: str
    cms_task: CmsTaskSpec
    restart_at: list[str] = []
    firm_overrides: dict[str, Any] = {}
    staff: list[StaffRule] = []
    cms_rules: list[CmsRule] = []
    provider_rules: list[ProviderRule] = []
    expect: ExpectBlock


def load_scenarios(path: Path) -> dict[str, Scenario]:
    """Read and validate every scenario.

    Args:
        path: normally `seed/scenarios.yaml`.

    Returns:
        dict[str, Scenario]: scenarios by id.
    """
    ...


async def seed_cms(adapters: Mapping[str, object], clients_path: Path, documents_dir: Path) -> int:
    """Load every firm's contacts, matters and release PDFs into its stub CMS, in that CMS's shape.

    Idempotent: an unchanged record keeps its version. Firms whose CMS is not a stub are skipped,
    and a release PDF that does not exist yet is skipped (fixtures come from `make_fixtures.py`).

    Args:
        adapters: the CMS adapter of each firm, from the integrations bundle.
        clients_path: normally `seed/clients.yaml`.
        documents_dir: where the release PDFs live, normally `seed/documents/`.

    Returns:
        int: the number of clients loaded.
    """
    entries = await asyncio.to_thread(_load_clients, clients_path, documents_dir)
    loaded = 0
    for firm_id, contact, matter, release_pdf in entries:
        cms = adapters.get(firm_id)
        if not isinstance(cms, StubCms):
            continue
        await put_record(cms, "contact", contact)
        await put_record(cms, "matter", {**matter, "cms_client_id": contact["cms_client_id"]})
        if release_pdf is not None:
            await _put_document(cms, matter["hipaa_release"]["doc_ref"], release_pdf)
        loaded += 1
    return loaded


def _load_clients(
    clients_path: Path, documents_dir: Path
) -> list[tuple[str, dict[str, Any], dict[str, Any], bytes | None]]:
    raw = json.loads(json.dumps(yaml.safe_load(clients_path.read_text(encoding="utf-8")), default=str))
    entries = []
    for firm_id, clients in raw["firms"].items():
        for entry in clients.values():
            release = entry["matter"].get("hipaa_release")
            pdf = documents_dir / release["doc_ref"] if release else None
            entries.append(
                (firm_id, entry["contact"], entry["matter"], pdf.read_bytes() if pdf and pdf.exists() else None)
            )
    return entries


async def _put_document(cms: StubCms, doc_ref: str, content: bytes) -> None:
    """Store a document the CMS holds, such as a release PDF."""
    await cms.store.execute(
        "INSERT OR REPLACE INTO cms_documents (firm_id, doc_ref, content) VALUES (?, ?, ?)",
        (cms.firm_id, doc_ref, content),
    )
