"""Password verification and revocable bearer sessions for a single API worker."""

import asyncio
import secrets
from dataclasses import dataclass
from time import monotonic, time
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import User

_ISSUER = "neurocare-opd"
_AUDIENCE = "neurocare-api"
_STAFF_ROLES = ("doctor", "staff", "admin")
_PASSWORDS = PasswordHasher(type=Type.ID)
LOGIN_TTL = 900
LOGIN_LIMIT = 8


@dataclass(frozen=True, slots=True)
class Actor:
    id: UUID
    role: str


def _password_matches(user: User | None, password: SecretStr) -> bool:
    # Spend an equivalent password-hashing operation for unknown accounts.
    if user is None:
        _PASSWORDS.hash(secrets.token_urlsafe(32))
        return False
    try:
        return _PASSWORDS.verify(user.password_hash, password.get_secret_value())
    except (VerificationError, InvalidHashError):
        return False


class Security:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._key = bytes.fromhex(settings.jwt_secret.get_secret_value())
        if len(self._key) != 32:
            raise ValueError("OPD_JWT_SECRET must be a 32-byte hex key.")
        self._issued: dict[str, tuple[Actor, int]] = {}
        self._attempts: dict[str, tuple[float, int]] = {}
        self._password_slots = asyncio.Semaphore(2)

    async def seed(self, db: AsyncSession) -> None:
        """Bootstrap configured local accounts without changing existing accounts."""
        for role in _STAFF_ROLES:
            password: SecretStr | None = getattr(self._settings, f"{role}_password")
            if password is None:
                continue
            if await db.scalar(select(User.id).where(User.username == role)) is not None:
                continue
            hashed = await asyncio.to_thread(_PASSWORDS.hash, password.get_secret_value())
            db.add(User(id=uuid4(), username=role, role=role, password_hash=hashed, active=True))
        await db.flush()

    def cleanup(self) -> None:
        now = time()
        self._issued = {k: v for k, v in self._issued.items() if v[1] > now}
        tick = monotonic()
        self._attempts = {k: v for k, v in self._attempts.items() if v[0] > tick}

    def _limit(self, client: str) -> None:
        self.cleanup()
        now = monotonic()
        reset, count = self._attempts.get(client, (now + 60, 0))
        if count >= LOGIN_LIMIT or (client not in self._attempts and len(self._attempts) >= 4096):
            raise HTTPException(
                429,
                "Too many sign-in attempts.",
                headers={"Retry-After": str(int(reset - now) + 1)},
            )
        self._attempts[client] = (reset, count + 1)

    async def login(
        self, db: AsyncSession, client: str, username: str, password: SecretStr
    ) -> tuple[Actor, str]:
        self._limit(client)
        async with self._password_slots:
            user = await db.scalar(select(User).where(User.username == username))
            matches = await asyncio.to_thread(_password_matches, user, password)
        if not matches or user is None or not user.active or user.role not in _STAFF_ROLES:
            raise HTTPException(401, "Invalid credentials.")
        actor = Actor(user.id, user.role)
        return actor, self._issue(actor, LOGIN_TTL)

    def patient_token(self, visit_id: UUID) -> str:
        # The visit store independently enforces its sliding inactivity deadline.
        return self._issue(Actor(visit_id, "patient"), 3600)

    def _issue(self, actor: Actor, lifetime: int) -> str:
        now = int(time())
        jti = str(uuid4())
        expires = now + lifetime
        token = jwt.encode(
            {
                "iss": _ISSUER,
                "aud": _AUDIENCE,
                "sub": str(actor.id),
                "role": actor.role,
                "iat": now,
                "exp": expires,
                "jti": jti,
            },
            self._key,
            algorithm="HS256",
        )
        self._issued[jti] = (actor, expires)
        return token

    def _session(self, token: str) -> tuple[str, Actor]:
        try:
            if len(token) > 1024:
                raise ValueError
            payload = jwt.decode(
                token,
                self._key,
                algorithms=["HS256"],
                issuer=_ISSUER,
                audience=_AUDIENCE,
                options={"require": ["iss", "aud", "sub", "role", "iat", "exp", "jti"]},
            )
            jti = payload["jti"]
            actor, expiry = self._issued[jti]
            if (
                payload["sub"] != str(actor.id)
                or payload["role"] != actor.role
                or payload["exp"] != expiry
                or expiry <= time()
            ):
                raise ValueError
            return jti, actor
        except (jwt.InvalidTokenError, ValueError, KeyError, TypeError, OverflowError):
            raise HTTPException(
                401, "Sign-in required.", headers={"WWW-Authenticate": "Bearer"}
            ) from None

    def verify(self, token: str, role: str | None = None) -> Actor:
        _, actor = self._session(token)
        if role is not None and actor.role != role:
            raise HTTPException(403, "Access denied.")
        return actor

    def revoke(self, token: str) -> None:
        jti, _ = self._session(token)
        del self._issued[jti]
