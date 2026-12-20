"""Versioned AES-GCM envelopes, bound to the record and purpose via associated data."""

import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings


class RecordIntegrityError(Exception):
    """The record could not be authenticated. Never expose raw values in a response."""


class RecordCipher:
    def __init__(self, settings: Settings) -> None:
        self.active = settings.key_id.encode()
        self.keys = {
            label.encode(): AESGCM(bytes.fromhex(secret.get_secret_value()))
            for label, secret in {
                **settings.previous_keys,
                settings.key_id: settings.data_key,
            }.items()
        }

    def seal(self, record_id: UUID, purpose: str, payload: str) -> bytes:
        nonce = secrets.token_bytes(12)
        aad = self.active + b":" + purpose.encode() + record_id.bytes
        encrypted = self.keys[self.active].encrypt(nonce, payload.encode(), aad)
        return self.active + b":" + nonce + encrypted

    def open(self, record_id: UUID, purpose: str, blob: bytes) -> str:
        version, _, data = blob.partition(b":")
        aad = version + b":" + purpose.encode() + record_id.bytes
        try:
            return self.keys[version].decrypt(data[:12], data[12:], aad).decode()
        except (InvalidTag, KeyError, ValueError):
            raise RecordIntegrityError("Unable to authenticate protected data.") from None
