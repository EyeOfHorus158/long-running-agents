"""Tracing to a local Phoenix server, and the per-wake span.

When `PHOENIX_ENDPOINT` is set (such as `http://127.0.0.1:6006/v1/traces`), OpenInference's
`LangChainInstrumentor` sends every model, tool and sub-agent call over OTLP to Phoenix, which prices each
model call from its token counts. `wake_span` groups one wake's calls into one trace, tags it with the task
as the session (so Phoenix sums cost per task), and returns the trace id that `wake_finished` records.
With the endpoint unset nothing is instrumented and `wake_span` yields None. Phoenix is started by hand
(README), not by the app.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from openinference.instrumentation import using_session
from openinference.instrumentation.langchain import LangChainInstrumentor
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from src.config.settings import Settings

logger = logging.getLogger(__name__)

_provider: TracerProvider | None = None


def setup_telemetry(settings: Settings) -> None:
    """Instrument LangChain and register the OTLP exporter when `PHOENIX_ENDPOINT` is set.

    Called once at import of `src.main`, before any client starts.

    Args:
        settings: the endpoint and the Phoenix project name; tracing stays off when the endpoint is unset.
    """
    global _provider
    if not settings.phoenix_endpoint:
        logger.info("tracing off (PHOENIX_ENDPOINT unset)")
        return
    if _provider is not None:
        return
    provider = TracerProvider(resource=Resource({"openinference.project.name": settings.phoenix_project}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.phoenix_endpoint)))
    LangChainInstrumentor().instrument(tracer_provider=provider)
    _provider = provider
    logger.info("tracing to %s, project %s", settings.phoenix_endpoint, settings.phoenix_project)


def shutdown_telemetry() -> None:
    """Flush the spans still queued; called at every app shutdown. The SDK closes the exporter at exit."""
    if _provider is not None:
        _provider.force_flush()


@contextmanager
def wake_span(task_id: str, wake_id: str, reason: str) -> Iterator[str | None]:
    """Open one span around a whole wake, so every model and tool call nests under it.

    Args:
        task_id: the task being woken; also the Phoenix session, so cost adds up per task.
        wake_id: the id of this wake's `wake_started` event.
        reason: the wake reason, for filtering traces.

    Yields:
        str | None: the trace id (32 hex characters), or None while tracing is off.
    """
    if _provider is None:
        yield None
        return
    attributes = {
        "openinference.span.kind": "CHAIN",
        "session.id": task_id,
        "task.id": task_id,
        "wake.id": wake_id,
        "wake.reason": reason,
    }
    with (
        using_session(task_id),
        _provider.get_tracer(__name__).start_as_current_span(f"wake {reason}", attributes=attributes) as span,
    ):
        yield trace.format_trace_id(span.get_span_context().trace_id)
