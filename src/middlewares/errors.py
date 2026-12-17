"""Turning tool exceptions into tool messages the agent can act on, for `ToolErrorMiddleware`.

Our tools and this middleware share one plain-line result shape (PROMPT-RULES R1): `Done: ...` from a tool,
`Refused: ... Next: ...` for a code guard, `Unavailable: ... Next: ...` for an external system that failed
after its retries. Library-written messages (a firm rejection, a schema validation error) are not reshaped.
"""

import logging

from langchain.agents.middleware.types import ToolCallRequest

from src.config.errors import GuardError, IntegrationError

logger = logging.getLogger(__name__)

UNAVAILABLE_NEXT = "carry on with other work, or end the wake; a later retry will not send it twice"


async def tool_error_message(error: Exception, request: ToolCallRequest) -> str | None:
    """Map a tool exception to a tool message, or let it propagate.

    A `GuardError` becomes its reason and next step, so the agent can fix the call. An `IntegrationError`
    that outlived its retries says the action may not have happened. Anything else returns None and
    propagates, so the wake fails loudly and retries with backoff.

    Args:
        error: the exception the tool raised.
        request: the tool call that raised it.

    Returns:
        str | None: the tool message text, or None to propagate.
    """
    name = request.tool_call["name"]
    if isinstance(error, GuardError):
        logger.info("tool %s refused by a guard: %s", name, error)
        return f"Refused: {error.reason}. Next: {error.next_step}."
    if isinstance(error, IntegrationError):
        logger.warning("tool %s failed after retries: %s", name, error)
        reason = f"{name} could not reach an external system ({error}); it may not have gone out"
        return f"Unavailable: {reason}. Next: {UNAVAILABLE_NEXT}."
    return None
