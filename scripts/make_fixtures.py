"""Generate the fixture PDFs in `seed/documents/` once, with fpdf2 (a dev dependency, A15).

The PDFs are text PDFs with labelled lines ("Patient:", "DOB:", "Date of service:") so the
document check can parse them. They are committed; run this only to regenerate them. Provider
forms and their signed copies are named by the form code, since code recognises them by a
filename that starts with it (decision 71).

Run: `uv run python scripts/make_fixtures.py`.
"""

from datetime import date
from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path("seed/documents")

LOPEZ = ("Maria Lopez", date(1984, 3, 2))
KHAN = ("Amir Khan", date(1979, 7, 15))
OKAFOR = ("Daniel Okafor", date(1990, 11, 23))
CARTER = ("James Carter", date(1988, 5, 19))


def _write(path: Path, lines: list[str]) -> None:
    """Write one page with one text line per entry."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in lines:
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(pdf.output()))


def _days(month: int, days: list[int]) -> list[date]:
    return [date(2026, month, day) for day in days]


def make_records_pdf(path: Path, provider: str, patient: str, dob: date, dates_of_service: list[date]) -> None:
    """Write a records PDF with one labelled line per patient field and date of service.

    Args:
        path: the output file.
        provider: the provider named in the header.
        patient: the patient name as the provider writes it, such as "Carter, James".
        dob: the patient's date of birth.
        dates_of_service: the visits the records cover.
    """
    lines = [f"{provider}: medical records", f"Patient: {patient}", f"DOB: {dob.isoformat()}", ""]
    for day in dates_of_service:
        lines += [f"Date of service: {day.isoformat()}", "Visit note: follow-up examination and treatment.", ""]
    _write(path, lines)


def make_release_pdf(path: Path, client: str, dob: date, signed: date) -> None:
    """Write a signed HIPAA release for a client.

    Args:
        path: the output file.
        client: the client's name.
        dob: the client's date of birth.
        signed: the signature date.
    """
    _write(
        path,
        [
            "Authorization for release of protected health information (HIPAA)",
            f"Patient: {client}",
            f"DOB: {dob.isoformat()}",
            "I authorize any provider of my care to release my medical and billing records to my attorneys.",
            f"Signature: {client}",
            f"Signed: {signed.isoformat()}",
        ],
    )


def make_form_pdf(path: Path, form_name: str, provider: str) -> None:
    """Write a provider's blank authorization form, such as LC-AUTH-1.

    Args:
        path: the output file.
        form_name: the form's code.
        provider: the provider that issues it.
    """
    _write(
        path,
        [
            f"{provider}: form {form_name}",
            "Authorization to release patient records",
            "Patient name: ______________________",
            "Date of birth: ______________________",
            "Signature: ______________________",
        ],
    )


def make_signed_form_pdf(path: Path, form_name: str, provider: str, client: str, dob: date, signed: date) -> None:
    """Write the client's signed copy of a provider form, as the e-sign stub returns it.

    Args:
        path: the output file.
        form_name: the form's code.
        provider: the provider that issues it.
        client: the client who signed.
        dob: the client's date of birth.
        signed: the signature date.
    """
    _write(
        path,
        [
            f"{provider}: form {form_name} (signed)",
            "Authorization to release patient records",
            f"Patient name: {client}",
            f"Date of birth: {dob.isoformat()}",
            f"Signature: {client}",
            f"Signed: {signed.isoformat()}",
        ],
    )


def main() -> None:
    """Write every fixture listed in SPEC section 18 into `OUT_DIR`."""
    make_release_pdf(OUT_DIR / "hipaa_release_lopez.pdf", *LOPEZ, date(2026, 10, 6))
    make_release_pdf(OUT_DIR / "hipaa_release_khan.pdf", *KHAN, date(2026, 9, 15))
    make_release_pdf(OUT_DIR / "hipaa_release_okafor.pdf", *OKAFOR, date(2026, 9, 2))
    make_release_pdf(OUT_DIR / "hipaa_release_carter.pdf", *CARTER, date(2026, 12, 21))
    city, riverside, lakeside = "City General Hospital", "Riverside Orthopedics", "Lakeside Chiropractic"
    make_records_pdf(OUT_DIR / "records_lopez_city.pdf", city, *LOPEZ, _days(10, [4, 8, 13, 20, 27]))
    make_records_pdf(OUT_DIR / "records_lopez_partial.pdf", city, *LOPEZ, _days(10, [4, 8, 13]))
    khan_visits = _days(9, [14, 21]) + _days(10, [5, 19])
    make_records_pdf(OUT_DIR / "records_khan_riverside.pdf", riverside, *KHAN, khan_visits)
    make_records_pdf(OUT_DIR / "records_khan_wrongdob.pdf", riverside, KHAN[0], date(1979, 7, 16), khan_visits)
    make_records_pdf(
        OUT_DIR / "records_khan_valley.pdf", "Valley Imaging Center", *KHAN, _days(9, [13]) + _days(10, [2])
    )
    carter_visits = _days(10, [12, 19, 26]) + _days(11, [2])
    make_records_pdf(OUT_DIR / "records_carter_lakeside.pdf", lakeside, "Carter, James", CARTER[1], carter_visits)
    make_form_pdf(OUT_DIR / "LC-AUTH-1.pdf", "LC-AUTH-1", lakeside)
    make_signed_form_pdf(OUT_DIR / "LC-AUTH-1-signed.pdf", "LC-AUTH-1", lakeside, *CARTER, date(2026, 12, 23))
    print(f"wrote {len(list(OUT_DIR.glob('*.pdf')))} PDFs to {OUT_DIR}")


if __name__ == "__main__":
    main()
