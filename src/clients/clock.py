"""The platform clock: real time, or a simulated time that the worker steps forward.

On the simulated clock, `now` and the advance `target` are persisted to `var/clock.json` on every
change, so a restarted process resumes at the same simulated moment.
"""

import asyncio
import json
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from src.clients.base import HealthStatus, ManagedClient
from src.config.settings import get_settings


class Clock(ManagedClient):
    """Holds `now` and the advance target; the worker is the only writer (A9)."""

    name = "clock"

    def __init__(self) -> None:
        """Start empty; `startup` loads or initialises the time."""
        self._mode = "sim"
        self._path = Path("var/clock.json")
        self._now: datetime | None = None
        self._target: datetime | None = None

    async def startup(self) -> None:
        """Load the persisted simulated time, or start at `SIM_START`."""
        settings = get_settings()
        self._mode = settings.clock_mode
        self._path = settings.data_dir / "clock.json"
        if self._mode == "sim":
            saved = await asyncio.to_thread(self._load)
            self._now = saved[0] if saved else settings.sim_start
            self._target = saved[1] if saved else None
            await self._persist()
        self._ready = True

    async def shutdown(self) -> None:
        """Persist the current simulated time."""
        if self._ready and self._mode == "sim":
            await self._persist()
        self._ready = False

    async def health_check(self) -> HealthStatus:
        """Report the mode and the current time.

        Returns:
            HealthStatus: healthy once started.
        """
        if not self._ready:
            return HealthStatus(healthy=False, detail="not started")
        return HealthStatus(healthy=True, detail=f"{self._mode} {self.now().isoformat()}")

    def now(self) -> datetime:
        """Return the current UTC time on this clock.

        Returns:
            datetime: timezone-aware UTC time.
        """
        self._require_ready()
        if self._mode == "real" or self._now is None:
            return datetime.now(UTC)
        return self._now

    @property
    def mode(self) -> str:
        """ "sim" or "real"."""
        return self._mode

    @property
    def target(self) -> datetime | None:
        """The simulated time the worker is advancing towards, if any."""
        return self._target

    async def set_now(self, now: datetime) -> None:
        """Move simulated time forward and persist it; never moves backwards.

        Args:
            now: the new simulated time.

        Raises:
            RuntimeError: on the real clock.
            ValueError: when `now` is earlier than the current simulated time.
        """
        self._require_ready()
        self._require_sim()
        if self._now is not None and now < self._now:
            raise ValueError(f"clock cannot move backwards: {now.isoformat()} < {self._now.isoformat()}")
        self._now = now
        await self._persist()

    async def set_target(self, target: datetime) -> None:
        """Set the advance target that `POST /clock/advance` asks for, and persist it.

        Args:
            target: the simulated time to reach.

        Raises:
            RuntimeError: on the real clock.
        """
        self._require_ready()
        self._require_sim()
        self._target = target
        await self._persist()

    def _require_sim(self) -> None:
        if self._mode != "sim":
            raise RuntimeError("the real clock cannot be moved")

    def _load(self) -> tuple[datetime, datetime | None] | None:
        if not self._path.exists():
            return None
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            target = data.get("target")
            return datetime.fromisoformat(data["now"]), datetime.fromisoformat(target) if target else None
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"cannot read the simulated clock from {self._path}: {exc}") from exc

    async def _persist(self) -> None:
        data = {
            "now": self._now.isoformat() if self._now else None,
            "target": self._target.isoformat() if self._target else None,
        }
        await asyncio.to_thread(self._write, json.dumps(data))

    def _write(self, text: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(text, encoding="utf-8")


@cache
def get_clock() -> Clock:
    """Return the process-wide clock client."""
    return Clock()
