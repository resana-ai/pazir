"""A pin stores filters only. Each opening still uses the current user's scoped query."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from pazira_api.api.v1._shared import NewHiresRead
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.ids import new_id
from pazira_api.models.people import SavedHireView

router = APIRouter(route_class=IdempotentRoute)
SearchText = Annotated[str, Field(max_length=100)]


class HireFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: (
        Literal[
            "draft",
            "invited",
            "offer_accepted",
            "contract_signed",
            "preboarding",
            "onboarding",
            "probation",
        ]
        | None
    ) = None
    readiness: Literal["ready", "at_risk", "blocked"] | None = None
    q: SearchText | None = None
    location: SearchText | None = None
    department: SearchText | None = None
    start_from: date | None = None
    start_to: date | None = None


class Pin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    filters: HireFilters


class PinOut(Pin):
    id: str


@router.get("/saved-hire-views", summary="My private onboarding views in the current organization")
async def list_pins(ctx: NewHiresRead) -> list[PinOut]:
    ctx.human_only()
    rows = await ctx.session.scalars(
        select(SavedHireView)
        .where(
            SavedHireView.tenant_id == ctx.tenant_id,
            SavedHireView.owner_id == ctx.actor,
        )
        .order_by(SavedHireView.id.desc())
    )
    pins = []
    for row in rows:
        pin = Pin.model_validate_json(ctx.dec(row.payload))
        pins.append(PinOut(id=row.id, name=pin.name, filters=pin.filters))
    return pins


@router.post("/saved-hire-views", status_code=201, summary="Pin a private set of filters")
async def pin_view(ctx: NewHiresRead, body: Pin) -> dict[str, str]:
    ctx.human_only()
    row = SavedHireView(
        id=new_id("view"),
        tenant_id=ctx.tenant_id,
        owner_id=ctx.actor,
        payload=ctx.enc(body.model_dump_json()),
    )
    ctx.session.add(row)
    await ctx.session.flush()
    return {"id": row.id}


@router.delete("/saved-hire-views/{view_id}", status_code=204, summary="Remove one of my pins")
async def remove_pin(ctx: NewHiresRead, view_id: str) -> Response:
    ctx.human_only()
    row = await ctx.session.scalar(
        select(SavedHireView)
        .where(
            SavedHireView.id == view_id,
            SavedHireView.tenant_id == ctx.tenant_id,
            SavedHireView.owner_id == ctx.actor,
        )
        .with_for_update()
    )
    if row is None:
        raise Problem(404, "not-found", "View not found")
    await ctx.session.delete(row)
    return Response(status_code=204)
