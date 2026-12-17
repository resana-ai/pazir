"""Contract and letter templates: clauses, variables, rules, rendering and diffs.

A template version is a list of clauses (``{id, title, body, locked}``) whose bodies contain
``{{variable}}`` placeholders. Rendering escapes everything, so the HTML a new hire signs can only
contain what the reviewed template says plus validated variable values — never generated text.
"""

import difflib
import html
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from pazira_api.domain.calendar import plausible
from pazira_common.jalali import MONTHS_EN, MONTHS_FA, to_jalali
from pazira_common.persian import to_persian_digits

PLACEHOLDER = re.compile(r"\{\{\s*([a-z][a-z0-9_]*)\s*\}\}")
FieldType = Literal["text", "integer", "money", "date", "months", "days", "enum", "boolean"]
Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Violation:
    rule_id: str
    severity: Severity
    field: str | None
    message_fa: str
    message_en: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "field": self.field,
            "message_fa": self.message_fa,
            "message_en": self.message_en,
        }


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


def clause_placeholders(clauses: Iterable[Mapping[str, Any]]) -> set[str]:
    found: set[str] = set()
    for clause in clauses:
        found |= placeholders(str(clause.get("title", "")))
        found |= placeholders(str(clause.get("body", "")))
    return found


# --- variables -----------------------------------------------------------------------------------


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def coerce(field: Mapping[str, Any], value: Any) -> Any:
    """Parse a raw variable value by its declared type; raises ValueError when it cannot."""
    kind: str = field.get("type", "text")
    if value is None or value == "":
        return None
    if kind in {"integer", "money", "months", "days"}:
        if isinstance(value, bool):
            raise ValueError("not a number")
        return int(value)
    if kind == "date":
        day = _as_date(value)
        if not plausible(day):
            raise ValueError("year out of range")
        return day.isoformat()
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        if str(value).lower() in {"true", "1", "yes"}:
            return True
        if str(value).lower() in {"false", "0", "no"}:
            return False
        raise ValueError("not a boolean")
    if kind == "enum":
        options = {str(o["value"]) for o in field.get("options", [])}
        if str(value) not in options:
            raise ValueError("not an allowed option")
        return str(value)
    text = str(value).strip()
    if len(text) > int(field.get("max_length", 500)):
        raise ValueError("too long")
    return text


def range_violation(field: Mapping[str, Any]) -> Violation:
    name = str(field["name"])
    return Violation(
        f"range:{name}",
        "error",
        name,
        f"«{field.get('label_fa', name)}» خارج از بازه‌ی مجاز است.",
        f"“{field.get('label_en', name)}” is out of range.",
    )


def check_variables(
    schema: Sequence[Mapping[str, Any]], values: Mapping[str, Any]
) -> tuple[dict[str, Any], list[Violation]]:
    """Coerce values against the schema; missing required fields and bad types are errors."""
    clean: dict[str, Any] = {}
    violations: list[Violation] = []
    for field in schema:
        name = str(field["name"])
        try:
            parsed = coerce(field, values.get(name))
        except ValueError, TypeError:
            violations.append(
                Violation(
                    f"type:{name}",
                    "error",
                    name,
                    f"مقدار «{field.get('label_fa', name)}» معتبر نیست.",
                    f"“{field.get('label_en', name)}” is not valid.",
                )
            )
            continue
        if parsed is None:
            if field.get("required", True):
                violations.append(
                    Violation(
                        f"required:{name}",
                        "error",
                        name,
                        f"«{field.get('label_fa', name)}» لازم است.",
                        f"“{field.get('label_en', name)}” is required.",
                    )
                )
            continue
        if field.get("type") in {"integer", "money", "months", "days"}:
            low, high = field.get("min"), field.get("max")
            if (low is not None and parsed < low) or (high is not None and parsed > high):
                violations.append(range_violation(field))
                continue
        clean[name] = parsed
    return clean, violations


def _param(args: Mapping[str, Any], legal: Mapping[str, Any]) -> Any:
    if "param" in args:
        return legal.get(str(args["param"]))
    return args.get("value")


def evaluate_rules(
    rules: Sequence[Mapping[str, Any]], values: Mapping[str, Any], legal: Mapping[str, Any]
) -> list[Violation]:
    """Template rules over coerced values and the year's legal parameters (``LegalParameterSet``).

    Kinds: ``max``/``min`` (against a constant or a legal parameter), ``date_order`` and
    ``max_months_between``. A rule whose inputs are absent is skipped (``required`` covers them).
    """
    found: list[Violation] = []
    for rule in rules:
        kind, args = str(rule["kind"]), rule.get("args", {})
        severity: Severity = "warning" if rule.get("severity") == "warning" else "error"
        broken = False
        field = args.get("field")
        if kind in {"max", "min"}:
            value, limit = values.get(str(field)), _param(args, legal)
            if value is None or limit is None:
                continue
            factor = float(args.get("factor", 1))
            bound = float(limit) * factor
            broken = value > bound if kind == "max" else value < bound
        elif kind == "min_pro_rata":
            value, limit = values.get(str(field)), _param(args, legal)
            hours = values.get(str(args["hours_field"]))
            standard = legal.get(str(args["standard_param"]))
            if value is None or limit is None or not hours or not standard:
                continue
            broken = value < float(limit) * min(1.0, float(hours) / float(standard))
        elif kind == "date_order":
            before, after = values.get(str(args["before"])), values.get(str(args["after"]))
            if before is None or after is None:
                continue
            broken = _as_date(after) <= _as_date(before)
            field = args["after"]
        elif kind == "max_months_between":
            start, end = values.get(str(args["start"])), values.get(str(args["end"]))
            limit = _param(args, legal)
            if start is None or end is None or limit is None:
                continue
            s, e = _as_date(start), _as_date(end)
            months = (e.year - s.year) * 12 + (e.month - s.month) + (1 if e.day > s.day else 0)
            broken = months > int(limit)
            field = args["end"]
        else:
            continue
        if broken:
            found.append(
                Violation(
                    str(rule["id"]),
                    severity,
                    str(field) if field else None,
                    str(rule.get("message_fa", rule["id"])),
                    str(rule.get("message_en", rule["id"])),
                )
            )
    return found


def validate(
    schema: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
    values: Mapping[str, Any],
    legal: Mapping[str, Any],
) -> tuple[dict[str, Any], list[Violation]]:
    clean, violations = check_variables(schema, values)
    return clean, violations + evaluate_rules(rules, clean, legal)


# --- rendering -----------------------------------------------------------------------------------


def _digits(text: str, language: str) -> str:
    return to_persian_digits(text) if language == "fa" else text


def format_value(field: Mapping[str, Any] | None, value: Any, language: str = "fa") -> str:
    kind = (field or {}).get("type", "text")
    if value is None:
        return "—"
    if kind == "money":
        amount = f"{int(value):,}"
        return (
            _digits(amount.replace(",", "٬"), "fa") + " ریال"
            if language == "fa"
            else f"{amount} rials"
        )
    if kind == "date":
        jd = to_jalali(_as_date(value))
        if language == "fa":
            return _digits(f"{jd.day} {MONTHS_FA[jd.month - 1]} {jd.year}", "fa")
        return f"{jd.day} {MONTHS_EN[jd.month - 1]} {jd.year}"
    if kind in {"integer", "months", "days"}:
        return _digits(str(value), language)
    if kind == "enum":
        for option in (field or {}).get("options", []):
            if str(option["value"]) == str(value):
                label = option.get(f"label_{language}") or option.get("label_fa")
                return str(label)
        return str(value)
    if kind == "raw":  # serial numbers and codes keep their own digits
        return str(value)
    if kind == "boolean":
        if language == "fa":
            return "بله" if value else "خیر"
        return "yes" if value else "no"
    return _digits(str(value), language) if language == "fa" else str(value)


def render_text(
    text: str,
    values: Mapping[str, Any],
    fields: Mapping[str, Mapping[str, Any]],
    language: str = "fa",
) -> str:
    """Escape the clause text, then substitute escaped, formatted variable values."""

    def substitute(match: re.Match[str]) -> str:
        name = match.group(1)
        formatted = format_value(fields.get(name), values.get(name), language)
        return f'<span class="var" data-var="{name}">{html.escape(formatted)}</span>'

    return PLACEHOLDER.sub(substitute, html.escape(text, quote=False))


def render_html(
    title: str,
    clauses: Sequence[Mapping[str, Any]],
    schema: Sequence[Mapping[str, Any]],
    values: Mapping[str, Any],
    language: str = "fa",
) -> str:
    """The contract as the signer reads it: escaped clauses, numbered, RTL for Persian."""
    fields = {str(f["name"]): f for f in schema}
    direction = "rtl" if language == "fa" else "ltr"
    parts = [
        f'<article class="contract" dir="{direction}" lang="{language}">',
        f"<h1>{html.escape(title)}</h1>",
    ]
    for index, clause in enumerate(clauses, start=1):
        number = _digits(str(index), language)
        label = f"ماده‌ی {number}" if language == "fa" else f"Article {number}"
        heading = render_text(str(clause.get("title", "")), values, fields, language)
        parts.append(f'<section id="{html.escape(str(clause["id"]))}">')
        parts.append(f"<h2>{label} — {heading}</h2>")
        parts.extend(
            f"<p>{render_text(paragraph.strip(), values, fields, language)}</p>"
            for paragraph in str(clause.get("body", "")).split("\n\n")
            if paragraph.strip()
        )
        parts.append("</section>")
    parts.append("</article>")
    return "\n".join(parts)


# --- versions ------------------------------------------------------------------------------------


def locked_clause_violations(
    base: Sequence[Mapping[str, Any]], version: Sequence[Mapping[str, Any]]
) -> list[str]:
    """Ids of locked base clauses that the organisation's copy removed or changed."""
    mine = {str(c["id"]): c for c in version}
    broken = []
    for clause in base:
        if not clause.get("locked"):
            continue
        copy = mine.get(str(clause["id"]))
        if copy is None or (copy.get("title"), copy.get("body")) != (
            clause.get("title"),
            clause.get("body"),
        ):
            broken.append(str(clause["id"]))
    return broken


def _tokens(text: str) -> list[str]:
    return re.findall(r"\S+|\s+", text)


def word_diff(old: str, new: str) -> list[tuple[str, str]]:
    """``[(op, text)]`` with op in equal/insert/delete, word by word."""
    a, b = _tokens(old), _tokens(new)
    ops: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            ops.append(("equal", "".join(a[i1:i2])))
        else:
            if i2 > i1:
                ops.append(("delete", "".join(a[i1:i2])))
            if j2 > j1:
                ops.append(("insert", "".join(b[j1:j2])))
    return ops


def diff_clauses(
    old: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Clause-by-clause diff in the order of the new version (removed clauses last)."""
    before = {str(c["id"]): c for c in old}
    after_ids = [str(c["id"]) for c in new]
    result: list[dict[str, Any]] = []
    for clause in new:
        cid = str(clause["id"])
        previous = before.get(cid)
        if previous is None:
            result.append({"clause_id": cid, "status": "added", "title": clause.get("title")})
            continue
        old_text = f"{previous.get('title', '')}\n{previous.get('body', '')}"
        new_text = f"{clause.get('title', '')}\n{clause.get('body', '')}"
        if old_text == new_text:
            result.append({"clause_id": cid, "status": "unchanged", "title": clause.get("title")})
        else:
            result.append(
                {
                    "clause_id": cid,
                    "status": "changed",
                    "title": clause.get("title"),
                    "ops": [{"op": op, "text": text} for op, text in word_diff(old_text, new_text)],
                }
            )
    for cid, clause in before.items():
        if cid not in after_ids:
            result.append({"clause_id": cid, "status": "removed", "title": clause.get("title")})
    return result


def unknown_placeholders(
    clauses: Sequence[Mapping[str, Any]], schema: Sequence[Mapping[str, Any]]
) -> list[str]:
    declared = {str(f["name"]) for f in schema}
    return sorted(clause_placeholders(clauses) - declared)
