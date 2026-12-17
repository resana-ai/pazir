"""Onboarding templates, tasks, equipment and the first-week agenda (product doc §6 "منبع:
آنبوردینگ، تسک‌ها و تجهیزات")."""

from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response, status
from sqlalchemy import func, select

from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    IfMatch,
    TasksRead,
    TasksWrite,
    guarded,
    optional_guard,
    tag,
)
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import OnboardingTemplate, Task
from pazira_api.pagination import Cursor, Limit, paginate
from pazira_api.schemas.records import (
    AgendaIn,
    AgendaList,
    AgendaOut,
    AgendaPatch,
    DuplicateIn,
    EquipmentIn,
    EquipmentList,
    EquipmentOut,
    EquipmentPatch,
    FeedOut,
    NewHireBrief,
    OnboardingTemplateIn,
    OnboardingTemplateList,
    OnboardingTemplateOut,
    OnboardingTemplatePatch,
    TaskBulkIn,
    TaskBulkOut,
    TaskCreate,
    TaskOut,
    TaskPage,
    TaskPatch,
)
from pazira_api.services import lifecycle, onboarding
from pazira_api.services.context import Ctx

router = APIRouter(tags=["onboarding"], route_class=IdempotentRoute)
ICS = "text/calendar; charset=utf-8"


# --- onboarding templates ------------------------------------------------------------------------


@router.get("/onboarding-templates", summary="Onboarding templates")
async def list_onboarding_templates(ctx: TasksRead) -> OnboardingTemplateList:
    ctx.require_hr()
    rows = await onboarding.list_templates(ctx)
    return OnboardingTemplateList(items=[OnboardingTemplateOut.model_validate(r) for r in rows])


@router.post(
    "/onboarding-templates",
    status_code=status.HTTP_201_CREATED,
    summary="A template: tasks with owner role, gate, working-day offset, dependencies",
)
async def create_onboarding_template(
    body: OnboardingTemplateIn, ctx: TasksWrite, response: Response
) -> OnboardingTemplateOut:
    row = await onboarding.create_template(ctx, body.model_dump())
    tag(response, row.version)
    return OnboardingTemplateOut.model_validate(row)


@router.get("/onboarding-templates/{template_id}", summary="A template")
async def get_onboarding_template(
    template_id: str, ctx: TasksRead, response: Response
) -> OnboardingTemplateOut:
    ctx.require_hr()
    row = await onboarding.get_template(ctx, template_id)
    tag(response, row.version)
    return OnboardingTemplateOut.model_validate(row)


@router.patch(
    "/onboarding-templates/{template_id}",
    responses=ETAG_ERRORS,
    summary="Edit (applies to future new hires only)",
)
async def patch_onboarding_template(
    template_id: str,
    body: OnboardingTemplatePatch,
    ctx: TasksWrite,
    response: Response,
    if_match: IfMatch = None,
) -> OnboardingTemplateOut:
    row = await onboarding.get_template(ctx, template_id, for_update=True)
    guarded(response, if_match, row.version)
    patch = body.model_dump(exclude_unset=True)
    await onboarding.update_template(ctx, row, patch)
    tag(response, row.version)
    return OnboardingTemplateOut.model_validate(row)


@router.delete(
    "/onboarding-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a template nobody uses",
)
async def delete_onboarding_template(template_id: str, ctx: TasksWrite) -> Response:
    row = await onboarding.get_template(ctx, template_id, for_update=True)
    await onboarding.delete_template(ctx, row)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/onboarding-templates/{template_id}/duplicate",
    status_code=status.HTTP_201_CREATED,
    summary="Duplicate a template",
)
async def duplicate_onboarding_template(
    template_id: str, body: DuplicateIn, ctx: TasksWrite
) -> OnboardingTemplateOut:
    row: OnboardingTemplate = await onboarding.get_template(ctx, template_id)
    copy = await onboarding.duplicate_template(ctx, row, body.name)
    return OnboardingTemplateOut.model_validate(copy)


# --- tasks ---------------------------------------------------------------------------------------


async def task_views(ctx: Ctx, rows: list[Task]) -> list[TaskOut]:
    hires = await onboarding.hires_by_id(ctx, {t.new_hire_id for t in rows})
    views = []
    for task in rows:
        view = TaskOut.model_validate(task)
        hire = hires.get(task.new_hire_id)
        if hire is not None:
            view.new_hire = NewHireBrief(
                id=hire.id,
                name_fa=hire.name_fa,
                position_title=hire.position_title,
                start_date=hire.start_date,
            )
        views.append(view)
    return views


@router.get("/tasks", summary="My tasks, or a new hire's (filters: status incl. overdue, due soon)")
async def list_tasks(
    ctx: TasksRead,
    limit: Limit = 20,
    cursor: Cursor = None,
    include_total: bool = False,
    mine: bool = False,
    assignee: str | None = None,
    new_hire_id: str | None = None,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    due_within_days: Annotated[int | None, Query(ge=0, le=365)] = None,
    owner_role: str | None = None,
) -> TaskPage:
    if assignee and assignee != "me" and not ctx.access.hr:
        raise Problem(403, "forbidden", "Only HR lists another person's tasks")
    stmt = onboarding.task_query(
        ctx,
        {
            "mine": mine,
            "assignee": assignee,
            "new_hire_id": new_hire_id,
            "status": status_ or [],
            "due_within_days": due_within_days,
            "owner_role": owner_role,
        },
    )
    rows, next_cursor = await paginate(
        ctx.session, stmt, created_at=Task.created_at, id_=Task.id, limit=limit, cursor=cursor
    )
    total = None
    if include_total:
        total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
    return TaskPage(items=await task_views(ctx, list(rows)), next_cursor=next_cursor, total=total)


@router.post(
    "/tasks/feed", summary="A private ICS feed URL of my due dates (a new one revokes the old)"
)
async def create_feed(ctx: TasksRead) -> FeedOut:
    return FeedOut(url=await onboarding.create_feed(ctx))


@router.delete("/tasks/feed", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke my ICS feed")
async def revoke_feed(ctx: TasksRead) -> Response:
    await onboarding.revoke_feed(ctx)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/tasks/feed.ics",
    summary="The ICS feed itself (the token in the URL is the key)",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
    openapi_extra={"security": []},
)
async def feed(
    request: Request, token: Annotated[str, Query(min_length=16, max_length=80)]
) -> Response:
    state = request.app.state
    clock = getattr(state, "clock", None)
    from datetime import UTC, datetime

    now = clock() if clock else datetime.now(UTC)
    body = await onboarding.feed_ics(state.sessionmaker, token, str(state.settings.web_url), now)
    return Response(body, media_type=ICS, headers={"Cache-Control": "private, max-age=300"})


@router.post("/tasks/bulk", summary="Complete or reassign several tasks, with a result for each")
async def bulk_tasks(body: TaskBulkIn, ctx: TasksWrite) -> TaskBulkOut:
    if body.action == "assign" and not body.assignee_user_id:
        raise Problem(422, "validation-error", "Choose an assignee")
    results = await onboarding.bulk_tasks(ctx, body.task_ids, body.action, body.assignee_user_id)
    return TaskBulkOut.model_validate({"results": results})


@router.get("/tasks/{task_id}", summary="A task")
async def get_task(task_id: str, ctx: TasksRead, response: Response) -> TaskOut:
    task, _ = await onboarding.get_task(ctx, task_id)
    tag(response, task.version)
    return (await task_views(ctx, [task]))[0]


@router.patch(
    "/tasks/{task_id}",
    responses={412: ETAG_ERRORS[412]},
    summary="Done, reopen, skip (optional tasks; required ones by HR with a reason), "
    "reassign or move the due date",
)
async def patch_task(
    task_id: str,
    body: TaskPatch,
    ctx: TasksWrite,
    response: Response,
    if_match: Annotated[
        str | None,
        Header(alias="If-Match", description="Optional quoted task version to prevent lost edits"),
    ] = None,
) -> TaskOut:
    task, hire = await onboarding.get_task(ctx, task_id, for_update=True)
    optional_guard(if_match, task.version)
    await onboarding.update_task(ctx, task, hire, body.model_dump(exclude_unset=True))
    tag(response, task.version)
    return (await task_views(ctx, [task]))[0]


@router.post(
    "/new-hires/{new_hire_id}/tasks",
    status_code=status.HTTP_201_CREATED,
    summary="An ad-hoc task (HR or the manager)",
)
async def create_task(new_hire_id: str, body: TaskCreate, ctx: TasksWrite) -> TaskOut:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    lifecycle.ensure_can_see(ctx, hire)
    task = await onboarding.create_task(ctx, hire, body.model_dump())
    return (await task_views(ctx, [task]))[0]


# --- equipment -----------------------------------------------------------------------------------


@router.get("/new-hires/{new_hire_id}/equipment", summary="Equipment of a new hire")
async def list_equipment(new_hire_id: str, ctx: TasksRead) -> EquipmentList:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    rows = await onboarding.list_equipment(ctx, hire)
    return EquipmentList(items=[EquipmentOut.model_validate(r) for r in rows])


@router.post(
    "/new-hires/{new_hire_id}/equipment",
    status_code=status.HTTP_201_CREATED,
    summary="Plan an item (laptop, phone, SIM, access card, uniform…)",
)
async def create_equipment(new_hire_id: str, body: EquipmentIn, ctx: TasksWrite) -> EquipmentOut:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    data = body.model_dump(exclude_none=True)
    return EquipmentOut.model_validate(await onboarding.create_equipment(ctx, hire, data))


@router.patch("/equipment/{item_id}", summary="Ready or handed over (the new hire then confirms)")
async def patch_equipment(item_id: str, body: EquipmentPatch, ctx: TasksWrite) -> EquipmentOut:
    item, hire = await onboarding.get_equipment(ctx, item_id)
    await onboarding.update_equipment(ctx, item, hire, body.model_dump(exclude_unset=True))
    return EquipmentOut.model_validate(item)


@router.delete(
    "/equipment/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a planned item"
)
async def delete_equipment(item_id: str, ctx: TasksWrite) -> Response:
    item, hire = await onboarding.get_equipment(ctx, item_id)
    await onboarding.delete_equipment(ctx, item, hire)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- first-week agenda ---------------------------------------------------------------------------


@router.get("/new-hires/{new_hire_id}/agenda", summary="The first-week plan")
async def list_agenda(new_hire_id: str, ctx: TasksRead) -> AgendaList:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    rows = await onboarding.list_agenda(ctx, hire)
    return AgendaList(items=[AgendaOut.model_validate(r) for r in rows])


@router.get(
    "/new-hires/{new_hire_id}/agenda.ics",
    summary="The first-week plan as a calendar",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
async def agenda_ics(new_hire_id: str, ctx: TasksRead) -> Response:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    rows = await onboarding.list_agenda(ctx, hire)
    return Response(
        onboarding.agenda_ics(hire, rows, ctx.now),
        media_type=ICS,
        headers={"Cache-Control": "no-store"},
    )


@router.post(
    "/new-hires/{new_hire_id}/agenda",
    status_code=status.HTTP_201_CREATED,
    summary="Add an item, or the default first day (arrival, team, lunch with the buddy)",
)
async def create_agenda(new_hire_id: str, body: AgendaIn, ctx: TasksWrite) -> AgendaList:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    if body.preset is None and (body.starts_at is None or body.title is None):
        raise Problem(422, "validation-error", "An item needs a start and a title")
    rows = await onboarding.create_agenda(ctx, hire, body.model_dump(exclude_none=True))
    return AgendaList(items=[AgendaOut.model_validate(r) for r in rows])


@router.post(
    "/new-hires/{new_hire_id}/agenda/publish",
    summary="Show the plan in the portal and send the calendar invitations",
)
async def publish_agenda(new_hire_id: str, ctx: TasksWrite) -> AgendaList:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    rows = await onboarding.publish_agenda(ctx, hire)
    return AgendaList(items=[AgendaOut.model_validate(r) for r in rows])


@router.patch("/agenda-items/{item_id}", summary="Change an item (invitations are updated)")
async def patch_agenda_item(item_id: str, body: AgendaPatch, ctx: TasksWrite) -> AgendaOut:
    item, hire = await onboarding.get_agenda_item(ctx, item_id)
    await onboarding.update_agenda_item(ctx, item, hire, body.model_dump(exclude_unset=True))
    return AgendaOut.model_validate(item)


@router.delete(
    "/agenda-items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove an item"
)
async def delete_agenda_item(item_id: str, ctx: TasksWrite) -> Response:
    item, hire = await onboarding.get_agenda_item(ctx, item_id)
    await onboarding.delete_agenda_item(ctx, item, hire)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
