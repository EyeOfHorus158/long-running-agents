"""The event log: append with dedupe, read pending work, mark it done, and list timelines.

Appending an arming event (`ARMING`) arms the task's wake through `scheduler.arm` in the same
transaction, so an event can never be stored without waking its task.
"""

from typing import Any

from pydantic import BaseModel

from src.models.events import Direction, Event, EventStatus, EventType


async def append(
    type: EventType,
    *,
    firm_id: str,
    task_id: str | None,
    direction: Direction,
    payload: BaseModel | dict[str, Any],
    dedupe_key: str | None = None,
    status: EventStatus = "done",
) -> Event | None:
    """Store one event, or nothing when its dedupe key already exists.

    Args:
        type: the event type.
        firm_id: the firm it belongs to.
        task_id: the task, or None while unmatched.
        direction: "in", "out" or "internal".
        payload: a typed payload or a plain dict, serialised with `to_jsonable_python`.
        dedupe_key: the inbound message id or outbound idempotency key, if any.
        status: "pending" for work the next wake consumes, "unmatched" for triage, else "done".

    Returns:
        Event | None: the stored event, or None for a duplicate.
    """
    ...


async def pending(task_id: str) -> list[Event]:
    """Return the task's pending events in `created_at, id` order.

    Args:
        task_id: the task.

    Returns:
        list[Event]: the work the next wake consumes.
    """
    ...


async def mark_done(ids: list[str]) -> None:
    """Mark events done and stamp `processed_at`.

    Args:
        ids: the event ids.
    """
    ...


async def latest(task_id: str, type: EventType, **match: str) -> Event | None:
    """Return the task's newest event of a type whose payload has the given values.

    Args:
        task_id: the task.
        type: the event type.
        **match: payload keys and values that must all be equal, such as `purpose="approval"`.

    Returns:
        Event | None: the newest match, or None.
    """
    ...


async def timeline(task_id: str) -> list[Event]:
    """Return every event of a task in `created_at, id` order, for the UI and outcome checks.

    Args:
        task_id: the task.

    Returns:
        list[Event]: the full history.
    """
    ...


async def unmatched(firm_id: str | None = None) -> list[Event]:
    """Return the triage list: inbound events no task could be matched to.

    Args:
        firm_id: limit to one firm, or None for all.

    Returns:
        list[Event]: unmatched events, oldest first.
    """
    ...
