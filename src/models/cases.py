"""The firm's client and case, replicated from the CMS with a version stamp (decisions 20, 21)."""

from datetime import date, datetime
from typing import Self

from pydantic import model_validator

from src.models.common import StrictModel


class HipaaRelease(StrictModel):
    """The client's signed medical authorization, as the CMS matter holds it."""

    doc_ref: str
    signed_at: date
    expires_at: date | None

    @model_validator(mode="after")
    def _expires_after_signing(self) -> Self:
        if self.expires_at is not None and self.expires_at < self.signed_at:
            raise ValueError(f"release expires ({self.expires_at}) before it was signed ({self.signed_at})")
        return self

    def valid_on(self, day: date) -> bool:
        """Whether the release is signed and not expired on `day`."""
        return self.signed_at <= day and (self.expires_at is None or day <= self.expires_at)


class ClientRecord(StrictModel):
    """The law firm's client. Named to avoid a clash with `ManagedClient`."""

    id: str
    firm_id: str
    cms_client_id: str
    name: str
    dob: date
    email: str | None
    phone: str | None
    address: str | None
    cms_version: str
    synced_at: datetime


class Case(StrictModel):
    """Case-level facts, stored once per CMS matter and shared by its provider tasks."""

    id: str
    firm_id: str
    client_id: str
    cms_matter_id: str
    injury_date: date | None
    hipaa_release: HipaaRelease | None
    cms_version: str
    synced_at: datetime
