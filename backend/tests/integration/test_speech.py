"""Speech remains optional and cannot save answers without a confirmed text turn."""

import io
import wave
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.speech import LocalSpeech, Recognition, SpeechUnavailable

API = "/api/v1"
ASR, TTS = f"{API}/speech/transcribe", f"{API}/speech/synthesize"
MEERA = "I have been feeling dizzy for a few days, and my vision is blurry."


def mono(length=16000):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        audio.writeframes(b"\x00\x00" * length)
    return output.getvalue()


class Voice:
    def __init__(self):
        self.calls = []
        self.result = Recognition(text=MEERA, language="en", confidence=0.9, repeat=False)

    async def transcribe(self, audio, language):
        self.calls.append((len(audio), language))
        return self.result

    async def synthesize(self, text, language):
        self.calls.append((text, language))
        return mono()


@pytest.fixture
def visit():
    with TestClient(create_app(Settings(provider="rules"))) as client:
        engine = Voice()
        client.app.state.speech = engine
        token = client.post(f"{API}/sessions", json={"consent": True}).json()["token"]
        client.headers.update({"Authorization": "Bearer " + token})
        yield client, engine


def upload(client, data=None):
    return client.post(ASR, content=data or mono(), headers={"Content-Type": "audio/wav"})


def say(client, text):
    answer = client.post(f"{API}/turns", json={"text": text, "turn_id": str(uuid4())})
    assert answer.status_code == 200
    return answer.json()


def test_meera_audio_draft_then_send_and_speak_current_question(visit):
    client, engine = visit
    draft = upload(client).json()
    assert draft["text"] == MEERA and not draft["repeat"] and not draft["urgent_message"]
    played = client.post(TTS)
    assert played.headers["content-type"] == "audio/wav" and played.content == mono()
    assert played.headers["cache-control"] == "no-store"
    assert "in your own words" in engine.calls[-1][0]
    prompt = say(client, draft["text"])
    assert prompt["field"] == "severity" and "dizziness" in prompt["text"]
    assert client.post(TTS).status_code == 200
    assert engine.calls[-1] == (prompt["text"], "en")
    for text in ("6", "Rarely"):
        prompt = say(client, text)
    assert "blurred vision" in prompt["text"]
    client.post(f"{API}/language", json={"language": "hi"})
    client.post(TTS)
    assert "कब" in engine.calls[-1][0] and engine.calls[-1][1] == "hi"


@pytest.mark.parametrize(
    "change", [{"confidence": 0.1}, {"repeat": True}, {"text": ""}, {"language": "de"}]
)
def test_uncertain_draft_does_not_advance(visit, change):
    client, engine = visit
    say(client, "headache")
    engine.result = engine.result.model_copy(update=change)
    draft = upload(client).json()
    assert draft["repeat"] and not draft["text"]
    assert say(client, "3 days")["field"] == "severity"


def test_warning_precedes_review_of_even_a_low_confidence_recording(visit):
    client, engine = visit
    engine.result = engine.result.model_copy(
        update={"text": "My face is drooping", "confidence": 0.4}
    )
    assert "emergency" in upload(client).json()["urgent_message"]
    assert say(client, "My face is drooping")["urgent"]
    assert upload(client).status_code == 409
    assert client.post(TTS).status_code == 200 and "emergency" in engine.calls[-1][0]


def test_review_does_not_read_private_fields_aloud(visit):
    client, engine = visit
    for text in [
        "headache",
        "today",
        "2",
        "Rarely",
        "No",
        "No",
        "None",
        "None",
        "Skip",
        "Skip",
        "No",
        "Meera",
        "35",
        "Female",
    ]:
        prompt = say(client, text)
    assert "Meera" in prompt["text"]
    client.post(TTS)
    assert engine.calls == [("Please check your answers before finishing.", "en")]


def test_audio_size_type_and_consent(visit):
    client, engine = visit
    assert upload(client, b"RIFF").status_code == 422
    assert upload(client, mono(480001)).status_code == 413
    assert client.post(ASR, content=mono()).status_code == 415
    assert client.delete(f"{API}/consent").status_code == 204
    assert upload(client).status_code == 401
    assert client.post(TTS).status_code == 401 and not engine.calls


async def test_network_error_and_malformed_service_response_are_recoverable():
    async def broken(request):
        if request.url.path == "/synthesize":
            raise httpx.ConnectError("Speech service unavailable")
        return httpx.Response(200, json={"text": "untrusted"})

    async with httpx.AsyncClient(
        base_url="http://speech", transport=httpx.MockTransport(broken)
    ) as client:
        provider = LocalSpeech(client)
        with pytest.raises(SpeechUnavailable):
            await provider.transcribe(mono(), "en")
        with pytest.raises(SpeechUnavailable):
            await provider.synthesize("test", "hi")
