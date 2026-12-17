"""The worker: the only driver of wakes and of the simulated clock (A9, PRD section 10.5).

`step` runs one pass: the stub world's due reactions, then every due wake, one at a time. The
stored wake times are the durable truth, so the worker can be killed and restarted without losing
anything. `advance_to` moves simulated time one event at a time, so nothing due is skipped.
"""

import asyncio
import logging
from datetime import datetime

from integrations.world import active_world
from src.clients.clock import get_clock
from src.config.settings import WORKER_INTERVAL_SECONDS
from src.services import scheduler
from src.services.wakes import run_wake

logger = logging.getLogger(__name__)

STALLED_PASSES = 2
"""Passes at one simulated moment that run no wake while a task is still due, before `advance_to` stops."""

_last_tick: datetime | None = None


async def run_worker(stop: asyncio.Event) -> None:
    """Loop every `WORKER_INTERVAL_SECONDS` until `stop` is set.

    On the simulated clock each pass calls `advance_to(clock.target)` when a target is set, else
    `step(now)`; on the real clock, `step(now)`. A failed pass is logged and the loop goes on.

    Args:
        stop: set by the lifespan at shutdown.
    """
    logger.info("worker started (interval %.1fs)", WORKER_INTERVAL_SECONDS)
    while not stop.is_set():
        clock = get_clock()
        try:
            if clock.mode == "sim" and clock.target is not None:
                await advance_to(clock.target)
            else:
                await step(clock.now())
        except Exception:
            logger.exception("worker pass failed; the next pass runs in %.1fs", WORKER_INTERVAL_SECONDS)
        try:
            await asyncio.wait_for(stop.wait(), timeout=WORKER_INTERVAL_SECONDS)
        except TimeoutError:
            continue  # the interval passed without a stop: run the next pass
    logger.info("worker stopped")


async def step(now: datetime) -> int:
    """Run the stub world's due reactions, then `run_wake` for each due task, logging and
    continuing past any failure. Records `last_tick_at`.

    Args:
        now: the current time.

    Returns:
        int: the number of wakes run.
    """
    global _last_tick
    world = active_world()
    if world is not None:
        await world.tick(now)
    ran = 0
    for task_id in await scheduler.due(now):
        try:
            await run_wake(task_id)
            ran += 1
        except Exception:
            logger.exception("wake of task %s raised past its own failure handling", task_id)
    _last_tick = now
    return ran


async def advance_to(target: datetime) -> None:
    """Step simulated time to `target`, stopping at every earlier world reaction or due wake.

    Repeats until the clock has reached `target` and nothing is due: set the clock to the earliest
    of `target`, the world's next reaction and the scheduler's next wake; persist it; run `step`.
    Stops early, with a warning, when passes at one moment run no wake while a task stays due.

    Args:
        target: the simulated time to reach.
    """
    clock, stalled = get_clock(), 0
    while True:
        now, world = clock.now(), active_world()
        candidates = [target, await scheduler.next_due(), await world.next_due() if world else None]
        moment = max(now, min(c for c in candidates if c is not None))
        if moment > now:
            await clock.set_now(moment)
        ran = await step(moment)
        due = await scheduler.due(moment)
        if moment >= target and not due:
            return
        stalled = stalled + 1 if moment == now and ran == 0 and due else 0
        if stalled >= STALLED_PASSES:
            logger.warning("advance_to stalled at %s with tasks still due: %s", moment.isoformat(), due)
            return


def last_tick_at() -> datetime | None:
    """Return when the last `step` finished, for `GET /health`.

    Returns:
        datetime | None: the time of the last step, or None before the first.
    """
    return _last_tick
