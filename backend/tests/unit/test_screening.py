import pytest

from app.services.screening import extract_symptoms, iter_mentions, mentioned_symptoms
from app.services.screening.context import allows_suggestion
from app.services.screening.en import SYMPTOMS


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I have been having frequent headaches and dizziness.", ["headache", "dizziness"]),
        (
            "I have been feeling dizzy for a few days, and my vision is blurry.",
            ["dizziness", "blurred vision"],
        ),
        ("I feel DIZZY, then I get a head ache and vertigo.", ["dizziness", "headache"]),
        ("My head hurts and the room is spinning.", ["headache", "dizziness"]),
        ("I have numbness, tingling and pins and needles.", ["numbness", "tingling"]),
        ("My hands are shaking and my vision gets blurry.", ["tremor", "blurred vision"]),
        ("I am light-headed with a pounding headache.", ["dizziness", "headache"]),
        ("I feel like I'm going to throw up.", ["nausea"]),
        ("I have a headache, no nausea or vomiting.", ["headache"]),
        ("I deny headache, dizziness and weakness.", []),
        ("I don't have a headache but my eyes are blurry.", ["blurred vision"]),
        ("Not headaches, I meant dizziness.", ["dizziness"]),
        ("I’m not dizzy and have numb hands.", ["numbness"]),
        ("I have no headache. My head is hurting now.", ["headache"]),
        ("My dad had tremors and my mother had migraines. I feel tired.", ["fatigue"]),
        ("I had a headache last year, but I am dizzy today.", ["dizziness"]),
        ("I have a history of seizures and currently feel dizzy.", ["dizziness"]),
        ("I have had headaches since childhood.", ["headache"]),
        ("I no longer have headaches.", []),
        ("I take anti-seizure tablets.", []),
        ("What is a migraine?", []),
        ("My appointment number is 17.", []),
        ("Unrelated: dizzyingly headachesome weaknessless numbskull.", []),
        ("", []),
    ],
)
def test_extracts_affirmed_symptoms_in_mention_order(text: str, expected: list[str]) -> None:
    assert extract_symptoms(text) == expected


def test_canonical_names_round_trip_for_provider_validation() -> None:
    for label in SYMPTOMS:
        assert extract_symptoms(label) == [label]


def test_offsets_for_corrections_preserve_original_patient_words() -> None:
    text = "I’m not dizzy, but I have HEAD ACHES, and the dizziness is gone."
    assert [(label, text[start:end]) for label, start, end in iter_mentions(text)] == [
        ("dizziness", "dizzy"),
        ("headache", "HEAD ACHES"),
        ("dizziness", "dizziness"),
    ]
    assert mentioned_symptoms(text) == ["dizziness", "headache"]


@pytest.mark.parametrize(
    "text",
    [
        "I don't have this.",
        "My grandmother had these problems.",
        "They happened years ago.",
        "What is a tremor?",
    ],
)
def test_clarify_negative_or_background_text_instead_of_suggesting_symptoms(text: str) -> None:
    assert not allows_suggestion(text)
    assert allows_suggestion("It feels as though my surroundings are swaying.")
