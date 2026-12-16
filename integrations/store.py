"""The stub store: one SQLite file (`var/stubs.db`) holding every fake external system.

Tables: `cms_contacts`, `cms_matters`, `cms_tasks`, `cms_thread` (author `platform` or `staff`),
`cms_notes`, `cms_uploads`, `cms_documents`, `outbox` (unique `idempotency_key`), `world_queue`,
`portal_requests`. The CMS stub bumps a resource's etag only when that resource's own fields change;
thread posts, notes and uploads never bump the task or matter etag. Real providers never touch it.
"""

from collections.abc import Sequence
from functools import cache
from pathlib import Path
from typing import Any

import aiosqlite


class StubStore:
    """A small async wrapper over the stub database, shared by every stub and the stub world."""

    def __init__(self, path: Path) -> None:
        """Remember where the store lives; nothing opens until `open`.

        Args:
            path: the SQLite file, normally `var/stubs.db`.
        """
        ...

    async def open(self) -> None:
        """Open the connection and create the stub tables."""
        ...

    async def close(self) -> None:
        """Close the connection."""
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
            list[aiosqlite.Row]: all rows.
        """
        ...

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write statement and commit it.

        Args:
            sql: a parameterised statement.
            params: positional parameters.

        Returns:
            int: the number of rows changed.
        """
        ...


@cache
def get_store() -> StubStore:
    """Return the process-wide stub store, under the configured data directory."""
    ...
