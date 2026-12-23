"""One encrypted report per consent. Restrict the query before opening a record."""

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Float, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.encryption import RecordCipher
from app.core.security import Actor
from app.db.models import Appointment, AuditEvent, ClinicalRecord, ConsentRecord, Rating, User, now
from app.schemas import Feedback
from app.services.reports import Report, ReportSummary


def event(
    actor: Actor | None, action: str, record: UUID | None = None, outcome: str = "success"
) -> AuditEvent:
    return AuditEvent(
        actor_id=actor.id if actor else None,
        role=actor.role if actor else "system",
        action=action,
        record_id=record,
        outcome=outcome,
    )


def _purpose(row: ClinicalRecord) -> str:
    return f"report:{row.consent_id}:{row.doctor_id}"


class ReportQueue:
    def __init__(self, db: async_sessionmaker[AsyncSession], cipher: RecordCipher) -> None:
        self.db = db
        self.cipher = cipher

    async def accept(
        self, visit: UUID, at: datetime, *, hosted: bool = False, interview: bool = False
    ) -> None:
        async with self.db.begin() as db:
            db.add(
                ConsentRecord(
                    id=visit,
                    notice=("demo-v3" if interview else "demo-v2") + ("-hosted" if hosted else ""),
                    accepted_at=at,
                    expires_at=at + timedelta(hours=24),
                )
            )
            db.add(event(Actor(visit, "patient"), "consent.accept", visit))

    async def end(self, visit: UUID, *, withdraw: bool) -> None:
        async with self.db.begin() as db:
            query = delete(ConsentRecord).where(ConsentRecord.id == visit)
            if not withdraw:
                query = query.where(
                    ~select(ClinicalRecord.id).where(ClinicalRecord.consent_id == visit).exists(),
                    ~select(Appointment.id).where(Appointment.consent_id == visit).exists(),
                )
            await db.execute(query)
            db.add(
                event(
                    Actor(visit, "patient"),
                    "consent.withdraw" if withdraw else "session.end",
                    visit,
                )
            )

    async def cleanup(self) -> None:
        async with self.db.begin() as db:
            removed = await db.scalars(
                delete(ConsentRecord)
                .where(ConsentRecord.expires_at <= now())
                .returning(ConsentRecord.id)
            )
            for record in removed:
                db.add(event(None, "consent.expire", record))
            await db.execute(delete(AuditEvent).where(AuditEvent.at < now() - timedelta(days=30)))

    async def add(self, visit: UUID, report: Report) -> None:
        async with self.db.begin() as db:
            doctor = await db.scalar(
                select(User.id).where(
                    User.username == "doctor", User.role == "doctor", User.active.is_(True)
                )
            )
            row = ClinicalRecord(
                id=report.id, consent_id=visit, doctor_id=doctor, created_at=report.created_at
            )
            row.ciphertext = self.cipher.seal(report.id, _purpose(row), report.model_dump_json())
            db.add(row)
            db.add(event(Actor(visit, "patient"), "report.create", report.id))

    async def feedback(self, visit: UUID, feedback: Feedback) -> None:
        async with self.db.begin() as db:
            blob = self.cipher.seal(visit, "feedback", feedback.comment)
            await db.merge(Rating(consent_id=visit, rating=feedback.rating, ciphertext=blob))
            db.add(event(Actor(visit, "patient"), "feedback.save", visit))

    def _read(self, row: ClinicalRecord) -> Report:
        payload = self.cipher.open(row.id, _purpose(row), row.ciphertext)
        return Report.model_validate_json(payload)

    async def list(self, actor: Actor) -> list[ReportSummary]:
        async with self.db.begin() as db:
            rows = await db.scalars(
                select(ClinicalRecord)
                .join(ConsentRecord)
                .where(ClinicalRecord.doctor_id == actor.id, ConsentRecord.expires_at > now())
            )
            summaries = []
            for row in rows:
                summaries.append(self._read(row).summary())
                db.add(event(actor, "report.list", row.id))
        return sorted(
            summaries,
            key=lambda r: (r.reviewed_at is not None, not r.urgent, -r.created_at.timestamp()),
        )

    async def find(self, actor: Actor, record: UUID, action: str = "report.read") -> Report:
        async with self.db.begin() as db:
            query = (
                select(ClinicalRecord)
                .join(ConsentRecord)
                .where(
                    ClinicalRecord.doctor_id == actor.id,
                    ClinicalRecord.id == record,
                    ConsentRecord.expires_at > now(),
                )
            )
            if action == "report.review":
                query = query.with_for_update()
            row = await db.scalar(query)
            if row is not None:
                report = self._read(row)
                if action == "report.review" and report.reviewed_at is None:
                    row.reviewed_at = now()
                    report = report.model_copy(update={"reviewed_at": row.reviewed_at})
                    row.ciphertext = self.cipher.seal(
                        row.id, _purpose(row), report.model_dump_json()
                    )
                db.add(event(actor, action, record))
                return report
            db.add(event(actor, action, record, "denied"))
        raise HTTPException(404, "Report not found.")

    async def remove(self, actor: Actor, record: UUID) -> UUID:
        async with self.db.begin() as db:
            consent = select(ClinicalRecord.consent_id).where(ClinicalRecord.id == record)
            removed = await db.scalar(
                delete(ConsentRecord)
                .where(ConsentRecord.id == consent.scalar_subquery())
                .returning(ConsentRecord.id)
            )
            db.add(event(actor, "report.delete", record, "success" if removed else "denied"))
        if removed is None:
            raise HTTPException(404, "Report not found.")

        return removed

    async def usage(self, actor: Actor) -> dict[str, int | float | None]:
        async with self.db.begin() as db:
            current = ConsentRecord.expires_at > now()
            total, reviewed = (
                await db.execute(
                    select(func.count(ClinicalRecord.id), func.count(ClinicalRecord.reviewed_at))
                    .join(ConsentRecord)
                    .where(current)
                )
            ).one()
            ratings, average = (
                await db.execute(
                    select(func.count(Rating.rating), func.avg(Rating.rating, type_=Float))
                    .join(ConsentRecord)
                    .where(current)
                )
            ).one()
            db.add(event(actor, "usage.read"))
            return dict(
                screenings=total,
                reviews=reviewed,
                ratings=ratings,
                average_rating=float(average) if average is not None else None,
            )
