"""The integrations client: holds the `Integrations` bundle that services call through.

The lifespan configures it with the seeded firms and an in-process HTTP client
(`httpx.AsyncClient(transport=ASGITransport(app))`), so stub webhooks reach our own routes (A8).
It also points the stub store's clock at the platform clock, so stub times follow simulated time.
"""

from functools import cache

import httpx

from integrations.base import Integrations, build_integrations
from integrations.store import get_store
from src.clients.base import HealthStatus, ManagedClient
from src.clients.clock import get_clock
from src.config.settings import get_settings
from src.models.firms import Firm


class IntegrationsClient(ManagedClient):
    """Builds the bundle from the registry at startup and opens the stub store."""

    name = "integrations"

    def __init__(self) -> None:
        """Start unconfigured; `configure` then `startup`."""
        self._http: httpx.AsyncClient | None = None
        self._firms: list[Firm] = []
        self._bundle: Integrations | None = None

    def configure(self, *, http: httpx.AsyncClient, firms: list[Firm]) -> None:
        """Give the client what `build_integrations` needs; called before `startup`.

        Args:
            http: the in-process HTTP client for stub webhooks; this client closes it at shutdown.
            firms: every seeded firm, so each gets its CMS adapter.
        """
        self._http, self._firms = http, firms

    async def startup(self) -> None:
        """Open the stub store and build the bundle with `build_integrations`."""
        if self._http is None:
            raise RuntimeError("IntegrationsClient.configure() must run before startup()")
        store = get_store()
        store.now = get_clock().now
        await store.open()
        try:
            self._bundle = build_integrations(get_settings(), self._firms, self._http)
        except BaseException:
            await store.close()
            raise
        self._ready = True

    async def shutdown(self) -> None:
        """Close the stub store and the HTTP client."""
        self._ready = False
        self._bundle = None
        await get_store().close()
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def health_check(self) -> HealthStatus:
        """Report whether the bundle is built and the stub store answers.

        Returns:
            HealthStatus: healthy when both hold.
        """
        if not self._ready or self._bundle is None:
            return HealthStatus(healthy=False, detail="not started")
        row = await get_store().fetch_one("SELECT COUNT(*) AS n FROM outbox")
        return HealthStatus(
            healthy=True, detail=f"{len(self._bundle.cms)} CMS adapters, {row['n'] if row else 0} outbox rows"
        )

    @property
    def bundle(self) -> Integrations:
        """The integrations bundle; raises before startup."""
        self._require_ready()
        if self._bundle is None:
            raise RuntimeError("integrations bundle missing; startup() did not complete")
        return self._bundle


@cache
def get_integrations() -> IntegrationsClient:
    """Return the process-wide integrations client."""
    return IntegrationsClient()
