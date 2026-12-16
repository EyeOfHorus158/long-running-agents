"""`POST /cms/events`: CMS webhook deliveries (intake, changes, staff replies)."""

from fastapi import APIRouter, HTTPException

from src.models.cms import CmsWebhook
from src.services import intake
from src.services.firms import get_firm

router = APIRouter(prefix="/cms", tags=["cms"])


@router.post("/events")
async def cms_events(hook: CmsWebhook) -> dict[str, str]:
    """Accept a delivery and hand it to `intake.on_cms_webhook`.

    The stub CMS delivers in process, so the work runs inside the request. A real CMS needs a fast
    acknowledgement, so production would queue the delivery and process it after answering.

    Args:
        hook: the delivery.

    Returns:
        dict[str, str]: an acknowledgement; 404 for a firm the platform does not know.
    """
    try:
        await get_firm(hook.firm_id)
    except KeyError:
        raise HTTPException(404, f"unknown firm {hook.firm_id}") from None
    await intake.on_cms_webhook(hook)
    return {"status": "accepted"}
