"""Generic playbook shapes: the config every `playbook.yaml` validates against, and the case facts
a playbook renders (SPEC section 7.5). Use-case models live in each playbook module.
"""

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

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

    first_follow_up_business_days: Annotated[int, Field(ge=1)]
    follow_up_interval_business_days: Annotated[int, Field(ge=1)]
    min_wait_hours: Annotated[float, Field(ge=0)]
    max_days: Annotated[int, Field(ge=1)] | None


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

    @model_validator(mode="after")
    def _priors_declared(self) -> Self:
        undeclared = {k.requires_prior for k in self.message_kinds.values() if k.requires_prior} - set(
            self.message_kinds
        )
        if undeclared:
            raise ValueError(f"requires_prior names undeclared kinds: {sorted(undeclared)}")
        return self

    @property
    def approval_keys(self) -> set[str]:
        """The approval keys this playbook declares, `"<to>.<kind>"` for each message kind."""
        return {f"{kind.to}.{name}" for name, kind in self.message_kinds.items()}


@dataclass(frozen=True, slots=True)
class CaseFacts:
    """What a playbook reads to render its CASE block and find missing prerequisites.

    `today` is the platform clock's date, used to judge whether the release is valid.
    """

    client: ClientRecord
    case: Case
    provider: Provider | None
    task: Task
    inputs: BaseModel
    today: date
