from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.services.conversation import Prompt
from app.services.languages import LANGUAGES


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Language(Input):
    language: str

    @field_validator("language")
    @classmethod
    def supported(cls, value: str) -> str:
        if value not in LANGUAGES:
            raise ValueError("Unsupported language")
        return value


class Consent(Language):
    interview: Annotated[bool, Field(strict=True)] = True
    hosted_consent: Annotated[bool, Field(strict=True)] = False
    language: str = "en"
    consent: Annotated[bool, Field(strict=True)]


class Turn(Input):
    text: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    turn_id: UUID


class Response(Prompt):
    language: str = "en"
    urgent: bool = False
    interview: bool = False
    preparation: list[str] = Field(default_factory=list)
    limited: bool = False


class SessionCreated(BaseModel):
    session_ttl_seconds: int
    token: str
    prompt: Response


class Feedback(Input):
    rating: int = Field(strict=True, ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class SocketAuth(Input):
    type: Literal["authenticate"]
    token: str = Field(min_length=1, max_length=1024)
