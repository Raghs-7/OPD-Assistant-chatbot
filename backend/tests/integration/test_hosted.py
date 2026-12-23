import json
import secrets
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import HttpUrl, SecretStr, ValidationError

from app.core.config import Settings
from app.main import create_app
from app.providers.extraction import HostedExtractor


def hosted(url="https://model.invalid/v1/chat/completions"):
    return Settings(
        provider="hosted",
        hosted_endpoint=HttpUrl(url),
        hosted_token=SecretStr(secrets.token_urlsafe(24)),
        hosted_model="synthetic",
    )


def test_external_consent_is_per_visit():
    class Capture:
        def __init__(self):
            self.messages = []

        async def suggest(self, text):
            self.messages.append(text)
            return ["dizziness"]

    adapter = Capture()
    phrase = "The ground is moving beneath me"
    with TestClient(create_app(hosted(), adapter)) as client:
        for opt_in in (False, True):
            begin = client.post(
                "/api/v1/sessions",
                json={"consent": True, "hosted_consent": opt_in, "interview": False},
            )
            headers = {"Authorization": "Bearer " + begin.json()["token"]}
            for text in ("Where is Neurology?", phrase, "I have slurred speech"):
                result = client.post(
                    "/api/v1/turns", headers=headers, json={"text": text, "turn_id": str(uuid4())}
                )
                assert result.status_code == 200
                if text == phrase:
                    assert ("dizziness" in result.json()["choices"]) == opt_in
            assert result.json()["urgent"]
            assert adapter.messages == ([phrase] if opt_in else [])


def test_refuse_insecure_or_credentialed_urls():
    for url in (
        "http://example.invalid",
        "https://example.invalid?secret=true",
        "https://user@example.invalid",
    ):
        with pytest.raises(ValidationError):
            hosted(url)
    with pytest.raises(ValidationError):
        Settings(provider="hosted")


async def test_hosted_schema_and_evidence_filter():
    settings = hosted()
    phrase = "the room moves"

    def response(request):
        body = json.loads(request.content)
        assert body["response_format"]["json_schema"]["strict"]
        assert body["messages"][-1]["content"] == phrase
        assert request.headers["Authorization"].startswith("Bearer ")
        model = {
            "symptoms": [
                {"label": "dizziness", "evidence": "room moves"},
                {"label": "headache", "evidence": "invented"},
            ]
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(model)}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
        provider = HostedExtractor(
            client, str(settings.hosted_endpoint), settings.hosted_model, settings.hosted_token, 1
        )
        assert await provider.suggest(phrase) == ["dizziness"]


def test_adaptive_interview_hosted_requires_consent_and_excludes_controls():
    class Capture:
        def __init__(self):
            self.answers = []

        async def read(self, text, topic, context):
            self.answers.append(text)
            return None

    reader = Capture()
    with TestClient(create_app(hosted(), reader=reader)) as client:
        for share in [False, True]:
            result = client.post(
                "/api/v1/sessions", json={"consent": True, "hosted_consent": share}
            )
            headers = {"Authorization": "Bearer " + result.json()["token"]}
            for text in (
                "I have headaches",
                "Where is Neurology?",
                "Review now",
                "My speech is slurred",
            ):
                result = client.post(
                    "/api/v1/turns", headers=headers, json={"text": text, "turn_id": str(uuid4())}
                )
                assert result.status_code == 200
            assert result.json()["urgent"]
            assert reader.answers == (["I have headaches"] if share else [])
