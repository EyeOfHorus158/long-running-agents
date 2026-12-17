"""Business-day arithmetic and the wake clamp (A16: Monday to Friday, UTC, no holidays)."""

from datetime import datetime, timedelta

from src.config.settings import REMINDER_BUSINESS_DAYS
from src.models.firms import CadenceOverrides
from src.models.playbooks import Cadence


def _to_weekday(moment: datetime) -> datetime:
    while moment.weekday() >= 5:
        moment += timedelta(days=1)
    return moment


def add_business_days(start: datetime, days: int) -> datetime:
    """Move forward by whole business days, keeping the time of day.

    Args:
        start: the starting time; a weekend start counts from the next Monday.
        days: business days to add, zero or more.

    Returns:
        datetime: the resulting time.
    """
    moment = _to_weekday(start)
    for _ in range(days):
        moment = _to_weekday(moment + timedelta(days=1))
    return moment


def business_days_between(start: datetime, end: datetime) -> int:
    """Count business days from `start` to `end`, for "N business days left" in the wake message.

    Args:
        start: the earlier time.
        end: the later time.

    Returns:
        int: whole business days, zero when `end` is not later.
    """
    count, day = 0, start.date()
    while day < end.date():
        day += timedelta(days=1)
        count += day.weekday() < 5
    return count


def merge_cadence(cadence: Cadence, overrides: CadenceOverrides) -> Cadence:
    """Apply a firm's cadence overrides to the playbook defaults, key by key.

    Args:
        cadence: the playbook's cadence.
        overrides: the firm's overrides; unset keys keep the playbook value.

    Returns:
        Cadence: the effective cadence.
    """
    return cadence.model_copy(update=overrides.model_dump(exclude_none=True))


def deadline_from(now: datetime, cadence: Cadence) -> datetime | None:
    """Return the cap for a task started or reopened at `now`: `max_days` calendar days later, or None for no cap.

    Args:
        now: when the task starts or reopens.
        cadence: the merged playbook and firm cadence.

    Returns:
        datetime | None: the deadline.
    """
    return now + timedelta(days=cadence.max_days) if cadence.max_days else None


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
    at = max(now + timedelta(hours=cadence.min_wait_hours), requested)
    return min(at, deadline) if deadline else at


def reminder_times(paused_at: datetime) -> list[datetime]:
    """Return the reminder times for a pause: 1, 3 and 5 business days after it (decision 50).

    Args:
        paused_at: when the pause was posted.

    Returns:
        list[datetime]: three reminder times in order.
    """
    return [add_business_days(paused_at, days) for days in REMINDER_BUSINESS_DAYS]
