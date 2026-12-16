"""The worker: the only driver of wakes and of the simulated clock (A9, PRD section 10.5).

`step` runs one pass: the stub world's due reactions, then every due wake, one at a time. The
stored wake times are the durable truth, so the worker can be killed and restarted without losing
anything. `advance_to` moves simulated time one event at a time, so nothing due is skipped.
"""

import asyncio
from datetime import datetime

_last_tick: datetime | None = None


async def run_worker(stop: asyncio.Event) -> None:
    """Loop every `WORKER_INTERVAL_SECONDS` until `stop` is set.

    On the simulated clock each pass calls `advance_to(clock.target)`; on the real clock, `step(now)`.

    Args:
        stop: set by the lifespan at shutdown.
    """
    ...


async def step(now: datetime) -> int:
    """Run the stub world's due reactions, then `run_wake` for each due task, logging and
    continuing past any failure. Records `last_tick_at`.

    Args:
        now: the current time.

    Returns:
        int: the number of wakes run.
    """
    ...


async def advance_to(target: datetime) -> None:
    """Step simulated time to `target`, stopping at every earlier world reaction or due wake.

    Repeats until the clock has reached `target` and nothing is due: set the clock to the earliest
    of `target`, the world's next reaction and the scheduler's next wake; persist it; run `step`.

    Args:
        target: the simulated time to reach.
    """
    ...


def last_tick_at() -> datetime | None:
    """Return when the last `step` finished, for `GET /health`.

    Returns:
        datetime | None: the time of the last step, or None before the first.
    """
    return _last_tick
