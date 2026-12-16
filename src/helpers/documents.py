"""Reading records PDFs and checking them deterministically: text, identity and date coverage.

PDF text extraction is CPU work, so services call `extract_text` through `asyncio.to_thread`.
Only labelled text PDFs are parsed; scanned or unlabelled files yield no record and fail closed.
"""

from datetime import date
from pathlib import Path

from src.models.cases import ClientRecord
from src.models.common import DateRange
from src.models.documents import DocumentKind, ExtractedRecord


def extract_text(path: Path) -> str:
    """Extract the text of every page with pypdf.

    Args:
        path: the stored PDF.

    Returns:
        str: the concatenated page text.
    """
    ...


def parse_record(text: str) -> ExtractedRecord:
    """Find every labelled patient name, DOB and date of service.

    Args:
        text: the extracted text.

    Returns:
        ExtractedRecord: all occurrences, so a second patient in the file is visible.
    """
    ...


def classify_document(channel: str, text: str) -> DocumentKind:
    """Decide a document's kind from the channel and its text, never from what the sender claims.

    Args:
        channel: "email", "fax" or "esign".
        text: the extracted text.

    Returns:
        DocumentKind: "signed_form" for e-sign deliveries, "records" for labelled records, else "other".
    """
    ...


def identity_mismatches(record: ExtractedRecord, client: ClientRecord) -> list[str]:
    """Compare every name and DOB in a record with the client. Fails closed.

    Names are compared as token sets, so "Carter, James" matches "James Carter". A record with no
    name or no DOB is a mismatch, and every occurrence must match.

    Args:
        record: what the PDF says.
        client: the client from the CMS replica.

    Returns:
        list[str]: reasons, empty when the identity matches.
    """
    ...


def coverage(dates: list[date], treatment: list[DateRange]) -> tuple[list[DateRange], list[DateRange]]:
    """Split the treatment ranges into covered and missing spans, by dates of service found.

    Args:
        dates: dates of service across every identity-matched record of the task.
        treatment: the task's current treatment dates.

    Returns:
        tuple[list[DateRange], list[DateRange]]: (covered, gaps).
    """
    ...
