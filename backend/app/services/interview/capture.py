"""Merge all supported facts from an answer, independently of the question on screen."""

import re

from app.providers.history import Mention, Reading
from app.services.conversation import Intake, Symptom, features
from app.services.conversation.engine import _descriptions
from app.services.languages import canonical
from app.services.screening import extract_symptoms, mentioned_symptoms
from app.services.screening.context import is_reported

from .state import Category, Interview, Observation

# Boundaries preserve durations, uncertainty, negation and contrasting outcomes
# around incomplete model quotes. These are safeguards, not a symptom ontology.
_BREAK = re.compile(
    r"(?<=[.!?।;])\s+|,\s+|\s+(?:but|then|and)\s+(?=(?:I |my |it |she |he |took |saw |went |started |tried ))",
    re.I,
)
_CARE = re.compile(
    r"\b(?:saw|visited|consulted|clinic|hospital|doctor|tablets?|medicines?|pills?|prescribed|tried|took|helped|relief|returned|came back|after stopping)\b|डॉक्टर|अस्पताल|गोली|दवा|आराम",
    re.I,
)
_NEGATIVE = re.compile(
    r"\b(?:no|never|denies|without|father|mother|family|brother|sister|husband|wife|friend)\b|नहीं|पिता|माँ",
    re.I,
)
_DENIED_CARE = re.compile(
    r"\b(?:never|haven't|have not|didn't|did not|no (?:tests?|scans?|medicines?|tablets?|treatment|visits?))\b|नहीं",
    re.I,
)
_PROFILE = {"history", "medications", "lifestyle"}
_KIND: dict[str, Category] = {
    "complaint": "description",
    "reason": "description",
    "onset": "course",
    "frequency": "episode",
    "course": "course",
    "episode": "episode",
    "trigger": "trigger",
    "impact": "impact",
    "visit": "visit",
    "test": "test",
    "treatment": "treatment",
    "response": "response",
    "recurrence": "recurrence",
    "other": "other",
    "medicine_name": "treatment",
    "visit_details": "visit",
    "visit_count": "visit",
    "visit_place": "visit",
    "schedule": "treatment",
    "pattern": "episode",
}


def _observation(
    state: Intake, memo: Interview, kind: Category, quote: str, concern: str = ""
) -> None:
    # Never echo a model-supplied drug, label or link. Resolve against actual prior entries.
    names = [s.name for s in state.symptoms] + memo.items("description")
    matches = [
        n for n in names if n.casefold() == concern.casefold() or n in extract_symptoms(concern)
    ]
    link = matches[0] if len(matches) == 1 else None
    treatments = memo.items("treatment")
    drug = None
    if kind in {"response", "recurrence"}:
        if not link and len(names) == 1 and len(names[0]) <= 55:
            link = names[0]
        if len(treatments) == 1 and treatments[0] not in quote and len(treatments[0]) <= 80:
            drug = treatments[0]
        elif (
            memo.items("treatment")
            and memo.topic in {"response", "recurrence"}
            and len(treatments) > 1
        ):
            # Only attach an explicit name clarification, never choose between multiple drugs.
            drug = memo.named_treatment
    memo.record(Observation(kind=kind, text=quote, concern=link, treatment=drug))
    if kind in {"visit", "test", "treatment"} and _DENIED_CARE.search(quote.replace("’", "'")):
        memo.denied.add(kind)


def _detail(s: Symptom, normalized: str, topic: str) -> bool:
    category, rate = features.frequency(normalized)
    duration = features.duration(normalized)
    rating = features.severity(normalized, standalone=topic == "severity")
    if category:
        s.frequency = category
    if rate:
        s.frequency_detail = rate
    if duration and topic not in {
        "episode",
        "response",
        "recurrence",
        "schedule",
        "treatment",
        "visit",
    }:
        s.duration = duration
    if rating:
        s.severity = rating
    return bool(category or rate or rating or duration)


def _append(state: Intake, key: str, quote: str) -> None:
    current = getattr(state, key)
    if not current or current == "None":
        setattr(state, key, quote)
    elif quote.casefold() not in current.casefold():
        setattr(state, key, current + " · " + quote)


def _target(state: Intake, mention: Mention, names: list[str]) -> Symptom | None:
    labels = extract_symptoms(mention.concern)
    if len(labels) == 1:
        return state.find(labels[0])
    if len(names) == 1:
        return state.find(names[0])
    if not names and state.active:
        return state.find(state.active)
    return None


def _save_fact(
    state: Intake, memo: Interview, raw: str, fact: Mention, names: list[str], language: str
) -> bool:
    key, quote = fact.kind, fact.text
    sentence = next((p for p in _BREAK.split(raw) if quote in p), quote)
    norm = canonical(quote, language, state, safety=True)
    if key == "complaint":
        # Do not turn a drug, past visit or time-only reply into a presenting complaint.
        if (_CARE.search(quote) and not mentioned_symptoms(norm)) or memo.topic in {
            "medicine_name",
            "schedule",
            "visit_count",
            "visit_details",
            "visit_place",
        }:
            return False
        start = raw.index(quote)
        if features.duration(norm) and not mentioned_symptoms(norm) and len(quote.split()) < 7:
            return False
        if quote.lower().strip(" .") in {
            "i feel fine",
            "i'm fine",
            "feel fine",
            "i feel well",
            "i am well",
        }:
            return False
        if (
            _NEGATIVE.search(quote)
            or not is_reported(raw, start, start + len(quote))
            or not quote.strip(" .,?!।")
            or quote.endswith("?")
        ):
            return False
        if mentioned_symptoms(norm):
            # A standardized row must not swallow extra detail in the same clause.
            if (
                len(sentence.split()) > 9
                and not _CARE.search(sentence)
                and not _NEGATIVE.search(sentence)
            ):
                _observation(state, memo, "other", sentence)
            return True
        if memo.topic in {"history", "medications", "lifestyle"} and quote == raw:
            return False
        if memo.topic != "symptoms" and (
            quote.isnumeric() or quote.casefold() in {"fine", "okay", "yes", "no"}
        ):
            return False
    if key in _PROFILE:
        _append(state, key, sentence)
        memo.handled.add(key)
        return True
    if key in {"frequency", "onset", "severity"}:
        target = _target(state, fact, names)
        if target and not _CARE.search(sentence):
            if key == "onset" and memo.topic not in {
                "response",
                "episode",
                "recurrence",
                "schedule",
            }:
                target.duration = features.duration(norm) or quote
                return True
            if key == "frequency":
                category, rate = features.frequency(norm)
                target.frequency = category or target.frequency
                if rate or not category:
                    target.frequency_detail = rate or quote
                return True
            if key == "severity":
                score = features.severity(norm, standalone=True)
                if score:
                    target.severity = score
                    return True
        if _CARE.search(sentence):
            return False
        if key == "frequency":
            memo.handled.add("pattern")
        if key == "onset":
            memo.handled.add("onset")
    kind = _KIND.get(key, "other")
    if kind in {"response", "treatment", "visit", "recurrence", "test"}:
        # Keep uncertainty and timing (e.g. "I think", "for a week") that a
        # model can omit when copying just a medicine or location.
        if (
            len(sentence) < 220
            and not re.search(r"\b(helps?|helped|stopped|returned|came back)\b", sentence, re.I)
            or kind == "response"
        ):
            quote = sentence
    if (
        kind == "description"
        and not _CARE.search(sentence)
        and len(sentence) < 220
        and not _NEGATIVE.search(sentence)
    ):
        # Retain qualifiers even when the model selects only the sensation.
        quote = sentence
    if kind == "treatment" and memo.topic == "medicine_name" and memo.named_treatment is None:
        memo.named_treatment = quote
    _observation(state, memo, kind, quote, fact.concern)
    return True


def capture(
    state: Intake, memo: Interview, raw: str, language: str, reading: Reading | None
) -> None:
    normalized = canonical(raw, language, state, safety=True)
    topic = state.field if state.active else memo.topic
    parts = _BREAK.split(normalized)
    facts = reading.facts if reading else []
    if (
        not state.active
        and features.duration(normalized)
        and not _CARE.search(normalized)
        and topic == "symptoms"
    ):
        memo.handled.add("onset")
    if any(features.frequency(normalized)) and topic == "symptoms" and not _CARE.search(normalized):
        memo.handled.add("pattern")
    names: list[str] = []
    # Known terms are optional anchors. A known term never vetoes another observation.
    for part in parts:
        if _CARE.search(part) and not extract_symptoms(part):
            continue
        for label, phrase in _descriptions(part).items():
            if topic in _PROFILE and not any(f.kind == "complaint" for f in facts):
                continue
            s = state.find(label)
            if not s:
                s = Symptom(name=label)
                state.symptoms.append(s)
            names.append(label)
            if not _CARE.search(phrase):
                _detail(s, phrase, topic)
    captured = bool(names)
    if (
        not names
        and state.active
        and topic in {"duration", "frequency", "severity"}
        and not _CARE.search(normalized)
    ):
        active = state.find(state.active)
        if active:
            captured = _detail(active, normalized, topic)
    # Avoid mixing up how long a drug was taken, a visit count or the
    # duration of relief with the time since a symptom started.
    witnessed: list[str] = []
    # Treatments and complaints must be available before their effects are linked.
    for f in sorted(facts, key=lambda x: x.kind in {"response", "recurrence"}):
        if f.text not in raw:
            continue
        if any(
            q.text != f.text and q.text in f.text and q.kind in {"visit", "treatment", "test"}
            for q in facts
        ):
            continue
        if topic in {
            "medicine_name",
            "schedule",
            "visit_count",
            "visit_place",
            "visit_details",
        } and f.kind in {"severity", "frequency", "onset", "episode", "complaint"}:
            continue
        if topic in {"response", "recurrence"} and f.kind in {
            "course",
            "episode",
            "onset",
            "frequency",
        }:
            continue
        if (
            captured
            and topic in {"duration", "frequency", "severity"}
            and not names
            and len(raw.split()) < 6
            and not _CARE.search(raw)
        ):
            continue
        if _save_fact(state, memo, raw, f, names, language):
            witnessed.append(f.text)
    if (
        topic in _PROFILE
        and not any(f.kind == topic for f in facts)
        and not captured
        and not witnessed
    ):
        _append(state, topic, raw)
        return
    if not witnessed and not captured and topic in _KIND:
        if topic == "medicine_name":
            memo.named_treatment = raw
        _observation(state, memo, _KIND[topic], raw)
        return
    if not captured and not witnessed and topic != "symptoms":
        _observation(state, memo, "other", raw)
        return
    # Keep original patient wording for unfamiliar clauses and statements lost to
    # extraction. Never discard a whole answer because the symptom has no name.
    for snippet in _BREAK.split(raw):
        if not snippet or any(q in snippet or snippet.rstrip(".!?।") in q for q in witnessed):
            continue
        value = canonical(snippet, language, state, safety=True)
        known = extract_symptoms(value)
        if _NEGATIVE.search(snippet):
            _observation(state, memo, "other", snippet)
        elif re.search(r"^(?:i (?:feel|am)|i'm) (?:fine|well)[.!]?$", snippet, re.I):
            _observation(state, memo, "other", snippet)
        elif topic == "medicine_name" and _CARE.search(snippet):
            _observation(state, memo, "treatment", snippet)
        elif _CARE.search(snippet):
            _observation(state, memo, "other", snippet)
        elif not known and topic == "symptoms":
            if features.duration(value):
                _observation(state, memo, "course", snippet)
            else:
                _observation(state, memo, "description", snippet)
        elif known and len(snippet.split()) > 9:
            _observation(state, memo, "other", snippet)
