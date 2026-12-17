"""CSV import of new hires: headers in Persian or English, a dry run with a row-by-row report.

Valid rows become ``draft`` new hires; nothing is sent to anyone. Dates may be Jalali
(``1405/08/01``) or ISO (``2026-10-23``) and digits Persian or Latin.
"""

import csv
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pazira_api.domain.calendar import plausible
from pazira_api.domain.lifecycle import DomainError
from pazira_common.jalali import to_gregorian
from pazira_common.persian import normalize_text, search_key, to_latin_digits
from pazira_common.phone import normalize_phone

MAX_ROWS = 500

HEADERS: dict[str, str] = {
    "name": "name_fa",
    "name_fa": "name_fa",
    "نام": "name_fa",
    "نام و نام خانوادگی": "name_fa",
    "mobile": "mobile",
    "موبایل": "mobile",
    "تلفن همراه": "mobile",
    "email": "email",
    "ایمیل": "email",
    "position_title": "position_title",
    "title": "position_title",
    "عنوان شغل": "position_title",
    "department": "department",
    "واحد": "department",
    "workplace": "workplace",
    "محل کار": "workplace",
    "start_date": "start_date",
    "تاریخ شروع": "start_date",
    "employment_kind": "employment_kind",
    "نوع همکاری": "employment_kind",
    "manager": "manager",
    "مدیر": "manager",
    "buddy": "buddy",
    "همراه": "buddy",
}

KINDS: dict[str, str] = {
    "temporary": "temporary",
    "موقت": "temporary",
    "permanent": "permanent",
    "دائم": "permanent",
    "part_time": "part_time",
    "پاره‌وقت": "part_time",
    "پاره وقت": "part_time",
    "probation": "probation",
    "آزمایشی": "probation",
}


@dataclass
class RowResult:
    row: int
    values: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_date(raw: str) -> date | None:
    text = to_latin_digits(raw.strip())
    match = re.fullmatch(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", text)
    if not match:
        return None
    year, month, day = (int(g) for g in match.groups())
    try:
        parsed = to_gregorian(year, month, day) if year < 1700 else date(year, month, day)
    except ValueError:
        return None
    return parsed if plausible(parsed) else None


def _member_lookup(members: Sequence[Mapping[str, str]], raw: str) -> str | None:
    wanted = search_key(raw)
    for member in members:
        if wanted in {
            search_key(member.get("email") or ""),
            search_key(member.get("name") or ""),
            search_key(member.get("user_id") or ""),
        }:
            return member["user_id"]
    return None


def parse_csv(
    content: str,
    *,
    today: date,
    members: Sequence[Mapping[str, str]],
    workplaces: Sequence[Mapping[str, str]],
    max_rows: int = MAX_ROWS,
) -> list[RowResult]:
    reader = csv.DictReader(io.StringIO(content.lstrip("﻿"), newline=""))
    try:
        rows = list(reader)
    except csv.Error as exc:  # e.g. a field over the csv module's size limit
        raise DomainError("validation-error", "The file is not a valid CSV", 422) from exc
    if reader.fieldnames is None:
        return [RowResult(row=0, errors=["empty_file"])]
    mapping = {name: HEADERS.get(normalize_text(name).casefold()) for name in reader.fieldnames}
    results: list[RowResult] = []
    seen_mobiles: set[str] = set()
    for index, raw in enumerate(rows, start=2):  # row 1 is the header
        if len(results) >= max_rows:
            results.append(RowResult(row=index, errors=["too_many_rows"]))
            break
        row = {mapping[k]: (v or "").strip() for k, v in raw.items() if k and mapping.get(k)}
        result = RowResult(row=index)
        name = normalize_text(row.get("name_fa", ""))
        if not name:
            result.errors.append("name_required")
        mobile = normalize_phone(row.get("mobile", ""))
        if mobile is None:
            result.errors.append("invalid_mobile")
        elif mobile in seen_mobiles:
            result.errors.append("duplicate_mobile_in_file")
        else:
            seen_mobiles.add(mobile)
        start = parse_date(row.get("start_date", ""))
        if start is None:
            result.errors.append("invalid_start_date")
        elif start < today:
            result.errors.append("start_date_in_past")
        kind = KINDS.get(normalize_text(row.get("employment_kind", "temporary")) or "temporary")
        if kind is None:
            result.errors.append("invalid_employment_kind")
        manager = row.get("manager", "")
        manager_id = _member_lookup(members, manager) if manager else None
        if manager and manager_id is None:
            result.errors.append("unknown_manager")
        buddy = row.get("buddy", "")
        buddy_id = _member_lookup(members, buddy) if buddy else None
        if buddy and buddy_id is None:
            result.errors.append("unknown_buddy")
        workplace_name = row.get("workplace", "")
        workplace_id = None
        if workplace_name:
            workplace_id = next(
                (
                    w["id"]
                    for w in workplaces
                    if search_key(w.get("name", "")) == search_key(workplace_name)
                ),
                None,
            )
            if workplace_id is None:
                result.errors.append("unknown_workplace")
        result.values = {
            "name_fa": name,
            "mobile": mobile,
            "email": row.get("email") or None,
            "position_title": normalize_text(row.get("position_title", "")) or None,
            "department": normalize_text(row.get("department", "")) or None,
            "workplace_id": workplace_id,
            "start_date": start.isoformat() if start else None,
            "employment_kind": kind,
            "manager_user_id": manager_id,
            "buddy_user_id": buddy_id,
        }
        if not result.values["position_title"]:
            result.errors.append("position_required")
        results.append(result)
    return results
