"""Generate the fixture PDFs in `seed/documents/` once, with fpdf2 (a dev dependency, A15).

The PDFs are text PDFs with labelled lines ("Patient:", "DOB:", "Date of service:") so the
document check can parse them. They are committed; run this only to regenerate them.

Run: `uv run python scripts/make_fixtures.py`.
"""

from datetime import date
from pathlib import Path

OUT_DIR = Path("seed/documents")


def make_records_pdf(path: Path, provider: str, patient: str, dob: date, dates_of_service: list[date]) -> None:
    """Write a records PDF with one labelled line per patient field and date of service.

    Args:
        path: the output file.
        provider: the provider named in the header.
        patient: the patient name as the provider writes it, such as "Carter, James".
        dob: the patient's date of birth.
        dates_of_service: the visits the records cover.
    """
    ...


def make_release_pdf(path: Path, client: str, dob: date, signed: date) -> None:
    """Write a signed HIPAA release for a client.

    Args:
        path: the output file.
        client: the client's name.
        dob: the client's date of birth.
        signed: the signature date.
    """
    ...


def make_form_pdf(path: Path, form_name: str, provider: str) -> None:
    """Write a provider's blank authorization form, such as LC-AUTH-1.

    Args:
        path: the output file.
        form_name: the form's code.
        provider: the provider that issues it.
    """
    ...


def main() -> None:
    """Write every fixture listed in SPEC section 18 into `OUT_DIR`."""
    ...


if __name__ == "__main__":
    main()
