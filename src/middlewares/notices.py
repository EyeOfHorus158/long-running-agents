"""One-off notices added to the conversation by code (decisions 2 and 34).

Notices go in as labelled `HumanMessage` blocks, not system messages, because the Anthropic API
rejects non-consecutive system messages. Each is added at most once per `wake_id`: the label sits in
`additional_kwargs` (`lc_source` and `wake_id`), so a retried model call finds it in the state. The text is
wrapped in the `<platform_notice>` tag the system prompt describes (PROMPT-RULES H6); wording lives in
`agents/notices.py`.
"""

from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.runtime import Runtime

from src.agents.notices import RESUME_SOURCE, brief_nudge, notice
from src.config.settings import get_settings
from src.helpers.briefs import brief_mtime
from src.models.tasks import TaskContext

RESUME_NOTICE = "resume_notice"
BRIEF_CHECK = "brief_check"


def _labelled(text: str, source: str, wake_id: str) -> HumanMessage:
    return HumanMessage(content=text, additional_kwargs={"lc_source": source, "wake_id": wake_id})


def has_notice(messages: list[AnyMessage], source: str, wake_id: str) -> bool:
    """Whether a notice of this kind was already added in this wake.

    Args:
        messages: the thread's messages.
        source: the notice label, such as "resume_notice".
        wake_id: the current wake.

    Returns:
        bool: True when a matching labelled message exists.
    """
    return any(
        m.additional_kwargs.get("lc_source") == source and m.additional_kwargs.get("wake_id") == wake_id
        for m in messages
    )


class ResumeNoticeMiddleware(AgentMiddleware[AgentState[Any], TaskContext, Any]):
    """Before the first model call after a resume, add what changed while the agent waited."""

    async def abefore_model(self, state: AgentState[Any], runtime: Runtime[TaskContext]) -> dict[str, Any] | None:
        """Add `ctx.resume_notice` once for this wake, when there is one.

        Args:
            state: the agent state.
            runtime: carries the `TaskContext`.

        Returns:
            dict[str, Any] | None: a messages update, or None.
        """
        ctx = runtime.context
        if not ctx.resume_notice or has_notice(state["messages"], RESUME_NOTICE, ctx.wake_id):
            return None
        text = notice(RESUME_SOURCE, ctx.resume_notice)
        return {"messages": [_labelled(text, RESUME_NOTICE, ctx.wake_id)]}


class BriefCheckMiddleware(AgentMiddleware[AgentState[Any], TaskContext, Any]):
    """On a final answer, send the agent back once if it has not updated its task brief this wake."""

    @hook_config(can_jump_to=["model"])
    async def aafter_model(self, state: AgentState[Any], runtime: Runtime[TaskContext]) -> dict[str, Any] | None:
        """Compare the brief's mtime with `ctx.brief_mtime`; if unchanged and no nudge yet, add one
        and jump back to the model.

        Args:
            state: the agent state; acts only when the last message has no tool calls.
            runtime: carries the `TaskContext`.

        Returns:
            dict[str, Any] | None: a messages update with `jump_to: "model"`, or None.
        """
        messages = state["messages"]
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        ctx = runtime.context
        if has_notice(messages, BRIEF_CHECK, ctx.wake_id):
            return None
        if brief_mtime(get_settings().data_dir, ctx.client_id, ctx.task_id) != ctx.brief_mtime:
            return None
        return {"messages": [_labelled(brief_nudge(ctx.brief_path), BRIEF_CHECK, ctx.wake_id)], "jump_to": "model"}
