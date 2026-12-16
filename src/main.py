"""The FastAPI app: lifespan, request-id and CORS middleware, and every router.

Logging and telemetry are set up at import, before any client starts. The lifespan starts the
clients in order (`clients.lifecycle`), then the worker when `RUN_WORKER` is set, and stops them in
reverse, flushing telemetry last. CORS allows only the Streamlit origin (A20).

Run from the repository root: `uv run uvicorn src.main:app`.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the clients and the worker; on exit, stop the worker, the clients and telemetry.

    The started clients are kept on `app.state.clients` for `GET /health`.

    Args:
        app: the app being served.

    Yields:
        None: while the app serves requests.
    """
    ...


async def request_id_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Tag the request with an id (from `X-Request-ID` or new), log it, and echo it on the response.

    Args:
        request: the incoming request.
        call_next: the rest of the stack.

    Returns:
        Response: the response, with `X-Request-ID` set.
    """
    ...


def create_app() -> FastAPI:
    """Build the app: lifespan, CORS for `UI_ORIGIN`, the request-id middleware, the platform
    router, and the stub CMS and mock portal routers.

    Returns:
        FastAPI: the app.
    """
    ...


app = create_app()
