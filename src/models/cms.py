"""CMS shapes shared by the adapters and the platform (decision 58).

The records follow Clio's resources (tasks, matters, contacts) with an `etag`-style version.
Each CMS adapter maps its own raw shape onto these, so nothing above `integrations/` knows which
CMS a firm uses.
"""

from datetime import date, datetime
from typing import Any, Literal

from src.models.cases import HipaaRelease
from src.models.common import StrictModel


class CmsWebhook(StrictModel):
    """A delivery to `POST /cms/events`, shaped after Clio's webhooks: ids and an etag, no fields."""

    firm_id: str
    event: Literal["task.created", "task.updated", "task.deleted", "matter.updated", "contact.updated", "thread.reply"]
    resource_id: str
    cms_task_id: str | None = None
    author: Literal["platform", "staff"] | None = None
    etag: str
    occurred_at: datetime


class CmsTaskRecord(StrictModel):
    """A CMS task. `provider_ref` is the firm's own provider value; `fields` holds the playbook inputs."""

    cms_task_id: str
    cms_matter_id: str
    cms_client_id: str
    task_type: str
    title: str
    provider_ref: str | None
    fields: dict[str, Any]
    status: Literal["open", "closed"]
    version: str


class CmsMatterRecord(StrictModel):
    """A CMS matter: the case-level facts."""

    cms_matter_id: str
    cms_client_id: str
    injury_date: date | None
    hipaa_release: HipaaRelease | None
    version: str


class CmsContactRecord(StrictModel):
    """A CMS contact: the client's identity and contact details."""

    cms_client_id: str
    name: str
    dob: date
    email: str | None
    phone: str | None
    address: str | None
    version: str


class ThreadMessage(StrictModel):
    """One message in a CMS task thread; `author` separates our posts from staff replies."""

    id: str
    author: Literal["platform", "staff"]
    text: str
    at: datetime


class CmsSnapshot(StrictModel):
    """The three records intake reads for a new CMS task."""

    task: CmsTaskRecord
    matter: CmsMatterRecord
    contact: CmsContactRecord


class FreshFacts(StrictModel):
    """An uncached re-read taken by `cms.recheck` right before a side effect.

    Guards compare it with the task: the CMS task is still open, still names the same provider
    and still belongs to the same matter and client. Records not asked for are None.
    """

    task_open: bool
    task: CmsTaskRecord
    provider_id: str | None
    matter: CmsMatterRecord | None
    contact: CmsContactRecord | None
