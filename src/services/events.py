"""The event log: append with dedupe, read pending work, mark it done, and list timelines.

Appending an arming event (`ARMING`) arms the task's wake through `scheduler.arm` in the same
transaction, so an event can never be stored without waking its task. A task waiting for the firm
is armed only by a staff reply or a closed CMS task (PRD section 10.2).
"""

import json
from typing import Any

import aiosqlite
from pydantic import BaseModel

from src.clients.clock import get_clock
from src.clients.database import get_database, to_db_time, to_json
from src.helpers.ids import new_id
from src.models.events import ARMING, Direction, Event, EventStatus, EventType
from src.models.tasks import TaskStatus, WakeReason
from src.services import scheduler

COLUMNS = "id, task_id, firm_id, type, direction, payload, dedupe_key, status, created_at, processed_at"
WAKE_REASON = {EventType.THREAD_REPLY: WakeReason.REPLY, EventType.CMS_CHANGED: WakeReason.EVENT}


def event_from_row(row: aiosqlite.Row) -> Event:
    """Build an `Event` from a row selected with `COLUMNS`."""
    return Event.model_validate({**dict(row), "payload": json.loads(row["payload"])})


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
    db, now = get_database(), get_clock().now()
    body = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    event_id = new_id("evt")
    async with db.transaction():
        inserted = await db.execute(
            f"INSERT INTO events ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL) "
            "ON CONFLICT(dedupe_key) DO NOTHING",
            (event_id, task_id, firm_id, type.value, direction, to_json(body), dedupe_key, status, to_db_time(now)),
        )
        if not inserted:
            return None
        if task_id and type in ARMING and await _arms(task_id, type, body):
            await scheduler.arm(task_id, now, WAKE_REASON.get(type, WakeReason.EVENT))
    return await get_event(event_id)


async def _arms(task_id: str, type: EventType, payload: dict[str, Any]) -> bool:
    row = await get_database().fetch_one("SELECT status FROM tasks WHERE id = ?", (task_id,))
    if row is None or row["status"] != TaskStatus.AWAITING_FIRM:
        return row is not None
    return type == EventType.THREAD_REPLY or (type == EventType.CMS_CHANGED and payload.get("cms_status") == "closed")


async def rearm_after(task_id: str, wake_id: str) -> None:
    """Arm the wake again for an arming event stored while a wake ran: the wake ends by setting its own next
    wake, which replaces the earlier arming, so a mid-wake email would otherwise wait for that timer."""
    for event in await since(task_id, wake_id):
        if event.status == "pending" and event.type in ARMING and await _arms(task_id, event.type, event.payload):
            await scheduler.arm(task_id, get_clock().now(), WAKE_REASON.get(event.type, WakeReason.EVENT))
            return


async def get_event(event_id: str) -> Event | None:
    """Return one event by id, or None."""
    row = await get_database().fetch_one(f"SELECT {COLUMNS} FROM events WHERE id = ?", (event_id,))
    return event_from_row(row) if row else None


async def get_by_key(dedupe_key: str) -> Event | None:
    """Return the event stored under a dedupe key, for idempotent callers that need the first result.

    Args:
        dedupe_key: the key.

    Returns:
        Event | None: the event, or None.
    """
    row = await get_database().fetch_one(f"SELECT {COLUMNS} FROM events WHERE dedupe_key = ?", (dedupe_key,))
    return event_from_row(row) if row else None


async def since(task_id: str, after_event_id: str, *, direction: Direction | None = None) -> list[Event]:
    """Return the task's events created after a given event, such as everything one wake wrote.

    Event ids are a prefix plus uuid7, so they sort in creation order.

    Args:
        task_id: the task.
        after_event_id: usually the wake's `wake_started` event id.
        direction: limit to "in", "out" or "internal".

    Returns:
        list[Event]: the events, oldest first.
    """
    if direction is None:
        return await _select("task_id = ? AND id > ?", (task_id, after_event_id))
    return await _select("task_id = ? AND id > ? AND direction = ?", (task_id, after_event_id, direction))


async def pending(task_id: str) -> list[Event]:
    """Return the task's pending events in `created_at, id` order.

    Args:
        task_id: the task.

    Returns:
        list[Event]: the work the next wake consumes.
    """
    return await _select("task_id = ? AND status = 'pending'", (task_id,))


async def mark_done(ids: list[str]) -> None:
    """Mark events done and stamp `processed_at`.

    Args:
        ids: the event ids.
    """
    if not ids:
        return
    marks = ", ".join("?" * len(ids))
    await get_database().execute(
        f"UPDATE events SET status = 'done', processed_at = ? WHERE id IN ({marks})",
        (to_db_time(get_clock().now()), *ids),
    )


async def latest(task_id: str, type: EventType, **match: str) -> Event | None:
    """Return the task's newest event of a type whose payload has the given values.

    Args:
        task_id: the task.
        type: the event type.
        **match: payload keys and values that must all be equal, such as `purpose="approval"`.

    Returns:
        Event | None: the newest match, or None.
    """
    clauses = "".join(f" AND json_extract(payload, '$.{key}') = ?" for key in match)
    rows = await _select(f"task_id = ? AND type = ?{clauses}", (task_id, type.value, *match.values()), newest=True)
    return rows[0] if rows else None


async def timeline(task_id: str) -> list[Event]:
    """Return every event of a task in `created_at, id` order, for the UI and outcome checks.

    Args:
        task_id: the task.

    Returns:
        list[Event]: the full history.
    """
    return await _select("task_id = ?", (task_id,))


async def unmatched(firm_id: str | None = None) -> list[Event]:
    """Return the triage list: inbound events no task could be matched to.

    Args:
        firm_id: limit to one firm, or None for all.

    Returns:
        list[Event]: unmatched events, oldest first.
    """
    if firm_id is None:
        return await _select("status = 'unmatched'", ())
    return await _select("status = 'unmatched' AND firm_id = ?", (firm_id,))


async def _select(where: str, params: tuple[Any, ...], *, newest: bool = False) -> list[Event]:
    order = "DESC" if newest else "ASC"
    rows = await get_database().fetch_all(
        f"SELECT {COLUMNS} FROM events WHERE {where} ORDER BY created_at {order}, id {order}", params
    )
    return [event_from_row(row) for row in rows]
