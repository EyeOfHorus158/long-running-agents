"""Reading records PDFs and checking them deterministically: text, identity and date coverage.

PDF text extraction is CPU work, so services call `extract_text` through `asyncio.to_thread`.
Only labelled text PDFs are parsed ("Patient:", "DOB:", "Date of service:", ISO dates); scanned or
unlabelled files yield an empty record and so fail the identity check closed.
"""

import re
from datetime import date, timedelta
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from src.models.common import DateRange
from src.models.documents import DocumentKind, ExtractedRecord

PATIENT = re.compile(r"^\s*Patient(?: name)?\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
DOB = re.compile(r"^\s*(?:DOB|Date of birth)\s*:\s*(\d{4}-\d{2}-\d{2})\s*$", re.IGNORECASE | re.MULTILINE)
SERVICE = re.compile(r"^\s*Date of service\s*:\s*(\d{4}-\d{2}-\d{2})\s*$", re.IGNORECASE | re.MULTILINE)


def extract_text(path: Path) -> str:
    """Extract the text of every page with pypdf.

    Args:
        path: the stored PDF.

    Returns:
        str: the concatenated page text.
    """
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def store_and_read(path: Path, content: bytes) -> str:
    """Store a received file once and return its text (sync file IO; call through `asyncio.to_thread`).

    A damaged PDF reads as empty text, so it is classified "other" and can never pass identity.

    Args:
        path: where the file is kept under `var/documents/`.
        content: the file bytes.

    Returns:
        str: the extracted text, or "" for non-PDF or unreadable files.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    if not content.startswith(b"%PDF"):
        return ""
    try:
        return extract_text(path)
    except PdfReadError:
        return ""


def parse_record(text: str) -> ExtractedRecord:
    """Find every labelled patient name, DOB and date of service.

    Args:
        text: the extracted text.

    Returns:
        ExtractedRecord: all occurrences, so a second patient in the file is visible.
    """
    return ExtractedRecord(
        patient_names=PATIENT.findall(text),
        dobs=_valid_dates(DOB.findall(text)),
        dates_of_service=sorted(set(_valid_dates(SERVICE.findall(text)))),
    )


def _valid_dates(values: list[str]) -> list[date]:
    """Keep the labelled dates that are real calendar dates. A dropped DOB fails identity closed."""
    found = []
    for value in values:
        try:
            found.append(date.fromisoformat(value))
        except ValueError:
            continue
    return found


def classify_document(channel: str, text: str) -> DocumentKind:
    """Decide a document's kind from the channel and its text, never from what the sender claims.

    Args:
        channel: "email", "fax" or "esign".
        text: the extracted text.

    Returns:
        DocumentKind: "signed_form" for e-sign deliveries, "records" for labelled records, else "other".
    """
    if channel == "esign":
        return "signed_form"
    if PATIENT.search(text) and SERVICE.search(text):
        return "records"
    return "other"


def _name_tokens(name: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z]+", name.lower()))


def identity_mismatches(record: ExtractedRecord, name: str, dob: date) -> list[str]:
    """Compare every name and DOB in a record with the client. Fails closed.

    Names are compared as token sets, so "Carter, James" matches "James Carter". A record with no
    name or no DOB is a mismatch, and every occurrence must match. The reasons never quote the
    other patient's details, since they reach the agent and the firm.

    Args:
        record: what the PDF says.
        name: the client's name, from the replica or a fresh CMS read.
        dob: the client's date of birth.

    Returns:
        list[str]: reasons, empty when the identity matches.
    """
    reasons: list[str] = []
    if not record.patient_names:
        reasons.append("no patient name found on the document")
    elif any(_name_tokens(n) != _name_tokens(name) for n in record.patient_names):
        reasons.append("a patient name on the document differs from the client's name")
    if not record.dobs:
        reasons.append("no date of birth found on the document")
    elif any(d != dob for d in record.dobs):
        reasons.append("a date of birth on the document differs from the client's")
    return reasons


def coverage(dates: list[date], treatment: list[DateRange]) -> tuple[list[DateRange], list[DateRange]]:
    """Split the treatment ranges into covered and missing spans, by dates of service found.

    Visits are not daily, so a range counts as covered from its first to its last date of service;
    the days before the first and after the last are gaps, and a range with no visit is all gap.

    Args:
        dates: dates of service across every identity-matched record of the task.
        treatment: the task's current treatment dates.

    Returns:
        tuple[list[DateRange], list[DateRange]]: (covered, gaps).
    """
    covered: list[DateRange] = []
    gaps: list[DateRange] = []
    for span in treatment:
        inside = sorted(d for d in dates if span.start <= d <= span.end)
        if not inside:
            gaps.append(span)
            continue
        covered.append(DateRange(start=inside[0], end=inside[-1]))
        if inside[0] > span.start:
            gaps.append(DateRange(start=span.start, end=inside[0] - timedelta(days=1)))
        if inside[-1] < span.end:
            gaps.append(DateRange(start=inside[-1] + timedelta(days=1), end=span.end))
    return covered, gaps
