"""Visit-scoped voice controls. A transcript is a draft until the patient sends it."""

import struct
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.routes import Store, Token
from app.providers.speech import Recognition, Speech
from app.services.conversation import opening
from app.services.languages import LANGUAGES, detect, localize, warning_for

router = APIRouter(prefix="/api/v1/speech")
MAX_PCM = 30 * 16000 * 2
HEADER = struct.Struct("<4sI4s4sIHHIIHH4sI")


class Draft(Recognition):
    urgent_message: str | None


def provider(request: Request) -> Speech:
    return cast(Speech, request.app.state.speech)


type Voice = Annotated[Speech, Depends(provider)]


async def recording(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0] != "audio/wav":
        raise HTTPException(415, "Expected a WAV recording.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > HEADER.size + MAX_PCM:
            raise HTTPException(413, "The recording exceeds 30 seconds.")
        data.extend(chunk)
    size = len(data) - HEADER.size
    if (
        size <= 0
        or size % 2
        or HEADER.unpack_from(data)
        != (b"RIFF", len(data) - 8, b"WAVE", b"fmt ", 16, 1, 1, 16000, 32000, 2, 16, b"data", size)
    ):
        raise HTTPException(422, "Record mono 16-bit PCM at 16 kHz.")
    return bytes(data)


@router.post("/transcribe")
async def transcribe(request: Request, store: Store, token: Token, voice: Voice) -> Draft:
    visit = store.get(token)
    at_prompt = visit.last
    if at_prompt and at_prompt.complete:
        raise HTTPException(409, "Screening has ended.")
    audio = await recording(request)
    store.get(token)
    recognized = await voice.transcribe(audio, visit.language)
    store.get(token)
    if visit.last is not at_prompt:
        raise HTTPException(409, "The question changed. Please record again.")
    text = recognized.text.strip()
    language = detect(text, visit.language)
    urgent = warning_for(text, language, visit.intake) if text else None
    repeat = (
        recognized.repeat
        or recognized.confidence < 0.55
        or recognized.language not in LANGUAGES
        or not text
    )
    return Draft(
        text="" if repeat else text,
        language=visit.language if repeat else language,
        confidence=recognized.confidence,
        repeat=repeat,
        urgent_message=urgent,
    )


@router.post("/synthesize", response_class=Response)
async def synthesize(store: Store, token: Token, voice: Voice) -> Response:
    visit = store.get(token)
    at_prompt = visit.last
    prompt = at_prompt or localize(opening(), visit.intake, visit.language)
    # Only speak the question at review. A public kiosk must not announce the answers.
    text = prompt.text.split("\n", 1)[0] if prompt.field == "review" else prompt.text
    audio = await voice.synthesize(text, visit.language)
    store.get(token)
    if visit.last is not at_prompt:
        raise HTTPException(409, "Question changed.")
    return Response(audio, media_type="audio/wav")
