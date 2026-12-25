"""Review excludes contracts which became unsafe to send after approval."""

from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import tehran_today
from pazira_api.ids import new_id
from pazira_api.models.contracts import Contract
from pazira_api.models.people import NewHire

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def approved_contracts(app: FastAPI) -> list[str]:
    day = tehran_today() + timedelta(days=12)
    ids = []
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, "org_local")
        for i, name in enumerate(("Sara", "Dara", "Mina", "Nima", "Aria")):
            hire_id, contract_id = new_id("nh"), new_id("ctr")
            session.add(
                NewHire(
                    id=hire_id,
                    tenant_id="org_local",
                    name_fa=name,
                    name_search="",
                    mobile_cipher="x",
                    mobile_key=hire_id,
                    mobile_masked="0912***0000",
                    position_title="Support team",
                    start_date=day,
                    status="withdrawn" if i == 4 else "invited",
                    readiness="ready",
                )
            )
            session.add(
                Contract(
                    id=contract_id,
                    new_hire_id=hire_id,
                    tenant_id="org_local",
                    template_version_id=new_id("tv"),
                    variables_cipher="x",
                    term_start=day,
                    status="approved",
                    kind="permanent",
                    created_by="owner",
                    pdf_status="ready",
                    sha256=None if i == 2 else "a" * 64,
                    needs_revalidation=i == 3,
                )
            )
            ids.append(contract_id)
    return ids


async def test_only_reviewed_ready_contracts_can_continue(
    app: FastAPI, client: AsyncClient
) -> None:
    ids = await approved_contracts(app)
    path = "/v1/contracts/bulk-send"
    response = await client.post(path, json={"contract_ids": [*ids, ids[0]], "channels": ["email"]})
    assert response.status_code == 201, response.text
    batch = response.json()
    review = (await client.get(f"{path}/{batch['id']}")).json()
    assert review["status"] == "previewed"
    assert review["contract_ids"] == ids
    assert review["channels"] == ["email"]
    assert [row["contract_id"] for row in review["preview"] if row["ok"]] == ids[:2]
    assert [row["errors"] for row in review["preview"][2:]] == [
        ["pdf_not_ready"],
        ["needs_revalidation"],
        ["withdrawn"],
    ]
