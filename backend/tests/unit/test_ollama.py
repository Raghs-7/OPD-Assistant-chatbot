import asyncio
import json

import httpx
import pytest

from app.providers.extraction import OllamaExtractor


async def test_local_structured_extraction():
    calls = []

    def respond(request):
        body = json.loads(request.content)
        assert body["format"]["type"] == "object"
        assert body["stream"] is False and body["model"] == "test"
        calls.append(body["messages"][-1]["content"])
        if len(calls) == 1:
            return httpx.Response(200, json={"message": {"content": "invalid JSON"}})
        payload = {
            "symptoms": [
                {"label": "dizziness", "evidence": "spinning"},
                {"label": "headache", "evidence": "invented"},
                {"label": "unsupported diagnosis", "evidence": "spinning"},
            ]
        }
        return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

    async with httpx.AsyncClient(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        extractor = OllamaExtractor(client, "test", 1)
        assert await extractor.suggest("Everything is spinning") == ["dizziness"]
        assert calls == ["Everything is spinning"] * 2


@pytest.mark.parametrize("failure", ["timeout", "network", "missing", "invalid"])
async def test_outages_fall_back_without_unbounded_retries(failure):
    calls = 0

    async def respond(request):
        nonlocal calls
        calls += 1
        if failure == "timeout":
            await asyncio.sleep(1)
        if failure == "network":
            raise httpx.ConnectError("offline")
        if failure == "missing":
            return httpx.Response(404)
        return httpx.Response(200, json={"message": {"content": "not a valid response"}})

    async with httpx.AsyncClient(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        assert await OllamaExtractor(client, "test", 0.04).suggest("unclear") == []
        assert calls == (2 if failure == "invalid" else 1)
