"""Generic playbook shapes: the config every `playbook.yaml` validates against, and the case facts
a playbook renders (SPEC section 7.5). Use-case models live in each playbook module.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from src.models.cases import Case, ClientRecord
from src.models.common import StrictModel
from src.models.providers import Provider
from src.models.tasks import Task


class MessageKind(StrictModel):
    """One outbound message kind: who receives it and what is attached (A13)."""

    to: Literal["provider", "client"]
    attach: Literal["none", "release_or_required_form", "provider_form"]
    requires_prior: str | None = None


class Cadence(StrictModel):
    """Timing defaults; a firm's `CadenceOverrides` replace them key by key."""

    first_follow_up_business_days: int
    follow_up_interval_business_days: int
    min_wait_hours: float
    max_days: int | None


class PlaybookConfig(StrictModel):
    """The validated content of `skills/playbooks/<skill>/playbook.yaml`."""

    id: str
    version: int
    skill: str
    counterparty: Literal["provider", "client", "none"]
    message_kinds: dict[str, MessageKind]
    required_case_fields: list[str]
    allowed_tools: list[str]
    allowed_subagents: list[str]
    cadence: Cadence

    @property
    def approval_keys(self) -> set[str]:
        """The approval keys this playbook declares, `"<to>.<kind>"` for each message kind."""
        ...


@dataclass(frozen=True, slots=True)
class CaseFacts:
    """What a playbook reads to render its CASE block and find missing prerequisites."""

    client: ClientRecord
    case: Case
    provider: Provider | None
    task: Task
    inputs: BaseModel
