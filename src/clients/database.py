"""The platform database: one aiosqlite connection to `var/platform.db`.

`transaction()` is reentrant through a ContextVar and guarded by one `asyncio.Lock`, so nested
service calls share one transaction (A10). The ContextVar holds the owning asyncio task, so a child
task started inside a transaction does not mistake itself for the owner. Bare queries take the same
lock. No integration or model call may run inside a transaction.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any, TypeVar

import aiosqlite
from pydantic_core import to_jsonable_python

from src.clients.base import HealthStatus, ManagedClient
from src.config.settings import get_settings

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "config" / "schema.sql"

_tx_owner: ContextVar[asyncio.Task[Any] | None] = ContextVar("db_tx_owner", default=None)

T = TypeVar("T")


class Database(ManagedClient):
    """The connection, the reentrant transaction and the three query primitives."""

    name = "database"

    def __init__(self) -> None:
        """Start without a connection; `startup` opens it."""
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def startup(self) -> None:
        """Open the connection, enable foreign keys and apply `src/config/schema.sql`."""
        settings = get_settings()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(settings.data_dir / "platform.db", isolation_level=None)
        try:
            conn.row_factory = aiosqlite.Row
            await conn.execute("PRAGMA foreign_keys = ON")
            await conn.execute("PRAGMA journal_mode = WAL")
            await conn.executescript(await asyncio.to_thread(SCHEMA_PATH.read_text, encoding="utf-8"))
        except BaseException:
            await conn.close()
            raise
        self._conn = conn
        self._lock = asyncio.Lock()
        self._ready = True

    async def shutdown(self) -> None:
        """Close the connection."""
        self._ready = False
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def health_check(self) -> HealthStatus:
        """Run a trivial query.

        Returns:
            HealthStatus: healthy when the query succeeds.
        """
        if not self._ready:
            return HealthStatus(healthy=False, detail="not started")
        row = await self.fetch_one("SELECT COUNT(*) AS n FROM tasks")
        return HealthStatus(healthy=True, detail=f"{row['n'] if row else 0} tasks")

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Open a transaction, or join the one already open in this task.

        Commits when the outermost block exits cleanly and rolls back on any exception, including a
        failed commit, so the connection never stays inside a dead transaction.

        Yields:
            aiosqlite.Connection: the shared connection.
        """
        conn = self._connection()
        if self._owns_transaction():
            yield conn
            return
        async with self._lock:
            token = _tx_owner.set(asyncio.current_task())
            try:
                await conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    await conn.execute("COMMIT")
                except BaseException:
                    if conn.in_transaction:
                        await conn.execute("ROLLBACK")
                    raise
            finally:
                _tx_owner.reset(token)

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> aiosqlite.Row | None:
        """Run a query and return its first row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            aiosqlite.Row | None: the first row, or None.
        """

        async def run(conn: aiosqlite.Connection) -> aiosqlite.Row | None:
            async with conn.execute(sql, params) as cursor:
                return await cursor.fetchone()

        return await self._locked(run)

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[aiosqlite.Row]:
        """Run a query and return every row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            list[aiosqlite.Row]: all rows, in the order the statement gives.
        """

        async def run(conn: aiosqlite.Connection) -> list[aiosqlite.Row]:
            async with conn.execute(sql, params) as cursor:
                return list(await cursor.fetchall())

        return await self._locked(run)

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write statement, inside the current transaction when there is one.

        Outside a transaction the statement commits on its own (autocommit).

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            int: the number of rows changed.
        """

        async def run(conn: aiosqlite.Connection) -> int:
            async with conn.execute(sql, params) as cursor:
                return cursor.rowcount

        return await self._locked(run)

    def _connection(self) -> aiosqlite.Connection:
        self._require_ready()
        if self._conn is None:
            raise RuntimeError("database has no connection; startup() did not complete")
        return self._conn

    def _owns_transaction(self) -> bool:
        owner = _tx_owner.get()
        return owner is not None and owner is asyncio.current_task()

    async def _locked(self, fn: Callable[[aiosqlite.Connection], Awaitable[T]]) -> T:
        conn = self._connection()
        if self._owns_transaction():
            return await fn(conn)
        async with self._lock:
            return await fn(conn)


def to_db_time(moment: datetime | None) -> str | None:
    """Store a time as fixed-width ISO 8601 UTC text, so text comparison in SQL orders correctly."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds") if moment else None


def from_db_time(text: str | None) -> datetime | None:
    """Read a time written by `to_db_time` back as a timezone-aware datetime."""
    return datetime.fromisoformat(text) if text else None


def to_json(value: Any) -> str:
    """Serialise a model, dict or list for a JSON column."""
    return json.dumps(to_jsonable_python(value))


@cache
def get_database() -> Database:
    """Return the process-wide database client."""
    return Database()
