"""Outbound sends and calls, and inbound messages matched to their task.

Recipients come only from the provider directory or the client's CMS email, chosen by the message
kind (A13). The model never supplies an address.
"""

from integrations.dto import CallTranscript
from src.models.events import Event
from src.models.firms import Firm
from src.models.messages import InboundMessage, OutboundDraft, SendReceipt
from src.models.tasks import TaskContext


async def send(ctx: TaskContext, draft: OutboundDraft) -> SendReceipt:
    """Send one message for the task (PRD section 11, `send_message`).

    Checks the kind is declared and any `requires_prior` kind was sent, re-checks the CMS, resolves
    the recipient, attaches per the kind's policy, adds the reference code, sends once per key,
    writes `message_sent`, and records progress only when the send is new.

    Args:
        ctx: the wake's context.
        draft: the model's kind, channel, subject, body and form name.

    Returns:
        SendReceipt: the first receipt for this key.

    Raises:
        GuardError: when a guard refuses the send.
    """
    ...


async def place_call(ctx: TaskContext, goal: str, questions: list[str], tool_call_id: str) -> CallTranscript:
    """Call the provider's directory phone for the voice sub-agent, and save the transcript.

    Re-checks the CMS (task open, same provider). Writes `call_placed` with the transcript path
    under `var/calls/`. Key: `call:<task>:<tool_call_id>`, which stays the same when a crashed
    call is run again on continue, where `wake_id` does not (Spike 0 f).

    Args:
        ctx: the wake's context.
        goal: what the call should achieve.
        questions: the questions to ask.
        tool_call_id: `runtime.tool_call_id` of the `place_call` invocation.

    Returns:
        CallTranscript: the call result.
    """
    ...


async def ingest_inbound(msg: InboundMessage) -> Event:
    """Accept a delivery: find the firm by recipient, match the task, check attachments, store the event.

    A duplicate message id stores nothing new. An unmatched message goes to triage.

    Args:
        msg: the delivery from `POST /messages/inbound`.

    Returns:
        Event: the `message_received` event, new or existing.
    """
    ...


async def match_task(firm: Firm, msg: InboundMessage) -> tuple[str | None, str]:
    """Match an inbound message: reference code, then email thread, then a single-candidate name match.

    Args:
        firm: the firm the message was sent to.
        msg: the message.

    Returns:
        tuple[str | None, str]: (task id or None, how it matched, for the timeline).
    """
    ...
