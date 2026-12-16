"""The medical records playbook: request a provider's records for a client and upload them.

Inputs are the treatment dates at this provider. Progress tracks what code did (sends, follow-ups,
payments, uploads) and two facts the agent learns (quoted date, fee). The outcome must be backed
by upload events.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel

from src.models.cms import CmsTaskRecord
from src.models.common import DateRange, StrictModel
from src.models.documents import DocumentCheck
from src.models.events import Event
from src.models.playbooks import CaseFacts
from src.models.tasks import Task
from src.playbooks.base import Playbook


class Inputs(StrictModel):
    """The dates of treatment at this provider, from the CMS task."""

    treatment_dates: list[DateRange]


class Progress(StrictModel):
    """The task's tracker. Code writes every field except `quoted_date` and `fee_amount` (A1)."""

    request_sent_at: datetime | None = None
    request_channel: Literal["email", "fax", "portal"] | None = None
    follow_up_count: int = 0
    last_contact_at: datetime | None = None
    email_thread_id: str | None = None
    fee_paid_at: datetime | None = None
    records_document_ids: list[str] = []
    quoted_date: date | None = None
    fee_amount: Decimal | None = None


class Outcome(StrictModel):
    """What `submit_task` must supply."""

    status: Literal["records_uploaded", "provider_has_no_records", "blocked"]
    document_ids: list[str]
    dates_covered: list[DateRange]
    gaps: list[DateRange]
    summary: str


class MedicalRecords(Playbook):
    """Rules for the medical records use case."""

    Inputs: ClassVar[type[BaseModel]] = Inputs
    Progress: ClassVar[type[BaseModel]] = Progress
    Outcome: ClassVar[type[BaseModel]] = Outcome
    agent_writable: ClassVar[frozenset[str]] = frozenset({"quoted_date", "fee_amount"})

    def inputs_from_cms(self, record: CmsTaskRecord) -> BaseModel:
        """Read `treatment_dates` from the CMS task's fields.

        Args:
            record: the CMS task.

        Returns:
            BaseModel: validated `Inputs`.
        """
        ...

    def missing_prerequisites(self, facts: CaseFacts) -> list[str]:
        """Check name, DOB, injury date and a HIPAA release valid today.

        Args:
            facts: the case facts.

        Returns:
            list[str]: the gaps, for example "HIPAA release missing".
        """
        ...

    def watched_fields(self) -> dict[str, set[str]]:
        """Task status, provider and treatment dates; the matter's injury date, release and client;
        the contact's name, DOB and email.

        Returns:
            dict[str, set[str]]: field names by resource.
        """
        ...

    def validate_outcome(self, outcome: BaseModel, events: list[Event]) -> None:
        """Require a `document_uploaded` event for every id of a `records_uploaded` outcome.

        Args:
            outcome: validated `Outcome`.
            events: the task's timeline.

        Raises:
            GuardError: when an id has no upload event.
        """
        ...

    def deadline_outcome(self, task: Task, progress: BaseModel) -> BaseModel:
        """Build a `blocked` outcome whose summary lists what was tried.

        Args:
            task: the task at its cap.
            progress: validated `Progress`.

        Returns:
            BaseModel: the `blocked` `Outcome`.
        """
        ...

    def render_case_section(self, facts: CaseFacts, checks: list[DocumentCheck]) -> str:
        """Render client, injury, treatment dates, release, missing prerequisites and records received.

        Coverage is computed here, across every identity-matched records document of the task,
        against the current treatment dates.

        Args:
            facts: the case facts.
            checks: the task's document checks.

        Returns:
            str: the CASE block.
        """
        ...

    def digest_line(self, out_events: list[Event]) -> str | None:
        """Summarise sends, calls, payments and uploads, for example "Sent records request by email".

        Args:
            out_events: this wake's outbound events.

        Returns:
            str | None: one line, or None when nothing material happened.
        """
        ...
