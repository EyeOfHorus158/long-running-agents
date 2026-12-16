"""Turning tool exceptions into tool messages the agent can act on, for `ToolErrorMiddleware`."""

from langchain.agents.middleware.types import ToolCallRequest


async def tool_error_message(error: Exception, request: ToolCallRequest) -> str | None:
    """Map a tool exception to a tool message, or let it propagate.

    A `GuardError` becomes its message, so the agent fixes the call. An `IntegrationError` that
    outlived its retries becomes a short "temporarily unavailable" message. Anything else returns
    None and propagates, so the wake fails loudly and retries with backoff.

    Args:
        error: the exception the tool raised.
        request: the tool call that raised it.

    Returns:
        str | None: the tool message text, or None to propagate.
    """
    ...
