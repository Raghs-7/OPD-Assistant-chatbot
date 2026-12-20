"""Exercise the complete HTTP authorization and database lifecycle with synthetic data."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from argon2 import PasswordHasher
from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import AuditEvent, ClinicalRecord, ConsentRecord, Rating, User
from app.main import create_app

URGENT = "I am Ravi, male, 35. My speech is slurred."
COMMENT = "Synthetic comment from Ravi"


async def login(client, username, password):
    data = {"username": username, "password": password}
    result = await client.post("auth/login", json=data)
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["access_token"]}


async def begin(client):
    result = await client.post("sessions", json={"consent": True})
    assert result.status_code == 201
    return {"Authorization": "Bearer " + result.json()["token"]}


async def urgent_session(client):
    patient = await begin(client)
    result = await client.post(
        "turns", headers=patient, json={"turn_id": str(uuid4()), "text": URGENT}
    )
    assert result.status_code == 200 and result.json()["urgent"]
    return patient


@pytest.fixture
async def clinic():
    passwords = {role: secrets.token_urlsafe(24) for role in ("admin", "staff", "doctor")}
    settings = Settings(
        provider="rules",
        doctor_password=SecretStr(passwords["doctor"]),
        admin_password=SecretStr(passwords["admin"]),
        staff_password=SecretStr(passwords["staff"]),
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/"
        ) as client,
    ):
        accounts = {role: await login(client, role, pw) for role, pw in passwords.items()}
        yield client, accounts, app.state


async def test_staff_sees_metrics_only_and_admin_can_purge(clinic):
    client, accounts, state = clinic
    patient = await urgent_session(client)
    doctor, staff, admin = accounts["doctor"], accounts["staff"], accounts["admin"]
    for score in (1, 5):
        body = {"rating": score, "comment": COMMENT}
        assert (await client.post("feedback", headers=patient, json=body)).status_code == 204
    async with state.db() as session:
        record = (await session.scalars(select(ClinicalRecord))).one()
        consent = (await session.scalars(select(ConsentRecord))).one()
        rating = (await session.scalars(select(Rating))).one()
        assert record.consent_id == rating.consent_id == consent.id
        assert consent.notice and consent.expires_at - consent.accepted_at == timedelta(hours=24)
        assert b"Ravi" not in record.ciphertext and b"slurred" not in record.ciphertext
        assert COMMENT.encode() not in rating.ciphertext and rating.rating == 5
        assert record.ciphertext and rating.ciphertext

    path = f"reports/{record.id}"
    assert (await client.get(path, headers=doctor)).json()["urgent_reason"] == URGENT
    assert (await client.post(f"{path}/review", headers=doctor)).status_code == 200
    assert (await client.delete("sessions", headers=patient)).status_code == 204
    for operator in (staff, admin):
        usage = await client.get("operations/usage", headers=operator)
        assert usage.json() == {"ratings": 1, "average_rating": 5, "screenings": 1, "reviews": 1}
        for url in ("reports", path, f"{path}/pdf"):
            assert (await client.get(url, headers=operator)).status_code == 403
        assert (await client.post(f"{path}/review", headers=operator)).status_code == 403
    for other in (doctor, staff):
        assert (await client.get("operations/audit", headers=other)).status_code == 403
        assert (await client.delete(f"operations/{path}", headers=other)).status_code == 403
    assert (await client.delete(f"operations/{path}", headers=admin)).status_code == 204
    assert (await client.get(path, headers=doctor)).status_code == 404
    async with state.db() as session:
        for table in (ClinicalRecord, ConsentRecord, Rating):
            assert await session.scalar(select(table)) is None

    audit = await client.get("operations/audit", headers=admin)
    assert audit.status_code == 200 and audit.headers["cache-control"] == "no-store"
    assert all(term not in audit.text for term in ("Ravi", "slurred", COMMENT, "Bearer "))
    times = [datetime.fromisoformat(event["at"]) for event in audit.json()]
    assert all(t.tzinfo for t in times) and times == sorted(times, reverse=True)
    events = [e for e in audit.json() if e["record_id"] == str(record.id)]
    accessed = {
        e["action"]
        for e in events
        if e["actor_id"] == str(record.doctor_id) and e["outcome"] == "success"
    }
    assert {"report.read", "report.review"} <= accessed
    assert any(e["role"] == "admin" and e["outcome"] == "success" for e in events)
    assert any(e["outcome"] == "denied" for e in audit.json())


async def test_unassigned_doctor_cannot_discover_read_or_edit_report(clinic):
    client, accounts, state = clinic
    await urgent_session(client)
    password = secrets.token_urlsafe(24)
    async with state.db.begin() as session:
        # A second authenticated clinician, deliberately without any assigned report.
        other = User(
            username="colleague", role="doctor", password_hash=PasswordHasher().hash(password)
        )
        session.add(other)
        report = (await session.scalars(select(ClinicalRecord))).one()
    colleague = await login(client, "colleague", password)
    assert (await client.get("reports", headers=colleague)).json() == []
    for path in (f"reports/{report.id}", f"reports/{uuid4()}"):
        for url in (path, f"{path}/pdf"):
            assert (await client.get(url, headers=colleague)).status_code == 404
        assert (await client.post(f"{path}/review", headers=colleague)).status_code == 404
    result = await client.get(f"reports/{report.id}", headers=accounts["doctor"])
    assert result.json()["reviewed_at"] is None
    async with state.db() as session:
        assert await session.scalar(
            select(AuditEvent).where(
                AuditEvent.actor_id == other.id,
                AuditEvent.record_id == report.id,
                AuditEvent.outcome == "denied",
            )
        )


async def test_withdrawal_and_abandonment_remove_only_that_visit(clinic):
    client, accounts, state = clinic
    patient = await urgent_session(client)
    retained = await urgent_session(client)
    incomplete = await begin(client)
    for visitor in (patient, incomplete):
        body = {"rating": 3, "comment": COMMENT}
        assert (await client.post("feedback", headers=visitor, json=body)).status_code == 204

    for route in ("operations/usage", "operations/audit"):
        assert (await client.get(route, headers=patient)).status_code == 403
    assert (await client.delete("consent", headers=accounts["admin"])).status_code == 403
    assert (await client.delete("consent", headers=patient)).status_code == 204
    assert (await client.delete("consent", headers=patient)).status_code == 401
    assert (await client.delete("sessions", headers=incomplete)).status_code == 204
    async with state.db() as session:
        consent = (await session.scalars(select(ConsentRecord))).one()
        report = (await session.scalars(select(ClinicalRecord))).one()
        assert consent.id == report.consent_id
        assert await session.scalar(select(Rating)) is None
    assert (await client.delete("consent", headers=retained)).status_code == 204
    assert (await client.get("reports", headers=accounts["doctor"])).json() == []


async def test_disabled_account_loses_access_even_with_an_unexpired_token(clinic):
    client, accounts, state = clinic
    await urgent_session(client)
    async with state.db.begin() as session:
        doctor = (await session.scalars(select(User).where(User.role == "doctor"))).one()
        doctor.active = False
    assert (await client.get("reports", headers=accounts["doctor"])).status_code == 403


async def test_corruption_gives_a_generic_error_without_revealing_report_data(clinic):
    client, accounts, state = clinic
    await urgent_session(client)
    async with state.db.begin() as session:
        record = (await session.scalars(select(ClinicalRecord))).one()
        record.ciphertext = record.ciphertext[:-1]
    for url in ("reports", f"reports/{record.id}", f"reports/{record.id}/pdf"):
        response = await client.get(url, headers=accounts["doctor"])
        assert response.status_code == 503
        assert all(
            term not in response.text for term in ("Ravi", "slurred", "ciphertext", "InvalidTag")
        )


async def test_retention_job_removes_reports_and_comments_before_audit(clinic, monkeypatch):
    client, accounts, state = clinic
    patient = await urgent_session(client)
    body = {"rating": 4, "comment": COMMENT}
    assert (await client.post("feedback", headers=patient, json=body)).status_code == 204
    future = datetime.now(UTC) + timedelta(hours=25)
    monkeypatch.setattr("app.services.queue.now", lambda: future)
    usage = await client.get("operations/usage", headers=accounts["staff"])
    assert usage.json() == {"screenings": 0, "reviews": 0, "ratings": 0, "average_rating": None}
    await state.sessions.reports.cleanup()
    async with state.db() as session:
        for table in (ClinicalRecord, ConsentRecord, Rating):
            assert await session.scalar(select(table)) is None
        assert await session.scalar(select(AuditEvent).where(AuditEvent.action == "consent.expire"))
    future += timedelta(days=31)
    await state.sessions.reports.cleanup()
    async with state.db() as session:
        assert await session.scalar(select(AuditEvent)) is None


async def test_admin_erasure_expires_the_visit(clinic):
    client, accounts, _ = clinic
    patient = await urgent_session(client)
    (report,) = (await client.get("reports", headers=accounts["doctor"])).json()
    path = f"operations/reports/{report['id']}"
    assert (await client.delete(path, headers=accounts["admin"])).status_code == 204
    assert (await client.post("feedback", headers=patient, json={"rating": 4})).status_code == 401
