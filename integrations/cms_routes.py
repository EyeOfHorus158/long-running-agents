"""The stub CMS's staff side: what a person does in the CMS, and the webhook sender.

The UI calls the routes; the scenario runner calls the same functions. Each action writes the stub
store in that firm's CMS shape, then sends the matching Clio-style webhook (ids and a version, no
fields) to `POST /cms/events`. The platform never calls these routes itself.
"""

import json
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import TypeAdapter, ValidationError

from integrations.cms import ID_FIELD, StubCms
from src.config.errors import IntegrationError
from src.models.cms import (
    CmsMatterRecord,
    CmsTaskRecord,
    CmsWebhook,
    MatterPatch,
    NewCmsTask,
    StaffReply,
    TaskPatch,
    ThreadMessage,
    WebhookEvent,
)
from src.models.common import DateRange

router = APIRouter(prefix="/stub/cms", tags=["stub cms"])

DATE_RANGES = TypeAdapter(list[DateRange])

UPDATED: dict[str, WebhookEvent] = {"task": "task.updated", "matter": "matter.updated", "contact": "contact.updated"}


async def put_record(cms: StubCms, kind: str, data: dict[str, Any]) -> str:
    """Write a record (canonical fields, JSON values) in the firm's raw shape.

    Returns:
        str: the version after the write; unchanged when the raw record did not change.
    """
    raw = {cms.KEYS[kind][f]: (cms.STATUS[v] if f == "status" else v) for f, v in data.items()}
    record_id = data[ID_FIELD[kind]]
    params = (cms.firm_id, kind, record_id)
    row = await cms.store.fetch_one(
        "SELECT raw, version FROM cms_records WHERE firm_id = ? AND kind = ? AND id = ?", params
    )
    if row is not None and json.loads(row["raw"]) == raw:
        return str(row["version"])
    version = cms.new_version()
    await cms.store.execute(
        "INSERT INTO cms_records (firm_id, kind, id, raw, version) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(firm_id, kind, id) DO UPDATE SET raw = excluded.raw, version = excluded.version",
        (*params, json.dumps(raw), version),
    )
    return version


async def emit(
    cms: StubCms,
    event: WebhookEvent,
    resource_id: str,
    version: str,
    *,
    cms_task_id: str | None = None,
    author: Literal["platform", "staff"] | None = None,
) -> None:
    """Send one webhook to `POST /cms/events`, the way the real CMS would.

    Args:
        cms: the firm's stub CMS.
        event: the webhook event, such as "task.created".
        resource_id: the changed resource.
        version: its version (the etag).
        cms_task_id: the task the event concerns, when there is one.
        author: who wrote a thread reply.

    Raises:
        IntegrationError: when the delivery fails at the HTTP level, naming the firm, event and resource.
    """
    hook = CmsWebhook(
        firm_id=cms.firm_id,
        event=event,
        resource_id=resource_id,
        cms_task_id=cms_task_id,
        author=author,
        etag=version,
        occurred_at=cms.store.now(),
    )
    try:
        response = await cms.http.post("/cms/events", json=hook.model_dump(mode="json"))
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise IntegrationError(f"webhook {event} for {cms.firm_id} {resource_id} was not delivered: {exc}") from exc


async def create_task(cms: StubCms, spec: NewCmsTask) -> CmsTaskRecord:
    """Create a task on an existing matter and send `task.created`."""
    matter = await cms.get_matter(spec.cms_matter_id)
    cms_task_id = f"{cms.TASK_ID_PREFIX}{secrets.token_hex(3).upper()}"
    data = {
        "cms_task_id": cms_task_id,
        "cms_matter_id": matter.cms_matter_id,
        "cms_client_id": matter.cms_client_id,
        "task_type": spec.task_type,
        "title": spec.title,
        "provider_ref": spec.provider_ref,
        "treatment_dates": DATE_RANGES.dump_python(
            DATE_RANGES.validate_python(spec.fields.get("treatment_dates", [])), mode="json"
        ),
        "status": "open",
    }
    version = await put_record(cms, "task", data)
    await emit(cms, "task.created", cms_task_id, version, cms_task_id=cms_task_id)
    return await cms.get_task(cms_task_id)


async def staff_reply(cms: StubCms, cms_task_id: str, text: str) -> ThreadMessage:
    """Add a staff reply to a task thread and send `thread.reply` with author "staff"."""
    await cms.get_task(cms_task_id)
    message = await cms.add_thread_message(cms_task_id, "staff", text, None)
    await emit(cms, "thread.reply", message.id, message.id, cms_task_id=cms_task_id, author="staff")
    return message


async def patch(cms: StubCms, kind: str, record_id: str, changes: dict[str, Any]) -> None:
    """Change some fields of a record and send `<kind>.updated` when its version changed."""
    data, before = await cms.read_fields(kind, record_id)
    after = await put_record(cms, kind, {**data, **changes})
    if after != before:
        await emit(cms, UPDATED[kind], record_id, after, cms_task_id=record_id if kind == "task" else None)


def stub_cms(request: Request, firm_id: str) -> StubCms:
    """Return the firm's stub CMS adapter from the app's integrations bundle.

    Raises:
        HTTPException: 404 for an unknown firm or a firm whose CMS is not a stub.
    """
    adapter = request.app.state.integrations.cms.get(firm_id)
    if not isinstance(adapter, StubCms):
        raise HTTPException(404, f"no stub CMS for firm {firm_id}")
    return adapter


@asynccontextmanager
async def staff_errors(firm_id: str) -> AsyncIterator[None]:
    """Turn a staff mistake into an HTTP error: an unknown record is 404, invalid fields are 422."""
    try:
        yield
    except KeyError as exc:
        raise HTTPException(404, f"firm {firm_id}: {exc}") from None
    except ValidationError as exc:
        raise HTTPException(422, f"firm {firm_id}: {exc.errors(include_url=False)}") from None


@router.post("/{firm_id}/tasks")
async def create_task_route(firm_id: str, body: NewCmsTask, request: Request) -> CmsTaskRecord:
    """Create a CMS task as staff would; the platform learns of it through `task.created`."""
    async with staff_errors(firm_id):
        return await create_task(stub_cms(request, firm_id), body)


@router.post("/{firm_id}/tasks/{cms_task_id}/replies")
async def post_reply(firm_id: str, cms_task_id: str, body: StaffReply, request: Request) -> ThreadMessage:
    """Add a staff reply to a task thread; the platform learns of it through `thread.reply`."""
    async with staff_errors(firm_id):
        return await staff_reply(stub_cms(request, firm_id), cms_task_id, body.text)


@router.post("/{firm_id}/tasks/{cms_task_id}/close")
async def close_task(firm_id: str, cms_task_id: str, request: Request) -> CmsTaskRecord:
    """Close a CMS task and send `task.updated`."""
    cms = stub_cms(request, firm_id)
    async with staff_errors(firm_id):
        await patch(cms, "task", cms_task_id, {"status": "closed"})
        return await cms.get_task(cms_task_id)


@router.patch("/{firm_id}/tasks/{cms_task_id}")
async def patch_task(firm_id: str, cms_task_id: str, body: TaskPatch, request: Request) -> CmsTaskRecord:
    """Edit a task's provider or treatment dates and send `task.updated`."""
    cms = stub_cms(request, firm_id)
    async with staff_errors(firm_id):
        await patch(cms, "task", cms_task_id, body.model_dump(mode="json", exclude_unset=True))
        return await cms.get_task(cms_task_id)


@router.patch("/{firm_id}/matters/{cms_matter_id}")
async def patch_matter(firm_id: str, cms_matter_id: str, body: MatterPatch, request: Request) -> CmsMatterRecord:
    """Edit a matter's injury date or release and send `matter.updated`."""
    cms = stub_cms(request, firm_id)
    async with staff_errors(firm_id):
        await patch(cms, "matter", cms_matter_id, body.model_dump(mode="json", exclude_unset=True))
        return await cms.get_matter(cms_matter_id)
