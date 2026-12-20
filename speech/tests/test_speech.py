import io
import struct
import subprocess
import wave
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient

import download
from app.engines import RATE, LocalWhisper, decode
from app.main import create_app


def wav(samples=RATE, *, channels=1, rate=RATE, value=4096):
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes(struct.pack("<h", value) * samples * channels)
    return output.getvalue()


def send(client, data, language="en", mime="audio/wav"):
    return client.post(
        "/transcribe", params={"language": language}, content=data, headers={"Content-Type": mime}
    )


def prediction(text="I feel dizzy", language="en", probability=0.95, logprob=-0.2, silence=0.02):
    info = SimpleNamespace(language=language, language_probability=probability)
    part = SimpleNamespace(text=text, no_speech_prob=silence, avg_logprob=logprob)
    return iter([part]), info


@pytest.fixture
def service(tmp_path):
    engine = LocalWhisper(tmp_path)
    engine.model = Mock()
    with TestClient(create_app(asr=engine)) as client:
        yield client, engine.model


def test_canonical_pcm_only_and_hard_limit(service):
    client, model = service
    assert send(client, wav(), mime="audio/mpeg").status_code == 415
    assert send(client, wav(), language="xx").status_code == 422
    raw = wav()
    for bad in (
        b"",
        b"not a wav",
        raw[:-1],
        raw[:-2],
        raw + b"extra",
        raw.replace(b"data", b"LIST", 1),
        wav(rate=8000),
        wav(channels=2),
        wav(samples=0),
    ):
        assert send(client, bad).status_code == 422
    assert send(client, wav(30 * RATE + 1)).status_code == 413
    model.transcribe.assert_not_called()
    model.transcribe.return_value = prediction()
    assert send(client, wav(30 * RATE)).status_code == 200
    samples = model.transcribe.call_args.args[0]
    assert samples.shape == (30 * RATE,) and samples.dtype == np.float32
    assert np.all(samples == 0.125)
    assert decode(wav(samples=1, value=-32768))[0] == -1


def test_language_detection_can_override_hint_and_short_unclear_turn_uses_it(service):
    client, model = service
    model.transcribe.return_value = prediction()
    response = send(client, wav(), "hi")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["language"] == "en" and result["text"] == "I feel dizzy"
    assert not result["repeat"] and 0.5 < result["confidence"] <= 1.0

    model.transcribe.side_effect = [prediction(probability=0.43), prediction("सात", "hi", 1)]
    result = send(client, wav(), "hi").json()
    assert model.transcribe.call_args.kwargs["language"] == "hi"
    assert result["text"] == "सात" and result["language"] == "hi"


def test_no_transcript_for_silence_low_confidence_or_unsupported_language(service):
    client, model = service
    expected = {"text": "", "language": "en", "confidence": 0, "repeat": True}
    assert send(client, wav(value=0)).json() == expected
    assert send(client, wav(samples=100)).json() == expected
    model.transcribe.assert_not_called()
    for reply in [
        prediction(language="th"),
        prediction(silence=0.9),
        prediction(logprob=-1.8),
        prediction(probability=0.1),
        prediction(text=" "),
        prediction(text="x" * 1001),
        (iter([]), SimpleNamespace(language="en")),
    ]:
        model.transcribe.return_value = reply
        assert send(client, wav()).json() == expected


def test_missing_model_preserves_health_and_synthesis(tmp_path):
    speaker = Mock()
    speaker.synthesize.return_value = wav()
    with TestClient(create_app(asr=LocalWhisper(tmp_path), tts=speaker)) as client:
        assert client.get("/health").json() == {"status": "ok", "asr": "missing"}
        assert send(client, wav()).status_code == 503
        message = {"text": "कब से?", "language": "hi"}
        result = client.post("/synthesize", json=message)
        assert result.headers["content-type"] == "audio/wav"
        assert result.headers["cache-control"] == "no-store"
        speaker.synthesize.assert_called_once_with("कब से?", "hi")
        assert result.content == wav()


def test_espeak_uses_stdin_fixes_stream_lengths_and_limits_input(service, monkeypatch):
    client, _ = service
    raw = wav(rate=22050)
    streaming = raw[:4] + bytes(4) + raw[8:40] + bytes(4) + raw[44:]
    run = Mock(return_value=SimpleNamespace(stdout=streaming))
    monkeypatch.setattr("app.engines.subprocess.run", run)
    for voice, language, message in (("hi", "hi", "आपका नाम?"), ("en-us", "en", "--help")):
        result = client.post("/synthesize", json={"text": message, "language": language})
        assert result.content == raw
        args = run.call_args.args[0]
        assert args[0] == "espeak-ng" and args[args.index("-v") + 1] == voice
        assert "--stdin" in args and message not in args
        assert run.call_args.kwargs["input"] == message.encode()
    run.reset_mock()
    for lang, text in (("hi", "  "), ("en", "x" * 8001), ("xx", "private")):
        result = client.post("/synthesize", json={"text": text, "language": lang})
        assert result.status_code == 422 and "private" not in result.text
    run.assert_not_called()
    run.side_effect = subprocess.TimeoutExpired("espeak-ng", 12)
    assert client.post("/synthesize", json={"text": "Hello", "language": "en"}).status_code == 503


def test_model_download_verifies_every_file_before_atomic_replace(tmp_path, monkeypatch):
    target = tmp_path / "model.bin"
    target.write_bytes(b"old")
    monkeypatch.setattr(download, "HASHES", {"model.bin": sha256(b"new").hexdigest()})
    fetch = Mock(side_effect=[io.BytesIO(b"corrupt"), io.BytesIO(b"new")])
    monkeypatch.setattr(download, "urlopen", fetch)
    with pytest.raises(ValueError, match="checksum"):
        download.provision(tmp_path)
    assert target.read_bytes() == b"old" and list(tmp_path.iterdir()) == [target]
    download.provision(tmp_path)
    download.provision(tmp_path)
    assert target.read_bytes() == b"new" and fetch.call_count == 2
