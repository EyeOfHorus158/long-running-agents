"""Business-day arithmetic and the wake clamp (A16: Monday to Friday, UTC, no holidays)."""

from datetime import datetime

from src.models.playbooks import Cadence


def add_business_days(start: datetime, days: int) -> datetime:
    """Move forward by whole business days, keeping the time of day.

    Args:
        start: the starting time; a weekend start counts from the next Monday.
        days: business days to add, zero or more.

    Returns:
        datetime: the resulting time.
    """
    ...


def business_days_between(start: datetime, end: datetime) -> int:
    """Count business days from `start` to `end`, for "N business days left" in the wake message.

    Args:
        start: the earlier time.
        end: the later time.

    Returns:
        int: whole business days, zero when `end` is not later.
    """
    ...


def clamp_wake(requested: datetime, now: datetime, cadence: Cadence, deadline: datetime | None) -> datetime:
    """Bound an agent-requested wake: at least `min_wait_hours` from now, never past the deadline.

    Args:
        requested: the time the agent asked for.
        now: the current time.
        cadence: the merged playbook and firm cadence.
        deadline: the task's cap, or None for no cap.

    Returns:
        datetime: `min(max(now + min_wait_hours, requested), deadline)`.
    """
    ...


def reminder_times(paused_at: datetime) -> list[datetime]:
    """Return the reminder times for a pause: 1, 3 and 5 business days after it (decision 50).

    Args:
        paused_at: when the pause was posted.

    Returns:
        list[datetime]: three reminder times in order.
    """
    ...
