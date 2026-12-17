"""The middleware stack passed as `middleware=` (SPEC section 13.3).

DeepAgents places this list at slot 6, before Skills, caching, Memory and HITL, so HITL reviews
once after the model turn and a retry never asks the reviewer again.
"""

from typing import Any

from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolCallLimitMiddleware,
    ToolErrorMiddleware,
    ToolRetryMiddleware,
)

from src.config.errors import IntegrationError
from src.config.settings import MODEL_CALLS_PER_WAKE, TOOL_CALLS_PER_WAKE
from src.middlewares.errors import tool_error_message
from src.middlewares.notices import BriefCheckMiddleware, ResumeNoticeMiddleware
from src.middlewares.portal import PortalRunMiddleware


def build_middleware() -> list[AgentMiddleware[Any, Any, Any]]:
    """Build the stack, outermost first.

    1. `ToolErrorMiddleware(aon_error=tool_error_message)`
    2. `ToolRetryMiddleware(max_retries=2, retry_on=(IntegrationError,), on_failure="error")`
    3. `ModelRetryMiddleware(max_retries=2, on_failure="error")`: a model outage fails the wake, which then
       retries with backoff; the default would write an error message and let the wake finish (decision 80)
    4. `ModelCallLimitMiddleware(run_limit=MODEL_CALLS_PER_WAKE, exit_behavior="end")`
    5. `ToolCallLimitMiddleware(run_limit=TOOL_CALLS_PER_WAKE)`
    6. `ResumeNoticeMiddleware`
    7. `BriefCheckMiddleware`
    8. `PortalRunMiddleware`: guards and records `task` calls to the portal sub-agents, innermost so a
       refusal it raises is formatted by `ToolErrorMiddleware` and is never retried (decision 94)

    Returns:
        list[AgentMiddleware[Any, Any, Any]]: the stack; each item keeps its own state and context types.
    """
    return [
        ToolErrorMiddleware(aon_error=tool_error_message),
        ToolRetryMiddleware(max_retries=2, retry_on=(IntegrationError,), on_failure="error"),
        ModelRetryMiddleware(max_retries=2, on_failure="error"),
        ModelCallLimitMiddleware(run_limit=MODEL_CALLS_PER_WAKE, exit_behavior="end"),
        ToolCallLimitMiddleware(run_limit=TOOL_CALLS_PER_WAKE),
        ResumeNoticeMiddleware(),
        BriefCheckMiddleware(),
        PortalRunMiddleware(),
    ]
