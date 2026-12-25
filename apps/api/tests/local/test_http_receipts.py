"""Retries at the HTTP boundary, including a lost Redis reservation."""

import asyncio
import os
from typing import cast
from uuid import uuid4

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from redis.asyncio import Redis

from pazira_api.idempotency import IdempotentRoute, RedisStore

pytestmark = pytest.mark.anyio


async def test_lost_reservation_does_not_authorize_the_second_caller() -> None:
    class Released:
        async def set(self, *_: object, **__: object) -> bool:
            return False

        async def get(self, *_: object) -> None:
            return None

    existing = await RedisStore(cast(Redis, Released())).reserve("key", "first")
    assert existing == {"fingerprint": "first", "status": "__pending__"}


async def test_http_retry(app: FastAPI, client: httpx.AsyncClient) -> None:
    await check_receipts(app, client)


async def test_http_retry_on_valkey(app: FastAPI, client: httpx.AsyncClient) -> None:
    port = os.environ.get("PAZIRA_TEST_VALKEY_PORT")
    if not port:
        pytest.skip("Requires a disposable Valkey instance on loopback")
    async with Redis(host="127.0.0.1", port=int(port)) as redis:
        app.state.idempotency = RedisStore(redis)
        await check_receipts(app, client)


async def check_receipts(app: FastAPI, client: httpx.AsyncClient) -> None:
    router = APIRouter(route_class=IdempotentRoute)
    entered, finish = asyncio.Event(), asyncio.Event()
    writes: list[str] = []

    @router.post("/v1/_receipt", status_code=201)
    async def create(note: dict[str, str], recipient: str) -> dict[str, str]:
        writes.append(recipient)
        entered.set()
        await finish.wait()
        return note

    app.include_router(router)
    headers = {"Idempotency-Key": str(uuid4())}
    path = "/v1/_receipt?recipient=one"
    assert (await client.post(path, headers=headers)).status_code == 422

    async def send(url: str = path) -> httpx.Response:
        return await client.post(url, headers=headers, json={"note": "درخواست"})

    first = asyncio.create_task(send())
    try:
        await asyncio.wait_for(entered.wait(), timeout=10)
        assert (await send()).status_code == 409
        assert (await send("/v1/_receipt?recipient=two")).status_code == 422
    finally:
        finish.set()
    response = await first
    replay = await send()
    assert response.status_code == replay.status_code == 201
    assert response.json() == replay.json()
    assert replay.headers["idempotent-replayed"] == "true"
    assert writes == ["one"]
