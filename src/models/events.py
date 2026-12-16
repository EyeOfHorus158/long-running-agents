"""The event log: the worker's queue, the audit trail and the UI timeline in one table.

The list of event types is closed (decision 43). Payloads are plain dicts, except the typed
payloads below that code reads back.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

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
    """The classifier's reading of one staff reply: one decision for the head action (decision 49)."""

    clear: bool
    decision: Literal["approve", "edit", "reject"] | None
    subject: str | None = None
    body: str | None = None
    message: str | None = None
    clarification: str | None = None
