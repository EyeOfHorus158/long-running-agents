"""The voice sub-agent: places one call and returns a `CallSummary` (SPEC section 12).

Its system prompt is `skills/subagents/voice_caller/SKILL.md` (A7). It never pauses and denies
every file operation.
"""

from typing import Any

from deepagents import FilesystemPermission, SubAgent
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware, ToolErrorMiddleware

from src.agents.profiles import chat_model, subagent_prompt
from src.config.settings import get_settings
from src.middlewares.errors import tool_error_message
from src.models.agents import CallSummary
from src.tools.place_call import place_call

SUBAGENT_CALL_LIMIT = 10
NO_FILES = [FilesystemPermission(operations=["read", "write"], paths=["/**"], mode="deny")]
"""Sub-agents deny every file operation; the main agent passes what they need in the task description."""


def build_voice_caller() -> SubAgent:
    """Build the spec: `SUBAGENT_MODEL`, tool `place_call`, a call limit of 10 and the tool error
    middleware, `response_format=CallSummary`.

    Returns:
        SubAgent: the spec passed in `subagents=`.
    """
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        ModelCallLimitMiddleware(run_limit=SUBAGENT_CALL_LIMIT),
        ToolErrorMiddleware(aon_error=tool_error_message),
    ]
    return {
        "name": "voice_caller",
        "description": (
            "Calls this task's provider records office once and returns what the call established (reached, "
            "status, quoted date, fee, issues). Use it for what an email cannot settle quickly: confirming the "
            "request arrived, getting an expected date or a fee. Pass, one per line: Goal; Questions (in order); "
            "Client name and DOB; Treatment dates; Reference code; Request sent on. Without the goal or the "
            "client's name and DOB it returns without calling."
        ),
        "system_prompt": subagent_prompt("voice_caller"),
        "tools": [place_call],
        "model": chat_model(get_settings().subagent_model),
        "middleware": middleware,
        "response_format": CallSummary,
        "permissions": NO_FILES,
    }
