import pytest

from app.services.safety import emergency_message


@pytest.mark.parametrize(
    "text",
    [
        "The worst headache I've ever had!",
        "I have a sudden severe headache.",
        "My head started hurting out of nowhere.",
        "It was a thunderclap headache.",
        "My headache started suddenly.",
        "Headache, sudden and intense.",
        "My mouth is drooping on the right.",
        "FACIAL DROOP",
        "One side of my face feels droopy.",
        "My smile looks uneven.",
        "My speech is suddenly slurred.",
        "My speech was slurred this morning but it's better now.",
        "I no longer have slurred speech.",
        "I'm slurring my words.",
        "My friend says I have slured spech.",
        "I’m having trouble speaking.",
        "I can’t get my words out.",
        "Sudden weakness on one side",
        "I have weakness on my left side.",
        "The right leg is weak.",
        "My left arm feels numb.",
        "I'm not able to move my left arm.",
        "Suddenly I have blurred vision.",
        "I suddenly can't see clearly.",
        "Sudden loss of balance",
        "I have no headache and sudden weakness.",
        "My vision suddenly got blurry.",
        "Loss of consciousness",
        "I lost consciousness for 5 seconds yesterday.",
        "I passed out a minute ago.",
        "I briefly blacked out but I feel fine now.",
        "I had a seizure.",
        "I'm not sure if I had a seizure.",
        "I had a siezure!",
        "I had a fit.",
        "My daughter is having a seizure now.",
        "I think I'm having a stroke",
        "I think it's a stroke.",
        "Could this be a stroke?",
        "Please call an ambulance.",
        "This is a medical emergency!",
        "Please dial 112",
    ],
)
def test_interrupts_screening_with_non_diagnostic_guidance(text: str) -> None:
    guidance = emergency_message(text)
    assert guidance is not None
    assert "emergency care now" in guidance.lower()
    assert "hospital staff" in guidance.lower()
    assert "stroke" not in guidance.lower()


@pytest.mark.parametrize(
    "text",
    [
        "I have been having frequent headaches and dizziness.",
        "I have been feeling dizzy for a few days, and my vision is blurry.",
        "I have a headache that did not start suddenly.",
        "The headache is not the worst ever.",
        "I do not have slurred speech.",
        "No seizures, loss of consciousness or facial drooping.",
        "I have never had a seizure.",
        "I didn't faint or lose consciousness.",
        "My left arm is not weak.",
        "My grandfather had a stroke.",
        "Family history of seizures.",
        "I had seizures as a child.",
        "I have a history of seizure disorder.",
        "I take medication for seizures.",
        "I had a seizure in 2019, but today I am dizzy.",
        "I passed out years ago.",
        "My dad suddenly lost consciousness 10 years ago.",
        "What is a seizure?",
        "Can you explain facial drooping?",
        "I can't see my appointment. Can you help?",
        "I can't speak English.",
        "I don't need an ambulance.",
        "Just a mild headache. No sudden symptoms.",
    ],
)
def test_denials_background_and_routine_reports_do_not_interrupt(text: str) -> None:
    assert emergency_message(text) is None


@pytest.mark.parametrize(
    ("active", "reply", "urgent"),
    [
        ("headache", "The worst ever.", True),
        ("headache", "It started suddenly.", True),
        ("headache", "This wasn't sudden.", False),
        ("headache", "Not the worst ever.", False),
        ("headache", "For 3 days, about 7/10.", False),
        ("headache", "The worst nausea I've ever had.", False),
        ("weakness", "Only on my right side.", True),
        ("numbness", "My left leg.", True),
        ("numbness", "Not on one side.", False),
        ("dizziness", "Abruptly last night.", True),
        ("fatigue", "It started suddenly.", False),
    ],
)
def test_contextual_followups(active: str, reply: str, urgent: bool) -> None:
    assert bool(emergency_message(reply, active_symptom=active)) is urgent
