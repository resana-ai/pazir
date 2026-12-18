"""30/60/90-day check-ins (product doc §3): versioned questions, opening and closing on working
days, private free text (HR only unless the new hire shares it), follow-up tasks."""

import json
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select

from pazira_api.domain.checkins import DEFAULT_QUESTIONS, split_free_text, validate_answers
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import CheckIn, CheckInTemplate, NewHire
from pazira_api.services import lifecycle, notify, onboarding
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx

MILESTONES = ("d30", "d60", "d90")
AUDIENCES = ("new_hire", "manager")
OPEN_DAYS = 14
QUESTION_TYPES = {"scale", "choice", "text"}


async def active_template(ctx: Ctx, milestone: str, audience: str) -> CheckInTemplate:
    """The organisation's newest version, else Pazira's default questions."""
    rows = (
        await ctx.session.scalars(
            select(CheckInTemplate)
            .where(
                CheckInTemplate.milestone == milestone,
                CheckInTemplate.audience == audience,
                CheckInTemplate.active.is_(True),
            )
            .order_by(CheckInTemplate.tenant_id.is_(None), CheckInTemplate.number.desc())
        )
    ).all()
    if not rows:
        raise Problem(404, "not-found", "No questions for this milestone")
    return rows[0]


async def templates_for(ctx: Ctx, milestone: str) -> dict[str, CheckInTemplate]:
    if milestone not in MILESTONES:
        raise Problem(404, "not-found", "Unknown milestone")
    return {aud: await active_template(ctx, milestone, aud) for aud in AUDIENCES}


def _clean_questions(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean, ids = [], set()
    for item in items:
        qid = str(item.get("id") or "").strip()
        kind = str(item.get("type") or "")
        if not qid or qid in ids or kind not in QUESTION_TYPES:
            raise DomainError(
                "validation-error",
                "Questions need unique ids and a known type",
                422,
                question_id=qid,
            )
        question = {
            "id": qid[:40],
            "type": kind,
            "text_fa": str(item.get("text_fa") or "").strip()[:300],
            "text_en": str(item.get("text_en") or item.get("text_fa") or "").strip()[:300],
            "required": bool(item.get("required", False)),
        }
        if not question["text_fa"]:
            raise DomainError("validation-error", "Every question needs text", 422, question_id=qid)
        if kind == "choice":
            options = [str(o)[:60] for o in item.get("options", []) if str(o).strip()]
            if len(options) < 2:
                raise DomainError(
                    "validation-error", "A choice needs two options", 422, question_id=qid
                )
            question["options"] = options
        ids.add(qid)
        clean.append(question)
    if not clean or len(clean) > 12:
        raise DomainError("validation-error", "Between 1 and 12 questions (under 2 minutes)", 422)
    return clean


async def save_template(
    ctx: Ctx, milestone: str, audience: str, questions: list[dict[str, Any]]
) -> CheckInTemplate:
    """A new version; check-ins already opened keep the questions they were opened with."""
    ctx.require_hr()
    if milestone not in MILESTONES or audience not in AUDIENCES:
        raise Problem(404, "not-found", "Unknown milestone or audience")
    number = await ctx.session.scalar(
        select(func.coalesce(func.max(CheckInTemplate.number), 0)).where(
            CheckInTemplate.milestone == milestone,
            CheckInTemplate.audience == audience,
            CheckInTemplate.tenant_id == ctx.tenant_id,
        )
    )
    row = CheckInTemplate(
        id=new_id("ctq"),
        tenant_id=ctx.tenant_id,
        milestone=milestone,
        audience=audience,
        number=int(number or 0) + 1,
        questions=_clean_questions(questions),
        active=True,
    )
    ctx.session.add(row)
    await ctx.session.flush()
    ctx.audit("checkin_template.save", row.id, milestone=milestone, audience=audience)
    return row


async def open_checkins(ctx: Ctx, hire: NewHire, milestone: str, opens_on: date) -> list[CheckIn]:
    """Timer ``checkin_open``: one form for the new hire and one for the manager (idempotent)."""
    if hire.status not in {"onboarding", "probation", "preboarding", "contract_signed"}:
        return []
    created = []
    respondents = {"new_hire": hire.resana_user_id, "manager": hire.manager_user_id}
    for audience, user_id in respondents.items():
        if not user_id:
            continue
        exists = await ctx.session.scalar(
            select(func.count())
            .select_from(CheckIn)
            .where(
                CheckIn.new_hire_id == hire.id,
                CheckIn.milestone == milestone,
                CheckIn.respondent == audience,
            )
        )
        if exists:
            continue
        template = await active_template(ctx, milestone, audience)
        row = CheckIn(
            id=new_id("chk"),
            tenant_id=ctx.tenant_id,
            new_hire_id=hire.id,
            milestone=milestone,
            respondent=audience,
            respondent_user_id=user_id,
            template_id=template.id,
            opens_on=opens_on,
            closes_on=opens_on + timedelta(days=OPEN_DAYS),
            status="open",
        )
        ctx.session.add(row)
        created.append(row)
        await notify.send(
            ctx.platform,
            template="checkin_opened",
            org_id=ctx.tenant_id,
            user_id=user_id,
            locale=hire.language if audience == "new_hire" else "fa",
            channels=["in_app", "sms"] if audience == "new_hire" else ["in_app", "email"],
            data={
                "milestone": milestone,
                "days": int(milestone.removeprefix("d")),
                "due_date": row.closes_on.isoformat(),
                "new_hire_name": hire.name_fa,
                "link": _link(ctx, hire, row),
            },
            key=f"checkin-open:{hire.id}:{milestone}:{audience}",
        )
    await ctx.session.flush()
    return created


def _link(ctx: Ctx, hire: NewHire, row: CheckIn) -> str:
    if row.respondent == "new_hire":
        return f"{str(ctx.settings.portal_url).rstrip('/')}/check-ins/{row.id}"
    return f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/check-ins"


async def remind_open(ctx: Ctx, hire: NewHire, milestone: str, *, manual: bool = False) -> int:
    rows = (
        await ctx.session.scalars(
            select(CheckIn).where(
                CheckIn.new_hire_id == hire.id,
                CheckIn.milestone == milestone,
                CheckIn.status == "open",
            )
        )
    ).all()
    for row in rows:
        if row.respondent_user_id:
            await notify.send(
                ctx.platform,
                template="checkin_reminder",
                org_id=ctx.tenant_id,
                user_id=row.respondent_user_id,
                channels=["in_app", "email"],
                data={
                    "milestone": milestone,
                    "days": int(milestone.removeprefix("d")),
                    "due_date": row.closes_on.isoformat(),
                    "new_hire_name": hire.name_fa,
                    "link": _link(ctx, hire, row),
                },
                key=f"checkin-reminder:{row.id}:{ctx.now.isoformat() if manual else 'auto'}",
            )
            row.reminded_at = ctx.now
    return len(rows)


async def close_due(ctx: Ctx, hire: NewHire, milestone: str) -> int:
    rows = (
        await ctx.session.scalars(
            select(CheckIn).where(
                CheckIn.new_hire_id == hire.id,
                CheckIn.milestone == milestone,
                CheckIn.status == "open",
            )
        )
    ).all()
    for row in rows:
        row.status = "closed"
        row.version += 1
    return len(rows)


async def get(ctx: Ctx, checkin_id: str, *, for_update: bool = False) -> tuple[CheckIn, NewHire]:
    stmt = select(CheckIn).where(CheckIn.id == checkin_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row, await lifecycle.get_hire(ctx, row.new_hire_id)


async def answer(
    ctx: Ctx, row: CheckIn, answers: dict[str, Any], share_with_manager: bool | None
) -> CheckIn:
    """The respondent's own answers (new hire in the portal, manager in the panel)."""
    if row.respondent_user_id != ctx.actor:
        raise Problem(404, "not-found", "Not found")
    if row.status != "open":
        raise DomainError("invalid-transition", "This check-in is closed", 409)
    template = await ctx.session.get(CheckInTemplate, row.template_id)
    questions = template.questions if template else DEFAULT_QUESTIONS[row.respondent]
    clean = validate_answers(questions, answers)
    structured, free = split_free_text(questions, clean)
    row.answers = structured
    row.free_text_cipher = ctx.enc(json.dumps(free, ensure_ascii=False)) if free else None
    if row.respondent == "new_hire":
        if share_with_manager is None:
            settings_row = await org.org_settings(ctx.session, ctx.tenant_id)
            share_with_manager = bool(org.section(settings_row, "checkins")["share_default"])
        row.share_with_manager = share_with_manager
    row.status, row.submitted_at = "answered", ctx.now
    row.version += 1
    await ctx.session.flush()
    ctx.audit("checkin.answer", row.id, milestone=row.milestone, respondent=row.respondent)
    return row


def view(ctx: Ctx, row: CheckIn, hire: NewHire) -> dict[str, Any]:
    """Free text: HR always; the manager only when the new hire chose to share it."""
    data: dict[str, Any] = {
        "id": row.id,
        "new_hire_id": row.new_hire_id,
        "milestone": row.milestone,
        "respondent": row.respondent,
        "status": row.status,
        "opens_on": row.opens_on,
        "closes_on": row.closes_on,
        "submitted_at": row.submitted_at,
        "template_id": row.template_id,
        "answers": row.answers,
        "share_with_manager": row.share_with_manager,
        "free_text": None,
        "version": row.version,
    }
    sees_text = (
        ctx.access.hr
        or row.respondent_user_id == ctx.actor
        or (row.share_with_manager and hire.manager_user_id == ctx.actor)
    )
    if sees_text and row.free_text_cipher:
        data["free_text"] = json.loads(ctx.dec(row.free_text_cipher))
    return data


async def for_hire(ctx: Ctx, hire: NewHire) -> list[CheckIn]:
    if not (ctx.access.hr or hire.manager_user_id == ctx.actor):
        raise Problem(404, "not-found", "Not found")
    return list(
        (
            await ctx.session.scalars(
                select(CheckIn)
                .where(CheckIn.new_hire_id == hire.id)
                .order_by(CheckIn.opens_on, CheckIn.respondent)
            )
        ).all()
    )


def org_query(ctx: Ctx, filters: dict[str, Any]) -> Any:
    ctx.require_hr()
    stmt = select(CheckIn)
    today = lifecycle.today_of(ctx)
    conditions: list[ColumnElement[bool]] = []
    if filters.get("due"):
        conditions.append((CheckIn.status == "open") & (CheckIn.closes_on >= today))
    if filters.get("overdue"):
        conditions.append(
            (CheckIn.status == "open") & (CheckIn.opens_on <= today - timedelta(days=3))
        )
    if filters.get("answered"):
        conditions.append(CheckIn.status == "answered")
    if conditions:
        stmt = stmt.where(or_(*conditions))
    if filters.get("milestone"):
        stmt = stmt.where(CheckIn.milestone == filters["milestone"])
    return stmt


async def follow_up(ctx: Ctx, row: CheckIn, hire: NewHire, data: dict[str, Any]) -> Any:
    """A follow-up task from an answer, in one click."""
    if not (ctx.access.hr or hire.manager_user_id == ctx.actor):
        raise Problem(404, "not-found", "Not found")
    return await onboarding.create_task(ctx, hire, {**data, "origin_checkin_id": row.id})


async def manual_remind(ctx: Ctx, row: CheckIn, hire: NewHire) -> None:
    ctx.require_hr()
    if row.status != "open":
        raise DomainError("invalid-transition", "This check-in is not open", 409)
    await remind_open(ctx, hire, row.milestone, manual=True)
    ctx.audit("checkin.remind", row.id)
