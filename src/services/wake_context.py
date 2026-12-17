"""Gathering what one wake works from: the records it loads, the `TaskContext` tools read, and the wake
message or resume notice the agent reads (decision 77; split from `wakes.py` for size).

At the same layer as `wakes`: it may import `agents`, every other service, and the helpers.
"""

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime

from src.agents.case_agent import enabled_subagents
from src.config.settings import get_settings
from src.helpers.briefs import brief_mtime, brief_paths, read_briefs
from src.helpers.scheduler import business_days_between, merge_cadence
from src.helpers.wake_message import render_resume_notice, render_wake_message
from src.models.cases import ClientRecord
from src.models.events import CmsChanged, Event, EventType, FieldChange
from src.models.firms import Firm
from src.models.playbooks import CaseFacts
from src.models.providers import Provider
from src.models.tasks import Task, TaskContext, WakeInputs, WakeReason
from src.playbooks import Playbook, get_playbook
from src.services import documents, replica, tasks
from src.services.firms import get_firm
from src.services.providers import get_provider
from src.tools import tools_for


@dataclass(frozen=True, slots=True)
class WakeParts:
    """The records one wake loads once: the task as synced, its firm, playbook, provider and client."""

    task: Task
    firm: Firm
    playbook: Playbook
    provider: Provider | None
    client: ClientRecord


async def load_parts(task_id: str) -> WakeParts:
    """Load the task and everything a wake reads about it.

    Args:
        task_id: the task.

    Returns:
        WakeParts: the loaded records.
    """
    task = await tasks.get_task(task_id)
    provider = await get_provider(task.provider_id) if task.provider_id else None
    client = await replica.get_client((await replica.get_case(task.case_id)).client_id)
    return WakeParts(task, await get_firm(task.firm_id), get_playbook(task.playbook_id), provider, client)


async def task_context(parts: WakeParts, wake_id: str, reason: WakeReason, now: datetime) -> TaskContext:
    """Build the `TaskContext` for this wake, with the brief's mtime as it stands now.

    Args:
        parts: the loaded records.
        wake_id: the `wake_started` event id, or "" for the build before the wake starts.
        reason: why the task woke.
        now: the clock's time.

    Returns:
        TaskContext: the context, with no resume notice yet.
    """
    task, client = parts.task, parts.client
    mtime = await asyncio.to_thread(brief_mtime, get_settings().data_dir, client.id, task.id)
    return TaskContext(
        task_id=task.id,
        firm_id=task.firm_id,
        case_id=task.case_id,
        client_id=client.id,
        provider_id=task.provider_id,
        playbook_id=task.playbook_id,
        reference_code=task.reference_code,
        inputs=task.inputs,
        wake_id=wake_id,
        wake_reason=reason,
        now=now,
        brief_path=brief_paths(client.id, task.id)[1],
        brief_mtime=mtime,
        resume_notice=None,
    )


async def wake_inputs(parts: WakeParts, reason: WakeReason, pending: list[Event], now: datetime) -> WakeInputs:
    """Gather everything the wake message shows (SPEC section 9).

    Args:
        parts: the loaded records.
        reason: why the task woke.
        pending: the task's pending events at wake start: CHANGES and NEW EVENTS come from these.
        now: the clock's time.

    Returns:
        WakeInputs: the inputs for `render_wake_message` and `render_resume_notice`.
    """
    task, firm, playbook, client = parts.task, parts.firm, parts.playbook, parts.client
    case = await replica.get_case(task.case_id)
    facts = CaseFacts(client, case, parts.provider, task, playbook.Inputs.model_validate(task.inputs), now.date())
    tools = [t.name for t in tools_for(playbook.config, firm)]
    approvals = [f"{key} (firm rule)" for key, mode in firm.config.approvals.send_message.items() if mode == "approve"]
    if "pay_invoice" in tools:
        approvals.append("payments (always)")
    client_brief, task_brief = await asyncio.to_thread(read_briefs, get_settings().data_dir, client.id, task.id)
    return WakeInputs(
        task=task,
        firm=firm,
        provider=parts.provider,
        reason=reason,
        now=now,
        playbook_label=f"{playbook.config.id} v{playbook.config.version}",
        case_section=playbook.render_case_section(facts, await documents.checks_for(task.id)),
        business_days_left=business_days_between(now, task.deadline_at) if task.deadline_at else None,
        changes=_changes(pending),
        new_events=pending,
        tools=tools,
        message_kinds=list(playbook.config.message_kinds),
        subagents=enabled_subagents(playbook, firm, parts.provider),
        approval_notes=approvals,
        cadence_note=_cadence_note(parts),
        brief_path=brief_paths(client.id, task.id)[1],
        client_brief=client_brief,
        task_brief=task_brief,
    )


def _cadence_note(parts: WakeParts) -> str:
    c = merge_cadence(parts.playbook.config.cadence, parts.firm.config.cadence)
    return (
        f"first follow-up {c.first_follow_up_business_days} business days after the request, then every "
        f"{c.follow_up_interval_business_days} business day(s); wakes are at least {c.min_wait_hours:g} hours apart"
    )


def _changes(pending: list[Event]) -> list[FieldChange]:
    found = [CmsChanged.model_validate(e.payload) for e in pending if e.type == EventType.CMS_CHANGED]
    return [change for diff in found for change in diff.changes]


async def wake_message(parts: WakeParts, reason: WakeReason, pending: list[Event], now: datetime) -> str:
    """Render the full wake message for an invoke or a final wake."""
    return render_wake_message(await wake_inputs(parts, reason, pending, now))


async def with_notice(ctx: TaskContext, parts: WakeParts, pending: list[Event]) -> TaskContext:
    """Return the context with the resume notice (CHANGES and NEW EVENTS) for a resume or continue."""
    notice = render_resume_notice(await wake_inputs(parts, ctx.wake_reason, pending, ctx.now))
    return replace(ctx, resume_notice=notice)
