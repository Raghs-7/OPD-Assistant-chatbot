"""Clinician API. This version has one local demo account with expiring access."""

import asyncio
import secrets
from hashlib import sha256
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from app.api.routes import Store, Token
from app.services.queue import ReportQueue
from app.services.reports import Report, ReportSummary, render_pdf

router = APIRouter(prefix="/api/v1")


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=256)


class Credentials(BaseModel):
    access_token: str
    role: Literal["doctor"] = "doctor"
    expires_in: int = 900


class DoctorAccess:
    def __init__(self, password: SecretStr | None) -> None:
        self.password = password
        self._tokens: dict[bytes, float] = {}
        self.pdf_limit = asyncio.Semaphore(2)

    def cleanup(self) -> None:
        now = monotonic()
        self._tokens = {key: expiry for key, expiry in self._tokens.items() if expiry > now}

    def login(self, body: Login) -> Credentials:
        self.cleanup()
        if not self.password:
            raise HTTPException(503, "Set the demo doctor password before signing in.")
        correct = secrets.compare_digest(
            self.password.get_secret_value().encode(), body.password.get_secret_value().encode()
        )
        if not correct or body.username != "doctor":
            raise HTTPException(401, "Invalid credentials.")
        if len(self._tokens) >= 64:
            raise HTTPException(429, "Too many active sessions.")
        auth = Credentials(access_token=secrets.token_urlsafe(32))
        self._tokens[sha256(auth.access_token.encode()).digest()] = monotonic() + auth.expires_in
        return auth

    def authorize(self, token: str, *, revoke: bool = False) -> None:
        self.cleanup()
        key = sha256(token.encode()).digest()
        if key not in self._tokens:
            raise HTTPException(401, "Doctor sign-in required.")
        if revoke:
            del self._tokens[key]


def access(request: Request) -> DoctorAccess:
    doctor: DoctorAccess = request.app.state.doctor
    return doctor


type Access = Annotated[DoctorAccess, Depends(access)]


async def authorized_queue(doctor: Access, token: Token, store: Store) -> ReportQueue:
    doctor.authorize(token)
    return store.reports


type Queue = Annotated[ReportQueue, Depends(authorized_queue)]


@router.post("/auth/login")
async def login(body: Login, doctor: Access) -> Credentials:
    return doctor.login(body)


@router.post("/auth/logout", status_code=204)
async def logout(doctor: Access, token: Token) -> None:
    doctor.authorize(token, revoke=True)


@router.get("/reports")
async def list_reports(queue: Queue) -> list[ReportSummary]:
    return queue.list()


def found(report: Report | None) -> Report:
    if not report:
        raise HTTPException(404, "Report not found.")
    return report


@router.get("/reports/{report_id}")
async def get_report(report_id: UUID, queue: Queue) -> Report:
    return found(queue.find(report_id))


@router.post("/reports/{report_id}/review")
async def review(report_id: UUID, queue: Queue) -> Report:
    return found(queue.review(report_id))


@router.get("/reports/{report_id}/pdf", response_class=Response)
async def download(report_id: UUID, queue: Queue, doctor: Access, token: Token) -> Response:
    async with doctor.pdf_limit:
        report = found(queue.find(report_id))
        pdf = await run_in_threadpool(render_pdf, report)
        doctor.authorize(token)
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="screening-{report_id}.pdf"'},
        )
