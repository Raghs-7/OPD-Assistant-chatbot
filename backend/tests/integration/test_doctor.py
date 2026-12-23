import io
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pypdf import PdfReader

from app.core.config import Settings
from app.main import create_app

API = "/api/v1"
DOCTOR = f"{API}/reports"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def authorized():
    password = secrets.token_urlsafe(24)
    settings = Settings(doctor_password=SecretStr(password), provider="rules")
    with TestClient(create_app(settings)) as client:
        auth = client.post(f"{API}/auth/login", json={"username": "doctor", "password": password})
        assert auth.status_code == 200
        assert auth.json()["role"] == "doctor" and auth.headers["cache-control"] == "no-store"
        yield client, bearer(auth.json()["access_token"])


def begin(client, *, interview=True):
    return bearer(
        client.post(f"{API}/sessions", json={"consent": True, "interview": interview}).json()[
            "token"
        ]
    )


def turns(client, patient, *answers):
    for answer in answers:
        body = {"turn_id": str(uuid4()), "text": answer}
        result = client.post(f"{API}/turns", headers=patient, json=body)
        assert result.status_code == 200
    return result.json(), body


def test_doctor_access_isolated_and_revocable(authorized):
    client, doctor = authorized
    patient = begin(client)
    turns(client, patient, "My speech is slurred")
    report_id = client.get(DOCTOR, headers=doctor).json()[0]["id"]
    url = f"{DOCTOR}/{report_id}"
    assert client.post(f"{API}/auth/logout", headers=doctor).status_code == 204
    for headers, status in (({}, 401), (patient, 403), (doctor, 401)):
        for path in [DOCTOR, url, f"{url}/pdf"]:
            assert client.get(path, headers=headers).status_code == status
        assert client.post(f"{url}/review", headers=headers).status_code == status
    for username in ("Doctor", "doctor"):
        wrong = {"username": username, "password": secrets.token_urlsafe(16)}
        assert client.post(f"{API}/auth/login", json=wrong).status_code == 401


def test_ravi_snapshot_after_review_and_clear(authorized):
    client, doctor = authorized
    patient = begin(client, interview=False)
    prompt, _ = turns(
        client,
        patient,
        "I have been having frequent headaches and dizziness.",
        "3 times a week",
        "7",
        "two weeks",
        "After work",
        "Skip",
        "Skip",
        "Skip",
        "No",
        "No",
        "Ravi",
        "35",
        "Male",
        "None",
        "None",
        "Skip",
    )
    assert prompt["field"] == "review"
    assert client.get(DOCTOR, headers=doctor).json() == []
    _, final = turns(client, patient, "Confirm")
    assert client.post(f"{API}/turns", headers=patient, json=final).status_code == 200
    assert client.delete(f"{API}/sessions", headers=patient).status_code == 204

    (queued,) = client.get(DOCTOR, headers=doctor).json()
    assert queued["name"] == "Ravi" and queued["reviewed_at"] is None
    assert "symptoms" not in queued
    url = f"{DOCTOR}/{queued['id']}"
    report = client.get(url, headers=doctor).json()
    headache, dizzy = report["symptoms"]
    assert headache["name"] == "headache" and headache["severity"] == 7
    assert headache["notes"] == "After work" and headache["frequency_detail"] == "3 times a week"
    assert dizzy["name"] == "dizziness" and dizzy["severity"] is None
    for _ in range(2):
        result = client.get(f"{url}/pdf", headers=doctor)
        assert result.status_code == 200
        assert result.headers["content-type"] == "application/pdf"
        assert result.headers["cache-control"] == "no-store"
        assert "Ravi" not in result.headers["content-disposition"]
        content = " ".join(PdfReader(io.BytesIO(result.content)).pages[0].extract_text().split())
        assert all(
            word in content.lower() for word in ("ravi", "headache", "dizziness", "after work")
        )

    reviewed = client.post(f"{url}/review", headers=doctor).json()
    assert reviewed["reviewed_at"]
    assert reviewed == client.post(f"{url}/review", headers=doctor).json()
    assert client.get(f"{DOCTOR}/{uuid4()}", headers=doctor).status_code == 404


def test_abandoned_session_is_not_a_report_and_urgent_text_is_preserved(authorized):
    client, doctor = authorized
    patient = begin(client)
    turns(client, patient, "headache")
    client.delete(f"{API}/sessions", headers=patient)
    assert client.get(DOCTOR, headers=doctor).json() == []
    urgent = "My left arm is suddenly weak"
    prompt, _ = turns(client, begin(client), "headache", urgent)
    assert prompt["urgent"]
    (summary,) = client.get(DOCTOR, headers=doctor).json()
    assert summary["urgent"] and summary["name"] is None
    report = client.get(f"{DOCTOR}/{summary['id']}", headers=doctor).json()
    assert report["urgent_reason"] == urgent and report["symptoms"][0]["name"] == "headache"


def test_demo_report_expiry(authorized, monkeypatch):
    client, doctor = authorized
    turns(client, begin(client), "My face is drooping")
    (report,) = client.get(DOCTOR, headers=doctor).json()
    later = datetime.now(UTC) + timedelta(hours=24, seconds=1)
    monkeypatch.setattr("app.services.queue.now", lambda: later)
    assert client.get(f"{DOCTOR}/{report['id']}", headers=doctor).status_code == 404
    assert client.get(DOCTOR, headers=doctor).json() == []
