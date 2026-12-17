"""The scenario runner: the demo and the proof (PRD section 18, SPEC section 18).

Wipes the data folder, starts the app in process with `RUN_WORKER=false`, applies the scenario's firm
overrides, creates the CMS task as staff would, binds the stub world to the new task, then drives
`advance_to` towards each next due item (a wake or a world reaction), printing the timeline as it goes.
`restart_at: [first_pause]` stops and starts every client at the first pause. Afterwards it checks the
expect block and the six global invariants and prints PASS, FAIL or WARN per line. A run aborts after 3
consecutive `wake_failed`. A portal scenario is skipped, not failed, when no browser starts.

Run: `uv run python scripts/demo.py --scenario s1 [--keep]` (a full id, a prefix, or "all").
"""

import argparse
import asyncio
import os
import shutil
import sys
from datetime import timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
os.environ["RUN_WORKER"] = "false"  # the runner drives the clock; a worker would race it
os.environ.setdefault("LOG_LEVEL", "WARNING")

import httpx  # noqa: E402

from integrations.actors import WorldBinding  # noqa: E402
from integrations.scenarios import Scenario, load_scenarios  # noqa: E402
from integrations.store import get_store  # noqa: E402
from integrations.world import World, load_world  # noqa: E402
from scripts.demo_data import CheckResult, collect  # noqa: E402
from scripts.demo_expect import check_expect  # noqa: E402
from scripts.demo_invariants import check_invariants  # noqa: E402
from scripts.demo_setup import SEED, SkipScenario, apply_overrides, intake, portal_listener  # noqa: E402
from scripts.demo_timeline import failure_streak, print_report, timeline_line  # noqa: E402
from src.clients.clock import get_clock  # noqa: E402
from src.config.settings import get_settings  # noqa: E402
from src.main import app  # noqa: E402
from src.models.tasks import OPEN, TaskStatus  # noqa: E402
from src.services import events, scheduler, tasks  # noqa: E402
from src.worker import advance_to  # noqa: E402

MAX_DAYS = 45
"""A run stops this many simulated days after intake; the 30-day cap ends every task before it."""
ABORT_AFTER = 3
STALL_PASSES = 3
"""Passes at one moment that write no event before the run counts as stalled."""


class Run:
    """One scenario run's state across restarts."""

    def __init__(self, scenario: Scenario) -> None:
        """Start a run with no task yet."""
        self.scenario = scenario
        self.task_id = ""
        self.binding: WorldBinding | None = None
        self.last_event = ""
        self.restarts = 0


async def run_scenario(scenario_id: str, scenario: Scenario, *, keep: bool) -> list[CheckResult]:
    """Run one scenario to completion and check it.

    Args:
        scenario_id: the id in `seed/scenarios.yaml`, such as "s1_alpha_approval_edit".
        scenario: the loaded scenario.
        keep: keep the data folder afterwards for inspection.

    Returns:
        list[CheckResult]: every check, hard and soft.
    """
    data_dir, run = get_settings().data_dir, Run(scenario)
    segments = 2 if "first_pause" in scenario.restart_at else 1
    _wipe(data_dir)
    try:
        for segment in range(segments):
            last = segment == segments - 1
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://world.local") as http,
                portal_listener(app, scenario),
            ):
                world = await _start(run, http)
                ended = await _drive(run, world, until_pause=not last)
                if last or ended != "paused":
                    return await _checks(run, ended)
            run.restarts += 1
            print(f"  {'-' * 20} restart at the first pause: every client stopped and started {'-' * 20}")
        raise RuntimeError(f"scenario {scenario_id} ran no segment")
    finally:
        if not keep:
            _wipe(data_dir)


async def _start(run: Run, http: httpx.AsyncClient) -> World:
    """Apply the firm overrides, load the world, create the task on the first start, and bind the world."""
    await apply_overrides(run.scenario)
    world = load_world(run.scenario, get_store(), http)
    if run.binding is None:
        run.task_id, run.binding = await intake(run.scenario, http)
    world.bind(run.binding)
    return world


async def _drive(run: Run, world: World, *, until_pause: bool) -> str:
    """Advance to each next due wake or reaction until the task ends, pauses (when asked) or stalls.

    Returns:
        str: why it stopped: finished, paused, aborted, idle, stalled or time limit.
    """
    start, idle = (await tasks.get_task(run.task_id)).created_at, 0
    while True:
        moved = await _print_new(run)
        task = await tasks.get_task(run.task_id)
        if failure_streak(await events.timeline(run.task_id)) >= ABORT_AFTER:
            print(f"  ABORT: {ABORT_AFTER} consecutive wake_failed; the timeline above has the trace ids")
            return "aborted"
        if until_pause and task.status == TaskStatus.AWAITING_FIRM:
            return "paused"
        if task.status not in OPEN and await world.pending() == 0:
            return "finished"
        due = [d for d in (await scheduler.next_due(), await world.next_due()) if d is not None]
        if not due:
            return "idle"
        target = max(min(due), get_clock().now())
        if target > start + timedelta(days=MAX_DAYS):
            return "time limit"
        idle = idle + 1 if target == get_clock().now() and not moved else 0
        if idle > STALL_PASSES:
            return "stalled"
        await advance_to(target)


async def _print_new(run: Run) -> bool:
    """Print the task's events written since the last call; True when there were any."""
    fresh = await events.since(run.task_id, run.last_event)
    for event in fresh:
        print(timeline_line(event))
    if fresh:
        run.last_event = fresh[-1].id
    return bool(fresh)


async def _checks(run: Run, ended: str) -> list[CheckResult]:
    data = await collect(run.task_id, run.restarts)
    results = [CheckResult(name="run ended", level="hard", passed=ended == "finished", detail=ended)]
    if "first_pause" in run.scenario.restart_at:
        detail = f"{run.restarts} restart(s)"
        results.append(
            CheckResult(name="restart at first_pause", level="hard", passed=run.restarts == 1, detail=detail)
        )
    expect = run.scenario.expect
    return results + check_expect(data, expect.hard, expect.soft) + await check_invariants(data)


def _wipe(path: Path) -> None:
    """Delete the data folder; refuse the repository, its parents or a drive root."""
    resolved = path.resolve()
    if resolved in (REPO_ROOT, *REPO_ROOT.parents) or resolved == Path(resolved.anchor):
        raise RuntimeError(f"refusing to delete {resolved}: DATA_DIR must be a data folder")
    if resolved.exists():
        shutil.rmtree(resolved)


async def _run_all(chosen: dict[str, Scenario], keep: bool) -> bool:
    ok = True
    for scenario_id, scenario in chosen.items():
        print(f"== {scenario_id}: {scenario.title}")
        try:
            ok = print_report(scenario_id, await run_scenario(scenario_id, scenario, keep=keep)) and ok
        except SkipScenario as skipped:
            print(f"  SKIP {scenario_id}: {skipped}")
    return ok


def main(argv: list[str]) -> int:
    """Parse `--scenario` and `--keep`, run the scenarios, print the reports.

    Args:
        argv: command-line arguments without the program name.

    Returns:
        int: the exit code, 0 when every hard check passed.
    """
    parser = argparse.ArgumentParser(description="Run scripted scenarios and check them.")
    parser.add_argument("--scenario", required=True, help='a scenario id, a prefix such as "s1", or "all"')
    parser.add_argument("--keep", action="store_true", help="keep the data folder after the run")
    args = parser.parse_args(argv)
    scenarios = load_scenarios(SEED / "scenarios.yaml")
    chosen = {k: v for k, v in scenarios.items() if args.scenario in ("all", k) or k.startswith(f"{args.scenario}_")}
    if not chosen:
        parser.error(f"no scenario matches {args.scenario!r}; known: {', '.join(scenarios)}")
    return 0 if asyncio.run(_run_all(chosen, args.keep)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
