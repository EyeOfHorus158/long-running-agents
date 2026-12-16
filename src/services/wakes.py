"""One wake of one task: sync, plan, start, dispatch, finish (PRD section 10.4).

A dispatcher over `WakeKind`. Everything after the start runs under
`asyncio.timeout(WAKE_TIMEOUT_SECONDS)`; a failure leaves the events pending and schedules a retry
with backoff, and after `MAX_CONSECUTIVE_FAILURES` code posts an alert.
"""

from src.models.tasks import WakeOutcome


async def run_wake(task_id: str) -> WakeOutcome:
    """Run one wake end to end.

    1. Sync with the CMS. 2. Build the agent, read the run state, plan the action. 3. In one
    transaction: `wake_started`, the lease, `new` to `active`. 4. Dispatch: terminate, post the
    pause, resume on a reply, remind, continue, or invoke with the wake message. 5. After an agent
    run, post a new pause or set the default wake if the agent set none. 6. In one transaction:
    events done, `wake_finished`, failures cleared; then the digest post.

    Args:
        task_id: the due task.

    Returns:
        WakeOutcome: how the wake ended and when the task wakes next.
    """
    ...
