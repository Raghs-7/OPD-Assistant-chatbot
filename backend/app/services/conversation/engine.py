"""Deterministic turn handling. The API runs consent and emergency checks first."""

import re

from app.services.screening import extract_symptoms, iter_mentions, mentioned_symptoms
from app.services.screening.context import allows_suggestion

from . import features
from .models import PROFILE, Intake, Prompt, Question, Slot, Symptom, SymptomField
from .prompts import current

_NO = {"no", "n", "nope", "none", "no thanks", "nothing else", "that's all", "no more"}
_YES = {"yes", "y", "yeah"}
_SKIP = {"skip", "don't know", "i don't know", "not sure", "prefer not to say"}
_DETAILS: tuple[SymptomField, ...] = ("duration", "severity", "frequency", "notes")
_EXCLUDE = re.compile(
    r"@|(?:\d[ -]?){5}|\b(?:name|age|years? old|gender|phone|address|medications?|medicines?|"
    r"history|not sure|unsure|not certain|do(?:n't| not) know|no longer|remove)\b"
)


def opening() -> Prompt:
    return current(Intake())


def _keyword(text: str) -> str:
    return text.casefold().replace("’", "'").strip(" .!?,")


def needs_extraction(state: Intake, text: str) -> bool:
    """Send only unrecognized symptom descriptions for optional model assistance."""
    answer = _keyword(text)
    return (
        state.field in {"symptoms", "other_symptoms"}
        and not state.suggestions
        and answer not in _YES | _NO | _SKIP | {"", "edit", "try again"}
        and not mentioned_symptoms(text)
        and not _EXCLUDE.search(answer)
        and allows_suggestion(answer)
    )


def _capture(symptom: Symptom, text: str, field: Slot) -> set[Slot]:
    """Capture multiple answers at once. Keep exact frequency distinct from a category."""
    answered: set[Slot] = set()
    category, detail = features.frequency(text)
    if category or detail:
        if category or field != "frequency":
            symptom.frequency = category
        symptom.frequency_detail = detail
        answered.add("frequency")
    severity = features.severity(text, standalone=field == "severity")
    if severity is not None:
        symptom.severity = severity
        answered.add("severity")
    duration = features.duration(text)
    if duration:
        symptom.duration = duration
        answered.add("duration")
    return answered


def _descriptions(text: str) -> dict[str, str]:
    """Separate neighbouring observations so one rating cannot populate two symptoms."""
    positive = extract_symptoms(text)
    mentions = list(iter_mentions(text))
    boundaries = [0]
    for (_, _, end), (_, start, _) in zip(mentions, mentions[1:], strict=False):
        separators = list(re.finditer(r"[,;.]|\b(?:and|plus|but|also)\b", text[end:start], re.I))
        boundaries.append(end + separators[-1].end() if separators else start)
    boundaries.append(len(text))
    return {
        label: text[boundaries[i] : boundaries[i + 1]]
        for i, (label, _, _) in enumerate(mentions)
        if label in positive
    }


def _collect(state: Intake, text: str, suggestions: list[str]) -> str:
    answer = _keyword(text)
    if state.field == "other_symptoms" and answer in _YES:
        state.questions.insert(0, Question(field="symptoms"))
        return ""
    if answer in _NO | {"try again"} and state.suggestions:
        state.suggestions.clear()
        return ""
    if answer in _NO and state.symptoms:
        state.questions.pop(0)
        if state.field == "other_symptoms":
            state.questions.pop(0)
        return ""

    observations = _descriptions(text)
    for candidate in state.suggestions:
        if answer == candidate.casefold():
            observations = {candidate: ""}
            break
    state.suggestions.clear()
    if not observations:
        if suggestions and needs_extraction(state, text):
            # Suggestions are not patient facts until the patient selects one.
            state.suggestions = suggestions[:3]
            return ""
        return "Could you describe one symptom, such as dizziness or a headache?"

    questions: list[Question] = []
    for name, description in observations.items():
        symptom = state.find(name)
        if symptom:
            _capture(symptom, description, "symptoms")
            continue
        symptom = Symptom(name=name)
        state.symptoms.append(symptom)
        answered = _capture(symptom, description, "symptoms")
        order = _DETAILS
        if symptom.frequency and not symptom.frequency_detail:
            # Confirm a broad description such as “frequent headaches” before moving on.
            order = ("frequency", "severity", "duration", "notes")
            answered.discard("frequency")
        questions.extend(Question(field=k, symptom=name) for k in order if k not in answered)
    if state.field == "symptoms":
        state.questions.pop(0)
    state.questions[:0] = questions
    return ""


def _remove(state: Intake, name: str) -> None:
    state.suggestions.clear()
    state.symptoms = [s for s in state.symptoms if s.name != name]
    state.questions = [q for q in state.questions if q.symptom != name]
    if not state.symptoms and state.field != "symptoms":
        state.questions.insert(0, Question(field="symptoms"))


def _edit(state: Intake, answer: str) -> str:
    if answer == "cancel":
        state.questions.pop(0)
    elif state.active:
        if answer == "remove":
            _remove(state, state.active)
        else:
            for slot in _DETAILS:
                if answer == slot:
                    state.questions[0] = Question(field=slot, symptom=state.active)
                    return ""
            return "Please choose a detail to change."
    else:
        for symptom in state.symptoms:
            if answer == symptom.name:
                state.questions[0].symptom = symptom.name
                return ""
        for key, label in PROFILE.items():
            if answer in {key, label.casefold()}:
                state.questions[0] = Question(field=key)
                return ""
        return "Please select one of your answers."
    return ""


def _detail(state: Intake, text: str) -> str:
    """Correct a named symptom even while another question is pending."""
    labels = mentioned_symptoms(text)
    target = labels[0] if labels else state.active
    if not target or len(labels) > 1 or not (symptom := state.find(target)):
        return "Please answer for one symptom at a time."
    if labels and target not in extract_symptoms(text):
        return "To remove a symptom, type “remove” followed by its name."
    answered = _capture(symptom, text, state.field)
    if not answered:
        return "I couldn't understand the answer. You can try again or type Skip."
    state.questions = [q for q in state.questions if q.symptom != target or q.field not in answered]
    return ""


def _step(state: Intake, text: str, suggestions: list[str]) -> str:
    """Take one transition, returning clarification text if the input was ambiguous."""
    answer = _keyword(text)
    field = state.field
    if field == "complete":
        return ""
    if not text:
        return "I didn't catch that."
    if field == "edit":
        return _edit(state, answer)
    if answer.startswith("remove "):
        label = answer.removeprefix("remove ").strip()
        names = mentioned_symptoms(label) or [label]
        if len(names) == 1 and state.find(names[0]):
            _remove(state, names[0])
            return ""
        return "Please specify one recorded symptom to remove."
    if answer in _SKIP and field not in {"symptoms", "review"}:
        state.suggestions.clear()
        state.questions.pop(0)
        return ""
    if field in {"symptoms", "other_symptoms"}:
        return _collect(state, text, suggestions)
    if answer.startswith(("actually", "correction", "change ")) and mentioned_symptoms(text):
        return _detail(state, text)
    if field == "review":
        if answer in {"confirm", "finish"} | _YES:
            state.questions.clear()
        elif answer in _NO | {"edit"}:
            state.questions.insert(0, Question(field="edit"))
        elif answer == "add a symptom":
            state.questions.insert(0, Question(field="symptoms"))
        else:
            return "Choose Confirm to finish, or Edit to change an answer."
        return ""
    if field == "notes" and state.active:
        symptom = state.find(state.active)
        assert symptom is not None
        symptom.notes = None if answer in _NO else text
    elif field in _DETAILS:
        return _detail(state, text)
    elif field == "age":
        age = re.fullmatch(r"(\d{1,3})(?: years?(?: old)?)?", answer)
        if not age or int(age[1]) > 120:
            return "Please enter your age in years, or choose Skip."
        state.age = int(age[1])
    elif field in PROFILE:
        setattr(state, field, text)
    state.questions.pop(0)
    return ""


def advance(state: Intake, text: str, suggestions: list[str]) -> Prompt:
    """Apply exactly one patient message to this visit. Never ask recursively."""
    clarification = _step(state, text.strip(), suggestions)
    state.retries = min(2, state.retries + 1) if clarification else 0
    return current(state, clarification)
