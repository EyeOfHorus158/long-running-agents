"""Sub-agent results (their `response_format`) and the paused-or-not state of a task's thread."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from src.models.common import StrictModel


class CallSummary(StrictModel):
    """What `voice_caller` returns to the case agent after one call."""

    reached: bool
    request_received: bool | None
    status: Literal["in_progress", "records_sent", "needs_payment", "rejected", "no_record", "unknown"]
    quoted_date: date | None
    fee_amount: Decimal | None
    issues: list[str]
    contact_name: str | None
    notes: str


class PortalResult(StrictModel):
    """What `portal_submit` and `portal_check` return to the case agent."""

    goal: Literal["check_status", "submit_request"]
    succeeded: bool
    request_status: Literal["not_found", "received", "in_progress", "fee_due", "ready", "rejected"] | None
    confirmation_number: str | None
    issues: list[str]
    notes: str


@dataclass(frozen=True, slots=True)
class RunState:
    """A thread's state as read by `agents.case_agent.run_state` from the checkpointer.

    `pinned_skills` names the skills already pinned on the thread, so a wake pins the playbook
    skill only when it is absent (Spike 0 e).
    """

    kind: Literal["fresh", "paused", "midstep"]
    interrupt_id: str | None
    interrupt_value: dict[str, Any] | None
    pinned_skills: frozenset[str] = frozenset()
