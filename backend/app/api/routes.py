import asyncio
from typing import Annotated, cast
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.schemas import Consent, Feedback, Language, Response, SessionCreated, SocketAuth, Turn
from app.services.sessions import SessionError, Sessions

router = APIRouter(prefix="/api/v1")


def sessions(request: Request) -> Sessions:
    return cast(Sessions, request.app.state.sessions)


def bearer(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> str:
    if credentials is None:
        raise SessionError(401, "Screening session required.")
    return credentials.credentials


type Store = Annotated[Sessions, Depends(sessions)]
type Token = Annotated[str, Depends(bearer)]


@router.post("/sessions", status_code=201)
async def start(body: Consent, store: Store) -> SessionCreated:
    return await store.start(body.consent, body.language, body.hosted_consent, body.interview)


@router.post("/language")
async def language(body: Language, store: Store, token: Token) -> Response:
    return await store.language(token, body.language)


@router.delete("/sessions", status_code=204)
async def end(store: Store, token: Token) -> None:
    await store.end(token)


@router.delete("/consent", status_code=204)
async def withdraw(store: Store, token: Token) -> None:
    await store.end(token, withdraw=True)


@router.post("/turns")
async def turn(body: Turn, store: Store, token: Token) -> Response:
    return await store.turn(token, body)


@router.post("/feedback", status_code=204)
async def feedback(body: Feedback, store: Store, token: Token) -> None:
    await store.feedback(token, body)


@router.websocket("/live")
async def live(ws: WebSocket) -> None:
    """Same-origin live text transport. Tokens never go into a WebSocket URL."""
    origin = ws.headers.get("origin")
    if origin and urlsplit(origin).netloc != ws.headers.get("host"):
        await ws.close(code=1008)
        return
    store: Sessions = ws.app.state.sessions
    await ws.accept()
    try:
        async with asyncio.timeout(5):
            auth = SocketAuth.model_validate_json(await ws.receive_text())
        store.get(auth.token)
        await ws.send_json({"type": "ready"})
        while True:
            async with asyncio.timeout(ws.app.state.settings.session_ttl_seconds):
                raw = await ws.receive_text()
            message = Turn.model_validate_json(raw)
            reply = await store.turn(auth.token, message)
            await ws.send_json(reply.model_dump())
            if reply.complete:
                await ws.close()
                return
    except WebSocketDisconnect:
        return
    except (TimeoutError, HTTPException, SessionError, ValidationError, KeyError):
        await ws.close(code=1008)
