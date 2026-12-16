"""The platform clock: real time, or a simulated time that the worker steps forward.

On the simulated clock, `now` and the advance `target` are persisted to `var/clock.json` on every
change, so a restarted process resumes at the same simulated moment.
"""

from datetime import datetime
from functools import cache

from src.clients.base import HealthStatus, ManagedClient


class Clock(ManagedClient):
    """Holds `now` and the advance target; the worker is the only writer (A9)."""

    name = "clock"

    async def startup(self) -> None:
        """Load the persisted simulated time, or start at `SIM_START`."""
        ...

    async def shutdown(self) -> None:
        """Persist the current simulated time."""
        ...

    async def health_check(self) -> HealthStatus:
        """Report the mode and the current time.

        Returns:
            HealthStatus: always healthy once started.
        """
        ...

    def now(self) -> datetime:
        """Return the current UTC time on this clock.

        Returns:
            datetime: timezone-aware UTC time.
        """
        ...

    @property
    def target(self) -> datetime | None:
        """The simulated time the worker is advancing towards, if any."""
        ...

    async def set_now(self, now: datetime) -> None:
        """Move simulated time forward and persist it; never moves backwards.

        Args:
            now: the new simulated time.
        """
        ...

    async def set_target(self, target: datetime) -> None:
        """Set the advance target that `POST /clock/advance` asks for, and persist it.

        Args:
            target: the simulated time to reach.
        """
        ...


@cache
def get_clock() -> Clock:
    """Return the process-wide clock client."""
    ...
