"""Clinician and operations routes, with live account and role checks."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.routes import Store, Token
from app.core.security import Actor, Security
from app.db.models import AuditEvent, User
from app.services.queue import event
from app.services.reports import Report, ReportSummary, render_pdf

router = APIRouter(prefix="/api/v1")


def require(*roles: str) -> Callable[..., Awaitable[Actor]]:
    async def authorize(request: Request, token: Token) -> Actor:
        security: Security = request.app.state.security
        actor = security.verify(token)
        async with request.app.state.db.begin() as db:
            if actor.role in roles and await db.scalar(
                select(User.id).where(
                    User.id == actor.id, User.role == actor.role, User.active.is_(True)
                )
            ):
                return actor
            db.add(
                event(
                    actor,
                    request.scope["endpoint"].__name__,
                    request.path_params.get("report_id")
                    or request.path_params.get("appointment_id"),
                    "denied",
                )
            )
        raise HTTPException(403, "Access denied.")

    return authorize


type Doctor = Annotated[Actor, Depends(require("doctor"))]
type Admin = Annotated[Actor, Depends(require("admin"))]
type Operator = Annotated[Actor, Depends(require("staff", "admin"))]


@router.get("/reports")
async def list_reports(store: Store, actor: Doctor) -> list[ReportSummary]:
    return await store.reports.list(actor)


@router.get("/reports/{report_id:uuid}")
async def get_report(report_id: UUID, store: Store, actor: Doctor) -> Report:
    return await store.reports.find(actor, report_id)


@router.post("/reports/{report_id:uuid}/review")
async def review(report_id: UUID, store: Store, actor: Doctor) -> Report:
    return await store.reports.find(actor, report_id, "report.review")


@router.get("/reports/{report_id:uuid}/pdf", response_class=Response)
async def download(
    report_id: UUID, request: Request, store: Store, actor: Doctor, token: Token
) -> Response:
    async with request.app.state.pdf_limit:
        report = await store.reports.find(actor, report_id, "report.pdf")
        pdf = await run_in_threadpool(render_pdf, report)
        store.security.verify(token, "doctor")
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="screening-{report_id}.pdf"'},
        )


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    at: datetime
    actor_id: UUID | None
    role: str
    action: str
    record_id: UUID | None
    outcome: str

    @field_validator("at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@router.get("/operations/usage")
async def usage(store: Store, actor: Operator) -> dict[str, int | float | None]:
    return await store.reports.usage(actor)


@router.get("/operations/audit")
async def audit(request: Request, actor: Admin) -> list[AuditEntry]:
    async with request.app.state.db.begin() as db:
        rows = await db.scalars(select(AuditEvent).order_by(AuditEvent.at.desc()).limit(200))
        db.add(event(actor, "audit.read"))
        return [AuditEntry.model_validate(row) for row in rows]


@router.delete("/operations/reports/{report_id:uuid}", status_code=204)
async def delete_report(report_id: UUID, store: Store, actor: Admin) -> None:
    store.forget(await store.reports.remove(actor, report_id))
