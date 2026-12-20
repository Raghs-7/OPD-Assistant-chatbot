"""Locale packs translate only known concepts. Preserve unstructured patient answers."""

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.services.conversation import Intake, Prompt
from app.services.conversation.models import PROFILE
from app.services.safety import emergency_message


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    script: str
    digits: str
    questions: dict[str, str]
    labels: dict[str, str]
    answers: dict[str, str]
    rules: list[tuple[str, str]]
    units: dict[str, str]

    def label(self, value: str) -> str:
        return self.labels.get(value, self.labels.get(value.lower(), value))

    def phrase(self, value: str) -> str:
        pattern = "|".join(map(re.escape, self.units))
        return re.sub(rf"\b(?:{pattern})\b", lambda m: self.units[m[0].lower()], value, flags=re.I)


PACKS = {
    p.stem: Pack.model_validate_json(p.read_bytes()) for p in Path(__file__).parent.glob("*.json")
}
LANGUAGES = {"en", *PACKS}


def detect(text: str, previous: str) -> str:
    for code, pack in PACKS.items():
        if re.search(pack.script, text):
            return code
    return "en" if re.search("[a-zA-Z]", text) else previous


def canonical(text: str, language: str, state: Intake, *, safety: bool = False) -> str:
    """Map localized responses onto the existing canonical vocabulary and units."""
    pack = PACKS.get(language)
    if not pack:
        return text
    value = text.translate(str.maketrans(pack.digits, "0123456789")).strip("।!? .")
    answer = {v: k for k, v in pack.labels.items()}.get(value) or pack.answers.get(value)
    if not safety and state.field in {
        "notes",
        "name",
        "history",
        "gender",
        "medications",
        "lifestyle",
    }:
        if answer in {"Skip", "No", "None", "Female", "Male", "Nonbinary"}:
            return answer
        return text
    if answer:
        return answer
    value = value.replace("।", ".")
    for pattern, replacement in pack.rules:
        # Separate generated canonical tokens from adjacent untranslated words.
        value = re.sub(pattern, f" {replacement} ", value)
        value = " ".join(value.split())
    if state.field == "age":
        value = value.removesuffix(" years")
    return value


def warning_for(text: str, language: str, state: Intake) -> str | None:
    normalized = canonical(text, language, state, safety=True)
    warning = emergency_message(normalized, active_symptom=state.active)
    if not warning and normalized != text:
        warning = emergency_message(text, active_symptom=state.active)
    if warning and language in PACKS:
        return PACKS[language].questions["urgent"]
    return warning


def _review(pack: Pack, state: Intake) -> str:
    lines = []
    for symptom in state.symptoms:
        values: list[str] = []
        if symptom.frequency:
            values.append(pack.label(symptom.frequency))
        if symptom.frequency_detail:
            values.append(pack.phrase(symptom.frequency_detail))
        if symptom.severity:
            values.append(f"{pack.label('Severity')} {symptom.severity}/10")
        if symptom.duration:
            values.append(pack.phrase(symptom.duration))
        if symptom.notes:
            values.append(symptom.notes)
        lines.append(" — ".join(filter(None, [pack.label(symptom.name), " · ".join(values)])))
    for key, label in PROFILE.items():
        value = getattr(state, key)
        if value is not None:
            shown = pack.label(str(value)) if key == "gender" or value == "None" else str(value)
            lines.append(f"{pack.label(label)} — {shown}")
    return "\n".join(lines)


def localize(prompt: Prompt, state: Intake, language: str) -> Prompt:
    pack = PACKS.get(language)
    if pack is None:
        return prompt
    key: str = prompt.field
    if state.suggestions:
        key = "suggestions"
    elif key == "edit" and state.active:
        key = "edit_detail"
    questions = pack.questions
    text = questions[key].format(name=pack.label(state.active or ""))
    if key == "review":
        text += "\n\n" + _review(pack, state)
    if state.retries:
        text = questions["help" if state.retries >= 2 else "retry"] + " " + text
    return prompt.model_copy(
        update={"text": text, "choices": [pack.label(item) for item in prompt.choices]}
    )
