"""Short-lived, in-memory report snapshots for the synthetic demonstration."""

from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from app.services.reports import Report, ReportSummary


class ReportQueue:
    def __init__(self, *, ttl: int = 3600, capacity: int = 256) -> None:
        self.ttl = ttl
        self.capacity = capacity
        self._entries: dict[UUID, tuple[float, Report]] = {}

    def cleanup(self) -> None:
        now = monotonic()
        for key, (expires, _) in list(self._entries.items()):
            if expires <= now:
                del self._entries[key]

    def add(self, report: Report) -> None:
        self.cleanup()
        if len(self._entries) >= self.capacity:
            del self._entries[next(iter(self._entries))]
        self._entries[report.id] = (monotonic() + self.ttl, report)

    def list(self) -> list[ReportSummary]:
        self.cleanup()
        summaries = [report.summary() for _, report in self._entries.values()]
        return sorted(
            summaries,
            key=lambda r: (r.reviewed_at is not None, not r.urgent, -r.created_at.timestamp()),
        )

    def find(self, report_id: UUID) -> Report | None:
        self.cleanup()
        entry = self._entries.get(report_id)
        return entry[1] if entry else None

    def review(self, report_id: UUID) -> Report | None:
        report = self.find(report_id)
        if report is None or report.reviewed_at is not None:
            return report
        reviewed = report.model_copy(update={"reviewed_at": datetime.now(UTC)})
        self._entries[report_id] = (self._entries[report_id][0], reviewed)
        return reviewed
