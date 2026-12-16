"""Stub voice: answers a call from the scenario's scripted call rule, or not at all."""

from integrations.dto import CallTranscript
from integrations.store import StubStore


class StubVoice:
    """Builds a transcript from the provider's scripted answer in the stub store."""

    def __init__(self, store: StubStore) -> None:
        """Bind the channel to the stub store.

        Args:
            store: the stub store, which holds the scripted call answers.
        """
        ...

    async def call(self, phone: str, goal: str, questions: list[str], key: str) -> CallTranscript:
        """Place a scripted call; an unscripted provider does not answer.

        Args:
            phone: the directory phone number.
            goal: what the caller wants from the call.
            questions: the questions to ask.
            key: the idempotency key.

        Returns:
            CallTranscript: the call result and its text.
        """
        ...
