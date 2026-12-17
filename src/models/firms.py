"""A firm and its configuration (SPEC section 5.2), loaded from `seed/firms.yaml`.

Cross-checks against the playbook registry (approval keys, playbook ids) run in `services/seed.py`,
since models may not import the registry.
"""

import re
from typing import Literal

from pydantic import Field, field_validator

from src.models.common import StrictModel

APPROVAL_KEY = re.compile(r"^(provider|client)\.[a-z][a-z_]*$")

ApprovalMode = Literal["approve", "auto"]

Capability = Literal["pay_invoice", "voice_caller", "portal"]
"""Optional tools and sub-agents a firm can switch on; the closed list `tools.OPTIONAL` is built from."""


class ApprovalRules(StrictModel):
    """Which outbound actions pause for a staff reply. Unlisted message keys are `auto` (decision 29)."""

    send_message: dict[str, ApprovalMode] = {}
    pay_invoice: Literal["approve"] = "approve"

    @field_validator("send_message")
    @classmethod
    def _keys_shaped(cls, value: dict[str, ApprovalMode]) -> dict[str, ApprovalMode]:
        bad = [key for key in value if not APPROVAL_KEY.match(key)]
        if bad:
            raise ValueError(f'approval keys must look like "provider.request": {bad}')
        return value


class FirmIdentity(StrictModel):
    """How the firm appears on outbound requests."""

    email: str
    fax: str
    signature: str


class CadenceOverrides(StrictModel):
    """Firm values that replace the playbook's cadence defaults key by key."""

    first_follow_up_business_days: int | None = None
    follow_up_interval_business_days: int | None = None
    max_days: int | None = Field(default=None, ge=1)
    """The task's cap in calendar days, such as 60 where the playbook says 30."""


class FirmConfig(StrictModel):
    """The per-firm rules code enforces and the agent is told about."""

    playbooks: dict[str, str]
    approvals: ApprovalRules
    capabilities: set[Capability]
    folders: dict[str, str]
    cadence: CadenceOverrides = CadenceOverrides()
    identity: FirmIdentity
    notes_for_agent: str = ""


class Firm(StrictModel):
    """One customer firm: its CMS adapter choice and its config."""

    id: str
    name: str
    cms_type: str
    cms_config: dict[str, str]
    config: FirmConfig
