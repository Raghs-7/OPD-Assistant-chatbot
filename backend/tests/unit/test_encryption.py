import secrets
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.encryption import RecordCipher, RecordIntegrityError


def test_report_is_private_and_bound_to_its_record_and_purpose():
    cipher = RecordCipher(Settings())
    identifier = uuid4()
    report = "Ravi, male, 35, frequent headaches and dizziness"
    encrypted = cipher.seal(identifier, "report", report)
    assert report.encode() not in encrypted
    assert cipher.seal(identifier, "report", report) != encrypted
    assert cipher.open(identifier, "report", encrypted) == report

    with pytest.raises(RecordIntegrityError):
        cipher.open(uuid4(), "report", encrypted)
    with pytest.raises(RecordIntegrityError):
        cipher.open(identifier, "feedback", encrypted)

    tampered = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
    for broken in (b"", encrypted[:10], tampered):
        with pytest.raises(RecordIntegrityError):
            cipher.open(identifier, "report", broken)


def test_rotation_can_read_an_older_report_only_with_its_key():
    previous = Settings(key_id="old")
    identifier = uuid4()
    text = "मुझे सिर दर्द हो रहा है।"
    old = RecordCipher(previous).seal(identifier, "report", text)
    rotated = Settings(key_id="new", previous_keys={"old": previous.data_key})
    cipher = RecordCipher(rotated)
    assert cipher.open(identifier, "report", old) == text
    new = cipher.seal(identifier, "report", text)
    active_only = RecordCipher(Settings(key_id="new", data_key=rotated.data_key))
    assert active_only.open(identifier, "report", new) == text
    for without_key in (active_only, RecordCipher(Settings(key_id="old"))):
        with pytest.raises(RecordIntegrityError):
            without_key.open(identifier, "report", old)


def test_durable_storage_needs_two_independent_explicit_256_bit_keys(monkeypatch):
    for variable in ("OPD_JWT_SECRET", "OPD_DATA_KEY"):
        monkeypatch.delenv(variable, raising=False)
    db = SecretStr("postgresql+psycopg://localhost/neurocare")
    key = SecretStr(secrets.token_hex(32))
    with pytest.raises(ValidationError):
        Settings(database_url=db)
    with pytest.raises(ValidationError):
        Settings(database_url=db, data_key=key, jwt_secret=key)
    with pytest.raises(ValidationError):
        Settings(database_url=db, data_key=key, jwt_secret=SecretStr(secrets.token_hex(16)))
    settings = Settings(database_url=db, data_key=key, jwt_secret=SecretStr(secrets.token_hex(32)))
    assert not settings.in_memory


def test_previous_keys_require_distinct_material_and_valid_version_labels():
    key = secrets.token_hex(32)
    with pytest.raises(ValidationError):
        Settings(jwt_secret=SecretStr(key), previous_keys={"v0": SecretStr(key.upper())})
    for label in ("v1", "v0:"):
        with pytest.raises(ValidationError):
            Settings(key_id="v1", previous_keys={label: SecretStr(key)})
