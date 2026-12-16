"""Integration contracts, the bundle services call through, and the implementation registry.

Selection (PRD section 14.3): the CMS adapter is chosen per firm (`firms.cms_type`); channels and
payments are chosen per deployment (`*_PROVIDER`). A real provider is one module
(`integrations/<kind>_<vendor>.py`) that satisfies the protocol, one `REGISTRY` line and its env
variables. Implementations import `IntegrationError` from `src.config.errors`, never from here, so
this module can import them without a cycle (decision 57).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

import httpx

from integrations.channels import StubEmail, StubESign, StubFax
from integrations.cms import CmsAlpha, CmsBeta
from integrations.dto import CallTranscript, ChannelReceipt, OutboundMessage
from integrations.payments import StubGateway
from integrations.voice import StubVoice
from src.config.errors import IntegrationError
from src.config.settings import Settings
from src.models.cms import CmsContactRecord, CmsMatterRecord, CmsTaskRecord, ThreadMessage
from src.models.firms import Firm

__all__ = [
    "REGISTRY",
    "CmsAdapter",
    "ESignChannel",
    "IntegrationError",
    "Integrations",
    "MessageChannel",
    "PaymentGateway",
    "VoiceChannel",
    "build_integrations",
]


class CmsAdapter(Protocol):
    """A firm's CMS, shaped after Clio: tasks, matters, contacts, etag, notes, documents, webhooks."""

    async def get_task(self, cms_task_id: str) -> CmsTaskRecord: ...
    async def get_matter(self, cms_matter_id: str) -> CmsMatterRecord: ...
    async def get_contact(self, cms_client_id: str) -> CmsContactRecord: ...
    async def get_document(self, doc_ref: str) -> bytes: ...
    async def post_thread(self, cms_task_id: str, text: str, key: str) -> str: ...
    async def list_thread(self, cms_task_id: str) -> list[ThreadMessage]: ...
    async def add_note(self, cms_matter_id: str, text: str, key: str) -> str: ...
    async def upload(self, cms_matter_id: str, folder_path: str, filename: str, content: bytes, key: str) -> str: ...


class MessageChannel(Protocol):
    """Email or fax: send with an idempotency key; replies arrive at `POST /messages/inbound`."""

    async def send(self, msg: OutboundMessage, key: str) -> ChannelReceipt: ...


class VoiceChannel(Protocol):
    """An outbound call with a goal and questions, synchronous by decision 55.

    A real adapter starts the call and waits for completion under its own timeout;
    `WAKE_TIMEOUT_SECONDS` must exceed that timeout when a real provider is configured.
    """

    async def call(self, phone: str, goal: str, questions: list[str], key: str) -> CallTranscript: ...


class ESignChannel(Protocol):
    """Envelope create; the signed form arrives at `POST /messages/inbound` with channel "esign"."""

    async def request_signature(self, email: str, form_name: str, form: bytes, key: str) -> str: ...


class PaymentGateway(Protocol):
    """A charge with an idempotency key, the way card gateways take one."""

    async def charge(self, payment_ref: str, amount: Decimal, invoice_ref: str, key: str) -> str: ...


@dataclass(frozen=True, slots=True)
class Integrations:
    """The implementations one process uses. Agents and services see only the protocols."""

    cms: Mapping[str, CmsAdapter]
    email: MessageChannel
    fax: MessageChannel
    voice: VoiceChannel
    esign: ESignChannel
    payments: PaymentGateway

    def cms_for(self, firm_id: str) -> CmsAdapter:
        """Return the CMS adapter of a firm.

        Args:
            firm_id: the firm.

        Returns:
            CmsAdapter: the adapter its `cms_type` names.

        Raises:
            KeyError: for a firm the bundle was not built with.
        """
        try:
            return self.cms[firm_id]
        except KeyError:
            raise KeyError(f"no CMS adapter for firm {firm_id}") from None


REGISTRY: dict[str, dict[str, Callable[..., Any]]] = {
    "cms": {"cms_alpha": CmsAlpha, "cms_beta": CmsBeta},
    "email": {"stub": StubEmail},
    "fax": {"stub": StubFax},
    "voice": {"stub": StubVoice},
    "esign": {"stub": StubESign},
    "payments": {"stub": StubGateway},
}
"""Implementation constructors by kind and registry name. Every constructor takes keyword arguments
`settings` and `http`; CMS constructors also take `firm`."""


def build_integrations(settings: Settings, firms: list[Firm], http: httpx.AsyncClient) -> Integrations:
    """Build the bundle: one CMS adapter per firm, one implementation per channel kind.

    Args:
        settings: names the channel and payment providers (`*_PROVIDER`).
        firms: every firm; each `cms_type` must be a `REGISTRY["cms"]` key.
        http: the client stub webhooks are sent through (in-process for the stubs).

    Returns:
        Integrations: the bundle.

    Raises:
        KeyError: when a configured name is not in the registry.
    """

    def make(kind: str, name: str, **kwargs: object) -> Any:
        try:
            factory = REGISTRY[kind][name]
        except KeyError:
            raise KeyError(f"no {kind} implementation {name!r}; registered: {sorted(REGISTRY[kind])}") from None
        return factory(settings=settings, http=http, **kwargs)

    return Integrations(
        cms={firm.id: make("cms", firm.cms_type, firm=firm) for firm in firms},
        email=make("email", settings.email_provider),
        fax=make("fax", settings.fax_provider),
        voice=make("voice", settings.voice_provider),
        esign=make("esign", settings.esign_provider),
        payments=make("payments", settings.payments_provider),
    )
