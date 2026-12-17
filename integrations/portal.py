"""A mock provider portal, served by our app so the portal sub-agents can drive it in a real browser.

Pages: a request form, a status page that finds a request by reference code, and a "Deliver records" button
that appears once the provider has made a request ready. No login (A11). Requests are kept in the stub
store's `portal_requests` table, so a scenario can assert that a status check never adds one. Readiness
comes from the stub world (`do: portal_ready`); pressing Deliver marks the request delivered, and the world's
`portal_deliver` rule then emails the records to the firm, as a real portal's release would.
"""

import re
import secrets
from html import escape

from fastapi import APIRouter, Form
from fastapi.responses import HTMLResponse

from integrations.store import get_store, stub_id

router = APIRouter(prefix="/portal", tags=["mock portal"])

REFERENCE = re.compile(r"\bREF-[0-9A-Z]{6}\b", re.IGNORECASE)
"""The platform's reference code, found in the request notes (the format of `src.helpers.ids`)."""
SHOWN_STATUS = {"received": "received", "ready": "ready", "delivered": "ready, records sent by email"}


def _page(title: str, body: str) -> str:
    head = f"<!doctype html><html><head><title>{escape(title)}</title></head>"
    return f"{head}<body><h1>{escape(title)}</h1>{body}</body></html>"


@router.get("/{provider_id}/request", response_class=HTMLResponse)
async def request_form(provider_id: str) -> str:
    """Render the request form.

    Args:
        provider_id: the provider whose portal this is.

    Returns:
        str: the form page.
    """
    return _page(
        "Request medical records",
        f'<form method="post" action="/portal/{escape(provider_id)}/request">'
        '<label for="patient_name">Patient name</label><input id="patient_name" name="patient_name">'
        '<label for="patient_dob">Date of birth (YYYY-MM-DD)</label><input id="patient_dob" name="patient_dob">'
        '<label for="notes">Notes</label><textarea id="notes" name="notes"></textarea>'
        '<button type="submit">Submit request</button></form>',
    )


@router.post("/{provider_id}/request", response_class=HTMLResponse)
async def submit_request(
    provider_id: str, patient_name: str = Form(), patient_dob: str = Form(), notes: str = Form("")
) -> str:
    """Store a portal request and render its confirmation number.

    Args:
        provider_id: the provider whose portal this is.
        patient_name: the patient's name as entered.
        patient_dob: the patient's date of birth as entered.
        notes: free text; the agent puts the reference code here.

    Returns:
        str: the confirmation page.
    """
    store, found = get_store(), REFERENCE.search(notes)
    confirmation = f"PR-{secrets.randbelow(900000) + 100000}"
    await store.execute(
        "INSERT INTO portal_requests (id, provider_id, ref, patient_name, patient_dob, notes, status, confirmation, "
        "at) VALUES (?, ?, ?, ?, ?, ?, 'received', ?, ?)",
        (stub_id("prq"), provider_id, found.group(0).upper() if found else None, patient_name, patient_dob, notes,
         confirmation, store.stamp()),
    )  # fmt: skip
    return _page("Request received", f"<p>Confirmation number: {confirmation}</p><p>Status: received</p>")


@router.get("/{provider_id}/status", response_class=HTMLResponse)
async def status_page(provider_id: str, ref: str = "") -> str:
    """Render the status of the latest request whose notes carry the reference code.

    Args:
        provider_id: the provider whose portal this is.
        ref: the reference code to search for; empty shows only the search form.

    Returns:
        str: the status page, with a deliver button when the request is ready.
    """
    search = (
        f'<form method="get" action="/portal/{escape(provider_id)}/status"><label for="ref">Reference code</label>'
        f'<input id="ref" name="ref" value="{escape(ref)}"><button type="submit">Search</button></form>'
    )
    if not ref:
        return _page("Request status", search)
    row = await get_store().fetch_one(
        "SELECT status, confirmation, at FROM portal_requests WHERE provider_id = ? AND ref = ? ORDER BY at DESC",
        (provider_id, ref.strip().upper()),
    )
    if row is None:
        return _page("Request status", f"{search}<p>Status: not found. No request carries {escape(ref)}.</p>")
    result = f"<p>Confirmation number: {row['confirmation']}</p><p>Status: {SHOWN_STATUS[row['status']]}</p>"
    if row["status"] == "ready":
        result += (
            f'<form method="post" action="/portal/{escape(provider_id)}/deliver">'
            f'<input type="hidden" name="ref" value="{escape(ref.strip().upper())}">'
            '<button type="submit">Deliver records</button></form>'
        )
    return _page("Request status", search + result)


@router.post("/{provider_id}/deliver", response_class=HTMLResponse)
async def deliver_records(provider_id: str, ref: str = Form()) -> str:
    """Release a ready request's records; the stub world then emails them to the firm.

    Args:
        provider_id: the provider whose portal this is.
        ref: the reference code of the ready request.

    Returns:
        str: the delivery confirmation page, or a not-ready page.
    """
    store = get_store()
    changed = await store.execute(
        "UPDATE portal_requests SET status = 'delivered', delivered_at = ? "
        "WHERE provider_id = ? AND ref = ? AND status = 'ready'",
        (store.stamp(), provider_id, ref.strip().upper()),
    )
    if not changed:
        return _page("Records not released", f"<p>No ready request carries {escape(ref)}.</p>")
    return _page("Records released", "<p>The records are being sent to the email address on file.</p>")
