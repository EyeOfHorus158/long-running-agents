"""Timer state: every write to `next_wake_at`, `wake_reason`, `retry_at` and `failure_count`.

A leaf service: each open task has exactly one pending wake, and the stored wake time is the only
trigger (PRD section 10.2). The agent's requested wake goes through `tasks.request_wake`, which
clamps it and calls `set_wake` here.
"""

from datetime import datetime

from src.models.tasks import WakeReason


async def arm(task_id: str, now: datetime, reason: WakeReason) -> None:
    """Pull the wake forward to now: `next_wake_at = min(next_wake_at, now)`.

    Called by `events.append` for arming events. For an `awaiting_firm` task only a staff reply or
    a closed CMS task arms it; the caller decides that.

    Args:
        task_id: the task.
        now: the current time.
        reason: the wake reason to record.
    """
    ...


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
    ...


async def next_due() -> datetime | None:
    """Return the earliest wake or retry time of any open task, for `worker.advance_to`.

    Returns:
        datetime | None: the earliest time, or None when nothing is scheduled.
    """
    ...


async def set_wake(task_id: str, at: datetime | None, reason: WakeReason | None) -> None:
    """Replace the task's wake; None clears it.

    Args:
        task_id: the task.
        at: the new wake time, or None.
        reason: the reason to record, or None when clearing.
    """
    ...


async def lease(task_id: str, now: datetime) -> datetime | None:
    """Push the wake to `now + WAKE_LEASE` while a wake runs, so a crash retries it later.

    Args:
        task_id: the task.
        now: the current time.

    Returns:
        datetime | None: the wake time before the lease, recorded in `wake_started`.
    """
    ...


async def mark_failure(task_id: str, now: datetime) -> int:
    """Record a failed wake: `retry_at = now + RETRY_BASE * 2^failure_count`, then increment the count.

    Args:
        task_id: the task.
        now: the current time.

    Returns:
        int: the failure count after this failure.
    """
    ...


async def reset_failures(task_id: str) -> None:
    """Clear `retry_at` and `failure_count` after a wake finishes cleanly.

    Args:
        task_id: the task.
    """
    ...
