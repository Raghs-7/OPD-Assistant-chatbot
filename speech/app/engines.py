"""Replaceable offline engines. Raw audio and text stay in memory."""

import re
import struct
import subprocess
from math import exp
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from pydantic import BaseModel, Field

from app.model import HASHES, verified

type Language = Literal["en", "hi"]
RATE = 16_000
MAX_BYTES = 44 + RATE * 2 * 30


class Transcript(BaseModel):
    text: str = Field(default="", max_length=1000)
    language: Language
    confidence: float = Field(default=0, ge=0, le=1)
    repeat: bool = True


class Recognizer(Protocol):
    def available(self) -> bool: ...
    def transcribe(self, samples: np.ndarray, language: Language) -> Transcript: ...


class Synthesizer(Protocol):
    def synthesize(self, text: str, language: Language) -> bytes: ...


def decode(raw: bytes) -> np.ndarray:
    """Accept the kiosk's exact 44-byte PCM WAV header, without metadata or codecs."""
    size = len(raw) - 44
    if size < 2 or size % 2 or len(raw) > MAX_BYTES:
        raise ValueError
    expected = struct.pack(
        "<4sI8sIHHIIHH4sI",
        b"RIFF",
        len(raw) - 8,
        b"WAVEfmt ",
        16,
        1,
        1,
        RATE,
        RATE * 2,
        2,
        16,
        b"data",
        size,
    )
    if raw[:44] != expected:
        raise ValueError
    return np.frombuffer(raw, dtype="<i2", offset=44).astype(np.float32) / 32768


class LocalWhisper:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.model = None

    def available(self) -> bool:
        return self.model is not None or all((self.directory / name).is_file() for name in HASHES)

    def _load(self) -> None:
        if not all(verified(self.directory / name, digest) for name, digest in HASHES.items()):
            raise RuntimeError("Local speech model unavailable")
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            str(self.directory.resolve()),
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            local_files_only=True,
        )

    def transcribe(self, samples: np.ndarray, language: Language) -> Transcript:
        if self.model is None:
            self._load()
        if samples.size < RATE // 5 or np.max(np.abs(samples)) < 0.005:
            return Transcript(language=language)

        options = dict(
            beam_size=5, temperature=0.0, condition_on_previous_text=False, vad_filter=True
        )
        segments, info = self.model.transcribe(samples, **options)
        detected = info.language
        if detected not in {"hi", "en"}:
            return Transcript(language=language)
        # A short answer may not carry enough information to override the selected language.
        if samples.size < 3 * RATE and detected != language and info.language_probability < 0.65:
            segments, info = self.model.transcribe(samples, language=language, **options)
            detected = language
        parts = list(segments)
        if not parts:
            return Transcript(language=language)
        text = " ".join(part.text.strip() for part in parts).strip()
        # Conservative heuristic, not a calibrated probability. Every turn needs confirmation.
        score = min(
            info.language_probability,
            *(min(exp(part.avg_logprob), 1 - part.no_speech_prob) for part in parts),
        )
        script = r"[\u0900-\u097F0-9]" if detected == "hi" else "[a-zA-Z0-9]"
        if score < 0.5 or not re.search(script, text) or len(text) > 1000:
            return Transcript(language=language)
        return Transcript(text=text, language=detected, confidence=score, repeat=False)


class ESpeak:
    voices = {"hi": "hi", "en": "en-us"}

    def synthesize(self, text: str, language: Language) -> bytes:
        result = subprocess.run(
            ["espeak-ng", "-v", self.voices[language], "-s", "145", "--stdout", "--stdin"],
            input=text.encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=12,
        )
        audio = bytearray(result.stdout)
        if len(audio) <= 44 or audio[:4] != b"RIFF" or audio[36:40] != b"data":
            raise RuntimeError("Invalid speech output")
        # A streaming eSpeak process cannot seek back to fill the WAV sizes.
        struct.pack_into("<I", audio, 4, len(audio) - 8)
        struct.pack_into("<I", audio, 40, len(audio) - 44)
        return bytes(audio)
