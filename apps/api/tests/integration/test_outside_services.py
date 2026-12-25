"""The first week outside Pazira: invitations in Resana Core's calendar
(``PAZIRA_CALENDAR_INVITES``) and the previous Core's mailbox (``PAZIRA_LEGACY_MAILBOX``). Nothing
is lost when they are off or when Core refuses an event."""

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select

from pazira_api.db import system_session
from pazira_api.models import AgendaItem
from pazira_api.platform.http import HttpPlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def invites_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAZIRA_CALENDAR_INVITES", "true")


@pytest.fixture
def mailbox_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAZIRA_LEGACY_MAILBOX", "true")


async def event_ids(scenario: Any, hire_id: str) -> dict[str, str | None]:
    """The calendar event each item of the hire's first week points at (title → event id)."""
    async with system_session(scenario.app.state.sessionmaker) as session:
        rows = (
            await session.scalars(select(AgendaItem).where(AgendaItem.new_hire_id == hire_id))
        ).all()
    return {row.title: row.calendar_event_id for row in rows}


async def calendar_changes(scenario: Any, change: str, nth: int = 1) -> dict[str, Any]:
    import json

    raw = await scenario.core_event(
        "core.calendar.changed",
        lambda d: d["product"] == "pazira" and d["change"] == change,
        nth,
    )
    data: dict[str, Any] = json.loads(raw)["data"]
    return data


async def test_the_first_week_becomes_calendar_events_with_invitations(
    invites_on: None, scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    day = hire["start_date"]
    agenda = f"/v1/new-hires/{hire['id']}/agenda"
    manager = scenario.people.person("usr_manager")
    as_user("usr_manager")
    await scenario.ok("POST", agenda, 201, json={"preset": "first_day"})
    room = (
        await scenario.ok(
            "POST",
            agenda,
            201,
            json={
                "title": "تحویل لپ‌تاپ",
                "starts_at": f"{day}T15:00:00+03:30",
                "place": "واحد فناوری",
                "with_user_ids": [scenario.uid("usr_manager")],
            },
        )
    )["items"][0]
    assert set((await event_ids(scenario, hire["id"])).values()) == {None}  # nothing before publish

    published = (await scenario.ok("POST", f"{agenda}/publish"))["items"]
    ids = await event_ids(scenario, hire["id"])
    assert len(ids) == len(published) == 4
    assert all(str(event).startswith("cal_") for event in ids.values()), ids
    assert len(set(ids.values())) == 4  # one event each
    for nth in range(1, 5):
        assert (await calendar_changes(scenario, "created", nth))["event_id"] in ids.values()
    # the colleague in the item and the new hire (a Resana person since they claimed their
    # invitation) get Core's invitation in the language they read
    started = scenario.started
    scenario.core.wait_mail(
        manager.email,
        after=started,
        accept=lambda text: "تحویل لپ‌تاپ" in text and "واحد فناوری" in text,
    )
    hire_person = scenario.people.person(scenario.hire_key)
    scenario.core.wait_mail(
        hire_person.email, after=started, accept=lambda text: "تحویل لپ‌تاپ" in text
    )

    # publishing again changes nothing in the calendar
    await scenario.ok("POST", f"{agenda}/publish")
    assert await event_ids(scenario, hire["id"]) == ids

    # a moved item is the same event, updated; Core tells its people
    moved = await scenario.ok("PATCH", f"/v1/agenda-items/{room['id']}", json={"place": "اتاق 2"})
    assert (await event_ids(scenario, hire["id"]))["تحویل لپ‌تاپ"] == ids["تحویل لپ‌تاپ"]
    assert (await calendar_changes(scenario, "updated"))["event_id"] == ids["تحویل لپ‌تاپ"]
    scenario.core.wait_mail(manager.email, after=started, accept=lambda text: "اتاق 2" in text)
    assert moved["version"] > room["version"]

    # a removed item is cancelled
    assert (await scenario.client.delete(f"/v1/agenda-items/{room['id']}")).status_code == 204
    assert (await calendar_changes(scenario, "cancelled"))["event_id"] == ids["تحویل لپ‌تاپ"]
    log = await scenario.audit_log(hire["id"], "agenda.calendar")
    assert "agenda.welcome_mail" not in log  # that is the previous Core's


async def test_by_default_the_plan_is_published_without_calendar_events(
    scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    agenda = f"/v1/new-hires/{hire['id']}/agenda"
    as_user("usr_manager")
    await scenario.ok("POST", agenda, 201, json={"preset": "first_day"})
    published = (await scenario.ok("POST", f"{agenda}/publish"))["items"]
    assert all(item["published_at"] and item["meeting_url"] is None for item in published)
    assert set((await event_ids(scenario, hire["id"])).values()) == {None}
    # the new hire is told as before: in the app and by e-mail
    assert "first_week_published" in scenario.kinds("usr_niloofar")
    removed = await scenario.client.delete(f"/v1/agenda-items/{published[0]['id']}")
    assert removed.status_code == 204


async def test_an_event_core_refuses_never_stops_the_first_week(
    invites_on: None, scenario: Any, as_user: Callable[..., Any]
) -> None:
    hire, _ = await scenario.signed_hire()
    day = hire["start_date"]
    agenda = f"/v1/new-hires/{hire['id']}/agenda"
    as_user("usr_manager")
    await scenario.ok(
        "POST",
        agenda,
        201,
        json={
            "title": "کارگاه یک‌روزه",
            "starts_at": f"{day}T07:00:00+03:30",
            "ends_at": f"{day}T21:00:00+03:30",  # Core's events are at most 12 hours long
        },
    )
    await scenario.ok("POST", agenda, 201, json={"preset": "first_day"})
    published = (await scenario.ok("POST", f"{agenda}/publish"))["items"]
    assert all(item["published_at"] for item in published)
    ids = await event_ids(scenario, hire["id"])
    assert ids["کارگاه یک‌روزه"] is None
    assert [e for title, e in ids.items() if title != "کارگاه یک‌روزه" and e]  # the rest went
    scenario.new_hire()
    assert len((await scenario.ok("GET", "/v1/portal/first-week"))["items"]) == len(published)


async def test_the_previous_cores_mailbox_sends_the_welcome_letter_instead_of_core_mail(
    mailbox_on: None,
    scenario: Any,
    as_user: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resana Core v2 has no integrations hub, so the previous Core's answer is played here: the
    request is the one ``PAZIRA_LEGACY_MAILBOX`` sends it (tests/unit/test_platform_legacy.py)."""
    sent: list[dict[str, Any]] = []

    async def integration_call(self: Any, **call: Any) -> dict[str, Any] | None:
        sent.append(call)
        return {"message_id": "msg_1"}

    monkeypatch.setattr(HttpPlatform, "integration_call", integration_call)
    hire, _ = await scenario.signed_hire()
    day = hire["start_date"]
    agenda = f"/v1/new-hires/{hire['id']}/agenda"
    as_user("usr_manager")
    await scenario.ok("POST", agenda, 201, json={"preset": "first_day"})
    await scenario.ok(
        "POST",
        agenda,
        201,
        json={"title": "تحویل لپ‌تاپ", "starts_at": f"{day}T15:00:00+03:30", "place": "واحد فناوری"},
    )
    await scenario.ok("POST", f"{agenda}/publish")
    [letter] = sent
    assert letter["provider"] == "google"
    assert letter["action"] == "send_mail"
    assert letter["idempotency_key"] == f"welcome:{hire['id']}"
    person = scenario.people.person(scenario.hire_key)
    arguments = letter["arguments"]
    assert arguments["to"] == person.email
    assert arguments["subject"] == "خوش آمدید — برنامه‌ی هفته‌ی اول شما"
    assert arguments["text"].startswith("نیلوفر رضایی عزیز، سلام")
    assert "- 15:00 تحویل لپ‌تاپ (واحد فناوری)" in arguments["text"]
    assert arguments["text"].rstrip().endswith("/first-week")
    assert "agenda.welcome_mail" in await scenario.audit_log(hire["id"], "agenda.welcome_mail")
