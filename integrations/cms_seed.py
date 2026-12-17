"""Seeding the stub CMS from `seed/clients.yaml`: contacts, matters and the release PDFs they refer to.

The platform never reads this seed: it learns clients through intake and sync, the way it would from a
real CMS. `put_document` is also how the stub world stores a release staff attach to a matter mid-run.
"""

import asyncio
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from integrations.cms import StubCms
from integrations.cms_routes import put_record
from integrations.store import StubStore


def load_client(clients_path: Path, firm_id: str, client_key: str) -> dict[str, Any]:
    """Return one client's seed entry (`contact` and `matter`, JSON values).

    Raises:
        KeyError: naming the firm and client key when the entry does not exist.
    """
    raw = json.loads(json.dumps(yaml.safe_load(clients_path.read_text(encoding="utf-8")), default=str))
    try:
        entry: dict[str, Any] = raw["firms"][firm_id][client_key]
    except KeyError:
        raise KeyError(f"{clients_path} has no client {client_key} under firm {firm_id}") from None
    return entry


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
            await put_document(cms.store, firm_id, matter["hipaa_release"]["doc_ref"], release_pdf)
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


async def put_document(store: StubStore, firm_id: str, doc_ref: str, content: bytes) -> None:
    """Store a document a firm's CMS holds, such as a release PDF staff attach to a matter.

    Args:
        store: the stub store.
        firm_id: the firm whose CMS holds it.
        doc_ref: the name the matter refers to it by.
        content: the file bytes.
    """
    await store.execute(
        "INSERT OR REPLACE INTO cms_documents (firm_id, doc_ref, content) VALUES (?, ?, ?)",
        (firm_id, doc_ref, content),
    )
