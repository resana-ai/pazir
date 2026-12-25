"""Concurrent administrative changes must respect the organisation's current plan."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response

from pazira_api.db import set_tenant
from pazira_api.models import TemplateVersion
from pazira_api.platform.models import Entitlements
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_signatories_replace_as_a_set(
    client: AsyncClient, core: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = "/v1/settings/signatories"

    def body(*ids: str) -> dict[str, Any]:
        return {"items": [{"user_id": key, "title": "مدیر"} for key in ids]}

    first = await client.put(path, json=body("owner"))
    assert first.status_code == 200, first.text
    core.sent.clear()
    for ids in [("manager", "stranger"), ("manager", "manager")]:
        bad = await client.put(path, json=body(*ids))
        assert bad.status_code == 422, bad.text
    assert not [name for name, _ in core.sent if name in {"authz_delete", "authz_write"}]
    assert (await client.get(path)).json()["items"][0]["user_id"] == "owner"

    cap = 0

    async def plan(_: str) -> Entitlements:
        return Entitlements(plan="pazira-local", limits={"signatories": cap})

    monkeypatch.setattr(core, "entitlements", plan)
    assert (await client.put(path, json=body("manager"))).status_code == 403
    cap = 1
    results = await asyncio.gather(
        client.put(path, json=body("manager")),
        client.put(path, json=body("colleague")),
    )
    assert [r.status_code for r in results] == [200, 200]
    rows = (await client.get(path)).json()["items"]
    assert len(rows) == 1
    assert rows[0]["user_id"] in {"manager", "colleague"}


async def test_bulk_confirmation_rechecks_plan_and_reserves_one_queue(
    client: AsyncClient, core: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    cap = 1

    async def plan(_: str) -> Entitlements:
        return Entitlements(plan="pazira-local", limits={"bulk_send_max": cap})

    monkeypatch.setattr(core, "entitlements", plan)
    path = "/v1/contracts/bulk-send"
    previews = []
    for n in range(2):
        # Missing targets are always skipped. This test only exercises the confirmation queue.
        result = await client.post(path, json={"contract_ids": [f"ctr_missing_{n}"]})
        assert result.status_code == 201, result.text
        previews.append(result.json())

    async def confirm(batch: dict[str, Any]) -> Response:
        return await client.post(
            f"{path}/{batch['id']}/confirm", json={"preview_sha256": batch["preview_sha256"]}
        )

    cap = 0
    assert (await confirm(previews[0])).status_code == 403
    cap = 1
    results = await asyncio.gather(*(confirm(batch) for batch in previews))
    assert sorted(r.status_code for r in results) == [200, 409]


async def test_one_template_seat_and_one_open_draft(
    client: AsyncClient,
    app: FastAPI,
    now_as: dict[str, Principal],
    core: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actor = now_as["now"]
    now_as["now"] = replace(actor, scopes=actor.scopes | {"pazira.templates:write"})
    path = "/v1/contract-templates"
    templates = (await client.get(path)).json()["items"]
    base = next(row for row in templates if row["base"] and row["kind"] == "temporary")
    used = sum(not row["base"] for row in templates)

    async def plan(_: str) -> Entitlements:
        return Entitlements(plan="pazira-local", limits={"custom_templates": used + 1})

    monkeypatch.setattr(core, "entitlements", plan)
    body = {"base_template_id": base["id"]}
    copies = await asyncio.gather(client.post(path, json=body), client.post(path, json=body))
    assert sorted(r.status_code for r in copies) == [201, 403], [r.text for r in copies]
    template = next(r.json() for r in copies if r.is_success)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        previous = await session.get_one(TemplateVersion, template["versions"][0]["id"])
        previous.status = "retired"
    drafts = f"{path}/{template['id']}/versions"
    responses = await asyncio.gather(client.post(drafts), client.post(drafts))
    assert sorted(r.status_code for r in responses) == [201, 409], [r.text for r in responses]
