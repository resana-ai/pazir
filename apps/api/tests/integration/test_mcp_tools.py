"""The MCP tools agents use beside the first seven: lookups that give other tools their ids, the
plans around a new hire's first week, the reports, and the three tools that reach a person and
therefore wait for one. Same scopes, same HR and manager rules as REST; statuses, never contents.
"""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from pazira_api import mcp as mcp_module
from pazira_api.db import tenant_session
from pazira_api.mcp.tools import CATALOG
from pazira_api.services import journeys
from pazira_api.services.settings import work_calendar

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

EVERYTHING = " ".join(sorted({scope for _, scope in CATALOG.values()}))
NATIONAL_ID = "0084575948"
SHEBA = "IR820540102680020817909002"
OVERLAY_HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
    "authorization": "Bearer overlay",
}


class Agent:
    """An MCP client acting for one person, as an assistant they connected in Resana: Core's real
    token for it (it carries ``act``), over the in-process API. ``act`` switches the person and the
    scopes they let it use. ``overlay`` is the previous Core's browser overlay
    (``PAZIRA_LEGACY_COMPANION``): its token is Core's, so the claims are played here."""

    def __init__(
        self,
        scenario: Any,
        client: AsyncClient,
        as_user: Callable[..., Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.scenario, self.client, self.as_user = scenario, client, as_user
        self.monkeypatch = monkeypatch
        self.key, self.scopes, self.overlay = "usr_hr", frozenset(EVERYTHING.split()), False
        self.act("usr_hr")

    def act(self, key: str, *, scope: str = EVERYTHING, overlay: bool = False) -> None:
        self.key, self.scopes, self.overlay = key, frozenset(scope.split()), overlay

    def uid(self, key: str) -> str:
        return str(self.scenario.uid(key))

    async def _post(self, body: dict[str, Any]) -> Any:
        if self.overlay:
            claims = {
                "sub": self.uid(self.key),
                "scope": " ".join(sorted(self.scopes)),
                "act": {"sub": "companion"},
            }

            async def decode(token: str) -> dict[str, Any]:
                return claims

            self.monkeypatch.setattr(mcp_module, "decode_token", decode)
            return await self.client.post(
                "/mcp/",
                json=body,
                headers={**OVERLAY_HEADERS, "x-resana-org": self.scenario.org()},
            )
        self.as_user(self.key, scopes=self.scopes, agent=True)
        return await self.client.post(
            "/mcp/",
            json=body,
            headers={
                "accept": "application/json, text/event-stream",
                "content-type": "application/json",
            },
        )

    async def call(self, tool: str, /, **arguments: Any) -> dict[str, Any]:
        response = await self._post(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            }
        )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()["result"]
        return result

    async def ok(self, tool: str, /, **arguments: Any) -> dict[str, Any]:
        result = await self.call(tool, **arguments)
        assert not result.get("isError"), result
        data: dict[str, Any] = result["structuredContent"]
        return data

    async def refused(self, tool: str, /, **arguments: Any) -> str:
        result = await self.call(tool, **arguments)
        assert result.get("isError"), result
        return str(result["content"][0]["text"])

    async def approved(self, tool: str, /, **arguments: Any) -> dict[str, Any]:
        """The call of an outward tool: it waits for the person, who says yes in Resana's inbox,
        and then the same call goes through (once)."""
        waiting = await self.ok(tool, **arguments)
        assert waiting["status"] == "pending_approval", waiting
        assert waiting["approval_id"]
        self.scenario.core.decide_approval(
            self.scenario.people.person(self.key), self.scenario.org(), waiting["approval_id"]
        )
        return await self.ok(tool, **arguments)


@pytest.fixture
def agent(
    scenario: Any,
    client: AsyncClient,
    as_user: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> Agent:
    return Agent(scenario, client, as_user, monkeypatch)


@pytest.fixture
def overlay_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """The deployment runs on the previous Core, whose browser overlay reads forms in full."""
    monkeypatch.setenv("PAZIRA_LEGACY_COMPANION", "true")


async def fire_until(scenario: Any, day: date) -> None:
    moment = datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=9)
    days = (moment - datetime.now(UTC)).total_seconds() / 86_400
    runtime = scenario.runtime(days_ahead=days)
    while await journeys.run_due(runtime, batch=200):
        pass


async def test_agents_look_up_onboarding_without_seeing_a_document_or_an_amount(
    scenario: Any, agent: Agent
) -> None:
    hire, contract_id = await scenario.signed_hire()
    review_id = (await scenario.ok("GET", "/v1/probation-reviews"))["items"][0]["id"]
    await scenario.ok(
        "PUT",
        "/v1/knowledge/parking",
        json={"title": "Parking", "body": "The parking card is at the basement desk."},
    )

    contracts = await agent.ok("list_contracts")
    [contract] = contracts["items"]
    assert contract["contract_id"] == contract_id
    assert contract["new_hire"]["new_hire_id"] == hire["id"]
    assert contract["new_hire"]["display_name"] == "نیلوفر رضایی"
    assert contract["status"] == "completed"
    assert contract["ready_to_send"] is False
    assert contract["signing_overdue"] is False
    assert contract["completed_at"]
    assert (await agent.ok("list_contracts", status=["approved"]))["items"] == []
    assert (await agent.ok("list_contracts", signing_overdue=True))["items"] == []
    assert len((await agent.ok("list_contracts", new_hire_id=hire["id"]))["items"]) == 1
    assert (await agent.ok("list_contracts", new_hire_id="nh_other"))["items"] == []

    documents = await agent.ok("list_documents", new_hire_id=hire["id"])
    assert documents["new_hire"]["new_hire_id"] == hire["id"]
    assert documents["items"]
    assert {"document_id", "kind", "title", "status"} <= set(documents["items"][0])
    assert not {"filename", "extraction", "sha256", "file_key"} & set(documents["items"][0])
    assert "not-found" in await agent.refused("list_documents", new_hire_id="nh_missing")

    reviews = await agent.ok("list_probation_reviews")
    [review] = reviews["items"]
    assert review["probation_review_id"] == review_id
    assert review["status"] in {"scheduled", "open", "pending"}
    assert review["decision"] is None
    assert review["days_left"] > 0
    assert review["form_url"].endswith(f"/probation/{review_id}")
    assert (await agent.ok("list_probation_reviews", due_within_days=1))["items"] == []
    assert "validation-error" in await agent.refused("list_probation_reviews", due_within_days=999)

    templates = await agent.ok("list_onboarding_templates")
    default = next(t for t in templates["items"] if t["is_default"])
    assert default["tasks"] > 0
    assert default["owner_roles"]
    preview_args = {"onboarding_template_id": default["onboarding_template_id"]}
    preview = await agent.ok(
        "draft_onboarding_plan", **preview_args, start_date=scenario.start_date(20)
    )
    assert preview["count"] == default["tasks"] + 2
    assert preview["start_date"] == scenario.start_date(20)
    assert all("assignee_user_id" not in item for item in preview["tasks"])
    assert (await agent.ok("draft_onboarding_plan", **preview_args))["start_date"]
    assert "validation-error" in await agent.refused(
        "draft_onboarding_plan", **preview_args, start_date="2026-02-30"
    )
    assert "not-found" in await agent.refused(
        "draft_onboarding_plan", onboarding_template_id="missing"
    )
    started = await agent.ok(
        "start_onboarding",
        name="کاوه مرادی",
        mobile="09121112233",
        position_title="کارشناس فروش",
        start_date=scenario.start_date(20),
        employment_kind="temporary",
        onboarding_template_id=default["onboarding_template_id"],
    )
    drafts = await agent.ok("list_drafts")
    assert drafts["count"] == 1
    [draft] = drafts["items"]
    assert draft["new_hire_id"] == started["new_hire_id"]
    assert draft["source"] == "mcp"
    assert draft["review_url"].endswith(f"/drafts?focus={started['new_hire_id']}")

    articles = await agent.ok("list_handbook_articles")
    assert articles["items"] == [
        {
            "article_id": "parking",
            "title": "Parking",
            "characters": len("The parking card is at the basement desk."),
            "updated_at": articles["items"][0]["updated_at"],
        }
    ]

    overview = await agent.ok("get_onboarding_report")
    assert overview["name"] == "overview"
    assert sum(overview["by_status"].values()) == 2
    readiness = await agent.ok("get_onboarding_report", name="readiness", department="مالی")
    assert {row["new_hire_id"] for row in readiness["rows"]} == {hire["id"]}
    assert readiness["filters"] == {"department": "مالی"}
    signed = await agent.ok(
        "get_onboarding_report", name="contracts", from_date="2020-01-01", to_date="2099-01-01"
    )
    assert signed["by_status"] == {"completed": 1}
    assert "not-found" in await agent.refused("get_onboarding_report", name="salaries")
    assert "validation-error" in await agent.refused("get_onboarding_report", from_date="soon")

    everything = json.dumps(
        [contracts, documents, reviews, drafts, overview, readiness, signed], ensure_ascii=False
    )
    person = scenario.people.person(scenario.hire_key)
    for secret in ("0084575948", "IR82", "180000000", scenario.mobile, person.email):
        assert secret not in everything

    agent.act("usr_manager")
    for tool in (
        "list_drafts",
        "list_contracts",
        "list_check_ins",
        "list_onboarding_templates",
        "list_handbook_articles",
    ):
        assert "forbidden" in await agent.refused(tool), tool
    assert "forbidden" in await agent.refused("draft_onboarding_plan", **preview_args)
    assert "forbidden" in await agent.refused("list_documents", new_hire_id=hire["id"])
    assert "forbidden" in await agent.refused("get_onboarding_report", name="contracts")
    assert (await agent.ok("get_onboarding_report", name="probation"))["upcoming"]
    assert [
        r["probation_review_id"] for r in (await agent.ok("list_probation_reviews"))["items"]
    ] == [review_id]
    agent.act("usr_buddy")
    assert (await agent.ok("list_probation_reviews"))["items"] == []
    agent.act("usr_hr", scope="pazira.new_hires:read")
    assert "insufficient-scope" in await agent.refused("draft_onboarding_plan", **preview_args)
    for tool in ("list_contracts", "list_probation_reviews", "list_check_ins"):
        assert "insufficient-scope" in await agent.refused(tool), tool


async def test_agents_plan_the_first_week_and_wait_for_a_person_before_reaching_anyone(
    scenario: Any, agent: Agent
) -> None:
    await scenario.setup_org()
    hire = await scenario.create_hire()
    hire_id = hire["id"]
    start = date.fromisoformat(hire["start_date"])

    task = await agent.ok(
        "add_onboarding_task",
        new_hire_id=hire_id,
        title="  Order   a second monitor ",
        owner_role="it",
        assignee_user_id=agent.uid("usr_it"),
        due_date=(start - timedelta(days=2)).isoformat(),
        notes="27 inch",
    )
    assert task["status"] == "pending"
    assert task["owner_role"] == "it"
    assert task["assignee_user_id"] == agent.uid("usr_it")
    assert task["web_url"].endswith(f"/tasks/{task['task_id']}")
    listed = await agent.ok(
        "list_onboarding_tasks", assignee=agent.uid("usr_it"), new_hire_id=hire_id
    )
    assert "Order a second monitor" in {t["title"] for t in listed["items"]}
    for_buddy = await agent.ok(
        "add_onboarding_task", new_hire_id=hire_id, title="Lunch on day one", owner_role="buddy"
    )
    assert for_buddy["assignee_user_id"] == agent.uid("usr_buddy")
    assert "validation-error" in await agent.refused(
        "add_onboarding_task", new_hire_id=hire_id, title="x", owner_role="cfo"
    )
    assert "validation-error" in await agent.refused(
        "add_onboarding_task", new_hire_id=hire_id, title="   "
    )
    assert "validation-error" in await agent.refused(
        "add_onboarding_task", new_hire_id=hire_id, title="x", assignee_user_id="usr_stranger"
    )
    assert "validation-error" in await agent.refused(
        "add_onboarding_task", new_hire_id=hire_id, title="x", due_date="next week"
    )

    moved = await agent.ok(
        "update_onboarding_task",
        task_id=task["task_id"],
        assignee_user_id=agent.uid("usr_buddy"),
        due_date=(start - timedelta(days=1)).isoformat(),
        notes="Ask the vendor",
    )
    assert moved["assignee_user_id"] == agent.uid("usr_buddy")
    assert moved["due_at"] == (start - timedelta(days=1)).isoformat()
    assert "validation-error" in await agent.refused(
        "update_onboarding_task", task_id=task["task_id"]
    )
    assert "validation-error" in await agent.refused(
        "update_onboarding_task", task_id=task["task_id"], assignee_user_id="usr_stranger"
    )
    assert "not-found" in await agent.refused(
        "update_onboarding_task", task_id="tsk_missing", notes="x"
    )

    laptop = await agent.ok(
        "plan_equipment", new_hire_id=hire_id, kind="laptop", description="MacBook Pro 14"
    )
    assert laptop["status"] == "planned"
    equipment = await agent.ok("list_equipment", new_hire_id=hire_id)
    assert equipment["items"] == [
        {
            "item_id": laptop["item_id"],
            "kind": "laptop",
            "description": "MacBook Pro 14",
            "status": "planned",
            "handed_over_at": None,
            "confirmed_by_new_hire": False,
        }
    ]
    assert "validation-error" in await agent.refused(
        "plan_equipment", new_hire_id=hire_id, kind="car", description="A company car"
    )
    assert "validation-error" in await agent.refused(
        "plan_equipment", new_hire_id=hire_id, kind="phone", description=" "
    )

    empty = await agent.ok("get_first_week_plan", new_hire_id=hire_id)
    assert empty["items"] == []
    assert empty["published"] is False
    assert "validation-error" in await agent.refused("publish_first_week_plan", new_hire_id=hire_id)
    first_day = await agent.ok("add_first_week_item", new_hire_id=hire_id, preset="first_day")
    assert len(first_day["items"]) >= 2
    tour = await agent.ok(
        "add_first_week_item",
        new_hire_id=hire_id,
        title="Finance   tour",
        starts_at=f"{(start + timedelta(days=1)).isoformat()}T10:00:00",
        ends_at=f"{(start + timedelta(days=1)).isoformat()}T11:00:00",
        place="Floor 3",
        with_user_ids=[agent.uid("usr_buddy")],
    )
    assert "Finance tour" in {i["title"] for i in tour["items"]}
    for wrong in (
        {"title": "No time"},
        {"starts_at": f"{start.isoformat()}T10:00:00"},
        {"title": "x", "starts_at": "tomorrow"},
        {"title": "x", "starts_at": f"{start.isoformat()}T10:00:00", "meeting_url": "http://x"},
        {"preset": "second_day"},
    ):
        assert "validation-error" in await agent.refused(
            "add_first_week_item", new_hire_id=hire_id, **wrong
        ), wrong
    plan = await agent.ok("get_first_week_plan", new_hire_id=hire_id)
    assert plan["published"] is False
    assert [i["starts_at"] for i in plan["items"]] == sorted(i["starts_at"] for i in plan["items"])
    assert any(
        i["with_user_ids"] == [agent.uid("usr_buddy")] and i["place"] == "Floor 3"
        for i in plan["items"]
    )

    # nothing reaches the new hire or a colleague before a person says yes in Resana's inbox
    waiting = await agent.ok("publish_first_week_plan", new_hire_id=hire_id)
    assert waiting["status"] == "pending_approval"
    assert waiting["approval_id"]
    assert (await agent.ok("get_first_week_plan", new_hire_id=hire_id))["published"] is False
    asked = await agent.ok(
        "request_document",
        new_hire_id=hire_id,
        reason="The bank needs it to open the salary account",
        title="گواهی حساب",
    )
    assert asked["status"] == "pending_approval"

    scenario.core.decide_approval(
        scenario.people.person("usr_hr"), scenario.org(), waiting["approval_id"]
    )
    published = await agent.ok("publish_first_week_plan", new_hire_id=hire_id)
    assert published == {"status": "published", "new_hire_id": hire_id, "items": len(plan["items"])}
    assert (await agent.ok("get_first_week_plan", new_hire_id=hire_id))["published"] is True
    scenario.core.decide_approval(
        scenario.people.person("usr_hr"), scenario.org(), asked["approval_id"]
    )
    requested = await agent.ok(
        "request_document",
        new_hire_id=hire_id,
        reason="The bank needs it to open the salary account",
        title="گواهی حساب",
    )
    assert requested["status"] == "requested"
    assert requested["document_status"] == "requested"
    scenario.hr()
    documents = await scenario.ok("GET", f"/v1/new-hires/{hire_id}/documents")
    assert requested["document_id"] in {d["id"] for d in documents["items"]}
    assert "reason-required" in await agent.refused(
        "request_document", new_hire_id=hire_id, reason="no"
    )
    assert "reason-required" in await agent.refused(
        "request_document", new_hire_id=hire_id, reason="Send {{national_id}} please"
    )

    saved = await agent.ok(
        "save_handbook_article",
        article_id="parking",
        title="Parking",
        body="The parking card is at the basement desk.",
    )
    assert saved["article_id"] == "parking"
    found = await agent.ok("ask_handbook", question="where is the parking card?", locale="en")
    assert found["found"] is True
    for wrong in (
        {"article_id": "Parking Rules", "title": "Parking", "body": "Long enough text."},
        {"article_id": "parking", "title": "P", "body": "Long enough text."},
        {"article_id": "parking", "title": "Parking", "body": "short"},
    ):
        assert "validation-error" in await agent.refused("save_handbook_article", **wrong), wrong

    agent.act("usr_manager")
    mine = await agent.ok("add_onboarding_task", new_hire_id=hire_id, title="Team introduction")
    assert mine["status"] == "pending"
    assert "forbidden" in await agent.refused(
        "save_handbook_article", article_id="leave", title="Leave", body="Two days a month."
    )
    assert "forbidden" in await agent.refused(
        "request_document", new_hire_id=hire_id, reason="Another copy please"
    )
    agent.act("usr_buddy")
    assert "forbidden" in await agent.refused(
        "add_onboarding_task", new_hire_id=hire_id, title="Not mine to add"
    )
    assert "forbidden" in await agent.refused(
        "add_first_week_item", new_hire_id=hire_id, preset="first_day"
    )
    agent.act("usr_hr", scope="pazira.tasks:read")
    for tool, arguments in (
        ("add_onboarding_task", {"new_hire_id": hire_id, "title": "x"}),
        ("plan_equipment", {"new_hire_id": hire_id, "kind": "phone", "description": "x"}),
        ("publish_first_week_plan", {"new_hire_id": hire_id}),
        ("request_document", {"new_hire_id": hire_id, "reason": "Another copy"}),
        ("remind_check_in", {"check_in_id": "chk_x"}),
    ):
        assert "insufficient-scope" in await agent.refused(tool, **arguments), tool


async def test_agents_see_check_ins_as_statuses_and_remind_only_with_a_persons_yes(
    scenario: Any, agent: Agent
) -> None:
    hire, _ = await scenario.signed_hire()
    start = date.fromisoformat(hire["start_date"])
    assert (await agent.ok("list_check_ins", due=True))["items"] == []
    await fire_until(scenario, start + timedelta(days=31))

    due = await agent.ok("list_check_ins", due=True, milestone="d30")
    assert {c["respondent"] for c in due["items"]} == {"new_hire", "manager"}
    assert {c["status"] for c in due["items"]} == {"open"}
    for item in due["items"]:
        assert item["new_hire"]["new_hire_id"] == hire["id"]
        assert not {"answers", "free_text", "free_text_cipher"} & set(item)
    assert (await agent.ok("list_check_ins", answered=True))["items"] == []
    assert "validation-error" in await agent.refused("list_check_ins", milestone="d45")
    target = due["items"][0]["check_in_id"]

    waiting = await agent.ok("remind_check_in", check_in_id=target)
    assert waiting["status"] == "pending_approval"
    assert not scenario.notified("usr_manager", "checkin_reminder")
    scenario.core.decide_approval(
        scenario.people.person("usr_hr"), scenario.org(), waiting["approval_id"]
    )
    reminded = await agent.ok("remind_check_in", check_in_id=target)
    assert reminded == {"status": "reminded", "check_in_id": target, "milestone": "d30"}
    assert scenario.notified("usr_manager", "checkin_reminder")
    assert scenario.notified("usr_niloofar", "checkin_reminder")
    assert "not-found" in await agent.refused("remind_check_in", check_in_id="chk_missing")

    await fire_until(scenario, start + timedelta(days=55))
    assert "invalid-transition" in await agent.refused("remind_check_in", check_in_id=target)
    agent.act("usr_manager")
    assert "forbidden" in await agent.refused("remind_check_in", check_in_id=target)


async def test_agents_read_the_calendar_as_days_names_and_statuses(
    scenario: Any, agent: Agent
) -> None:
    hire, _ = await scenario.signed_hire()
    start = date.fromisoformat(hire["start_date"])
    today = datetime.now(UTC).date()
    until = (start + timedelta(days=5)).isoformat()

    soon = await agent.ok("get_calendar", to_date=until)
    assert soon["kinds"] == ["start", "signing_deadline", "check_in", "probation_due", "tasks_due"]
    first_day = next(e for e in soon["events"] if e["kind"] == "start")
    assert first_day == {
        "kind": "start",
        "day": hire["start_date"],
        "new_hire_id": hire["id"],
        "display_name": "نیلوفر رضایی",
        "position_title": "حسابدار ارشد",
        "status": "preboarding",
        "readiness": first_day["readiness"],
    }
    assert soon["counts"]["start"] == 1
    assert soon["counts"]["tasks_due"] == sum(
        e["count"] for e in soon["events"] if e["kind"] == "tasks_due"
    )
    text = json.dumps(soon, ensure_ascii=False)
    assert not {"name_fa", "mobile", "wage", "answers"} & set(json.loads(text)["events"][0])
    assert "180000000" not in text

    # the default window is the next fortnight; an open check-in sits on the day it closes
    assert abs((date.fromisoformat((await agent.ok("get_calendar"))["from"]) - today).days) <= 1
    await fire_until(scenario, start + timedelta(days=31))
    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        calendar = await work_calendar(session, scenario.org())
    # A Friday or holiday moves the check-in to the next company working day.
    day_60 = calendar.next_working_day(start + timedelta(days=60))
    check_ins = await agent.ok(
        "get_calendar",
        from_date=(start + timedelta(days=25)).isoformat(),
        to_date=day_60.isoformat(),
        kinds=["check_in"],
    )
    assert check_ins["kinds"] == ["check_in"]
    d30 = next(e for e in check_ins["events"] if e["milestone"] == "d30")
    assert (d30["status"], d30["count"], d30["display_name"]) == ("open", 2, "نیلوفر رضایی")
    d60 = next(e for e in check_ins["events"] if e["milestone"] == "d60")
    assert (d60["status"], d60["day"]) == ("planned", day_60.isoformat())

    assert "validation-error" in await agent.refused("get_calendar", from_date="2026-13-01")
    assert "validation-error" in await agent.refused("get_calendar", kinds=["wages"])
    assert "validation-error" in await agent.refused(
        "get_calendar",
        from_date=today.isoformat(),
        to_date=(today + timedelta(days=90)).isoformat(),
    )
    agent.act("usr_hr", scope="pazira.new_hires:read")
    narrow = await agent.ok("get_calendar", to_date=until)
    assert narrow["kinds"] == ["start"]
    assert {e["kind"] for e in narrow["events"]} == {"start"}
    agent.act("usr_member")
    assert [
        e for e in (await agent.ok("get_calendar", to_date=until))["events"] if "display_name" in e
    ] == []
    agent.act("usr_hr", scope="pazira.tasks:read")
    assert "insufficient-scope" in await agent.refused("get_calendar")


async def test_the_overlay_reads_a_new_hires_own_entries_and_an_assistant_never_does(
    overlay_on: None, scenario: Any, agent: Agent
) -> None:
    hire, _ = await scenario.signed_hire()
    person = scenario.people.person(scenario.hire_key)
    other = await scenario.create_hire(
        name_fa="کاوه مرادی",
        mobile="0912 111 2233",
        email=None,
        manager_user_id=agent.uid("usr_it"),
    )

    listed = await agent.ok("list_new_hires")
    assert [item["id"] for item in listed["items"]] == [hire["id"], other["id"]]
    assert listed["items"][0] == {
        "id": hire["id"],
        "name": "نیلوفر رضایی",
        "role": "حسابدار ارشد",
        "start_date": hire["start_date"],
        "status": listed["items"][0]["status"],
    }
    agent.act("usr_manager")
    assert [item["id"] for item in (await agent.ok("list_new_hires"))["items"]] == [hire["id"]]
    agent.act("usr_member")
    assert (await agent.ok("list_new_hires"))["items"] == []
    agent.act("usr_hr", scope="pazira.tasks:read")
    assert "insufficient-scope" in await agent.refused("list_new_hires")

    agent.act("usr_hr")
    seen = await agent.ok("get_new_hire_form", new_hire_id=hire["id"])
    assert seen["submitted"] is True
    assert seen["withheld"] == [
        "mobile",
        "email",
        "national_id",
        "birth_date",
        "address",
        "postal_code",
        "iban",
    ]
    assert seen["fields"]["first_name"] == "نیلوفر"
    assert seen["fields"]["last_name"] == "رضایی"
    assert seen["fields"]["father_name"] == "علی"
    assert seen["fields"]["role"] == "حسابدار ارشد"
    assert seen["fields"]["start_date"] == hire["start_date"]
    for secret in (NATIONAL_ID, SHEBA, person.email, "1999-08-03", "چهارباغ"):
        assert secret not in json.dumps(seen, ensure_ascii=False)
    agent.act("usr_hr", overlay=True)
    as_hr_overlay = await agent.ok("get_new_hire_form", new_hire_id=hire["id"])
    assert as_hr_overlay["withheld"] == seen["withheld"]
    agent.act("usr_reader")
    by_assistant = await agent.ok("get_new_hire_form", new_hire_id=hire["id"])
    assert by_assistant["withheld"] == seen["withheld"]
    assert NATIONAL_ID not in json.dumps(by_assistant)

    agent.act("usr_reader", overlay=True)
    form = await agent.ok("get_new_hire_form", new_hire_id=hire["id"])
    assert form["withheld"] == []
    assert form["fields"] == {
        "first_name": "نیلوفر",
        "last_name": "رضایی",
        "full_name": "نیلوفر رضایی",
        "father_name": "علی",
        "role": "حسابدار ارشد",
        "start_date": hire["start_date"],
        "mobile": scenario.mobile,
        "email": person.email,
        "national_id": NATIONAL_ID,
        "birth_date": "1999-08-03",
        "address": "اصفهان، خیابان چهارباغ",
        "postal_code": "1193653471",
        "iban": SHEBA,
    }
    empty = await agent.ok("get_new_hire_form", new_hire_id=other["id"])
    assert empty["submitted"] is False
    assert set(empty["fields"]) == {
        "first_name",
        "last_name",
        "full_name",
        "role",
        "start_date",
        "mobile",
    }
    assert "not-found" in await agent.refused("get_new_hire_form", new_hire_id="nh_missing")
    agent.act("usr_manager", overlay=True)
    assert "forbidden" in await agent.refused("get_new_hire_form", new_hire_id=hire["id"])
    agent.act("usr_member", overlay=True)
    assert "not-found" in await agent.refused("get_new_hire_form", new_hire_id=hire["id"])

    # the organisation's audit log in Core says what was read in full
    log = await scenario.audit_log(hire["id"], "personal_info.view_full", "bank_account.reveal")
    assert NATIONAL_ID not in log
