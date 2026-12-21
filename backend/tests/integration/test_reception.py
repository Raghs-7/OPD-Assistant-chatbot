"""The demo directory never alters the intake or books on the patient's behalf."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


class UnexpectedModel:
    async def suggest(self, text):
        raise AssertionError("Directory queries should not be sent to a language model")


@pytest.fixture
def kiosk():
    with TestClient(create_app(extractor=UnexpectedModel())) as client:
        session = client.post("/api/v1/sessions", json={"consent": True}).json()
        client.headers["Authorization"] = "Bearer " + session["token"]
        yield client


def say(client, text):
    response = client.post("/api/v1/turns", json={"turn_id": str(uuid4()), "text": text})
    assert response.status_code == 200
    return response.json()


def test_public_reception(kiosk):
    del kiosk.headers["authorization"]
    results = []
    for language in ("en", "hi"):
        response = kiosk.get("/api/v1/reception", params={"language": language})
        items = response.json()["items"]
        assert all(set(item) == {"id", "question", "answer"} for item in items)
        by_name = {item["id"]: item for item in items}
        assert "204" in by_name["neurology"]["answer"]
        assert "20–30" in by_name["wait"]["answer"]
        results.append(by_name)
    assert results[0].keys() == results[1].keys()
    assert kiosk.get("/api/v1/reception?language=fr").status_code == 422
    assert kiosk.get("/api/v1/appointments").status_code == 401


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Where is Neurology?", "Room 204"),
        ("न्यूरोलॉजी विभाग कहाँ है?", "204"),
        ("How long is the wait?", "20–30"),
        ("कितनी देर इंतज़ार करना होगा?", "20–30"),
        ("How do I get to MRI?", "Lift A"),
        ("Where is the pharmacy?", "ground floor"),
        ("Can I book an appointment?", "Reception"),
        ("What are the OPD hours?", "9 am"),
        ("Where is the unicorn ward?", "help desk"),
        ("I need a wheelchair, please", "wheelchair assistance"),
    ],
)
def test_reception_answers_in_context(kiosk, question, expected):
    assert say(kiosk, "I'm dizzy")["field"] == "duration"
    prompt = say(kiosk, question)
    assert expected in prompt["text"] and prompt["field"] == "duration"
    assert prompt["language"] == ("hi" if "?" in question and ord(question[0]) > 127 else "en")
    prompt = say(kiosk, "three days")
    assert "dizziness" in prompt["text"] and prompt["field"] == "severity"
    assert kiosk.get("/api/v1/appointments").json()["appointment"] is None


def test_reception_never_takes_priority_over_urgent_signs(kiosk):
    result = say(kiosk, "Where is Neurology? My face is drooping.")
    assert result["urgent"] and result["complete"] and "204" not in result["text"]


def test_directory_requests_cannot_fill_in_clinical_notes(kiosk):
    for text in ("headache", "three days", "5", "Rarely"):
        prompt = say(kiosk, text)
    assert prompt["field"] == "notes"
    for text in (
        "How long will I have to wait?",
        "I would like to make an appointment",
        "I want to know the waiting time",
    ):
        response = say(kiosk, text)
        assert response["field"] == "notes"
        assert "20–30" in response["text"] or "Reception" in response["text"]
    for text in ("after work", "No", "Skip", "Skip", "Skip", "None", "None", "Skip"):
        prompt = say(kiosk, text)
    assert prompt["field"] == "review" and "after work" in prompt["text"]
    assert "wait" not in prompt["text"] and "appointment" not in prompt["text"]
