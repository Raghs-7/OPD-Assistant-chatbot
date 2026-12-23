import re
import secrets
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPD_", extra="ignore", hide_input_in_errors=True)

    provider: Literal["ollama", "rules", "hosted", "llamacpp"] = "ollama"
    hosted_endpoint: HttpUrl | None = None
    hosted_model: str | None = Field(default=None, min_length=1, max_length=120)
    hosted_token: SecretStr | None = Field(default=None, min_length=1)
    speech_url: HttpUrl = HttpUrl("http://localhost:8001")
    ollama_url: HttpUrl = HttpUrl("http://localhost:11434")
    llamacpp_url: HttpUrl = HttpUrl("http://127.0.0.1:18084")
    ollama_model: str = Field(default="llama3.2:3b", min_length=1, max_length=100)
    inference_timeout: float = Field(default=40, gt=0, le=45)
    session_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    max_sessions: int = Field(default=128, ge=1, le=1024)
    doctor_password: SecretStr | None = Field(default=None, min_length=16, max_length=256)
    admin_password: SecretStr | None = Field(default=None, min_length=16, max_length=256)
    staff_password: SecretStr | None = Field(default=None, min_length=16, max_length=256)
    database_url: SecretStr = SecretStr("sqlite+aiosqlite:///:memory:")
    jwt_secret: SecretStr = Field(default_factory=lambda: SecretStr(secrets.token_hex(32)))
    data_key: SecretStr = Field(default_factory=lambda: SecretStr(secrets.token_hex(32)))
    key_id: str = Field(default="v1", pattern=r"^[a-zA-Z0-9_-]{1,16}$")
    previous_keys: dict[str, SecretStr] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_storage(self) -> "Settings":
        if self.provider == "hosted":
            url = self.hosted_endpoint
            if (
                not url
                or url.scheme != "https"
                or url.username
                or url.password
                or url.query
                or url.fragment
                or not self.hosted_token
                or not self.hosted_model
            ):
                raise ValueError(
                    "Hosted inference requires an HTTPS endpoint, model and private token."
                )
        if not self.in_memory:
            if not self.database_url.get_secret_value().startswith("postgresql+psycopg://"):
                raise ValueError("Use a PostgreSQL connection for durable storage.")
            if not {"jwt_secret", "data_key"} <= self.model_fields_set:
                raise ValueError("Explicit signing and data keys are required with PostgreSQL.")
        if self.key_id in self.previous_keys or any(
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,16}", k) for k in self.previous_keys
        ):
            raise ValueError("Use independent secrets and unique key versions.")
        material: set[bytes] = set()
        for key in (self.jwt_secret, self.data_key, *self.previous_keys.values()):
            if not re.fullmatch(r"[0-9a-fA-F]{64}", key.get_secret_value()):
                raise ValueError("Expected a 256-bit hex secret.")
            raw = bytes.fromhex(key.get_secret_value())
            if raw in material:
                raise ValueError("Use independent secrets and unique key versions.")
            material.add(raw)
        return self

    @property
    def in_memory(self) -> bool:
        return self.database_url.get_secret_value() == "sqlite+aiosqlite:///:memory:"
