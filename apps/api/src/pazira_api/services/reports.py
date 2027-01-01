"""Reports (product doc §3 "گزارش‌ها"): overview, day-one readiness, contracts, documents, tasks,
check-ins (aggregated, hidden below five people) and probation. A manager sees their own team.
Nothing here scores or predicts anything about a person.
"""

import csv
import io
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, median
from typing import Any

from sqlalchemy import func, select

from pazira_api.domain.calendar import tehran_today
from pazira_api.domain.checkins import aggregate
from pazira_api.errors import Problem
from pazira_api.models import (
    CheckIn,
    Contract,
    Document,
    NewHire,
    ProbationReview,
    SignatureRecord,
    Task,
)
from pazira_api.services import lifecycle
from pazira_api.services.context import Ctx

REPORTS = ("overview", "readiness", "tasks", "probation", "contracts", "documents", "check-ins")
MANAGER_REPORTS = {"overview", "readiness", "tasks", "probation"}


def _hires(ctx: Ctx, filters: dict[str, Any]) -> Any:
    stmt = select(NewHire)
    if not ctx.access.hr:
        stmt = stmt.where(NewHire.manager_user_id == ctx.actor)
    if filters.get("department"):
        stmt = stmt.where(NewHire.department == filters["department"])
    if filters.get("workplace_id"):
        stmt = stmt.where(NewHire.workplace_id == filters["workplace_id"])
    if filters.get("from"):
        stmt = stmt.where(NewHire.start_date >= filters["from"])
    if filters.get("to"):
        stmt = stmt.where(NewHire.start_date <= filters["to"])
    return stmt


async def build(ctx: Ctx, name: str, filters: dict[str, Any]) -> dict[str, Any]:
    if name not in REPORTS:
        raise Problem(404, "not-found", "Unknown report")
    if not ctx.access.hr and name not in MANAGER_REPORTS:
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])
    hires = list((await ctx.session.scalars(_hires(ctx, filters))).all())
    ids = [h.id for h in hires]
    builder = {
        "overview": _overview,
        "readiness": _readiness,
        "tasks": _tasks,
        "probation": _probation,
        "contracts": _contracts,
        "documents": _documents,
        "check-ins": _checkins,
    }[name]
    data = await builder(ctx, hires, ids)
    return {"name": name, "filters": {k: str(v) for k, v in filters.items() if v}, **data}


async def _overview(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    today = lifecycle.today_of(ctx)
    week_end = today + timedelta(days=7)
    started = [h for h in hires if h.start_date <= today and h.status not in {"withdrawn"}]
    ready_on_day_one = [
        h
        for h in started
        if h.contract_signed_at is not None and tehran_today(h.contract_signed_at) <= h.start_date
    ]
    accepted_to_signed = [
        (h.contract_signed_at - (h.offer_accepted_at or h.invited_at or h.created_at)).days
        for h in hires
        if h.contract_signed_at
    ]
    return {
        "by_status": dict(Counter(h.status for h in hires)),
        "by_readiness": dict(
            Counter(
                h.readiness
                for h in hires
                if h.status in {"invited", "offer_accepted", "contract_signed", "preboarding"}
            )
        ),
        "starting_this_week": sum(
            1 for h in hires if today <= h.start_date <= week_end and h.status != "withdrawn"
        ),
        "drafts": sum(1 for h in hires if h.needs_review and h.status == "draft"),
        "withdrawn": sum(1 for h in hires if h.status == "withdrawn"),
        "day_one_ready_ratio": round(len(ready_on_day_one) / len(started), 2) if started else None,
        "median_days_to_signed_contract": median(accepted_to_signed)
        if accepted_to_signed
        else None,
    }


async def _readiness(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    today = lifecycle.today_of(ctx)
    upcoming = sorted(
        (
            h
            for h in hires
            if h.start_date >= today
            and h.status in {"draft", "invited", "offer_accepted", "contract_signed", "preboarding"}
        ),
        key=lambda h: h.start_date,
    )
    return {
        "rows": [
            {
                "new_hire_id": h.id,
                "name_fa": h.name_fa,
                "position_title": h.position_title,
                "start_date": h.start_date,
                "readiness": h.readiness,
                "gaps": [g["code"] for g in h.readiness_gaps],
            }
            for h in upcoming
        ],
        "counts": dict(Counter(h.readiness for h in upcoming)),
    }


async def _tasks(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"rows": [], "on_time_ratio": None}
    tasks = (
        await ctx.session.scalars(
            select(Task).where(
                Task.new_hire_id.in_(ids), Task.status != "cancelled", Task.active.is_(True)
            )
        )
    ).all()
    department = {h.id: h.department or "—" for h in hires}
    today = lifecycle.today_of(ctx)
    groups: dict[tuple[str, str], list[Task]] = defaultdict(list)
    for task in tasks:
        groups[(department[task.new_hire_id], task.owner_role)].append(task)

    def on_time(items: list[Task]) -> float | None:
        closed = [
            (tehran_today(t.completed_at), t.due_date)
            for t in items
            if t.status == "done" and t.completed_at is not None and t.due_date is not None
        ]
        if not closed:
            return None
        return round(sum(1 for done, due in closed if done <= due) / len(closed), 2)

    return {
        "rows": [
            {
                "department": dep,
                "owner_role": role,
                "total": len(items),
                "done": sum(1 for t in items if t.status == "done"),
                "overdue": sum(
                    1 for t in items if t.status == "pending" and t.due_date and t.due_date < today
                ),
                "on_time_ratio": on_time(items),
            }
            for (dep, role), items in sorted(groups.items())
        ],
        "on_time_ratio": on_time(list(tasks)),
    }


async def _probation(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"upcoming": [], "decided": {}, "decided_on_time_ratio": None}
    reviews = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id.in_(ids), ProbationReview.status != "cancelled"
            )
        )
    ).all()
    names = {h.id: h.name_fa for h in hires}
    decided = [r for r in reviews if r.decided_at]
    on_time = [r for r in decided if r.decided_at and tehran_today(r.decided_at) <= r.due_date]
    return {
        "upcoming": [
            {
                "review_id": r.id,
                "new_hire_id": r.new_hire_id,
                "name_fa": names[r.new_hire_id],
                "due_date": r.due_date,
                "status": r.status,
            }
            for r in sorted(reviews, key=lambda r: r.due_date)
            if not r.decided_at
        ],
        "decided": dict(Counter(r.decision for r in decided)),
        "decided_on_time_ratio": round(len(on_time) / len(decided), 2) if decided else None,
    }


async def _contracts(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"by_status": {}, "median_hours_to_sign": None, "methods": {}, "declined": 0}
    rows = (await ctx.session.scalars(select(Contract).where(Contract.new_hire_id.in_(ids)))).all()
    hours = [
        (c.completed_at - c.sent_at).total_seconds() / 3600
        for c in rows
        if c.completed_at and c.sent_at
    ]
    methods = (
        dict(
            (
                await ctx.session.execute(
                    select(SignatureRecord.method, func.count())
                    .where(SignatureRecord.contract_id.in_([c.id for c in rows]))
                    .group_by(SignatureRecord.method)
                )
            ).all()
        )
        if rows
        else {}
    )
    return {
        "by_status": dict(Counter(c.status for c in rows)),
        "median_hours_to_sign": round(median(hours), 1) if hours else None,
        "methods": {k: int(v) for k, v in methods.items()},
        "declined": sum(1 for c in rows if c.status == "declined"),
    }


async def _documents(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"by_status": {}, "completeness": None, "with_mismatch": 0, "correction_requests": 0}
    docs = (await ctx.session.scalars(select(Document).where(Document.new_hire_id.in_(ids)))).all()
    by_hire: dict[str, list[Document]] = defaultdict(list)
    for doc in docs:
        by_hire[doc.new_hire_id].append(doc)
    complete = [
        hid
        for hid, items in by_hire.items()
        if all(d.status in {"accepted", "waived", "purged"} for d in items)
    ]
    return {
        "by_status": dict(Counter(d.status for d in docs)),
        "completeness": round(len(complete) / len(by_hire), 2) if by_hire else None,
        "with_mismatch": sum(1 for d in docs if d.mismatches),
        "correction_requests": sum(1 for d in docs if d.reject_reason),
    }


async def _checkins(ctx: Ctx, hires: list[NewHire], ids: list[str]) -> dict[str, Any]:
    if not ids:
        return {"milestones": {}}
    rows = (
        await ctx.session.scalars(
            select(CheckIn).where(CheckIn.new_hire_id.in_(ids), CheckIn.respondent == "new_hire")
        )
    ).all()
    result: dict[str, Any] = {}
    for milestone in ("d30", "d60", "d90"):
        items = [r for r in rows if r.milestone == milestone]
        answered = [r.answers for r in items if r.status == "answered"]
        result[milestone] = {
            "sent": len(items),
            "response_rate": round(len(answered) / len(items), 2) if items else None,
            "aggregate": aggregate(answered),
        }
    return {"milestones": result, "min_group": 5}


def to_csv(report: dict[str, Any]) -> str:
    """Flatten a report for spreadsheets (UTF-8 with BOM is added by the caller)."""
    out = io.StringIO()
    writer = csv.writer(out)
    rows = report.get("rows") or report.get("upcoming")
    if rows:
        headers = list(rows[0].keys())
        writer.writerow(headers)
        for row in rows:
            writer.writerow([row.get(h) for h in headers])
    else:
        writer.writerow(["metric", "value"])
        for key, value in report.items():
            if key not in {"name", "filters"}:
                writer.writerow([key, value])
    return out.getvalue()


def average(values: list[float]) -> float | None:
    return round(mean(values), 2) if values else None


def parse_day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None
