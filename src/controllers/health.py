"""`GET /health`: every client's health and the worker's last tick."""

from datetime import datetime

from fastapi import APIRouter, Request

from src.clients.base import HealthStatus
from src.models.common import StrictModel

router = APIRouter(tags=["health"])


class HealthReport(StrictModel):
    """Overall health: healthy only when every client is."""

    healthy: bool
    clients: dict[str, HealthStatus]
    last_tick_at: datetime | None


@router.get("/health")
async def health(request: Request) -> HealthReport:
    """Collect client health with `health_all` and the worker's `last_tick_at`.

    Args:
        request: gives access to the started clients on `app.state`.

    Returns:
        HealthReport: the report.
    """
    ...
