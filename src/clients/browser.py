"""The browser client: a Stagehand session on a local Chromium browser, used by the portal sub-agents.

The portal is an optional capability. If the browser cannot start (none installed, `CHROME_PATH` wrong), the
client logs a warning and stays not ready, so the portal specs are left out of the agent and the rest of the
platform keeps running. Its health then reads healthy with the detail "portal off" (decision 94), so a machine
without a browser does not show a down API.
"""

import logging
from functools import cache

from stagehand import Stagehand, StagehandBrowser, local_browser

from src.clients.base import HealthStatus, ManagedClient
from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class Browser(ManagedClient):
    """Launches the local browser and creates the Stagehand client on it."""

    name = "browser"

    def __init__(self) -> None:
        self._browser: StagehandBrowser | None = None
        self._stagehand: Stagehand | None = None
        self._off_reason = "not started"

    async def startup(self) -> None:
        """Launch the browser (`CHROME_PATH`, `BROWSER_HEADLESS`) and create the Stagehand client.

        A launch failure is not fatal: it is logged with its reason and the client stays not ready.
        """
        try:
            self._browser, self._stagehand = await _launch()
        except (RuntimeError, OSError, TimeoutError) as exc:
            self._off_reason = f"{type(exc).__name__}: {exc}"
            logger.warning("browser not started, portal sub-agents are off: %s", self._off_reason)
            return
        self._ready = True

    async def shutdown(self) -> None:
        """Close the Stagehand client, then the browser."""
        self._ready = False
        stagehand, browser = self._stagehand, self._browser
        self._stagehand, self._browser, self._off_reason = None, None, "stopped"
        try:
            if stagehand is not None:
                await stagehand.close()
        finally:
            if browser is not None:
                await browser.close()

    async def health_check(self) -> HealthStatus:
        """Report the browser; a browser that never started is the portal switched off, not an outage.

        Returns:
            HealthStatus: always healthy; the detail says whether the portal sub-agents are on.
        """
        if self._ready:
            return HealthStatus(healthy=True, detail="portal on")
        return HealthStatus(healthy=True, detail=f"portal off: {self._off_reason}")

    @property
    def stagehand(self) -> Stagehand:
        """The Stagehand client passed to `StagehandMiddleware`; raises when the browser is not started."""
        self._require_ready()
        if self._stagehand is None:
            raise RuntimeError("browser client is ready but holds no Stagehand client")
        return self._stagehand

    @property
    def session(self) -> StagehandBrowser:
        """The launched browser, whose context takes the per-run domain policy; raises when not started."""
        self._require_ready()
        if self._browser is None:
            raise RuntimeError("browser client is ready but holds no browser")
        return self._browser


async def _launch() -> tuple[StagehandBrowser, Stagehand]:
    """Launch the browser and attach Stagehand, closing the browser again if the attach fails."""
    settings = get_settings()
    browser = await local_browser.launch(executable_path=settings.chrome_path, headless=settings.browser_headless)
    try:
        return browser, await Stagehand.create(browser=browser)
    except BaseException:
        await browser.close()
        raise


@cache
def get_browser() -> Browser:
    """Return the process-wide browser client."""
    return Browser()
