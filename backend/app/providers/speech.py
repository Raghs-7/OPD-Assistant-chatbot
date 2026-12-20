"""The speech worker sees one audio clip or prompt, never a bearer, name or history."""

import asyncio
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field


class Recognition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(max_length=1000)
    language: str = Field(min_length=2, max_length=10)
    confidence: float = Field(ge=0, le=1)
    repeat: bool


class Speech(Protocol):
    async def transcribe(self, audio: bytes, language: str) -> Recognition: ...
    async def synthesize(self, text: str, language: str) -> bytes: ...


class SpeechUnavailable(Exception):
    """This turn can still be completed with text."""


class LocalSpeech:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.slots = asyncio.Semaphore(3)

    async def transcribe(self, audio: bytes, language: str) -> Recognition:
        try:
            async with asyncio.timeout(22), self.slots:
                response = await self.client.post(
                    "/transcribe",
                    params={"language": language},
                    headers={"Content-Type": "audio/wav"},
                    content=audio,
                )
                response.raise_for_status()
                return Recognition.model_validate_json(response.content)
        except (TimeoutError, ValueError, httpx.HTTPError):
            raise SpeechUnavailable from None

    async def synthesize(self, text: str, language: str) -> bytes:
        try:
            async with asyncio.timeout(12), self.slots:
                response = await self.client.post(
                    "/synthesize", json={"text": text, "language": language}
                )
                response.raise_for_status()
                if not response.content.startswith(b"RIFF") or response.content[8:12] != b"WAVE":
                    raise SpeechUnavailable
                return response.content
        except (TimeoutError, httpx.HTTPError):
            raise SpeechUnavailable from None
