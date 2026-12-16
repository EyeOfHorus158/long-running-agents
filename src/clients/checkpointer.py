"""The LangGraph checkpointer: `AsyncSqliteSaver` on its own connection to `var/checkpoints.db`.

The saver is built inside the running loop and its connection is closed here, since the saver
does not close it (SPEC section 2). One thread per task; the thread id is the task id.
"""

from functools import cache

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from src.clients.base import HealthStatus, ManagedClient
from src.config.settings import get_settings


class Checkpointer(ManagedClient):
    """Owns the aiosqlite connection and the saver built on it."""

    name = "checkpointer"

    def __init__(self) -> None:
        """Start without a connection; `startup` opens it."""
        self._conn: aiosqlite.Connection | None = None
        self._saver: AsyncSqliteSaver | None = None

    async def startup(self) -> None:
        """Open the connection, build the saver and create its tables."""
        settings = get_settings()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(settings.data_dir / "checkpoints.db")
        self._saver = AsyncSqliteSaver(self._conn)
        await self._saver.setup()
        self._ready = True

    async def shutdown(self) -> None:
        """Close the connection the saver uses."""
        self._ready = False
        self._saver = None
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def health_check(self) -> HealthStatus:
        """Run a trivial query on the checkpoint connection.

        Returns:
            HealthStatus: healthy when the query succeeds.
        """
        if not self._ready or self._conn is None:
            return HealthStatus(healthy=False, detail="not started")
        async with self._conn.execute("SELECT COUNT(DISTINCT thread_id) FROM checkpoints") as cursor:
            row = await cursor.fetchone()
        return HealthStatus(healthy=True, detail=f"{row[0] if row else 0} threads")

    @property
    def saver(self) -> AsyncSqliteSaver:
        """The saver passed to `create_deep_agent(checkpointer=...)`."""
        self._require_ready()
        if self._saver is None:
            raise RuntimeError("checkpointer has no saver; startup() did not complete")
        return self._saver


@cache
def get_checkpointer() -> Checkpointer:
    """Return the process-wide checkpointer client."""
    return Checkpointer()
