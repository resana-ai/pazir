"""The team calendar: a window of days with what happens on each, as JSON or as ``.ics``."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from pazira_api.api.v1._shared import NewHiresRead
from pazira_api.i18n import request_language
from pazira_api.idempotency import IdempotentRoute
from pazira_api.schemas.common import PlausibleDate
from pazira_api.schemas.people import CalendarKind, CalendarOut
from pazira_api.services import team_calendar

router = APIRouter(tags=["calendar"], route_class=IdempotentRoute)

ICS = "text/calendar; charset=utf-8"
From = Annotated[PlausibleDate, Query(alias="from", description="First day, YYYY-MM-DD")]
To = Annotated[PlausibleDate, Query(description="Last day; at most 62 days after the first")]
Kinds = Annotated[
    list[CalendarKind] | None, Query(description="Only these kinds; all of them by default")
]


@router.get(
    "/calendar",
    summary="First days, signing deadlines, check-ins, ends of probation and tasks due, by day "
    "(HR: the organisation; a manager: their team)",
)
async def get_calendar(ctx: NewHiresRead, from_: From, to: To, kinds: Kinds = None) -> CalendarOut:
    return CalendarOut.model_validate(await team_calendar.build(ctx, from_, to, kinds))


@router.get(
    "/calendar.ics",
    summary="The same days as all-day events for a calendar application",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
async def get_calendar_ics(
    request: Request, ctx: NewHiresRead, from_: From, to: To, kinds: Kinds = None
) -> Response:
    data = await team_calendar.build(ctx, from_, to, kinds)
    body = team_calendar.ics(
        data,
        language=request_language(request),
        web_url=str(ctx.settings.web_url),
        now=ctx.now,
    )
    return Response(
        body,
        media_type=ICS,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="pazira-{from_}-{to}.ics"',
        },
    )
