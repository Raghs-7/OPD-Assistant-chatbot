import secrets
from time import time
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.auth import router
from app.core.config import Settings
from app.core.security import LOGIN_LIMIT, LOGIN_TTL, Actor, Security
from app.db.models import AuditEvent, Base, User


@pytest.fixture
async def database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


def test_patient_token_is_session_bound_and_revocable():
    config = Settings()
    service = Security(config)
    visit = uuid4()
    token = service.patient_token(visit)
    assert service.verify(token, "patient") == Actor(visit, "patient")
    with pytest.raises(HTTPException) as wrong_role:
        service.verify(token, "doctor")
    assert wrong_role.value.status_code == 403
    # A new worker cannot accept tokens from an earlier login even with the same key.
    with pytest.raises(HTTPException) as restarted:
        Security(config).verify(token)
    assert restarted.value.status_code == 401
    service.revoke(token)
    with pytest.raises(HTTPException) as revoked:
        service.verify(token)
    assert revoked.value.status_code == 401


@pytest.mark.parametrize("token", ["", "bad-token", "x" * 1025, "a.b.c"])
def test_invalid_tokens_fail_closed(token):
    with pytest.raises(HTTPException) as invalid:
        Security(Settings()).verify(token)
    assert invalid.value.status_code == 401


async def test_seed_is_idempotent_and_password_changes_require_explicit_rotation(database):
    original = SecretStr(secrets.token_urlsafe(24))
    config = Settings(doctor_password=original)
    service = Security(config)
    async with database.begin() as db:
        await service.seed(db)
        doctor = (await db.scalars(select(User))).one()
        stored_hash = doctor.password_hash
        assert stored_hash.startswith("$argon2id$")
        assert original.get_secret_value() not in stored_hash
    fresh = Settings(doctor_password=SecretStr(secrets.token_urlsafe(24)))
    async with database.begin() as db:
        await Security(fresh).seed(db)
        existing = (await db.scalars(select(User))).one()
        assert existing.id == doctor.id
        assert existing.password_hash == stored_hash
        existing.active = False
    async with database() as db:
        with pytest.raises(HTTPException) as disabled:
            await service.login(db, "client", "doctor", original)
    assert disabled.value.status_code == 401


async def test_account_roles_come_from_db_and_expire(database, monkeypatch):
    password = SecretStr(secrets.token_urlsafe(24))
    service = Security(Settings(admin_password=password, staff_password=password))
    async with database.begin() as db:
        await service.seed(db)
        for role in ("admin", "staff"):
            actor, token = await service.login(db, "client", role, password)
            assert actor.role == role
            assert actor == service.verify(token, role)
            with pytest.raises(HTTPException) as mismatch:
                service.verify(token, "doctor")
            assert mismatch.value.status_code == 403

    future = time() + LOGIN_TTL + 1
    monkeypatch.setattr("app.core.security.time", lambda: future)
    with pytest.raises(HTTPException) as expired:
        service.verify(token)
    assert expired.value.status_code == 401


async def test_login_rate_limit_resets_and_isolates_clients(monkeypatch):
    service = Security(Settings())
    now = 0
    monkeypatch.setattr("app.core.security.monotonic", lambda: now)
    for _ in range(LOGIN_LIMIT):
        service._limit("first")
    with pytest.raises(HTTPException) as limit:
        service._limit("first")
    assert limit.value.status_code == 429
    service._limit("second")
    now = 61
    service.cleanup()
    service._limit("first")


async def test_auth_endpoints_audit_valid_and_invalid_sessions(database):
    password = secrets.token_urlsafe(24)
    app = FastAPI()
    app.state.security = Security(Settings(doctor_password=SecretStr(password)))
    app.state.db = database
    app.include_router(router)
    async with database.begin() as db:
        await app.state.security.seed(db)
    login = "/api/v1/auth/login"
    logout = "/api/v1/auth/logout"
    data = {"username": "doctor", "password": password}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (await client.post(login, json={**data, "username": "unknown"})).status_code == 401
        assert (await client.post(login, json={**data, "role": "admin"})).status_code == 422
        result = await client.post(login, json=data)
        assert result.status_code == 200 and result.json()["role"] == "doctor"
        token = result.json()["access_token"]
        assert password not in result.text
        headers = {"Authorization": f"Bearer {token}"}
        assert (await client.post(logout, headers=headers)).status_code == 204
        assert (await client.post(logout, headers=headers)).status_code == 401
    async with database() as db:
        events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.at))).all()
        assert [(e.action, e.outcome, e.role) for e in events] == [
            ("login", "denied", "anonymous"),
            ("login", "success", "doctor"),
            ("logout", "success", "doctor"),
            ("logout", "denied", "anonymous"),
        ]
        assert events[1].actor_id and events[1].actor_id == events[2].actor_id
        assert events[0].actor_id is None and events[3].actor_id is None
