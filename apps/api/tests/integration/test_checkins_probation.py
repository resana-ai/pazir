"""Journey timers, 30/60/90 check-ins with private free text, the probation review and the human
two-person decision, letters, and the MCP tools that must never decide for a person."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from pazira_api.db import system_session, tenant_session
from pazira_api.domain.calendar import tehran_today
from pazira_api.models import CheckIn, JourneyTimer, ProbationReview
from pazira_api.services import journeys
from pazira_common.persian import to_latin_digits

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def fire_until(scenario: Any, day: date) -> int:
    """Run the journeys worker with a clock on ``day`` (noon, Tehran)."""
    moment = datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=9)
    days = (moment - datetime.now(UTC)).total_seconds() / 86_400
    runtime = scenario.runtime(days_ahead=days)
    total = 0
    while handled := await journeys.run_due(runtime, batch=200):
        total += handled
    return total


async def test_timers_open_checkins_and_keep_free_text_private(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    async with system_session(scenario.app.state.sessionmaker) as session:
        kinds = {t.kind for t in (await session.scalars(select(JourneyTimer))).all()}
    assert {
        "welcome_message",
        "first_day",
        "checkin_open",
        "probation_alert",
        "probation_due",
        "task_reminder",
        "readiness_digest",
    } <= kinds
    start = date.fromisoformat(hire["start_date"])
    fired = await fire_until(scenario, start + timedelta(days=31))
    assert fired > 10
    # in Resana's bell: the manager and buddy on the first day, HR's digest, the check-ins
    assert {"first_day", "readiness_digest", "checkin_opened"} <= scenario.kinds(
        "usr_manager", "usr_buddy", "usr_hr", "usr_niloofar"
    )
    # the new hire's welcome by SMS, with the time and the buddy's name, and never an amount
    texts = scenario.sms(scenario.mobile)
    assert any("حامد نوری" in t for t in texts)
    shown = [
        str(n) for k in ("usr_manager", "usr_buddy", "usr_hr") for n in scenario.notifications(k)
    ]
    assert all("180000000" not in to_latin_digits(t).replace(",", "") for t in shown + texts)
    scenario.hr()
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["status"] == "onboarding"

    scenario.new_hire()
    mine = await scenario.ok("GET", "/v1/portal/check-ins")
    d30 = next(c for c in mine["items"] if c["milestone"] == "d30")
    assert d30["questions"]
    missing = await scenario.client.post(
        f"/v1/portal/check-ins/{d30['id']}", json={"answers": {"role_clarity": 4}}
    )
    assert missing.status_code == 422
    assert missing.json()["code"] == "checkin_answer_missing"
    answered = await scenario.ok(
        "POST",
        f"/v1/portal/check-ins/{d30['id']}",
        json={
            "answers": {
                "role_clarity": 4,
                "tools_access": 3,
                "team_connection": 5,
                "workload": "high",
                "anything_else": "حجم کار ماه اول زیاد بود",
            },
            "share_with_manager": False,
        },
    )
    assert answered["free_text"] == {"anything_else": "حجم کار ماه اول زیاد بود"}

    as_user("usr_manager")
    seen = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/check-ins")
    new_hire_view = next(
        c for c in seen["items"] if c["respondent"] == "new_hire" and c["milestone"] == "d30"
    )
    assert new_hire_view["answers"]["workload"] == "high"
    assert new_hire_view["free_text"] is None  # not shared with the manager
    own = next(c for c in seen["items"] if c["respondent"] == "manager" and c["milestone"] == "d30")
    await scenario.ok(
        "POST", f"/v1/check-ins/{own['id']}/responses", json={"answers": {"goal_progress": 4}}
    )
    task = await scenario.ok(
        "POST",
        f"/v1/check-ins/{new_hire_view['id']}/follow-up",
        201,
        json={"title_fa": "بازبینی حجم کار", "owner_role": "manager"},
    )
    assert task["source"] == "check_in"
    scenario.hr()
    hr_view = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/check-ins")
    assert any(c["free_text"] for c in hr_view["items"])
    listing = await scenario.ok("GET", "/v1/check-ins", params={"answered": "true"})
    assert len(listing["items"]) == 2
    report = await scenario.ok("GET", "/v1/reports/check-ins")
    assert report["milestones"]["d30"]["aggregate"] == {"respondents": 1, "hidden": True}
    questions = await scenario.ok("GET", "/v1/check-in-templates/d60")
    assert questions["new_hire"]["default"]
    changed = await scenario.ok(
        "PUT",
        "/v1/check-in-templates/d60",
        json={
            "audience": "new_hire",
            "questions": [
                {"id": "fit", "type": "scale", "text_fa": "چقدر جا افتاده‌اید؟", "required": True}
            ],
        },
    )
    assert changed["new_hire"]["number"] == 1
    assert not changed["new_hire"]["default"]


async def test_probation_needs_two_matching_human_decisions(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    client: AsyncClient = scenario.client
    reviews = await scenario.ok("GET", "/v1/probation-reviews")
    review_id = reviews["items"][0]["id"]
    due = date.fromisoformat(reviews["items"][0]["due_date"])
    await fire_until(scenario, due - timedelta(days=14))
    detail = await scenario.ok("GET", f"/v1/probation-reviews/{review_id}")
    assert detail["status"] == "open"
    assert detail["decision_roles"] == ["manager", "hr"]
    assert "ماده‌ی ۱۱" in detail["guidance"]["not_confirm"]["fa"]
    assert scenario.notified("usr_manager", "probation_alert")

    as_user("usr_manager")
    url = f"/v1/probation-reviews/{review_id}"
    etag = (await client.get(url)).headers["etag"]
    saved = await scenario.ok(
        "PUT",
        f"{url}/form",
        json={
            "goals": "بستن حساب‌های ماهانه",
            "progress": "خوب",
            "strengths": "دقت",
            "recommendation": "confirm",
        },
        headers={"If-Match": etag},
    )
    assert saved["form"]["goals"] == "بستن حساب‌های ماهانه"
    stale = await client.put(f"{url}/form", json={"goals": "x"}, headers={"If-Match": etag})
    assert stale.status_code == 412
    as_user("usr_manager", agent=True)
    by_agent = await client.post(f"{url}/decision", json={"decision": "confirm"})
    assert by_agent.status_code == 403
    as_user("usr_manager")
    extend = await client.post(
        f"{url}/decision",
        json={"decision": "extend", "extend_until": (due + timedelta(days=10)).isoformat()},
    )
    assert extend.status_code == 403
    assert extend.json()["code"] == "decision_not_allowed"
    first = await scenario.ok("POST", f"{url}/decision", json={"decision": "confirm"})
    assert first == {
        "status": "recorded",
        "final": False,
        "outcome": None,
        "waiting_for": ["hr"],
        "extended_until": None,
    }
    as_user("usr_buddy")
    assert (await client.post(f"{url}/decision", json={"decision": "confirm"})).status_code == 404
    scenario.hr()
    mismatch = await client.post(f"{url}/decision", json={"decision": "not_confirm"})
    assert mismatch.status_code == 409
    assert mismatch.json()["code"] == "decision_mismatch"
    final = await scenario.ok(
        "POST", f"{url}/decision", json={"decision": "confirm", "note": "موفق"}
    )
    assert final["outcome"] == "passed"
    events = await scenario.events("pazira.probation.ended")
    assert events[0]["data"]["outcome"] == "passed"
    assert set(events[0]["data"]) == {
        "new_hire_id",
        "tenant_id",
        "source_ref",
        "resana_user_id",
        "outcome",
        "ended_at",
    }
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["status"] == "confirmed"
    letter = await scenario.ok("POST", f"{url}/letter", 201)
    assert letter["kind"] == "probation_confirmed"
    scenario.new_hire()
    letters = await scenario.ok("GET", "/v1/portal/letters")
    assert [x["kind"] for x in letters["items"]] == ["probation_confirmed"]
    scenario.hr()
    again = await client.post(f"{url}/decision", json={"decision": "confirm"})
    assert again.status_code == 409


async def test_no_decision_on_the_last_day_only_escalates(scenario: Any) -> None:
    hire, _ = await scenario.signed_hire()
    reviews = await scenario.ok("GET", "/v1/probation-reviews")
    due = date.fromisoformat(reviews["items"][0]["due_date"])
    await fire_until(scenario, due + timedelta(days=1))
    assert scenario.notified("usr_ceo", "probation_due_no_decision")  # the signatory
    detail = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}")
    assert detail["status"] in {"onboarding", "probation"}  # never decided automatically
    assert await scenario.events("pazira.probation.ended") == []


async def test_left_during_probation_publishes_left(scenario: Any) -> None:
    hire, _ = await scenario.signed_hire()
    async with tenant_session(scenario.app.state.sessionmaker, scenario.org()) as session:
        await session.execute(update(CheckIn).values(status="closed"))
    await fire_until(scenario, date.fromisoformat(hire["start_date"]) + timedelta(days=1))
    left = await scenario.ok(
        "POST",
        f"/v1/new-hires/{hire['id']}/left",
        json={"left_on": tehran_today().isoformat(), "reason_category": "resigned"},
    )
    assert left["status"] == "left"
    events = await scenario.events("pazira.probation.ended")
    assert events[0]["data"]["outcome"] == "left"
    async with system_session(scenario.app.state.sessionmaker) as session:
        statuses = {r.status for r in (await session.scalars(select(ProbationReview))).all()}
    assert statuses == {"cancelled"}


async def test_mcp_never_decides_for_a_person(scenario: Any, as_user: Callable[..., Any]) -> None:
    hire, _ = await scenario.signed_hire()
    reviews = await scenario.ok("GET", "/v1/probation-reviews")
    review_id = reviews["items"][0]["id"]
    scopes = frozenset(
        {
            "pazira.probation:write",
            "pazira.new_hires:write",
            "pazira.new_hires:read",
            "pazira.contracts:write",
            "pazira.tasks:read",
            "pazira.tasks:write",
        }
    )
    # an MCP client HR connected to Resana: its tokens carry ``act`` (the agent)
    as_user("usr_hr", scopes=scopes, agent=True)
    headers = {
        "accept": "application/json, text/event-stream",
        "content-type": "application/json",
        "x-resana-org": "org_test",
    }

    async def call(tool: str, /, **arguments: Any) -> dict[str, Any]:
        response = await scenario.client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            },
        )
        result: dict[str, Any] = response.json()["result"]
        return result

    await scenario.client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "1"},
            },
        },
    )
    refused = await call(
        "complete_probation_review", probation_review_id=review_id, decision="confirm"
    )
    assert refused["structuredContent"]["status"] == "requires_human"
    assert refused["structuredContent"]["draft_id"] is None
    assert refused["structuredContent"]["form_url"].endswith(review_id)

    status = await call("get_onboarding_status", new_hire_id=hire["id"])
    item = status["structuredContent"]["items"][0]
    assert item["contract_status"] == "completed"
    assert NATIONAL_ID_ABSENT(item)
    started = await call(
        "start_onboarding",
        name="رضا قاسمی",
        mobile="09126667788",
        position_title="انباردار",
        start_date=scenario.start_date(),
        employment_kind="temporary",
        source_ref={"product": "niroo", "ref_id": "cand_9"},
    )
    assert started["structuredContent"]["status"] == "draft"
    duplicate = await call(
        "start_onboarding",
        name="رضا قاسمی",
        mobile="09126667788",
        position_title="انباردار",
        start_date=scenario.start_date(),
        employment_kind="temporary",
    )
    assert duplicate["isError"]
    assert "possible_duplicate_of" in duplicate["content"][0]["text"]
    far = await call(
        "start_onboarding",
        name="کاوه مرادی",
        mobile="09127778899",
        position_title="انباردار",
        start_date="9999-12-31",
        employment_kind="temporary",
    )
    assert far["isError"]
    assert "start_date must be between 1900 and 2100" in far["content"][0]["text"]
    tasks = await call("list_onboarding_tasks", assignee="me")
    mine = tasks["structuredContent"]["items"]
    assert {t["owner_role"] for t in mine} == {"hr"}  # HR's fixed tasks
    assert "national" not in str(mine)

    as_user("usr_hr", scopes=scopes)  # the person, from an MCP client of their own
    first = await call(
        "complete_probation_review", probation_review_id=review_id, decision="confirm"
    )
    assert first["structuredContent"]["status"] == "confirmation_required"
    token = first["structuredContent"]["confirm_token"]
    wrong = await call(
        "complete_probation_review",
        probation_review_id=review_id,
        decision="not_confirm",
        confirm_token=token,
    )
    assert wrong["isError"]
    recorded = await call(
        "complete_probation_review",
        probation_review_id=review_id,
        decision="confirm",
        confirm_token=token,
    )
    assert recorded["structuredContent"]["status"] == "recorded"
    assert recorded["structuredContent"]["final"] is False


def NATIONAL_ID_ABSENT(item: dict[str, Any]) -> bool:  # noqa: N802 - reads as an assertion
    text = str(item)
    return "0084575948" not in text and "IR82" not in text and "180000000" not in text


async def test_checkins_are_reminded_then_closed(scenario: Any) -> None:
    hire, _ = await scenario.signed_hire()
    client: AsyncClient = scenario.client
    start = date.fromisoformat(hire["start_date"])
    await fire_until(scenario, start + timedelta(days=31))
    listing = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/check-ins")
    d30 = [c for c in listing["items"] if c["milestone"] == "d30"]
    assert {c["status"] for c in d30} == {"open"}
    due = await scenario.ok("GET", "/v1/check-ins", params={"due": "true", "milestone": "d30"})
    assert len(due["items"]) == 2
    reminded = await scenario.ok("POST", f"/v1/check-ins/{d30[0]['id']}/remind", 202)
    assert reminded.content == b""  # documented as a 202 without a body
    assert scenario.notified("usr_manager", "checkin_reminder")
    assert scenario.notified("usr_niloofar", "checkin_reminder")
    assert not scenario.notified("usr_buddy", "checkin_reminder")
    await fire_until(scenario, start + timedelta(days=55))
    listing = await scenario.ok("GET", f"/v1/new-hires/{hire['id']}/check-ins")
    assert {c["status"] for c in listing["items"] if c["milestone"] == "d30"} == {"closed"}
    late = await client.post(f"/v1/check-ins/{d30[0]['id']}/remind")
    assert late.status_code == 409
    scenario.new_hire()
    closed = await client.post(
        f"/v1/portal/check-ins/{d30[0]['id']}", json={"answers": {"role_clarity": 4}}
    )
    assert closed.status_code in {404, 409}


@pytest.mark.parametrize(
    "questions",
    [
        [{"id": "q", "type": "essay", "text_fa": "چطور گذشت؟"}],
        [{"id": "q", "type": "choice", "text_fa": "کدام؟", "options": ["تنها گزینه"]}],
        [{"id": "q", "type": "scale", "text_fa": " "}],
        [
            {"id": "q", "type": "scale", "text_fa": "یک"},
            {"id": "q", "type": "scale", "text_fa": "دو"},
        ],
    ],
)
async def test_checkin_questions_are_validated(scenario: Any, questions: list[Any]) -> None:
    await scenario.setup_org()
    scenario.hr()
    response = await scenario.client.put(
        "/v1/check-in-templates/d90", json={"audience": "manager", "questions": questions}
    )
    assert response.status_code == 422, response.text
    unknown = await scenario.client.put(
        "/v1/check-in-templates/d45",
        json={"audience": "manager", "questions": [{"id": "q", "type": "scale", "text_fa": "؟"}]},
    )
    assert unknown.status_code == 404
