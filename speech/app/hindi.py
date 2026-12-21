"""Optional second pass for a Hindi visit. Never supply symptom vocabulary to the decoder."""

import json
import re
from pathlib import Path

import numpy as np

from app.engines import RATE, Language, Recognizer, Transcript
from app.model import hindi_verified


def _draft(raw: str) -> Transcript:
    payload = json.loads(raw)
    words = payload.get("result", [])
    text = payload.get("text", "")
    rejected = Transcript(language="hi")
    if not words or not text or len(text) > 1000:
        return rejected
    if not re.fullmatch(r"[\u0900-\u097f0-9 ]+", text):
        return rejected
    if text.split() != [word["word"] for word in words]:
        return rejected
    # A confident sentence average could otherwise mask a single unreliable word.
    scores = [word["conf"] for word in words]
    if not all(0.9 <= score <= 1.0 for score in scores):
        return rejected
    return Transcript(text=text, language="hi", confidence=min(scores), repeat=False)


class HindiFallback:
    """Called inside the worker's existing single-inference semaphore."""

    def __init__(self, primary: Recognizer, directory: Path) -> None:
        self.primary = primary
        self.directory = directory
        self.model = None

    def available(self) -> bool:
        return self.primary.available()

    def _recognize(self, samples: np.ndarray) -> Transcript:
        from vosk import KaldiRecognizer, Model, SetLogLevel

        if self.model is None:
            if not hindi_verified(self.directory):
                return Transcript(language="hi")
            SetLogLevel(-1)
            # An explicit local path bypasses Vosk's model discovery and download logic.
            self.model = Model(model_path=str(self.directory.resolve()))
        recognizer = KaldiRecognizer(self.model, RATE)
        recognizer.SetWords(True)
        pcm = (samples * 32768).clip(-32768, 32767).astype("<i2").tobytes()
        recognizer.AcceptWaveform(pcm)
        return _draft(recognizer.FinalResult())

    def transcribe(self, samples: np.ndarray, language: Language) -> Transcript:
        result = self.primary.transcribe(samples, language)
        if language != "hi" or not self.directory.is_dir():
            return result
        if not result.repeat and result.confidence >= 0.55:
            if result.language == "en" or re.fullmatch(
                r"[\u0900-\u097f0-9\s.,!?/()\-]+", result.text
            ):
                return result
        rejected = Transcript(language="hi")
        if not RATE // 5 <= samples.size <= 30 * RATE or np.max(np.abs(samples)) < 0.005:
            return rejected
        try:
            return self._recognize(samples)
        except Exception:
            # The Vosk binding raises untyped exceptions. Never log audio or decoder output.
            return rejected
