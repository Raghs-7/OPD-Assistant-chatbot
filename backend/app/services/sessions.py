"""Single-process, synthetic-only sessions. No transcripts, tokens or audio on disk."""

import asyncio
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic
from uuid import UUID

from app.providers.extraction import Extractor
from app.schemas import Feedback, Response, SessionCreated, Turn
from app.services.conversation import Intake, advance, needs_extraction, opening
from app.services.queue import ReportQueue
from app.services.reports import build_report
from app.services.safety import emergency_message


class SessionError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class Visit:
    expires: float
    consent_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    intake: Intake = field(default_factory=Intake)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last: Response | None = None
    replies: dict[UUID, tuple[bytes, Response]] = field(default_factory=dict)
    feedback: Feedback | None = None


def _digest(value: str) -> bytes:
    return sha256(value.encode()).digest()


class Sessions:
    def __init__(self, extractor: Extractor, ttl: int, capacity: int) -> None:
        self.extractor = extractor
        self.reports = ReportQueue()
        self.ttl = ttl
        self.capacity = capacity
        self._visits: dict[bytes, Visit] = {}

    def cleanup(self) -> None:
        now = monotonic()
        for key in [k for k, visit in self._visits.items() if visit.expires <= now]:
            del self._visits[key]

    def start(self, consent: bool) -> SessionCreated:
        if not consent:
            raise SessionError(422, "Your consent is required to begin screening.")
        self.cleanup()
        if len(self._visits) >= self.capacity:
            raise SessionError(503, "No screening slots available. Please ask staff for help.")
        token = secrets.token_urlsafe(32)
        self._visits[_digest(token)] = Visit(expires=monotonic() + self.ttl)
        return SessionCreated(
            token=token, session_ttl_seconds=self.ttl, prompt=Response(**opening().model_dump())
        )

    def get(self, token: str) -> Visit:
        visit = self._visits.get(_digest(token))
        if visit is None or visit.expires <= monotonic():
            self._visits.pop(_digest(token), None)
            raise SessionError(401, "Session ended. Please start again.")
        return visit

    def end(self, token: str) -> None:
        self.get(token)
        del self._visits[_digest(token)]

    def feedback(self, token: str, feedback: Feedback) -> None:
        self.get(token).feedback = feedback

    async def turn(self, token: str, turn: Turn) -> Response:
        visit = self.get(token)
        async with visit.lock:
            # The session may have been cleared while this request waited for a lock.
            self.get(token)
            previous = visit.replies.get(turn.turn_id)
            if previous:
                if previous[0] != _digest(turn.text):
                    raise SessionError(409, "A turn ID cannot be reused for different input.")
                return previous[1]
            if visit.last and visit.last.complete:
                raise SessionError(409, "Screening has ended.")
            warning = emergency_message(turn.text, active_symptom=visit.intake.active)
            if warning:
                reply = Response(text=warning, field="complete", complete=True, urgent=True)
            elif len(visit.replies) >= 100:
                reply = Response(
                    text="Please ask a staff member to help finish this screening.",
                    field="complete",
                    complete=True,
                )
            else:
                suggestions = []
                if needs_extraction(visit.intake, turn.text):
                    suggestions = await self.extractor.suggest(turn.text)
                    self.get(token)
                prompt = advance(visit.intake, turn.text, suggestions)
                reply = Response(**prompt.model_dump())
            # An interrupted or abandoned form must never look like a confirmed visit.
            if warning or visit.intake.field == "complete":
                self.reports.add(
                    build_report(visit.intake, urgent_reason=turn.text if warning else None)
                )
            visit.expires = monotonic() + self.ttl
            visit.last = reply
            visit.replies[turn.turn_id] = (_digest(turn.text), reply)
            return reply
