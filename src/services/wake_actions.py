"""What each kind of wake does once it has started: the dispatch table of `run_wake` (PRD section 10.4).

Split from `wakes.py` for size (decision 77): `wakes.py` owns the wake's start, finish and failure,
this module the action between them and what follows an agent run.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal

from src.agents.case_agent import CaseAgent, build_case_agent, resume, run_state, start
from src.agents.notices import CLOSED_NOTE, DEADLINE_NOTE, final_wake_line, staff_edited, terminate_filler
from src.clients.database import get_database
from src.config.settings import REMINDER_BUSINESS_DAYS
from src.helpers.approvals import decisions_for
from src.helpers.scheduler import add_business_days, clamp_wake, merge_cadence
from src.helpers.wakes import is_staff_reply_after
from src.models.agents import RunState
from src.models.events import Event, EventType
from src.models.tasks import TaskContext, TaskStatus, WakeAction, WakeKind, WakeReason
from src.services import approvals, events, scheduler, tasks, wake_context
from src.services.wake_context import WakeParts

Ended = Literal["finished", "paused", "submitted", "cancelled", "idle"]


@dataclass
class Wake:
    """One running wake: what was planned, and what the dispatch consumed."""

    parts: WakeParts
    agent: CaseAgent
    state: RunState
    action: WakeAction
    pending: list[Event]
    pause: Event | None
    ctx: TaskContext
    prior_wake_at: datetime | None
    consumed: list[str] = field(default_factory=list)


def _pause(wake: Wake) -> Event:
    if wake.pause is None:
        raise RuntimeError(f"{wake.action.kind} planned for task {wake.parts.task.id} without a pause post")
    return wake.pause


async def _post_pause(wake: Wake) -> Ended:
    await approvals.post_pause(wake.parts.task, wake.state)
    return "paused"


async def _remind(wake: Wake) -> Ended:
    await approvals.remind(wake.parts.task, _pause(wake))
    return "paused"


async def _idle(wake: Wake) -> Ended:
    await approvals.schedule_next_reminder(wake.parts.task, _pause(wake).created_at, len(REMINDER_BUSINESS_DAYS))
    return "idle"


async def _invoke(wake: Wake) -> Ended:
    message = await wake_context.wake_message(wake.parts, wake.action.reason, wake.pending, wake.ctx.now)
    skill = wake.parts.playbook.config.skill
    await start(wake.agent, wake.ctx, message, pin=None if skill in wake.state.pinned_skills else skill)
    wake.consumed = [e.id for e in wake.pending]
    return await _after_run(wake)


async def _continue(wake: Wake) -> Ended:
    wake.ctx = await wake_context.with_notice(wake.ctx, wake.parts, wake.pending)
    await resume(wake.agent, wake.ctx, None)
    wake.consumed = [e.id for e in wake.pending]
    return await _after_run(wake)


async def _resume_reply(wake: Wake) -> Ended:
    task, pause = wake.parts.task, _pause(wake)
    replies = [e for e in wake.pending if is_staff_reply_after(e, pause)]
    reply = None if wake.action.classified_event_id or not replies else replies[-1]
    decisions = await approvals.resolve_reply(task, wake.state, pause, reply)
    if decisions is None:
        return "paused"
    await tasks.set_status(task.id, TaskStatus.ACTIVE)
    others = [e for e in wake.pending if e.type != EventType.REPLY_CLASSIFIED and e != reply]
    wake.ctx = await wake_context.with_notice(wake.ctx, wake.parts, others)
    edit_note = _staff_edit_note(pause, decisions[0])
    if edit_note:
        wake.ctx = replace(wake.ctx, resume_notice="\n\n".join(filter(None, [wake.ctx.resume_notice, edit_note])))
    await resume(wake.agent, wake.ctx, decisions)
    readings = [e.id for e in await events.pending(task.id) if e.type == EventType.REPLY_CLASSIFIED]
    wake.consumed = [e.id for e in others] + readings
    return await _after_run(wake)


def _staff_edit_note(pause: Event, head: dict[str, Any]) -> str | None:
    """The C4 notice when staff edited the shown action: which arguments changed, as they went out."""
    if head.get("type") != "edit":
        return None
    shown = pause.payload.get("action", {}).get("args", {})
    edited = head["edited_action"]["args"]
    changed = {k: v for k, v in edited.items() if shown.get(k) != v}
    return staff_edited(head["edited_action"]["name"], changed) if changed else None


async def _terminate(wake: Wake) -> Ended:
    """Closure or deadline: settle a paused run, run a brief-only final wake, then cancel or submit."""
    parts, closed = wake.parts, wake.action.kind == WakeKind.TERMINATE_CLOSED
    note = CLOSED_NOTE if closed else DEADLINE_NOTE
    if wake.state.kind == "paused" and wake.state.interrupt_value is not None:
        filler = terminate_filler(note)
        await resume(wake.agent, wake.ctx, decisions_for(None, wake.state.interrupt_value, filler))
    final = await build_case_agent(
        wake.ctx, firm=parts.firm, playbook=parts.playbook, provider=parts.provider, final_wake=True
    )
    message = await wake_context.wake_message(parts, wake.action.reason, wake.pending, wake.ctx.now)
    await start(final, wake.ctx, f"{message}\n\n{final_wake_line(note)}", pin=None)
    wake.consumed = [e.id for e in wake.pending]
    task = await tasks.get_task(parts.task.id)
    if closed:
        async with get_database().transaction():
            await tasks.set_status(task.id, TaskStatus.CANCELLED)
            await scheduler.set_wake(task.id, None, None)
        return "cancelled"
    if task.status != TaskStatus.SUBMITTED:
        progress = parts.playbook.Progress.model_validate(task.progress)
        await tasks.submit_by_code(task, parts.playbook.deadline_outcome(task, progress))
    return "submitted"


async def _after_run(wake: Wake) -> Ended:
    task = await tasks.get_task(wake.parts.task.id)
    if task.status == TaskStatus.SUBMITTED:
        return "submitted"
    state = await run_state(wake.agent, task.id)
    if state.kind == "paused":
        await approvals.post_pause(task, state)
        return "paused"
    timers = await events.since(task.id, wake.ctx.wake_id, direction="internal")
    if not any(e.type == EventType.TIMER_SET and e.payload.get("wake_id") == wake.ctx.wake_id for e in timers):
        now = wake.ctx.now
        if wake.prior_wake_at is not None and wake.prior_wake_at > now:
            await scheduler.set_wake(task.id, wake.prior_wake_at, task.wake_reason or WakeReason.TIMER)
        else:
            cadence = merge_cadence(wake.parts.playbook.config.cadence, wake.parts.firm.config.cadence)
            requested = add_business_days(now, cadence.follow_up_interval_business_days)
            await scheduler.set_wake(task.id, clamp_wake(requested, now, cadence, task.deadline_at), WakeReason.TIMER)
    return "finished"


DISPATCH: dict[WakeKind, Callable[[Wake], Awaitable[Ended]]] = {
    WakeKind.TERMINATE_CLOSED: _terminate,
    WakeKind.TERMINATE_DEADLINE: _terminate,
    WakeKind.POST_PAUSE: _post_pause,
    WakeKind.RESUME_REPLY: _resume_reply,
    WakeKind.REMIND: _remind,
    WakeKind.CONTINUE: _continue,
    WakeKind.INVOKE: _invoke,
    WakeKind.IDLE: _idle,
}
