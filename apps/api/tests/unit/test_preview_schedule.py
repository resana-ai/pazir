"""The agent sees the same working-day schedule as HR, without employee or access data."""

from datetime import date

from pazira_api.domain.calendar import WorkCalendar
from pazira_api.services.onboarding import preview_schedule


def test_preview_respects_holidays_dependencies_and_ignores_private_fields() -> None:
    rows = preview_schedule(
        [
            {
                "id": "desk",
                "title_fa": "آماده‌سازی میز",
                "owner_role": "it",
                "offset_days": 1,
                "depends_on": ["entry"],
                "assignee_user_id": "usr_private",
                "access_items": ["vault"],
                "required": False,
            },
            {
                "id": "entry",
                "title_fa": "تأیید ورود",
                "offset_days": -1,
                "gate": "offer_accepted",
            },
        ],
        start_date=date(2026, 12, 17),
        calendar=WorkCalendar.of([date(2026, 12, 19)]),
        insurance_due_day=None,
    )
    assert [item["template_task_id"] for item in rows] == [
        "entry",
        "desk",
        "fixed:personnel_file",
        "fixed:insurance_list",
    ]
    assert rows[0]["due_date"] == "2026-12-16"
    assert rows[0]["gate"] == "offer_accepted"
    assert rows[1]["due_date"] == "2026-12-20"
    assert rows[1]["owner_role"] == "it"
    assert not rows[1]["required"]
    assert rows[1]["depends_on"] == ["entry"]
    assert "usr_private" not in str(rows)
    assert "vault" not in str(rows)
    assert all(not {"access_items", "assignee_user_id", "extra"}.intersection(row) for row in rows)


def test_empty_template_keeps_mandatory_hr_tasks_and_insurance_calendar() -> None:
    rows = preview_schedule(
        [], start_date=date(2026, 12, 17), calendar=WorkCalendar(), insurance_due_day=25
    )
    assert len(rows) == 2
    assert all(row["required"] and row["owner_role"] == "hr" for row in rows)
    assert all(row["due_date"] >= "2026-12-17" for row in rows)
