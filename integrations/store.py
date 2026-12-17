"""The stub store: one SQLite file (`var/stubs.db`) holding every fake external system.

`cms_records` holds each firm's CMS tasks, matters and contacts as raw JSON in that CMS's own
shape, with a version that changes only when the record's own fields change. Thread posts, notes
and uploads live in their own tables and never bump a task or matter version. `outbox` holds every
email, fax, e-sign envelope, call and charge, unique by idempotency key. Real providers never
touch this store.
"""

import asyncio
import secrets
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import aiosqlite

from src.config.settings import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS cms_records (firm_id TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL,
  raw TEXT NOT NULL, version TEXT NOT NULL, PRIMARY KEY (firm_id, kind, id));
CREATE TABLE IF NOT EXISTS cms_thread (id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, cms_task_id TEXT NOT NULL,
  author TEXT NOT NULL, text TEXT NOT NULL, at TEXT NOT NULL, idempotency_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS cms_notes (id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, cms_matter_id TEXT NOT NULL,
  text TEXT NOT NULL, at TEXT NOT NULL, idempotency_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS cms_uploads (id TEXT PRIMARY KEY, firm_id TEXT NOT NULL, cms_matter_id TEXT NOT NULL,
  folder_path TEXT NOT NULL, filename TEXT NOT NULL, content BLOB NOT NULL, at TEXT NOT NULL,
  idempotency_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS cms_documents (firm_id TEXT NOT NULL, doc_ref TEXT NOT NULL, content BLOB NOT NULL,
  PRIMARY KEY (firm_id, doc_ref));
CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, channel TEXT NOT NULL, recipient TEXT NOT NULL,
  payload TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS call_scripts (phone TEXT PRIMARY KEY, answer TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS world_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, due_at TEXT NOT NULL,
  action TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS portal_requests (id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, ref TEXT,
  patient_name TEXT, patient_dob TEXT, notes TEXT, status TEXT NOT NULL, confirmation TEXT NOT NULL,
  at TEXT NOT NULL, delivered_at TEXT);
"""


def stub_id(prefix: str) -> str:
    """Return an id for a stub row, such as "msg_3f9a6c01d2e4"."""
    return f"{prefix}_{secrets.token_hex(6)}"


class StubStore:
    """A small async wrapper over the stub database, shared by every stub and the stub world.

    `now` is the time source for stub timestamps; the integrations client points it at the
    platform clock, so stub times follow simulated time.
    """

    def __init__(self, path: Path, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        """Remember where the store lives; nothing opens until `open`.

        Args:
            path: the SQLite file, normally `var/stubs.db`.
            now: the time source for stub timestamps.
        """
        self.path = path
        self.now = now
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def open(self) -> None:
        """Open the connection and create the stub tables."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path, isolation_level=None)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        self._lock = asyncio.Lock()

    async def close(self) -> None:
        """Close the connection."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> aiosqlite.Row | None:
        """Run a query and return its first row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            aiosqlite.Row | None: the first row, or None.
        """
        async with self._lock, self._connection().execute(sql, params) as cursor:
            return await cursor.fetchone()

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[aiosqlite.Row]:
        """Run a query and return every row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            list[aiosqlite.Row]: all rows.
        """
        async with self._lock, self._connection().execute(sql, params) as cursor:
            return list(await cursor.fetchall())

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write statement; it commits on its own.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            int: the number of rows changed.
        """
        async with self._lock, self._connection().execute(sql, params) as cursor:
            return cursor.rowcount

    def stamp(self) -> str:
        """Return the current stub time as ISO text."""
        return self.now().astimezone(UTC).isoformat(timespec="microseconds")

    def _connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("stub store used before open()")
        return self._conn


@cache
def get_store() -> StubStore:
    """Return the process-wide stub store, under the configured data directory."""
    return StubStore(get_settings().data_dir / "stubs.db")
