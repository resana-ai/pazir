"""Check-ins and probation (product doc §6 "منبع: چک‌این و دوره‌ی آزمایشی")."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select

from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    CheckinsRead,
    CheckinsWrite,
    IfMatch,
    ProbationHuman,
    ProbationRead,
    ProbationWrite,
    guarded,
    tag,
)
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import CheckIn, CheckInTemplate, ProbationReview
from pazira_api.pagination import Cursor, Limit, paginate
from pazira_api.schemas.people import (
    AnswersIn,
    CheckInOut,
    CheckInPage,
    CheckInTemplateIn,
    CheckInTemplateOut,
    CheckInTemplates,
    DecisionIn,
    DecisionOut,
    EvaluatorsIn,
    FollowUpIn,
    LetterOut,
    ProbationDetail,
    ProbationForm,
    ProbationPage,
    ProbationSummary,
)
from pazira_api.schemas.records import TaskOut
from pazira_api.services import checkins, lifecycle, onboarding, probation
from pazira_api.services.context import Ctx

router = APIRouter(route_class=IdempotentRoute)


def template_out(row: CheckInTemplate) -> CheckInTemplateOut:
    view = CheckInTemplateOut.model_validate(row)
    view.default = row.tenant_id is None
    return view


async def checkin_views(ctx: Ctx, rows: list[CheckIn]) -> list[CheckInOut]:
    hires = {h_id: await lifecycle.get_hire(ctx, h_id) for h_id in {r.new_hire_id for r in rows}}
    return [CheckInOut.model_validate(checkins.view(ctx, r, hires[r.new_hire_id])) for r in rows]


@router.get(
    "/new-hires/{new_hire_id}/check-ins",
    tags=["check-ins"],
    summary="Check-ins of a new hire (free text: HR, or the manager if shared)",
)
async def list_for_hire(new_hire_id: str, ctx: CheckinsRead) -> CheckInPage:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    rows = await checkins.for_hire(ctx, hire)
    return CheckInPage(items=await checkin_views(ctx, rows))


@router.get("/check-ins", tags=["check-ins"], summary="The organisation's check-ins")
async def list_checkins(
    ctx: CheckinsRead,
    limit: Limit = 20,
    cursor: Cursor = None,
    due: bool = False,
    overdue: bool = False,
    answered: bool = False,
    milestone: str | None = None,
) -> CheckInPage:
    stmt = checkins.org_query(
        ctx, {"due": due, "overdue": overdue, "answered": answered, "milestone": milestone}
    )
    rows, next_cursor = await paginate(
        ctx.session, stmt, created_at=CheckIn.created_at, id_=CheckIn.id, limit=limit, cursor=cursor
    )
    return CheckInPage(items=await checkin_views(ctx, list(rows)), next_cursor=next_cursor)


@router.post(
    "/check-ins/{checkin_id}/responses", tags=["check-ins"], summary="The manager's own answers"
)
async def manager_response(checkin_id: str, body: AnswersIn, ctx: CheckinsWrite) -> CheckInOut:
    row, hire = await checkins.get(ctx, checkin_id, for_update=True)
    if row.respondent != "manager":
        raise Problem(404, "not-found", "Not found")
    await checkins.answer(ctx, row, body.answers, None)
    return CheckInOut.model_validate(checkins.view(ctx, row, hire))


@router.post(
    "/check-ins/{checkin_id}/follow-up",
    tags=["check-ins"],
    status_code=status.HTTP_201_CREATED,
    summary="A follow-up task from an answer",
)
async def follow_up(checkin_id: str, body: FollowUpIn, ctx: CheckinsWrite) -> TaskOut:
    row, hire = await checkins.get(ctx, checkin_id)
    task = await checkins.follow_up(ctx, row, hire, body.model_dump())
    return TaskOut.model_validate(task)


@router.post(
    "/check-ins/{checkin_id}/remind",
    tags=["check-ins"],
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    response_description="The reminders are on their way (no body)",
    summary="Remind the respondents",
)
async def remind_checkin(checkin_id: str, ctx: CheckinsWrite) -> Response:
    row, hire = await checkins.get(ctx, checkin_id)
    await checkins.manual_remind(ctx, row, hire)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get(
    "/check-in-templates/{milestone}",
    tags=["check-ins"],
    summary="The questions of a milestone (d30, d60 or d90)",
)
async def get_templates(milestone: str, ctx: CheckinsRead) -> CheckInTemplates:
    ctx.require_hr()
    found = await checkins.templates_for(ctx, milestone)
    return CheckInTemplates(
        milestone=milestone,
        new_hire=template_out(found["new_hire"]),
        manager=template_out(found["manager"]),
    )


@router.put(
    "/check-in-templates/{milestone}",
    tags=["check-ins"],
    summary="New questions (a new version; past answers keep theirs)",
)
async def put_template(
    milestone: str, body: CheckInTemplateIn, ctx: CheckinsWrite
) -> CheckInTemplates:
    await checkins.save_template(
        ctx, milestone, body.audience, [q.model_dump(exclude_none=True) for q in body.questions]
    )
    found = await checkins.templates_for(ctx, milestone)
    return CheckInTemplates(
        milestone=milestone,
        new_hire=template_out(found["new_hire"]),
        manager=template_out(found["manager"]),
    )


# --- probation -----------------------------------------------------------------------------------


@router.get(
    "/probation-reviews",
    tags=["probation"],
    summary="Upcoming and recent reviews (a manager sees their team)",
)
async def list_reviews(
    ctx: ProbationRead,
    limit: Limit = 20,
    cursor: Cursor = None,
    q: Annotated[str | None, Query(max_length=120, pattern=r"^[^\x00]*$")] = None,
    offset: Annotated[
        int | None,
        Query(
            ge=0,
            le=200_000_000,
            description="Order by due date and ID and return the filtered total",
        ),
    ] = None,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    due_within_days: Annotated[int | None, Query(ge=0, le=365)] = None,
) -> ProbationPage:
    stmt = probation.list_query(
        ctx, {"status": status_, "due_within_days": due_within_days, "q": q}
    )
    total = None
    if offset is None:
        rows, next_cursor = await paginate(
            ctx.session,
            stmt,
            created_at=ProbationReview.created_at,
            id_=ProbationReview.id,
            limit=limit,
            cursor=cursor,
        )
    else:
        if cursor:
            raise Problem(422, "validation-error", "Choose either offset or cursor")
        total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
        ordered = stmt.order_by(ProbationReview.due_date, ProbationReview.id)
        rows = list((await ctx.session.scalars(ordered.offset(offset).limit(limit))).all())
        next_cursor = None
    hires = await onboarding.hires_by_id(ctx, {r.new_hire_id for r in rows})
    items = []
    for row in rows:
        summary = ProbationSummary.model_validate(row)
        if hire := hires.get(row.new_hire_id):
            summary.hire_name = hire.name_fa
        items.append(summary)
    return ProbationPage(items=items, next_cursor=next_cursor, total=total)


@router.get(
    "/probation-reviews/{review_id}",
    tags=["probation"],
    summary="A review with the template's legal guidance for each option",
)
async def get_review(review_id: str, ctx: ProbationRead, response: Response) -> ProbationDetail:
    review, hire = await probation.get_review(ctx, review_id)
    tag(response, review.version)
    return ProbationDetail.model_validate(await probation.detail(ctx, review, hire))


@router.patch(
    "/probation-reviews/{review_id}",
    tags=["probation"],
    responses=ETAG_ERRORS,
    summary="Change the evaluators (HR)",
)
async def patch_review(
    review_id: str,
    body: EvaluatorsIn,
    ctx: ProbationWrite,
    response: Response,
    if_match: IfMatch = None,
) -> ProbationDetail:
    review, hire = await probation.get_review(ctx, review_id, for_update=True)
    guarded(response, if_match, review.version)
    await probation.set_evaluators(ctx, review, body.evaluators)
    tag(response, review.version)
    return ProbationDetail.model_validate(await probation.detail(ctx, review, hire))


@router.put(
    "/probation-reviews/{review_id}/form",
    tags=["probation"],
    responses=ETAG_ERRORS,
    summary="The manager's evaluation (autosaved with If-Match)",
)
async def put_form(
    review_id: str,
    body: ProbationForm,
    ctx: ProbationWrite,
    response: Response,
    if_match: IfMatch = None,
) -> ProbationDetail:
    review, hire = await probation.get_review(ctx, review_id, for_update=True)
    guarded(response, if_match, review.version)
    await probation.save_form(ctx, review, hire, body.model_dump())
    tag(response, review.version)
    return ProbationDetail.model_validate(await probation.detail(ctx, review, hire))


@router.post(
    "/probation-reviews/{review_id}/decision",
    tags=["probation"],
    summary="The decision — only people in decision_roles, never an agent",
)
async def decide(review_id: str, body: DecisionIn, ctx: ProbationHuman) -> DecisionOut:
    review, hire = await probation.get_review(ctx, review_id, for_update=True)
    result = await probation.decide(ctx, review, hire, body.decision, body.extend_until, body.note)
    return DecisionOut.model_validate(result)


@router.post(
    "/probation-reviews/{review_id}/letter",
    tags=["probation"],
    status_code=status.HTTP_201_CREATED,
    summary="Publish a probation letter from the current template to the portal (HR)",
)
async def issue_letter(review_id: str, ctx: ProbationHuman) -> LetterOut:
    review, hire = await probation.get_review(ctx, review_id, for_update=True)
    letter = await probation.issue_letter(ctx, review, hire)
    return LetterOut(
        id=letter.id,
        kind=letter.kind,
        published_at=letter.published_at,
        body_html=ctx.dec(letter.body_cipher),
    )
