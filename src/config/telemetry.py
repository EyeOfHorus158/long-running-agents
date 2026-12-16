"""Tracing setup and the per-wake span.

Until CP9 `wake_span` is a no-op that yields no trace id. From CP9, OpenInference's
`LangChainInstrumentor` exports agent traces over OTLP to a local Phoenix server, and the span id
of each wake is recorded in its `wake_finished` event so the timeline links to the trace.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from src.config.settings import Settings


def setup_telemetry(settings: Settings) -> None:
    """Instrument LangChain and register the OTLP exporter when `PHOENIX_ENDPOINT` is set.

    Called at import of `src.main`, before any client starts.

    Args:
        settings: the process settings; tracing stays off when the endpoint is unset.
    """
    ...


def shutdown_telemetry() -> None:
    """Flush and close the exporter; the last step of shutdown."""
    ...


@contextmanager
def wake_span(task_id: str, wake_id: str, reason: str) -> Iterator[str | None]:
    """Open one span around a whole wake, so every model and tool call nests under it.

    Args:
        task_id: the task being woken; recorded as a span attribute.
        wake_id: the id of this wake's `wake_started` event.
        reason: the wake reason, for filtering traces.

    Yields:
        str | None: the trace id, or None while tracing is off.
    """
    ...
