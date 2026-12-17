"""Reports and exports (product doc §6 "منبع: گزارش و خروجی")."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from pazira_api.api.v1._shared import NewHiresRead, ReportsRead
from pazira_api.idempotency import IdempotentRoute
from pazira_api.schemas.common import PlausibleDate
from pazira_api.schemas.people import ExportIn, ExportOut, Report
from pazira_api.services import exports, lifecycle, reports

router = APIRouter(tags=["reports"], route_class=IdempotentRoute)


@router.get(
    "/reports/{name}",
    summary="overview, readiness, tasks, probation (a manager: own team); contracts, "
    "documents, check-ins (HR)",
)
async def get_report(
    name: str,
    ctx: ReportsRead,
    from_: Annotated[PlausibleDate | None, Query(alias="from")] = None,
    to: PlausibleDate | None = None,
    department: str | None = None,
    workplace_id: str | None = None,
) -> Report:
    data = await reports.build(
        ctx, name, {"from": from_, "to": to, "department": department, "workplace_id": workplace_id}
    )
    return Report.model_validate(data)


@router.get(
    "/new-hires/{new_hire_id}/export",
    summary="The personnel file as ZIP (the sensitive part: named readers, with a reason)",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "ZIP"}},
)
async def export_new_hire(
    new_hire_id: str,
    ctx: NewHiresRead,
    include_sensitive: bool = False,
    reason: Annotated[str | None, Query(max_length=500)] = None,
) -> Response:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    content = await exports.export_one(
        ctx, hire, include_sensitive=include_sensitive, reason=reason
    )
    return Response(
        content,
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="personnel-file-{hire.id}.zip"',
        },
    )


@router.post(
    "/exports",
    status_code=status.HTTP_202_ACCEPTED,
    summary="An asynchronous export (bulk personnel files or a report)",
)
async def create_export(body: ExportIn, ctx: ReportsRead) -> ExportOut:
    job = await exports.create_job(ctx, body.model_dump())
    return ExportOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        include_sensitive=job.include_sensitive,
        created_at=job.created_at,
    )


@router.get("/exports/{export_id}", summary="Export status and a 15-minute link (its creator)")
async def get_export(export_id: str, ctx: ReportsRead) -> ExportOut:
    job, link = await exports.get_job(ctx, export_id)
    return ExportOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        include_sensitive=job.include_sensitive,
        expires_at=job.expires_at,
        error=job.error,
        created_at=job.created_at,
        download=link,
    )
