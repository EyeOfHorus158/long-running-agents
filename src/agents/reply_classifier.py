"""The staff reply classifier: one structured-output call that reads a free-text approval reply.

`with_structured_output(ReplyClassification).with_retry(stop_after_attempt=3)` on
`CLASSIFIER_MODEL`. Code validates the result against the action's allowed decisions; the model
only reads the reply.
"""

from src.models.events import ActionRequest, ReplyClassification


async def classify_reply(reply: str, action: ActionRequest) -> ReplyClassification:
    """Classify a staff reply to a paused action as approve, edit (with the new subject and body),
    reject (with the reason), or unclear (with a clarifying question).

    Args:
        reply: the staff reply text.
        action: the action staff were shown.

    Returns:
        ReplyClassification: the reading of the reply.
    """
    ...
