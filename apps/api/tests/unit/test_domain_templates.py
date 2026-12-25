from typing import Any

import pytest

from pazira_api.catalog import BASE_TEMPLATES
from pazira_api.domain.templates import (
    check_variables,
    coerce,
    diff_clauses,
    evaluate_rules,
    format_value,
    locked_clause_violations,
    placeholders,
    render_html,
    unknown_placeholders,
    validate,
    word_diff,
)

# Figures of a labour-law pack as the rules receive them: inputs of these pure functions, chosen for
# the cases below. The real figures come from the pack Resana publishes (Core reference data).
LEGAL = {
    "min_monthly_wage": 150_000_000,
    "housing_allowance": 12_000_000,
    "grocery_allowance": 30_000_000,
    "child_allowance_per_child": 15_000_000,
    "standard_weekly_hours": 44,
    "max_probation_months": 3,
    "insurance_employee_rate": 7,
    "insurance_employer_rate": 23,
}
TEMPORARY = next(t for t in BASE_TEMPLATES if t["kind"] == "temporary")
PART_TIME = next(t for t in BASE_TEMPLATES if t["kind"] == "part_time")

VALUES = {
    "employer_legal_name": "شرکت آریا",
    "employer_national_id": "10101234567",
    "employer_address": "تهران",
    "employee_name": "نیلوفر رضایی",
    "father_name": "علی",
    "national_id": "0013542419",
    "employee_address": "اصفهان",
    "position_title": "حسابدار ارشد",
    "workplace_address": "تهران، خیابان آزادی",
    "start_date": "2026-10-24",
    "end_date": "2027-10-23",
    "weekly_hours": 44,
    "monthly_wage": 180_000_000,
    "housing_allowance": 12_000_000,
    "grocery_allowance": 30_000_000,
    "probation_months": 2,
}


def test_placeholders_are_found_in_titles_and_bodies() -> None:
    assert placeholders("مزد {{ monthly_wage }} و {{start_date}}") == {"monthly_wage", "start_date"}
    assert unknown_placeholders(TEMPORARY["clauses"], TEMPORARY["variables_schema"]) == []


@pytest.mark.parametrize(
    ("field", "raw", "expected"),
    [
        ({"type": "money"}, "1500", 1500),
        ({"type": "date"}, "2026-10-24", "2026-10-24"),
        ({"type": "boolean"}, "yes", True),
        ({"type": "boolean"}, "0", False),
        ({"type": "enum", "options": [{"value": "a"}]}, "a", "a"),
        ({"type": "text"}, "  متن  ", "متن"),
        ({"type": "integer"}, "", None),
    ],
)
def test_coerce(field: dict[str, object], raw: object, expected: object) -> None:
    assert coerce(field, raw) == expected


@pytest.mark.parametrize(
    ("field", "raw"),
    [
        ({"type": "integer"}, True),
        ({"type": "boolean"}, "maybe"),
        ({"type": "enum", "options": [{"value": "a"}]}, "b"),
        ({"type": "text", "max_length": 3}, "long text"),
        ({"type": "date"}, "9999-12-31"),
        ({"type": "date"}, "0001-01-01"),
    ],
)
def test_coerce_rejects(field: dict[str, object], raw: object) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the message is not part of the contract
        coerce(field, raw)


def test_valid_contract_has_no_violations() -> None:
    clean, violations = validate(TEMPORARY["variables_schema"], TEMPORARY["rules"], VALUES, LEGAL)
    assert violations == []
    assert clean["monthly_wage"] == 180_000_000


def test_missing_type_and_range_errors() -> None:
    values = {**VALUES, "monthly_wage": "lots", "probation_months": 13}
    values.pop("father_name")
    _, violations = check_variables(TEMPORARY["variables_schema"], values)
    ids = {v.rule_id for v in violations}
    assert ids == {"type:monthly_wage", "range:probation_months", "required:father_name"}


def test_minimum_wage_is_pro_rata_to_hours() -> None:
    low = {**VALUES, "monthly_wage": 100_000_000}
    _, violations = validate(TEMPORARY["variables_schema"], TEMPORARY["rules"], low, LEGAL)
    assert [v.rule_id for v in violations] == ["min_wage"]
    part = {**VALUES, "weekly_hours": 22, "monthly_wage": 80_000_000}
    _, violations = validate(PART_TIME["variables_schema"], PART_TIME["rules"], part, LEGAL)
    assert violations == []


def test_probation_cap_end_before_start_and_long_term_warning() -> None:
    values = {**VALUES, "probation_months": 4, "end_date": "2026-10-01"}
    _, violations = validate(TEMPORARY["variables_schema"], TEMPORARY["rules"], values, LEGAL)
    assert {v.rule_id for v in violations} == {"probation_cap", "term_order"}
    long_term = {**VALUES, "end_date": "2028-01-01"}
    _, violations = validate(TEMPORARY["variables_schema"], TEMPORARY["rules"], long_term, LEGAL)
    assert [(v.rule_id, v.severity) for v in violations] == [("term_length", "warning")]


def test_rules_with_missing_inputs_are_skipped() -> None:
    rules: list[dict[str, Any]] = [
        {"id": "x", "kind": "max", "args": {"field": "a", "value": 3}},
        {"id": "y", "kind": "unknown"},
        {"id": "z", "kind": "min", "args": {"field": "a", "value": 5}},
    ]
    assert [v.rule_id for v in evaluate_rules(rules, {"a": 4}, {})] == ["x", "z"]
    assert evaluate_rules(rules, {}, {}) == []


def test_format_value_in_both_languages() -> None:
    money = {"type": "money"}
    assert format_value(money, 150_000_000) == "۱۵۰٬۰۰۰٬۰۰۰ ریال"
    assert format_value(money, 150_000_000, "en") == "150,000,000 rials"
    assert format_value({"type": "date"}, "2026-10-23") == "۱ آبان ۱۴۰۵"
    assert format_value({"type": "date"}, "2026-10-23", "en") == "1 Aban 1405"
    assert format_value({"type": "boolean"}, True) == "بله"
    assert format_value({"type": "boolean"}, False, "en") == "no"
    enum = {"type": "enum", "options": [{"value": "a", "label_fa": "الف", "label_en": "A"}]}
    assert format_value(enum, "a", "en") == "A"
    assert format_value(None, None) == "—"
    assert format_value({"type": "months"}, 3) == "۳"


def test_rendered_contract_escapes_values() -> None:
    values = {**VALUES, "employee_name": "<script>alert(1)</script>"}
    html = render_html("قرارداد", TEMPORARY["clauses"], TEMPORARY["variables_schema"], values)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert 'dir="rtl"' in html
    assert "ماده‌ی ۱ — طرفین قرارداد" in html
    english = render_html("Contract", TEMPORARY["clauses"][:1], [], {}, "en")
    assert 'dir="ltr"' in english
    assert "Article 1" in english


def test_locked_clauses_cannot_change() -> None:
    base = TEMPORARY["clauses"]
    edited = [dict(c) for c in base if c["id"] != "insurance"]
    edited[0] = {**edited[0], "body": edited[0]["body"] + " تغییر"}
    assert locked_clause_violations(base, edited) == ["parties", "insurance"]
    assert locked_clause_violations(base, base) == []


def test_clause_diff() -> None:
    old = [{"id": "a", "title": "A", "body": "one two"}, {"id": "b", "title": "B", "body": "x"}]
    new = [{"id": "a", "title": "A", "body": "one three"}, {"id": "c", "title": "C", "body": "y"}]
    diff = diff_clauses(old, new)
    assert [(d["clause_id"], d["status"]) for d in diff] == [
        ("a", "changed"),
        ("c", "added"),
        ("b", "removed"),
    ]
    assert ("delete", "two") in [(o["op"], o["text"]) for o in diff[0]["ops"]]
    assert diff_clauses(old, old)[0]["status"] == "unchanged"
    assert word_diff("a b", "a b") == [("equal", "a b")]
