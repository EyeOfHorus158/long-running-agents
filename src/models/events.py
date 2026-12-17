"""The event log: the worker's queue, the audit trail and the UI timeline in one table.

The list of event types is closed (decision 43). Payloads are stored as JSON. The typed payloads
below are the ones code reads back; the rest are plain dicts.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from src.models.common import StrictModel


class EventType(StrEnum):
    """Every event type: five inbound, six outbound, seven internal."""

    TASK_CREATED = "task_created"
    CMS_CHANGED = "cms_changed"
    THREAD_REPLY = "thread_reply"
    MESSAGE_RECEIVED = "message_received"
    DOCUMENT_RECEIVED = "document_received"
    MESSAGE_SENT = "message_sent"
    THREAD_POSTED = "thread_posted"
    PAYMENT_MADE = "payment_made"
    DOCUMENT_UPLOADED = "document_uploaded"
    CALL_PLACED = "call_placed"
    PORTAL_RUN = "portal_run"
    WAKE_STARTED = "wake_started"
    WAKE_FINISHED = "wake_finished"
    WAKE_FAILED = "wake_failed"
    TIMER_SET = "timer_set"
    DOCUMENT_CHECKED = "document_checked"
    REPLY_CLASSIFIED = "reply_classified"
    PROVIDER_UPDATED = "provider_updated"


ARMING = frozenset(
    {EventType.THREAD_REPLY, EventType.MESSAGE_RECEIVED, EventType.DOCUMENT_RECEIVED, EventType.CMS_CHANGED}
)
"""Appending one of these arms the task's wake (PRD section 10.2)."""

Direction = Literal["in", "out", "internal"]
EventStatus = Literal["pending", "done", "unmatched"]
ThreadPurpose = Literal["approval", "question", "reminder", "status", "summary", "alert"]


class Event(StrictModel):
    """One row of the events table."""

    id: str
    task_id: str | None
    firm_id: str
    type: EventType
    direction: Direction
    payload: dict[str, Any]
    dedupe_key: str | None
    status: EventStatus
    created_at: datetime
    processed_at: datetime | None


class FieldChange(StrictModel):
    """One watched field that changed in the CMS since the last sync."""

    resource: Literal["task", "matter", "contact"]
    field: str
    old: Any
    new: Any


class CmsChanged(StrictModel):
    """Payload of `cms_changed`; written only when `changes` is non-empty."""

    changes: list[FieldChange]
    cms_status: Literal["open", "closed"]
    versions: dict[str, str]


class ActionRequest(StrictModel):
    """The paused tool call shown to staff: the head of the interrupt's action list."""

    name: str
    args: dict[str, Any]
    allowed_decisions: list[str]


class ThreadPosted(StrictModel):
    """Payload of `thread_posted`. A pause post carries the interrupt id and the head action."""

    purpose: ThreadPurpose
    text: str
    cms_message_id: str
    interrupt_id: str | None = None
    action: ActionRequest | None = None
    deferred: int = 0


class ReplyClassification(StrictModel):
    """How to read one staff reply to the action the agent proposed: one decision for that action.

    Sent to the classifier model as its output schema, so the docstring and field descriptions are written for
    the model (PROMPT-RULES T7). Code then checks the decision against the action's allowed decisions.
    """

    clear: bool = Field(description="True when the reply plainly approves, edits or rejects the action.")
    decision: Literal["approve", "edit", "reject"] | None = Field(
        description="The decision when the reply is clear; null when it is not."
    )
    subject: str | None = Field(default=None, description="For an edit: the complete new subject, or null to keep it.")
    body: str | None = Field(
        default=None,
        description="For an edit: the complete new body with the staff change applied, or null to keep it.",
    )
    message: str | None = Field(default=None, description="For a reject: the staff member's reason, in their words.")
    clarification: str | None = Field(default=None, description="When unclear: one short question back to staff.")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.clear and self.decision is None:
            raise ValueError("a clear reply needs a decision")
        if not self.clear and not self.clarification:
            raise ValueError("an unclear reply needs a clarifying question")
        if self.decision == "edit" and not (self.subject or self.body):
            raise ValueError("an edit needs a new subject or body")
        return self


class MessageSent(StrictModel):
    """Payload of `message_sent`: what actually went out, as executed (after any staff edit)."""

    kind: str
    channel: Literal["email", "fax", "esign"]
    recipient: str
    recipient_name: str
    subject: str
    attachments: list[str]
    message_id: str
    thread_id: str | None
    idempotency_key: str


class CallPlaced(StrictModel):
    """Payload of `call_placed`; the transcript itself is a file under `var/calls/`."""

    call_id: str
    phone: str
    answered: bool
    transcript_path: str
    duration_seconds: int


class PortalRun(StrictModel):
    """Payload of `portal_run`: one portal sub-agent session and the `PortalResult` it returned."""

    subagent: Literal["portal_submit", "portal_check"]
    portal_host: str
    succeeded: bool
    request_status: str | None
    confirmation_number: str | None
    issues: list[str]
    result: str
    """The sub-agent's answer as the case agent read it, so a replayed call returns the same text."""


class PaymentMade(StrictModel):
    """Payload of `payment_made`."""

    invoice_ref: str
    amount: Decimal
    charge_id: str


class DocumentUploaded(StrictModel):
    """Payload of `document_uploaded`."""

    doc_id: str
    filename: str
    folder_path: str
    cms_document_id: str
