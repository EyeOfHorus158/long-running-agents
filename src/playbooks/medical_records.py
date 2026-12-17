"""The medical records playbook: request a provider's records for a client and upload them.

Inputs are the treatment dates at this provider. Progress tracks what code did (sends, follow-ups,
payments, uploads) and two facts the agent learns (quoted date, fee). The outcome must be backed
by upload events. Method contracts are documented on `Playbook`.
"""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, Field

from src.config.errors import GuardError
from src.helpers.documents import coverage
from src.helpers.wakes import describe_out_event
from src.models.cms import CmsTaskRecord
from src.models.common import DateRange, StrictModel
from src.models.documents import DocumentCheck
from src.models.events import DocumentUploaded, Event, EventType
from src.models.playbooks import CaseFacts, PlaybookConfig
from src.models.tasks import Task
from src.playbooks.base import Playbook


class Inputs(StrictModel):
    """The dates of treatment at this provider, from the CMS task."""

    treatment_dates: Annotated[list[DateRange], Field(min_length=1)]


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


def _release_gap(facts: CaseFacts) -> str | None:
    release = facts.case.hipaa_release
    if release is None:
        return "HIPAA release missing"
    if not release.valid_on(facts.today):
        return f"HIPAA release not valid on {facts.today} (signed {release.signed_at}, expires {release.expires_at})"
    return None


PREREQUISITES: dict[str, Callable[[CaseFacts], str | None]] = {
    "client_name": lambda f: None if f.client.name.strip() else "client name missing",
    "client_dob": lambda f: None if f.client.dob else "client DOB missing",
    "injury_date": lambda f: None if f.case.injury_date else "injury date missing",
    "hipaa_release": _release_gap,
}
"""One check per name `playbook.yaml` may list under `required_case_fields`."""

WATCHED: dict[str, frozenset[str]] = {
    "task": frozenset({"status", "provider_ref", "treatment_dates"}),
    "matter": frozenset({"injury_date", "hipaa_release", "cms_client_id"}),
    "contact": frozenset({"name", "dob", "email"}),
}


def _identity(check: DocumentCheck) -> str:
    return "MATCH" if check.identity_match else "MISMATCH: " + "; ".join(check.mismatch_reasons)


def _spans(ranges: list[DateRange], empty: str) -> str:
    return ", ".join(r.label() for r in ranges) or empty


def _records_line(checks: list[DocumentCheck], treatment: list[DateRange]) -> str:
    records = [c for c in checks if c.kind == "records"]
    if not records:
        return "Records received: none."
    docs = "; ".join(f"{c.doc_id} ({c.filename}) identity {_identity(c)}" for c in records)
    dates = [d for c in records if c.identity_match and c.extracted for d in c.extracted.dates_of_service]
    covered, gaps = coverage(dates, treatment)
    return f"Records received: {docs}. Verified coverage: {_spans(covered, 'nothing')}; gaps {_spans(gaps, 'none')}."


class MedicalRecords(Playbook):
    """Rules for the medical records use case."""

    Inputs: ClassVar[type[BaseModel]] = Inputs
    Progress: ClassVar[type[BaseModel]] = Progress
    Outcome: ClassVar[type[BaseModel]] = Outcome
    agent_writable: ClassVar[frozenset[str]] = frozenset({"quoted_date", "fee_amount"})

    def __init__(self, config: PlaybookConfig) -> None:
        """Bind the config and refuse required case fields this playbook cannot check."""
        unknown = set(config.required_case_fields) - set(PREREQUISITES)
        if unknown:
            raise ValueError(f"medical_records cannot check required_case_fields {sorted(unknown)}")
        super().__init__(config)

    def inputs_from_cms(self, record: CmsTaskRecord) -> BaseModel:
        """Read `treatment_dates`, which each CMS adapter normalises into `fields`."""
        return Inputs.model_validate({"treatment_dates": record.fields.get("treatment_dates", [])})

    def missing_prerequisites(self, facts: CaseFacts) -> list[str]:
        """Run the check for each required case field, in the config's order."""
        gaps = (PREREQUISITES[name](facts) for name in self.config.required_case_fields)
        return [gap for gap in gaps if gap]

    def watched_fields(self) -> dict[str, set[str]]:
        """Task status, provider and treatment dates; the matter's injury date, release and client;
        the contact's name, DOB and email."""
        return {resource: set(fields) for resource, fields in WATCHED.items()}

    def validate_outcome(self, outcome: BaseModel, events: list[Event]) -> None:
        """Require a `document_uploaded` event for every id of a `records_uploaded` outcome."""
        result = Outcome.model_validate(outcome)
        if result.status != "records_uploaded":
            return
        if not result.document_ids:
            raise GuardError("records_uploaded needs document ids", "list the ids of the documents you uploaded")
        uploaded = {
            DocumentUploaded.model_validate(e.payload).doc_id for e in events if e.type == EventType.DOCUMENT_UPLOADED
        }
        missing = [doc for doc in result.document_ids if doc not in uploaded]
        if missing:
            raise GuardError(
                f"these documents were never uploaded: {missing}", "call upload_document for each, then submit again"
            )

    def deadline_outcome(self, task: Task, progress: BaseModel) -> BaseModel:
        """Build a `blocked` outcome whose summary lists what was tried."""
        p = Progress.model_validate(progress)
        sent = (
            f"request sent {p.request_sent_at:%Y-%m-%d} by {p.request_channel}"
            if p.request_sent_at
            else "no request sent"
        )
        tried = [
            sent,
            f"{p.follow_up_count} follow-ups",
            f"last contact {p.last_contact_at:%Y-%m-%d}" if p.last_contact_at else "no reply from the provider",
            f"{len(p.records_document_ids)} documents uploaded",
        ]
        treatment = Inputs.model_validate(task.inputs).treatment_dates
        return Outcome(
            status="blocked",
            document_ids=p.records_document_ids,
            dates_covered=[],
            gaps=[] if p.records_document_ids else treatment,
            summary="Deadline reached without complete records: " + "; ".join(tried) + ".",
        )

    def render_case_section(self, facts: CaseFacts, checks: list[DocumentCheck]) -> str:
        """Render client, injury, treatment dates, release, missing prerequisites and records received."""
        treatment = Inputs.model_validate(facts.inputs).treatment_dates
        client, case, release = facts.client, facts.case, facts.case.hipaa_release
        release_text = (
            f"signed {release.signed_at}, valid to {release.expires_at or 'no expiry'}" if release else "none on file"
        )
        missing = ", ".join(self.missing_prerequisites(facts)) or "none"
        return "\n".join(
            [
                f"Client: {client.name}, DOB {client.dob}. Injury: {case.injury_date or 'unknown'}. "
                f"Treatment at this provider: {', '.join(f'{r.start} to {r.end}' for r in treatment)}.",
                f"HIPAA release: {release_text}. Missing prerequisites: {missing}.",
                _records_line(checks, treatment),
            ]
        )

    def digest_line(self, out_events: list[Event]) -> str | None:
        """Summarise sends, calls, payments and uploads in one line; None when there were none."""
        parts = [line for line in map(describe_out_event, out_events) if line]
        return "; ".join(parts) + "." if parts else None
