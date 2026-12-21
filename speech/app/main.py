"""Internal speech worker. Only the authenticated application API should reach it."""

import subprocess
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.engines import (
    MAX_BYTES,
    ESpeak,
    Language,
    LocalWhisper,
    Recognizer,
    Synthesizer,
    Transcript,
    decode,
)
from app.hindi import HindiFallback
from app.model import HINDI_DIR, MODEL_DIR


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=8000)
    language: Language


def create_app(asr: Recognizer | None = None, tts: Synthesizer | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    recognizer = asr or HindiFallback(LocalWhisper(MODEL_DIR), HINDI_DIR)
    speaker = tts or ESpeak()
    inference = BoundedSemaphore(1)
    synthesis = BoundedSemaphore(2)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid speech request."}, status_code=422)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "asr": "available" if recognizer.available() else "missing"}

    def recognize(raw: bytes, language: Language) -> Transcript:
        try:
            samples = decode(raw)
        except ValueError:
            raise HTTPException(422, "Expected mono 16 kHz PCM16 WAV.") from None
        if not inference.acquire(blocking=False):
            raise HTTPException(503, "Transcription busy.")
        try:
            return recognizer.transcribe(samples, language)
        except (RuntimeError, OSError, ValueError, ImportError):
            raise HTTPException(503, "Transcription unavailable.") from None
        finally:
            inference.release()

    @app.post("/transcribe")
    async def transcribe(request: Request, language: Language, response: Response) -> Transcript:
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "audio/wav":
            raise HTTPException(415, "Expected audio/wav.")
        audio = bytearray()
        async for chunk in request.stream():
            if len(audio) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Recording exceeds 30 seconds.")
            audio.extend(chunk)
        response.headers["Cache-Control"] = "no-store"
        return await run_in_threadpool(recognize, bytes(audio), language)

    @app.post("/synthesize")
    def synthesize(message: Message) -> Response:
        if not synthesis.acquire(blocking=False):
            raise HTTPException(503, "Speech synthesis busy.")
        try:
            wav = speaker.synthesize(message.text, message.language)
        except (subprocess.SubprocessError, RuntimeError, OSError, ValueError):
            raise HTTPException(503, "Speech synthesis unavailable.") from None
        finally:
            synthesis.release()
        return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    return app


app = create_app()
