import json
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from pazira_api.db import set_tenant
from pazira_api.ids import new_id
from pazira_api.models import NewHire, ProbationReview, Task
from pazira_api.models.platform import OutboxEvent
from pazira_api.services import lifecycle

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"
START = date(2025, 7, 14)
BEFORE = datetime(2025, 7, 14, 20, 29, 59, tzinfo=UTC)
MIDNIGHT = BEFORE + timedelta(seconds=1)


def hire_at(signed: datetime) -> NewHire:
    return NewHire(
        id=new_id("nh"),
        tenant_id=ORG,
        name_fa="آرش",
        name_search="آرش",
        mobile_cipher="x",
        mobile_key=new_id("ref"),
        mobile_masked="0912***0000",
        position_title="Advisor",
        start_date=START,
        status="onboarding",
        offer_accepted_at=BEFORE - timedelta(days=2),
        contract_signed_at=signed,
    )


def task_at(hire: NewHire, completed: datetime) -> Task:
    return Task(
        id=new_id("tsk"),
        tenant_id=ORG,
        new_hire_id=hire.id,
        title_en="Confirm",
        title_fa="تأیید",
        owner_role="manager",
        required=True,
        active=True,
        status="done",
        due_date=START,
        completed_at=completed,
    )


async def test_reports_use_the_business_day_at_tehran_midnight(
    app: FastAPI, client: AsyncClient
) -> None:
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        for instant in (BEFORE, MIDNIGHT):
            hire = hire_at(instant)
            session.add(hire)
            session.add(task_at(hire, instant))
            session.add(
                ProbationReview(
                    id=new_id("prb"),
                    tenant_id=ORG,
                    new_hire_id=hire.id,
                    contract_id=new_id("ctr"),
                    due_date=START + timedelta(days=30),
                    status="decided",
                    decision="confirm",
                    decided_at=instant + timedelta(days=30),
                )
            )

    for name, metric in (
        ("overview", "day_one_ready_ratio"),
        ("tasks", "on_time_ratio"),
        ("probation", "decided_on_time_ratio"),
    ):
        response = await client.get(f"/v1/reports/{name}")
        assert response.status_code == 200, response.text
        report = response.json()
        assert report[metric] == 0.5, name
        if name == "tasks":
            assert report["rows"][0]["on_time_ratio"] == 0.5


async def test_onboarding_event_uses_the_same_due_day_as_task_report(app: FastAPI) -> None:
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        hire = hire_at(BEFORE)
        session.add_all([hire, task_at(hire, BEFORE), task_at(hire, MIDNIGHT)])
        await session.flush()
        ctx = lifecycle.system_ctx(
            session=session,
            platform=app.state.platform,
            settings=app.state.settings,
            vault=app.state.vault,
            counter=app.state.counter,
            tenant_id=ORG,
            now=MIDNIGHT,
        )
        assert await lifecycle.check_onboarding_complete(ctx, hire)
        payloads = await session.scalars(
            select(OutboxEvent.payload).where(OutboxEvent.key == hire.id)
        )
        [event] = [json.loads(payload) for payload in payloads]
        assert event["type"] == "pazira.onboarding.completed"
        assert event["data"]["required_tasks"] == 2
        assert event["data"]["on_time_ratio"] == 0.5
