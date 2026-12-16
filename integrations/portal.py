"""A mock provider portal, served by our app so the portal sub-agents can drive it in Chrome.

Pages: a request form, a status page that finds a request by reference code, and a "deliver
records" button that appears once a request is ready. No login (A11). Requests are kept in the
stub store's `portal_requests` table, so a scenario can assert that a status check never adds one.
"""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/portal", tags=["mock portal"])


@router.get("/{provider_id}/request", response_class=HTMLResponse)
async def request_form(provider_id: str, request: Request) -> str:
    """Render the request form.

    Args:
        provider_id: the provider whose portal this is.
        request: the incoming request.

    Returns:
        str: the form page.
    """
    ...


@router.post("/{provider_id}/request", response_class=HTMLResponse)
async def submit_request(
    provider_id: str, request: Request, patient_name: str = Form(), patient_dob: str = Form(), notes: str = Form("")
) -> str:
    """Store a portal request and render its confirmation number.

    Args:
        provider_id: the provider whose portal this is.
        request: the incoming request.
        patient_name: the patient's name as entered.
        patient_dob: the patient's date of birth as entered.
        notes: free text; the agent puts the reference code here.

    Returns:
        str: the confirmation page.
    """
    ...


@router.get("/{provider_id}/status", response_class=HTMLResponse)
async def status_page(provider_id: str, request: Request, ref: str = "") -> str:
    """Render the status of the request whose notes carry the reference code.

    Args:
        provider_id: the provider whose portal this is.
        request: the incoming request.
        ref: the reference code to search for.

    Returns:
        str: the status page, with a deliver button when the request is ready.
    """
    ...


@router.post("/{provider_id}/deliver", response_class=HTMLResponse)
async def deliver_records(provider_id: str, request: Request, ref: str = Form()) -> str:
    """Release a ready request's records, which the world then sends by email to the firm.

    Args:
        provider_id: the provider whose portal this is.
        request: the incoming request.
        ref: the reference code of the ready request.

    Returns:
        str: the delivery confirmation page.
    """
    ...
