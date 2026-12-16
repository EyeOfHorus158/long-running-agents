"""Arrived documents and the result of code's identity and coverage check."""

from datetime import date
from typing import Literal

from src.models.common import StrictModel

DocumentKind = Literal["records", "signed_form", "other"]
"""Decided by code from the channel and the text, never by the sender."""


class ExtractedRecord(StrictModel):
    """Every patient name, DOB and date of service found in a records PDF."""

    patient_names: list[str]
    dobs: list[date]
    dates_of_service: list[date]


class DocumentCheck(StrictModel):
    """Payload of `document_checked`; `upload_document` refuses unless `identity_match` holds."""

    doc_id: str
    filename: str
    kind: DocumentKind
    path: str
    sha256: str
    extracted: ExtractedRecord | None
    identity_match: bool
    mismatch_reasons: list[str]
