"""HTTP routes. Controllers parse requests and call services; they hold no business logic.

`router` gathers every controller's routes and is included once by `src.main`.
"""

from fastapi import APIRouter

from src.controllers import cms, health, messages, tasks

router = APIRouter()
router.include_router(cms.router)
router.include_router(messages.router)
router.include_router(tasks.router)
router.include_router(health.router)
