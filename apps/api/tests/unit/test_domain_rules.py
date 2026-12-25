from datetime import date

import pytest

from pazira_api.catalog import DEFAULT_ONBOARDING_TASKS
from pazira_api.domain.calendar import WorkCalendar
from pazira_api.domain.checkins import (
    DEFAULT_QUESTIONS,
    aggregate,
    split_free_text,
    validate_answers,
)
from pazira_api.domain.importing import parse_csv, parse_date
from pazira_api.domain.lifecycle import DomainError, can, ensure, not_null, withdrawal_stage
from pazira_api.domain.onboarding import People, insurance_due_date, materialize, unmet_dependencies
from pazira_api.domain.probation import DecisionPolicy, Vote, check_vote, is_final, outcome_of
from pazira_api.domain.readiness import ReadinessInput, assess

CAL = WorkCalendar.of([])


# --- lifecycles ----------------------------------------------------------------------------------


def test_a_patch_clears_optional_fields_only() -> None:
    not_null({"notes": None, "title": "x"}, "title", "starts_at")
    with pytest.raises(DomainError) as exc:
        not_null({"starts_at": None, "title": None}, "title", "starts_at")
    assert (exc.value.status, exc.value.extra) == (422, {"fields": ["starts_at", "title"]})


def test_contract_cannot_be_signed_before_approval() -> None:
    assert can("contract", "approved", "sent")
    assert not can("contract", "draft", "sent")
    with pytest.raises(DomainError) as caught:
        ensure("contract", "draft", "employee_signed")
    assert caught.value.slug == "invalid-transition"
    assert caught.value.extra == {"current": "draft", "target": "employee_signed"}


def test_withdrawal_stage() -> None:
    assert withdrawal_stage("invited") == "before_offer"
    assert withdrawal_stage("offer_accepted") == "before_contract"
    assert withdrawal_stage("preboarding") == "before_start"


# --- readiness -----------------------------------------------------------------------------------


def test_readiness() -> None:
    today, start = date(2026, 10, 21), date(2026, 10, 24)
    ready = assess(ReadinessInput(start, today, True, agenda_published=True))
    assert (ready.readiness, ready.gaps) == ("ready", [])
    no_contract = assess(ReadinessInput(start, today, False, agenda_published=True))
    assert no_contract.readiness == "blocked"
    missing_close = assess(ReadinessInput(start, today, True, documents_missing=2))
    assert missing_close.readiness == "blocked"
    assert {"code": "documents_missing", "count": 2} in missing_close.gaps
    far = assess(ReadinessInput(date(2026, 11, 20), today, True, documents_missing=1))
    assert far.readiness == "at_risk"
    review = assess(
        ReadinessInput(
            start,
            today,
            True,
            documents_pending_review=1,
            tasks_open_before_start=1,
            documents_rejected=1,
            tasks_overdue=1,
            agenda_published=True,
        )
    )
    assert [g["code"] for g in review.gaps] == [
        "documents_rejected",
        "documents_pending_review",
        "tasks_overdue",
        "tasks_open_before_start",
    ]


# --- check-ins -----------------------------------------------------------------------------------


def test_checkin_answers_are_validated_and_free_text_separated() -> None:
    questions = DEFAULT_QUESTIONS["new_hire"]
    answers = {
        "role_clarity": 4,
        "tools_access": "5",
        "team_connection": 3,
        "workload": "right",
        "anything_else": "  همه‌چیز خوب است  ",
    }
    clean = validate_answers(questions, answers)
    assert clean["tools_access"] == 5
    structured, free = split_free_text(questions, clean)
    assert free == {"anything_else": "همه‌چیز خوب است"}
    assert "anything_else" not in structured


@pytest.mark.parametrize(
    ("patch", "slug"),
    [
        ({"role_clarity": None}, "checkin-answer-missing"),
        ({"role_clarity": 6}, "validation-error"),
        ({"workload": "huge"}, "validation-error"),
        ({"anything_else": "x" * 2001}, "validation-error"),
    ],
)
def test_bad_checkin_answers(patch: dict[str, object], slug: str) -> None:
    answers = {"role_clarity": 4, "tools_access": 5, "team_connection": 3, "workload": "low"}
    with pytest.raises(DomainError) as caught:
        validate_answers(DEFAULT_QUESTIONS["new_hire"], {**answers, **patch})
    assert caught.value.slug == slug


def test_aggregates_hide_groups_below_five() -> None:
    assert aggregate([{"q": 3}] * 4) == {"respondents": 4, "hidden": True}
    shown = aggregate([{"q": 3, "c": "low"}, {"q": 5, "c": "low"}, *[{"q": 4}] * 3])
    assert shown["means"] == {"q": 4}
    assert shown["choices"] == {"c": {"low": 2}}


# --- probation -----------------------------------------------------------------------------------


def test_two_person_rule() -> None:
    policy = DecisionPolicy()
    end = date(2027, 1, 23)
    manager = Vote("usr_m", "manager", "confirm")
    check_vote(policy, manager, end, [])
    assert not is_final(policy, [manager])
    hr = Vote("usr_h", "hr", "confirm")
    check_vote(policy, hr, end, [manager])
    assert is_final(policy, [manager, hr])
    assert outcome_of("confirm") == "passed"
    assert outcome_of("extend") is None
    with pytest.raises(DomainError) as mismatch:
        check_vote(policy, Vote("usr_h", "hr", "not_confirm"), end, [manager])
    assert mismatch.value.slug == "decision-mismatch"
    with pytest.raises(DomainError) as twice:
        check_vote(policy, manager, end, [manager])
    assert twice.value.slug == "conflict"


def test_who_may_decide_and_extensions() -> None:
    end = date(2027, 1, 23)
    with pytest.raises(DomainError) as outsider:
        check_vote(DecisionPolicy(), Vote("u", "buddy", "confirm"), end, [])
    assert outsider.value.slug == "decision-not-allowed"
    with pytest.raises(DomainError) as no_extension:
        check_vote(DecisionPolicy(), Vote("u", "hr", "extend", date(2027, 2, 1)), end, [])
    assert no_extension.value.slug == "decision-not-allowed"
    allowed = DecisionPolicy(allow_extension=True, max_extension_days=30)
    check_vote(allowed, Vote("u", "hr", "extend", date(2027, 2, 10)), end, [])
    with pytest.raises(DomainError):
        check_vote(allowed, Vote("u", "hr", "extend", date(2027, 3, 30)), end, [])
    with pytest.raises(DomainError):
        check_vote(allowed, Vote("u", "hr", "extend", None), end, [])
    with pytest.raises(DomainError):
        check_vote(allowed, Vote("u", "hr", "fire"), end, [])


# --- onboarding tasks ----------------------------------------------------------------------------


def test_tasks_are_materialized_with_owners_and_working_day_due_dates() -> None:
    drafts = materialize(
        DEFAULT_ONBOARDING_TASKS,
        start_date=date(2026, 10, 24),
        people=People(hr="usr_hr", manager="usr_mgr", it=None),
        calendar=CAL,
        insurance_due_day=15,
    )
    by_id = {d.template_task_id: d for d in drafts}
    assert by_id["first_week_plan"].assignee_user_id == "usr_mgr"
    assert by_id["laptop"].assignee_user_id == "usr_hr"  # IT unknown → HR with a warning
    assert by_id["laptop"].unassigned_fallback
    assert by_id["laptop"].due_date == date(2026, 10, 21)
    assert by_id["accounts"].access_items == ("ایمیل سازمانی", "VPN", "نرم‌افزار حسابداری")
    assert by_id["fixed:insurance_list"].kind == "insurance_list_reminder"
    assert by_id["fixed:insurance_list"].title_fa == "افزودن به لیست بیمه‌ی آبان ۱۴۰۵"
    assert by_id["fixed:personnel_file"].owner_role == "hr"
    assert all(CAL.is_working_day(d.due_date) for d in drafts)
    assert unmet_dependencies(["first_week_plan"], set()) == ["first_week_plan"]
    assert unmet_dependencies(["first_week_plan"], {"first_week_plan"}) == []


def test_insurance_due_date() -> None:
    # 1 Aban 1405 = 2026-10-23; the 15th of Aban is 2026-11-06 (a Friday) → Thursday the 5th
    assert insurance_due_date(date(2026, 10, 24), 15, CAL) == date(2026, 11, 5)
    # started after the due day → next month's due day (15 Azar = 2026-12-06)
    assert insurance_due_date(date(2026, 11, 10), 15, CAL) == date(2026, 12, 6)


# --- CSV import ----------------------------------------------------------------------------------

MEMBERS = [{"user_id": "usr_m", "name": "جواد صالحی", "email": "javad@example.com"}]
WORKPLACES = [{"id": "wpl_1", "name": "دفتر مرکزی"}]


def test_parse_dates() -> None:
    assert parse_date("۱۴۰۵/۰۸/۰۱") == date(2026, 10, 23)
    assert parse_date("2026-10-23") == date(2026, 10, 23)
    assert parse_date("1405/13/01") is None
    assert parse_date("tomorrow") is None
    assert parse_date("9999-12-31") is None  # outside the years a person may enter
    assert parse_date("0899/01/01") is None


def test_csv_report_row_by_row() -> None:
    content = (
        "نام,موبایل,عنوان شغل,تاریخ شروع,مدیر,محل کار,نوع همکاری\n"
        "نیلوفر رضایی,09131234567,حسابدار,1405/08/10,javad@example.com,دفتر مرکزی,موقت\n"
        "علی,0912,برنامه‌نویس,1405/08/10,,,\n"
        "سارا,09131234567,,1400/01/01,ناشناس,شعبه,پیمانی\n"
    )
    rows = parse_csv(content, today=date(2026, 10, 22), members=MEMBERS, workplaces=WORKPLACES)
    assert rows[0].ok
    assert rows[0].values["manager_user_id"] == "usr_m"
    assert rows[0].values["workplace_id"] == "wpl_1"
    assert rows[0].values["mobile"] == "+989131234567"
    assert rows[1].errors == ["invalid_mobile"]
    assert set(rows[2].errors) == {
        "duplicate_mobile_in_file",
        "start_date_in_past",
        "invalid_employment_kind",
        "unknown_manager",
        "unknown_workplace",
        "position_required",
    }
    assert parse_csv("", today=date(2026, 10, 22), members=[], workplaces=[])[0].errors == [
        "empty_file"
    ]


def test_csv_row_cap() -> None:
    body = "".join(f"n{i},0913000{i:04d},t,2026-12-01\n" for i in range(3))
    rows = parse_csv(
        "name,mobile,title,start_date\n" + body,
        today=date(2026, 10, 22),
        members=[],
        workplaces=[],
        max_rows=2,
    )
    assert rows[-1].errors == ["too_many_rows"]


def test_csv_with_bare_carriage_returns_and_broken_csv() -> None:
    rows = parse_csv(
        "name,mobile,title,start_date\rعلی,09121112233,انباردار,2026-12-01\r",
        today=date(2026, 10, 22),
        members=[],
        workplaces=[],
    )
    assert [(r.ok, r.values["name_fa"]) for r in rows] == [(True, "علی")]
    with pytest.raises(DomainError) as exc:  # a field over the csv module's limit
        parse_csv(
            'name\n"' + "x" * 200_000 + '"\n', today=date(2026, 10, 22), members=[], workplaces=[]
        )
    assert exc.value.status == 422
