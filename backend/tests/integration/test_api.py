import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.main import create_app

API = "/api/v1"


@pytest.fixture
def client():
    with TestClient(create_app(Settings(provider="rules"))) as c:
        yield c


def start(client, *, interview=True):
    result = client.post(f"{API}/sessions", json={"consent": True, "interview": interview})
    assert result.status_code == 201
    assert result.headers["cache-control"] == "no-store"
    assert result.json()["prompt"]["field"] == "symptoms"
    return {"Authorization": "Bearer " + result.json()["token"]}


def send(client, headers, text, turn_id=None):
    return client.post(
        f"{API}/turns",
        json={"text": text, "turn_id": turn_id or str(uuid4())},
        headers=headers,
    )


@pytest.mark.parametrize("body", [{}, {"consent": 1}, {"consent": False}, {"consent": "true"}])
def test_requires_explicit_consent(client, body):
    assert client.post(f"{API}/sessions", json=body).status_code == 422


def test_ravi_legacy_form_client(client):
    headers = start(client, interview=False)
    first = send(client, headers, "I have been having frequent headaches and dizziness.").json()
    assert first["choices"] == ["Rarely", "Occasionally", "Frequently", "All the time"]
    assert "headache" in first["text"]
    for answer, next_field in [
        ("Frequently, 3 times a week", "severity"),
        ("7/10", "duration"),
        ("two weeks", "notes"),
        ("After work", "duration"),
        ("A few days", "severity"),
        ("4", "frequency"),
        ("Occasionally", "notes"),
        ("No", "other_symptoms"),
        ("No", "name"),
        ("Ravi", "age"),
        ("35", "gender"),
        ("Male", "history"),
        ("None", "medications"),
        ("None", "lifestyle"),
        ("6 hours of sleep", "review"),
    ]:
        result = send(client, headers, answer)
        assert result.status_code == 200
        assert result.json()["field"] == next_field, result.json()
    review = result.json()["text"]
    assert all(
        term in review
        for term in [
            "Ravi",
            "Headache",
            "3 times a week",
            "7/10",
            "After work",
            "Dizziness",
            "4/10",
            "6 hours of sleep",
        ]
    )
    assert send(client, headers, "Confirm").json()["complete"]
    assert send(client, headers, "Anything").status_code == 409
    assert client.post(f"{API}/feedback", headers=headers, json={"rating": 5}).status_code == 204
    assert client.delete(f"{API}/sessions", headers=headers).status_code == 204
    assert send(client, headers, "headache").status_code == 401


def test_invalid_session_and_no_input_reflected_in_errors(client):
    for headers in ({}, {"Authorization": "Bearer invalid"}):
        assert send(client, headers, "headache").status_code == 401
        assert client.delete(f"{API}/sessions", headers=headers).status_code == 401
        assert (
            client.post(f"{API}/feedback", headers=headers, json={"rating": 3}).status_code == 401
        )
    result = send(client, start(client), "private" * 300)
    assert result.status_code == 422
    assert "private" not in result.text


def test_simultaneous_sessions_and_retry_safety(client):
    first, second = start(client), start(client)
    key = str(uuid4())
    result = send(client, first, "headache", key).json()
    assert result == send(client, first, "headache", key).json()
    assert send(client, first, "different", key).status_code == 409
    assert "dizziness" in send(client, second, "I am dizzy", key).json()["text"]
    assert "headache" in send(client, first, "a few days").json()["text"]
    assert client.post(f"{API}/feedback", headers=first, json={"rating": 0}).status_code == 422
    assert (
        client.post(
            f"{API}/feedback", headers=first, json={"rating": 5, "comment": "x" * 501}
        ).status_code
        == 422
    )


def test_expiry_and_capacity(monkeypatch):
    now = 0
    monkeypatch.setattr("app.services.sessions.monotonic", lambda: now)
    with TestClient(create_app(Settings(provider="rules", max_sessions=1))) as client:
        headers = start(client)
        assert client.post(f"{API}/sessions", json={"consent": True}).status_code == 503
        now = 910
        assert send(client, headers, "dizziness").status_code == 401
        start(client)


class Stub:
    def __init__(self):
        self.requests = []

    async def suggest(self, text):
        self.requests.append(text)
        return ["dizziness"]


def test_safety_runs_before_model_and_works_during_followup():
    model = Stub()
    with TestClient(create_app(extractor=model)) as client:
        headers = start(client)
        send(client, headers, "headache")
        alert = send(client, headers, "It started suddenly").json()
        assert alert["urgent"] and alert["complete"] and not alert["choices"]
        assert "emergency" in alert["text"]
        assert send(client, start(client), "I have slurred speech").json()["urgent"]
        assert not model.requests


def test_unknown_suggestions_require_confirmation():
    model = Stub()
    with TestClient(create_app(extractor=model)) as client:
        headers = start(client, interview=False)
        phrase = "The ground is moving beneath me"
        prompt = send(client, headers, phrase).json()
        assert "dizziness" in prompt["choices"]
        assert model.requests == [phrase]
        assert send(client, headers, "dizziness").json()["field"] == "duration"
        assert send(client, headers, "yesterday").json()["field"] == "severity"
        assert model.requests == [phrase]


def test_socket_uses_the_same_screening_session(client):
    headers = start(client)
    send(client, headers, "I feel dizzy")
    with client.websocket_connect(f"{API}/live") as socket:
        token = headers["Authorization"].split()[1]
        socket.send_json({"type": "authenticate", "token": token})
        assert socket.receive_json() == {"type": "ready"}
        socket.send_json({"turn_id": str(uuid4()), "text": "3 days"})
        assert socket.receive_json()["field"] == "severity"
    assert send(client, headers, "8").json()["field"] == "frequency"


def test_socket_rejects_invalid_session_or_origin(client):
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{API}/live", headers={"Origin": "https://wrong.invalid"}),
    ):
        pass
    with client.websocket_connect(f"{API}/live") as socket:
        socket.send_json({"type": "authenticate", "token": "invalid"})
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()


async def test_deleted_visit_cannot_be_resurrected_by_delayed_model():
    class Interrupted:
        async def read(self, text, topic, context):
            assert (await client.delete(f"{API}/sessions", headers=headers)).status_code == 204
            return None

    app = create_app(reader=Interrupted())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        token = (await client.post(f"{API}/sessions", json={"consent": True})).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        body = {"turn_id": str(uuid4()), "text": "Ground is moving"}
        async with asyncio.timeout(2):
            result = await client.post(f"{API}/turns", headers=headers, json=body)
        assert result.status_code == 401


def test_urgent_guidance_survives_storage_outage(client, monkeypatch, caplog):
    from sqlalchemy.exc import SQLAlchemyError

    async def unavailable(visit, report):
        raise SQLAlchemyError(report.urgent_reason)

    monkeypatch.setattr(client.app.state.sessions.reports, "add", unavailable)
    patient = start(client)
    text = "Ravi, 35. My speech is slurred."
    result = send(client, patient, text)
    assert result.status_code == 200
    assert result.json()["urgent"] and "emergency" in result.json()["text"]
    assert "Ravi" not in caplog.text and "slurred" not in caplog.text
