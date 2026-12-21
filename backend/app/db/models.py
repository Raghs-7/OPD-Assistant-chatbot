"""Storage metadata. Patient demographics and clinical fields live only inside ciphertext."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {UUID: Uuid(), datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin','doctor','staff')", name="account_role"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(default=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    at: Mapped[datetime] = mapped_column(default=now, index=True)
    actor_id: Mapped[UUID | None]
    role: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(64))
    record_id: Mapped[UUID | None]
    outcome: Mapped[str] = mapped_column(String(16))


class ConsentRecord(Base):
    __tablename__ = "consents"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    accepted_at: Mapped[datetime]
    notice: Mapped[str] = mapped_column(String(32), default="demo-v1")
    expires_at: Mapped[datetime] = mapped_column(index=True)


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    consent_id: Mapped[UUID] = mapped_column(
        ForeignKey("consents.id", ondelete="CASCADE"), unique=True
    )
    doctor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(index=True)
    reviewed_at: Mapped[datetime | None]
    ciphertext: Mapped[bytes]


class Rating(Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)

    consent_id: Mapped[UUID] = mapped_column(
        ForeignKey("consents.id", ondelete="CASCADE"), primary_key=True
    )
    rating: Mapped[int]
    ciphertext: Mapped[bytes]


class Appointment(Base):
    """Anonymous OPD booking. One patient per slot and one booking per consent."""

    __tablename__ = "appointments"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    consent_id: Mapped[UUID] = mapped_column(
        ForeignKey("consents.id", ondelete="CASCADE"), unique=True
    )
    starts_at: Mapped[datetime] = mapped_column(unique=True)
    confirmed: Mapped[bool] = mapped_column(default=False)
