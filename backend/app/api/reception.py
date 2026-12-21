"""Read-only public directory without patient information."""

from typing import Literal

from fastapi import APIRouter

from app.services.reception import TOPICS, Item

router = APIRouter(prefix="/api/v1")


@router.get("/reception")
def directory(language: Literal["en", "hi"] = "en") -> dict[str, list[Item]]:
    return {"items": [topic.item(language) for topic in TOPICS]}
