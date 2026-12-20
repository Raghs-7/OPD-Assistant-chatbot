from typing import Literal

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPD_", extra="ignore")

    provider: Literal["ollama", "rules"] = "ollama"
    ollama_url: HttpUrl = HttpUrl("http://localhost:11434")
    ollama_model: str = Field(default="llama3.2:3b", min_length=1, max_length=100)
    inference_timeout: float = Field(default=8, gt=0, le=60)
    session_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    max_sessions: int = Field(default=128, ge=1, le=1024)
    doctor_password: SecretStr | None = Field(default=None, min_length=16, max_length=256)
