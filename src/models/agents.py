"""Sub-agent results (their `response_format`) and the paused-or-not state of a task's thread."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from src.models.common import StrictModel


class CallSummary(StrictModel):
    """What one call to the provider's records office established. Null or empty wherever the call did not say."""

    reached: bool = Field(description="True when a person answered.")
    request_received: bool | None = Field(
        description="Whether they confirmed having the records request; null when not discussed or unknown."
    )
    status: Literal["in_progress", "records_sent", "needs_payment", "rejected", "no_record", "unknown"] = Field(
        description="Where the request stands; no_record means they hold no records for this patient; unknown "
        "when nobody answered or they would not say."
    )
    quoted_date: date | None = Field(
        description="The date they said the records will go out, only if they named one; never an estimate."
    )
    fee_amount: Decimal | None = Field(description="A fee they named, in dollars; null when none was mentioned.")
    issues: list[str] = Field(
        description="Anything partial, refused or not done, such as an unanswered question or a form they require."
    )
    contact_name: str | None = Field(description="The name of the person you spoke to, if they gave it.")
    notes: str = Field(description="One or two sentences on anything else that matters for the next step.")


class PortalResult(StrictModel):
    """What one session on a provider's records portal established."""

    goal: Literal["check_status", "submit_request"] = Field(description="The job you were given.")
    succeeded: bool = Field(description="True when the job was done on the portal.")
    request_status: Literal["not_found", "received", "in_progress", "fee_due", "ready", "rejected"] | None = Field(
        description="The status the portal shows for the request; null when it shows none."
    )
    confirmation_number: str | None = Field(description="The confirmation number the portal gave, if any.")
    issues: list[str] = Field(description="Anything partial or not done, such as a page that did not match.")
    notes: str = Field(description="One or two sentences on anything else that matters for the next step.")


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
