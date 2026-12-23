import json
import secrets

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.providers.history import HistoryReader, supported


def test_evidence_only_no_invented_medicine_diagnosis_or_question():
    phrase = "The soles of my feet buzz"
    answer = json.dumps(
        {
            "facts": [
                {"kind": "complaint", "text": "feet BUZZ", "concern": ""},
                {"kind": "treatment", "text": "invented prescription", "concern": ""},
            ],
            "ask": "course",
        }
    )
    result = supported(answer, phrase)
    assert [x.text for x in result.facts] == ["feet buzz"]
    for patch in [
        {"diagnosis": "a prediction"},
        {"ask": "Take a tablet"},
        {"facts": [{"kind": "diagnosis", "text": "feet", "concern": ""}]},
        {"facts": [{"kind": "response", "text": "feet", "concern": "", "advice": "x"}]},
    ]:
        with pytest.raises(ValidationError):
            supported(json.dumps({**json.loads(answer), **patch}), phrase)


@pytest.mark.parametrize("provider", ["ollama", "llamacpp", "hosted"])
async def test_structured_reader_context_and_consent_boundary(provider):
    config = Settings(
        provider=provider,
        hosted_token=SecretStr(secrets.token_urlsafe(16)),
        hosted_endpoint="https://model.invalid/v1/chat/completions",
        hosted_model="demo",
    )
    phrase, previous = "पिछले हफ़्ते", "clinic in Pune"

    def check(request):
        payload = json.loads(request.content)
        data = json.loads(payload["messages"][-1]["content"])
        assert data["answer"] == phrase and data["question_topic"] == "visit"
        assert (data.get("previous") == previous) == (provider != "hosted")
        assert ("Authorization" in request.headers) == (provider == "hosted")
        fact = {"kind": "visit", "text": phrase, "concern": ""}
        message = {"content": json.dumps({"facts": [fact], "ask": "test"})}
        if provider == "ollama":
            assert payload["format"]["additionalProperties"] is False
            return httpx.Response(200, json={"message": message})
        assert payload["response_format"]["json_schema"]["strict"]
        return httpx.Response(200, json={"choices": [{"message": message}]})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(check)
    ) as client:
        result = await HistoryReader(client, config).read(phrase, "visit", previous)
    assert result.facts[0].text == phrase


@pytest.mark.parametrize(
    "status,body", [(503, {}), (200, {}), (200, {"message": {"content": "not JSON"}})]
)
async def test_service_failure_is_distinct_from_an_empty_answer(status, body):
    async with httpx.AsyncClient(
        base_url="http://localhost",
        transport=httpx.MockTransport(lambda _: httpx.Response(status, json=body)),
    ) as client:
        reader = HistoryReader(client, Settings(provider="ollama"))
        assert await reader.read("A sensation", "symptoms", "") is None
