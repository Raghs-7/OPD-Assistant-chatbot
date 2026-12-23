"""Never contact a provider. All addresses, settings and outbound requests here are fake."""

import asyncio
import secrets
import ssl
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import AuditEvent, ClinicalRecord, ConsentRecord
from app.main import create_app
from app.providers.notifications import (
    NOTICE,
    DeliveryError,
    NotificationSettings,
    configuration,
    deliver,
)

EMAIL = {"channel": "email", "consent": True}
CHAT = {"channel": "whatsapp", "consent": True}


@pytest.fixture
def config(monkeypatch):
    for field in NotificationSettings.model_fields:
        monkeypatch.delenv(f"OPD_NOTIFY_{field.upper()}", raising=False)
    return NotificationSettings(
        enabled=True,
        smtp_host="smtp.example.org",
        smtp_user=SecretStr("sender@example.org"),
        smtp_password=SecretStr(secrets.token_hex(16)),
        email_to=SecretStr("demo@example.org"),
        whatsapp_phone_id=SecretStr("1234"),
        whatsapp_to=SecretStr("12025550124"),
        whatsapp_token=SecretStr(secrets.token_hex(24)),
        whatsapp_version="v99.0",
    )


@pytest.fixture
async def clinic(config, monkeypatch):
    app = create_app(Settings(provider="rules"))
    app.dependency_overrides[configuration] = lambda: config
    fake = AsyncMock()
    monkeypatch.setattr("app.api.notifications.deliver", fake)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            base_url="http://test/api/v1/", transport=httpx.ASGITransport(app=app)
        ) as client,
    ):
        assert (await client.get("notifications")).status_code == 401
        token = (await client.post("sessions", json={"consent": True})).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        yield client, app.state.db, fake


async def answer(client, text):
    result = await client.post("turns", json={"text": text, "turn_id": str(uuid4())})
    assert result.status_code == 200
    return result.json()


async def finish(client):
    for text in (
        "Headache",
        "today",
        "4",
        "Rarely",
        "No",
        "No",
        "None",
        "None",
        "Skip",
        "Skip",
        "No",
        "Ravi",
        "35",
        "Male",
    ):
        result = await answer(client, text)
    assert result["field"] == "review"
    assert (await answer(client, "Confirm"))["complete"]


async def test_opt_in_only_for_confirmed_normal_reports(clinic):
    client, _, fake = clinic
    assert (await client.get("notifications")).json() == {"channels": []}
    assert (await client.post("notifications", json=EMAIL)).status_code == 409
    assert (await answer(client, "My speech is slurred"))["urgent"]
    assert (await client.post("notifications", json=EMAIL)).status_code == 409
    fake.assert_not_awaited()


async def test_one_attempt_each_even_under_racing_requests_and_provider_failure(clinic, config):
    client, db, fake = clinic
    await finish(client)
    fake.assert_not_awaited()
    assert (await client.get("notifications")).json() == {"channels": ["email", "whatsapp"]}
    for body in (
        {"channel": "email"},
        {**EMAIL, "consent": 1},
        {**EMAIL, "consent": False},
        {**CHAT, "recipient": "someone@example.org"},
        {**CHAT, "message": "Ravi"},
    ):
        assert (await client.post("notifications", json=body)).status_code == 422
    fake.assert_not_awaited()
    results = await asyncio.gather(*(client.post("notifications", json=EMAIL) for _ in range(2)))
    assert sorted(r.status_code for r in results) == [202, 409]
    fake.assert_awaited_once_with(config, "email")
    assert (await client.get("notifications")).json() == {"channels": ["whatsapp"]}
    fake.side_effect = DeliveryError("demo@example.org")
    uncertain = await client.post("notifications", json=CHAT)
    assert uncertain.status_code == 502 and "demo@example.org" not in uncertain.text
    assert (await client.post("notifications", json=CHAT)).status_code == 409
    assert fake.await_count == 2
    async with db() as session:
        row = (await session.scalars(select(ClinicalRecord))).one()
        events = await session.scalars(select(AuditEvent).where(AuditEvent.record_id == row.id))
        actions = {(e.action, e.outcome) for e in events}
        assert {
            ("notify.email.opt_in", "success"),
            ("notify.email", "accepted"),
            ("notify.whatsapp.opt_in", "success"),
            ("notify.whatsapp", "unconfirmed"),
        } <= actions
        assert "Ravi" not in str(actions) and "example.org" not in str(actions)
    assert (await client.delete("consent")).status_code == 204
    assert (await client.post("notifications", json=CHAT)).status_code == 401


async def test_disabled_and_expired_visits_cannot_send(clinic, config):
    client, db, fake = clinic
    await finish(client)
    config.enabled = False
    assert (await client.post("notifications", json=CHAT)).status_code == 503
    config.enabled = True
    async with db.begin() as session:
        consent = (await session.scalars(select(ConsentRecord))).one()
        consent.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    assert (await client.get("notifications")).json() == {"channels": []}
    assert (await client.post("notifications", json=EMAIL)).status_code == 409
    fake.assert_not_awaited()


def test_fail_closed_settings(config, monkeypatch):
    assert configuration().channels() == []
    monkeypatch.setenv("OPD_NOTIFY_ENABLED", "true")
    assert configuration().channels() == []
    monkeypatch.setenv("OPD_NOTIFY_SMTP_PORT", "not a number")
    assert configuration().channels() == []
    config.email_to = SecretStr("demo@example.org\nCc: other@example.org")
    config.whatsapp_version = "../../bad"
    assert config.channels() == []


async def test_smtp_uses_implicit_tls_and_fixed_body(config, monkeypatch):
    provider = MagicMock()
    server = provider.return_value.__enter__.return_value
    server.send_message.return_value = {}
    monkeypatch.setattr("smtplib.SMTP_SSL", provider)
    await deliver(config, "email")
    assert provider.call_args.args == ("smtp.example.org", 465)
    context = provider.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    message = server.send_message.call_args.args[0]
    assert message["To"] == "demo@example.org" and not message.is_multipart()
    assert message.get_content().strip() == NOTICE
    server.send_message.side_effect = OSError("private recipient")
    with pytest.raises(DeliveryError) as error:
        await deliver(config, "email")
    assert "private" not in str(error.value)


async def test_whatsapp_requires_provider_acceptance_and_sends_no_visit_data(config, monkeypatch):
    provider = MagicMock()
    client = provider.return_value.__aenter__.return_value
    client.post = AsyncMock()
    client.post.return_value = MagicMock()
    client.post.return_value.json.return_value = {"messages": [{"id": "demo"}]}
    monkeypatch.setattr("app.providers.notifications.httpx.AsyncClient", provider)
    await deliver(config, "whatsapp")
    args = client.post.call_args
    assert args.args == ("https://graph.facebook.com/v99.0/1234/messages",)
    assert args.kwargs["json"] == {
        "messaging_product": "whatsapp",
        "to": "12025550124",
        "type": "text",
        "text": {"preview_url": False, "body": NOTICE},
    }
    client.post.return_value.json.return_value = {"messages": []}
    with pytest.raises(DeliveryError):
        await deliver(config, "whatsapp")
