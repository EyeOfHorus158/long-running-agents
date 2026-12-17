"""Deciding what a wake does, and rendering the one-line digest posted after it."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from pydantic import ValidationError

from src.config.settings import REMINDER_BUSINESS_DAYS
from src.models.agents import RunState
from src.models.events import CallPlaced, DocumentUploaded, Event, EventType, MessageSent, PaymentMade, PortalRun
from src.models.tasks import Task, WakeAction, WakeKind, WakeReason


def plan_wake(
    task: Task, state: RunState, pending: list[Event], pause: Event | None, reminders_sent: int, now: datetime
) -> WakeAction:
    """Choose the wake's action; the first matching rule wins (PRD section 10.3).

    Order: CMS task closed; deadline passed; paused without a matching pause post; paused with a
    stored classification; paused with a staff reply after the post; paused with reminders left
    (else idle); mid-step; otherwise invoke. A paused thread never gets `INVOKE`: a new message on
    a paused thread silently drops the paused action (Spike 0 b).

    Args:
        task: the task row.
        state: the thread's state from the checkpointer.
        pending: the task's pending events.
        pause: the `thread_posted` event of the current pause, if any.
        reminders_sent: reminders already posted for this pause.
        now: the current time.

    Returns:
        WakeAction: the action and its reason.
    """
    if any(e.type == EventType.CMS_CHANGED and e.payload.get("cms_status") == "closed" for e in pending):
        return WakeAction(WakeKind.TERMINATE_CLOSED, WakeReason.CLOSED)
    if task.deadline_at is not None and now >= task.deadline_at:
        return WakeAction(WakeKind.TERMINATE_DEADLINE, WakeReason.DEADLINE)
    reason = WakeReason.RETRY if task.failure_count else (task.wake_reason or WakeReason.TIMER)
    if state.kind == "paused":
        return _plan_paused(state, pending, pause, reminders_sent, reason)
    if state.kind == "midstep":
        return WakeAction(WakeKind.CONTINUE, reason)
    return WakeAction(WakeKind.INVOKE, reason)


def _plan_paused(
    state: RunState, pending: list[Event], pause: Event | None, reminders_sent: int, reason: WakeReason
) -> WakeAction:
    """Rules 3 to 6 of `plan_wake`, for a paused thread; never `INVOKE` (Spike 0 b)."""
    if pause is None or pause.payload.get("interrupt_id") != state.interrupt_id:
        return WakeAction(WakeKind.POST_PAUSE, reason)
    for event in pending:
        if event.type == EventType.REPLY_CLASSIFIED and event.payload.get("interrupt_id") == state.interrupt_id:
            return WakeAction(WakeKind.RESUME_REPLY, WakeReason.REPLY, classified_event_id=event.id)
    if any(is_staff_reply_after(e, pause) for e in pending):
        return WakeAction(WakeKind.RESUME_REPLY, WakeReason.REPLY)
    if reminders_sent < len(REMINDER_BUSINESS_DAYS):
        return WakeAction(WakeKind.REMIND, WakeReason.REMINDER)
    return WakeAction(WakeKind.IDLE, reason)


def is_staff_reply_after(event: Event, pause: Event) -> bool:
    """Whether an event is a staff reply in the CMS thread posted after the pause post.

    Event ids are a prefix plus uuid7, so they order by creation even when the simulated clock
    gives both the same `created_at`.

    Args:
        event: any event.
        pause: the `thread_posted` event of the current pause.

    Returns:
        bool: True for a staff `thread_reply` newer than the pause post.
    """
    return event.type == EventType.THREAD_REPLY and event.payload.get("author") == "staff" and event.id > pause.id


def render_digest(lines: list[str], next_wake: datetime | None) -> str | None:
    """Join a wake's material lines into one status post, with the next check date.

    Args:
        lines: lines from `playbook.digest_line`; empty when nothing material happened.
        next_wake: the task's next wake, if set.

    Returns:
        str | None: the post text, or None when there is nothing to post.
    """
    if not lines:
        return None
    text = " ".join(lines)
    return f"{text} Next check {next_wake:%a %d %b}." if next_wake else text


def _message_line(payload: dict[str, Any]) -> str:
    m = MessageSent.model_validate(payload)
    attached = f", attached {', '.join(m.attachments)}" if m.attachments else ""
    return f"Sent {m.kind.replace('_', ' ')} by {m.channel} to {m.recipient_name} ({m.recipient}){attached}"


def _call_line(payload: dict[str, Any]) -> str:
    call = CallPlaced.model_validate(payload)
    return f"Called {call.phone}: {'answered' if call.answered else 'no answer'}"


def _portal_line(payload: dict[str, Any]) -> str:
    run = PortalRun.model_validate(payload)
    action = "Submitted the request on the portal" if run.subagent == "portal_submit" else "Checked the portal"
    status = f"status {run.request_status}" if run.request_status else "no status shown"
    confirmation = f", confirmation {run.confirmation_number}" if run.confirmation_number else ""
    return f"{action}: {status}{confirmation}" if run.succeeded else f"{action}, not done: {'; '.join(run.issues)}"


def _payment_line(payload: dict[str, Any]) -> str:
    pay = PaymentMade.model_validate(payload)
    return f"Paid {pay.amount} on invoice {pay.invoice_ref}"


def _upload_line(payload: dict[str, Any]) -> str:
    upload = DocumentUploaded.model_validate(payload)
    return f"Uploaded {upload.filename} to {upload.folder_path}"


OUT_EVENT_LINES: dict[EventType, Callable[[dict[str, Any]], str]] = {
    EventType.MESSAGE_SENT: _message_line,
    EventType.CALL_PLACED: _call_line,
    EventType.PORTAL_RUN: _portal_line,
    EventType.PAYMENT_MADE: _payment_line,
    EventType.DOCUMENT_UPLOADED: _upload_line,
}


def describe_out_event(event: Event) -> str | None:
    """Describe one outbound event for a digest, the same way for every playbook.

    Args:
        event: an event the wake wrote.

    Returns:
        str | None: a short clause such as "Paid 25.00 on invoice INV-2207", or None for event
        types a digest does not mention (thread posts, internal events).
    """
    render = OUT_EVENT_LINES.get(event.type)
    if render is None:
        return None
    try:
        return render(event.payload)
    except ValidationError as exc:
        raise ValueError(f"event {event.id} ({event.type}) has a payload that does not fit: {exc}") from exc


LIBRARY_TEXTS = ("Model call limits exceeded", "Error:")
"""Starts of messages the agent stack writes in the agent's name; they are never the agent's note."""


def agent_note(messages: list[AnyMessage], wake_id: str) -> str | None:
    """Find the agent's last real message of this wake, for `wake_finished` and the task page (PROMPT-RULES E4).

    The message before this wake's brief nudge wins over the one after it, which is usually only "brief
    updated". The search stops at the first message from the user side (the wake message or a notice), so a
    wake that ended paused or never ran the model has no note.

    Args:
        messages: the thread's messages, oldest first.
        wake_id: the current wake, to find its brief nudge.

    Returns:
        str | None: the note, or None when the agent said nothing of its own this wake.
    """
    end = len(messages)
    for index, message in enumerate(messages):
        labels = message.additional_kwargs
        if labels.get("lc_source") == "brief_check" and labels.get("wake_id") == wake_id:
            end = index
    for message in reversed(messages[:end]):
        if isinstance(message, HumanMessage):
            return None
        if isinstance(message, AIMessage) and not message.tool_calls:
            text = message.text.strip()
            if text and not text.startswith(LIBRARY_TEXTS):
                return text
    return None
