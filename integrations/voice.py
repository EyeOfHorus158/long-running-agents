"""Stub voice: answers a call from the scenario's scripted call rule, or not at all.

A script answers one call: it is deleted once read, and the stub world writes the next one when a later
call rule applies. A repeated key (a call run again after a crash) returns the first call's outbox row.
"""

import json

import httpx

from integrations.channels import write_outbox
from integrations.dto import CallTranscript
from integrations.store import get_store
from src.config.settings import Settings


class StubVoice:
    """Builds a transcript from the provider's scripted answer in `call_scripts`."""

    def __init__(self, *, settings: Settings, http: httpx.AsyncClient) -> None:
        """Bind the channel to the stub store, which holds the scripted call answers."""
        self.store = get_store()

    async def call(self, phone: str, goal: str, questions: list[str], key: str) -> CallTranscript:
        """Place a scripted call once per key; an unscripted provider does not answer.

        Args:
            phone: the directory phone number.
            goal: what the caller wants from the call.
            questions: the questions to ask.
            key: the idempotency key.

        Returns:
            CallTranscript: the call result and its text.
        """
        script = await self.store.fetch_one("SELECT answer FROM call_scripts WHERE phone = ?", (phone,))
        answer = json.loads(script["answer"]) if script else None
        if script is not None:
            await self.store.execute("DELETE FROM call_scripts WHERE phone = ?", (phone,))
        lines = [f"Caller: {goal}"] + [f"Caller: {q}" for q in questions]
        if answer is None:
            lines.append("(no answer; voicemail full)")
        else:
            lines += [f"Records office: {key_}: {value}" for key_, value in answer.items()]
        call_id, _ = await write_outbox(self.store, "voice", phone, {"goal": goal, "answered": answer is not None}, key)
        return CallTranscript(
            call_id=call_id,
            phone=phone,
            answered=answer is not None,
            transcript="\n".join(lines),
            duration_seconds=95 if answer else 30,
        )
