"""Human-in-the-loop through the CMS thread: post the pause, read the reply, remind (PRD section 13.2).

This service owns the pause: the post, `tasks.pause_event_id` and the reminder wakes. A reply's reading is stored
as a pending `reply_classified` event before any resume, so a retried wake reuses it and never classifies again.
"""

from datetime import datetime
from typing import Any

from src.agents.notices import DEFERRED_FILLER
from src.agents.reply_classifier import classify_reply
from src.clients.clock import get_clock
from src.clients.database import get_database
from src.helpers.approvals import decisions_for
from src.helpers.messages import resolve_channel
from src.helpers.scheduler import reminder_times
from src.models.agents import RunState
from src.models.events import ActionRequest, Event, EventType, ReplyClassification, ThreadPurpose
from src.models.providers import Provider
from src.models.tasks import Task, TaskStatus, WakeReason
from src.playbooks import get_playbook
from src.services import cms, events, replica, scheduler, tasks
from src.services.providers import get_provider

ASK = "Reply approve, reject with a reason, or the changes you want."


async def post_pause(task: Task, state: RunState) -> None:
    """Post the first paused action to the CMS thread and set the task to wait for the firm.

    Posts once per interrupt (key `post:<task_id>:<interrupt_id>`): the question for `ask_firm`,
    otherwise a summary of the resolved send, payment or portal submission, then "Reply approve,
    reject with a reason, or the changes you want." Records `deferred = n - 1`, sets
    `awaiting_firm`, `pause_event_id` and the first reminder wake.

    Args:
        task: the paused task.
        state: the paused run state, holding the interrupt.
    """
    if state.interrupt_id is None or state.interrupt_value is None:
        raise ValueError(f"task {task.id} has no interrupt to post")
    actions = state.interrupt_value["action_requests"]
    allowed = {c["action_name"]: c["allowed_decisions"] for c in state.interrupt_value["review_configs"]}
    head = ActionRequest(
        name=actions[0]["name"], args=actions[0]["args"], allowed_decisions=allowed[actions[0]["name"]]
    )
    purpose: ThreadPurpose = "question" if head.name == "ask_firm" else "approval"
    if head.name == "ask_firm":
        text = f"{task.reference_code}: the agent asks: {head.args.get('question')}"
    else:
        text = f"{task.reference_code}: approval needed.\n{await _summary(task, head)}\n\n{ASK}"
    key = f"post:{task.id}:{state.interrupt_id}"
    meta: dict[str, Any] = {"interrupt_id": state.interrupt_id, "action": head, "deferred": len(actions) - 1}
    pause_id = await cms.post_to_thread(task, purpose, text, key, **meta)
    async with get_database().transaction():
        await tasks.set_status(task.id, TaskStatus.AWAITING_FIRM)
        await get_database().execute("UPDATE tasks SET pause_event_id = ? WHERE id = ?", (pause_id, task.id))
        await schedule_next_reminder(task, get_clock().now(), 0)


async def _summary(task: Task, action: ActionRequest) -> str:
    args = action.args
    provider = await get_provider(task.provider_id) if task.provider_id else None
    if action.name == "pay_invoice":
        payee = provider.name if provider else "the provider"
        return f"Pay {args.get('amount')} to {payee} on invoice {args.get('invoice_ref')}. Note: {args.get('note')}"
    if action.name == "task":
        where = f"{provider.name}'s portal ({provider.portal_url})" if provider else "the provider's portal"
        return f"Submit a records request on {where}. The portal agent receives:\n{args.get('description')}"
    if action.name != "send_message":
        return f"{action.name}: {args}"
    return await _send_summary(task, args, provider)


async def _send_summary(task: Task, args: dict[str, Any], provider: Provider | None) -> str:
    kind = get_playbook(task.playbook_id).config.message_kinds.get(str(args.get("kind")))
    case = await replica.get_case(task.case_id)
    requested = args.get("channel")
    channel = resolve_channel(kind, provider, requested if isinstance(requested, str) else None) if kind else "email"
    if kind is not None and kind.to == "client":
        name, address = "the client", (await replica.get_client(case.client_id)).email
    else:
        name = provider.name if provider else "the provider"
        address = {"email": provider.email, "fax": provider.fax}.get(channel) if provider else None
    if kind is None or kind.attach == "none":
        attached = "none"
    elif kind.attach == "provider_form" or (provider and provider.required_form):
        attached = str(args.get("form_name") or (provider.required_form if provider else ""))
    else:
        attached = case.hipaa_release.doc_ref if case.hipaa_release else "HIPAA release (none on file)"
    return (
        f"Send {args.get('kind')} by {channel} to {name} <{address or 'no address on file'}>.\n"
        f"Subject: {args.get('subject')}\nAttachments: {attached}\n\n{args.get('body')}"
    )


async def resolve_reply(task: Task, state: RunState, pause: Event, reply: Event | None) -> list[dict[str, Any]] | None:
    """Turn a staff reply into resume decisions, storing the reading first.

    For `ask_firm` the reply text is the `respond` message, verbatim. Otherwise the reply is
    classified; the decision must be allowed for the head action, and an edit replaces only
    `subject` and `body` (A4). In one transaction the reply is marked done and `reply_classified`
    is written as pending. With `reply` None the stored reading for this interrupt is reused. An
    unclear reply gets one clarifying post, both events are marked done, and the task keeps waiting.

    Args:
        task: the paused task.
        state: the paused run state, holding the interrupt.
        pause: the `thread_posted` event of the pause.
        reply: the staff `thread_reply`, or None to reuse a stored reading.

    Returns:
        list[dict[str, Any]] | None: the decisions from `decisions_for`, or None when the reply is unclear.
    """
    if state.interrupt_value is None:
        raise ValueError(f"task {task.id} is not paused; no reply to resolve")
    if reply is None:
        stored = [e for e in await events.pending(task.id) if e.type == EventType.REPLY_CLASSIFIED]
        if not stored:
            raise KeyError(f"no stored reply reading for task {task.id} interrupt {state.interrupt_id}")
        return decisions_for(stored[-1].payload["head"], state.interrupt_value, DEFERRED_FILLER)
    action = ActionRequest.model_validate(pause.payload["action"])
    text = str(reply.payload.get("text", ""))
    reading: ReplyClassification | None = None
    if action.name == "ask_firm":
        head: dict[str, Any] | None = {"type": "respond", "message": text}
    else:
        reading = await classify_reply(text, action)
        head = head_decision(reading, action)
    payload = {"reply_event_id": reply.id, "interrupt_id": state.interrupt_id, "head": head, "reading": reading}
    if head is None:
        question = (
            reading.clarification if reading else None
        ) or f"Please reply with one of {action.allowed_decisions}."
        await cms.post_to_thread(task, "question", f"{task.reference_code}: {question}", f"clarify:{reply.id}")
    async with get_database().transaction():
        await events.mark_done([reply.id])
        await events.append(
            EventType.REPLY_CLASSIFIED,
            firm_id=task.firm_id,
            task_id=task.id,
            direction="internal",
            payload=payload,
            dedupe_key=f"classified:{reply.id}",
            status="pending" if head else "done",
        )
    if head is None:
        await schedule_next_reminder(task, pause.created_at, await reminders_sent(task, pause))
        return None
    return decisions_for(head, state.interrupt_value, DEFERRED_FILLER)


def head_decision(reading: ReplyClassification, action: ActionRequest) -> dict[str, Any] | None:
    """Turn a reading into the decision for the head action; None when unclear or not allowed.

    Args:
        reading: the classifier's output.
        action: the action staff were shown, with its allowed decisions.

    Returns:
        dict[str, Any] | None: an approve, reject or edit decision, or None.
    """
    if not reading.clear or reading.decision not in action.allowed_decisions:
        return None
    if reading.decision == "approve":
        return {"type": "approve"}
    if reading.decision == "reject":
        return {"type": "reject", "message": reading.message or "Rejected by staff without a reason."}
    edited = {**action.args, **{k: v for k, v in (("subject", reading.subject), ("body", reading.body)) if v}}
    return {"type": "edit", "edited_action": {"name": action.name, "args": edited}}


async def reminders_sent(task: Task, pause: Event) -> int:
    """Count the reminders posted since the pause post."""
    later = await events.since(task.id, pause.id, direction="out")
    return sum(e.type == EventType.THREAD_POSTED and e.payload.get("purpose") == "reminder" for e in later)


async def remind(task: Task, pause: Event) -> None:
    """Post a reminder for an unanswered pause and set the next reminder wake.

    After the third reminder the next wake is the deadline (decision 50).

    Args:
        task: the waiting task.
        pause: the `thread_posted` event of the pause.
    """
    sent = await reminders_sent(task, pause) + 1
    text = f"{task.reference_code}: reminder {sent}: the agent is still waiting for your reply above."
    await cms.post_to_thread(task, "reminder", text, f"remind:{task.id}:{pause.id}:{sent}")
    await schedule_next_reminder(task, pause.created_at, sent)


async def schedule_next_reminder(task: Task, paused_at: datetime, sent: int) -> None:
    """Set the wake for the next reminder, or the deadline once every reminder has gone (clamped to it)."""
    times = reminder_times(paused_at)
    at, reason = (times[sent], WakeReason.REMINDER) if sent < len(times) else (task.deadline_at, WakeReason.DEADLINE)
    if at is not None and task.deadline_at is not None and at > task.deadline_at:
        at, reason = task.deadline_at, WakeReason.DEADLINE
    await scheduler.set_wake(task.id, at, reason if at else None)
