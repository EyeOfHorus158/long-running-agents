"""Scenario models, the loader for `seed/scenarios.yaml`, and seeding the stub CMS for a run.

A scenario names a firm, client and provider, the CMS task staff create, reactive rules for staff,
the CMS and the provider, and an expect block that `scripts/demo.py` checks (SPEC section 18).
"""

from pathlib import Path
from typing import Any, Literal

from integrations.store import StubStore
from src.models.common import StrictModel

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


async def seed_cms(store: StubStore, clients_path: Path, documents_dir: Path) -> None:
    """Load every firm's contacts, matters and release PDFs into the stub CMS.

    Args:
        store: the stub store.
        clients_path: normally `seed/clients.yaml`.
        documents_dir: where the release PDFs live, normally `seed/documents/`.
    """
    ...
