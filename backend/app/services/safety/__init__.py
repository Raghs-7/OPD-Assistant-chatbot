"""Deterministic screening interruption independent of the LLM.

This is a conservative demonstration policy, pending clinical review. It
does not attempt to determine a diagnosis or rule out an emergency.
"""

import re

from app.services.screening import iter_mentions
from app.services.screening.context import clause, is_reported

_GUIDANCE = (
    "Seek emergency care now. Alert hospital staff immediately or call your local "
    "emergency number. Do not wait to finish this screening or drive yourself."
)
_ALWAYS_ESCALATE = {
    "loss of consciousness",
    "fainting",
    "seizure",
    "facial droop",
    "slurred speech",
    "speech difficulty",
    "paralysis",
    "vision loss",
}
_ESCALATE_IF_SUDDEN = {
    "headache",
    "weakness",
    "numbness",
    "confusion",
    "balance problems",
    "blurred vision",
    "double vision",
    "dizziness",
}
_SUDDEN = re.compile(
    r"\b(?:sudd?en(?:ly)?|abrupt(?:ly)?|out of (?:nowhere|the blue)|"
    r"all at once|just (?:now|began|started)|(?:seconds?|minutes?) ago|instant(?:ly)?)\b"
)
_ONE_SIDE = re.compile(
    r"\b(?:(?:left|right|one)[ -](?:side(?:d)?|half|arm|leg|hand|foot|face)|"
    r"on (?:my |the )?(?:left|right)|unilateral|face|facial)\b"
)
_WORST = re.compile(r"\b(?:worst|thunder[ -]?clap|explosive)\b")
_DIRECT = re.compile(
    r"\b(?:"
    r"(?:having|had|suspect|having symptoms of|think (?:this|it)(?: is|['’]s)|"
    r"(?:could|can) (?:this|it) be) (?:a )?stroke"
    r"|(?:call|dial|send|get|need|want|require) (?:me )?(?:an? |the |for )?"
    r"(?:ambulance|emergency (?:care|help|services)|112|911)"
    r"|(?:this is |it's )?(?:a |an )?(?:medical )?emergency(?: help)?(?=\s*(?:please)?\s*[.!?]*$)"
    r")\b",
    re.IGNORECASE,
)


def _has_marker(label: str, context: str) -> bool:
    markers: list[re.Pattern[str]] = []
    if label in _ESCALATE_IF_SUDDEN:
        markers.append(_SUDDEN)
    if label == "headache":
        markers.append(_WORST)
    if label in {"weakness", "numbness"}:
        markers.append(_ONE_SIDE)
    return any(
        is_reported(context, match.start(), match.end(), emergency=True)
        for pattern in markers
        for match in pattern.finditer(context.lower())
    )


def emergency_message(text: str, *, active_symptom: str | None = None) -> str | None:
    """Return immediate guidance for an explicit or potentially urgent report."""
    for request in _DIRECT.finditer(text):
        if is_reported(text, request.start(), request.end(), emergency=True):
            return _GUIDANCE
    mentions = list(iter_mentions(text))
    for label, start, end in mentions:
        if not is_reported(text, start, end, emergency=True):
            continue
        if label in _ALWAYS_ESCALATE:
            return _GUIDANCE
        before, after = clause(text, start, end)
        context = f"{before} {text[start:end].lower()} {after}"
        if _has_marker(label, context):
            return _GUIDANCE
    # "It started suddenly" in response to a question about a headache.
    if active_symptom and not mentions and _has_marker(active_symptom, text):
        return _GUIDANCE
    return None
