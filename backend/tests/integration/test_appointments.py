"""Clock-controlled synthetic booking scenarios, including stale requests and races."""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import Appointment, AuditEvent
from app.main import create_app
from app.services.appointments import IST, clinic_hours

OWN = "appointments"
TEAM = "operations/appointments"


async def visit(client):
    response = await client.post("sessions", json={"consent": True})
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.fixture
async def clinic():
    passwords = {role: secrets.token_urlsafe(24) for role in ("admin", "staff", "doctor")}
    app = create_app(
        Settings(
            provider="rules",
            doctor_password=SecretStr(passwords["doctor"]),
            admin_password=SecretStr(passwords["admin"]),
            staff_password=SecretStr(passwords["staff"]),
        )
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/"
        ) as client,
    ):
        users = {}
        for role, password in passwords.items():
            response = await client.post(
                "auth/login", json={"username": role, "password": password}
            )
            users[role] = {"Authorization": "Bearer " + response.json()["access_token"]}
        yield client, users, app.state.db


def test_half_hour_slots_across_indian_midnight_with_expiry():
    start = datetime(2026, 12, 20, 16, 1, tzinfo=IST)
    tomorrow = datetime(2026, 12, 21, 9, tzinfo=IST)
    expiry = tomorrow + timedelta(hours=1)
    assert clinic_hours(start, expiry) == [
        datetime(2026, 12, 20, 11, tzinfo=UTC),
        tomorrow.astimezone(UTC),
        (tomorrow + timedelta(minutes=30)).astimezone(UTC),
    ]
    assert clinic_hours(start, start) == []


async def test_appointment_reference_and_rescheduling_across_operators(clinic):
    client, users, db = clinic
    patient = await visit(client)
    staff, admin = users["staff"], users["admin"]
    available = (await client.get(OWN, headers=patient)).json()
    assert available["appointment"] is None
    first, second, third = available["slots"][1:4]
    result = await client.post(OWN, headers=patient, json={"starts_at": first})
    assert result.status_code == 201 and first not in result.json()["slots"]
    booking = result.json()["appointment"]
    assert set(booking) == {"id", "reference", "starts_at", "confirmed"}
    assert booking["reference"].startswith("OPD-") and booking["starts_at"] == first
    assert not booking["confirmed"]
    appointment_id = booking["id"]
    assert (await client.get(TEAM, headers=staff)).json()["appointments"] == [booking]
    confirmed = await client.post(f"{OWN}/confirm", headers=patient, json={"starts_at": first})
    assert confirmed.json()["appointment"]["confirmed"]
    updated = await client.post(
        f"{TEAM}/{appointment_id}/reschedule",
        headers=staff,
        json={"previous": first, "starts_at": second},
    )
    assert updated.status_code == 200
    assert updated.json()["appointments"] == [{**booking, "starts_at": second}]
    assert first in updated.json()["slots"] and second not in updated.json()["slots"]
    # A patient submitting an old form cannot unknowingly confirm the replacement.
    stale = await client.post(f"{OWN}/confirm", headers=patient, json={"starts_at": first})
    assert stale.status_code == 409
    confirmed = await client.post(
        f"{TEAM}/{appointment_id}/confirm", headers=admin, json={"starts_at": second}
    )
    assert confirmed.json()["appointments"][0]["confirmed"]
    updated = await client.post(
        f"{OWN}/reschedule", headers=patient, json={"previous": second, "starts_at": third}
    )
    assert updated.json()["appointment"] == {**booking, "starts_at": third}
    assert (await client.delete("sessions", headers=patient)).status_code == 204
    assert (await client.get(OWN, headers=patient)).status_code == 401
    assert (await client.get(TEAM, headers=staff)).json()["appointments"] == [
        {**booking, "starts_at": third}
    ]
    async with db() as session:
        rows = await session.scalars(
            select(AuditEvent).where(AuditEvent.action.like("appointment.%"))
        )
        operations = {
            (row.role, row.action) for row in rows if str(row.record_id) == appointment_id
        }
        assert {
            ("patient", "appointment.reserve"),
            ("staff", "appointment.list"),
            ("staff", "appointment.reschedule"),
            ("admin", "appointment.confirm"),
        } <= operations


async def test_scope_and_conflicts_do_not_disclose_or_overwrite_bookings(clinic):
    client, users, db = clinic
    one, two = await visit(client), await visit(client)
    first, second = (await client.get(OWN, headers=one)).json()["slots"][1:3]
    reservation = (await client.post(OWN, headers=one, json={"starts_at": first})).json()[
        "appointment"
    ]
    assert (await client.get(OWN, headers=two)).json()["appointment"] is None
    assert (
        await client.post(f"{OWN}/confirm", headers=two, json={"starts_at": first})
    ).status_code == 404
    for path in (OWN, TEAM):
        assert (await client.get(path)).status_code == 401
    for actor in (one, two, users["doctor"]):
        assert (await client.get(TEAM, headers=actor)).status_code == 403
        wrong = await client.post(
            f"{TEAM}/{reservation['id']}/confirm", headers=actor, json={"starts_at": first}
        )
        assert wrong.status_code == 403 and reservation["reference"] not in wrong.text
    for actor in users.values():
        assert (await client.get(OWN, headers=actor)).status_code == 403
    for payload in [
        {"starts_at": "2026-01-01T09:00:00"},
        {"starts_at": first, "consent_id": str(uuid4())},
    ]:
        assert (await client.post(OWN, headers=two, json=payload)).status_code == 422
    off_grid = (datetime.fromisoformat(second) + timedelta(minutes=1)).isoformat()
    assert (await client.post(OWN, headers=two, json={"starts_at": off_grid})).status_code == 409
    assert (await client.post(OWN, headers=one, json={"starts_at": second})).status_code == 409
    assert (await client.post(OWN, headers=two, json={"starts_at": second})).status_code == 201
    collision = await client.post(
        f"{OWN}/reschedule", headers=one, json={"previous": first, "starts_at": second}
    )
    assert collision.status_code == 409 and reservation["reference"] not in collision.text
    assert (await client.get(OWN, headers=one)).json()["appointment"] == reservation
    await client.delete("consent", headers=one)
    async with db() as session:
        survivor = (await session.scalars(select(Appointment))).one()
        assert str(survivor.id) != reservation["id"]
    assert first in (await client.get(OWN, headers=two)).json()["slots"]


async def test_concurrent_reservations_have_one_winner():
    app = create_app(Settings(provider="rules"))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/"
        ) as client,
    ):
        one, two = await visit(client), await visit(client)
        slot = (await client.get(OWN, headers=one)).json()["slots"][1]
        requests = [
            client.post(OWN, headers=patient, json={"starts_at": slot}) for patient in (one, two)
        ]
        results = await asyncio.gather(*requests)
        assert sorted(result.status_code for result in results) == [201, 409]
        async with app.state.db() as session:
            row = (await session.scalars(select(Appointment))).one()
            assert str(row.id) == next(
                r.json()["appointment"]["id"] for r in results if r.status_code == 201
            )
