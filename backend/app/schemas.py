from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.services.conversation import Prompt


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Consent(Input):
    consent: Annotated[bool, Field(strict=True)]


class Turn(Input):
    text: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    turn_id: UUID


class Response(Prompt):
    urgent: bool = False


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
