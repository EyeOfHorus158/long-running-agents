"""Stub CMS routes: the UI and the scenario runner act as CMS staff through these.

Each route changes the stub store the way a person in the CMS would, then the stub CMS sends the
matching webhook to `POST /cms/events`. The platform never calls these routes itself.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Request

from src.models.cases import HipaaRelease
from src.models.cms import CmsTaskRecord, ThreadMessage
from src.models.common import StrictModel

router = APIRouter(prefix="/stub/cms", tags=["stub cms"])


class NewCmsTask(StrictModel):
    """A task as staff create it in the CMS: type, title, matter, provider and use-case fields."""

    task_type: str
    title: str
    cms_matter_id: str
    provider_ref: str | None = None
    fields: dict[str, Any] = {}


class StaffReply(StrictModel):
    """A staff message typed into a task thread."""

    text: str


class MatterPatch(StrictModel):
    """Matter fields staff may edit from the UI; unset fields stay as they are."""

    injury_date: date | None = None
    hipaa_release: HipaaRelease | None = None


@router.post("/{firm_id}/tasks")
async def create_task(firm_id: str, body: NewCmsTask, request: Request) -> CmsTaskRecord:
    """Create a CMS task and send `task.created`.

    Args:
        firm_id: the firm whose CMS this is.
        body: the new task.
        request: gives access to the app's stub store and HTTP client.

    Returns:
        CmsTaskRecord: the created task.
    """
    ...


@router.post("/{firm_id}/tasks/{cms_task_id}/replies")
async def post_reply(firm_id: str, cms_task_id: str, body: StaffReply, request: Request) -> ThreadMessage:
    """Add a staff reply to a task thread and send `thread.reply` with author "staff".

    Args:
        firm_id: the firm whose CMS this is.
        cms_task_id: the task.
        body: the reply text.
        request: gives access to the app's stub store and HTTP client.

    Returns:
        ThreadMessage: the stored reply.
    """
    ...


@router.post("/{firm_id}/tasks/{cms_task_id}/close")
async def close_task(firm_id: str, cms_task_id: str, request: Request) -> CmsTaskRecord:
    """Close a CMS task and send `task.updated`.

    Args:
        firm_id: the firm whose CMS this is.
        cms_task_id: the task.
        request: gives access to the app's stub store and HTTP client.

    Returns:
        CmsTaskRecord: the closed task.
    """
    ...


@router.patch("/{firm_id}/matters/{cms_matter_id}")
async def patch_matter(firm_id: str, cms_matter_id: str, body: MatterPatch, request: Request) -> dict[str, str]:
    """Edit a matter, bump its etag and send `matter.updated`.

    Args:
        firm_id: the firm whose CMS this is.
        cms_matter_id: the matter.
        body: the fields to change.
        request: gives access to the app's stub store and HTTP client.

    Returns:
        dict[str, str]: the matter id and its new version.
    """
    ...
