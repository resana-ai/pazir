"""Tenant operations and their replay receipts survive process-local state loss together."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import APIRouter, FastAPI
from httpx import AsyncClient
from sqlalchemy import event, select

from pazira_api.api.v1._shared import NewHiresRead, PortalWrite
from pazira_api.db import tenant_session
from pazira_api.domain.calendar import tehran_today
from pazira_api.idempotency import IdempotentRoute, MemoryStore
from pazira_api.ids import new_id
from pazira_api.models import HttpReceipt, NewHire
from pazira_api.security import Principal
from pazira_api.services import privacy

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def identity(now_as: dict[str, Principal]) -> str:
    org = "org_" + uuid4().hex[:16]
    now_as["now"] = replace(now_as["now"], org_id=org)
    return org


async def test_receipt_is_encrypted_and_rechecks_authority(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal]
) -> None:
    org = identity(now_as)
    key = uuid4().hex
    path = "/v1/new-hires"
    data = {
        "name_fa": "نسترن آزمایشی",
        "mobile": "09121110022",
        "position_title": "حسابدار ارشد",
        "start_date": (tehran_today() + timedelta(days=15)).isoformat(),
        "employment_kind": "temporary",
        "manager_user_id": "manager",
    }
    headers = {"Idempotency-Key": key}
    response = await client.post(path, headers=headers, json=data)
    assert response.status_code == 201, response.text
    async with tenant_session(app.state.sessionmaker, org) as session:
        [saved] = (await session.scalars(select(HttpReceipt))).all()
        assert saved.payload is not None
        assert response.json()["id"] not in saved.payload
        assert all(value not in saved.payload for value in (key, data["name_fa"], data["mobile"]))
    async with tenant_session(app.state.sessionmaker, "other") as session:
        assert await session.get(HttpReceipt, saved.id) is None
    # Simulate a fresh API process and a newly issued access token for the same subject.
    app.state.idempotency = MemoryStore()
    headers["Authorization"] = "Bearer refreshed"
    repeated = await client.post(path, headers=headers, json=data)
    assert repeated.status_code == 201
    assert repeated.headers["Idempotent-Replayed"] == "true"
    assert repeated.headers["Location"] == response.headers["Location"]
    assert repeated.json() == response.json()
    changed = await client.post(path, headers=headers, json={**data, "name_fa": "پریا بررسی"})
    assert changed.status_code == 422
    assert (await client.post(path + "?extra=1", headers=headers, json=data)).status_code == 422
    who = now_as["now"]
    now_as["now"] = replace(who, scopes=who.scopes - {"pazira.new_hires:write"})
    denied = await client.post(path, headers=headers, json=data)
    assert denied.status_code == 403
    assert data["name_fa"] not in denied.text
    now_as["now"] = replace(who, scopes=who.scopes | {"different_permission"})
    assert (await client.post(path, headers=headers, json=data)).status_code == 403
    async with tenant_session(app.state.sessionmaker, org) as session:
        assert list(await session.scalars(select(NewHire.id))) == [response.json()["id"]]

    now_as["now"] = who
    pin = "/v1/saved-hire-views"
    pin_data = {"name": "Ready", "filters": {"readiness": "ready"}}
    pin_key = {"Idempotency-Key": uuid4().hex}
    pinned = await client.post(pin, headers=pin_key, json=pin_data)
    assert pinned.status_code == 201
    router = APIRouter()

    @router.delete("/v1/_erase")
    async def erase(ctx: NewHiresRead) -> dict[str, Any]:
        hire = await ctx.session.get_one(NewHire, response.json()["id"])
        return await privacy.erase_hire(ctx, hire, full=True)

    app.include_router(router)
    assert (await client.delete("/v1/_erase")).json()["status"] == "erased"
    for lang, expected in (("en", "Refresh"), ("fa", "به‌روز")):
        after = await client.post(path, headers={**headers, "Accept-Language": lang}, json=data)
        assert after.status_code == 409
        assert after.json()["code"] == "receipt_redacted"
        assert after.json()["refresh_required"] is True
        assert expected in after.json()["title"]
        assert data["name_fa"] not in after.text
    safe = await client.post(pin, headers=pin_key, json=pin_data)
    assert safe.headers["Idempotent-Replayed"] == "true"
    assert safe.json() == pinned.json()
    async with tenant_session(app.state.sessionmaker, org) as session:
        assert (await session.get_one(HttpReceipt, saved.id)).payload is None
        assert not (await session.scalars(select(NewHire.id))).all()


async def test_receipt_storage_failure_is_atomic(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal]
) -> None:
    org = identity(now_as)
    path = "/v1/saved-hire-views"
    data = {"name": "Work list", "filters": {"stage": "invited"}}
    headers = {"Idempotency-Key": uuid4().hex}
    async with app.state.sessionmaker() as session:
        engine = session.get_bind()

    def fail(_: Any, __: Any, statement: str, *args: Any) -> None:
        if statement.startswith("INSERT") and "http_receipts" in statement:
            raise RuntimeError("receipt unavailable")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="receipt unavailable"):
            await client.post(path, headers=headers, json=data)
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert (await client.get(path)).json() == []
    async with tenant_session(app.state.sessionmaker, org) as session:
        assert not (await session.scalars(select(HttpReceipt.id))).all()
    assert (await client.post(path, headers=headers, json=data)).status_code == 201
    assert len((await client.get(path)).json()) == 1


async def test_parallel_requests_and_expiry(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal]
) -> None:
    identity(now_as)
    now = datetime.now(UTC)
    app.state.clock = lambda: now
    router = APIRouter(route_class=IdempotentRoute)
    entered, finish = asyncio.Event(), asyncio.Event()
    calls: list[str] = []

    @router.post("/v1/_hold")
    async def hold(ctx: NewHiresRead) -> dict[str, int]:
        calls.append(ctx.actor)
        entered.set()
        await finish.wait()
        return {"count": len(calls)}

    app.include_router(router)
    key = {"Idempotency-Key": uuid4().hex}
    path = "/v1/_hold"
    current = asyncio.create_task(client.post(path, headers=key))
    try:
        await asyncio.wait_for(entered.wait(), timeout=6)
        other = await asyncio.wait_for(client.post(path, headers=key), timeout=3)
        assert other.status_code == 409
    finally:
        finish.set()
        one = await current
    assert one.json() == {"count": 1}
    assert (await client.post(path, headers=key)).json() == one.json()
    now += timedelta(hours=25)
    assert (await client.post(path, headers=key)).json() == {"count": 2}


async def test_portal_replay_checks_current_consent(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal]
) -> None:
    org = identity(now_as)
    who = now_as["now"]
    now_as["now"] = replace(who, scopes=who.scopes | {"pazira.portal:write"})
    now = datetime.now(UTC)
    hire_id = new_id("nh")
    async with tenant_session(app.state.sessionmaker, org) as session:
        session.add(
            NewHire(
                id=hire_id,
                tenant_id=org,
                resana_user_id=who.sub,
                name_fa="نام تست",
                name_search="",
                mobile_cipher="x",
                mobile_key=uuid4().hex,
                mobile_masked="***",
                position_title="مهندس",
                start_date=now.date(),
                status="invited",
                claimed_at=now,
                consented_at=now,
            )
        )
    router = APIRouter(route_class=IdempotentRoute)
    path = "/v1/_my_record"

    @router.post(path)
    async def personal(ctx: PortalWrite) -> dict[str, str]:
        return {"mine": ctx.new_hire_id}

    app.include_router(router)
    key = {"Idempotency-Key": uuid4().hex}
    assert (await client.post(path, headers=key)).json() == {"mine": hire_id}
    again = await client.post(path, headers=key)
    assert again.headers["Idempotent-Replayed"] == "true"
    async with tenant_session(app.state.sessionmaker, org) as session:
        hire = await session.get_one(NewHire, hire_id)
        hire.consented_at = None
    denied = await client.post(path, headers=key)
    assert denied.status_code == 403
    assert hire_id not in denied.text
