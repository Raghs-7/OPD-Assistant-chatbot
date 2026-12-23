"""One validated snapshot for both the doctor's view and the downloadable report."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

from jinja2 import Environment, PackageLoader, StrictUndefined
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from weasyprint import HTML, URLFetcher  # type: ignore[import-untyped]

from app.services.conversation import Intake, Symptom
from app.services.interview.state import Observation

_IST = timezone(timedelta(hours=5, minutes=30), "IST")
_TEMPLATES = Environment(
    loader=PackageLoader(__name__, "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


class ReportSummary(BaseModel):
    """Only fields shown in the queue. Clinical answers stay in the detail endpoint."""

    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    created_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    name: str | None
    age: int | None = Field(ge=0, le=120)
    gender: str | None
    urgent: bool
    reviewed_at: AwareDatetime | None = None


class Report(ReportSummary):
    symptoms: list[Symptom]
    history: str | None
    medications: str | None
    lifestyle: str | None
    urgent_reason: str | None
    observations: list[Observation] = Field(default_factory=list)
    clarify: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_urgency(self) -> "Report":
        if self.urgent != bool(self.urgent_reason and self.urgent_reason.strip()):
            raise ValueError("Urgent reports require the original warning phrase.")
        return self

    def summary(self) -> ReportSummary:
        return ReportSummary.model_validate(
            self.model_dump(include=set(ReportSummary.model_fields))
        )


def build_report(intake: Intake, *, urgent_reason: str | None = None) -> Report:
    """Copy known facts only. Interrupted visits can lack even a patient name."""
    return Report(
        name=intake.name,
        age=intake.age,
        gender=intake.gender,
        symptoms=[symptom.model_copy(deep=True) for symptom in intake.symptoms],
        history=intake.history,
        medications=intake.medications,
        lifestyle=intake.lifestyle,
        observations=[item.model_copy(deep=True) for item in intake.interview.observations]
        if intake.interview
        else [],
        clarify=intake.interview.unresolved() if intake.interview else [],
        urgent=urgent_reason is not None,
        urgent_reason=urgent_reason,
    )


def render_pdf(report: Report) -> bytes:
    """Render in memory without loading any file or network URLs from the document."""
    source = _TEMPLATES.get_template("report.html").render(report=report, tz=_IST)
    offline = URLFetcher(allowed_protocols=(), fail_on_errors=True)
    return bytes(HTML(string=source, url_fetcher=offline).write_pdf())
