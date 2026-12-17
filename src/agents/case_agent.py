"""The generic case agent: built on every wake for one task, run on the task's own thread.

Built per wake (decision 26) so the file permissions match this client and task. Every build for a
firm has the same graph, so a paused run resumes. The briefs are not passed as `memory=`, which
caches them per thread (Spike 0 d); the wake message carries them. The thread id is the task id;
`TaskContext` goes in as `context=` on starts and resumes alike.
"""

import asyncio
from typing import Any, Literal

from deepagents import SubAgent, create_deep_agent
from langchain_core.messages import AnyMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from src.agents.approvals import build_interrupt_on
from src.agents.portal_agent import build_portal_agents
from src.agents.profiles import agent_backend, brief_permissions, chat_model
from src.agents.prompts import CASE_AGENT_PROMPT
from src.agents.voice_caller import build_voice_caller
from src.clients.browser import get_browser
from src.clients.checkpointer import get_checkpointer
from src.config.settings import RECURSION_LIMIT, get_settings
from src.middlewares import build_middleware
from src.models.agents import RunState
from src.models.firms import Firm
from src.models.providers import Provider
from src.models.tasks import TaskContext
from src.playbooks import Playbook
from src.tools import tools_for

CaseAgent = CompiledStateGraph[Any, TaskContext, Any, Any]
"""The compiled case agent: any state, `TaskContext` as its context."""


def _config(task_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": task_id}, "recursion_limit": RECURSION_LIMIT}


def enabled_subagents(playbook: Playbook, firm: Firm, provider: Provider | None) -> list[str]:
    """Name the playbook's sub-agents the firm enables; the portal ones only while the browser is ready.

    Args:
        playbook: the task's playbook.
        firm: the task's firm.
        provider: the task's provider; the portal specs need its portal map.

    Returns:
        list[str]: sub-agent names in the playbook's order.
    """
    portal_ready = provider is not None and provider.portal_map is not None and get_browser().ready
    capability = {"voice_caller": "voice_caller", "portal_submit": "portal", "portal_check": "portal"}
    return [
        name
        for name in playbook.config.allowed_subagents
        if capability.get(name) in firm.config.capabilities and (name == "voice_caller" or portal_ready)
    ]


def _subagents(playbook: Playbook, firm: Firm, provider: Provider | None) -> list[SubAgent]:
    names = enabled_subagents(playbook, firm, provider)
    specs = [build_voice_caller()] if "voice_caller" in names else []
    if provider is not None and {"portal_submit", "portal_check"} & set(names):
        specs += build_portal_agents(provider, get_browser().stagehand)
    return specs


async def build_case_agent(
    ctx: TaskContext, *, firm: Firm, playbook: Playbook, provider: Provider | None, final_wake: bool = False
) -> CaseAgent:
    """Assemble the agent for this wake with `create_deep_agent`.

    Tools are the playbook's allowed tools that the firm enables; sub-agents likewise, the portal
    ones only while the browser is healthy. Adds `interrupt_on`, the middleware stack, the composite
    backend and permissions (SPEC 13.4), the playbook skill, the checkpointer and
    `context_schema=TaskContext`. A final wake keeps the same `interrupt_on`, so the graph matches
    the thread's, but has none of our tools and no sub-agents.

    Args:
        ctx: the wake's context.
        firm: the task's firm.
        playbook: the task's playbook.
        provider: the task's provider, needed for the portal specs.
        final_wake: build with no side-effecting tools, for the closure and deadline wake.

    Returns:
        CaseAgent: the compiled agent.
    """
    return await asyncio.to_thread(_compile, ctx, firm, playbook, provider, final_wake)


def _compile(
    ctx: TaskContext, firm: Firm, playbook: Playbook, provider: Provider | None, final_wake: bool
) -> CaseAgent:
    """Build synchronously. The first build in a process blocks for seconds on lazy imports, so
    `build_case_agent` runs this in a worker thread to keep the API answering."""
    all_tools = tools_for(playbook.config, firm)
    all_subagents = _subagents(playbook, firm, provider)
    interrupt_on = build_interrupt_on(
        firm, playbook, {t.name for t in all_tools}, {spec["name"] for spec in all_subagents}
    )
    agent: CaseAgent = create_deep_agent(
        model=chat_model(get_settings().main_model),
        tools=[] if final_wake else all_tools,
        system_prompt=CASE_AGENT_PROMPT,
        middleware=build_middleware(),
        subagents=[] if final_wake else all_subagents,
        skills=["/skills/playbooks/"],
        permissions=brief_permissions(ctx.client_id, ctx.task_id),
        backend=agent_backend(),
        interrupt_on=interrupt_on,
        context_schema=TaskContext,
        checkpointer=get_checkpointer().saver,
        name="case_agent",
    )
    return agent


async def run_state(agent: CaseAgent, task_id: str) -> RunState:
    """Read the thread's state from `aget_state` (Spike 0 a, e, f).

    Paused when the state has an interrupt; mid-step when `next` is non-empty without one (for
    example `["tools"]` after a crash during a tool); fresh when `next` is empty. Pinned skills are
    the names on messages whose `additional_kwargs["lc_source"]` is "pinned_skill".

    Args:
        agent: the compiled agent.
        task_id: the task, which is the thread id.

    Returns:
        RunState: the state, with the interrupt id and value when paused.
    """
    state = await agent.aget_state(_config(task_id))
    pinned = frozenset(
        str(m.additional_kwargs.get("skill", {}).get("name"))
        for m in state.values.get("messages", [])
        if m.additional_kwargs.get("lc_source") == "pinned_skill"
    )
    if state.interrupts:
        interrupt = state.interrupts[0]
        value = interrupt.value if isinstance(interrupt.value, dict) else None
        return RunState(kind="paused", interrupt_id=interrupt.id, interrupt_value=value, pinned_skills=pinned)
    kind: Literal["midstep", "fresh"] = "midstep" if state.next else "fresh"
    return RunState(kind=kind, interrupt_id=None, interrupt_value=None, pinned_skills=pinned)


async def thread_messages(agent: CaseAgent, task_id: str) -> list[AnyMessage]:
    """Return the thread's messages, oldest first, for the wake's agent note."""
    state = await agent.aget_state(_config(task_id))
    return list(state.values.get("messages", []))


async def start(agent: CaseAgent, ctx: TaskContext, message: str, *, pin: str | None) -> None:
    """Invoke the agent with a wake message.

    Args:
        agent: the compiled agent.
        ctx: the wake's context.
        message: the rendered wake message.
        pin: the playbook skill to pin, when the thread holds no pinned skill yet; else None.
    """
    payload: dict[str, Any] = {"messages": [HumanMessage(message)]}
    if pin:
        payload["pinned_skills"] = [pin]
    await agent.ainvoke(payload, _config(ctx.task_id), context=ctx)


async def resume(agent: CaseAgent, ctx: TaskContext, decisions: list[dict[str, Any]] | None) -> None:
    """Resume a paused run with decisions, or continue a mid-step run with None (A22).

    A continue runs the interrupted tool again (Spike 0 f). If HITL rejects the decisions with
    `ValueError`, the rejected value stays stored on the thread and would fail every later resume
    (Spike 0 c), so it is cleared with `aupdate_state(config, None)` before the error is re-raised.

    Args:
        agent: the compiled agent.
        ctx: the wake's context.
        decisions: one decision per paused action, already validated by code, or None to continue.
    """
    config = _config(ctx.task_id)
    if decisions is None:
        await agent.ainvoke(None, config, context=ctx)
        return
    try:
        await agent.ainvoke(Command(resume={"decisions": decisions}), config, context=ctx)
    except ValueError:
        await agent.aupdate_state(config, None)
        raise
