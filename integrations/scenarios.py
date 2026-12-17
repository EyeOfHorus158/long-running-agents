"""Scenario models and the loader for `seed/scenarios.yaml`.

A scenario names a firm, client and provider, the CMS task staff create, reactive rules for staff,
the CMS, the provider and the client, and an expect block that `scripts/demo.py` checks (SPEC section 18).
"""

import logging
import re
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import Field, ValidationError, model_validator

from src.models.common import StrictModel

logger = logging.getLogger(__name__)

Trigger = Literal[
    "approval", "question", "request", "follow_up", "signature_request", "call", "portal_submit", "portal_check",
    "portal_deliver", "payment",
]  # fmt: skip
UNWATCHED_TRIGGERS = frozenset({"portal_check"})
"""Triggers the world cannot see: a status check on the mock portal leaves no row, so no rule can react to it."""
AFTER = r"^\d+(h|d|bd)$"
"""A delay after the trigger: hours, calendar days or business days."""
BOOL_TAG = "tag:yaml.org,2002:bool"


class ScenarioLoader(yaml.SafeLoader):
    """YAML with 1.2 booleans: only true and false. YAML 1.1 reads the rule key `on:` as the boolean True."""


ScenarioLoader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag != BOOL_TAG]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
ScenarioLoader.add_implicit_resolver(BOOL_TAG, re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))


class CmsTaskSpec(StrictModel):
    """The CMS task staff create at the start of a run."""

    type: str
    title: str
    inputs: dict[str, Any]


class StaffRule(StrictModel):
    """A scripted staff reply to the nth pause post of a kind."""

    on: Literal["approval", "question"]
    nth: int = Field(default=1, ge=1)
    after: str = Field(default="0h", pattern=AFTER)
    reply: str


class CmsRule(StrictModel):
    """A scripted CMS edit, fired on the nth occurrence of a trigger, at the trigger's time."""

    on: Trigger
    nth: int = Field(default=1, ge=1)
    do: Literal["patch_task", "patch_matter", "close_task"]
    set: dict[str, Any] = {}


class ProviderRule(StrictModel):
    """A scripted provider reaction: a message (`do`), or the answer to the nth call (`answer`).

    `do: portal_ready` makes the task's request on the mock portal ready, so a status check finds a Deliver
    button. Answer values such as "+3bd" or "+2d" become dates when the call is made. `since` names another provider
    rule: only occurrences of the trigger at or after that rule's reaction was delivered count, so a reply can
    answer the follow-up the agent sent about it rather than any earlier one.
    """

    name: str | None = None
    on: Trigger
    since: str | None = None
    nth: int = Field(default=1, ge=1)
    after: str = Field(default="0h", pattern=AFTER)
    do: Literal["email", "fax", "portal_ready", "none"] | None = None
    subject: str | None = None
    body: str | None = None
    attach: list[str] = []
    duplicate: bool = False
    answer: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _acts(self) -> Self:
        if self.do is None and self.answer is None:
            raise ValueError("a provider rule needs `do` or a call `answer`")
        if self.answer is not None and self.on != "call":
            raise ValueError("only `on: call` rules can carry an answer")
        return self


class ClientRule(StrictModel):
    """The client signs the provider's form sent for e-signature; the signed copy returns through e-sign."""

    on: Literal["signature_request"]
    nth: int = Field(default=1, ge=1)
    after: str = Field(default="0h", pattern=AFTER)
    attach: list[str] = Field(min_length=1)


class ExpectBlock(StrictModel):
    """Hard checks fail the run; soft checks print WARN. Interpreted by `scripts/demo_expect.py`."""

    hard: dict[str, Any]
    soft: dict[str, Any] = {}


class Scenario(StrictModel):
    """One scripted run."""

    title: str
    firm: str
    client: str
    provider: str
    cms_task: CmsTaskSpec
    restart_at: list[Literal["first_pause"]] = []
    firm_overrides: dict[str, Any] = {}
    staff: list[StaffRule] = []
    cms_rules: list[CmsRule] = []
    provider_rules: list[ProviderRule] = []
    client_rules: list[ClientRule] = []
    expect: ExpectBlock

    @model_validator(mode="after")
    def _rules_valid(self) -> Self:
        used = ({r.on for r in self.cms_rules} | {r.on for r in self.provider_rules}) & UNWATCHED_TRIGGERS
        if used:
            raise ValueError(f"no rule can react to {sorted(used)}: the mock portal records no status checks")
        names = [r.name for r in self.provider_rules if r.name]
        unknown = {r.since for r in self.provider_rules if r.since} - set(names)
        if len(names) != len(set(names)) or unknown:
            raise ValueError(f"provider rule names must be unique and `since` must name one; unknown {sorted(unknown)}")
        return self


def load_scenarios(path: Path) -> dict[str, Scenario]:
    """Read and validate every scenario, and check that every attached fixture exists.

    Args:
        path: normally `seed/scenarios.yaml`; fixtures are read from `documents/` beside it.

    Returns:
        dict[str, Scenario]: scenarios by id.

    Raises:
        ValueError: naming the scenario id, for an invalid scenario or a missing fixture.
    """
    raw = yaml.load(path.read_text(encoding="utf-8"), Loader=ScenarioLoader)
    if not isinstance(raw, dict) or not isinstance(raw.get("scenarios"), dict):
        raise ValueError(f"{path} must hold a mapping under 'scenarios'")
    found: dict[str, Scenario] = {}
    for scenario_id, body in raw["scenarios"].items():
        try:
            scenario = Scenario.model_validate(body)
        except ValidationError as exc:
            raise ValueError(f"{path} scenario {scenario_id}: {exc}") from None
        files = [f for r in scenario.provider_rules for f in r.attach] + [
            f for r in scenario.client_rules for f in r.attach
        ]
        missing = [f for f in files if not (path.parent / "documents" / f).exists()]
        if missing:
            raise ValueError(f"{path} scenario {scenario_id} attaches missing fixtures {missing}")
        found[scenario_id] = scenario
    return found
