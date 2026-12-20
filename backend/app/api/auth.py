"""Sign-in and sign-out events never contain passwords, usernames or tokens."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import LOGIN_TTL, Actor, Security
from app.db.models import AuditEvent

router = APIRouter(prefix="/api/v1/auth")


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=256)


class Credentials(BaseModel):
    access_token: str
    role: str
    expires_in: int = LOGIN_TTL


async def _event(db: AsyncSession, action: str, actor: Actor | None) -> None:
    db.add(
        AuditEvent(
            actor_id=actor.id if actor else None,
            role=actor.role if actor else "anonymous",
            action=action,
            outcome="success" if actor else "denied",
            record_id=None,
        )
    )
    await db.commit()


@router.post("/login")
async def login(request: Request, body: Login) -> Credentials:
    security: Security = request.app.state.security
    client = request.client.host if request.client else "unknown"
    async with request.app.state.db() as db:
        try:
            actor, token = await security.login(db, client, body.username, body.password)
        except HTTPException:
            await _event(db, "login", None)
            raise
        await _event(db, "login", actor)
    return Credentials(access_token=token, role=actor.role)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> None:
    security: Security = request.app.state.security
    async with request.app.state.db() as db:
        try:
            token = credentials.credentials if credentials else ""
            actor = security.verify(token)
            security.revoke(token)
        except HTTPException:
            await _event(db, "logout", None)
            raise
        await _event(db, "logout", actor)
