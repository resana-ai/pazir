"""End of probation (product doc §3 "دوره‌ی آزمایشی و تصمیم").

Alerts 14 and 7 days before the contract's ``probation_end_date`` open the evaluation form for the
manager and HR; on the last day without a decision Pazira only escalates. The decision is always
made by people in ``decision_roles`` (two-person rule by default), never by Pazira or an agent.
"""

import json
import secrets
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from pazira_api.domain.lifecycle import DomainError
from pazira_api.domain.probation import DecisionPolicy, Vote, check_vote, is_final, outcome_of
from pazira_api.errors import Problem
from pazira_api.models import Contract, Letter, NewHire, ProbationReview, TemplateVersion
from pazira_api.services import letters, lifecycle, notify
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_api.services.search import matches_key
from pazira_common.crypto import token_hash

FORM_FIELDS = ("goals", "progress", "evidence", "strengths", "concerns")
RECOMMENDATIONS = ("confirm", "not_confirm", "extend")
CONFIRM_TTL = timedelta(minutes=5)
LETTER_KIND = {
    "confirm": "probation_confirmed",
    "not_confirm": "probation_not_confirmed",
    "extend": "probation_extended",
}


async def get_review(
    ctx: Ctx, review_id: str, *, for_update: bool = False
) -> tuple[ProbationReview, NewHire]:
    stmt = select(ProbationReview).where(
        ProbationReview.id == review_id, ProbationReview.status != "cancelled"
    )
    if for_update:
        stmt = stmt.with_for_update()
    review = (await ctx.session.scalars(stmt)).first()
    if review is None:
        raise Problem(404, "not-found", "Not found")
    hire = await lifecycle.get_hire(ctx, review.new_hire_id, for_update=for_update)
    if not (ctx.access.hr or _is_evaluator(ctx, review, hire)):
        raise Problem(404, "not-found", "Not found")
    return review, hire


def _is_evaluator(ctx: Ctx, review: ProbationReview, hire: NewHire) -> bool:
    evaluators = set((review.form or {}).get("evaluators") or [])
    return ctx.actor == hire.manager_user_id or ctx.actor in evaluators


def list_query(ctx: Ctx, filters: dict[str, Any]) -> Any:
    stmt = select(ProbationReview).where(ProbationReview.status != "cancelled")
    if not ctx.access.hr:
        stmt = stmt.where(
            ProbationReview.new_hire_id.in_(
                select(NewHire.id).where(NewHire.manager_user_id == ctx.actor)
            )
        )
    if filters.get("status"):
        stmt = stmt.where(ProbationReview.status.in_(filters["status"]))
    if filters.get("q"):
        match = matches_key(str(filters["q"]), NewHire.search_text.expression)
        stmt = stmt.where(ProbationReview.new_hire_id.in_(select(NewHire.id).where(match)))
    if filters.get("due_within_days") is not None:
        stmt = stmt.where(
            ProbationReview.due_date
            <= lifecycle.today_of(ctx) + timedelta(days=int(filters["due_within_days"]))
        )
    return stmt


async def policy(ctx: Ctx, review: ProbationReview) -> DecisionPolicy:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    roles = tuple(org.section(row, "probation")["decision_roles"])
    contract = await ctx.session.get(Contract, review.contract_id)
    return DecisionPolicy(
        roles=roles,
        allow_extension=bool(contract.allow_extension) if contract else False,
        max_extension_days=int(contract.max_extension_days) if contract else 0,
    )


async def _published_letter(ctx: Ctx, review: ProbationReview) -> Letter | None:
    if not review.letter_id:
        return None
    letter = await ctx.session.get(Letter, review.letter_id)
    if (
        letter is None
        or letter.tenant_id != ctx.tenant_id
        or letter.new_hire_id != review.new_hire_id
        or letter.published_at is None
    ):
        return None
    return letter


async def detail(ctx: Ctx, review: ProbationReview, hire: NewHire) -> dict[str, Any]:
    """With the template's legal guidance for each option, next to the form."""
    contract = await ctx.session.get(Contract, review.contract_id)
    guidance: dict[str, Any] = {}
    if contract is not None:
        version = await ctx.session.get(TemplateVersion, contract.template_version_id)
        guidance = (version.guidance or {}).get("probation", {}) if version else {}
    rules = await policy(ctx, review)
    form = (review.form or {}).get("data_cipher")
    letter = await _published_letter(ctx, review)
    kind = LETTER_KIND.get(review.decision or "extend")
    return {
        "id": review.id,
        "new_hire_id": hire.id,
        "new_hire": {
            "name_fa": hire.name_fa,
            "position_title": hire.position_title,
            "start_date": hire.start_date,
            "manager_user_id": hire.manager_user_id,
        },
        "contract_id": review.contract_id,
        "due_date": review.due_date,
        "status": review.status,
        "form": json.loads(ctx.dec(form)) if form else {},
        "form_updated_at": (review.form or {}).get("updated_at"),
        "evaluators": (review.form or {}).get("evaluators") or [],
        "recommendation": review.recommendation,
        "votes": [
            {
                "role": v["role"],
                "decision": v["decision"],
                "at": v["at"],
                "user_id": v["user_id"] if ctx.access.hr else None,
                **({"extend_until": v.get("extend_until")} if v["decision"] == "extend" else {}),
            }
            for v in review.votes
        ],
        "decision": review.decision,
        "decided_at": review.decided_at,
        "extension_until": review.extension_until,
        "decision_roles": list(rules.roles),
        "allow_extension": rules.allow_extension,
        "max_extension_days": rules.max_extension_days,
        "guidance": guidance,
        "letter_id": letter.id if letter and letter.kind == kind else None,
        "version": review.version,
    }


async def save_form(ctx: Ctx, review: ProbationReview, hire: NewHire, data: dict[str, Any]) -> None:
    """The manager's (or HR's) evaluation; free text is encrypted. Identity documents and
    certificates never belong here."""
    if not (ctx.access.hr or _is_evaluator(ctx, review, hire)):
        raise Problem(403, "forbidden", "Not allowed")
    if review.decided_at is not None:
        raise DomainError("invalid-transition", "The decision is recorded", 409)
    clean = {k: str(data.get(k) or "").strip()[:4000] for k in FORM_FIELDS}
    recommendation = data.get("recommendation")
    if recommendation is not None and recommendation not in RECOMMENDATIONS:
        raise DomainError("validation-error", "Unknown recommendation", 422, field="recommendation")
    review.form = {
        **(review.form or {}),
        "data_cipher": ctx.enc(json.dumps(clean, ensure_ascii=False)),
        "updated_by": ctx.actor,
        "updated_at": ctx.now.isoformat(),
    }
    if recommendation is not None:
        review.recommendation, review.recommended_by = recommendation, ctx.actor
    if review.status == "scheduled":
        review.status = "open"
    review.version += 1
    ctx.audit("probation.form_saved", review.id)


async def set_evaluators(ctx: Ctx, review: ProbationReview, user_ids: list[str]) -> None:
    ctx.require_hr()
    members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
    unknown = [u for u in user_ids if u not in members]
    if unknown:
        raise DomainError("validation-error", "Evaluators must be members", 422, user_ids=unknown)
    review.form = {**(review.form or {}), "evaluators": sorted(set(user_ids))[:5]}
    review.version += 1
    ctx.audit("probation.evaluators", review.id, count=len(user_ids))


def _roles_of(ctx: Ctx, review: ProbationReview, hire: NewHire) -> list[str]:
    roles = []
    if _is_evaluator(ctx, review, hire):
        roles.append("manager")
    if ctx.access.hr:
        roles.append("hr")
    if ctx.access.signatory:
        roles.append("signatory")
    return roles


async def decide(
    ctx: Ctx,
    review: ProbationReview,
    hire: NewHire,
    decision: str,
    extend_until: date | None,
    note: str | None,
) -> dict[str, Any]:
    """Record one decision maker's vote; final when every role in ``decision_roles`` agreed."""
    ctx.human_only()
    if review.decided_at is not None:
        raise DomainError("conflict", "The decision is already recorded", 409)
    rules = await policy(ctx, review)
    prior = [
        Vote(
            v["user_id"],
            v["role"],
            v["decision"],
            date.fromisoformat(v["extend_until"]) if v.get("extend_until") else None,
        )
        for v in review.votes
    ]
    voted_roles = {v.role for v in prior}
    candidates = [r for r in _roles_of(ctx, review, hire) if r in rules.roles]
    role = next(
        (r for r in candidates if r not in voted_roles), candidates[0] if candidates else ""
    )
    vote = Vote(ctx.actor, role or "none", decision, extend_until)
    check_vote(rules, vote, review.due_date, prior)
    review.votes = [
        *review.votes,
        {
            "user_id": ctx.actor,
            "role": vote.role,
            "decision": decision,
            "at": ctx.now.isoformat(),
            "extend_until": extend_until.isoformat() if extend_until else None,
        },
    ]
    if note:
        notes = (
            json.loads(ctx.dec(review.decision_note_cipher)) if review.decision_note_cipher else []
        )
        review.decision_note_cipher = ctx.enc(
            json.dumps([*notes, {"by": ctx.actor, "note": note[:1000]}], ensure_ascii=False)
        )
    review.version += 1
    ctx.audit("probation.vote", review.id, decision=decision, role=vote.role)
    if not is_final(rules, [*prior, vote]):
        review.status = "awaiting_decision"
        await ctx.session.flush()
        return {
            "status": "recorded",
            "final": False,
            "waiting_for": sorted(set(rules.roles) - {*voted_roles, vote.role}),
        }
    return await _finalize(ctx, review, hire, decision, extend_until)


async def _finalize(
    ctx: Ctx, review: ProbationReview, hire: NewHire, decision: str, extend_until: date | None
) -> dict[str, Any]:
    # Keep previous letters in the personnel file. Each new decision needs its own letter.
    review.letter_id = None
    if decision == "extend" and extend_until is not None:
        review.extension_until = extend_until
        review.due_date = extend_until
        review.votes, review.status = [], "scheduled"
        review.alerts_sent = []
        hire.probation_end_date = extend_until
        hire.version += 1
        await ctx.session.flush()
        await lifecycle.replan(ctx, hire)
        ctx.audit("probation.extended", review.id)
        return {
            "status": "recorded",
            "final": True,
            "outcome": None,
            "extended_until": extend_until,
        }
    outcome = outcome_of(decision)
    review.decision, review.decided_at = decision, ctx.now
    review.decided_by = [v["user_id"] for v in review.votes]
    review.status = "decided"
    target = "confirmed" if decision == "confirm" else "not_confirmed"
    lifecycle.set_status(hire, target, ctx.now)
    hire.probation_ended_at = ctx.now
    await lifecycle.cancel_open_work(ctx, hire)
    ctx.emit(
        "pazira.probation.ended",
        hire.id,
        {
            "new_hire_id": hire.id,
            "tenant_id": ctx.tenant_id,
            "source_ref": hire.source_ref,
            "resana_user_id": hire.resana_user_id,
            "outcome": outcome,
            "ended_at": ctx.now.isoformat(),
        },
        key=hire.id,
    )
    await ctx.session.flush()
    ctx.audit("probation.decided", review.id, outcome=outcome)
    return {"status": "recorded", "final": True, "outcome": outcome}


async def issue_letter(ctx: Ctx, review: ProbationReview, hire: NewHire) -> Letter:
    """HR's act: the letter from the current template, published to the portal and email."""
    ctx.require_hr()
    decision = review.decision or ("extend" if review.extension_until else None)
    if decision is None:
        raise DomainError("invalid-transition", "There is no decision yet", 409)
    if review.letter_id:
        existing = await _published_letter(ctx, review)
        if existing and existing.kind == LETTER_KIND[decision]:
            return existing
        # Older completed reviews could still point to the preceding extension.
        if not (
            existing
            and existing.kind == LETTER_KIND["extend"]
            and review.extension_until
            and review.decision
        ):
            raise DomainError("conflict", "The previous probation letter is unavailable", 409)
    values = (
        {"extend_until": review.extension_until.isoformat()}
        if decision == "extend" and review.extension_until
        else {}
    )
    letter = await letters.issue(ctx, hire, LETTER_KIND[decision], values, publish=True)
    review.letter_id = letter.id
    review.version += 1
    return letter


async def alert(ctx: Ctx, hire: NewHire, days_before: int) -> None:
    """Timer ``probation_alert``: open the form and tell the manager and HR."""
    review = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id,
                ProbationReview.status.in_(("scheduled", "open")),
            )
        )
    ).first()
    if review is None or f"d-{days_before}" in review.alerts_sent:
        return
    review.status = "open"
    review.alerts_sent = [*review.alerts_sent, f"d-{days_before}"]
    link = f"{str(ctx.settings.web_url).rstrip('/')}/probation/{review.id}"
    for user_id in {hire.manager_user_id, hire.created_by} - {None}:
        if user_id and not user_id.startswith("service:"):
            await notify.send(
                ctx.platform,
                template="probation_alert",
                org_id=ctx.tenant_id,
                user_id=user_id,
                channels=["in_app", "email"],
                data={
                    "new_hire_name": hire.name_fa,
                    "days": days_before,
                    "due_date": review.due_date.isoformat(),
                    "link": link,
                },
                key=f"probation-alert:{review.id}:{days_before}",
            )


async def escalate_due(ctx: Ctx, hire: NewHire) -> None:
    """Timer ``probation_due``: no decision on the last day → escalation only, never a decision."""
    review = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id,
                ProbationReview.decided_at.is_(None),
                ProbationReview.status != "cancelled",
            )
        )
    ).first()
    if review is None or "due" in review.alerts_sent:
        return
    review.alerts_sent = [*review.alerts_sent, "due"]
    recipients = {hire.created_by} | {s.user_id for s in await org.signatories(ctx.session)}
    for user_id in recipients - {None}:
        if user_id and not user_id.startswith("service:"):
            await notify.send(
                ctx.platform,
                template="probation_due_no_decision",
                org_id=ctx.tenant_id,
                user_id=user_id,
                channels=["in_app", "email"],
                data={
                    "new_hire_name": hire.name_fa,
                    "due_date": review.due_date.isoformat(),
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/probation/{review.id}",
                },
                key=f"probation-due:{review.id}",
                urgent=True,
            )
    ctx.audit("probation.escalated", review.id)


# --- MCP: confirmation tokens for complete_probation_review --------------------------------------


def confirm_token(ctx: Ctx, review: ProbationReview, payload: dict[str, Any]) -> str:
    """A 5-minute token the same user sends back after explicitly confirming the summary."""
    token = secrets.token_urlsafe(18)
    review.form = {
        **(review.form or {}),
        "mcp_confirm": {
            "hash": token_hash(token),
            "user_id": ctx.actor,
            "payload": payload,
            "expires_at": (ctx.now + CONFIRM_TTL).isoformat(),
        },
    }
    review.version += 1
    return token


def check_confirm_token(
    ctx: Ctx, review: ProbationReview, token: str, payload: dict[str, Any]
) -> None:
    from datetime import datetime

    pending = (review.form or {}).get("mcp_confirm")
    if (
        not pending
        or pending["hash"] != token_hash(token)
        or pending["user_id"] != ctx.actor
        or pending["payload"] != payload
        or datetime.fromisoformat(pending["expires_at"]) < ctx.now
    ):
        raise DomainError("conflict", "The confirmation expired or does not match", 409)
    review.form = {k: v for k, v in review.form.items() if k != "mcp_confirm"}


async def mark_left(ctx: Ctx, hire: NewHire, left_on: date, reason_category: str) -> None:
    """The person left during onboarding or probation (date and a general reason only)."""
    ctx.require_hr()
    ctx.human_only()
    if reason_category not in {"resigned", "terminated", "mutual", "other"}:
        raise DomainError("validation-error", "Unknown reason", 422, field="reason_category")
    in_probation = hire.status in {"onboarding", "probation"}
    lifecycle.set_status(hire, "left", ctx.now)
    hire.left = {"on": left_on.isoformat(), "reason_category": reason_category}
    await lifecycle.cancel_open_work(ctx, hire)
    for review in (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id, ProbationReview.decided_at.is_(None)
            )
        )
    ).all():
        review.status = "cancelled"
    if in_probation and hire.probation_end_date and hire.probation_ended_at is None:
        hire.probation_ended_at = ctx.now
        ctx.emit(
            "pazira.probation.ended",
            hire.id,
            {
                "new_hire_id": hire.id,
                "tenant_id": ctx.tenant_id,
                "source_ref": hire.source_ref,
                "resana_user_id": hire.resana_user_id,
                "outcome": "left",
                "ended_at": ctx.now.isoformat(),
            },
            key=hire.id,
        )
    ctx.audit("new_hire.left", hire.id, reason_category=reason_category)
