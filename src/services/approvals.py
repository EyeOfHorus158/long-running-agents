"""Human-in-the-loop through the CMS thread: post the pause, read the reply, remind (PRD section 13.2)."""

from typing import Any

from src.models.agents import RunState
from src.models.events import Event
from src.models.tasks import Task


async def post_pause(task: Task, state: RunState) -> None:
    """Post the first paused action to the CMS thread and set the task to wait for the firm.

    Posts once per interrupt (key `post:<task_id>:<interrupt_id>`): the question for `ask_firm`,
    otherwise a summary of the resolved send, payment or portal submission, then "Reply approve,
    reject with a reason, or the changes you want." Records `deferred = n - 1`, sets
    `awaiting_firm`, `pause_event_id` and the first reminder wake.

    Args:
        task: the paused task.
        state: the paused run state, holding the interrupt.
    """
    ...


async def resolve_reply(task: Task, pause: Event, reply: Event | None) -> list[dict[str, Any]] | None:
    """Turn a staff reply into resume decisions, storing the classification first.

    For `ask_firm` the reply text is the `respond` message, verbatim. Otherwise the reply is
    classified; the decision must be allowed for the head action, and an edit replaces only
    `subject` and `body` (A4). In one transaction the reply is marked done and `reply_classified`
    is written as pending. A retry reuses the stored classification.

    Args:
        task: the paused task.
        pause: the `thread_posted` event of the pause.
        reply: the staff `thread_reply`, or None to reuse a stored classification.

    Returns:
        list[dict[str, Any]] | None: the decisions from `decisions_for`, or None when the reply is unclear.
    """
    ...


async def remind(task: Task, pause: Event) -> None:
    """Post a reminder for an unanswered pause and set the next reminder wake.

    After the third reminder the next wake is the deadline (decision 50).

    Args:
        task: the waiting task.
        pause: the `thread_posted` event of the pause.
    """
    ...
