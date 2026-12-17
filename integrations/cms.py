"""Two stub CMS adapters over one stub store, to show per-firm CMS variation (decision 70).

Each adapter declares its own raw field names, status words and version style; `StubCms` maps
them onto the records in `src/models/cms.py`. This module is what the platform calls through
`CmsAdapter`; the staff side (raw writes, staff actions, the webhook sender) is `cms_routes.py`.
"""

import json
import secrets
from typing import Any, ClassVar

import httpx
from pydantic import BaseModel, ValidationError

from integrations.store import StubStore, get_store, stub_id
from src.config.settings import Settings
from src.models.cms import CmsContactRecord, CmsMatterRecord, CmsTaskRecord, ThreadMessage
from src.models.firms import Firm

ID_FIELD = {"task": "cms_task_id", "matter": "cms_matter_id", "contact": "cms_client_id"}


class StubCms:
    """Behaviour shared by both stub adapters; subclasses supply the field maps and version style."""

    KEYS: ClassVar[dict[str, dict[str, str]]]
    """Per record kind: canonical field name -> this CMS's raw field name."""
    STATUS: ClassVar[dict[str, str]]
    """Canonical task status ("open", "closed") -> this CMS's word for it."""
    TASK_ID_PREFIX: ClassVar[str]

    def __init__(self, *, firm: Firm, settings: Settings, http: httpx.AsyncClient) -> None:
        """Bind the adapter to one firm's rows in the stub store.

        Args:
            firm: the firm whose CMS this is.
            settings: unused by the stub; a real adapter reads its env variable names here.
            http: the client webhooks are sent through.
        """
        self.firm_id = firm.id
        self.store: StubStore = get_store()
        self.http = http

    def new_version(self) -> str:
        """Return a fresh version stamp in this CMS's style."""
        raise NotImplementedError

    async def get_task(self, cms_task_id: str) -> CmsTaskRecord:
        """Read a task. Raises `KeyError` when it does not exist."""
        data, version = await self.read_fields("task", cms_task_id)
        dates = data.pop("treatment_dates") or []
        return self._build(CmsTaskRecord, {**data, "fields": {"treatment_dates": dates}, "version": version})

    async def get_matter(self, cms_matter_id: str) -> CmsMatterRecord:
        """Read a matter."""
        data, version = await self.read_fields("matter", cms_matter_id)
        return self._build(CmsMatterRecord, {**data, "version": version})

    async def get_contact(self, cms_client_id: str) -> CmsContactRecord:
        """Read a contact."""
        data, version = await self.read_fields("contact", cms_client_id)
        return self._build(CmsContactRecord, {**data, "version": version})

    async def get_document(self, doc_ref: str) -> bytes:
        """Read a stored document, such as a HIPAA release PDF."""
        row = await self.store.fetch_one(
            "SELECT content FROM cms_documents WHERE firm_id = ? AND doc_ref = ?", (self.firm_id, doc_ref)
        )
        if row is None:
            raise KeyError(f"{self.firm_id} CMS has no document {doc_ref}")
        return bytes(row["content"])

    async def post_thread(self, cms_task_id: str, text: str, key: str) -> str:
        """Post a platform message to the task thread once per key; returns the CMS message id."""
        return (await self.add_thread_message(cms_task_id, "platform", text, key)).id

    async def list_thread(self, cms_task_id: str) -> list[ThreadMessage]:
        """Return the task thread in posting order."""
        rows = await self.store.fetch_all(
            "SELECT id, author, text, at FROM cms_thread WHERE firm_id = ? AND cms_task_id = ? ORDER BY at, rowid",
            (self.firm_id, cms_task_id),
        )
        return [ThreadMessage(id=r["id"], author=r["author"], text=r["text"], at=r["at"]) for r in rows]

    async def add_note(self, cms_matter_id: str, text: str, key: str) -> str:
        """Add a matter note once per key; returns the note id."""
        values = {"firm_id": self.firm_id, "cms_matter_id": cms_matter_id, "text": text}
        return await self._insert_once("cms_notes", "note", values, key)

    async def upload(self, cms_matter_id: str, folder_path: str, filename: str, content: bytes, key: str) -> str:
        """Store a document under a matter folder once per key; returns the CMS document id."""
        values = {
            "firm_id": self.firm_id,
            "cms_matter_id": cms_matter_id,
            "folder_path": folder_path,
            "filename": filename,
            "content": content,
        }
        return await self._insert_once("cms_uploads", "file", values, key)

    async def add_thread_message(self, cms_task_id: str, author: str, text: str, key: str | None) -> ThreadMessage:
        """Add a thread message, once per key when a key is given."""
        values = {"firm_id": self.firm_id, "cms_task_id": cms_task_id, "author": author, "text": text}
        msg_id = await self._insert_once("cms_thread", "msg", values, key)
        row = await self.store.fetch_one("SELECT id, author, text, at FROM cms_thread WHERE id = ?", (msg_id,))
        if row is None:
            raise RuntimeError(f"thread message {msg_id} for {self.firm_id} task {cms_task_id} is missing after insert")
        return ThreadMessage(id=row["id"], author=row["author"], text=row["text"], at=row["at"])

    async def read_fields(self, kind: str, record_id: str) -> tuple[dict[str, Any], str]:
        """Read a record as canonical fields (JSON values) plus its version; `KeyError` when missing."""
        row = await self.store.fetch_one(
            "SELECT raw, version FROM cms_records WHERE firm_id = ? AND kind = ? AND id = ?",
            (self.firm_id, kind, record_id),
        )
        if row is None:
            raise KeyError(f"{self.firm_id} CMS has no {kind} {record_id}")
        raw, words = json.loads(row["raw"]), {w: s for s, w in self.STATUS.items()}
        data = {f: raw.get(r) for f, r in self.KEYS[kind].items()}
        if "status" in data:
            if data["status"] not in words:
                raise ValueError(f"{self.firm_id} CMS {kind} {record_id} has unknown status {data['status']!r}")
            data["status"] = words[data["status"]]
        return data, str(row["version"])

    def _build[RecordT: BaseModel](self, model: type[RecordT], data: dict[str, Any]) -> RecordT:
        """Validate a mapped record, naming the firm and record when the raw row is malformed."""
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise ValueError(f"{self.firm_id} CMS returned a malformed {model.__name__}: {exc}") from exc

    async def _insert_once(self, table: str, prefix: str, values: dict[str, Any], key: str | None) -> str:
        columns = {**values, "id": stub_id(prefix), "at": self.store.stamp(), "idempotency_key": key}
        await self.store.execute(
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
            "ON CONFLICT(idempotency_key) DO NOTHING",
            tuple(columns.values()),
        )
        if key is None:
            return str(columns["id"])
        row = await self.store.fetch_one(f"SELECT id FROM {table} WHERE idempotency_key = ?", (key,))
        if row is None:
            raise RuntimeError(f"{table} row for key {key} is missing after insert")
        return str(row["id"])


class CmsAlpha(StubCms):
    """Firm A's CMS: plain field names, open/closed, random etags."""

    KEYS = {
        "task": {"cms_task_id": "id", "cms_matter_id": "matter_id", "cms_client_id": "client_id",
                 "task_type": "type", "title": "title", "provider_ref": "provider",
                 "treatment_dates": "treatment_dates", "status": "status"},
        "matter": {"cms_matter_id": "id", "cms_client_id": "client_id", "injury_date": "injury_date",
                   "hipaa_release": "hipaa_release"},
        "contact": {"cms_client_id": "id", "name": "name", "dob": "dob", "email": "email", "phone": "phone",
                    "address": "address"},
    }  # fmt: skip
    STATUS = {"open": "open", "closed": "closed"}
    TASK_ID_PREFIX = "T-"

    def new_version(self) -> str:
        """An opaque etag."""
        return secrets.token_hex(8)


class CmsBeta(StubCms):
    """Firm B's CMS: its own field names, open/done, timestamp versions."""

    KEYS = {
        "task": {"cms_task_id": "task_id", "cms_matter_id": "matter", "cms_client_id": "contact",
                 "task_type": "task_type", "title": "name", "provider_ref": "provider_code",
                 "treatment_dates": "dates_of_treatment", "status": "state"},
        "matter": {"cms_matter_id": "matter_id", "cms_client_id": "contact", "injury_date": "date_of_injury",
                   "hipaa_release": "authorization"},
        "contact": {"cms_client_id": "contact_id", "name": "full_name", "dob": "birth_date",
                    "email": "email_address", "phone": "phone_number", "address": "mailing_address"},
    }  # fmt: skip
    STATUS = {"open": "open", "closed": "done"}
    TASK_ID_PREFIX = "task-"

    def new_version(self) -> str:
        """An updated-at stamp, made unique within the same instant."""
        return f"{self.store.stamp()}#{secrets.token_hex(2)}"
