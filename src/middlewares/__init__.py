"""The middleware stack passed as `middleware=` (SPEC section 13.3).

DeepAgents places this list at slot 6, before Skills, caching, Memory and HITL, so HITL reviews
once after the model turn and a retry never asks the reviewer again.
"""

from langchain.agents.middleware import AgentMiddleware


def build_middleware() -> list[AgentMiddleware]:
    """Build the stack, outermost first.

    1. `ToolErrorMiddleware(aon_error=tool_error_message)`
    2. `ToolRetryMiddleware(max_retries=2, retry_on=(IntegrationError,), on_failure="error")`
    3. `ModelRetryMiddleware(max_retries=2)`
    4. `ModelCallLimitMiddleware(run_limit=MODEL_CALLS_PER_WAKE, exit_behavior="end")`
    5. `ToolCallLimitMiddleware(run_limit=TOOL_CALLS_PER_WAKE)`
    6. `ResumeNoticeMiddleware`
    7. `BriefCheckMiddleware`

    Returns:
        list[AgentMiddleware]: the stack.
    """
    ...
