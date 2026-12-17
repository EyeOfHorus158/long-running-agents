"""Timer state: every write to `next_wake_at`, `wake_reason`, `retry_at` and `failure_count`.

A leaf service: each open task has exactly one pending wake, and the stored wake time is the only
trigger (PRD section 10.2). The agent's requested wake goes through `tasks.request_wake`, which
clamps it and calls `set_wake` here.
"""

from datetime import datetime

from src.clients.database import from_db_time, get_database, to_db_time
from src.config.settings import MAX_CONSECUTIVE_FAILURES, RETRY_BASE, WAKE_LEASE
from src.helpers.scheduler import add_business_days
from src.models.tasks import OPEN, WakeReason

OPEN_SQL = "(" + ", ".join(f"'{status.value}'" for status in OPEN) + ")"


async def arm(task_id: str, now: datetime, reason: WakeReason) -> None:
    """Pull the wake forward to now: `next_wake_at = min(next_wake_at, now)`.

    Called by `events.append` for arming events. For an `awaiting_firm` task only a staff reply or
    a closed CMS task arms it; the caller decides that.

    Args:
        task_id: the task.
        now: the current time.
        reason: the wake reason to record.
    """
    stamp = to_db_time(now)
    await get_database().execute(
        f"UPDATE tasks SET next_wake_at = ?, wake_reason = ? WHERE id = ? AND status IN {OPEN_SQL} "
        "AND (next_wake_at IS NULL OR next_wake_at > ?)",
        (stamp, reason.value, task_id, stamp),
    )


async def due(now: datetime, limit: int = 50) -> list[str]:
    """Return the ids of tasks due now, oldest first.

    Due means `next_wake_at <= now`, no pending retry after now, and an open status; ordered by
    `next_wake_at, id`.

    Args:
        now: the current time.
        limit: the most ids to return.

    Returns:
        list[str]: task ids in wake order.
    """
    stamp = to_db_time(now)
    rows = await get_database().fetch_all(
        f"SELECT id FROM tasks WHERE next_wake_at <= ? AND (retry_at IS NULL OR retry_at <= ?) "
        f"AND status IN {OPEN_SQL} ORDER BY next_wake_at, id LIMIT ?",
        (stamp, stamp, limit),
    )
    return [row["id"] for row in rows]


async def next_due() -> datetime | None:
    """Return the earliest time any open task becomes due, for `worker.advance_to`.

    Returns:
        datetime | None: the earliest of each task's later of wake and retry time, or None.
    """
    row = await get_database().fetch_one(
        f"SELECT MIN(MAX(next_wake_at, COALESCE(retry_at, next_wake_at))) AS at FROM tasks "
        f"WHERE next_wake_at IS NOT NULL AND status IN {OPEN_SQL}"
    )
    return from_db_time(row["at"]) if row else None


async def set_wake(task_id: str, at: datetime | None, reason: WakeReason | None) -> None:
    """Replace the task's wake; None clears it.

    Args:
        task_id: the task.
        at: the new wake time, or None.
        reason: the reason to record, or None when clearing.
    """
    changed = await get_database().execute(
        "UPDATE tasks SET next_wake_at = ?, wake_reason = ? WHERE id = ?",
        (to_db_time(at), reason.value if reason else None, task_id),
    )
    if not changed:
        raise KeyError(f"no task {task_id} to set a wake on")


async def set_deadline(task_id: str, at: datetime | None) -> None:
    """Replace the task's cap, as when a reopened task starts a fresh window; None removes it.

    Args:
        task_id: the task.
        at: the new deadline, or None.
    """
    changed = await get_database().execute("UPDATE tasks SET deadline_at = ? WHERE id = ?", (to_db_time(at), task_id))
    if not changed:
        raise KeyError(f"no task {task_id} to set a deadline on")


async def lease(task_id: str, now: datetime) -> datetime | None:
    """Push the wake to `now + WAKE_LEASE` while a wake runs, so a crash retries it later.

    Args:
        task_id: the task.
        now: the current time.

    Returns:
        datetime | None: the wake time before the lease, recorded in `wake_started`.
    """
    db = get_database()
    async with db.transaction():
        row = await db.fetch_one("SELECT next_wake_at FROM tasks WHERE id = ?", (task_id,))
        if row is None:
            raise KeyError(f"no task {task_id} to lease")
        await db.execute("UPDATE tasks SET next_wake_at = ? WHERE id = ?", (to_db_time(now + WAKE_LEASE), task_id))
    return from_db_time(row["next_wake_at"])


async def mark_failure(task_id: str, now: datetime) -> int:
    """Record a failed wake: `retry_at = now + RETRY_BASE * 2^failure_count`, then increment the count.

    At `MAX_CONSECUTIVE_FAILURES` the retry moves to the next business day instead; the caller posts
    the alert.

    Args:
        task_id: the task.
        now: the current time.

    Returns:
        int: the failure count after this failure.
    """
    db = get_database()
    async with db.transaction():
        row = await db.fetch_one("SELECT failure_count FROM tasks WHERE id = ?", (task_id,))
        if row is None:
            raise KeyError(f"no task {task_id} to record a failure on")
        count = int(row["failure_count"]) + 1
        retry = add_business_days(now, 1) if count >= MAX_CONSECUTIVE_FAILURES else now + RETRY_BASE * 2 ** (count - 1)
        await db.execute(
            "UPDATE tasks SET retry_at = ?, failure_count = ? WHERE id = ?", (to_db_time(retry), count, task_id)
        )
    return count


async def reset_failures(task_id: str) -> None:
    """Clear `retry_at` and `failure_count` after a wake finishes cleanly.

    Args:
        task_id: the task.
    """
    if not await get_database().execute("UPDATE tasks SET retry_at = NULL, failure_count = 0 WHERE id = ?", (task_id,)):
        raise KeyError(f"no task {task_id} to reset failures on")
