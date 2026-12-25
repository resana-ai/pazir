"""Private lists contain only filters and stay isolated by actor and tenant."""

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import set_tenant
from pazira_api.models.people import SavedHireView

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize("stage", ["probation", "draft"])
async def test_pin_lifetime(client: AsyncClient, app: FastAPI, act: Any, stage: str) -> None:
    path = "/v1/saved-hire-views"
    private = {
        "name": "Internal payroll",
        "filters": {
            "q": "Private search",
            "stage": stage,
            "readiness": "at_risk",
            "start_from": "2026-03-21",
        },
    }
    created = await client.post(path, json=private)
    assert created.status_code == 201, created.text
    key = created.json()["id"]
    views = (await client.get(path)).json()
    row = next(x for x in views if x["id"] == key)
    assert row["name"] == private["name"]
    assert {k: v for k, v in row["filters"].items() if v} == private["filters"]
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        pin = await session.get(SavedHireView, key)
        assert pin
        assert "Private search" not in pin.payload
        assert "Internal payroll" not in pin.payload
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "other")
        assert await session.get(SavedHireView, key) is None
    act("manager")
    other = await client.get(path)
    assert other.status_code == 200
    assert other.json() == []
    assert (await client.delete(path + "/" + key)).status_code == 404
    act(agent="copilot")
    assert (await client.get(path)).status_code == 403
    act()
    assert (await client.delete(path + "/" + key)).status_code == 204
    assert (await client.delete(path + "/" + key)).status_code == 404
    assert all(row["id"] != key for row in (await client.get(path)).json())


async def test_reject_private_or_invalid_filters(client: AsyncClient) -> None:
    for key in ("selected", "cursor", "owner", "status", "id", "stage", "readiness", "start_to"):
        result = await client.post(
            "/v1/saved-hire-views", json={"name": "Work", "filters": {key: "invalid"}}
        )
        assert result.status_code == 422, key
