"""Inbound email, fax and e-sign deliveries (decision 69).

The firm comes from the recipient address, never from the sender. The task comes from the
reference code, then the email thread, then a single-candidate name match; anything else goes to
triage. Each message id is stored once, so a duplicate delivery changes nothing.
"""

import re

from src.clients.database import get_database
from src.helpers.messages import find_reference_code
from src.models.documents import DocumentCheck
from src.models.events import Event, EventStatus, EventType
from src.models.firms import Firm
from src.models.messages import InboundMessage
from src.models.tasks import OPEN, Task
from src.services import cms, documents, events, replica, tasks
from src.services.firms import firm_for_address
from src.services.providers import get_provider


class UnknownRecipient(LookupError):
    """The message was not sent to any firm's address; the delivery is rejected (HTTP 404)."""


async def ingest_inbound(msg: InboundMessage) -> Event:
    """Accept a delivery: find the firm by recipient, match the task, check attachments, store the event.

    A duplicate message id stores nothing new. An unmatched message goes to triage.

    Args:
        msg: the delivery from `POST /messages/inbound`.

    Returns:
        Event: the `message_received` event, new or existing.

    Raises:
        UnknownRecipient: when the recipient is not one of our firms' addresses.
        UnreadableAttachment: when an attachment cannot be decoded.
    """
    firm = await firm_for_address(msg.recipient)
    if firm is None:
        raise UnknownRecipient(f"{msg.recipient} is not a firm address (message {msg.message_id})")
    key = f"msg:{firm.id}:{msg.message_id}"
    existing = await events.get_by_key(key)
    if existing is not None:
        return existing
    task_id, matched_by = await match_task(firm, msg)
    checks = [await documents.receive(firm.id, task_id, msg.channel, att) for att in msg.attachments]
    task = await tasks.get_task(task_id) if task_id else None
    payload = {
        **msg.model_dump(mode="json", exclude={"attachments"}),
        "matched_by": matched_by,
        "sender_matches_directory": await _sender_known(task, msg.sender) if task else False,
        "attachments": [
            {"doc_id": c.doc_id, "filename": c.filename, "kind": c.kind, "identity_match": c.identity_match}
            for c in checks
        ],
    }
    status: EventStatus = "pending" if task_id else "unmatched"
    event = await events.append(
        EventType.MESSAGE_RECEIVED,
        firm_id=firm.id,
        task_id=task_id,
        direction="in",
        payload=payload,
        dedupe_key=key,
        status=status,
    )
    stored = event or await events.get_by_key(key)
    if stored is None:
        raise RuntimeError(f"message_received {key} was neither stored nor found")
    if task is not None and task.status not in OPEN:
        await _alert_late_records(task, [c for c in checks if c.kind == "records" and c.identity_match])
    return stored


async def _alert_late_records(task: Task, records: list[DocumentCheck]) -> None:
    """Tell the firm about matching records that reached an ended task: they are stored, not uploaded."""
    for check in records:
        text = (
            f"{task.reference_code}: records ({check.filename}) arrived after this task ended ({task.status.value}). "
            "They are stored but not uploaded; reopen the task in the CMS to have the agent upload them."
        )
        await cms.post_to_thread(task, "alert", text, f"late:{task.id}:{check.doc_id}")


async def match_task(firm: Firm, msg: InboundMessage) -> tuple[str | None, str]:
    """Match an inbound message: reference code, then email thread, then a single-candidate name match.

    Args:
        firm: the firm the message was sent to.
        msg: the message.

    Returns:
        tuple[str | None, str]: (task id or None, how it matched, for the timeline).
    """
    code = find_reference_code(f"{msg.subject}\n{msg.body}")
    if code:
        task = await tasks.find_task(firm.id, reference_code=code)
        if task is not None:
            return task.id, "reference"
    if msg.thread_id:
        row = await get_database().fetch_one(
            "SELECT id FROM tasks WHERE firm_id = ? AND json_extract(progress, '$.email_thread_id') = ?",
            (firm.id, msg.thread_id),
        )
        if row is not None:
            return row["id"], "thread"
    words = set(re.findall(r"[a-z]+", f"{msg.subject} {msg.body}".lower()))
    candidates = [
        t
        for t in await tasks.list_tasks(firm_id=firm.id)
        if t.status in OPEN and await _sender_known(t, msg.sender) and await _names_client(t, words)
    ]
    return (candidates[0].id, "name") if len(candidates) == 1 else (None, "none")


async def _sender_known(task: Task, sender: str) -> bool:
    """Whether the sender is the task's provider in the directory, or the client's CMS email."""
    addresses: set[str] = set()
    if task.provider_id:
        provider = await get_provider(task.provider_id)
        addresses |= {a.lower() for a in (provider.email, provider.fax) if a}
    client = await replica.get_client((await replica.get_case(task.case_id)).client_id)
    if client.email:
        addresses.add(client.email.lower())
    return sender.strip().lower() in addresses


async def _names_client(task: Task, words: set[str]) -> bool:
    client = await replica.get_client((await replica.get_case(task.case_id)).client_id)
    return set(re.findall(r"[a-z]+", client.name.lower())) <= words
