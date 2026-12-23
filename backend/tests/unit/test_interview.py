"""Behavioral checks for free-form answers and a non-diagnostic handoff."""

import json

import httpx
import pytest

from app.core.config import Settings
from app.providers.history import HistoryReader, Mention, Reading
from app.services.conversation import Intake
from app.services.interview.engine import respond
from app.services.interview.state import Interview
from app.services.reports import build_report


def fact(kind, text, concern=""):
    return Mention(kind=kind, text=text, concern=concern)


class Reader:
    def __init__(self, *facts, topic="none"):
        self.results = iter(facts)
        self.topic = topic
        self.calls = []

    async def read(self, text, topic, context):
        self.calls.append((text, topic, context))
        return Reading(facts=next(self.results), ask=self.topic)


@pytest.mark.parametrize("provider", ["llamacpp", "ollama", "hosted"])
async def test_compound_visit_is_rechecked_locally_only(provider):
    from pydantic import SecretStr

    calls = []
    visit = "I saw a specialist twice in Pune"
    tried = "she gave me two tablets"
    story = visit + " and " + tried

    def handle(request):
        body = json.loads(request.content)
        answer = json.loads(body["messages"][-1]["content"])["answer"]
        calls.append(answer)
        quote = fact("treatment", tried) if answer == tried else fact("visit", story)
        output = Reading(facts=[quote], ask="none").model_dump_json()
        msg = {"content": output}
        return httpx.Response(200, json={"message": msg, "choices": [{"message": msg}]})

    cfg = Settings(
        provider=provider,
        hosted_token=SecretStr("synthetic"),
        hosted_endpoint="https://model.invalid/v1/chat/completions",
        hosted_model="test",
    )
    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(handle)
    ) as client:
        result = await HistoryReader(client, cfg).read(story, "episode", "patient context")
        if provider == "hosted":
            assert calls == [story]
        else:
            assert calls == [story, tried]
            assert result.facts == [fact("visit", visit), fact("treatment", tried)]


async def test_every_story_turn_including_known_and_hindi_is_considered():
    case = Intake(interview=Interview())
    opening = "My head feels heavy. I have dizziness. I saw a doctor in Pune twice. I was given some tablets."
    medicine = "I think it was XN 16, but I'm not certain."
    effect = "चक्कर कम हुए लेकिन सिर अभी भी भारी था।"
    returned = "It started again about four days later."
    reader = Reader(
        [
            fact("complaint", "head feels heavy"),
            fact("complaint", "dizziness"),
            fact("visit", "saw a doctor in Pune twice"),
            fact("treatment", "given some tablets"),
        ],
        [fact("treatment", "XN 16")],
        [fact("response", effect, "dizziness")],
        [fact("recurrence", returned, "dizziness")],
    )
    assert "medicine name" in (await respond(case, opening, "en", reader)).text
    assert "changed" in (await respond(case, medicine, "en", reader)).text
    assert "फिर" in (await respond(case, effect, "hi", reader)).text
    next_question = await respond(case, returned, "en", reader)
    assert "tests or scans" in next_question.text
    assert len(reader.calls) == 4 and reader.calls[0][0] == opening
    assert "Pune" in reader.calls[1][2]
    assert "XN 16" in reader.calls[2][2]
    report = build_report(case)
    assert len(report.symptoms) == 1 and report.symptoms[0].name == "dizziness"
    assert report.symptoms[0].duration is None
    assert report.symptoms[0].frequency_detail is None
    saved = {item.kind: item for item in report.observations}
    assert "I think" in saved["treatment"].text
    for key in ["response", "recurrence"]:
        assert saved[key].concern == "dizziness"
        assert saved[key].treatment == saved["treatment"].text
    assert effect in saved["response"].text


@pytest.mark.parametrize(
    "answer",
    ["I took tablets for 5 days.", "I took 2 pills each morning.", "मैंने ३ दिन दवा ली।"],
)
async def test_tablet_count_and_course_length_are_not_medicine_strengths(answer):
    state = Intake(interview=Interview())
    reader = Reader([fact("treatment", answer)])
    await respond(state, answer, "en", reader)
    assert state.interview.topic == "medicine_name"
    await respond(state, "I think it was XN 16", "en", Reader([]))
    assert state.interview.topic == "response"


async def test_unknown_medicine_is_a_gap_not_a_loop():
    state = Intake(interview=Interview())
    answer = "At the clinic in Pune I got a tablet."
    reader = Reader([fact("treatment", "tablet")])
    result = await respond(state, answer, "en", reader)
    assert "medicine name" in result.text
    result = await respond(state, "I don't remember", "en", reader)
    assert "changed" in result.text
    assert "Name or dose" in build_report(state).clarify[0]
    assert len(reader.calls) == 1


@pytest.mark.parametrize(
    "text", ["No numbness, no dizziness.", "My mother gets headaches.", "My dad has numbness."]
)
async def test_model_cannot_turn_denials_or_family_context_into_presenting_symptoms(text):
    state = Intake(interview=Interview())
    reader = Reader([fact("complaint", text)])
    await respond(state, text, "en", reader)
    assert not state.symptoms and not state.interview.items("description")
    assert state.interview.topic == "reason"


@pytest.mark.parametrize(
    "text", ["What disease do I have?", "Should I take these tablets?", "Can you diagnose me?"]
)
async def test_no_diagnosis_or_prescription_and_no_change_to_facts(text):
    state = Intake(interview=Interview())
    saved = state.model_copy(deep=True)
    reply = await respond(state, text, "en", Reader())
    assert "doctor" in reply.text
    assert state == saved


async def test_visit_preparation_does_not_consume_pending_answer():
    state = Intake(interview=Interview())
    await respond(state, "My hands buzz", "en", None)
    saved = state.model_copy(deep=True)
    reply = await respond(state, "What should I bring?", "en", Reader())
    assert "medicine names" in reply.text and "already have" in reply.text
    assert saved == state


async def test_relevant_topic_can_override_fixed_order_and_skip_volunteered_history():
    state = Intake(interview=Interview())
    reader = Reader(
        [fact("complaint", "feel like I'm on a boat"), fact("history", "I had knee surgery.")],
        topic="impact",
    )
    reply = await respond(state, "I feel like I'm on a boat. I had knee surgery.", "en", reader)
    assert "daily life" in reply.text
    assert "history" in state.interview.handled
    assert state.history == "I had knee surgery."
    assert "boat" in state.interview.items("description")[0]


async def test_volunteered_history_before_advice_request_survives():
    state = Intake(interview=Interview())
    reader = Reader([fact("complaint", "headache")])
    prompt = await respond(state, "I have a headache. What medicine should I take?", "en", reader)
    assert "ask them" in prompt.text and "headache" in prompt.text
    assert reader.calls[0][0] == "I have a headache."
    assert state.symptoms[0].name == "headache"
    assert "medicine" not in str(build_report(state).model_dump())


async def test_prior_care_denial_does_not_prompt_for_location():
    state = Intake(interview=Interview())
    answer = "My palms feel hot. I have never visited a doctor about this."
    reader = Reader([fact("complaint", "palms feel hot"), fact("visit", "visited a doctor")])
    await respond(state, answer, "en", reader)
    assert "visit" in state.interview.denied
    assert not state.interview.topic.startswith("visit")
