"""The FastAPI app: lifespan, request-id and CORS middleware, and every router.

Logging and telemetry are set up at import, before any client starts. The lifespan refuses to start
without `ANTHROPIC_API_KEY`, starts the clients in order (`clients.lifecycle`) and stops them in
reverse, flushing telemetry last. CORS allows only the Streamlit origin (A20).

Run from the repository root: `uv run uvicorn src.main:app`.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from integrations import cms_routes, portal
from src.agents.profiles import register_profiles
from src.clients.lifecycle import start_clients, stop_clients
from src.config.logger import request_id_var, setup_logging
from src.config.settings import get_settings
from src.config.telemetry import setup_telemetry, shutdown_telemetry
from src.controllers import router
from src.worker import run_worker

setup_logging(get_settings().log_level)
setup_telemetry(get_settings())
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the clients, register the harness profile and start the worker; on exit, stop the worker,
    then the clients, and flush telemetry (SPEC 14.1).

    The started clients are kept on `app.state.clients` for `GET /health`. The worker runs only when
    `RUN_WORKER` is true; the scenario runner drives `advance_to` itself.

    Args:
        app: the app being served.

    Yields:
        None: while the app serves requests.

    Raises:
        RuntimeError: when `ANTHROPIC_API_KEY` is not set (decision 66).
    """
    settings = get_settings()
    if settings.anthropic_api_key is None:
        raise RuntimeError("ANTHROPIC_API_KEY is not set; add it to .env")
    app.state.clients = await start_clients(app)
    register_profiles(settings)
    stop = asyncio.Event()
    worker = asyncio.create_task(run_worker(stop), name="worker") if settings.run_worker else None
    try:
        yield
    finally:
        stop.set()
        if worker is not None:
            await worker
        await stop_clients(app.state.clients)
        shutdown_telemetry()


async def request_id_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Tag the request with an id (from `X-Request-ID` or new) for every log line it causes, log it
    at debug level, and echo the id on the response.

    Args:
        request: the incoming request.
        call_next: the rest of the stack.

    Returns:
        Response: the response, with `X-Request-ID` set.
    """
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_var.set(request_id)
    try:
        response = await call_next(request)
        logger.debug("%s %s -> %d", request.method, request.url.path, response.status_code)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    return response


def create_app() -> FastAPI:
    """Build the app: lifespan, CORS for `UI_ORIGIN`, the request-id middleware, the platform
    router, and the stub CMS and mock portal routers.

    Returns:
        FastAPI: the app.
    """
    app = FastAPI(title="HelloCounsel Assignment", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=[get_settings().ui_origin], allow_methods=["*"], allow_headers=["*"]
    )
    app.middleware("http")(request_id_middleware)
    app.include_router(router)
    app.include_router(cms_routes.router)
    app.include_router(portal.router)
    return app


app = create_app()
