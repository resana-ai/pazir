import asyncio
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models import Contract, Letter, NewHire, ProbationReview

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"


@pytest.mark.parametrize("legacy_extension_pointer", [False, True])
async def test_one_published_letter_per_agreed_decision(
    app: FastAPI,
    client: AsyncClient,
    act: Any,
    core: Any,
    monkeypatch: pytest.MonkeyPatch,
    legacy_extension_pointer: bool,
) -> None:
    uploaded = AsyncMock()
    monkeypatch.setattr(app.state.vault.store, "put", uploaded)
    due = tehran_today() + timedelta(days=4)
    extension = (due + timedelta(days=10)).isoformat()
    hire_id, contract_id, review_id = new_id("nh"), new_id("ctr"), new_id("prb")
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        session.add(
            NewHire(
                id=hire_id,
                tenant_id=ORG,
                name_fa="آرش",
                name_search="آرش",
                mobile_cipher="x",
                mobile_key=new_id("ref"),
                mobile_masked="0912***0000",
                position_title="Advisor",
                manager_user_id="manager",
                resana_user_id="colleague",
                start_date=due - timedelta(days=30),
                probation_end_date=due,
                status="probation",
            )
        )
        session.add(
            Contract(
                id=contract_id,
                tenant_id=ORG,
                new_hire_id=hire_id,
                template_version_id=new_id("tv"),
                kind="probation",
                variables_cipher="x",
                created_by="owner",
                status="completed",
                allow_extension=True,
                max_extension_days=10,
                probation_end_date=due,
            )
        )
        session.add(
            ProbationReview(
                id=review_id,
                tenant_id=ORG,
                new_hire_id=hire_id,
                contract_id=contract_id,
                due_date=due,
                status="open",
            )
        )

    url = f"/v1/probation-reviews/{review_id}"
    decision = f"{url}/decision"
    letter = f"{url}/letter"
    request = {"decision": "extend", "extend_until": extension}
    act("manager")
    first = await client.post(decision, json=request)
    assert first.status_code == 200, first.text
    assert first.json()["final"] is False
    act("owner")
    pending = (await client.get(url)).json()
    assert pending["votes"][0]["extend_until"] == extension
    assert (await client.post(letter)).status_code == 409
    mismatch = {**request, "extend_until": (due + timedelta(days=9)).isoformat()}
    assert (await client.post(decision, json=mismatch)).status_code == 409
    accepted = await client.post(decision, json=request)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["extended_until"] == extension

    async def issue_once(kind: str) -> str:
        responses = await asyncio.gather(
            *(client.post(letter, headers={"Idempotency-Key": str(uuid4())}) for _ in range(2))
        )
        for response in responses:
            assert response.status_code == 201, response.text
            assert response.json()["kind"] == kind
        assert responses[0].json() == responses[1].json()
        return str(responses[0].json()["id"])

    earlier = await issue_once("probation_extended")
    assert uploaded.await_count == 1
    assert (await client.get(url)).json()["letter_id"] == earlier
    act("manager")
    confirmed = {"decision": "confirm"}
    assert (await client.post(decision, json=confirmed)).json()["final"] is False
    act("owner")
    assert (await client.get(url)).json()["letter_id"] == earlier
    assert (await client.post(decision, json=confirmed)).json()["final"] is True

    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        review = await session.get(ProbationReview, review_id)
        assert review is not None
        assert review.letter_id is None
        if legacy_extension_pointer:
            review.letter_id = earlier
    assert (await client.get(url)).json()["letter_id"] is None

    final = await issue_once("probation_confirmed")
    assert final != earlier
    assert (await client.get(url)).json()["letter_id"] == final
    assert uploaded.await_count == 2
    sent = [data["notification"].template for name, data in core.sent if name == "notify"]
    assert sent == ["pazira.letter_published", "pazira.letter_published"]
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        query = select(Letter.id).where(
            Letter.new_hire_id == hire_id, Letter.published_at.is_not(None)
        )
        published = await session.scalars(query)
        assert sorted(published) == sorted([earlier, final])
