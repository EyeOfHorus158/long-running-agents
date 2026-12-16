"""Deciding what a wake does, and rendering the one-line digest posted after it."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from src.models.agents import RunState
from src.models.events import CallPlaced, DocumentUploaded, Event, EventType, MessageSent, PaymentMade
from src.models.tasks import Task, WakeAction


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
    ...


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


def _payment_line(payload: dict[str, Any]) -> str:
    pay = PaymentMade.model_validate(payload)
    return f"Paid {pay.amount} on invoice {pay.invoice_ref}"


def _upload_line(payload: dict[str, Any]) -> str:
    upload = DocumentUploaded.model_validate(payload)
    return f"Uploaded {upload.filename} to {upload.folder_path}"


OUT_EVENT_LINES: dict[EventType, Callable[[dict[str, Any]], str]] = {
    EventType.MESSAGE_SENT: _message_line,
    EventType.CALL_PLACED: _call_line,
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
