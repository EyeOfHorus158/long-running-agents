"""Outbound sends and calls. Inbound mail is `inbound.py` (decision 69).

Recipients come only from the provider directory or the client's CMS email, chosen by the message
kind (A13). The model never supplies an address.
"""

import asyncio
import base64
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from integrations.dto import CallTranscript, OutboundMessage
from src.clients.clock import get_clock
from src.clients.integrations import get_integrations
from src.config.errors import GuardError
from src.config.settings import get_settings
from src.helpers.ids import doc_id_for
from src.helpers.messages import resolve_channel, send_key
from src.models.cms import FreshFacts
from src.models.events import CallPlaced, EventType, MessageSent
from src.models.messages import Attachment, OutboundDraft, SendReceipt
from src.models.playbooks import MessageKind
from src.models.providers import Provider
from src.models.tasks import Task, TaskContext
from src.playbooks import get_playbook
from src.services import cms, documents, events, tasks
from src.services.cms import RecheckNeed
from src.services.firms import get_firm
from src.services.providers import get_provider


async def send(ctx: TaskContext, draft: OutboundDraft) -> SendReceipt:
    """Send one message for the task (PRD section 11, `send_message`).

    Checks the kind is declared and any `requires_prior` kind was sent, re-checks the CMS, resolves
    the recipient, attaches per the kind's policy, adds the reference code, sends once per key,
    writes `message_sent`, and records progress only when the send is new. A kind that attaches the
    provider's form goes to the client through e-sign.

    Raises:
        GuardError: when a guard refuses the send.
    """
    task = await tasks.get_task(ctx.task_id)
    kinds = get_playbook(task.playbook_id).config.message_kinds
    kind = kinds.get(draft.kind)
    if kind is None:
        raise GuardError(f"unknown message kind {draft.kind!r}", f"use one of {sorted(kinds)}")
    if kind.requires_prior and not await events.latest(task.id, EventType.MESSAGE_SENT, kind=kind.requires_prior):
        raise GuardError(f"a {draft.kind} needs a {kind.requires_prior} first", f"send the {kind.requires_prior} first")
    provider = await get_provider(task.provider_id) if task.provider_id else None
    fresh = await cms.recheck(task, _needs(kind, provider))
    channel = resolve_channel(kind, provider, draft.channel)
    recipient, recipient_name = _recipient(kind, channel, provider, fresh)
    files = await documents.attachments_for(task, kind, provider, draft.form_name)
    key = send_key(task.id, draft.kind, channel, [doc_id_for(c) for _, c in files], get_clock().now().date())
    if channel == "esign":
        message_id = await get_integrations().bundle.esign.request_signature(
            recipient, draft.form_name or "", files[0][1], key
        )
        thread_id = None
    else:
        message_id, thread_id = await _deliver(task, draft, channel, recipient, files, key)
    sent = MessageSent(
        kind=draft.kind,
        channel=channel,
        recipient=recipient,
        recipient_name=recipient_name,
        subject=draft.subject,
        attachments=[name for name, _ in files],
        message_id=message_id,
        thread_id=thread_id,
        idempotency_key=key,
    )
    made = await events.append(
        EventType.MESSAGE_SENT, firm_id=task.firm_id, task_id=task.id, direction="out", payload=sent, dedupe_key=key
    )
    if made is not None:
        await tasks.record_progress(task.id, **_progress_for(draft.kind, channel, thread_id, get_clock().now()))
    return SendReceipt(
        message_id=message_id,
        thread_id=thread_id,
        recipient=recipient,
        attachments=sent.attachments,
        idempotency_key=key,
        duplicate=made is None,
    )


def _needs(kind: MessageKind, provider: Provider | None) -> set[RecheckNeed]:
    needs: set[RecheckNeed] = {"task_open", "matter_client"}
    needs.add("provider" if kind.to == "provider" else "client_email")
    if kind.attach == "release_or_required_form" and not (provider and provider.required_form):
        needs.add("release")
    return needs


def _recipient(kind: MessageKind, channel: str, provider: Provider | None, fresh: FreshFacts) -> tuple[str, str]:
    if kind.to == "client":
        if fresh.contact is None or not fresh.contact.email:
            raise GuardError("the client has no email address in the CMS", "ask the firm for it with ask_firm")
        return fresh.contact.email, fresh.contact.name
    if provider is None:
        raise GuardError("this task has no provider to write to", "use a client message kind, or ask the firm")
    address = {"email": provider.email, "fax": provider.fax}.get(channel)
    if not address:
        raise GuardError(
            f"{provider.name} has no {channel} on file",
            "send again without channel to use the provider's preferred one",
        )
    return address, provider.name


async def _deliver(
    task: Task,
    draft: OutboundDraft,
    channel: Literal["email", "fax"],
    recipient: str,
    files: list[tuple[str, bytes]],
    key: str,
) -> tuple[str, str | None]:
    firm = await get_firm(task.firm_id)
    identity = firm.config.identity
    subject = draft.subject if task.reference_code in draft.subject else f"{draft.subject} [{task.reference_code}]"
    body = f"{draft.body}\n\nReference: {task.reference_code}\n{identity.signature}"
    message = OutboundMessage(
        channel=channel,
        sender=identity.email if channel == "email" else identity.fax,
        recipient=recipient,
        subject=subject,
        body=body,
        attachments=[Attachment(filename=name, content_b64=base64.b64encode(data).decode()) for name, data in files],
        thread_id=task.progress.get("email_thread_id") if channel == "email" else None,
        tag=draft.kind,
    )
    bundle = get_integrations().bundle
    receipt = await (bundle.email if channel == "email" else bundle.fax).send(message, key)
    return receipt.message_id, receipt.thread_id


def _progress_for(kind: str, channel: str, thread_id: str | None, now: datetime) -> dict[str, Any]:
    if kind == "request":
        return {
            "request_sent_at": now,
            "request_channel": channel,
            "last_contact_at": now,
            "email_thread_id": thread_id,
        }
    if kind == "follow_up":
        return {"follow_up_count": lambda n: n + 1, "last_contact_at": now}
    return {}


async def place_call(ctx: TaskContext, goal: str, questions: list[str], tool_call_id: str) -> CallTranscript:
    """Call the provider's directory phone for the voice sub-agent, and save the transcript.

    Re-checks the CMS (task open, same provider). Writes `call_placed` with the transcript path
    under `var/calls/`. Key: `call:<task>:<tool_call_id>`, which stays the same when a crashed
    call is run again on continue, where `wake_id` does not (Spike 0 f).

    Raises:
        GuardError: when the task has no provider phone or the re-check fails.
    """
    task = await tasks.get_task(ctx.task_id)
    await cms.recheck(task, {"task_open", "provider"})
    provider = await get_provider(task.provider_id) if task.provider_id else None
    if provider is None or not provider.phone:
        raise GuardError("there is no provider phone number on file", "follow up by message instead")
    key = f"call:{task.id}:{tool_call_id}"
    transcript = await get_integrations().bundle.voice.call(provider.phone, goal, questions, key)
    path = get_settings().data_dir / "calls" / f"{transcript.call_id}.txt"
    await asyncio.to_thread(_write_text, path, transcript.transcript)
    payload = CallPlaced(
        call_id=transcript.call_id,
        phone=provider.phone,
        answered=transcript.answered,
        transcript_path=str(path),
        duration_seconds=transcript.duration_seconds,
    )
    made = await events.append(
        EventType.CALL_PLACED, firm_id=task.firm_id, task_id=task.id, direction="out", payload=payload, dedupe_key=key
    )
    if made is not None and transcript.answered:
        await tasks.record_progress(task.id, last_contact_at=get_clock().now())
    return transcript


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
