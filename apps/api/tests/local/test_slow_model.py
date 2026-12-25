"""A model that never answers takes nothing away: the handbook's own words still come back."""

import asyncio
import time
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.mcp import tools

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_the_handbook_answers_with_its_passages_when_the_model_is_silent(
    client: AsyncClient, app: FastAPI, act: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def silent(**_: Any) -> dict[str, Any]:
        await asyncio.sleep(3600)
        return {}

    monkeypatch.setattr(app.state.platform, "run_prompt", silent, raising=False)
    monkeypatch.setattr(app.state.platform, "rank_documents", silent, raising=False)
    monkeypatch.setattr(tools, "HANDBOOK_WAIT", 0.2)
    act("owner")
    saved = await client.put(
        "/v1/knowledge/parking",
        json={"title": "Parking card", "body": "The parking card is at the basement desk."},
    )
    assert saved.is_success, saved.text
    act("owner", agent="agent_slow")
    started = time.monotonic()
    answer = await client.post(
        "/mcp/",
        headers={"accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "ask_handbook",
                "arguments": {"question": "where is the parking card?", "locale": "en"},
            },
        },
    )
    said = answer.json()["result"]["structuredContent"]
    assert time.monotonic() - started < 5
    assert said["found"] is True
    assert said["ai"] is False
    assert said["answer"] is None
    assert "basement desk" in said["passages"][0]["text"]
    assert "no answer in time" in said["missing"]
