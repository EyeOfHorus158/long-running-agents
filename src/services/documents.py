"""Arrived documents: store, classify, check identity, upload, and choose send attachments.

A failed identity check never reaches the CMS: code posts an `alert` to the thread (A3) and
`upload` refuses the document.
"""

import asyncio
import base64
import binascii
from pathlib import Path

from src.config.errors import GuardError
from src.config.settings import get_settings
from src.helpers.documents import classify_document, identity_mismatches, parse_record, store_and_read
from src.helpers.ids import doc_id_for
from src.models.documents import DocumentCheck
from src.models.events import DocumentUploaded, EventType
from src.models.messages import Attachment
from src.models.playbooks import MessageKind
from src.models.providers import Provider
from src.models.tasks import Task, TaskContext
from src.services import cms, events, replica, tasks
from src.services.firms import get_firm
from src.services.providers import get_provider


class UnreadableAttachment(ValueError):
    """An attachment whose encoding cannot be decoded; the delivery is rejected (HTTP 422)."""


async def receive(firm_id: str, task_id: str | None, channel: str, att: Attachment) -> DocumentCheck:
    """Store an attachment under `var/documents/`, classify it, parse it and check identity.

    Writes `document_checked` once per task and document, and posts an alert on an identity
    mismatch for a matched task.

    Args:
        firm_id: the firm the message was sent to.
        task_id: the matched task, or None while unmatched.
        channel: "email", "fax" or "esign".
        att: the attachment.

    Returns:
        DocumentCheck: the check.
    """
    try:
        content = base64.b64decode(att.content_b64, validate=True)
    except binascii.Error as exc:
        raise UnreadableAttachment(f"attachment {att.filename} is not valid base64: {exc}") from exc
    doc_id = doc_id_for(content)
    path = get_settings().data_dir / "documents" / f"{doc_id}{Path(att.filename).suffix}"
    text = await asyncio.to_thread(store_and_read, path, content)
    kind = classify_document(channel, text)
    extracted = parse_record(text) if kind == "records" else None
    task = await tasks.get_task(task_id) if task_id else None
    if extracted is None:
        reasons = ["not a records document"]
    elif task is None:
        reasons = ["no task matched, so identity was not checked"]
    else:
        client = await replica.get_client((await replica.get_case(task.case_id)).client_id)
        reasons = identity_mismatches(extracted, client.name, client.dob)
    check = DocumentCheck(
        doc_id=doc_id,
        filename=att.filename,
        kind=kind,
        path=str(path),
        sha256=doc_id,
        extracted=extracted,
        identity_match=extracted is not None and not reasons,
        mismatch_reasons=reasons,
    )
    key = f"checked:{task_id or firm_id}:{doc_id}"
    await events.append(
        EventType.DOCUMENT_CHECKED,
        firm_id=firm_id,
        task_id=task_id,
        direction="internal",
        payload=check,
        dedupe_key=key,
    )
    if task is not None and kind == "records" and not check.identity_match:
        alert = (
            f"{task.reference_code}: a records document ({att.filename}) failed the identity check and was not "
            f"uploaded ({'; '.join(reasons)}). The agent will follow up with the provider."
        )
        await cms.post_to_thread(task, "alert", alert, f"alert:{task.id}:{doc_id}")
    return check


async def upload(ctx: TaskContext, doc_id: str, folder_key: str) -> str:
    """Upload a checked records document to the firm's folder for it.

    Re-checks the CMS (task open, same matter and client), recomputes identity from the stored
    extraction against the fresh contact, and resolves the folder from the firm's map. Writes
    `document_uploaded` and records the id in progress. Key: `upload:<task>:<doc_id>`.

    Raises:
        GuardError: when the document is unknown or not records, identity fails, or the folder key is unknown.
    """
    task = await tasks.get_task(ctx.task_id)
    check = next((c for c in await checks_for(task.id) if c.doc_id == doc_id), None)
    if check is None or check.kind != "records" or check.extracted is None:
        raise GuardError(f"{doc_id} is not a records document of this task", "upload one listed under CASE")
    folders = (await get_firm(task.firm_id)).config.folders
    if folder_key not in folders:
        raise GuardError(f"unknown folder key {folder_key!r}", f"use one of the firm's folder keys: {sorted(folders)}")
    fresh = await cms.recheck(task, {"task_open", "matter_client"})
    if fresh.contact is None:
        raise RuntimeError(f"re-check of task {task.id} returned no CMS contact")
    if identity_mismatches(check.extracted, fresh.contact.name, fresh.contact.dob):
        raise GuardError(f"{doc_id} does not match the client in the CMS", "do not upload it; ask the provider again")
    provider = await get_provider(task.provider_id) if task.provider_id else None
    folder = folders[folder_key].format(provider_name=provider.name if provider else "")
    key = f"upload:{task.id}:{doc_id}"
    content = await _read_stored(check)
    cms_doc_id = await cms.upload(task, check.filename, content, folder, key)
    payload = DocumentUploaded(doc_id=doc_id, filename=check.filename, folder_path=folder, cms_document_id=cms_doc_id)
    made = await events.append(
        EventType.DOCUMENT_UPLOADED,
        firm_id=task.firm_id,
        task_id=task.id,
        direction="out",
        payload=payload,
        dedupe_key=key,
    )
    if made is not None:
        await tasks.record_progress(task.id, records_document_ids=lambda ids: ids if doc_id in ids else [*ids, doc_id])
    return cms_doc_id


async def checks_for(task_id: str) -> list[DocumentCheck]:
    """Return every document check of a task, one per document, in arrival order."""
    found = [
        DocumentCheck.model_validate(e.payload)
        for e in await events.timeline(task_id)
        if e.type == EventType.DOCUMENT_CHECKED
    ]
    return list({c.doc_id: c for c in found}.values())


async def attachments_for(
    task: Task, kind: MessageKind, provider: Provider | None, form_name: str | None
) -> list[tuple[str, bytes]]:
    """Choose a message's attachments from the kind's policy.

    `release_or_required_form` attaches the signed provider form when the provider requires one,
    else the HIPAA release; `provider_form` attaches the provider's blank form; `none` attaches nothing.

    Raises:
        GuardError: when the form name is wrong or a needed document is missing.
    """
    if kind.attach == "none":
        return []
    required = provider.required_form if provider else None
    if kind.attach == "provider_form" or required:
        form = form_name if kind.attach == "provider_form" else required
        if not form or (required and form_name != required):
            raise GuardError(
                "this send needs the provider's form",
                f"send again with form_name={required or 'the form code'}",
            )
        signed = kind.attach != "provider_form"
        return [await _form_copy(task, form, signed=signed)]
    if form_name:
        raise GuardError("this provider has no required form", "send again without form_name")
    release = (await replica.get_case(task.case_id)).hipaa_release
    if release is None:
        raise GuardError("there is no HIPAA release on the matter", "ask the firm for one with ask_firm")
    try:
        return [(release.doc_ref, await cms.get_document(task, release.doc_ref))]
    except KeyError:
        raise GuardError(
            f"the HIPAA release {release.doc_ref} is not stored in the CMS", "ask the firm with ask_firm"
        ) from None


async def _form_copy(task: Task, form: str, *, signed: bool) -> tuple[str, bytes]:
    copies = [
        c
        for c in await checks_for(task.id)
        if c.filename.upper().startswith(form.upper()) and (c.kind == "signed_form") == signed
    ]
    if not copies:
        state = "signed copy" if signed else "copy"
        raise GuardError(
            f"no {state} of {form} has been received yet",
            "get it first: a signature_request to the client for a signed copy, then wait for it",
        )
    return copies[-1].filename, await _read_stored(copies[-1])


async def _read_stored(check: DocumentCheck) -> bytes:
    try:
        return await asyncio.to_thread(Path(check.path).read_bytes)
    except FileNotFoundError:
        raise RuntimeError(f"stored file for {check.doc_id} ({check.filename}) is missing at {check.path}") from None
