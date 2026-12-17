"""Start, stop and health-check every lifecycle client in a fixed order (SPEC section 14.1).

Start order: Clock, Database, `seed_platform`, Checkpointer, Integrations, Browser, then
`register_profiles`. Stop order is the reverse. Telemetry is set up at import of `src.main` and
flushed last, after this module's `stop_clients`. Once the integrations are up, the stub CMS is
seeded from `seed/clients.yaml` (stub world only; a real CMS already holds its clients).
"""

import logging
from pathlib import Path

import httpx
from fastapi import FastAPI

from integrations.cms_seed import seed_cms
from src.clients.base import HealthStatus, ManagedClient
from src.clients.browser import get_browser
from src.clients.checkpointer import get_checkpointer
from src.clients.clock import get_clock
from src.clients.database import get_database
from src.clients.integrations import get_integrations
from src.services.firms import list_firms
from src.services.seed import seed_platform

logger = logging.getLogger(__name__)

SEED_DIR = Path("seed")


async def start_clients(app: FastAPI) -> list[ManagedClient]:
    """Start every client in order and seed the platform once the database is up.

    If a step fails, the clients already started are stopped before the error propagates.

    Args:
        app: the FastAPI app, used to build the in-process HTTP client for stub webhooks.

    Returns:
        list[ManagedClient]: the started clients, in start order.
    """
    started: list[ManagedClient] = []
    try:
        for client in (get_clock(), get_database()):
            await client.startup()
            started.append(client)
        await seed_platform(SEED_DIR)
        checkpointer = get_checkpointer()
        await checkpointer.startup()
        started.append(checkpointer)
        started.append(await _start_integrations(app))
        browser = get_browser()
        await browser.startup()
        started.append(browser)
    except BaseException:
        await stop_clients(started)
        raise
    logger.info("clients started: %s", ", ".join(c.name for c in started))
    return started


async def _start_integrations(app: FastAPI) -> ManagedClient:
    """Start the integrations bundle, expose it to the stub routes, and seed the stub CMS."""
    integrations = get_integrations()
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://platform.local")
    integrations.configure(http=http, firms=await list_firms())
    try:
        await integrations.startup()
        app.state.integrations = integrations.bundle
        loaded = await seed_cms(integrations.bundle.cms, SEED_DIR / "clients.yaml", SEED_DIR / "documents")
    except BaseException:
        await integrations.shutdown()
        raise
    logger.info("stub CMS holds %d clients", loaded)
    return integrations


async def stop_clients(clients: list[ManagedClient]) -> None:
    """Stop the given clients in reverse order, logging and continuing past any failure.

    Args:
        clients: the list `start_clients` returned.
    """
    for client in reversed(clients):
        try:
            await client.shutdown()
        except Exception:
            logger.exception("shutdown of %s failed", client.name)


async def health_all(clients: list[ManagedClient]) -> dict[str, HealthStatus]:
    """Collect every client's health for `GET /health`.

    A health check that raises counts as unhealthy, with the error as its detail.

    Args:
        clients: the started clients.

    Returns:
        dict[str, HealthStatus]: health by client name.
    """
    report: dict[str, HealthStatus] = {}
    for client in clients:
        try:
            report[client.name] = await client.health_check()
        except Exception as exc:
            report[client.name] = HealthStatus(healthy=False, detail=f"{type(exc).__name__}: {exc}")
    return report
