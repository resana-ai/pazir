"""``/v1/new-hires`` and ``/v1/drafts`` (product doc §6 "منبع: نیروهای جدید")."""

from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status
from sqlalchemy import func, select

from pazira_api.api.v1 import saved_views
from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    IfMatch,
    NewHiresHuman,
    NewHiresRead,
    NewHiresWrite,
    guarded,
    tag,
)
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem, problem_responses
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import Contract, ImportJob, NewHire, Task
from pazira_api.pagination import Cursor, Limit
from pazira_api.schemas.common import PlausibleDate
from pazira_api.schemas.new_hires import (
    ApplyTemplateIn,
    ApplyTemplateOut,
    BuddyView,
    BulkIn,
    BulkOut,
    BulkResult,
    ConfirmIn,
    DraftsOut,
    HireWarning,
    ImportJobOut,
    InviteIn,
    InviteOut,
    LeftIn,
    NewHireCreate,
    NewHireOut,
    NewHirePage,
    NewHirePatch,
    ReadinessOut,
    TeamIn,
    TeamItem,
    TeamOut,
    Timeline,
    WithdrawIn,
)
from pazira_api.services import lifecycle, new_hires, onboarding, probation, records, start_dates
from pazira_api.services.context import Ctx

router = APIRouter(tags=["new-hires"], route_class=IdempotentRoute)
router.include_router(saved_views.router)
MAX_CSV_BYTES = 2 * 1024 * 1024

START_DATE_DETAIL = {
    "start_date_not_working_day": ("تاریخ شروع روز کاری نیست (تعطیل رسمی، جمعه یا تعطیل سازمان)."),
    "start_date_in_past": "تاریخ شروع گذشته است.",
    "contract_must_be_replaced": (
        "قرارداد امضاشده تاریخ دیگری دارد و باید با نسخه‌ی جدید جایگزین شود."
    ),
}


def out(hire: NewHire, warnings: list[dict[str, str]] | None = None) -> NewHireOut:
    view = NewHireOut.model_validate(hire)
    view.warnings = [
        HireWarning(code=w["code"], detail=START_DATE_DETAIL.get(w["code"])) for w in warnings or []
    ]
    return view


async def _visible(ctx: Ctx, new_hire_id: str, *, for_update: bool = False) -> NewHire:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=for_update)
    lifecycle.ensure_can_see(ctx, hire)
    return hire


@router.get("/new-hires", summary="New hires (a manager sees their own team)")
async def list_new_hires(
    ctx: NewHiresRead,
    limit: Limit = 20,
    cursor: Cursor = None,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    start_from: PlausibleDate | None = None,
    start_to: PlausibleDate | None = None,
    department: str | None = None,
    workplace_id: str | None = None,
    location: str | None = None,
    manager_id: str | None = None,
    source: str | None = None,
    readiness: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_closed: bool = False,
) -> NewHirePage:
    if not ctx.access.hr:
        manager_id = None
    rows, next_cursor, total = await new_hires.list_hires(
        ctx,
        {
            "status": status_ or [],
            "start_from": start_from,
            "start_to": start_to,
            "department": department,
            "workplace_id": workplace_id,
            "manager_id": manager_id,
            "source": source,
            "readiness": readiness,
            "q": q,
            "include_closed": include_closed,
            "location": location,
        },
        limit,
        cursor,
    )
    return NewHirePage(items=[out(h) for h in rows], next_cursor=next_cursor, total=total)


@router.post(
    "/new-hires",
    status_code=status.HTTP_201_CREATED,
    summary="Register a new hire (draft; nothing is sent to anyone)",
)
async def create_new_hire(
    body: NewHireCreate, ctx: NewHiresWrite, response: Response
) -> NewHireOut:
    ctx.require_hr()
    data = body.model_dump()
    template_id = data.pop("onboarding_template_id")
    hire, warnings = await new_hires.create(ctx, data, template_id=template_id)
    response.headers["Location"] = f"/v1/new-hires/{hire.id}"
    tag(response, hire.version)
    return out(hire, warnings)


@router.post(
    "/new-hires/import",
    status_code=status.HTTP_201_CREATED,
    responses=problem_responses(413),
    summary="Import new hires from CSV (dry run first: a row-by-row report)",
)
async def import_new_hires(
    ctx: NewHiresWrite,
    file: Annotated[UploadFile, File(description="CSV in UTF-8; Persian or English headers")],
    dry_run: Annotated[bool, Form()] = True,
) -> ImportJobOut:
    content = await file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise Problem(413, "file-too-large", "File too large", max_bytes=MAX_CSV_BYTES)
    filename = file.filename or "import.csv"
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DomainError("validation-error", "The file must be UTF-8 CSV", 422) from exc
    if "\x00" in text or "\x00" in filename:  # PostgreSQL text cannot hold it
        raise DomainError("validation-error", "The file must be UTF-8 CSV", 422)
    job = await new_hires.import_csv(ctx, filename, text, dry_run)
    return ImportJobOut.model_validate(job)


@router.get("/new-hires/import/{import_id}", summary="An import's report")
async def get_import(import_id: str, ctx: NewHiresRead) -> ImportJobOut:
    ctx.require_hr()
    job = (await ctx.session.scalars(select(ImportJob).where(ImportJob.id == import_id))).first()
    if job is None:
        raise Problem(404, "not-found", "Not found")
    return ImportJobOut.model_validate(job)


@router.post(
    "/new-hires/bulk",
    summary="Confirm, apply a template, invite or move the start date "
    "of several people, with a result for each",
)
async def bulk_new_hires(body: BulkIn, ctx: NewHiresHuman) -> BulkOut:
    ctx.require_hr()
    if body.action == "apply_template" and not body.onboarding_template_id:
        raise DomainError("validation-error", "Choose a template", 422)
    if body.action == "change_start_date" and body.start_date is None:
        raise DomainError("validation-error", "Choose a start date", 422)
    results = []
    for hire_id in dict.fromkeys(body.new_hire_ids):
        try:
            async with ctx.session.begin_nested():
                hire = await lifecycle.get_hire(ctx, hire_id, for_update=True)
                if body.action == "confirm":
                    await new_hires.confirm_draft(ctx, hire, body.onboarding_template_id)
                elif body.action == "apply_template":
                    await onboarding.apply_template(
                        ctx, hire, str(body.onboarding_template_id), dry_run=False
                    )
                elif body.action == "invite":
                    await new_hires.invite(ctx, hire)
                else:
                    await new_hires.update(ctx, hire, {"start_date": body.start_date})
            results.append(BulkResult(new_hire_id=hire_id, ok=True))
        except (DomainError, Problem) as exc:
            results.append(BulkResult(new_hire_id=hire_id, ok=False, error=exc.slug))
    return BulkOut(results=results)


@router.get("/drafts", summary="Drafts waiting for HR (from Kadr, Niroo, Fori or MCP)")
async def list_drafts(
    ctx: NewHiresRead,
    q: Annotated[str | None, Query(max_length=100)] = None,
    focus: Annotated[str | None, Query(max_length=40)] = None,
    source: Annotated[str | None, Query(max_length=20)] = None,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
) -> DraftsOut:
    rows, count = await new_hires.draft_queue(
        ctx, q=q, source=source, focus=focus, offset=offset, limit=limit
    )
    return DraftsOut(count=count, items=[out(h) for h in rows])


@router.get("/new-hires/{new_hire_id}", summary="A new hire", response_model=NewHireOut | BuddyView)
async def get_new_hire(new_hire_id: str, ctx: NewHiresRead, response: Response) -> Any:
    hire = await _visible(ctx, new_hire_id)
    tag(response, hire.version)
    if not ctx.access.hr and hire.manager_user_id != ctx.actor:
        return BuddyView.model_validate(hire)
    return out(hire)


@router.post(
    "/new-hires/{new_hire_id}/start-date",
    responses=ETAG_ERRORS,
    summary="Review the first week, then confirm with its digest and If-Match",
)
async def reschedule_start(
    new_hire_id: str,
    body: start_dates.StartRequest,
    ctx: NewHiresHuman,
    response: Response,
    if_match: IfMatch = None,
) -> start_dates.StartReview:
    ctx.require_hr()
    hire = await _visible(ctx, new_hire_id, for_update=True)
    if body.preview_sha256:
        guarded(response, if_match, hire.version)
    review = await start_dates.review(ctx, hire, body)
    tag(response, hire.version)
    return review


@router.patch(
    "/new-hires/{new_hire_id}",
    responses=ETAG_ERRORS,
    summary="Change a manager, buddy or draft details. Use /start-date for an active hire.",
)
async def patch_new_hire(
    new_hire_id: str,
    body: NewHirePatch,
    ctx: NewHiresWrite,
    response: Response,
    if_match: IfMatch = None,
) -> NewHireOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    guarded(response, if_match, hire.version)
    warnings = await new_hires.update(ctx, hire, body.model_dump(exclude_unset=True))
    tag(response, hire.version)
    return out(hire, warnings)


@router.delete(
    "/new-hires/{new_hire_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a draft that was never invited",
)
async def delete_new_hire(new_hire_id: str, ctx: NewHiresWrite) -> Response:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    await new_hires.delete_draft(ctx, hire)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/new-hires/{new_hire_id}/invite", summary="Send the portal invite (a person's act)")
async def invite_new_hire(new_hire_id: str, body: InviteIn, ctx: NewHiresHuman) -> InviteOut:
    ctx.require_hr()
    hire = await _visible(ctx, new_hire_id, for_update=True)
    result = await new_hires.invite(ctx, hire, channels=list(body.channels))
    return InviteOut.model_validate(result)


@router.post("/new-hires/{new_hire_id}/withdraw", summary="Withdrawal or no-show, with a reason")
async def withdraw_new_hire(new_hire_id: str, body: WithdrawIn, ctx: NewHiresWrite) -> NewHireOut:
    ctx.require_hr()
    hire = await _visible(ctx, new_hire_id, for_update=True)
    await new_hires.withdraw(ctx, hire, body.reason, body.note)
    return out(hire)


@router.post("/new-hires/{new_hire_id}/confirm", summary="Confirm a draft from another product")
async def confirm_new_hire(new_hire_id: str, body: ConfirmIn, ctx: NewHiresWrite) -> NewHireOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    await new_hires.confirm_draft(ctx, hire, body.onboarding_template_id)
    return out(hire)


@router.post("/new-hires/{new_hire_id}/restore", summary="Undo a withdrawal within 7 days")
async def restore_new_hire(new_hire_id: str, ctx: NewHiresWrite) -> NewHireOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    await new_hires.restore(ctx, hire)
    return out(hire)


@router.post("/new-hires/{new_hire_id}/left", summary="The person left (date and a general reason)")
async def mark_left(new_hire_id: str, body: LeftIn, ctx: NewHiresHuman) -> NewHireOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    await probation.mark_left(ctx, hire, body.left_on, body.reason_category)
    return out(hire)


@router.get(
    "/new-hires/{new_hire_id}/timeline",
    summary="Offer, contract, documents, tasks and check-ins over time",
)
async def get_timeline(new_hire_id: str, ctx: NewHiresRead) -> Timeline:
    hire = await _visible(ctx, new_hire_id)
    if not (ctx.access.hr or hire.manager_user_id == ctx.actor):
        raise Problem(404, "not-found", "Not found")
    return Timeline.model_validate({"items": await new_hires.timeline(ctx, hire)})


@router.get(
    "/new-hires/{new_hire_id}/readiness",
    summary="Day-one readiness and the gaps behind it (no sensitive data)",
)
async def get_readiness(new_hire_id: str, ctx: NewHiresRead) -> ReadinessOut:
    hire = await _visible(ctx, new_hire_id)
    if not (ctx.access.hr or hire.manager_user_id == ctx.actor):
        raise Problem(404, "not-found", "Not found")
    contract = (
        await ctx.session.scalars(
            select(Contract.status)
            .where(Contract.new_hire_id == hire.id)
            .order_by(Contract.created_at.desc())
            .limit(1)
        )
    ).first()
    today = lifecycle.today_of(ctx)
    tasks = (
        await ctx.session.execute(
            select(
                func.count(),
                func.count().filter(Task.status.in_(("done", "skipped"))),
                func.count().filter(
                    Task.status == "pending", Task.due_date < today, Task.active.is_(True)
                ),
            ).where(Task.new_hire_id == hire.id, Task.status != "cancelled")
        )
    ).one()
    return ReadinessOut(
        new_hire_id=hire.id,
        readiness=hire.readiness,
        gaps=hire.readiness_gaps,
        start_date=hire.start_date,
        status=hire.status,
        contract_status=contract,
        documents=await records.readiness_counts(ctx, hire.id),
        tasks={"total": tasks[0], "done": tasks[1], "overdue": tasks[2]},
    )


@router.post(
    "/new-hires/{new_hire_id}/apply-template",
    summary="Apply or swap the onboarding template (preview first)",
)
async def apply_template(
    new_hire_id: str, body: ApplyTemplateIn, ctx: NewHiresWrite
) -> ApplyTemplateOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    preview = await onboarding.apply_template(
        ctx, hire, body.onboarding_template_id, dry_run=body.dry_run
    )
    return ApplyTemplateOut.model_validate(preview)


@router.get(
    "/new-hires/{new_hire_id}/team",
    tags=["onboarding"],
    summary="Teammates introduced on the new hire's team page",
)
async def get_team(new_hire_id: str, ctx: NewHiresRead) -> TeamOut:
    hire = await _visible(ctx, new_hire_id)
    rows = await onboarding.team(ctx, hire.id)
    return TeamOut(items=[TeamItem(user_id=r.user_id, role=r.role, intro=r.intro) for r in rows])


@router.put(
    "/new-hires/{new_hire_id}/team",
    tags=["onboarding"],
    summary="Choose the teammates to introduce (manager or HR)",
)
async def put_team(new_hire_id: str, body: TeamIn, ctx: NewHiresWrite) -> TeamOut:
    hire = await _visible(ctx, new_hire_id, for_update=True)
    rows = await onboarding.replace_team(ctx, hire, [i.model_dump() for i in body.items])
    return TeamOut(items=[TeamItem(user_id=r.user_id, role=r.role, intro=r.intro) for r in rows])
