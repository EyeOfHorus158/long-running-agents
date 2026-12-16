"""`GET /health`: every client's health and the worker's last tick."""

from datetime import datetime

from fastapi import APIRouter, Request, Response

from src.clients.base import HealthStatus
from src.clients.lifecycle import health_all
from src.models.common import StrictModel
from src.worker import last_tick_at

router = APIRouter(tags=["health"])


class HealthReport(StrictModel):
    """Overall health: healthy only when every client is."""

    healthy: bool
    clients: dict[str, HealthStatus]
    last_tick_at: datetime | None


@router.get("/health")
async def health(request: Request, response: Response) -> HealthReport:
    """Collect client health with `health_all` and the worker's `last_tick_at`; 503 when unhealthy.

    Args:
        request: gives access to the started clients on `app.state`.
        response: used to set the status code.

    Returns:
        HealthReport: the report.
    """
    clients = await health_all(getattr(request.app.state, "clients", []))
    healthy = bool(clients) and all(status.healthy for status in clients.values())
    if not healthy:
        response.status_code = 503
    return HealthReport(healthy=healthy, clients=clients, last_tick_at=last_tick_at())
