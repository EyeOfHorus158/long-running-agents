"""Deciding what a wake does, and rendering the one-line digest posted after it."""

from datetime import datetime

from src.models.agents import RunState
from src.models.events import Event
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
    ...
