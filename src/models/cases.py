"""The firm's client and case, replicated from the CMS with a version stamp (decisions 20, 21)."""

from datetime import date, datetime

from src.models.common import StrictModel


class HipaaRelease(StrictModel):
    """The client's signed medical authorization, as the CMS matter holds it."""

    doc_ref: str
    signed_at: date
    expires_at: date | None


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
