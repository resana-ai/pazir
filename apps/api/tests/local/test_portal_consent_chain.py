"""A successful consent response must make the next portal step immediately usable."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from starlette.types import Message, Receive, Scope, Send

from pazira_api.db import set_tenant
from pazira_api.ids import new_id
from pazira_api.models import NewHire
from pazira_api.security import Principal

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize("keyed", [False, True], ids=["demo", "portal"])
async def test_profile_can_start_when_consent_succeeds(
    app: FastAPI, client: AsyncClient, now_as: dict[str, Principal], keyed: bool
) -> None:
    hire_id = new_id("nh")
    person = "portal-employee"
    claimed = datetime.now(UTC)
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        session.add(
            NewHire(
                id=hire_id,
                tenant_id="org_local",
                name_fa="مینا",
                name_search="مینا",
                mobile_cipher="unused",
                mobile_key=new_id("ref"),
                mobile_masked="0912***0000",
                position_title="Designer",
                start_date=claimed.date() + timedelta(days=7),
                status="invited",
                invited_at=claimed - timedelta(hours=1),
                claimed_at=claimed,
                resana_user_id=person,
            )
        )

    now_as["now"] = Principal(
        sub=person, scopes=frozenset({"pazira.portal:read", "pazira.portal:write"}), org_id=None
    )
    client.headers.pop("X-Resana-Org")
    profile = {"name_on_card": "مینا"}
    blocked = await client.put("/v1/portal/profile", json=profile)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "consent_required"
    before = await client.get("/v1/portal/me")
    assert before.status_code == 200
    assert before.json()["new_hire_id"] == hire_id
    assert before.json()["consent_required"] is True
    consent = {"accepted": True, "version": before.json()["consent"]["version"]}
    headers = {"Idempotency-Key": "consent-" + hire_id} if keyed else {}
    writes: list[Response] = []

    async def observe(scope: Scope, receive: Receive, send: Send) -> None:
        async def publish(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 200:
                # A regular ASGITransport call would also wait for request cleanup.
                writes.append(await client.put("/v1/portal/profile", json=profile))
            await send(message)

        await app(scope, receive, publish)

    async with AsyncClient(
        transport=ASGITransport(app=observe), base_url=client.base_url, headers=client.headers
    ) as portal:
        accepted = await portal.post("/v1/portal/consent", json=consent, headers=headers)
    assert accepted.status_code == 200
    assert accepted.json()["consent_required"] is False
    [saved] = writes
    assert saved.status_code == 200
    assert saved.json()["fields"] == profile
    if keyed:
        replay = await client.post("/v1/portal/consent", json=consent, headers=headers)
        assert replay.status_code == 200
        assert replay.headers["Idempotent-Replayed"] == "true"
        assert replay.json() == accepted.json()
    persisted = await client.get("/v1/portal/profile")
    assert persisted.status_code == 200
    assert persisted.json()["fields"] == profile
