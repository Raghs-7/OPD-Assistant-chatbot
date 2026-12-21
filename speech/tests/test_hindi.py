import io
import json
import sys
import wave
from hashlib import sha256
from unittest.mock import Mock
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient

import download
from app import hindi, model
from app.engines import RATE, Transcript
from app.hindi import HindiFallback
from app.main import create_app

VOICE = np.full(RATE, 0.125, dtype=np.float32)


def result(text, confidences):
    return json.dumps(
        {
            "text": text,
            "result": [
                {"word": word, "conf": confidence}
                for word, confidence in zip(text.split(), confidences, strict=True)
            ],
        }
    )


@pytest.fixture
def fallback(tmp_path, monkeypatch):
    primary = Mock()
    primary.transcribe.return_value = Transcript(language="hi")
    engine = HindiFallback(primary, tmp_path)
    monkeypatch.setattr(hindi, "hindi_verified", lambda path: True)
    vosk = Mock()
    monkeypatch.setitem(sys.modules, "vosk", vosk)
    return engine, vosk


def test_hindi_only_for_selected_language_and_rejected_result(fallback):
    engine, vosk = fallback
    assert engine.transcribe(VOICE, "en").repeat
    for sample in (np.zeros(RATE), VOICE[:500], np.ones(31 * RATE)):
        assert engine.transcribe(sample, "hi").repeat
    for lang, text in [("en", "Three days"), ("hi", "सात")]:
        prediction = Transcript(language=lang, text=text, confidence=0.94, repeat=False)
        engine.primary.transcribe.return_value = prediction
        assert engine.transcribe(VOICE, "hi") == prediction
    vosk.Model.assert_not_called()


def test_high_confidence_draft_and_reuse_model_only(fallback):
    engine, vosk = fallback
    recognizer = vosk.KaldiRecognizer.return_value
    recognizer.FinalResult.side_effect = [
        result("सिर दर्द", [0.96, 0.94]),
        result("३ दिन से", [0.99, 1.0, 1.0]),
    ]
    first = engine.transcribe(VOICE, "hi")
    assert first.text == "सिर दर्द" and first.confidence == 0.94 and not first.repeat
    second = engine.transcribe(VOICE, "hi")
    assert second.text == "३ दिन से" and second.language == "hi"
    vosk.SetLogLevel.assert_called_once_with(-1)
    vosk.Model.assert_called_once_with(model_path=str(engine.directory.resolve()))
    assert vosk.KaldiRecognizer.call_count == 2
    assert len(recognizer.AcceptWaveform.call_args.args[0]) == RATE * 2


def test_optional_directory_missing_keeps_whisper_only(tmp_path):
    primary = Mock()
    primary.transcribe.return_value = Transcript(language="hi")
    engine = HindiFallback(primary, tmp_path / "absent")
    assert engine.transcribe(VOICE, "hi") == Transcript(language="hi")
    assert engine.model is None


def test_worker_retries_unreliable_whisper_draft_in_hindi_mode(fallback):
    engine, vosk = fallback
    engine.primary.transcribe.return_value = Transcript(
        text="अनिश्चित", language="hi", repeat=False, confidence=0.52
    )
    recognizer = vosk.KaldiRecognizer.return_value
    recognizer.FinalResult.return_value = result("तीन दिन से", [1.0, 0.91, 1.0])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "PCM"))
        stream.writeframes((VOICE * 32768).astype("<i2").tobytes())
    with TestClient(create_app(asr=engine)) as client:
        response = client.post(
            "/transcribe?language=hi",
            content=buf.getvalue(),
            headers={"Content-Type": "audio/wav"},
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json() == {
            "text": "तीन दिन से",
            "language": "hi",
            "repeat": False,
            "confidence": 0.91,
        }


@pytest.mark.parametrize(
    "rejected",
    [
        result("साथ", [0.645]),
        result("मुझे माइग्रेन है", [1, 0.6, 1]),
        result("I am dizzy", [1, 1, 1]),
        result("क" * 1001, [1]),
        json.dumps({"text": "दौरा", "result": [{"word": "दर्द", "conf": 1}]}),
        "{}",
        "not JSON",
    ],
)
def test_single_uncertain_or_inconsistent_word_cannot_become_a_draft(fallback, rejected):
    engine, vosk = fallback
    vosk.KaldiRecognizer.return_value.FinalResult.return_value = rejected
    assert engine.transcribe(VOICE, "hi") == Transcript(language="hi")


def test_decoder_failure_and_missing_model_return_repeat_without_logging(
    fallback, monkeypatch, capfd
):
    engine, vosk = fallback
    monkeypatch.setattr(hindi, "hindi_verified", lambda path: False)
    assert engine.transcribe(VOICE, "hi").repeat
    vosk.Model.assert_not_called()
    monkeypatch.setattr(hindi, "hindi_verified", lambda path: True)
    vosk.Model.side_effect = Exception("private decoder details")
    assert engine.transcribe(VOICE, "hi").repeat
    assert "private" not in "".join(capfd.readouterr())


def test_zip_pinned_manifest_only_and_tamper_detection(tmp_path, monkeypatch):
    zipped = io.BytesIO()
    with ZipFile(zipped, "w") as files:
        files.writestr(f"{model.HINDI_NAME}/am/test.mdl", b"demo")
        files.writestr("../unexpected", b"ignored")
    archive = zipped.getvalue()
    monkeypatch.setattr(download, "HINDI_SHA256", sha256(archive).hexdigest())
    manifest = {"am/test.mdl": sha256(b"demo").hexdigest()}
    monkeypatch.setattr(download, "HINDI_FILES", manifest)
    monkeypatch.setattr(model, "HINDI_FILES", manifest)
    fetch = Mock(side_effect=[io.BytesIO(b"invalid"), io.BytesIO(archive)])
    monkeypatch.setattr(download, "urlopen", fetch)
    target = tmp_path / "hi"
    with pytest.raises(ValueError, match="checksum"):
        download.provision_hindi(target)
    assert not target.exists()
    download.provision_hindi(target)
    assert model.hindi_verified(target)
    assert not (tmp_path / "unexpected").exists()
    download.provision_hindi(target)
    assert fetch.call_count == 2
    (target / "am" / "test.mdl").write_bytes(b"changed")
    assert not model.hindi_verified(target)
    with pytest.raises(ValueError, match="Inspect"):
        download.provision_hindi(target)
