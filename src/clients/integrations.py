"""The integrations client: holds the `Integrations` bundle that services call through.

The lifespan configures it with the seeded firms and an in-process HTTP client
(`httpx.AsyncClient(transport=ASGITransport(app))`), so stub webhooks reach our own routes (A8).
"""

from functools import cache

import httpx

from integrations.base import Integrations
from src.clients.base import HealthStatus, ManagedClient
from src.models.firms import Firm


class IntegrationsClient(ManagedClient):
    """Builds the bundle from the registry at startup and opens the stub store."""

    name = "integrations"

    def configure(self, *, http: httpx.AsyncClient, firms: list[Firm]) -> None:
        """Give the client what `build_integrations` needs; called before `startup`.

        Args:
            http: the in-process HTTP client for stub webhooks.
            firms: every seeded firm, so each gets its CMS adapter.
        """
        ...

    async def startup(self) -> None:
        """Open the stub store and build the bundle with `build_integrations`."""
        ...

    async def shutdown(self) -> None:
        """Close the stub store."""
        ...

    async def health_check(self) -> HealthStatus:
        """Report whether the bundle is built and the stub store answers.

        Returns:
            HealthStatus: healthy when both hold.
        """
        ...

    @property
    def bundle(self) -> Integrations:
        """The integrations bundle; raises before startup."""
        ...


@cache
def get_integrations() -> IntegrationsClient:
    """Return the process-wide integrations client."""
    ...
