from datetime import UTC, date, datetime

from pazira_api.domain.calendar import WorkCalendar
from pazira_api.domain.journey import (
    DocumentSnapshot,
    JourneySnapshot,
    TaskSnapshot,
    checkin_dates,
    plan,
)

CAL = WorkCalendar.of([])
START = date(2026, 10, 24)  # Saturday


def kinds(snapshot: JourneySnapshot) -> dict[str, int]:
    counts: dict[str, int] = {}
    for timer in plan(snapshot, CAL):
        counts[timer.kind] = counts.get(timer.kind, 0) + 1
    return counts


def test_terminal_statuses_plan_nothing() -> None:
    for status in ("confirmed", "not_confirmed", "left", "withdrawn"):
        assert plan(JourneySnapshot("nh_1", status, START), CAL) == []


def test_invited_hire_gets_reminders_and_a_readiness_digest_only() -> None:
    snapshot = JourneySnapshot(
        "nh_1",
        "invited",
        START,
        tasks=[TaskSnapshot("tsk_1", "pending", date(2026, 10, 20), True)],
        documents=[
            DocumentSnapshot("doc_1", "requested", datetime(2026, 10, 1, 8, tzinfo=UTC)),
            DocumentSnapshot("doc_2", "accepted", datetime(2026, 10, 1, 8, tzinfo=UTC)),
        ],
    )
    assert kinds(snapshot) == {
        "task_reminder": 3,
        "task_escalation": 1,
        "doc_reminder": 3,
        "readiness_digest": 1,
    }


def test_inactive_done_or_undated_tasks_are_not_reminded() -> None:
    snapshot = JourneySnapshot(
        "nh_1",
        "invited",
        START,
        tasks=[
            TaskSnapshot("a", "pending", date(2026, 10, 20), True, active=False),
            TaskSnapshot("b", "done", date(2026, 10, 20), True),
            TaskSnapshot("c", "pending", None, True),
        ],
    )
    assert kinds(snapshot) == {"readiness_digest": 1}


def test_signed_contract_adds_start_messages_checkins_and_probation_alerts() -> None:
    snapshot = JourneySnapshot("nh_1", "preboarding", START, probation_end_date=date(2027, 1, 23))
    assert kinds(snapshot) == {
        "readiness_digest": 1,
        "welcome_message": 1,
        "first_day": 1,
        "checkin_open": 3,
        "checkin_reminder": 3,
        "checkin_close": 3,
        "probation_alert": 2,
        "probation_due": 1,
    }
    started = JourneySnapshot(
        "nh_1", "onboarding", START, probation_end_date=date(2027, 1, 23), probation_decided=True
    )
    assert "probation_due" not in kinds(started)
    assert "first_day" not in kinds(started)


def test_timer_keys_are_stable_for_replanning() -> None:
    snapshot = JourneySnapshot("nh_1", "preboarding", START, probation_end_date=date(2027, 1, 23))
    first = {t.key: t.due_at for t in plan(snapshot, CAL)}
    second = {t.key: t.due_at for t in plan(snapshot, CAL)}
    assert first == second
    moved = JourneySnapshot(
        "nh_1", "preboarding", date(2026, 11, 1), probation_end_date=date(2027, 1, 23)
    )
    assert set(first) != {t.key for t in plan(moved, CAL)}


def test_checkins_move_to_the_next_working_day() -> None:
    dates = checkin_dates(START, CAL, (30, 60, 90))
    assert dates["d30"] == date(2026, 11, 23)
    assert all(CAL.is_working_day(day) for day in dates.values())
    friday_start = checkin_dates(date(2026, 10, 24), CAL, (6,))
    assert friday_start == {"d6": date(2026, 10, 31)}
