"""Setting up a scenario run: the firm overrides, the CMS task staff create, the world's binding, and for a
portal scenario a real listener, because the browser cannot reach the in-process app (SPEC section 12)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import uvicorn
from fastapi import FastAPI

from integrations.actors import WorldBinding
from integrations.cms_seed import load_client
from integrations.scenarios import Scenario
from src.clients.browser import get_browser
from src.clients.database import get_database
from src.helpers.scheduler import add_business_days
from src.models.cms import NewCmsTask
from src.models.firms import FirmConfig
from src.services import tasks
from src.services.firms import get_firm
from src.services.providers import get_provider

SEED = Path(__file__).resolve().parents[1] / "seed"


class SkipScenario(Exception):
    """The scenario needs something this machine lacks; the runner prints SKIP and goes on."""


@asynccontextmanager
async def portal_listener(app: FastAPI, scenario: Scenario) -> AsyncIterator[None]:
    """Serve the running app on the provider's portal host and port while a portal scenario runs.

    The lifespan is already running in process, so the listener serves requests only (`lifespan="off"`).

    Raises:
        SkipScenario: when the provider has a portal and no browser started.
        RuntimeError: when the portal's port is taken.
    """
    url = (await get_provider(scenario.provider)).portal_url
    if url is None:
        yield
        return
    if not get_browser().ready:
        raise SkipScenario("no browser found; set CHROME_PATH to Chrome, Edge or Brave to run the portal scenario")
    parts = urlsplit(url)
    config = uvicorn.Config(app, host=parts.hostname or "127.0.0.1", port=parts.port or 80, lifespan="off",
                            log_level="warning")  # fmt: skip
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    while not server.started:
        if serving.done():
            raise RuntimeError(f"the mock portal could not listen on {parts.netloc}; is another server using it?")
        await asyncio.sleep(0.05)
    try:
        yield
    finally:
        server.should_exit = True
        await serving


async def apply_overrides(scenario: Scenario) -> None:
    """Merge `firm_overrides` into the firm's config row; seeding rewrites it on every start, so this runs each time."""
    if not scenario.firm_overrides:
        return
    firm = await get_firm(scenario.firm)
    config = FirmConfig.model_validate(merge(firm.config.model_dump(mode="json"), scenario.firm_overrides))
    await get_database().execute("UPDATE firms SET config = ? WHERE id = ?", (config.model_dump_json(), firm.id))


def merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in changes.items():
        nested = isinstance(value, dict) and isinstance(merged.get(key), dict)
        merged[key] = merge(merged[key], value) if nested else value
    return merged


async def intake(scenario: Scenario, http: httpx.AsyncClient) -> tuple[str, WorldBinding]:
    """Create the CMS task as staff would (intake runs inside the webhook), and bind the world to the new task.

    Returns:
        tuple[str, WorldBinding]: the platform task id and the world's binding.
    """
    s = scenario
    entry = await asyncio.to_thread(load_client, SEED / "clients.yaml", s.firm, s.client)
    provider = await get_provider(s.provider)
    if s.firm not in provider.cms_refs:
        raise KeyError(f"provider {provider.id} has no CMS reference for firm {s.firm}")
    spec = NewCmsTask(
        task_type=s.cms_task.type,
        title=s.cms_task.title,
        cms_matter_id=entry["matter"]["cms_matter_id"],
        provider_ref=provider.cms_refs[s.firm],
        fields=s.cms_task.inputs,
    )
    response = await http.post(f"/stub/cms/{s.firm}/tasks", json=spec.model_dump(mode="json"))
    response.raise_for_status()
    cms_task_id = response.json()["cms_task_id"]
    task = await tasks.find_task(s.firm, cms_task_id=cms_task_id)
    if task is None:
        raise RuntimeError(f"intake created no task for {s.firm} CMS task {cms_task_id}")
    identity = (await get_firm(s.firm)).config.identity
    print(f"  task {task.id} ({task.reference_code}) for CMS task {cms_task_id}")
    return task.id, WorldBinding(
        firm_id=s.firm,
        cms_task_id=cms_task_id,
        cms_matter_id=entry["matter"]["cms_matter_id"],
        reference_code=task.reference_code,
        firm_email=identity.email,
        firm_fax=identity.fax,
        provider_email=provider.email,
        provider_fax=provider.fax,
        provider_phone=provider.phone,
        client_email=entry["contact"]["email"],
        documents_dir=SEED / "documents",
        add_business_days=add_business_days,
    )
