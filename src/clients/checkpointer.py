"""The LangGraph checkpointer: `AsyncSqliteSaver` on its own connection to `var/checkpoints.db`.

The saver is built inside the running loop and its connection is closed here, since the saver
does not close it (SPEC section 2). One thread per task; the thread id is the task id.
"""

from functools import cache

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from src.clients.base import HealthStatus, ManagedClient


class Checkpointer(ManagedClient):
    """Owns the aiosqlite connection and the saver built on it."""

    name = "checkpointer"

    async def startup(self) -> None:
        """Open the connection and build the saver; the saver creates its tables lazily."""
        ...

    async def shutdown(self) -> None:
        """Close the connection the saver uses."""
        ...

    async def health_check(self) -> HealthStatus:
        """Run a trivial query on the checkpoint connection.

        Returns:
            HealthStatus: healthy when the query succeeds.
        """
        ...

    @property
    def saver(self) -> AsyncSqliteSaver:
        """The saver passed to `create_deep_agent(checkpointer=...)`."""
        ...


@cache
def get_checkpointer() -> Checkpointer:
    """Return the process-wide checkpointer client."""
    ...
