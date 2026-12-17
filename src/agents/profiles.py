"""Agent setup shared by the builders: models, prompts, the file backend and permissions, and the harness
profile for the main model.

`chat_model` passes the API key from `Settings` explicitly: pydantic-settings reads `.env` into
`Settings` but does not export it to the process environment, so a bare model string would find no key
(decision 76). The harness profile trims DeepAgents' default tools and the general sub-agent.
"""

from functools import cache

from deepagents import FilesystemPermission, GeneralPurposeSubagentProfile, HarnessProfile, register_harness_profile
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from src.agents.prompts import TASK_TOOL_DESCRIPTION
from src.config.settings import MAX_OUTPUT_TOKENS, Settings, get_settings
from src.helpers.briefs import brief_paths
from src.playbooks.base import PLAYBOOKS_DIR

EXCLUDED_TOOLS = frozenset({"delete", "glob", "grep"})
SUBAGENT_EXCLUDED_TOOLS = EXCLUDED_TOOLS | {"ls", "read_file", "write_file", "edit_file"}
"""Sub-agents deny every file operation (`NO_FILES`), so they are offered no file tools at all."""
SKILLS_DIR = PLAYBOOKS_DIR.parent
SUBAGENTS_DIR = SKILLS_DIR / "subagents"


def chat_model(model_name: str) -> BaseChatModel:
    """Build a chat model from a `provider:model` name with the configured API key.

    Args:
        model_name: such as `settings.main_model`, "anthropic:claude-sonnet-5-5".

    Returns:
        BaseChatModel: the model, capped at `MAX_OUTPUT_TOKENS` per call.

    Raises:
        RuntimeError: when `ANTHROPIC_API_KEY` is not set.
    """
    key = get_settings().anthropic_api_key
    if key is None:
        raise RuntimeError(f"ANTHROPIC_API_KEY is not set; cannot build model {model_name}")
    return init_chat_model(model_name, api_key=key.get_secret_value(), max_tokens=MAX_OUTPUT_TOKENS)


@cache
def subagent_prompt(folder: str) -> str:
    """Read a sub-agent's SKILL.md as its system prompt, without the frontmatter (A7).

    Args:
        folder: the folder under `skills/subagents/`, such as "voice_caller".

    Returns:
        str: the prompt text.
    """
    text = (SUBAGENTS_DIR / folder / "SKILL.md").read_text(encoding="utf-8")
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def brief_permissions(client_id: str, task_id: str) -> list[FilesystemPermission]:
    """The case agent's file rules (SPEC 13.4), first match wins: write only the two briefs, read only this
    client's briefs and the skills."""
    return [
        FilesystemPermission(operations=["write"], paths=list(brief_paths(client_id, task_id))),
        FilesystemPermission(operations=["write"], paths=["/memory/**", "/skills/**"], mode="deny"),
        FilesystemPermission(operations=["read"], paths=[f"/memory/clients/{client_id}/**", "/skills/**"]),
        FilesystemPermission(operations=["read"], paths=["/memory/**"], mode="deny"),
    ]


def agent_backend() -> CompositeBackend:
    """State by default; `/skills/` and `/memory/` routed to the skills folder and `var/memory` (decision 40)."""
    memory_root = get_settings().data_dir.resolve() / "memory"
    return CompositeBackend(
        default=StateBackend(),
        routes={
            "/skills/": FilesystemBackend(root_dir=SKILLS_DIR, virtual_mode=True),
            "/memory/": FilesystemBackend(root_dir=memory_root, virtual_mode=True),
        },
    )


def register_profiles(settings: Settings) -> None:
    """Register a `HarnessProfile` for `MAIN_MODEL` with `excluded_tools={"delete", "glob", "grep"}`
    and the general-purpose sub-agent disabled, and replace the `task` tool description (P3). Register a
    second for `SUBAGENT_MODEL` that drops every file tool, since sub-agents may not touch files. Called once
    at startup, after the clients.

    DeepAgents finds a profile from a model instance by `<provider>:<model name>`, the settings string, so the
    sub-agent profile is skipped when both settings name the same model: the main agent needs its file tools.

    Args:
        settings: names the main model the profile is keyed by.
    """
    profile = HarnessProfile(
        excluded_tools=EXCLUDED_TOOLS,
        tool_description_overrides={"task": TASK_TOOL_DESCRIPTION},
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
    )
    register_harness_profile(settings.main_model, profile)
    if settings.subagent_model != settings.main_model:
        register_harness_profile(settings.subagent_model, HarnessProfile(excluded_tools=SUBAGENT_EXCLUDED_TOOLS))
