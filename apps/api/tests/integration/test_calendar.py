"""The team calendar: a window of days with first days, signing deadlines, check-ins, ends of
probation and tasks due; what a manager, an assignee and a narrow token see; the .ics download."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pytest

from pazira_api.domain.calendar import tehran_today

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def window(first: date, days: int) -> dict[str, str]:
    return {"from": first.isoformat(), "to": (first + timedelta(days=days)).isoformat()}


def of_kind(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [e for e in data["events"] if e["kind"] == kind]


async def test_the_calendar_puts_each_thing_on_its_day(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    await scenario.setup_org()
    signed = await scenario.create_hire()
    await scenario.invite_and_claim(signed["id"])
    await scenario.consent_and_profile()
    contract_id, sha = await scenario.approved_and_sent(signed["id"])
    await scenario.create_hire(
        name_fa="کاوه مرادی",
        mobile="0912 555 0101",
        email="kaveh@example.com",
        position_title="کارشناس فروش",
        manager_user_id=scenario.uid("usr_member"),
        buddy_user_id=None,
    )
    today = tehran_today()
    start = date.fromisoformat(signed["start_date"])

    scenario.hr()
    data = await scenario.ok("GET", "/v1/calendar", params=window(today, 45))
    assert data["from"] == today.isoformat()
    assert data["today"] == today.isoformat()
    assert data["kinds"] == [
        "start",
        "signing_deadline",
        "check_in",
        "probation_due",
        "tasks_due",
    ]
    assert data["weekend"] == [4]
    assert [e["day"] for e in data["events"]] == sorted(e["day"] for e in data["events"])

    starts = {e["name_fa"]: e for e in of_kind(data, "start")}
    assert set(starts) == {"نیلوفر رضایی", "کاوه مرادی"}
    assert starts["نیلوفر رضایی"]["day"] == signed["start_date"]
    assert starts["نیلوفر رضایی"]["readiness"] in {"ready", "at_risk", "blocked"}
    assert starts["کاوه مرادی"]["position_title"] == "کارشناس فروش"

    deadlines = of_kind(data, "signing_deadline")
    assert [(d["name_fa"], d["ref_id"], d["status"]) for d in deadlines] == [
        ("نیلوفر رضایی", contract_id, "sent")
    ]
    assert not deadlines[0]["overdue"]
    assert data["counts"]["start"] == 2
    assert data["counts"]["signing_deadline"] == 1
    assert of_kind(data, "check_in") == []

    # both signatures: the deadline is gone, the journey is planned and tasks have due dates
    await scenario.employee_signs(contract_id, sha)
    await scenario.employer_signs(contract_id, sha)
    scenario.hr()
    data = await scenario.ok("GET", "/v1/calendar", params=window(today, 45))
    assert of_kind(data, "signing_deadline") == []
    assert {e["name_fa"]: e["status"] for e in of_kind(data, "start")} == {
        "نیلوفر رضایی": "preboarding",
        "کاوه مرادی": "draft",
    }
    due = of_kind(data, "tasks_due")
    assert due
    assert all(e["new_hire_id"] is None and e["count"] > 0 for e in due)
    assert data["counts"]["tasks_due"] == sum(e["count"] for e in due)

    # check-ins that are still to come sit on the day they open, taken from the journey's timers
    later = await scenario.ok("GET", "/v1/calendar", params=window(start + timedelta(days=20), 60))
    planned = of_kind(later, "check_in")
    assert {(c["name_fa"], c["milestone"], c["status"]) for c in planned} >= {
        ("نیلوفر رضایی", "d30", "planned"),
        ("نیلوفر رضایی", "d60", "planned"),
    }
    review = (await scenario.ok("GET", "/v1/probation-reviews"))["items"][0]
    around = await scenario.ok(
        "GET",
        "/v1/calendar",
        params={
            **window(date.fromisoformat(review["due_date"]) - timedelta(days=3), 6),
            "kinds": ["probation_due"],
        },
    )
    assert around["kinds"] == ["probation_due"]
    assert [(e["name_fa"], e["ref_id"], e["status"]) for e in around["events"]] == [
        ("نیلوفر رضایی", review["id"], "scheduled")
    ]

    # a manager sees their own team; an assignee without a team sees only how many tasks are due
    as_user("usr_manager")
    team = await scenario.ok("GET", "/v1/calendar", params=window(today, 45))
    assert {e["name_fa"] for e in team["events"] if e["name_fa"]} == {"نیلوفر رضایی"}
    assert of_kind(team, "signing_deadline") == []
    as_user("usr_it")
    mine = await scenario.ok("GET", "/v1/calendar", params=window(today, 45))
    assert {e["kind"] for e in mine["events"]} <= {"tasks_due"}
    assert all(e["name_fa"] is None for e in mine["events"])

    # a token reads the kinds whose resource it may read, and nothing else through the calendar
    as_user("usr_hr", scopes=frozenset({"pazira.new_hires:read"}))
    narrow = await scenario.ok("GET", "/v1/calendar", params=window(today, 45))
    assert narrow["kinds"] == ["start"]
    assert {e["kind"] for e in narrow["events"]} == {"start"}
    assert set(narrow["counts"]) == {"start"}

    as_user("usr_other", org="org_other")
    elsewhere = await scenario.ok(
        "GET", "/v1/calendar", params=window(today, 45), headers={"X-Resana-Org": "org_other"}
    )
    assert elsewhere["events"] == []


async def test_the_calendar_window_is_checked_and_downloads_as_ics(scenario: Any) -> None:
    hire, _ = await scenario.signed_hire()
    today = tehran_today()
    scenario.hr()
    backwards = await scenario.client.get(
        "/v1/calendar", params={"from": today.isoformat(), "to": "2020-01-01"}
    )
    assert backwards.status_code == 422
    too_long = await scenario.client.get("/v1/calendar", params=window(today, 62))
    assert too_long.status_code == 422
    assert (await scenario.client.get("/v1/calendar", params=window(today, 61))).status_code == 200
    unknown = await scenario.client.get(
        "/v1/calendar", params={**window(today, 10), "kinds": ["wages"]}
    )
    assert unknown.status_code == 422
    assert (await scenario.client.get("/v1/calendar")).status_code == 422

    feed = await scenario.client.get("/v1/calendar.ics", params=window(today, 45))
    assert feed.status_code == 200
    assert feed.headers["content-type"].startswith("text/calendar")
    assert "attachment" in feed.headers["content-disposition"]
    assert feed.headers["cache-control"] == "no-store"
    body = feed.text
    assert body.startswith("BEGIN:VCALENDAR")
    unfolded = body.replace("\r\n ", "")
    assert "SUMMARY:اولین روز کاری — نیلوفر رضایی" in unfolded
    assert f"DTSTART;VALUE=DATE:{hire['start_date'].replace('-', '')}" in unfolded
    assert f"/new-hires/{hire['id']}" in unfolded
    assert "wage" not in unfolded.lower()
    due = [line for line in unfolded.splitlines() if "کار در سررسید" in line]
    assert due
    assert all(line.removeprefix("SUMMARY:")[0] in "۱۲۳۴۵۶۷۸۹" for line in due)
    english = await scenario.client.get(
        "/v1/calendar.ics",
        params={**window(today, 45), "kinds": ["start"]},
        headers={"Accept-Language": "en"},
    )
    lines = english.text.replace("\r\n ", "").splitlines()
    assert [line for line in lines if line.startswith("SUMMARY:")] == [
        "SUMMARY:First day — نیلوفر رضایی"
    ]
    assert "X-WR-CALNAME:Pazira calendar" in lines
