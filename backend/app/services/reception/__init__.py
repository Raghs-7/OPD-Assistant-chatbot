"""Retrieve only published demo answers. Booking changes require a separate explicit action."""

import re
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from app.services.conversation import Intake
from app.services.screening import mentioned_symptoms


class Item(BaseModel):
    id: str
    question: str
    answer: str


class Topic(BaseModel):
    id: str
    keywords: list[str]
    en: tuple[str, str]
    hi: tuple[str, str]

    def item(self, language: str) -> Item:
        question, answer = self.hi if language == "hi" else self.en
        return Item(id=self.id, question=question, answer=answer)


TOPICS = TypeAdapter(list[Topic]).validate_json(
    Path(__file__).with_name("hospital.json").read_bytes()
)
_REQUEST = re.compile(
    r"\b(?:where|how|what|which|when|directions?|find|confirm|book|reschedule|cancel|can i|please|show|i (?:would like|want|need) to)\b"
    r"|कहाँ|कहां|कब|कैसे|कितन|रास्ता|बताइए|बदल|दिखा|पुष्टि|[?？]"
)
_DIRECTIONS = re.compile(
    r"\b(?:where is|how (?:can|do) i (?:find|get to|reach)|directions? to)\b|कहाँ|कहां"
)
_PRIORITY = {"wait": 4, "appointments": 3, "hours": 2}


def lookup(raw: str, normalized: str, language: str, intake: Intake) -> str | None:
    """Do not consume symptom answers, rates, durations or unstructured notes as questions."""
    if mentioned_symptoms(normalized):
        return None
    text = " ".join(raw.casefold().split()).strip(".!।")
    if re.search(r"\bhow (?:long|much longer)\b.{0,45}\bwait(?:ing)?\b", text):
        return next(t.item(language).answer for t in TOPICS if t.id == "wait")
    explicit = bool(_REQUEST.search(text))
    matches = []
    for topic in TOPICS:
        for phrase in topic.keywords:
            # Use Latin word boundaries only. Indic vowel and case markers can end a word.
            pattern = rf"(?<![a-z]){re.escape(phrase)}(?![a-z])"
            if re.search(pattern, text) and (
                explicit
                or (
                    intake.field in {"symptoms", "other_symptoms"}
                    and (phrase == text or topic.id in _PRIORITY)
                )
            ):
                matches.append((_PRIORITY.get(topic.id, 1), len(phrase), topic))
    if matches:
        topic = max(matches, key=lambda match: match[:2])[2]
        return topic.item(language).answer
    if _DIRECTIONS.search(text):
        return (
            "इस जगह की जानकारी उपलब्ध नहीं है। कृपया मुख्य प्रवेश द्वार पर सहायता काउंटर से पूछें।"
            if language == "hi"
            else "I don’t have directions for that location. Please ask the help desk by the main entrance."
        )
    return None
