"""The shared provider directory (decision 11): no client data, recipients come only from here."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from src.models.common import StrictModel

Channel = Literal["email", "fax", "portal"]

FormName = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{3,24}$")]


class FeePolicy(StrictModel):
    """What the provider charges, as far as anyone has learned."""

    prepay_required: bool = Field(default=False, description="True when the provider wants payment before release.")
    typical_amount: Annotated[Decimal, Field(ge=0)] | None = Field(
        default=None, description="Their usual fee in dollars, if known."
    )


class PortalMap(StrictModel):
    """The pre-mapped pages of a provider portal, reused by the portal sub-agents."""

    request_form_url: str
    status_url: str
    notes: list[str] = []


class ProviderNote(StrictModel):
    """A free-text learning, tagged with the firm and task it came from (decision 17)."""

    task_id: str
    firm_id: str
    note: str
    at: datetime


class Provider(StrictModel):
    """One directory row."""

    id: str
    name: str
    email: str | None
    fax: str | None
    phone: str | None
    portal_url: str | None
    preferred_channel: Channel
    required_form: str | None
    fee_policy: FeePolicy
    payment_ref: str | None
    portal_map: PortalMap | None
    cms_refs: dict[str, str]
    notes: list[ProviderNote]
    updated_at: datetime


class ProviderFacts(StrictModel):
    """Structured facts about the provider that any firm's task may update. Contact details are not among them."""

    preferred_channel: Channel | None = Field(default=None, description="How the provider prefers to receive requests.")
    required_form: FormName | None = Field(
        default=None, description="The code of a form the provider insists on, such as LC-AUTH-1."
    )
    fee_policy: FeePolicy | None = Field(default=None, description="What the provider charges for records.")
