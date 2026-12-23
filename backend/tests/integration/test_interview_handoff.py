"""Verify the patient-to-doctor handoff, including edits, using only fictional statements."""

import secrets
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pypdf import PdfReader

from app.core.config import Settings
from app.main import create_app
from app.providers.history import Mention, Reading

API = "/api/v1"
REPORTS = f"{API}/reports"
STORY = "My fingers feel like tiny bubbles are popping under the skin."


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def clinic():
    password = secrets.token_urlsafe(24)
    settings = Settings(
        provider="rules",
        doctor_password=SecretStr(password),
        staff_password=SecretStr(secrets.token_urlsafe(24)),
    )
    with TestClient(create_app(settings)) as client:

        def login(role):
            credentials = getattr(settings, f"{role}_password")
            response = client.post(
                f"{API}/auth/login",
                json={"username": role, "password": credentials.get_secret_value()},
            )
            assert response.status_code == 200
            return bearer(response.json()["access_token"])

        yield client, login("doctor"), login("staff")


def begin(client):
    result = client.post(f"{API}/sessions", json={"consent": True, "interview": True})
    assert result.status_code == 201
    assert result.json()["prompt"]["interview"]
    return bearer(result.json()["token"])


def send(client, patient, *messages):
    for text in messages:
        result = client.post(
            f"{API}/turns", headers=patient, json={"turn_id": str(uuid4()), "text": text}
        )
        assert result.status_code == 200
    return result.json()


def pdf_text(client, doctor, path):
    result = client.get(f"{path}/pdf", headers=doctor)
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    pages = PdfReader(BytesIO(result.content)).pages
    return " ".join(" ".join(page.extract_text() for page in pages).split())


def test_unfamiliar_account_requires_confirmation_and_stays_out_of_queue(clinic):
    client, doctor, staff = clinic
    patient = begin(client)
    followup = send(client, patient, STORY)
    assert followup["limited"] and followup["field"] == "followup"
    review = send(client, patient, "Review now")
    assert review["field"] == "review" and STORY in review["text"]
    assert client.get(REPORTS, headers=doctor).json() == []
    done = send(client, patient, "Confirm")
    assert done["complete"] and done["preparation"] == review["preparation"]
    assert any("medicine" in item.lower() for item in done["preparation"])

    (summary,) = client.get(REPORTS, headers=doctor).json()
    assert not {"observations", "clarify", "symptoms", "preparation"} & summary.keys()
    assert STORY not in str(summary)
    path = f"{REPORTS}/{summary['id']}"
    for unauthorized in (staff, patient, begin(client)):
        for resource in (path, f"{path}/pdf"):
            assert client.get(resource, headers=unauthorized).status_code == 403

    report = client.get(path, headers=doctor).json()
    assert not report["symptoms"]
    assert report["observations"][0]["text"] == STORY
    assert report["clarify"]
    assert not {"preparation", "transcript", "diagnosis", "recommendations"} & report.keys()
    assert STORY in pdf_text(client, doctor, path)
    assert client.delete(f"{API}/consent", headers=patient).status_code == 204
    assert client.get(REPORTS, headers=doctor).json() == []
    for resource in (path, f"{path}/pdf"):
        assert client.get(resource, headers=doctor).status_code == 404


class VisitReader:
    """A single model result for the opening answer. Controls never require inference."""

    facts = [
        ("complaint", "My hands buzz.", ""),
        ("visit", "I saw a doctor at Hill Clinic twice.", ""),
        ("test", "I had a scan.", ""),
        ("treatment", "I tried a blue tablet.", ""),
        ("response", "It helped for two hours.", "My hands buzz."),
        ("recurrence", "It came back before bed.", "My hands buzz."),
    ]
    story = " ".join(text for _, text, _ in facts)

    async def read(self, text, topic, context):
        assert text == self.story and topic == "symptoms"
        return Reading(
            facts=[Mention(kind=k, text=t, concern=c) for k, t, c in self.facts],
            ask="impact",
        )


@pytest.fixture
def visit(clinic, monkeypatch):
    client, doctor, _ = clinic
    monkeypatch.setattr(client.app.state.sessions, "reader", VisitReader())
    patient = begin(client)
    review = send(client, patient, VisitReader.story, "Review now")
    assert review["field"] == "review"
    assert any("scan reports" in item for item in review["preparation"])
    return client, doctor, patient


def edit(client, patient, number, new):
    selection = send(client, patient, "Edit")
    entry = f"Entry {number}"
    assert entry in selection["choices"]
    question = send(client, patient, entry)
    assert "Remove" in question["choices"]
    review = send(client, patient, new)
    assert review["field"] == "review"
    return review


def test_corrected_concern_and_treatment_links_survive_review_and_pdf(visit):
    client, doctor, patient = visit
    corrected = "My left hand buzzes."
    medicine = "I think it was the <green> tablet."
    edit(client, patient, 1, corrected)
    review = edit(client, patient, 4, medicine)
    assert "blue tablet" not in review["text"]
    assert corrected in review["text"] and medicine in review["text"]
    translated = client.post(f"{API}/language", headers=patient, json={"language": "hi"}).json()
    assert corrected in translated["text"] and medicine in translated["text"]
    assert any("रिपोर्ट" in item for item in translated["preparation"])
    confirmed = send(client, patient, "पुष्टि करें")
    assert confirmed["complete"] and confirmed["preparation"] == translated["preparation"]

    (summary,) = client.get(REPORTS, headers=doctor).json()
    path = f"{REPORTS}/{summary['id']}"
    report = client.get(path, headers=doctor).json()
    facts = {o["kind"]: o for o in report["observations"]}
    assert "Hill Clinic twice" in facts["visit"]["text"]
    for key in ("response", "recurrence"):
        assert facts[key]["concern"] == corrected
        assert facts[key]["treatment"] == medicine
    assert "two hours" in facts["response"]["text"]
    assert "before bed" in facts["recurrence"]["text"]
    assert (
        client.post(f"{path}/review", headers=doctor).json()["observations"]
        == report["observations"]
    )
    document = pdf_text(client, doctor, path)
    assert corrected in document and medicine in document
    assert "blue tablet" not in document and "My hands buzz." not in document
    assert "Clarify with the patient" in document


def test_remove_treatment_preserves_outcome_without_a_stale_link(visit):
    client, doctor, patient = visit
    review = edit(client, patient, 4, "Remove")
    assert "blue tablet" not in review["text"]
    send(client, patient, "Confirm")
    (entry,) = client.get(REPORTS, headers=doctor).json()
    report = client.get(f"{REPORTS}/{entry['id']}", headers=doctor).json()
    assert "blue tablet" not in str(report)
    assert all(o["treatment"] is None for o in report["observations"])
    assert any(o["kind"] == "response" for o in report["observations"])


def test_review_shortcut_during_edit_never_overwrites_the_original(visit):
    client, _, patient = visit
    review = edit(client, patient, 2, "Review now")
    assert "Hill Clinic twice" in review["text"]
    assert "Review now" not in review["text"]
    assert send(client, patient, "Confirm")["complete"]


def test_correcting_a_denial_and_cancelling_an_edit_in_hindi(clinic):
    client, doctor, _ = clinic
    patient = begin(client)
    prior_care = send(client, patient, STORY, "Skip", "Skip")
    assert "doctor" in prior_care["text"]
    treatment = send(client, patient, "No")
    assert "medicine" in treatment["text"]
    review = send(client, patient, "No", "Review now")
    assert "3. Treatment tried — No" in review["text"]
    assert any("without these" in item for item in review["preparation"])
    corrected = "I tried a tablet."
    edit(client, patient, 3, corrected)
    question = send(client, patient, "बदलें", "जानकारी 3")
    assert "रद्द करें" in question["choices"]
    cancelled = send(client, patient, "रद्द करें")
    assert cancelled["field"] == "review" and corrected in cancelled["text"]
    assert send(client, patient, "पुष्टि करें")["complete"]
    (entry,) = client.get(REPORTS, headers=doctor).json()
    report = client.get(f"{REPORTS}/{entry['id']}", headers=doctor).json()
    treatments = [o["text"] for o in report["observations"] if o["kind"] == "treatment"]
    assert treatments == [corrected]
    assert "Effect of treatment" in report["clarify"]


def test_urgent_interruption_preempts_edit_and_routine_preparation(visit):
    client, doctor, patient = visit
    warning = "My speech is suddenly slurred"
    reply = send(client, patient, "Edit", "Entry 1", warning)
    assert reply["urgent"] and reply["complete"] and not reply["preparation"]
    assert "Seek emergency care now" in reply["text"]
    (entry,) = client.get(REPORTS, headers=doctor).json()
    assert entry["urgent"]
    report = client.get(f"{REPORTS}/{entry['id']}", headers=doctor).json()
    assert report["urgent_reason"] == warning
    assert report["observations"][0]["text"] == "My hands buzz."
