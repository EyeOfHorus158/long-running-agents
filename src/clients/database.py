"""The platform database: one aiosqlite connection to `var/platform.db`.

`transaction()` is reentrant through a ContextVar and guarded by one `asyncio.Lock`, so nested
service calls share one transaction (A10). Bare queries take the same lock. No integration or
model call may run inside a transaction.
"""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from functools import cache
from typing import Any

import aiosqlite

from src.clients.base import HealthStatus, ManagedClient


class Database(ManagedClient):
    """The connection, the reentrant transaction and the three query primitives."""

    name = "database"

    async def startup(self) -> None:
        """Open the connection, enable foreign keys and apply `src/config/schema.sql`."""
        ...

    async def shutdown(self) -> None:
        """Close the connection."""
        ...

    async def health_check(self) -> HealthStatus:
        """Run a trivial query.

        Returns:
            HealthStatus: healthy when the query succeeds.
        """
        ...

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Open a transaction, or join the one already open in this task.

        Commits when the outermost block exits cleanly and rolls back on any exception.

        Yields:
            aiosqlite.Connection: the shared connection.
        """
        ...

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> aiosqlite.Row | None:
        """Run a query and return its first row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            aiosqlite.Row | None: the first row, or None.
        """
        ...

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[aiosqlite.Row]:
        """Run a query and return every row.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            list[aiosqlite.Row]: all rows, in the order the statement gives.
        """
        ...

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write statement, inside the current transaction when there is one.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            int: the number of rows changed.
        """
        ...


@cache
def get_database() -> Database:
    """Return the process-wide database client."""
    ...
