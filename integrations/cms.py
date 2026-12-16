"""Two stub CMS adapters over one stub store, to show per-firm CMS variation.

`CmsAlpha` keeps treatment dates as `treatment_start` and `treatment_end` fields and versions rows
with opaque etags. `CmsBeta` keeps them as one `dates_of_treatment` list and versions rows with an
`updated_at` stamp. Both map their raw rows onto the records in `src/models/cms.py`, and both send
Clio-style webhooks (ids and an etag only) to `POST /cms/events` through the given HTTP client.
"""

from typing import Any

import httpx

from integrations.store import StubStore
from src.models.cms import CmsContactRecord, CmsMatterRecord, CmsTaskRecord, CmsWebhook, ThreadMessage


class StubCms:
    """Behaviour shared by both stub adapters; subclasses supply the raw-row mapping."""

    def __init__(self, firm_id: str, store: StubStore, http: httpx.AsyncClient) -> None:
        """Bind the adapter to one firm's rows in the stub store.

        Args:
            firm_id: the firm whose CMS this is.
            store: the stub store.
            http: the client webhooks are sent through.
        """
        ...

    async def get_task(self, cms_task_id: str) -> CmsTaskRecord:
        """Read a task. Raises `KeyError` when it does not exist (deleted tasks read as closed)."""
        ...

    async def get_matter(self, cms_matter_id: str) -> CmsMatterRecord:
        """Read a matter."""
        ...

    async def get_contact(self, cms_client_id: str) -> CmsContactRecord:
        """Read a contact."""
        ...

    async def get_document(self, doc_ref: str) -> bytes:
        """Read a stored document, such as a HIPAA release PDF."""
        ...

    async def post_thread(self, cms_task_id: str, text: str, key: str) -> str:
        """Post a platform message to the task thread; the key makes a repeat post a no-op.

        Returns:
            str: the CMS message id.
        """
        ...

    async def list_thread(self, cms_task_id: str) -> list[ThreadMessage]:
        """Return the task thread in posting order."""
        ...

    async def add_note(self, cms_matter_id: str, text: str, key: str) -> str:
        """Add a matter note; idempotent by key.

        Returns:
            str: the note id.
        """
        ...

    async def upload(self, cms_matter_id: str, folder_path: str, filename: str, content: bytes, key: str) -> str:
        """Store a document under a matter folder; idempotent by key.

        Returns:
            str: the CMS document id.
        """
        ...

    async def emit(self, hook: CmsWebhook) -> None:
        """Send one webhook to `POST /cms/events`, the way the real CMS would.

        Args:
            hook: the delivery.
        """
        ...

    def _task_record(self, raw: dict[str, Any]) -> CmsTaskRecord:
        """Map a raw task row of this CMS onto `CmsTaskRecord`."""
        ...

    def _matter_record(self, raw: dict[str, Any]) -> CmsMatterRecord:
        """Map a raw matter row of this CMS onto `CmsMatterRecord`."""
        ...


class CmsAlpha(StubCms):
    """Firm A's CMS: split treatment date fields, etag versions."""

    def _task_record(self, raw: dict[str, Any]) -> CmsTaskRecord:
        """Read `treatment_start` and `treatment_end` into the `treatment_dates` input."""
        ...

    def _matter_record(self, raw: dict[str, Any]) -> CmsMatterRecord:
        """Read the release from `hipaa_*` columns; the version is the row's etag."""
        ...


class CmsBeta(StubCms):
    """Firm B's CMS: a list of treatment date ranges, `updated_at` versions."""

    def _task_record(self, raw: dict[str, Any]) -> CmsTaskRecord:
        """Read `dates_of_treatment` into the `treatment_dates` input."""
        ...

    def _matter_record(self, raw: dict[str, Any]) -> CmsMatterRecord:
        """Read the release from a nested `authorization` field; the version is `updated_at`."""
        ...
