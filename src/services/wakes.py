"""One wake of one task: sync, plan, start, dispatch, finish (PRD section 10.4).

A dispatcher over `WakeKind`. The dispatch runs under `asyncio.timeout(WAKE_TIMEOUT_SECONDS)`; a
failure leaves the events pending and schedules a retry with backoff, and after
`MAX_CONSECUTIVE_FAILURES` code posts an alert. What the wake reads is gathered by `wake_context.py`;
what each kind of wake does is `wake_actions.py`.
"""

import asyncio
import logging
from dataclasses import replace
from datetime import datetime

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.exceptions import ModelRefusalError
from langchain_core.messages.ai import UsageMetadata

from src.agents.case_agent import build_case_agent, run_state, thread_messages
from src.agents.prompts import PROMPT_VERSION
from src.clients.clock import get_clock
from src.clients.database import get_database
from src.config.errors import IntegrationError
from src.config.settings import MAX_CONSECUTIVE_FAILURES, WAKE_TIMEOUT_SECONDS, get_settings
from src.config.telemetry import wake_span
from src.helpers.briefs import brief_mtime
from src.helpers.scheduler import add_business_days, clamp_wake, merge_cadence
from src.helpers.wakes import agent_note, plan_wake
from src.models.events import EventType
from src.models.tasks import TaskStatus, WakeAction, WakeOutcome, WakeReason
from src.playbooks import get_playbook
from src.services import approvals, cms, events, intake, scheduler, tasks, wake_context
from src.services.firms import get_firm
from src.services.wake_actions import DISPATCH, Ended, Wake
from src.services.wake_context import WakeParts

logger = logging.getLogger(__name__)


async def run_wake(task_id: str) -> WakeOutcome:
    """Run one wake end to end.

    1. Sync with the CMS. 2. Build the agent, read the run state, plan the action. 3. In one
    transaction: `wake_started`, the lease, `new` to `active`. 4. Dispatch: terminate, post the
    pause, resume on a reply, remind, continue, or invoke with the wake message. 5. After an agent
    run, post a new pause or set the default wake if the agent set none. 6. In one transaction:
    events done, `wake_finished` (with the wake's tokens per model, decision 95), failures cleared; then the
    digest post.

    Args:
        task_id: the due task.

    Returns:
        WakeOutcome: how the wake ended and when the task wakes next.
    """
    now = get_clock().now()
    action: WakeAction | None = None
    try:
        await intake.sync_from_cms(await tasks.get_task(task_id))
        parts = await wake_context.load_parts(task_id)
        ctx = await wake_context.task_context(parts, "", parts.task.wake_reason or WakeReason.TIMER, now)
        agent = await build_case_agent(ctx, firm=parts.firm, playbook=parts.playbook, provider=parts.provider)
        state, pending = await run_state(agent, task_id), await events.pending(task_id)
        pause = await events.get_event(parts.task.pause_event_id) if parts.task.pause_event_id else None
        sent = await approvals.reminders_sent(parts.task, pause) if pause else 0
        action = plan_wake(parts.task, state, pending, pause, sent, now)
        wake_id, prior = await _start(parts, action, now)
        wake = Wake(
            parts, agent, state, action, pending, pause, replace(ctx, wake_id=wake_id, wake_reason=action.reason), prior
        )
        with wake_span(task_id, wake_id, action.reason.value) as trace_id, get_usage_metadata_callback() as usage:
            async with asyncio.timeout(WAKE_TIMEOUT_SECONDS):
                ended = await DISPATCH[action.kind](wake)
        return await _finish(wake, ended, trace_id, usage.usage_metadata)
    except ModelRefusalError as exc:
        return await _model_refused(task_id, action, exc, now)
    except Exception as exc:
        return await _fail(task_id, action, exc, now)


async def _start(parts: WakeParts, action: WakeAction, now: datetime) -> tuple[str, datetime | None]:
    task = parts.task
    async with get_database().transaction():
        prior = await scheduler.lease(task.id, now)
        payload = {
            "reason": action.reason,
            "action": action.kind,
            "prior_next_wake_at": prior,
            "prompt_version": PROMPT_VERSION,
        }
        started = await events.append(
            EventType.WAKE_STARTED, firm_id=task.firm_id, task_id=task.id, direction="internal", payload=payload
        )
        if task.status == TaskStatus.NEW:
            await tasks.set_status(task.id, TaskStatus.ACTIVE)
    if started is None:
        raise RuntimeError(f"wake_started for task {task.id} was not stored")
    return started.id, prior


async def _finish(wake: Wake, ended: Ended, trace_id: str | None, usage: dict[str, UsageMetadata]) -> WakeOutcome:
    task = await tasks.get_task(wake.parts.task.id)
    mtime = await asyncio.to_thread(brief_mtime, get_settings().data_dir, wake.ctx.client_id, task.id)
    payload = {
        "wake_id": wake.ctx.wake_id,
        "action": wake.action.kind,
        "ended": ended,
        "next_wake_at": task.next_wake_at,
        "trace_id": trace_id,
        "notice_added": wake.ctx.resume_notice is not None,
        "brief_updated": mtime != wake.ctx.brief_mtime,
        "agent_note": agent_note(await thread_messages(wake.agent, task.id), wake.ctx.wake_id),
        "usage": {model: _tokens(used) for model, used in usage.items()},
    }
    async with get_database().transaction():
        await events.mark_done(wake.consumed)
        await events.append(
            EventType.WAKE_FINISHED, firm_id=task.firm_id, task_id=task.id, direction="internal", payload=payload
        )
        await scheduler.reset_failures(task.id)
        await events.rearm_after(task.id, wake.ctx.wake_id)
    try:
        await cms.post_digest(task, wake.ctx.wake_id, wake.parts.playbook)
    except IntegrationError:
        logger.exception("digest post for task %s wake %s failed; the wake itself finished", task.id, wake.ctx.wake_id)
    logger.info(
        "wake %s of task %s: %s -> %s, next %s", wake.ctx.wake_id, task.id, wake.action.kind, ended, task.next_wake_at
    )
    return WakeOutcome(
        task_id=task.id, action=wake.action.kind, ended=ended, next_wake_at=task.next_wake_at, trace_id=trace_id
    )


def _tokens(used: UsageMetadata) -> dict[str, int]:
    """One model's tokens in this wake (case agent, sub-agents and classifier), so cost needs no tracing server."""
    details = used.get("input_token_details") or {}
    return {
        "input": used["input_tokens"],
        "output": used["output_tokens"],
        "cache_read": details.get("cache_read") or 0,
        "cache_write": details.get("cache_creation") or 0,
    }


async def _fail(task_id: str, action: WakeAction | None, exc: Exception, now: datetime) -> WakeOutcome:
    """Record a failed wake: `wake_failed`, the backoff retry, and an alert after too many in a row."""
    logger.exception("wake of task %s failed (%s)", task_id, action.kind if action else "before planning")
    task = await tasks.get_task(task_id)
    payload = {"action": action.kind if action else None, "error": f"{type(exc).__name__}: {exc}"}
    failed = await events.append(
        EventType.WAKE_FAILED, firm_id=task.firm_id, task_id=task_id, direction="internal", payload=payload
    )
    count = await scheduler.mark_failure(task_id, now)
    if count >= MAX_CONSECUTIVE_FAILURES and failed is not None:
        text = (
            f"{task.reference_code}: the agent failed {count} wakes in a row ({type(exc).__name__}). "
            "It retries next business day; someone may need to look at this task."
        )
        try:
            await cms.post_to_thread(task, "alert", text, f"alert:{task_id}:{failed.id}")
        except IntegrationError:
            logger.exception("failure alert for task %s could not be posted", task_id)
    return WakeOutcome(
        task_id=task_id, action=action.kind if action else None, ended="failed", next_wake_at=None, trace_id=None
    )


async def _model_refused(task_id: str, action: WakeAction | None, exc: ModelRefusalError, now: datetime) -> WakeOutcome:
    """A model refusal is not retryable: record it, tell the firm once, and keep the task on its cadence (R3)."""
    logger.warning("model refused in wake of task %s (%s): %s", task_id, action.kind if action else "unplanned", exc)
    task = await tasks.get_task(task_id)
    payload = {"action": action.kind if action else None, "error": f"model refusal: {exc}", "retried": False}
    failed = await events.append(
        EventType.WAKE_FAILED, firm_id=task.firm_id, task_id=task_id, direction="internal", payload=payload
    )
    firm, playbook = await get_firm(task.firm_id), get_playbook(task.playbook_id)
    cadence = merge_cadence(playbook.config.cadence, firm.config.cadence)
    at = clamp_wake(add_business_days(now, cadence.follow_up_interval_business_days), now, cadence, task.deadline_at)
    await scheduler.set_wake(task_id, at, WakeReason.TIMER)
    text = (
        f"{task.reference_code}: the model declined to continue this task. Someone may need to look at it; "
        f"the agent tries again on {at:%a %d %b}."
    )
    await cms.post_to_thread(task, "alert", text, f"refusal:{task_id}:{failed.id if failed else now.isoformat()}")
    return WakeOutcome(
        task_id=task_id, action=action.kind if action else None, ended="failed", next_wake_at=at, trace_id=None
    )
