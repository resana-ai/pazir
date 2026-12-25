"""The onboarding copilot: the handbook HR writes, Ask Pazira in the portal, and welcome kits.

Core's AI layer ranks the handbook and runs the prompts. The suite's Core has no language model
unless ``OPENROUTER_API_KEY`` is set: then the answers are the closest handbook passages, which is
what a new hire sees when no model answers. The model's own answer (grounding, sources, the
confidence flag) is tested with a stand-in model in tests/unit/test_copilot.py.
"""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PARKING = {
    "title": "پارکینگ و رفت‌وآمد",
    "body": "Parking is in the basement of the Vanak office. Ask reception for a parking card "
    "on your first day. Shuttle buses leave Tajrish metro at 8:10.",
}
LAPTOP = {
    "title": "Laptop and accounts",
    "body": "IT prepares your laptop and email account before day one. Bring your national ID.",
}


async def test_hr_writes_the_handbook_and_new_hires_get_answers_from_it(scenario: Any) -> None:
    await scenario.setup_org()
    client = scenario.client
    scenario.hr()
    for article_id, article in (("parking", PARKING), ("laptop", LAPTOP)):
        res = await client.put(f"/v1/knowledge/{article_id}", json=article)
        assert res.status_code == 200, res.text
        assert "indexed" not in res.json()
    listed = await client.get("/v1/knowledge")
    assert [a["id"] for a in listed.json()["items"]] == ["laptop", "parking"]
    bad_id = await client.put("/v1/knowledge/Not An Id", json=PARKING)
    assert bad_id.status_code == 422

    scenario.as_user("usr_manager")
    assert (await client.get("/v1/knowledge")).status_code == 403

    hire = await scenario.create_hire()
    await scenario.invite_and_claim(hire["id"])
    scenario.new_hire()
    answer = await client.post("/v1/portal/ask", json={"question": "where is the parking card?"})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["found"] is True
    assert body["sources"] == [{"id": "parking", "title": PARKING["title"]}]
    if body["ai"]:
        assert body["answer"]
    else:  # no model answered: the closest passage is what the new hire reads
        assert body["answer"] is None
        assert "basement" in body["passages"][0]["text"]
    nothing = (await client.post("/v1/portal/ask", json={"question": "salary advance"})).json()
    assert nothing == {"answer": None, "found": False, "ai": False, "sources": [], "passages": []}
    # Persian questions find Persian articles too
    persian = (await client.post("/v1/portal/ask", json={"question": "پارکینگ کجاست؟"})).json()
    assert [s["id"] for s in persian["sources"]] == ["parking"]

    scenario.hr()
    assert (await client.delete("/v1/knowledge/parking")).status_code == 204
    assert (await client.delete("/v1/knowledge/parking")).status_code == 404
    scenario.new_hire()
    gone = (await client.post("/v1/portal/ask", json={"question": "parking card"})).json()
    assert gone["sources"] == []


async def test_hr_gets_a_welcome_kit_draft_for_a_new_hire(scenario: Any) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    scenario.hr()
    kit = await scenario.client.post(f"/v1/new-hires/{hire['id']}/welcome-kit")
    assert kit.status_code == 200, kit.text
    data = kit.json()
    assert data["message_fa"]
    if not data["ai"]:  # the plain greeting that stands in when no model answers
        assert data["message_fa"].startswith("نیلوفر")
        assert data["first_week"] == []
    scenario.as_user("usr_manager")
    refused = await scenario.client.post(f"/v1/new-hires/{hire['id']}/welcome-kit")
    assert refused.status_code == 403


async def test_agents_ask_the_handbook_through_mcp(
    scenario: Any, as_user: Callable[..., Any], client: AsyncClient
) -> None:
    await scenario.setup_org()
    scenario.hr()
    written = await client.put("/v1/knowledge/parking", json=PARKING)
    assert written.status_code == 200, written.text

    async def ask(question: str, scope: str = "pazira.settings:read") -> dict[str, Any]:
        as_user("usr_hr", scopes=frozenset({scope}), agent=True)
        res = await client.post(
            "/mcp/",
            headers={
                "accept": "application/json, text/event-stream",
                "content-type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "ask_handbook",
                    "arguments": {"question": question, "locale": "en"},
                },
            },
        )
        assert res.status_code == 200, res.text
        result: dict[str, Any] = res.json()["result"]
        return result

    found = (await ask("where is the parking card?"))["structuredContent"]
    assert found["found"] is True
    assert found["sources"] == [{"id": "parking", "title": PARKING["title"]}]
    unknown = (await ask("salary advance policy"))["structuredContent"]
    assert unknown["found"] is False
    assert unknown["answer"] is None
    assert (await ask("parking", scope="pazira.new_hires:read"))["isError"] is True
