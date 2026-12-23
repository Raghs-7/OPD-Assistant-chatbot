"""Reconsider priorities after every answer. No queue of compulsory questions."""

import re

from app.services.conversation.models import Intake, Question, Slot

from .state import Interview

_COUNT = re.compile(r"\b(?:once|twice|(?:\w+|\d+) (?:times?|visits?))\b|बार", re.I)
_PLACE = re.compile(
    r"\b(?:in |at |near |hospital|clinic|centre|center|OPD|Dr\.)|अस्पताल|क्लिनिक|में", re.I
)
# A tablet count or course length says nothing about the medicine's strength.
_STRENGTH = re.compile(r"\d+\s*(?:m[gl]|mcg|units?)\b|\d+\s*मिलीग्राम", re.I)
_GENERIC = re.compile(r"\b(?:tablets?|pills?|medicine|medication|capsules?)\b|दवा|गोली", re.I)
_NO_EFFECT = re.compile(r"\b(?:nothing|never|no|not|didn.t|worse|unchanged|same)\b|नहीं", re.I)


def focus(
    state: Intake, memo: Interview, topic: str, field: Slot = "followup", target: str | None = None
) -> None:
    memo.topic = topic
    state.questions = [Question(field=field, symptom=target)]


def _past_care(memo: Interview) -> list[str]:
    """Only pursue dependent questions when their premise is in the patient's history."""
    candidates = []
    visits = " ".join(memo.items("visit"))
    treatment = " ".join(memo.items("treatment"))
    response = " ".join(memo.items("response"))
    if treatment:
        if (
            not memo.named_treatment
            and _GENERIC.search(treatment)
            and not _STRENGTH.search(treatment)
        ):
            candidates.append("medicine_name")
        elif "medicine_name" not in memo.declined:
            memo.handled.add("medicine_name")
        candidates.append("response")
    if response and not _NO_EFFECT.search(response):
        candidates.append("recurrence")
    if visits:
        if "visit_details" not in memo.handled:
            count, place = bool(_COUNT.search(visits)), bool(_PLACE.search(visits))
            if not count and not place:
                candidates.append("visit_details")
            elif not count:
                candidates.append("visit_count")
            elif not place:
                candidates.append("visit_place")
        candidates.extend(["treatment", "test"])
    if (
        treatment
        and "medicine_name" not in memo.declined
        and not re.search(
            r"\b(?:daily|every|twice|once|for |weeks?|days?|months?)|दिन|हफ़्त", treatment, re.I
        )
    ):
        candidates.append("schedule")
    return [k for k in candidates if k not in memo.handled]


def choose(state: Intake, memo: Interview, suggested: str = "none") -> None:
    """Spend the limited interview time on relevant gaps. Early review is always available."""
    if memo.revising or memo.turns >= 18:
        memo.revising = False
        focus(state, memo, "review", "review")
        return
    care = _past_care(memo)
    if care:
        focus(state, memo, care[0])
        return
    # Ask about the reason for the visit before assuming that a family
    # member's complaint or a negative answer describes the patient.
    if not state.symptoms and not memo.items("description") and "reason" not in memo.handled:
        focus(state, memo, "reason")
        return
    # Keep the original explicit frequency/severity checks for simple symptom
    # reports. Long stories and multiple observations share one time budget.
    narrative = any(
        memo.items(k)
        for k in ("visit", "treatment", "impact", "recurrence", "test", "description", "response")
    )
    if not narrative and memo.turns < 8:
        for symptom in state.symptoms[:2]:
            missing: list[Slot] = []
            if symptom.frequency == "Frequently":
                missing.extend(["frequency", "severity", "duration"])
            else:
                missing.extend(["duration", "severity", "frequency"])
            for slot in missing:
                key = f"{symptom.name}/{slot}"
                if key in memo.handled:
                    continue
                if slot == "frequency":
                    if symptom.frequency_detail or symptom.frequency not in {None, "Frequently"}:
                        continue
                elif getattr(symptom, slot):
                    continue
                focus(state, memo, key, slot, symptom.name)
                return
    gaps = []
    if narrative and (memo.items("description") or state.symptoms):
        if not any(s.duration for s in state.symptoms):
            gaps.append("onset")
        if not any(s.frequency or s.frequency_detail for s in state.symptoms):
            gaps.append("pattern")
    gaps.extend(["visit", "treatment"])
    # Let the model prioritize one relevant open thread, never an unsupported
    # premise such as asking what happened after stopping an unreported drug.
    if suggested in {"course", "trigger", "impact", "episode"} and memo.turns < 8:
        gaps.insert(0, suggested)
    gaps.extend(["history", "medications"])
    if memo.turns < 11:
        gaps.extend(["impact", "lifestyle", "other"])
    for key in gaps:
        if key not in memo.handled:
            focus(state, memo, key)
            return
    for field in ("name", "age", "gender"):
        if field not in memo.handled and getattr(state, field) is None:
            focus(state, memo, field, field)
            return
    focus(state, memo, "review", "review")
