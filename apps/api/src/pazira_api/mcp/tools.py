"""Pazira's MCP tools (product doc §6 "ابزارهای MCP").

Each tool mirrors a REST endpoint: same scope, same checks, same service code, display names and
statuses only (never national ids, Sheba numbers, document contents, amounts or check-in text).
Every call is written to ``audit`` with the caller and the agent.

One tool is different on purpose. ``get_new_hire_form`` hands a new hire's own entries to the
Resana browser overlay so it can fill an HR or insurance portal in the HR person's own tab. The
overlay is a program, not a language model, and it gets the full values only for a named reader
of sensitive records, each read audited like the reveal in the web app. Every other caller of
that tool, any assistant included, gets the masked values.
"""

import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field
from sqlalchemy import func, select

from pazira_api.db import set_tenant
from pazira_api.domain.calendar import FIRST_YEAR, LAST_YEAR, plausible
from pazira_api.domain.lifecycle import DomainError, NewHireStatus
from pazira_api.domain.onboarding import FIXED_KINDS
from pazira_api.domain.probation import Vote, check_vote
from pazira_api.errors import Problem
from pazira_api.mcp import Authority, ToolDeps, ToolError, authorize, gate
from pazira_api.mcp import actions as page_actions
from pazira_api.mcp.catalog import ACTIONS, STEPS
from pazira_api.mcp.rows import Rows, RowsFrom
from pazira_api.models import (
    BankAccount,
    CheckIn,
    Contract,
    NewHire,
    Offer,
    ProbationReview,
    Task,
)
from pazira_api.pagination import paginate
from pazira_api.ratelimit import MemoryCounter, limit
from pazira_api.schemas.common import PlausibleDate
from pazira_api.schemas.new_hires import EmploymentKind
from pazira_api.security import Principal
from pazira_api.services import (
    checkins,
    contracts,
    lifecycle,
    new_hires,
    onboarding,
    probation,
    records,
    reports,
    team_calendar,
)
from pazira_api.services import copilot as handbook
from pazira_api.services.context import Ctx, resolve_access
from pazira_api.settings import get_settings
from pazira_api.storage import build_vault

HANDBOOK_WAIT = 18.0  # seconds; then the passages alone answer

# name → (authority, scope); the README "API, MCP and events" table is generated from this.
CATALOG: dict[str, tuple[Authority, str]] = {
    "start_onboarding": (Authority.WRITE, "pazira.new_hires:write"),
    "get_onboarding_status": (Authority.READ, "pazira.new_hires:read"),
    "send_contract_for_signature": (Authority.OUTWARD, "pazira.contracts:write"),
    "complete_probation_review": (Authority.CRITICAL, "pazira.probation:write"),
    "list_onboarding_tasks": (Authority.READ, "pazira.tasks:read"),
    "complete_onboarding_task": (Authority.WRITE, "pazira.tasks:write"),
    "ask_handbook": (Authority.READ, "pazira.settings:read"),
    "list_drafts": (Authority.READ, "pazira.new_hires:read"),
    "list_contracts": (Authority.READ, "pazira.contracts:read"),
    "list_documents": (Authority.READ, "pazira.documents:read"),
    "list_probation_reviews": (Authority.READ, "pazira.probation:read"),
    "list_check_ins": (Authority.READ, "pazira.checkins:read"),
    "get_first_week_plan": (Authority.READ, "pazira.tasks:read"),
    "list_equipment": (Authority.READ, "pazira.tasks:read"),
    "list_onboarding_templates": (Authority.READ, "pazira.tasks:read"),
    "draft_onboarding_plan": (Authority.READ, "pazira.tasks:read"),
    "get_onboarding_report": (Authority.READ, "pazira.reports:read"),
    "list_handbook_articles": (Authority.READ, "pazira.settings:read"),
    "get_calendar": (Authority.READ, "pazira.new_hires:read"),
    "add_onboarding_task": (Authority.WRITE, "pazira.tasks:write"),
    "update_onboarding_task": (Authority.WRITE, "pazira.tasks:write"),
    "plan_equipment": (Authority.WRITE, "pazira.tasks:write"),
    "add_first_week_item": (Authority.WRITE, "pazira.tasks:write"),
    "save_handbook_article": (Authority.WRITE, "pazira.settings:write"),
    "publish_first_week_plan": (Authority.OUTWARD, "pazira.tasks:write"),
    "request_document": (Authority.OUTWARD, "pazira.documents:write"),
    "remind_check_in": (Authority.OUTWARD, "pazira.checkins:write"),
    "search_records": (Authority.READ, "pazira.new_hires:read"),
    "list_new_hires": (Authority.READ, "pazira.new_hires:read"),
    "get_new_hire_form": (Authority.READ, "pazira.documents:read"),
    "open_person_step": (Authority.READ, "pazira.new_hires:read"),
    **{a.name: (Authority(a.kind), a.scope) for a in ACTIONS.values()},
}
ARTICLE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
OWNER_ROLES = ("hr", "it", "manager", "buddy", "new_hire")
EQUIPMENT_KINDS = ("laptop", "phone", "sim_card", "access_card", "uniform", "other")
# The previous Core's browser overlay fills an HR or insurance portal in the HR person's own tab;
# no language model sees what it reads, which is why it alone may get these fields in full. Resana
# Core v2 has no such service, so no agent is the overlay unless ``PAZIRA_LEGACY_COMPANION`` says
# the deployment runs on the previous Core (docs/adr/0019).
OVERLAY = "companion"
PROTECTED = ("mobile", "email", "national_id", "birth_date", "address", "postal_code", "iban")
FULL_FORMS_PER_HOUR = 40
_fallback_counter = MemoryCounter()


@asynccontextmanager
async def service_ctx(deps: ToolDeps, principal: Principal) -> AsyncIterator[Ctx]:
    """The same service context a REST request gets, bound to the caller's organisation."""
    if principal.org_id is None:
        raise ToolError("org-required", "Organization header required")
    settings = deps.settings or get_settings()
    counter = deps.counter or _fallback_counter
    await limit(counter, f"mcp:{principal.agent or principal.sub}", max_hits=60, window_seconds=60)
    access = await resolve_access(deps.platform, principal)
    async with deps.sessionmaker() as session, session.begin():
        await set_tenant(session, principal.org_id)
        yield Ctx(
            session=session,
            platform=deps.platform,
            settings=settings,
            vault=deps.vault or build_vault(settings),
            counter=counter,
            principal=principal,
            access=access,
            tenant_id=principal.org_id,
            now=datetime.now(UTC),
            sessionmaker=deps.sessionmaker,
        )


async def _run[T](
    deps: ToolDeps, principal: Principal, tool: str, work: Callable[[Ctx], Awaitable[T]]
) -> T:
    try:
        async with service_ctx(deps, principal) as ctx:
            result = await work(ctx)
            ctx.audit(f"mcp.{tool}", f"org:{ctx.tenant_id}", tool=tool)
            return result
    except (DomainError, Problem) as exc:
        extra = {
            k: v
            for k, v in exc.extra.items()
            if k in {"possible_duplicate_of", "errors", "attempts_remaining", "limit"}
        }
        message = exc.title + (
            f" {json.dumps(extra, ensure_ascii=False, default=str)}" if extra else ""
        )
        raise ToolError(exc.slug, message) from exc


def _day(value: str, name: str) -> date:
    """A date argument, held to the same years as the REST API's dates."""
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise DomainError("validation-error", f"{name} must be YYYY-MM-DD", 422) from exc
    if not plausible(day):
        raise DomainError(
            "validation-error", f"{name} must be between {FIRST_YEAR} and {LAST_YEAR}", 422
        )
    return day


def _web(ctx: Ctx, path: str) -> str:
    return f"{str(ctx.settings.web_url).rstrip('/')}{path}"


def _moment(value: str, name: str) -> datetime:
    """A date-time argument; a time without a zone is read as Tehran time by the service."""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise DomainError("validation-error", f"{name} must be an ISO date-time", 422) from exc
    if not plausible(moment.date()):
        raise DomainError(
            "validation-error", f"{name} must be between {FIRST_YEAR} and {LAST_YEAR}", 422
        )
    return moment


def _stamp(value: datetime | date | None) -> str | None:
    return value.isoformat() if value is not None else None


async def _seen_hire(ctx: Ctx, new_hire_id: str, *, for_update: bool = False) -> NewHire:
    """A new hire the caller may see, exactly as the REST endpoints decide it."""
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=for_update)
    lifecycle.ensure_can_see(ctx, hire)
    return hire


def _brief(hire: NewHire | None) -> dict[str, Any] | None:
    if hire is None:
        return None
    return {
        "new_hire_id": hire.id,
        "display_name": hire.name_fa,
        "position_title": hire.position_title,
        "start_date": hire.start_date.isoformat(),
    }


async def hire_status(ctx: Ctx, hire: NewHire) -> dict[str, Any]:
    """Display name and statuses only; documents as complete/missing counts."""
    offer = (
        await ctx.session.scalars(
            select(Offer).where(Offer.new_hire_id == hire.id).order_by(Offer.created_at.desc())
        )
    ).first()
    contract = (
        await ctx.session.scalars(
            select(Contract)
            .where(Contract.new_hire_id == hire.id)
            .order_by(Contract.created_at.desc())
        )
    ).first()
    review = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id, ProbationReview.status != "cancelled"
            )
        )
    ).first()
    today = lifecycle.today_of(ctx)
    task_counts = (
        await ctx.session.execute(
            select(
                func.count(),
                func.count().filter(Task.status == "done"),
                func.count().filter(
                    Task.status == "pending", Task.due_date < today, Task.active.is_(True)
                ),
            ).where(Task.new_hire_id == hire.id, Task.status != "cancelled")
        )
    ).one()
    docs = await records.readiness_counts(ctx, hire.id)
    return {
        "new_hire_id": hire.id,
        "display_name": hire.name_fa,
        "position_title": hire.position_title,
        "start_date": hire.start_date.isoformat(),
        "status": hire.status,
        "offer_status": offer.status if offer else None,
        "contract_status": contract.status if contract else None,
        "documents": docs,
        "tasks": {"total": task_counts[0], "done": task_counts[1], "overdue": task_counts[2]},
        "probation": {
            "end_date": hire.probation_end_date.isoformat() if hire.probation_end_date else None,
            "review_status": review.status if review else None,
        },
        "readiness": hire.readiness,
        "web_url": _web(ctx, f"/new-hires/{hire.id}"),
    }


def register(server: MCPServer[Any], tool_deps: ToolDeps) -> None:
    for action in ACTIONS.values():
        page_actions.register(server, tool_deps, action)

    @server.tool(
        name="open_person_step",
        description=(
            "The page for a step only a person takes: confirm a draft, invite a new hire, send or "
            "withdraw an offer, withdraw someone, record leaving, review documents, approve, "
            "send, sign or void a contract, name signatories, delete something. It changes "
            "nothing. record_id is the new hire's id, or the contract's for sign_contract. step "
            "is one of: " + ", ".join(STEPS) + "."
        ),
    )
    async def open_person_step(
        ctx: Context, step: str, record_id: str | None = None
    ) -> dict[str, Any]:
        scope = CATALOG["open_person_step"][1]
        return await page_actions.person_step(tool_deps, ctx, step, record_id, scope)

    @server.tool(
        name="start_onboarding",
        description=(
            "Create a draft new hire and onboarding plan from the matching template for a hire "
            "recorded elsewhere. Sends nothing to the new hire; HR confirms the draft."
        ),
    )
    async def start_onboarding(
        ctx: Context,
        name: str,
        mobile: str,
        position_title: str,
        start_date: str,
        employment_kind: EmploymentKind,
        email: str | None = None,
        department: str | None = None,
        workplace_id: str | None = None,
        manager_user_id: str | None = None,
        buddy_user_id: str | None = None,
        onboarding_template_id: str | None = None,
        source_ref: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["start_onboarding"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            day = _day(start_date, "start_date")
            ref = (
                {"product": str(source_ref["product"]), "ref_id": str(source_ref["ref_id"])}
                if source_ref and source_ref.get("product") and source_ref.get("ref_id")
                else None
            )
            hire, _ = await new_hires.create(
                svc,
                {
                    "name_fa": name,
                    "mobile": mobile,
                    "email": email,
                    "position_title": position_title,
                    "department": department,
                    "workplace_id": workplace_id,
                    "start_date": day,
                    "employment_kind": employment_kind,
                    "manager_user_id": manager_user_id,
                    "buddy_user_id": buddy_user_id,
                },
                source=ref["product"]
                if ref and ref["product"] in {"kadr", "niroo", "fori"}
                else "mcp",
                source_ref=ref,
                needs_review=True,
                template_id=onboarding_template_id,
            )
            hire.onboarding_template_id = onboarding_template_id
            return {
                "new_hire_id": hire.id,
                "status": hire.status,
                "review_url": _web(svc, f"/drafts?focus={hire.id}"),
                "possible_duplicate_of": None,
            }

        return await _run(tool_deps, principal, "start_onboarding", work)

    @server.tool(
        name="get_onboarding_status",
        description=(
            "Status of offer, contract, documents (complete/missing only), tasks and probation "
            "dates for one new hire or those starting soon. A manager sees their own team."
        ),
    )
    async def get_onboarding_status(
        ctx: Context,
        new_hire_id: str | None = None,
        starting_within_days: int | None = None,
        status: list[str] | None = None,
        readiness: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["get_onboarding_status"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            if new_hire_id:
                hire = await lifecycle.get_hire(svc, new_hire_id)
                lifecycle.ensure_can_see(svc, hire)
                return {"items": [await hire_status(svc, hire)], "next_cursor": None}
            stmt = new_hires.query(svc, {"status": status or [], "readiness": readiness})
            if starting_within_days is not None:
                today = lifecycle.today_of(svc)
                stmt = stmt.where(
                    NewHire.start_date >= today,
                    NewHire.start_date <= today + timedelta(days=min(starting_within_days, 60)),
                )
            rows, next_cursor = await paginate(
                svc.session,
                stmt,
                created_at=NewHire.created_at,
                id_=NewHire.id,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            return {"items": [await hire_status(svc, h) for h in rows], "next_cursor": next_cursor}

        return await _run(tool_deps, principal, "get_onboarding_status", work)

    @server.tool(
        name="send_contract_for_signature",
        description=(
            "Send an HR-approved contract to the new hire for signature, with a portal invite. "
            "Does not change the contract. May need a person's approval first."
        ),
    )
    async def send_contract_for_signature(
        ctx: Context,
        contract_id: str,
        channels: Annotated[list[Literal["sms", "email"]], Field(min_length=1)],
        signing_deadline: str | None = None,
        message: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["send_contract_for_signature"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            contract = await contracts.get_contract(svc, contract_id, for_update=True)
            if contract.status != "approved":
                raise DomainError(
                    "contract-not-approved", "HR has not approved the final text", 409
                )
            hire = await lifecycle.get_hire(svc, contract.new_hire_id)
            text = (message or "").strip()
            if len(text) > 300 or "{{" in text:
                raise DomainError("validation-error", "Plain text of at most 300 characters", 422)
            chosen = [str(c) for c in dict.fromkeys(channels)]
            deadline = _day(signing_deadline, "signing_deadline") if signing_deadline else None
            sent_by = " و ".join({"sms": "پیامک", "email": "ایمیل"}[c] for c in chosen)
            ends = contract.term_end.isoformat() if contract.term_end else None
            decision = await gate(
                tool_deps,
                principal,
                authority=Authority.OUTWARD,
                action="pazira.send_contract_for_signature",
                summary={
                    "fa": f"فرستادن قرارداد {hire.name_fa} ({hire.position_title}) با {sent_by} "
                    f"به {hire.mobile_masked or 'آدرس ثبت‌شده'} برای امضا. شروع قرارداد: "
                    f"{contract.term_start.isoformat() if contract.term_start else '—'}"
                    + (f"، پایان: {ends}" if ends else "")
                    + (f"، مهلت امضا: {signing_deadline}" if signing_deadline else "")
                    + (f". پیام: {text}" if text else ""),
                    "en": f"Send the contract of {hire.name_fa} ({hire.position_title}) by "
                    f"{' and '.join(chosen)} to {hire.mobile_masked or 'the saved address'} to "
                    "sign. Contract starts "
                    f"{contract.term_start.isoformat() if contract.term_start else '—'}"
                    + (f", ends {ends}" if ends else "")
                    + (f", sign by {signing_deadline}" if signing_deadline else "")
                    + (f". Message: {text}" if text else ""),
                },
                review_url=_web(svc, f"/new-hires/{hire.id}/contract"),
            )
            if decision is not None:
                return decision
            result = await contracts.send(
                svc, contract, channels=chosen, signing_deadline=deadline, message=text or None
            )
            sent = result["contract"]
            return {
                "status": "sent",
                "contract_id": sent.id,
                "sent_at": sent.sent_at.isoformat() if sent.sent_at else None,
                "portal_invite": result["portal_invite"],
            }

        return await _run(tool_deps, principal, "send_contract_for_signature", work)

    @server.tool(
        name="complete_probation_review",
        description=(
            "Record the end-of-probation decision. Never runs for an agent (it returns the form "
            "link); for a person it asks for explicit confirmation with a 5-minute token."
        ),
    )
    async def complete_probation_review(
        ctx: Context,
        probation_review_id: str,
        decision: str,
        extend_until: str | None = None,
        note: str | None = None,
        confirm_token: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["complete_probation_review"][1])
        settings = tool_deps.settings or get_settings()
        if principal.is_agent:
            # nothing from the agent is stored: no draft, no recommendation
            refused = await gate(
                tool_deps,
                principal,
                authority=Authority.CRITICAL,
                action="pazira.complete_probation_review",
            )
            return {
                **(refused or {"status": "requires_human", "draft_id": None}),
                "form_url": f"{str(settings.web_url).rstrip('/')}/probation/{probation_review_id}",
            }

        async def work(svc: Ctx) -> dict[str, Any]:
            review, hire = await probation.get_review(svc, probation_review_id, for_update=True)
            if review.decided_at is not None:
                raise DomainError("conflict", "The decision is already recorded", 409)
            until = _day(extend_until, "extend_until") if extend_until else None
            payload = {
                "decision": decision,
                "extend_until": extend_until,
                "note": (note or "")[:1000] or None,
            }
            if confirm_token is None:
                rules = await probation.policy(svc, review)
                prior = [
                    Vote(
                        v["user_id"],
                        v["role"],
                        v["decision"],
                        date.fromisoformat(v["extend_until"]) if v.get("extend_until") else None,
                    )
                    for v in review.votes
                ]
                roles = [r for r in ("manager", "hr") if r in rules.roles]
                role = (
                    "hr"
                    if svc.access.hr and "hr" in roles
                    else ("manager" if hire.manager_user_id == svc.actor else "none")
                )
                check_vote(rules, Vote(svc.actor, role, decision, until), review.due_date, prior)
                token = probation.confirm_token(svc, review, payload)
                return {
                    "status": "confirmation_required",
                    "confirm_token": token,
                    "expires_in_seconds": int(probation.CONFIRM_TTL.total_seconds()),
                    "summary": {
                        "new_hire": hire.name_fa,
                        "position_title": hire.position_title,
                        "due_date": review.due_date.isoformat(),
                        "decision": decision,
                        "extend_until": extend_until,
                    },
                }
            probation.check_confirm_token(svc, review, confirm_token, payload)
            result = await probation.decide(svc, review, hire, decision, until, note)
            return {
                "status": "recorded",
                "outcome": result.get("outcome"),
                "final": result.get("final", True),
                "waiting_for": result.get("waiting_for"),
            }

        return await _run(tool_deps, principal, "complete_probation_review", work)

    @server.tool(
        name="ask_handbook",
        description=(
            "Ask Pazira: answers a question from the company handbook HR keeps in Pazira "
            "(policies, first day, parking, equipment, leave) with its sources, in Persian or "
            "English. found=false means the handbook does not say; never invent a policy."
        ),
    )
    async def ask_handbook(ctx: Context, question: str, locale: str = "fa") -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["ask_handbook"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            text = " ".join(question.split())[:500]
            if len(text) < 3:
                raise Problem(422, "validation-error", "Ask a question")
            out = await handbook.ask(
                svc, text, "en" if locale == "en" else "fa", patience=HANDBOOK_WAIT
            )
            return {
                "answer": out["answer"],
                "found": out["found"],
                "ai": out["ai"],
                "sources": out["sources"],
                "passages": out["passages"],
                "missing": None
                if out["ai"] or not out["found"]
                else "The AI model gave no answer in time; these are the handbook's own passages.",
            }

        return await _run(tool_deps, principal, "ask_handbook", work)

    @server.tool(
        name="list_onboarding_tasks",
        description="Onboarding tasks of the user (IT, manager, buddy) or of one new hire.",
    )
    async def list_onboarding_tasks(
        ctx: Context,
        assignee: str = "me",
        status: list[str] | None = None,
        due_within_days: int | None = None,
        new_hire_id: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_onboarding_tasks"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            if assignee != "me" and not svc.access.hr:
                raise Problem(403, "forbidden", "Only HR lists another person's tasks")
            stmt = onboarding.task_query(
                svc,
                {
                    "assignee": assignee,
                    "status": status or [],
                    "due_within_days": due_within_days,
                    "new_hire_id": new_hire_id,
                },
            )
            rows, next_cursor = await paginate(
                svc.session,
                stmt,
                created_at=Task.created_at,
                id_=Task.id,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            hires = await onboarding.hires_by_id(svc, {t.new_hire_id for t in rows})
            return {
                "items": [
                    {
                        "task_id": t.id,
                        "title": t.title_fa,
                        "kind": t.kind,
                        "owner_role": t.owner_role,
                        "required": t.required,
                        "due_at": t.due_date.isoformat() if t.due_date else None,
                        "status": t.status,
                        "new_hire": {
                            "display_name": hires[t.new_hire_id].name_fa,
                            "position_title": hires[t.new_hire_id].position_title,
                            "start_date": hires[t.new_hire_id].start_date.isoformat(),
                        },
                        "web_url": _web(svc, f"/tasks/{t.id}"),
                    }
                    for t in rows
                ],
                "next_cursor": next_cursor,
            }

        return await _run(tool_deps, principal, "list_onboarding_tasks", work)

    @server.tool(
        name="complete_onboarding_task",
        description=(
            "Mark a task assigned to the user as done, with an optional note. Reversible by HR "
            "or the assignee. HR's fixed tasks close only with a person's own HR token."
        ),
    )
    async def complete_onboarding_task(
        ctx: Context,
        task_id: str,
        note: str | None = None,
        access_items_done: list[str] | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["complete_onboarding_task"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            task, _ = await onboarding.get_task(svc, task_id)
            if task.kind in FIXED_KINDS:
                svc.human_only()
            done = await onboarding.complete_task(svc, task_id, note, access_items_done)
            return {
                "task_id": done.id,
                "status": done.status,
                "completed_at": done.completed_at.isoformat() if done.completed_at else None,
            }

        return await _run(tool_deps, principal, "complete_onboarding_task", work)

    @server.tool(
        name="list_drafts",
        description=(
            "New hires another product or an agent created that still wait for HR to confirm "
            "them: who, the job, the start date and source. "
            "Search by name, position, department or source. HR only. "
            "Confirming is a person's act in the web app."
        ),
    )
    async def list_drafts(
        ctx: Context,
        limit: int = 20,
        rows_from: RowsFrom = 1,
        q: Annotated[str | None, Field(max_length=100)] = None,
        source: Annotated[str | None, Field(max_length=20)] = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_drafts"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            view = Rows(rows_from, max(1, min(limit, 100)))
            rows, count = await new_hires.draft_queue(
                svc, q=q, source=source, focus=None, offset=view.first - 1, limit=view.most
            )
            view.page("items", len(rows), count)
            return {
                "count": count,
                "items": [
                    {
                        **(_brief(h) or {}),
                        "department": h.department,
                        "source": h.source,
                        "review_url": _web(svc, f"/drafts?focus={h.id}"),
                    }
                    for h in rows
                ],
                **view.told(),
            }

        return await _run(tool_deps, principal, "list_drafts", work)

    @server.tool(
        name="list_contracts",
        description=(
            "Contracts with their status (draft, approved, sent, employee_signed, completed, "
            "declined, void), dates and signing deadline; ready_to_send marks the ones "
            "send_contract_for_signature accepts. Never the text or an amount. HR only. Filter "
            "by status, by new hire, or signing_overdue=true for signatures past their deadline."
        ),
    )
    async def list_contracts(
        ctx: Context,
        status: list[str] | None = None,
        new_hire_id: str | None = None,
        signing_overdue: bool = False,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_contracts"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            stmt = contracts.list_query(
                svc,
                {
                    "status": status or [],
                    "new_hire_id": new_hire_id,
                    "signing_overdue": signing_overdue,
                },
            )
            rows, next_cursor = await paginate(
                svc.session,
                stmt,
                created_at=Contract.created_at,
                id_=Contract.id,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            hires = await onboarding.hires_by_id(svc, {c.new_hire_id for c in rows})
            today = lifecycle.today_of(svc)
            return {
                "items": [
                    {
                        "contract_id": c.id,
                        "new_hire": _brief(hires.get(c.new_hire_id)),
                        "kind": c.kind,
                        "status": c.status,
                        "ready_to_send": c.status == "approved",
                        "term_start": _stamp(c.term_start),
                        "term_end": _stamp(c.term_end),
                        "probation_end_date": _stamp(c.probation_end_date),
                        "signing_deadline": _stamp(c.signing_deadline),
                        "signing_overdue": c.status in {"sent", "employee_signed"}
                        and c.signing_deadline is not None
                        and c.signing_deadline < today,
                        "sent_at": _stamp(c.sent_at),
                        "completed_at": _stamp(c.completed_at),
                        "web_url": _web(svc, f"/new-hires/{c.new_hire_id}/contract"),
                    }
                    for c in rows
                ],
                "next_cursor": next_cursor,
            }

        return await _run(tool_deps, principal, "list_contracts", work)

    @server.tool(
        name="list_documents",
        description=(
            "The documents one new hire was asked for and where each stands (requested, "
            "uploaded, accepted, rejected, waived), with the reason of a rejection. Never the "
            "file or what was read from it. For HR and the named readers of sensitive records."
        ),
    )
    async def list_documents(ctx: Context, new_hire_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_documents"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            hire = await _seen_hire(svc, new_hire_id)
            if not (svc.access.hr or svc.access.sensitive):
                raise Problem(
                    403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"]
                )
            rows = await records.list_documents(svc, hire.id)
            return {
                "new_hire": _brief(hire),
                "summary": await records.readiness_counts(svc, hire.id),
                "items": [
                    {
                        "document_id": d.id,
                        "kind": d.kind,
                        "title": d.title_fa,
                        "title_en": d.title_en,
                        "status": d.status,
                        "requested_at": _stamp(d.requested_at),
                        "uploaded_at": _stamp(d.uploaded_at),
                        "reviewed_at": _stamp(d.reviewed_at),
                        "reject_reason": d.reject_reason,
                        "waived": d.status == "waived",
                    }
                    for d in rows
                    if d.status != "purged"
                ],
            }

        return await _run(tool_deps, principal, "list_documents", work)

    @server.tool(
        name="list_probation_reviews",
        description=(
            "Probation reviews coming up or recently decided, with the review id "
            "complete_probation_review takes, the due date and the status. A manager sees "
            "their own team. The decision itself is always a person's."
        ),
    )
    async def list_probation_reviews(
        ctx: Context,
        status: list[str] | None = None,
        due_within_days: int | None = None,
        limit: int = 20,
        cursor: str | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_probation_reviews"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            if due_within_days is not None and not 0 <= due_within_days <= 365:
                raise DomainError("validation-error", "due_within_days is 0 to 365", 422)
            if q and (len(q) > 120 or "\x00" in q):
                raise DomainError("validation-error", "Search text must fit in 120 characters", 422)
            stmt = probation.list_query(
                svc, {"status": status or [], "due_within_days": due_within_days, "q": q}
            )
            rows, next_cursor = await paginate(
                svc.session,
                stmt,
                created_at=ProbationReview.created_at,
                id_=ProbationReview.id,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            hires = await onboarding.hires_by_id(svc, {r.new_hire_id for r in rows})
            today = lifecycle.today_of(svc)
            return {
                "items": [
                    {
                        "probation_review_id": r.id,
                        "new_hire": _brief(hires.get(r.new_hire_id)),
                        "due_date": r.due_date.isoformat(),
                        "days_left": (r.due_date - today).days,
                        "status": r.status,
                        "decision": r.decision,
                        "decided_at": _stamp(r.decided_at),
                        "extension_until": _stamp(r.extension_until),
                        "form_url": _web(svc, f"/probation/{r.id}"),
                    }
                    for r in rows
                ],
                "next_cursor": next_cursor,
            }

        return await _run(tool_deps, principal, "list_probation_reviews", work)

    @server.tool(
        name="list_check_ins",
        description=(
            "The 30, 60 and 90 day check-ins: who was asked (the new hire or the manager), "
            "when it opened and closes and whether it was answered. Never an answer or a "
            "comment. HR only. Filters: due, overdue, answered, milestone (d30, d60, d90)."
        ),
    )
    async def list_check_ins(
        ctx: Context,
        due: bool = False,
        overdue: bool = False,
        answered: bool = False,
        milestone: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_check_ins"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            if milestone is not None and milestone not in {"d30", "d60", "d90"}:
                raise DomainError("validation-error", "milestone is d30, d60 or d90", 422)
            stmt = checkins.org_query(
                svc, {"due": due, "overdue": overdue, "answered": answered, "milestone": milestone}
            )
            rows, next_cursor = await paginate(
                svc.session,
                stmt,
                created_at=CheckIn.created_at,
                id_=CheckIn.id,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            hires = await onboarding.hires_by_id(svc, {r.new_hire_id for r in rows})
            return {
                "items": [
                    {
                        "check_in_id": r.id,
                        "new_hire": _brief(hires.get(r.new_hire_id)),
                        "milestone": r.milestone,
                        "respondent": r.respondent,
                        "status": r.status,
                        "opens_on": _stamp(r.opens_on),
                        "closes_on": _stamp(r.closes_on),
                        "submitted_at": _stamp(r.submitted_at),
                        "reminded_at": _stamp(r.reminded_at),
                    }
                    for r in rows
                ],
                "next_cursor": next_cursor,
            }

        return await _run(tool_deps, principal, "list_check_ins", work)

    @server.tool(
        name="get_first_week_plan",
        description=(
            "The first-week plan of one new hire: each item's time, title, place and the "
            "colleagues in it, and whether the plan is already published to the portal."
        ),
    )
    async def get_first_week_plan(ctx: Context, new_hire_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["get_first_week_plan"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            hire = await lifecycle.get_hire(svc, new_hire_id)
            rows = await onboarding.list_agenda(svc, hire)
            return {
                "new_hire": _brief(hire),
                "published": bool(rows) and all(r.published_at is not None for r in rows),
                "items": [
                    {
                        "item_id": r.id,
                        "starts_at": r.starts_at.isoformat(),
                        "ends_at": _stamp(r.ends_at),
                        "title": r.title,
                        "place": r.place,
                        "online": r.meeting_url is not None,
                        "with_user_ids": list(r.with_user_ids or []),
                        "published": r.published_at is not None,
                    }
                    for r in rows
                ],
                "web_url": _web(svc, f"/new-hires/{hire.id}"),
            }

        return await _run(tool_deps, principal, "get_first_week_plan", work)

    @server.tool(
        name="list_equipment",
        description=(
            "The equipment planned for one new hire (laptop, phone, SIM, access card, "
            "uniform) and where each item stands: planned, ready, handed over, and whether the "
            "new hire confirmed receiving it."
        ),
    )
    async def list_equipment(ctx: Context, new_hire_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_equipment"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            hire = await lifecycle.get_hire(svc, new_hire_id)
            rows = await onboarding.list_equipment(svc, hire)
            return {
                "new_hire": _brief(hire),
                "items": [
                    {
                        "item_id": r.id,
                        "kind": r.kind,
                        "description": r.description,
                        "status": r.status,
                        "handed_over_at": _stamp(r.handed_over_at),
                        "confirmed_by_new_hire": r.acknowledged_at is not None,
                    }
                    for r in rows
                ],
            }

        return await _run(tool_deps, principal, "list_equipment", work)

    @server.tool(
        name="draft_onboarding_plan",
        description=(
            "Preview a company's onboarding template without creating a hire or assigning tasks. "
            "Pass an onboarding_template_id from list_onboarding_templates. Optional start_date "
            "is YYYY-MM-DD and defaults to today in Tehran. Includes fixed HR tasks, dependencies, "
            "gates and working-day deadlines. HR only."
        ),
    )
    async def draft_onboarding_plan(
        ctx: Context, onboarding_template_id: str, start_date: str | None = None
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["draft_onboarding_plan"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            day = (
                _day(start_date, "start_date")
                if start_date is not None
                else lifecycle.today_of(svc)
            )
            return await onboarding.preview_plan(svc, onboarding_template_id, day)

        return await _run(tool_deps, principal, "draft_onboarding_plan", work)

    @server.tool(
        name="list_onboarding_templates",
        description=(
            "The company's onboarding templates with the id start_onboarding takes, who each "
            "applies to and how many tasks it creates. HR only."
        ),
    )
    async def list_onboarding_templates(ctx: Context) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_onboarding_templates"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            rows = await onboarding.list_templates(svc)
            return {
                "items": [
                    {
                        "onboarding_template_id": r.id,
                        "name": r.name,
                        "is_default": r.is_default,
                        "applies_to": r.applies_to,
                        "tasks": len(r.tasks or []),
                        "owner_roles": sorted(
                            {str(t.get("owner_role")) for t in r.tasks or [] if t.get("owner_role")}
                        ),
                    }
                    for r in rows
                ]
            }

        return await _run(tool_deps, principal, "list_onboarding_templates", work)

    @server.tool(
        name="get_onboarding_report",
        description=(
            "One of Pazira's reports. name: overview (statuses, day-one readiness, days from "
            "accepting to signing), readiness (who starts soon and what is missing), tasks "
            "(on-time ratio by department and owner), probation (upcoming and decided on "
            "time); for HR also contracts, documents and check-ins (aggregates, shown only for "
            "groups of five or more). Dates are YYYY-MM-DD."
        ),
    )
    async def get_onboarding_report(
        ctx: Context,
        name: str = "overview",
        from_date: str | None = None,
        to_date: str | None = None,
        department: str | None = None,
        workplace_id: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["get_onboarding_report"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            data = await reports.build(
                svc,
                name,
                {
                    "from": _day(from_date, "from_date") if from_date else None,
                    "to": _day(to_date, "to_date") if to_date else None,
                    "department": department,
                    "workplace_id": workplace_id,
                },
            )
            return dict(json.loads(json.dumps(data, default=str, ensure_ascii=False)))

        return await _run(tool_deps, principal, "get_onboarding_report", work)

    @server.tool(
        name="get_calendar",
        description=(
            "What happens on which day between from_date and to_date (YYYY-MM-DD, at most 62 "
            "days; by default the next 14 days): first days with their readiness, contract "
            "signing deadlines, check-ins that open or close, ends of probation and how many "
            "tasks fall due. kinds narrows it: start, signing_deadline, check_in, probation_due, "
            "tasks_due. HR sees the organisation, a manager their own team. Display names, "
            "dates and statuses only."
        ),
    )
    async def get_calendar(
        ctx: Context,
        from_date: str | None = None,
        to_date: str | None = None,
        kinds: list[str] | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["get_calendar"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            first = _day(from_date, "from_date") if from_date else lifecycle.today_of(svc)
            last = _day(to_date, "to_date") if to_date else first + timedelta(days=13)
            data = await team_calendar.build(svc, first, last, kinds)
            return {
                "from": data["from"].isoformat(),
                "to": data["to"].isoformat(),
                "today": data["today"].isoformat(),
                "kinds": data["kinds"],
                "counts": data["counts"],
                "holidays": [
                    {"day": h["day"].isoformat(), "title": h["title"]} for h in data["holidays"]
                ],
                "events": [
                    {
                        key: value
                        for key, value in {
                            "kind": e["kind"],
                            "day": e["day"].isoformat(),
                            "new_hire_id": e["new_hire_id"],
                            "display_name": e["name_fa"],
                            "position_title": e["position_title"],
                            "status": e["status"],
                            "readiness": e["readiness"],
                            "milestone": e["milestone"],
                            "count": e["count"],
                            "overdue": e["overdue"] or None,
                        }.items()
                        if value is not None
                    }
                    for e in data["events"]
                ],
            }

        return await _run(tool_deps, principal, "get_calendar", work)

    @server.tool(
        name="list_handbook_articles",
        description=(
            "The articles of the company handbook that ask_handbook answers from: id, title, "
            "length and when each was last changed. HR only."
        ),
    )
    async def list_handbook_articles(ctx: Context) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_handbook_articles"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            return {
                "items": [
                    {
                        "article_id": a["id"],
                        "title": a["title"],
                        "characters": len(a.get("body") or ""),
                        "updated_at": a.get("updated_at"),
                    }
                    for a in await handbook.articles(svc)
                ]
            }

        return await _run(tool_deps, principal, "list_handbook_articles", work)

    @server.tool(
        name="add_onboarding_task",
        description=(
            "Add a task to one new hire's onboarding. owner_role: hr | it | manager | buddy | "
            "new_hire; without an assignee the manager, buddy or new hire of that role gets "
            "it. due_date is YYYY-MM-DD. For HR or the new hire's manager."
        ),
    )
    async def add_onboarding_task(
        ctx: Context,
        new_hire_id: str,
        title: str,
        owner_role: str = "hr",
        assignee_user_id: str | None = None,
        due_date: str | None = None,
        required: bool = False,
        notes: str | None = None,
        title_en: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["add_onboarding_task"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            text = " ".join(title.split())
            if not 1 <= len(text) <= 300:
                raise DomainError("validation-error", "title is 1 to 300 characters", 422)
            if owner_role not in OWNER_ROLES:
                raise DomainError("validation-error", "Unknown owner role", 422)
            hire = await _seen_hire(svc, new_hire_id, for_update=True)
            task = await onboarding.create_task(
                svc,
                hire,
                {
                    "title_fa": text,
                    "title_en": (title_en or "").strip()[:300] or None,
                    "owner_role": owner_role,
                    "assignee_user_id": assignee_user_id,
                    "due_date": _day(due_date, "due_date") if due_date else None,
                    "required": required,
                    "notes": (notes or "").strip()[:2000] or None,
                },
            )
            return {
                "task_id": task.id,
                "status": task.status,
                "owner_role": task.owner_role,
                "assignee_user_id": task.assignee_user_id,
                "due_at": _stamp(task.due_date),
                "web_url": _web(svc, f"/tasks/{task.id}"),
            }

        return await _run(tool_deps, principal, "add_onboarding_task", work)

    @server.tool(
        name="update_onboarding_task",
        description=(
            "Hand a task to another colleague, move its due date or add a note. For HR or the "
            "new hire's manager. Closing a task is complete_onboarding_task."
        ),
    )
    async def update_onboarding_task(
        ctx: Context,
        task_id: str,
        assignee_user_id: str | None = None,
        due_date: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["update_onboarding_task"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            patch: dict[str, Any] = {}
            if assignee_user_id is not None:
                patch["assignee_user_id"] = assignee_user_id.strip()[:80]
            if due_date is not None:
                patch["due_date"] = _day(due_date, "due_date")
            if notes is not None:
                patch["notes"] = notes.strip()[:2000]
            if not patch:
                raise DomainError("validation-error", "Give an assignee, a due date or a note", 422)
            task, hire = await onboarding.get_task(svc, task_id, for_update=True)
            await onboarding.update_task(svc, task, hire, patch)
            return {
                "task_id": task.id,
                "status": task.status,
                "assignee_user_id": task.assignee_user_id,
                "due_at": _stamp(task.due_date),
            }

        return await _run(tool_deps, principal, "update_onboarding_task", work)

    @server.tool(
        name="plan_equipment",
        description=(
            "Plan a piece of equipment for one new hire. kind: laptop | phone | sim_card | "
            "access_card | uniform | other. It starts as planned; IT marks it ready and "
            "handed over, and the new hire confirms."
        ),
    )
    async def plan_equipment(
        ctx: Context, new_hire_id: str, kind: str, description: str
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["plan_equipment"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            text = " ".join(description.split())
            if kind not in EQUIPMENT_KINDS:
                raise DomainError("validation-error", "Unknown equipment kind", 422)
            if not 1 <= len(text) <= 300:
                raise DomainError("validation-error", "description is 1 to 300 characters", 422)
            hire = await lifecycle.get_hire(svc, new_hire_id)
            item = await onboarding.create_equipment(svc, hire, {"kind": kind, "description": text})
            return {"item_id": item.id, "kind": item.kind, "status": item.status}

        return await _run(tool_deps, principal, "plan_equipment", work)

    @server.tool(
        name="add_first_week_item",
        description=(
            "Add an item to one new hire's first-week plan: a start time, a title, a place or "
            "a meeting link and the colleagues who join. preset='first_day' adds the default "
            "first day instead (arrival, meeting the team, lunch with the buddy). Nothing is "
            "shown to the new hire until publish_first_week_plan."
        ),
    )
    async def add_first_week_item(
        ctx: Context,
        new_hire_id: str,
        title: str | None = None,
        starts_at: str | None = None,
        ends_at: str | None = None,
        place: str | None = None,
        meeting_url: str | None = None,
        with_user_ids: list[str] | None = None,
        preset: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["add_first_week_item"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            data: dict[str, Any]
            if preset is not None:
                if preset != "first_day":
                    raise DomainError("validation-error", "preset is first_day", 422)
                data = {"preset": "first_day"}
            else:
                text = " ".join((title or "").split())
                if not text or starts_at is None:
                    raise Problem(422, "validation-error", "An item needs a start and a title")
                if meeting_url is not None and not meeting_url.startswith("https://"):
                    raise DomainError("validation-error", "meeting_url must be https", 422)
                data = {
                    "title": text[:200],
                    "starts_at": _moment(starts_at, "starts_at"),
                    "with_user_ids": [str(u) for u in (with_user_ids or [])][:10],
                }
                if ends_at is not None:
                    data["ends_at"] = _moment(ends_at, "ends_at")
                if place:
                    data["place"] = place.strip()[:300]
                if meeting_url:
                    data["meeting_url"] = meeting_url.strip()[:500]
            hire = await lifecycle.get_hire(svc, new_hire_id, for_update=True)
            rows = await onboarding.create_agenda(svc, hire, data)
            return {
                "items": [
                    {
                        "item_id": r.id,
                        "starts_at": r.starts_at.isoformat(),
                        "title": r.title,
                        "published": r.published_at is not None,
                    }
                    for r in rows
                ]
            }

        return await _run(tool_deps, principal, "add_first_week_item", work)

    @server.tool(
        name="save_handbook_article",
        description=(
            "Write or replace an article of the company handbook that Ask Pazira answers new "
            "hires from. article_id is a short slug (a-z, 0-9, hyphens). Write only what HR "
            "gave you: this text is quoted to new hires as company policy. HR only."
        ),
    )
    async def save_handbook_article(
        ctx: Context, article_id: str, title: str, body: str
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["save_handbook_article"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            if not ARTICLE_ID.fullmatch(article_id):
                raise DomainError(
                    "validation-error", "article_id is a slug of a-z, 0-9 and hyphens", 422
                )
            heading = " ".join(title.split())
            if not 2 <= len(heading) <= 200:
                raise DomainError("validation-error", "title is 2 to 200 characters", 422)
            if not 10 <= len(body.strip()) <= 20_000:
                raise DomainError("validation-error", "body is 10 to 20000 characters", 422)
            article = await handbook.put_article(svc, article_id, heading, body.strip())
            return {
                "article_id": article["id"],
                "title": article["title"],
                "updated_at": article.get("updated_at"),
            }

        return await _run(tool_deps, principal, "save_handbook_article", work)

    @server.tool(
        name="publish_first_week_plan",
        description=(
            "Show the first-week plan to the new hire in the portal and send the calendar "
            "invitations to the colleagues in it. May need a person's approval first."
        ),
    )
    async def publish_first_week_plan(ctx: Context, new_hire_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["publish_first_week_plan"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            hire = await lifecycle.get_hire(svc, new_hire_id, for_update=True)
            planned = await onboarding.list_agenda(svc, hire)
            onboarding.require_hr_or_manager(svc, hire)
            if not planned:
                raise DomainError("validation-error", "Add at least one item first", 422)
            invited = len({u for r in planned for u in r.with_user_ids or []})
            decision = await gate(
                tool_deps,
                principal,
                authority=Authority.OUTWARD,
                action="pazira.publish_first_week_plan",
                summary={
                    "fa": f"نشان دادن برنامه‌ی هفته‌ی اول به {hire.name_fa} ({hire.position_title}) "
                    f"با {len(planned)} مورد و فرستادن دعوت تقویم برای {invited} همکار.",
                    "en": f"Show the first-week plan to {hire.name_fa} ({hire.position_title}): "
                    f"{len(planned)} items, with calendar invitations to {invited} colleagues.",
                },
                review_url=_web(svc, f"/new-hires/{hire.id}"),
            )
            if decision is not None:
                return decision
            rows = await onboarding.publish_agenda(svc, hire)
            return {"status": "published", "new_hire_id": hire.id, "items": len(rows)}

        return await _run(tool_deps, principal, "publish_first_week_plan", work)

    @server.tool(
        name="request_document",
        description=(
            "Ask the new hire for a document again (after a rejection or a waiver) or for an "
            "extra one, with the reason they will read. kind is the document's kind from "
            "list_documents, or 'other' with a title. May need a person's approval first. HR "
            "only."
        ),
    )
    async def request_document(
        ctx: Context,
        new_hire_id: str,
        reason: str,
        kind: str = "other",
        title: str | None = None,
        title_en: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["request_document"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            why = " ".join(reason.split())
            if not 5 <= len(why) <= 500 or "{{" in why:
                raise DomainError("reason-required", "A reason of 5 to 500 characters", 422)
            hire = await lifecycle.get_hire(svc, new_hire_id, for_update=True)
            data = {
                "kind": kind.strip()[:40] or "other",
                "reason": why,
                "title_fa": (title or "").strip()[:200] or None,
                "title_en": (title_en or "").strip()[:200] or None,
            }
            decision = await gate(
                tool_deps,
                principal,
                authority=Authority.OUTWARD,
                action="pazira.request_document",
                summary={
                    "fa": f"درخواست مدرک «{data['title_fa'] or data['kind']}» از {hire.name_fa}. "
                    f"دلیلی که می‌خواند: {why}",
                    "en": f"Ask {hire.name_fa} for the document "
                    f"“{data['title_en'] or data['title_fa'] or data['kind']}”. The reason they "
                    f"will read: {why}",
                },
                review_url=_web(svc, f"/new-hires/{hire.id}"),
            )
            if decision is not None:
                return decision
            doc = await records.request_document(svc, hire, data)
            return {
                "status": "requested",
                "document_id": doc.id,
                "kind": doc.kind,
                "document_status": doc.status,
            }

        return await _run(tool_deps, principal, "request_document", work)

    @server.tool(
        name="remind_check_in",
        description=(
            "Send a reminder to the people who have not answered an open check-in. May need a "
            "person's approval first. HR only."
        ),
    )
    async def remind_check_in(ctx: Context, check_in_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["remind_check_in"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            svc.require_hr()
            row, hire = await checkins.get(svc, check_in_id)
            if row.status != "open":
                raise DomainError("invalid-transition", "This check-in is not open", 409)
            decision = await gate(
                tool_deps,
                principal,
                authority=Authority.OUTWARD,
                action="pazira.remind_check_in",
                summary={
                    "fa": f"یادآوری نظرسنجی «{row.milestone}» به کسانی که هنوز درباره‌ی "
                    f"{hire.name_fa} پاسخ نداده‌اند. تا {_stamp(row.closes_on)} باز است.",
                    "en": f"Remind the people who have not answered the “{row.milestone}” check-in "
                    f"of {hire.name_fa}. It is open until {_stamp(row.closes_on)}.",
                },
                review_url=_web(svc, f"/new-hires/{hire.id}"),
            )
            if decision is not None:
                return decision
            await checkins.manual_remind(svc, row, hire)
            return {"status": "reminded", "check_in_id": row.id, "milestone": row.milestone}

        return await _run(tool_deps, principal, "remind_check_in", work)

    @server.tool(
        name="search_records",
        description=(
            "Search onboarding roles visible to this caller. Returns the total and links to open."
        ),
    )
    async def search_records(
        ctx: Context,
        q: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=20)] = 6,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["search_records"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            rows, _, total = await new_hires.list_hires(svc, {"q": q}, limit, None)
            base = str(get_settings().web_url).rstrip("/")
            return {
                "total": total,
                "items": [
                    {
                        "id": row.id,
                        "kind": "onboarding",
                        "title": row.position_title,
                        "note": row.department or "",
                        "url": f"{base}/new-hires/{row.id}",
                    }
                    for row in rows
                ],
            }

        return await _run(tool_deps, principal, "search_records", work)

    @server.tool(
        name="list_new_hires",
        description=(
            "Find new hires by name, role or department. Filter by onboarding status, "
            "location, workplace, manager, source, readiness and inclusive start dates. "
            "HR sees all permitted hires and a manager sees their own. Withdrawn hires "
            "are omitted unless selected or include_closed is true. Results start with "
            "the earliest start date. Keep the filters and use rows_from for another page. "
            "Use an item id with get_new_hire_form."
        ),
    )
    async def list_new_hires(
        ctx: Context,
        limit: int = 50,
        rows_from: RowsFrom = 1,
        q: Annotated[str, Field(max_length=100)] | None = None,
        status: list[NewHireStatus] | None = None,
        start_from: PlausibleDate | None = None,
        start_to: PlausibleDate | None = None,
        department: str | None = None,
        workplace_id: str | None = None,
        location: str | None = None,
        manager_id: str | None = None,
        source: str | None = None,
        readiness: str | None = None,
        include_closed: bool = False,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["list_new_hires"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            filters = {
                "q": q,
                "status": status or [],
                "start_from": start_from,
                "start_to": start_to,
                "department": department,
                "workplace_id": workplace_id,
                "location": location,
                "manager_id": manager_id if svc.access.hr else None,
                "source": source,
                "readiness": readiness,
                "include_closed": include_closed,
            }
            stmt = new_hires.query(svc, filters)
            total = await svc.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            view = Rows(rows_from, max(1, min(limit, 100)))
            page = await svc.session.execute(
                stmt.with_only_columns(
                    NewHire.id,
                    NewHire.name_fa,
                    NewHire.position_title,
                    NewHire.start_date,
                    NewHire.status,
                )
                .order_by(NewHire.start_date, NewHire.id)
                .offset(min(rows_from - 1, total))
                .limit(view.most)
            )
            items = [
                {
                    "id": i,
                    "name": name,
                    "role": title,
                    "start_date": start.isoformat(),
                    "status": state,
                }
                for i, name, title, start, state in page
            ]
            view.page("items", len(items), total)
            return {"items": items, "total": total, **view.told()}

        return await _run(tool_deps, principal, "list_new_hires", work)

    @server.tool(
        name="get_new_hire_form",
        description=(
            "What a new hire entered in their own portal, shaped for an HR or insurance form: "
            "name, father's name, role, start date, and the contact, identity, address and bank "
            "fields. Contact, identity, address and bank values come in full only to the Resana "
            "browser overlay acting for a named reader of sensitive records, and every such "
            "read is recorded; any other caller gets them masked and named under withheld. HR "
            "or a named reader only."
        ),
    )
    async def get_new_hire_form(ctx: Context, new_hire_id: str) -> dict[str, Any]:
        principal = await authorize(ctx, tool_deps, scope=CATALOG["get_new_hire_form"][1])

        async def work(svc: Ctx) -> dict[str, Any]:
            hire = await _seen_hire(svc, new_hire_id)
            if not (svc.access.hr or svc.access.sensitive):
                raise Problem(
                    403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"]
                )
            info = await records.personal_info_row(svc, hire.id)
            bank = await svc.session.get(BankAccount, hire.id)
            masked = dict(info.masked or {}) if info else {}
            name = str(masked.get("name_on_card") or hire.name_fa).strip()
            first, _, last = name.partition(" ")
            fields: dict[str, Any] = {
                "first_name": first,
                "last_name": last or None,
                "full_name": name,
                "father_name": masked.get("father_name"),
                "role": hire.position_title,
                "start_date": hire.start_date.isoformat(),
                "mobile": hire.mobile_masked,
                "email": "•••" if hire.email_cipher else None,
                "national_id": masked.get("national_id"),
                "birth_date": masked.get("birth_date"),
                "address": masked.get("address"),
                "postal_code": masked.get("postal_code"),
                "iban": bank.sheba_masked if bank else None,
            }
            entered = [key for key in PROTECTED if fields.get(key)]
            overlay = svc.settings.legacy_companion and principal.agent == OVERLAY
            full = (principal.agent is None or overlay) and svc.access.sensitive
            if full:
                await limit(
                    svc.counter,
                    f"form-full:{principal.sub}",
                    max_hits=FULL_FORMS_PER_HOUR,
                    window_seconds=3600,
                )
                own = json.loads(svc.dec(info.data_cipher)) if info else {}
                fields.update(
                    mobile=svc.dec(hire.mobile_cipher),
                    email=svc.dec(hire.email_cipher) if hire.email_cipher else None,
                    national_id=own.get("national_id"),
                    birth_date=own.get("birth_date"),
                    address=own.get("address"),
                    postal_code=own.get("postal_code"),
                    iban=svc.dec(bank.sheba_cipher) if bank else None,
                )
                svc.audit("personal_info.view_full", hire.id, via="form", fields=entered)
                if bank is not None:
                    svc.audit("bank_account.reveal", hire.id, reason="filling an official form")
            return {
                "new_hire_id": hire.id,
                "fields": {key: value for key, value in fields.items() if value},
                "withheld": [] if full else entered,
                "submitted": bool(info and info.submitted_at),
            }

        return await _run(tool_deps, principal, "get_new_hire_form", work)
