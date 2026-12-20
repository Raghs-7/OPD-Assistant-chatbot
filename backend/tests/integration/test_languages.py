"""Exercise language choice, per-turn detection and cross-language visit continuity."""

import secrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app

API = "/api/v1"


@pytest.fixture
def client():
    with TestClient(create_app(Settings(provider="rules"))) as kiosk:
        yield kiosk


def start(client, **preferences):
    result = client.post(f"{API}/sessions", json={"consent": True, **preferences})
    assert result.status_code == 201
    session = result.json()
    assert session["prompt"]["language"] == preferences.get("language", "en")
    assert session["prompt"]["field"] == "symptoms"
    if preferences.get("language") == "hi":
        assert "तकलीफ़" in session["prompt"]["text"]
    return {"Authorization": "Bearer " + session["token"]}


def turn(client, patient, text):
    result = client.post(
        f"{API}/turns", headers=patient, json={"text": text, "turn_id": str(uuid4())}
    )
    assert result.status_code == 200
    return result.json()


def switch(client, patient, language):
    result = client.post(f"{API}/language", headers=patient, json={"language": language})
    assert result.status_code == 200
    assert result.json()["language"] == language
    return result.json()


def test_hindi_headache_then_english_duration_keeps_the_same_symptom(client):
    patient = start(client)
    duration = turn(client, patient, "मुझे सिर दर्द हो रहा है।")
    assert duration["language"] == "hi" and duration["field"] == "duration"
    assert "सिर दर्द" in duration["text"] and "कब" in duration["text"]
    severity = turn(client, patient, "It's been three days now.")
    assert severity["language"] == "en" and severity["field"] == "severity"
    assert "headache" in severity["text"] and "1 to 10" in severity["text"]
    assert severity["choices"] == [str(n) for n in range(1, 11)]
    assert turn(client, patient, "7")["field"] == "frequency"


def test_switch_is_per_visit_and_never_consumes_an_answer(client):
    first = start(client, language="hi")
    second = start(client, language="en")
    turn(client, first, "मुझे चक्कर आ रहे हैं।")
    english = switch(client, first, "en")
    assert english["field"] == "duration" and "dizziness" in english["text"]
    hindi = switch(client, first, "hi")
    assert hindi["field"] == "duration" and "चक्कर" in hindi["text"]
    assert turn(client, first, "तीन दिन से")["field"] == "severity"
    # Digits alone provide no reliable language signal.
    frequency = turn(client, first, "7")
    assert frequency["language"] == "hi" and frequency["field"] == "frequency"
    assert frequency["choices"] == ["बहुत कम", "कभी-कभी", "अक्सर", "हर समय"]
    assert switch(client, first, "en")["choices"] == [
        "Rarely",
        "Occasionally",
        "Frequently",
        "All the time",
    ]
    assert turn(client, first, "Occasionally")["field"] == "notes"
    assert turn(client, second, "I have a headache")["field"] == "duration"


def test_two_symptoms_keep_separate_questions_and_units_across_languages(client):
    patient = start(client, language="hi")
    first = turn(client, patient, "मुझे ३ दिन से चक्कर आ रहे हैं और धुंधला दिखता है।")
    assert first["field"] == "severity" and "चक्कर" in first["text"]
    assert turn(client, patient, "७/१०")["field"] == "frequency"
    assert turn(client, patient, "हफ़्ते में ३ बार")["field"] == "notes"
    second = turn(client, patient, "नहीं")
    assert second["field"] == "duration" and "धुंधला" in second["text"]
    followup = turn(client, patient, "Since yesterday")
    assert followup["field"] == "severity" and "blurred vision" in followup["text"]


def test_model_suggestions_are_translated_without_implicit_confirmation():
    class Suggestions:
        async def suggest(self, text):
            return ["dizziness", "headache"]

    with TestClient(create_app(extractor=Suggestions())) as client:
        patient = start(client)
        result = turn(client, patient, "The ground is moving beneath me")
        assert "dizziness" in result["choices"]
        translated = switch(client, patient, "hi")
        assert translated["field"] == "symptoms"
        assert translated["choices"] == ["चक्कर", "सिर दर्द", "फिर कोशिश करें"]
        accepted = turn(client, patient, "चक्कर")
        assert accepted["field"] == "duration" and "चक्कर" in accepted["text"]


def test_language_selection_requires_a_live_visit_and_supported_locale(client):
    route = f"{API}/language"
    assert client.post(route, json={"language": "hi"}).status_code == 401
    assert (
        client.post(f"{API}/sessions", json={"consent": True, "language": "xx"}).status_code == 422
    )
    patient = start(client)
    assert client.post(route, headers=patient, json={"language": "xx"}).status_code == 422
    assert client.delete(f"{API}/consent", headers=patient).status_code == 204
    assert client.post(route, headers=patient, json={"language": "hi"}).status_code == 401


@pytest.mark.parametrize(
    ("message", "reported"),
    [
        ("मुझे सिर दर्द नहीं है, लेकिन चक्कर आ रहे हैं।", "चक्कर"),
        ("मुझे दौरा नहीं हुआ है, लेकिन सिर दर्द है।", "सिर दर्द"),
        ("मुझे दौरा नहीं पड़ा, लेकिन सिर दर्द है।", "सिर दर्द"),
        ("मुझे चक्कर नहीं आ रहे हैं, लेकिन सिर दर्द है।", "सिर दर्द"),
        ("मेरा चेहरा टेढ़ा नहीं है, लेकिन मुझे चक्कर आते हैं।", "चक्कर"),
    ],
)
def test_negated_symptoms_do_not_prompt_or_trigger_emergency(client, message, reported):
    patient = start(client)
    prompt = turn(client, patient, message)
    assert prompt["field"] == "duration" and reported in prompt["text"]
    assert prompt["language"] == "hi" and not prompt["urgent"]


@pytest.mark.parametrize(
    "message",
    [
        "मुझे अचानक सिर में बहुत तेज़ दर्द हो रहा है।",
        "मुझे जिंदगी का सबसे बुरा सिर दर्द है।",
        "मेरी ज़ुबान लड़खड़ा रही है।",
        "मुझे दौरा पड़ा है।",
        "मेरा चेहरा टेढ़ा हो गया है।",
        "मेरा बायाँ हाथ अचानक कमज़ोर हो गया है।",
        "मैं बेहोश हो गया था।",
    ],
)
def test_hindi_red_flags_interrupt_even_an_english_session(client, message):
    prompt = turn(client, start(client), message)
    assert prompt["urgent"] and prompt["complete"] and not prompt["choices"]
    assert prompt["language"] == "hi" and "आपातकालीन" in prompt["text"]


def test_hindi_followup_escalates_an_active_english_symptom(client):
    patient = start(client)
    assert turn(client, patient, "I have a headache")["field"] == "duration"
    prompt = turn(client, patient, "अचानक शुरू हुआ।")
    assert prompt["language"] == "hi" and prompt["urgent"] and prompt["complete"]


def test_hindi_review_correction_and_confirmation_preserve_original_patient_details():
    password = secrets.token_urlsafe(24)
    app = create_app(Settings(provider="rules", doctor_password=SecretStr(password)))
    with TestClient(app) as client:
        login = client.post(f"{API}/auth/login", json={"username": "doctor", "password": password})
        doctor = {"Authorization": "Bearer " + login.json()["access_token"]}
        patient = start(client, language="hi")
        for answer, field in (
            ("मुझे सिर दर्द हो रहा है।", "duration"),
            ("तीन दिन से", "severity"),
            ("११", "severity"),
            ("७", "frequency"),
            ("अक्सर", "notes"),
            ("शाम को बढ़ता है", "other_symptoms"),
            ("नहीं", "name"),
            ("रवि कुमार", "age"),
            ("३५", "gender"),
            ("पुरुष", "history"),
            ("कोई नहीं", "medications"),
            ("कोई नहीं", "lifestyle"),
            ("छोड़ें", "review"),
        ):
            prompt = turn(client, patient, answer)
            assert prompt["language"] == "hi" and prompt["field"] == field
        assert all(word in prompt["text"] for word in ("सिर दर्द", "अक्सर", "रवि कुमार", "शाम को"))
        assert "बदलें" in prompt["choices"] and "पुष्टि करें" in prompt["choices"]
        assert "सिर दर्द" in turn(client, patient, "बदलें")["choices"]
        assert "तीव्रता" in turn(client, patient, "सिर दर्द")["choices"]
        assert turn(client, patient, "तीव्रता")["field"] == "severity"
        assert turn(client, patient, "८")["field"] == "review"
        assert client.get(f"{API}/reports", headers=doctor).json() == []
        finished = turn(client, patient, "पुष्टि करें")
        assert finished["language"] == "hi" and finished["complete"] and not finished["urgent"]

        (summary,) = client.get(f"{API}/reports", headers=doctor).json()
        report = client.get(f"{API}/reports/{summary['id']}", headers=doctor).json()
        assert report["name"] == "रवि कुमार" and report["age"] == 35
        (headache,) = report["symptoms"]
        assert headache["name"] == "headache" and headache["duration"] == "3 days"
        assert headache["severity"] == 8 and headache["frequency"] == "Frequently"
        assert headache["notes"] == "शाम को बढ़ता है"
