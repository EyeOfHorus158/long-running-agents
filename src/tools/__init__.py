"""The tool registry: every tool the case agent can have, and the per-wake selection.

Each tool is an async `@tool` taking `runtime: ToolRuntime[TaskContext]`. It validates its input
and calls one service; every id comes from `runtime.context`, never from the model.
"""

from typing import get_args

from langchain.tools import BaseTool

from src.models.firms import Capability, Firm
from src.models.playbooks import PlaybookConfig
from src.tools.ask_firm import ask_firm
from src.tools.pay_invoice import pay_invoice
from src.tools.send_message import send_message
from src.tools.submit_task import submit_task
from src.tools.update_progress import update_progress
from src.tools.update_provider import update_provider
from src.tools.upload_document import upload_document
from src.tools.wait import wait

TOOLS: dict[str, BaseTool] = {
    t.name: t
    for t in (
        send_message,
        ask_firm,
        pay_invoice,
        wait,
        update_provider,
        upload_document,
        update_progress,
        submit_task,
    )
}
"""Main-agent tools by name. `place_call` belongs to the voice sub-agent and is not listed here."""

OPTIONAL: frozenset[str] = frozenset(get_args(Capability))
"""Tools and sub-agents a firm must switch on in `capabilities`; everything else is core."""


def tools_for(playbook: PlaybookConfig, firm: Firm, *, final_wake: bool = False) -> list[BaseTool]:
    """Select the tools for one wake: the playbook's allowed tools, minus optional ones the firm
    has not enabled. A final wake after closure or the deadline gets none of them, only the
    built-in file tools for the brief.

    Args:
        playbook: the task's playbook config.
        firm: the task's firm.
        final_wake: whether this is the brief-only final wake.

    Returns:
        list[BaseTool]: the tools, in the playbook's order.
    """
    if final_wake:
        return []
    enabled = firm.config.capabilities
    return [
        TOOLS[name] for name in playbook.allowed_tools if name in TOOLS and (name not in OPTIONAL or name in enabled)
    ]
