"""Onboarding templates → concrete tasks with real owners and working-day due dates.

A template task has an owner role (hr, it, manager, buddy, new_hire), a gate (`offer_accepted` or
`contract_signed`) and a due offset in working days relative to the start date. Two fixed HR
tasks exist for every new hire: the monthly insurance-list reminder and the personnel file.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pazira_api.domain.calendar import WorkCalendar
from pazira_common.jalali import MONTHS_EN, MONTHS_FA, to_gregorian, to_jalali
from pazira_common.persian import to_persian_digits

OWNER_ROLES = ("hr", "it", "manager", "buddy", "new_hire")
GATES = ("offer_accepted", "contract_signed")
FIXED_KINDS = ("insurance_list_reminder", "personnel_file")


@dataclass(frozen=True)
class People:
    """Who fills each owner role for this new hire (None = unknown → HR with a warning)."""

    hr: str | None
    manager: str | None = None
    buddy: str | None = None
    it: str | None = None
    new_hire: str | None = None


@dataclass(frozen=True)
class TaskDraft:
    template_task_id: str
    kind: str
    title_fa: str
    title_en: str
    owner_role: str
    assignee_user_id: str | None
    gate: str
    due_date: date
    required: bool
    depends_on: tuple[str, ...] = ()
    access_items: tuple[str, ...] = ()
    unassigned_fallback: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def insurance_due_date(start: date, due_day: int, calendar: WorkCalendar) -> date:
    """The organisation's due day of the Jalali month the person starts in (or the next month
    when that day has already passed), moved to a working day."""
    jd = to_jalali(start)
    year, month = jd.year, jd.month
    if jd.day > due_day:
        month += 1
        if month == 13:
            year, month = year + 1, 1
    day = min(due_day, 29 if month == 12 else 30 if month > 6 else 31)
    return calendar.previous_working_day(to_gregorian(year, month, day))


def materialize(
    template_tasks: Sequence[Mapping[str, Any]],
    *,
    start_date: date,
    people: People,
    calendar: WorkCalendar,
    insurance_due_day: int | None,
) -> list[TaskDraft]:
    """Tasks of a template plus the fixed HR tasks; each due date is in working days."""
    drafts: list[TaskDraft] = []
    for item in template_tasks:
        role = str(item.get("owner_role", "hr"))
        assignee = getattr(people, role, None) if role in OWNER_ROLES else None
        fallback = assignee is None and role != "hr"
        offset = int(item.get("offset_days", 0))
        drafts.append(
            TaskDraft(
                template_task_id=str(item["id"]),
                kind=str(item.get("kind", "generic")),
                title_fa=str(item.get("title_fa", "")),
                title_en=str(item.get("title_en", item.get("title_fa", ""))),
                owner_role=role,
                assignee_user_id=assignee or people.hr,
                gate=str(item.get("gate", "contract_signed")),
                due_date=calendar.add_working_days(start_date, offset),
                required=bool(item.get("required", True)),
                depends_on=tuple(str(d) for d in item.get("depends_on", [])),
                access_items=tuple(str(a) for a in item.get("access_items", [])),
                unassigned_fallback=fallback,
            )
        )
    month = to_jalali(start_date)
    label_fa = to_persian_digits(f"{MONTHS_FA[month.month - 1]} {month.year}")
    label_en = f"{MONTHS_EN[month.month - 1]} {month.year}"
    due = (
        insurance_due_date(start_date, insurance_due_day, calendar)
        if insurance_due_day
        else calendar.add_working_days(start_date, 5)
    )
    drafts.append(
        TaskDraft(
            template_task_id="fixed:insurance_list",
            kind="insurance_list_reminder",
            title_fa=f"افزودن به لیست بیمه‌ی {label_fa}",
            title_en=f"Add to the {label_en} insurance list",
            owner_role="hr",
            assignee_user_id=people.hr,
            gate="contract_signed",
            due_date=due,
            required=True,
            extra={
                "checklist": [
                    "national_id",
                    "birth_date",
                    "insurance_no",
                    "start_date",
                    "job_title",
                    "monthly_wage",
                ]
            },
        )
    )
    drafts.append(
        TaskDraft(
            template_task_id="fixed:personnel_file",
            kind="personnel_file",
            title_fa="تشکیل پرونده‌ی پرسنلی",
            title_en="Create the personnel file",
            owner_role="hr",
            assignee_user_id=people.hr,
            gate="contract_signed",
            due_date=calendar.add_working_days(start_date, 3),
            required=True,
        )
    )
    return drafts


def unmet_dependencies(task_depends_on: Sequence[str], done_template_ids: set[str]) -> list[str]:
    return [d for d in task_depends_on if d not in done_template_ids]
