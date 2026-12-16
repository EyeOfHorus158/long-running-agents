"""`POST /cms/events`: CMS webhook deliveries (intake, changes, staff replies)."""

from fastapi import APIRouter

from src.models.cms import CmsWebhook

router = APIRouter(prefix="/cms", tags=["cms"])


@router.post("/events")
async def cms_events(hook: CmsWebhook) -> dict[str, str]:
    """Accept a delivery and hand it to `tasks.on_cms_webhook`; answers fast, as CMS webhooks require.

    Args:
        hook: the delivery.

    Returns:
        dict[str, str]: an acknowledgement.
    """
    ...
