"""The base class every lifecycle resource implements, and the health shape it reports."""

from abc import ABC, abstractmethod
from typing import ClassVar

from pydantic import BaseModel


class HealthStatus(BaseModel):
    """One client's health, as shown by `GET /health`."""

    healthy: bool
    detail: str = ""


class ManagedClient(ABC):
    """A resource with an explicit start, stop and health check.

    `startup` may be called again after `shutdown`, which is how the scenario runner restarts
    every client at a pause. Accessors on subclasses call `_require_ready` and so raise
    `RuntimeError` before startup.
    """

    name: ClassVar[str]
    _ready: bool = False

    @abstractmethod
    async def startup(self) -> None:
        """Open the resource; safe to call again after `shutdown`."""
        ...

    @abstractmethod
    async def shutdown(self) -> None:
        """Close the resource and release its handles."""
        ...

    @abstractmethod
    async def health_check(self) -> HealthStatus:
        """Report whether the resource is usable right now.

        Returns:
            HealthStatus: healthy flag and a short detail.
        """
        ...

    @property
    def ready(self) -> bool:
        """Whether `startup` has completed and `shutdown` has not run since."""
        return self._ready

    def _require_ready(self) -> None:
        """Refuse use before startup or after shutdown.

        Raises:
            RuntimeError: when the client is not started.
        """
        if not self._ready:
            raise RuntimeError(f"{self.name} client used before startup")
