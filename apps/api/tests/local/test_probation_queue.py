"""Review queues must filter by visibility before counting, ordering and paging."""

import secrets
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models import NewHire, ProbationReview, Task

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"
ENDPOINT = "/v1/probation-reviews"


async def queue(app: FastAPI, marker: str) -> list[str]:
    today = tehran_today()
    expected: list[tuple[Any, str]] = []
    for tenant, count in [(ORG, 240), ("org_unrelated", 1)]:
        async with app.state.sessionmaker() as session, session.begin():
            await set_tenant(session, tenant)
            for n in range(count):
                # The newest 105 hires don't match. Records 130–134 vary one filter at a time.
                hire = NewHire(
                    id=new_id("nh"),
                    tenant_id=tenant,
                    name_fa=f"آرش میرزایی‌نژاد {n:03d}" if n < 135 else f"همکار {n}",
                    name_search="",
                    mobile_cipher="x",
                    mobile_key=f"{marker}{n}",
                    mobile_masked="0912***0000",
                    position_title="سرآشپز شیفت ۲" if n < 135 else "فروشنده",
                    department=marker,
                    start_date=today - timedelta(days=50),
                    manager_user_id="colleague" if n == 130 else "manager",
                    status="invited",
                )
                due = today + timedelta(days=40 if n == 132 else n % 5)
                state = {131: "scheduled", 133: "cancelled", 134: "decided"}.get(n, "open")
                review = ProbationReview(
                    id=new_id("prb"),
                    tenant_id=tenant,
                    new_hire_id=hire.id,
                    contract_id=new_id("ctr"),
                    due_date=due,
                    status=state,
                    form={"private": "never-search-forms"},
                    decision_note_cipher="never-search-notes",
                )
                session.add_all([hire, review])
                session.add(
                    Task(
                        id=new_id("tsk"),
                        tenant_id=tenant,
                        new_hire_id=hire.id,
                        title_en="Confirm",
                        title_fa="تأیید",
                        owner_role="manager",
                        assignee_user_id="manager" if n < 129 else "colleague",
                        active=True,
                    )
                )
                if tenant == ORG and n < 130:
                    expected.append((due, review.id))
    return [rid for _, rid in sorted(expected)]


async def test_probation_queue_pages_and_permissions(
    app: FastAPI, client: AsyncClient, act: Any
) -> None:
    marker = secrets.token_hex(5)
    expected = await queue(app, marker)
    filters = {"q": f"ميرزايي نژاد شیفت 2 {marker}", "status": "open", "due_within_days": 7}

    async def page(**params: Any) -> dict[str, Any]:
        result = await client.get(ENDPOINT, params=params)
        assert result.status_code == 200, result.text
        assert "never-search" not in result.text
        return dict(result.json())

    assert (await page(offset=0, **filters))["total"] == 131
    act("manager")
    seen = []
    for offset in range(0, 141, 20):
        result = await page(offset=offset, limit=20, **filters)
        assert result["total"] == 130
        assert result["next_cursor"] is None
        for record in result["items"]:
            assert record["hire_name"].startswith("آرش")
            seen.append(record["id"])
    assert seen == expected
    assert (await page(offset=0, q="never-search-forms"))["total"] == 0
    assert (await page(offset=0, q="never-search-notes"))["total"] == 0
    first = await page(limit=100, **filters)
    last = await page(limit=100, cursor=first["next_cursor"], **filters)
    assert {i["id"] for i in first["items"] + last["items"]} == set(expected)
    for invalid in (
        {"q": "a" * 121},
        {"q": "a\x00"},
        {"offset": -1},
        {"cursor": first["next_cursor"], "offset": 0},
    ):
        assert (await client.get(ENDPOINT, params=invalid)).status_code == 422

    tasks = await client.get(
        "/v1/tasks",
        params={"mine": True, "status": "pending", "limit": 1, "include_total": True},
    )
    assert tasks.status_code == 200, tasks.text
    assert tasks.json()["total"] == 129
    assert len(tasks.json()["items"]) == 1

    response = await client.post(
        "/mcp/",
        headers={"accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "list_probation_reviews",
                "arguments": {**filters, "status": ["open"], "limit": 100},
            },
        },
    )
    result = response.json()["result"]
    assert not result.get("isError"), result
    found = result["structuredContent"]["items"]
    assert len(found) == 100
    assert {i["probation_review_id"] for i in found} <= set(expected)
