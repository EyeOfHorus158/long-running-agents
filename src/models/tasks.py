"""Tasks, their lifecycle, and the values one wake passes around (SPEC section 7.2)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from src.models.common import StrictModel
from src.models.events import Event, FieldChange
from src.models.firms import Firm
from src.models.providers import Provider


class TaskStatus(StrEnum):
    """The five task statuses (decision 42)."""

    NEW = "new"
    ACTIVE = "active"
    AWAITING_FIRM = "awaiting_firm"
    SUBMITTED = "submitted"
    CANCELLED = "cancelled"


OPEN = frozenset({TaskStatus.NEW, TaskStatus.ACTIVE, TaskStatus.AWAITING_FIRM})

ALLOWED_TRANSITIONS: Mapping[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.NEW: frozenset({TaskStatus.ACTIVE, TaskStatus.CANCELLED}),
    TaskStatus.ACTIVE: frozenset({TaskStatus.AWAITING_FIRM, TaskStatus.SUBMITTED, TaskStatus.CANCELLED}),
    TaskStatus.AWAITING_FIRM: frozenset({TaskStatus.ACTIVE, TaskStatus.SUBMITTED, TaskStatus.CANCELLED}),
    TaskStatus.SUBMITTED: frozenset({TaskStatus.ACTIVE}),
    TaskStatus.CANCELLED: frozenset({TaskStatus.ACTIVE}),
}
"""PRD section 10.1; `tasks.set_status` refuses any other move."""


class WakeReason(StrEnum):
    """Why a task was woken; stored in `tasks.wake_reason` and shown in the wake message."""

    INTAKE = "intake"
    EVENT = "event"
    REPLY = "reply"
    TIMER = "timer"
    REMINDER = "reminder"
    DEADLINE = "deadline"
    CLOSED = "closed"
    REOPENED = "reopened"
    RETRY = "retry"


class Task(StrictModel):
    """One row of the tasks table. `inputs`, `progress` and `outcome` are validated by the playbook."""

    id: str
    firm_id: str
    case_id: str
    provider_id: str | None
    cms_task_id: str | None
    playbook_id: str
    playbook_version: int
    reference_code: str
    status: TaskStatus
    inputs: dict[str, Any]
    cms_version: str | None
    synced_at: datetime | None
    progress: dict[str, Any]
    outcome: dict[str, Any] | None
    next_wake_at: datetime | None
    wake_reason: WakeReason | None
    retry_at: datetime | None
    failure_count: int
    pause_event_id: str | None
    deadline_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskSeed(StrictModel):
    """Input to `tasks.create`, from any trigger: CMS intake today, a schedule later."""

    firm_id: str
    case_id: str
    provider_id: str | None
    cms_task_id: str | None
    playbook_id: str
    inputs: dict[str, Any]
    cms_version: str | None


@dataclass(frozen=True, slots=True)
class TaskContext:
    """The agent's `context_schema`: every id a tool needs, set by code on each wake, never by the model."""

    task_id: str
    firm_id: str
    case_id: str
    client_id: str
    provider_id: str | None
    playbook_id: str
    reference_code: str
    inputs: Mapping[str, Any]
    wake_id: str
    wake_reason: WakeReason
    now: datetime
    brief_path: str
    brief_mtime: float | None
    resume_notice: str | None


class WakeKind(StrEnum):
    """What one wake does, chosen by `helpers.wakes.plan_wake` (PRD section 10.3)."""

    TERMINATE_CLOSED = "terminate_closed"
    TERMINATE_DEADLINE = "terminate_deadline"
    POST_PAUSE = "post_pause"
    RESUME_REPLY = "resume_reply"
    REMIND = "remind"
    CONTINUE = "continue"
    INVOKE = "invoke"
    IDLE = "idle"


@dataclass(frozen=True, slots=True)
class WakeAction:
    """The plan for one wake; `classified_event_id` names the stored classification to reuse."""

    kind: WakeKind
    reason: WakeReason
    classified_event_id: str | None = None


class WakeOutcome(StrictModel):
    """What `run_wake` returns to the worker."""

    task_id: str
    action: WakeKind | None
    """None when the wake failed before it was planned."""
    ended: Literal["finished", "paused", "submitted", "cancelled", "failed", "idle"]
    next_wake_at: datetime | None
    trace_id: str | None


@dataclass(frozen=True, slots=True)
class WakeInputs:
    """Everything `render_wake_message` needs, gathered by `services/wakes.py` (SPEC section 9)."""

    task: Task
    firm: Firm
    provider: Provider | None
    reason: WakeReason
    now: datetime
    playbook_label: str
    case_section: str
    business_days_left: int | None
    changes: list[FieldChange]
    new_events: list[Event]
    tools: list[str]
    message_kinds: list[str]
    subagents: list[str]
    approval_notes: list[str]
    cadence_note: str
    """The firm's effective cadence in words, such as "first follow-up 3 business days after the request"."""
    brief_path: str
    client_brief: str
    task_brief: str
    """Both briefs, read from disk at each wake: `memory=` caches them per thread (Spike 0 d)."""
