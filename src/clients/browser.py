"""The browser client: a Stagehand session on local Chrome, used by the portal sub-agents.

If Chrome cannot start, the client reports unhealthy and the portal specs are left out of the
agent, so the rest of the platform keeps running (SPEC section 14.1).
"""

from functools import cache

from stagehand import Stagehand

from src.clients.base import HealthStatus, ManagedClient


class Browser(ManagedClient):
    """Launches local Chrome and creates the Stagehand client on it."""

    name = "browser"

    async def startup(self) -> None:
        """Launch Chrome (`BROWSER_HEADLESS`) and create the Stagehand client; failure is not fatal."""
        ...

    async def shutdown(self) -> None:
        """Close the Stagehand client and Chrome."""
        ...

    async def health_check(self) -> HealthStatus:
        """Report whether Chrome is up.

        Returns:
            HealthStatus: unhealthy when startup failed.
        """
        ...

    @property
    def stagehand(self) -> Stagehand:
        """The Stagehand client passed to `StagehandMiddleware`; raises when unhealthy."""
        ...


@cache
def get_browser() -> Browser:
    """Return the process-wide browser client. It is not started before CP10, so `ready` is False and
    the portal specs stay out of the agent."""
    return Browser()
