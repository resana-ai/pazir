"""Every tool of the manifest is called once, with valid values, against the real API and a real
database. A tool that calls a route that is gone, or sends it something it refuses, fails here.

Each call has a new hire of its own, so one tool cannot spoil the next. Resana's policy lets the
outward tools through, because only then is their route called."""

import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pazira_support import Addresses, NoValueError, Repeats, arguments, choices, refused
from sqlalchemy import select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import WorkCalendar, tehran_today
from pazira_api.ids import new_id
from pazira_api.mcp.catalog import ACTIONS
from pazira_api.models.onboarding import (
    AgendaItem,
    CheckIn,
    CheckInTemplate,
    EquipmentItem,
    ProbationReview,
)
from pazira_api.models.people import NewHire
from pazira_api.runtime import tenant_ctx
from pazira_api.services.records import save_profile
from pazira_common.jalali import to_jalali

LAW = {
    "year": to_jalali(tehran_today()).year,
    "revision": 1,
    "source_ref": "test-pack",
    "effective_from": (tehran_today() - timedelta(days=300)).isoformat(),
    "values": {
        "min_monthly_wage": 150_000_000,
        "housing_allowance": 12_000_000,
        "grocery_allowance": 30_000_000,
        "child_allowance_per_child": 15_000_000,
        "standard_weekly_hours": 44,
        "max_probation_months": 3,
        "insurance_employee_rate": 7,
        "insurance_employer_rate": 23,
    },
}
# what the new hire fills in on the portal; a contract cannot be approved without it
PROFILE = {
    "name_on_card": "نیلوفر رضایی",
    "father_name": "علی",
    "national_id": "0084575948",
    "birth_date": "1999-08-03",
    "address": "اصفهان، خیابان چهارباغ",
    "postal_code": "1193653471",
}
pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_local"
# a decision about a person: an assistant is only given the address of the form
BY_A_PERSON = {"complete_probation_review"}
# tool -> why it cannot be called here
NOT_CALLED: dict[str, str] = {}


def workday(days: int) -> str:
    return WorkCalendar.of([]).next_working_day(tehran_today() + timedelta(days=days)).isoformat()


async def made(client: AsyncClient, method: str, path: str, body: Any = None) -> Any:
    answer = await client.request(method, path, json=body)
    assert answer.is_success, (path, answer.status_code, answer.text)
    return answer.json() if answer.content else {}


async def company(client: AsyncClient) -> None:
    await made(
        client,
        "PUT",
        "/v1/settings/employer",
        {
            "legal_name": "شرکت آزمایشی پخش",
            "national_company_id": "10101234567",
            "address": "تهران، خیابان آزادی",
            "workplaces": [{"id": "wpl_hq", "name": "دفتر مرکزی", "address": "تهران، آزادی ۱۰"}],
            "it_user_id": "colleague",
            "insurance_task_due_day": 15,
        },
    )
    signatories = {"items": [{"user_id": "manager", "title": "مدیرعامل"}]}
    await made(client, "PUT", "/v1/settings/signatories", signatories)


async def world(client: AsyncClient, app: FastAPI, tool: str) -> dict[str, Any]:
    hire = await made(
        client,
        "POST",
        "/v1/new-hires",
        {
            "name_fa": "نیلوفر رضایی",
            "mobile": f"0912{secrets.randbelow(10**7):07d}",
            "email": f"every.{secrets.token_hex(4)}@example.com",
            "position_title": "حسابدار ارشد",
            "department": "مالی",
            "workplace_id": "wpl_hq",
            "start_date": workday(12),
            "employment_kind": "temporary",
            "manager_user_id": "manager",
            "buddy_user_id": "colleague",
        },
    )
    templates = (await made(client, "GET", "/v1/base-templates"))["items"]
    version = next(t for t in templates if t["kind"] == "temporary")["versions"][0]["id"]
    # draft_contract must create the first draft for this hire.
    if tool == "draft_contract":
        return {"new_hire_id": hire["id"], "template_version_id": version}
    contract = await made(
        client,
        "POST",
        f"/v1/new-hires/{hire['id']}/contracts",
        {"template_version_id": version, "variables": {"monthly_wage": 180_000_000}},
    )
    contract_id = contract["contract"]["id"]
    async with app.state.sessionmaker() as session, session.begin():
        ctx = await tenant_ctx(app.state.runtime, session, ORG)
        known = await session.get_one(NewHire, hire["id"])
        await save_profile(ctx, known, PROFILE)
    if tool in ("send_contract_for_signature", "remind_contract_signer", "prepare_bulk_contracts"):
        await made(client, "POST", f"/v1/contracts/{contract_id}/approve")
    if tool == "remind_contract_signer":
        await made(client, "POST", f"/v1/contracts/{contract_id}/send", {})
    plan = await made(client, "POST", "/v1/onboarding-templates", {"name": "حسابداری", "tasks": []})
    task = await made(
        client,
        "POST",
        f"/v1/new-hires/{hire['id']}/tasks",
        {"title_fa": "آماده کردن میز", "owner_role": "hr"},
    )
    if tool == "restore_new_hire":
        why = {"reason": "candidate_withdrew", "note": "پیشنهاد دیگری را پذیرفت"}
        await made(client, "POST", f"/v1/new-hires/{hire['id']}/withdraw", why)
    ids = {name: new_id(name[:3]) for name in ("item_id", "agenda", "checkin_id", "review_id")}
    of = {"tenant_id": ORG, "new_hire_id": hire["id"]}
    today = tehran_today()
    async with app.state.sessionmaker() as session, session.begin():
        await set_tenant(session, ORG)
        questions = await session.scalar(
            select(CheckInTemplate.id).where(CheckInTemplate.audience == "new_hire").limit(1)
        )
        session.add_all(
            [
                EquipmentItem(id=ids["item_id"], kind="laptop", description="لپ‌تاپ", **of),
                AgendaItem(
                    id=ids["agenda"],
                    starts_at=datetime.now(UTC) + timedelta(days=12),
                    title="آشنایی با تیم",
                    **of,
                ),
                CheckIn(
                    id=ids["checkin_id"],
                    milestone="day_30",
                    respondent="new_hire",
                    template_id=questions or "default",
                    opens_on=today,
                    closes_on=today + timedelta(days=7),
                    **of,
                ),
                ProbationReview(
                    id=ids["review_id"],
                    contract_id=contract_id,
                    due_date=today + timedelta(days=60),
                    **of,
                ),
            ]
        )
    return {
        **ids,
        "new_hire_id": hire["id"],
        "contract_id": contract_id,
        "contract_ids": [contract_id],
        "template_version_id": version,
        "template_id": plan["id"],
        "onboarding_template_id": plan["id"],
        "task_id": task["id"],
        "task_ids": [task["id"]],
        "check_in_id": ids["checkin_id"],
        "probation_review_id": ids["review_id"],
        "user_id": "colleague",
        "assignee_user_id": "colleague",
        "evaluators": ["manager"],
        "variables": {"monthly_wage": 180_000_000},
        "start_date": workday(20),
        "starts_at": f"{workday(12)}T09:00:00+03:30",
        "name": "سارا کریمی",
        "mobile": f"0913{secrets.randbelow(10**7):07d}",
        "position_title": "کارشناس فروش",
        "decision": "confirm",
        "article_id": "leave-rules",
        "reason": "برای تشکیل پرونده لازم است",
        "fields": ["address"],
        "kind": "laptop",
        "milestone": "d30",
        "channels": ["sms"],
        "employment_kind": "temporary",
    }


def table() -> dict[str, dict[str, Any]]:
    """The values a schema alone cannot tell, by tool."""
    return {
        "get_onboarding_settings": {"section": "reminders"},
        "update_new_hire": {"department": "فروش"},
        "update_contract_draft": {"paper_copy": True},
        "update_onboarding_template": {"name": "حسابداری و مالی"},
        "update_onboarding_task": {"notes": "تا ظهر"},
        "update_many_tasks": {"action": "done"},
        "update_equipment": {"status": "ready"},
        "update_first_week_item": {"place": "اتاق جلسه"},
        "add_first_week_item": {
            "title": "ناهار با تیم",
            "starts_at": f"{workday(12)}T09:00:00+03:30",
        },
        "draft_contract": {"variables": {"monthly_wage": 180_000_000}},
        "request_document": {"kind": "other", "title": "گواهی دوره"},
    }


@pytest.fixture(autouse=True)
def contract_storage(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bind approved PDFs to an isolated lock-enabled test bucket before app creation."""
    endpoint = os.environ.get("PAZIRA_TEST_MINIO_ENDPOINT")
    if endpoint:
        match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{4,5})", endpoint)
        if not match or not 1024 <= int(match[1]) <= 65535:
            raise ValueError("PAZIRA_TEST_MINIO_ENDPOINT must be a loopback test server")
        access = os.environ["PAZIRA_TEST_MINIO_ACCESS_KEY"]
        secret = os.environ["PAZIRA_TEST_MINIO_SECRET_KEY"]
        bucket = os.environ["PAZIRA_TEST_MINIO_BUCKET"]
        if not access or not secret or not re.fullmatch(r"pazira-test-[a-z0-9-]{1,48}", bucket):
            raise ValueError("Use a dedicated pazira-test- bucket and test credentials")
    else:
        storage = request.getfixturevalue("storage")
        endpoint, access = storage.endpoint, storage.access_key
        secret, bucket = storage.secret_key, storage.bucket
    monkeypatch.setenv("PAZIRA_S3_ENDPOINT", endpoint)
    monkeypatch.setenv("PAZIRA_S3_ACCESS_KEY", access)
    monkeypatch.setenv("PAZIRA_S3_SECRET_KEY", secret)
    monkeypatch.setenv("PAZIRA_S3_BUCKET", bucket)
    monkeypatch.setenv("PAZIRA_S3_OBJECT_LOCK", "true")


async def test_every_tool_reaches_its_route_with_valid_values(
    client: AsyncClient, app: FastAPI, act: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    repeats = Repeats(monkeypatch)
    addresses = Addresses(monkeypatch)

    async def rpc(method: str, params: dict[str, Any], key: str = "") -> dict[str, Any]:
        answer = await client.post(
            "/mcp/",
            headers={
                "accept": "application/json, text/event-stream",
                "idempotency-key": f"every:{key}",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        )
        assert answer.status_code == 200, answer.text
        return dict(answer.json()["result"])

    async def plain(name: str, /, **given: Any) -> dict[str, Any]:
        return await rpc("tools/call", {"name": name, "arguments": given}, secrets.token_hex(8))

    async def pack(**_: Any) -> dict[str, Any]:
        return LAW

    monkeypatch.setattr(app.state.platform, "labor_law_pack", pack, raising=False)
    await company(client)
    tools = (await rpc("tools/list", {}))["tools"]
    assert len(tools) > 60
    failed: dict[str, str] = {}
    for number, tool in enumerate(tools):
        name = tool["name"]
        if name in NOT_CALLED:
            continue
        _, options = choices(tool)
        act("owner")
        w = await world(client, app, name)
        if name == "update_first_week_item":
            w["item_id"] = w["agenda"]
        act("owner", agent=None if name in BY_A_PERSON else f"agent_{number // 40}")
        for option in options:
            label = f"{name} {option}".strip()
            try:
                values = table().get(name, {})
                if name == "open_person_step":
                    values = {"step": "confirm_draft", "record_id": w["new_hire_id"]}
                given = arguments(tool, w, values)
            except NoValueError as exc:
                failed[label] = f"no value for {exc}"
                continue
            if wrong := await addresses(ACTIONS.get(name), option, given, partial(plain, name)):
                failed[f"{label} address"] = wrong
            ask = partial(rpc, "tools/call", {"name": name, "arguments": given}, label)
            result = await ask()
            if result.get("isError"):
                said = str(result["content"][0]["text"])
                if refused({"error": said}) or "Error executing" in said:
                    failed[label] = said[:400]
            elif not tool["annotations"]["readOnlyHint"] and (wrong := await repeats(ask, result)):
                failed[label] = wrong
    assert failed == {}
    assert set(NOT_CALLED) <= {t["name"] for t in tools}


async def test_workspace_hires(client: AsyncClient, act: Any) -> None:
    act("owner")
    await company(client)
    await made(
        client,
        "POST",
        "/v1/new-hires",
        {
            "name_fa": "نیلوفر رضایی",
            "mobile": "09121996021",
            "position_title": "حسابدار ارشد",
            "department": "مالی",
            "start_date": workday(12),
            "employment_kind": "temporary",
            "manager_user_id": "manager",
        },
    )

    found = await client.post(
        "/mcp/",
        headers={
            "accept": "application/json, text/event-stream",
            "authorization": "Bearer owner",
            "x-resana-org": ORG,
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search_records", "arguments": {"q": "حسابدار", "limit": 1}},
        },
    )
    assert found.is_success, found.text
    page = found.json()["result"]["structuredContent"]
    assert page["total"] >= 1
    (row,) = page["items"]
    assert row["url"].endswith(f"/new-hires/{row['id']}")
    assert set(row) == {"id", "title", "kind", "note", "url"}
    assert row["title"] == "حسابدار ارشد"
    assert row["note"] == "مالی"
    assert "نیلوفر" not in str(page)
    assert "0912" not in str(page)
