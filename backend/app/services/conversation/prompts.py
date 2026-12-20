"""English prompts, separate from the language-independent patient state."""

from .models import PROFILE, Intake, Prompt, Slot, Symptom

_STATIC: dict[Slot, tuple[str, list[str]]] = {
    "symptoms": ("What symptoms are you experiencing today?", []),
    "other_symptoms": ("Is there another symptom you'd like to add?", ["Yes", "No"]),
    "name": ("What name should we use for this visit?", ["Skip"]),
    "age": ("How old are you in years?", ["Skip"]),
    "gender": ("How would you describe your gender?", ["Female", "Male", "Nonbinary", "Skip"]),
    "history": (
        "Are there any medical conditions or previous surgeries you'd like the doctor to know about?",
        ["None", "Skip"],
    ),
    "medications": ("What medicines or supplements do you currently take?", ["None", "Skip"]),
    "lifestyle": (
        "Is there anything about sleep, exercise, tobacco or alcohol use you'd like to share?",
        ["None", "Skip"],
    ),
    "complete": ("Thank you. Your screening is complete.", []),
}


def describe(symptom: Symptom) -> str:
    frequency = ", ".join(filter(None, [symptom.frequency, symptom.frequency_detail]))
    values = [
        frequency,
        f"severity {symptom.severity}/10" if symptom.severity else None,
        symptom.duration,
        symptom.notes,
    ]
    details = " · ".join(filter(None, values))
    return f"{symptom.name.capitalize()} — {details}" if details else symptom.name.capitalize()


def _review(state: Intake) -> str:
    lines = [describe(symptom) for symptom in state.symptoms]
    for key, label in PROFILE.items():
        value = getattr(state, key)
        if value is not None:
            lines.append(f"{label} — {value}")
    return "Please check your answers before finishing.\n\n" + "\n".join(lines)


def current(state: Intake, prefix: str = "") -> Prompt:
    field, name = state.field, state.active
    choices: list[str]
    if state.suggestions:
        text = "Did you mean one of these symptoms? Choose one or describe it another way."
        choices = [*state.suggestions, "Try again"]
    elif field == "frequency":
        label = f"{name}s" if name in {"headache", "seizure", "tremor"} else name
        text = (
            f"How often do you experience {label}? You can also enter a rate like 3 times a week."
        )
        choices = ["Rarely", "Occasionally", "Frequently", "All the time"]
    elif field == "severity":
        text = f"On a scale of 1 to 10, how severe is your {name}? 10 means the most severe."
        choices = [str(number) for number in range(1, 11)]
    elif field == "duration":
        text = f"When did your {name} start? You can say “three days ago” or “this morning”."
        choices = ["Skip"]
    elif field == "notes":
        text = f"Anything else about your {name}, such as a trigger or where you feel it?"
        choices = ["No", "Skip"]
    elif field == "review":
        text = _review(state)
        choices = ["Confirm", "Edit", "Add a symptom"]
    elif field == "edit" and name:
        text = f"What would you like to change about your {name}?"
        choices = ["Duration", "Severity", "Frequency", "Notes", "Remove", "Cancel"]
    elif field == "edit":
        text = "Which answer would you like to change?"
        choices = [s.name.capitalize() for s in state.symptoms] + [*PROFILE.values(), "Cancel"]
    else:
        text, choices = _STATIC[field]

    if state.retries >= 2:
        prefix = "If you're having trouble, please ask a staff member for help."
        if field in {"frequency", "severity"}:
            choices = [*choices, "Skip"]
    return Prompt(
        field=field, text=f"{prefix} {text}".strip(), choices=choices, complete=field == "complete"
    )
