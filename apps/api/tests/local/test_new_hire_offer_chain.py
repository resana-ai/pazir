"""Exercise the same immediate follow-up as the draft-to-offer workflow."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Headers, Response
from starlette.types import Message, Receive, Scope, Send

from pazira_api.domain.calendar import tehran_today

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize("keyed", [False, True], ids=["demo", "idempotent"])
async def test_follow_location_to_offer_when_hire_creation_succeeds(
    app: FastAPI, client: AsyncClient, keyed: bool
) -> None:
    data = {
        "name_fa": "پریا آزمایشی",
        "mobile": "09121110022",
        "position_title": "Designer",
        "start_date": (tehran_today() + timedelta(days=15)).isoformat(),
        "manager_user_id": "manager",
    }
    headers = {"Idempotency-Key": uuid4().hex} if keyed else {}
    offers: list[Response] = []

    async def observe(scope: Scope, receive: Receive, send: Send) -> None:
        async def publish(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 201:
                location = Headers(message["headers"])["location"]
                offers.append(await client.post(f"{location}/offers", json={}))
            await send(message)

        await app(scope, receive, publish)

    async with AsyncClient(
        transport=ASGITransport(app=observe), base_url=client.base_url, headers=client.headers
    ) as hr:
        created = await hr.post("/v1/new-hires", json=data, headers=headers)
    assert created.status_code == 201
    assert created.headers["location"] == "/v1/new-hires/" + created.json()["id"]
    assert len(offers) == 1
    offer = offers[0]
    assert offer.status_code == 201
    assert offer.json()["new_hire_id"] == created.json()["id"]
    assert offer.json()["summary"]["position_title"] == data["position_title"]
    assert offer.json()["status"] == "draft"
    duplicate = await client.post(created.headers["location"] + "/offers", json={})
    assert duplicate.status_code == 409
    if keyed:
        again = await client.post("/v1/new-hires", json=data, headers=headers)
        assert again.status_code == 201
        assert again.headers["location"] == created.headers["location"]
        assert again.json() == created.json()
