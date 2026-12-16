"""Start, stop and health-check every lifecycle client in a fixed order (SPEC section 14.1).

Start order: Clock, Database, `seed_platform`, Checkpointer, Integrations, Browser, then
`register_profiles`. Stop order is the reverse. Telemetry is set up at import of `src.main` and
flushed last, after this module's `stop_clients`.
"""

from fastapi import FastAPI

from src.clients.base import HealthStatus, ManagedClient


async def start_clients(app: FastAPI) -> list[ManagedClient]:
    """Start every client in order and seed the platform once the database is up.

    Args:
        app: the FastAPI app, used to build the in-process HTTP client for stub webhooks.

    Returns:
        list[ManagedClient]: the started clients, in start order.
    """
    ...


async def stop_clients(clients: list[ManagedClient]) -> None:
    """Stop the given clients in reverse order, logging and continuing past any failure.

    Args:
        clients: the list `start_clients` returned.
    """
    ...


async def health_all(clients: list[ManagedClient]) -> dict[str, HealthStatus]:
    """Collect every client's health for `GET /health`.

    Args:
        clients: the started clients.

    Returns:
        dict[str, HealthStatus]: health by client name.
    """
    ...
