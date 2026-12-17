"""What the stub world's actors do when a reaction falls due: staff reply, staff edit the CMS, the provider
writes back, the client signs. Every reaction goes through the route a real CMS, mailbox or e-sign
provider would call, so the platform cannot tell the world from real counterparties.
"""

import asyncio
import base64
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic_core import to_jsonable_python

from integrations.cms_seed import put_document
from integrations.scenarios import ClientRule, CmsRule, ProviderRule, StaffRule
from integrations.store import StubStore
from src.config.errors import IntegrationError
from src.models.messages import Attachment, InboundMessage


@dataclass(frozen=True, slots=True)
class WorldBinding:
    """The task facts the runner hands the world after intake; the world reads no platform state itself."""

    firm_id: str
    cms_task_id: str
    cms_matter_id: str
    reference_code: str
    firm_email: str
    firm_fax: str
    provider_email: str | None
    provider_fax: str | None
    provider_phone: str | None
    client_email: str
    documents_dir: Path
    add_business_days: Callable[[datetime, int], datetime]
    """The platform's business-day rule (A16), so `after: 6bd` means what the platform means by it."""


async def deliver(
    http: httpx.AsyncClient,
    store: StubStore,
    binding: WorldBinding,
    rule_id: str,
    rule: StaffRule | CmsRule | ProviderRule | ClientRule,
    action: dict[str, Any],
    now: datetime,
) -> None:
    """Carry out one queued reaction.

    Args:
        http: the in-process client to the app's routes.
        store: the stub store, for documents staff attach to a matter.
        binding: the task facts.
        rule_id: the rule's id, such as "provider:0"; it names the delivered message.
        rule: the rule that fired.
        action: the queued action; `thread_id` is the email thread of the triggering send, if any.
        now: the current simulated time.

    Raises:
        IntegrationError: when a route refuses the delivery, naming the rule and the response.
        ValueError: when a `portal_ready` rule finds no received portal request for the task.
    """
    firm, task = binding.firm_id, binding.cms_task_id
    if isinstance(rule, StaffRule):
        await _call(http, rule_id, "POST", f"/stub/cms/{firm}/tasks/{task}/replies", {"text": rule.reply})
    elif isinstance(rule, CmsRule):
        await _cms_edit(http, store, binding, rule_id, rule)
    elif isinstance(rule, ClientRule):
        message = await _signed(binding, rule_id, rule, now)
        await _call(http, rule_id, "POST", "/messages/inbound", message.model_dump(mode="json"))
    elif rule.do == "portal_ready":
        await _portal_ready(store, binding, rule_id)
    elif rule.do in ("email", "fax"):
        message = await _provider_message(binding, rule_id, rule, action.get("thread_id"), now)
        for _ in range(2 if rule.duplicate else 1):
            await _call(http, rule_id, "POST", "/messages/inbound", message.model_dump(mode="json"))


async def _cms_edit(
    http: httpx.AsyncClient, store: StubStore, binding: WorldBinding, rule_id: str, rule: CmsRule
) -> None:
    firm, values = binding.firm_id, to_jsonable_python(rule.set)
    if rule.do == "close_task":
        await _call(http, rule_id, "POST", f"/stub/cms/{firm}/tasks/{binding.cms_task_id}/close", None)
    elif rule.do == "patch_task":
        await _call(http, rule_id, "PATCH", f"/stub/cms/{firm}/tasks/{binding.cms_task_id}", values)
    else:
        release = values.get("hipaa_release")
        if isinstance(release, dict) and release.get("doc_ref"):
            content = await asyncio.to_thread((binding.documents_dir / release["doc_ref"]).read_bytes)
            await put_document(store, firm, release["doc_ref"], content)
        await _call(http, rule_id, "PATCH", f"/stub/cms/{firm}/matters/{binding.cms_matter_id}", values)


async def _provider_message(
    binding: WorldBinding, rule_id: str, rule: ProviderRule, thread_id: str | None, now: datetime
) -> InboundMessage:
    email = rule.do == "email"
    sender = binding.provider_email if email else binding.provider_fax
    if sender is None:
        raise ValueError(f"rule {rule_id}: the provider has no {rule.do} address to reply from")
    subject = rule.subject or "Re: records request {ref}"
    return InboundMessage(
        channel="email" if email else "fax",
        message_id=f"world-{rule_id}",
        sender=sender,
        recipient=binding.firm_email if email else binding.firm_fax,
        subject=subject.replace("{ref}", binding.reference_code),
        body=(rule.body or "Please see the attached.").replace("{ref}", binding.reference_code),
        thread_id=thread_id if email else None,
        attachments=await _attachments(binding.documents_dir, rule.attach),
        received_at=now,
    )


async def _portal_ready(store: StubStore, binding: WorldBinding, rule_id: str) -> None:
    """The provider finishes the task's portal request, so the next status check finds a Deliver button."""
    changed = await store.execute(
        "UPDATE portal_requests SET status = 'ready' WHERE ref = ? AND status = 'received'", (binding.reference_code,)
    )
    if not changed:
        raise ValueError(f"rule {rule_id}: no received portal request carries {binding.reference_code}")


async def _signed(binding: WorldBinding, rule_id: str, rule: ClientRule, now: datetime) -> InboundMessage:
    """The e-sign provider's completion: the signed copy, from the client's address, naming the reference."""
    return InboundMessage(
        channel="esign",
        message_id=f"world-{rule_id}",
        sender=binding.client_email,
        recipient=binding.firm_email,
        subject=f"Completed: {', '.join(rule.attach)} [{binding.reference_code}]",
        body="The signer completed the envelope. The signed document is attached.",
        thread_id=None,
        attachments=await _attachments(binding.documents_dir, rule.attach),
        received_at=now,
    )


async def _attachments(documents_dir: Path, names: list[str]) -> list[Attachment]:
    files = [await asyncio.to_thread((documents_dir / name).read_bytes) for name in names]
    return [Attachment(filename=n, content_b64=base64.b64encode(f).decode()) for n, f in zip(names, files, strict=True)]


async def _call(http: httpx.AsyncClient, rule_id: str, method: str, url: str, body: Any) -> None:
    try:
        response = await http.request(method, url, json=body)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        detail = exc.response.text if isinstance(exc, httpx.HTTPStatusError) else ""
        raise IntegrationError(f"stub world rule {rule_id}: {method} {url} failed: {exc} {detail}") from exc
