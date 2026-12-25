"""Valkey away: what people do on the pages goes on and is still done once; reads of an assistant
go on; its change, which only the shared memory keeps from happening twice, is refused."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from pazira_api.domain.calendar import tehran_today

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture(autouse=True)
def nobody_there(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAZIRA_REDIS_URL", "redis://127.0.0.1:1/0")


async def test_the_page_goes_on_and_only_an_agents_change_is_refused(
    client: AsyncClient, act: Any
) -> None:
    async def tool(name: str, **arguments: Any) -> dict[str, Any]:
        answer = await client.post(
            "/mcp/",
            headers={"accept": "application/json, text/event-stream", "idempotency-key": "k1"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        assert answer.status_code == 200, answer.text
        return dict(answer.json()["result"])

    async def hires() -> int:
        listed = await client.get("/v1/new-hires")
        assert listed.status_code == 200, listed.text
        return int(listed.json()["total"])

    async def article() -> str:
        read = await client.get("/v1/knowledge")
        assert read.status_code == 200, read.text
        return str(read.text)

    act("owner")
    before = await hires()
    sent = {
        "name_fa": "نیلوفر رضایی",
        "mobile": "09121110022",
        "position_title": "حسابدار ارشد",
        "department": "مالی",
        "start_date": (tehran_today() + timedelta(days=20)).isoformat(),
        "employment_kind": "temporary",
        "manager_user_id": "manager",
    }
    keyed = {"idempotency-key": "p1"}
    first = await client.post("/v1/new-hires", json=sent, headers=keyed)
    assert first.is_success, first.text
    again = await client.post("/v1/new-hires", json=sent, headers=keyed)
    assert again.json() == first.json()
    assert await hires() == before + 1

    act("owner", agent="agent_1")
    assert not (await tool("list_new_hires")).get("isError")
    said = await tool(
        "save_handbook_article", article_id="leave", title="مرخصی آزمایشی", body="۲۶ روز در سال"
    )
    assert "nothing was done" in said["content"][0]["text"]
    act("owner")
    assert "مرخصی آزمایشی" not in await article()
