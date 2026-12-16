"""The playbook contract: one subclass per use case (PRD section 8).

A playbook is the use-case seam. Its `playbook.yaml` holds the declarative part (message kinds,
allowed tools, cadence); its subclass holds the typed inputs, progress and outcome, and the few
rules code enforces for that use case. Nothing else in the platform knows which use case runs.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

import yaml
from pydantic import BaseModel

from src.models.cms import CmsTaskRecord
from src.models.documents import DocumentCheck
from src.models.events import Event
from src.models.playbooks import CaseFacts, PlaybookConfig
from src.models.tasks import Task

PLAYBOOKS_DIR = Path(__file__).resolve().parents[2] / "skills" / "playbooks"


def load_config(skill: str) -> PlaybookConfig:
    """Read and validate `skills/playbooks/<skill>/playbook.yaml`.

    Args:
        skill: the skill folder name, which must equal the file's `skill` value.

    Returns:
        PlaybookConfig: the validated config; an invalid file fails at startup.

    Raises:
        ValueError: when the file's `skill` does not name its own folder.
    """
    raw = yaml.safe_load((PLAYBOOKS_DIR / skill / "playbook.yaml").read_text(encoding="utf-8"))
    config = PlaybookConfig.model_validate(raw)
    if config.skill != skill:
        raise ValueError(f"playbook.yaml in {skill}/ says skill={config.skill!r}")
    return config


class Playbook(ABC):
    """Typed schemas and enforced rules for one use case."""

    config: PlaybookConfig
    Inputs: ClassVar[type[BaseModel]]
    Progress: ClassVar[type[BaseModel]]
    Outcome: ClassVar[type[BaseModel]]
    agent_writable: ClassVar[frozenset[str]]
    """Progress fields the agent may set through `update_progress`; code writes the rest (A1)."""

    def __init__(self, config: PlaybookConfig) -> None:
        """Bind the loaded config.

        Args:
            config: this playbook's validated `playbook.yaml`.
        """
        self.config = config

    @abstractmethod
    def inputs_from_cms(self, record: CmsTaskRecord) -> BaseModel:
        """Build and validate the task inputs from a CMS task at intake.

        Args:
            record: the CMS task.

        Returns:
            BaseModel: an instance of `Inputs`.
        """
        ...

    @abstractmethod
    def missing_prerequisites(self, facts: CaseFacts) -> list[str]:
        """List the required case fields that are absent or invalid, for the wake message.

        Args:
            facts: the client, case, provider, task and inputs.

        Returns:
            list[str]: human-readable gaps; empty when the agent may proceed.
        """
        ...

    @abstractmethod
    def watched_fields(self) -> dict[str, set[str]]:
        """Name the CMS fields whose change matters, per resource, for the freshness diff.

        Returns:
            dict[str, set[str]]: field names keyed by "task", "matter" and "contact".
        """
        ...

    @abstractmethod
    def validate_outcome(self, outcome: BaseModel, events: list[Event]) -> None:
        """Check a submitted outcome against what actually happened.

        Args:
            outcome: an instance of `Outcome`.
            events: the task's timeline.

        Raises:
            GuardError: when the outcome claims something the events do not show.
        """
        ...

    @abstractmethod
    def deadline_outcome(self, task: Task, progress: BaseModel) -> BaseModel:
        """Build the outcome code submits when the deadline passes.

        Args:
            task: the task at its cap.
            progress: its validated `Progress`.

        Returns:
            BaseModel: an instance of `Outcome`.
        """
        ...

    @abstractmethod
    def render_case_section(self, facts: CaseFacts, checks: list[DocumentCheck]) -> str:
        """Render the CASE block of the wake message.

        Args:
            facts: the client, case, provider, task and inputs.
            checks: every document check for this task.

        Returns:
            str: the block's text.
        """
        ...

    @abstractmethod
    def digest_line(self, out_events: list[Event]) -> str | None:
        """Summarise one wake's outbound events as a single status line for the CMS thread.

        Args:
            out_events: the events this wake wrote with direction "out".

        Returns:
            str | None: the line, or None when nothing material happened.
        """
        ...
