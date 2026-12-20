"""Conversation acceptance checks with fixed text and no external model dependencies."""

import pytest

from app.services.conversation import Intake, Prompt, Symptom, advance, needs_extraction, opening

RAVI = "I have been having frequent headaches and dizziness."


def say(state: Intake, *answers: str) -> Prompt:
    prompt = opening()
    for text in answers:
        prompt = advance(state, text, [])
    return prompt


def test_ravi_symptoms_are_followed_up_independently() -> None:
    state = Intake()
    assert opening().field == "symptoms"
    question = say(state, RAVI)
    assert [s.name for s in state.symptoms] == ["headache", "dizziness"]
    assert question.field == "frequency"
    assert "headache" in question.text
    assert question.choices == ["Rarely", "Occasionally", "Frequently", "All the time"]
    question = say(state, "Frequently, about 3 times a week")
    assert question.field == "severity"
    assert "headache" in question.text
    assert question.choices == [str(i) for i in range(1, 11)]
    assert say(state, "7/10").field == "duration"
    assert say(state, "a few days").field == "notes"
    question = say(state, "Mostly after work")
    assert "dizziness" in question.text
    assert state.symptoms == [
        Symptom(
            name="headache",
            frequency="Frequently",
            frequency_detail="3 times a week",
            severity=7,
            duration="a few days",
            notes="Mostly after work",
        ),
        Symptom(name="dizziness"),
    ]
    assert say(state, "It's been three days now.").field == "severity"
    assert say(state, "4", "Occasionally", "No").field == "other_symptoms"
    assert say(state, "No").field == "name"
    assert say(state, "Ravi", "thirty five").field == "age"
    question = say(state, "35", "Male", "Previous surgery", "None", "Weekly exercise")
    assert question.field == "review"
    for answer in [
        "Ravi",
        "35",
        "Male",
        "Previous surgery",
        "None",
        "Weekly exercise",
        "3 times a week",
        "7/10",
        "Mostly after work",
        "Dizziness",
        "4/10",
    ]:
        assert answer in question.text
    assert not question.complete
    assert say(state, "Confirm").complete


def test_meera_transcript_keeps_duration_with_dizziness() -> None:
    state = Intake()
    prompt = say(state, "I have been feeling dizzy for a few days, and my vision is blurry.")
    assert state.symptoms == [
        Symptom(name="dizziness", duration="a few days"),
        Symptom(name="blurred vision"),
    ]
    assert prompt.field == "severity"
    assert "dizziness" in prompt.text


def test_already_answered_questions_are_skipped() -> None:
    state = Intake()
    prompt = say(state, "Headaches 3x/week for two days, severity 7/10 and dizziness for one hour.")
    assert state.symptoms == [
        Symptom(name="headache", duration="two days", severity=7, frequency_detail="3x/week"),
        Symptom(name="dizziness", duration="one hour"),
    ]
    assert prompt.field == "notes"
    assert say(state, "Skip").field == "severity"
    assert state.active == "dizziness"


@pytest.mark.parametrize("rating", ["7", "Seven", "7/10", "Seven out of ten", "7 out of 10"])
def test_severity_formats(rating: str) -> None:
    state = Intake()
    say(state, "I have a headache", "yesterday", rating)
    assert state.symptoms[0].severity == 7
    assert state.field == "frequency"


@pytest.mark.parametrize("rating", ["0", "11", "-1", "7.2", "seven or eight", "12/10", "not 7"])
def test_invalid_or_ambiguous_severity_asks_for_clarification(rating: str) -> None:
    state = Intake()
    say(state, "headache", "yesterday", rating)
    assert state.symptoms[0].severity is None
    assert state.field == "severity"
    prompt = say(state, rating)
    assert "Skip" in prompt.choices
    assert "staff" in prompt.text
    assert say(state, "Skip", "All the time").field == "notes"
    assert state.symptoms[0].frequency == "All the time"


def test_bounded_retries_and_skips_never_invent_facts() -> None:
    state = Intake()
    assert say(state, "headache", "hmm").field == "duration"
    assert "staff" in say(state, *(["unclear"] * 5)).text
    assert state.retries == 2
    prompt = say(state, *(["Skip"] * 11))
    assert prompt.field == "review"
    assert state.symptoms == [Symptom(name="headache")]
    assert state.name is None
    assert state.age is None


def test_correction_does_not_lose_pending_question() -> None:
    state = Intake()
    say(state, RAVI, "3x/week", "7", "two days", "no")
    assert state.field == "duration" and state.active == "dizziness"
    prompt = say(state, "Actually, my headache is a five.")
    assert prompt.field == "duration"
    assert state.active == "dizziness"
    assert state.symptoms[0].severity == 5
    assert state.symptoms[0].frequency_detail == "3x/week"
    assert state.symptoms[1].severity is None
    assert say(state, "Remove dizziness").field == "other_symptoms"
    assert len(state.symptoms) == 1


def test_review_edits_and_removal_before_confirmation() -> None:
    state = Intake()
    say(state, "Headaches and dizziness", *(["Skip"] * 8), "No", "Ravi", *(["Skip"] * 5))
    assert state.field == "review"
    assert say(state, "Edit", "Age", "35").field == "review"
    assert state.age == 35
    assert say(state, "Edit", "Headache", "Severity", "7").field == "review"
    assert state.symptoms[0].severity == 7
    assert say(state, "Edit", "Dizziness", "Remove").field == "review"
    assert [s.name for s in state.symptoms] == ["headache"]
    assert say(state, "Add a symptom", "dizzy").field == "duration"
    assert [s.name for s in state.symptoms] == ["headache", "dizziness"]


def test_removing_the_only_symptom_requires_new_observation() -> None:
    state = Intake()
    assert say(state, "headache", "Remove headache").field == "symptoms"
    assert state.symptoms == []
    assert say(state, "dizziness").field == "duration"


def test_later_symptom_does_not_overwrite_previous_answers() -> None:
    state = Intake()
    say(state, "I have a headache but no dizziness", "yesterday", "3", "Rarely", "No")
    assert [s.name for s in state.symptoms] == ["headache"]
    assert say(state, "Yes", "headache and dizziness").field == "duration"
    assert state.active == "dizziness"
    assert state.symptoms[0].severity == 3


def test_model_suggestions_require_confirmation() -> None:
    state = Intake()
    text = "I feel like the ground is moving"
    assert needs_extraction(state, text)
    prompt = advance(state, text, ["dizziness", "balance problems"])
    assert prompt.choices == ["dizziness", "balance problems", "Try again"]
    assert state.symptoms == []
    assert not needs_extraction(state, "dizziness")
    assert say(state, "dizziness").field == "duration"
    assert state.symptoms == [Symptom(name="dizziness")]


def test_model_is_not_asked_about_negative_or_personal_details() -> None:
    state = Intake()
    for text in ["No dizziness", "My mother had a headache", "My name is Ravi", "I am age 35"]:
        assert not needs_extraction(state, text)
        advance(state, text, ["dizziness"])
        assert not state.suggestions
        assert state.symptoms == []
    say(state, "headache", *(["Skip"] * 4), "No")
    for text in ["Ravi", "35", "male", "diabetes", "vitamins", "walking"]:
        assert not needs_extraction(state, text)
        say(state, text)
    assert state.field == "review"


def test_sessions_and_round_trip_are_independent() -> None:
    first, second = Intake(), Intake()
    say(first, RAVI, "Frequently")
    restored = Intake.model_validate_json(first.model_dump_json())
    assert say(restored, "7").field == "duration"
    assert first.field == "severity"
    assert second.field == "symptoms"
    assert second.symptoms == []


@pytest.mark.parametrize(
    "text",
    [
        "No spinning now",
        "My mother had an unusual sensation.",
        "I felt a buzzing sensation two years ago.",
        "I’m not sure what to say",
        "not sure",
        "my name is Ravi",
        "My medical history is complex",
    ],
)
def test_unreported_or_private_text_is_not_sent_for_suggestions(text: str) -> None:
    state = Intake()
    assert not needs_extraction(state, text)
    advance(state, text, ["dizziness"])
    assert state.suggestions == []
    assert state.symptoms == []


def test_correction_when_asked_for_another_symptom() -> None:
    state = Intake()
    say(state, "Headache", "three days", "7", "rarely", "no")
    assert state.field == "other_symptoms"
    assert say(state, "Actually my headache is a five").field == "other_symptoms"
    assert state.symptoms == [
        Symptom(name="headache", duration="three days", severity=5, frequency="Rarely")
    ]
    assert say(state, "Headache", "Headache and nausea").field == "duration"
    assert [s.name for s in state.symptoms] == ["headache", "nausea"]
    assert state.symptoms[0].severity == 5
