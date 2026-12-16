"""The scenario runner: the demo and the proof (PRD section 18, SPEC section 18).

Wipes `var/` and seeds, runs the app in process with `RUN_WORKER=false`, drives `advance_to`
towards each next due item, applies `restart_at`, then checks the scenario's expect block and the
global invariants, printing PASS, FAIL or WARN per line.

Run: `uv run python scripts/demo.py --scenario s1 [--keep]`.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integrations.scenarios import Scenario  # noqa: E402
from src.models.common import StrictModel  # noqa: E402


class CheckResult(StrictModel):
    """One printed line: a hard check fails the run, a soft one only warns."""

    name: str
    level: str
    passed: bool
    detail: str


async def run_scenario(scenario_id: str, scenario: Scenario, *, keep: bool) -> list[CheckResult]:
    """Run one scenario to completion and check it.

    Aborts after 3 consecutive `wake_failed` events and prints the timeline with trace ids.

    Args:
        scenario_id: the id in `seed/scenarios.yaml`, such as "s1_alpha_approval_edit".
        scenario: the loaded scenario.
        keep: keep `var/` afterwards for inspection.

    Returns:
        list[CheckResult]: every check, hard and soft.
    """
    ...


async def check_invariants() -> list[CheckResult]:
    """Check the six global hard invariants against `stubs.db` and the event log.

    Returns:
        list[CheckResult]: one result per invariant.
    """
    ...


def print_report(results: list[CheckResult]) -> bool:
    """Print PASS, FAIL or WARN per line and a summary.

    Args:
        results: the checks.

    Returns:
        bool: True when every hard check passed.
    """
    ...


def main(argv: list[str]) -> int:
    """Parse `--scenario` and `--keep`, run the scenario, print the report.

    Args:
        argv: command-line arguments without the program name.

    Returns:
        int: the exit code, 0 when every hard check passed.
    """
    ...


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
