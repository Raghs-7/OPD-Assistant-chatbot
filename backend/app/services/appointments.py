"""Single-room demo OPD. Times are UTC in storage and on the wire."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Actor
from app.db.models import Appointment, ConsentRecord, now
from app.services.queue import event

IST = timezone(timedelta(hours=5, minutes=30))
CONFLICT = "This time is no longer available. Refresh the schedule."


def _utc(value: datetime) -> datetime:
    # SQLite drops timezone markers. All writes have been normalized to UTC.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def clinic_hours(start: datetime, expiry: datetime) -> list[datetime]:
    """Half-hour visits every day from 09:00 to 17:00 IST within the next day.

    Never book a visit past the end of the demo's consent retention period.
    """
    opening = start.astimezone(IST).replace(hour=9, minute=0, second=0, microsecond=0)
    end = min(start + timedelta(days=1), _utc(expiry))
    candidates = (
        (opening + timedelta(days=day, minutes=30 * interval)).astimezone(UTC)
        for day in range(2)
        for interval in range(16)
    )
    return [slot for slot in candidates if start < slot < end]


class Booking(BaseModel):
    id: UUID
    reference: str
    starts_at: AwareDatetime
    confirmed: bool

    @classmethod
    def from_row(cls, row: Appointment) -> "Booking":
        return cls(
            id=row.id,
            reference=f"OPD-{row.id.hex[:10].upper()}",
            starts_at=_utc(row.starts_at),
            confirmed=row.confirmed,
        )


class PatientSchedule(BaseModel):
    appointment: Booking | None
    slots: list[AwareDatetime]


class TeamSchedule(BaseModel):
    appointments: list[Booking]
    slots: list[AwareDatetime]


class Calendar:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _free(self, start: datetime, expiry: datetime) -> list[datetime]:
        slots = clinic_hours(start, expiry)
        booked = await self.db.scalars(
            select(Appointment.starts_at).where(Appointment.starts_at.in_(slots))
        )
        taken = {_utc(t) for t in booked}
        return [slot for slot in slots if slot not in taken]

    async def patient(self, actor: Actor) -> PatientSchedule:
        start = now()
        expiry = await self.db.scalar(
            select(ConsentRecord.expires_at).where(
                ConsentRecord.id == actor.id, ConsentRecord.expires_at > start
            )
        )
        if expiry is None:
            raise HTTPException(401, "Visit has expired.")
        row = await self.db.scalar(select(Appointment).where(Appointment.consent_id == actor.id))
        self.db.add(event(actor, "appointment.read", row.id if row else None))
        return PatientSchedule(
            appointment=Booking.from_row(row) if row else None,
            slots=await self._free(start, expiry),
        )

    async def team(self, actor: Actor) -> TeamSchedule:
        start = now()
        rows = await self.db.scalars(
            select(Appointment)
            .join(ConsentRecord)
            .where(ConsentRecord.expires_at > start)
            .order_by(Appointment.starts_at)
        )
        bookings = [Booking.from_row(row) for row in rows]
        for booking in bookings:
            self.db.add(event(actor, "appointment.list", booking.id))
        return TeamSchedule(
            appointments=bookings, slots=await self._free(start, start + timedelta(days=1))
        )

    async def reserve(self, actor: Actor, starts_at: datetime) -> None:
        expiry = await self.db.scalar(
            select(ConsentRecord.expires_at).where(ConsentRecord.id == actor.id).with_for_update()
        )
        if expiry is None or starts_at not in clinic_hours(now(), expiry):
            raise HTTPException(409, CONFLICT)
        row = Appointment(consent_id=actor.id, starts_at=_utc(starts_at))
        self.db.add(row)
        # The two UNIQUE constraints arbitrate concurrent reservations.
        await self.db.flush()
        self.db.add(event(actor, "appointment.reserve", row.id))

    async def update(
        self,
        actor: Actor,
        starts_at: datetime,
        previous: datetime | None = None,
        *,
        appointment_id: UUID | None = None,
    ) -> None:
        # Patient requests never accept a target UUID from the client.
        scope = (
            Appointment.consent_id == actor.id
            if actor.role == "patient"
            else Appointment.id == appointment_id
        )
        result = await self.db.execute(
            select(Appointment, ConsentRecord.expires_at)
            .join(ConsentRecord)
            .where(scope, ConsentRecord.expires_at > now())
            .with_for_update()
        )
        match = result.one_or_none()
        if match is None:
            raise HTTPException(404, "Appointment not found.")
        row, expiry = match
        current = _utc(row.starts_at)
        if current != (previous or starts_at):
            raise HTTPException(409, "Appointment changed. Refresh the schedule.")
        if previous is None:
            if starts_at <= now():
                raise HTTPException(409, CONFLICT)
            row.confirmed = True
            action = "appointment.confirm"
        else:
            if starts_at == current or starts_at not in clinic_hours(now(), expiry):
                raise HTTPException(409, CONFLICT)
            row.starts_at = _utc(starts_at)
            row.confirmed = False
            action = "appointment.reschedule"
        self.db.add(event(actor, action, row.id))
        await self.db.flush()
