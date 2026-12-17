"""``/v1/offers`` (product doc §6 "منبع: آفرها"). Sending and withdrawing are a person's acts."""

from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile, status

from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    IfMatch,
    NewHiresHuman,
    NewHiresRead,
    NewHiresWrite,
    guarded,
    tag,
)
from pazira_api.errors import problem_responses
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import Offer
from pazira_api.schemas.contracts import (
    OfferCreate,
    OfferEvidence,
    OfferOut,
    OfferPatch,
    OfferSendIn,
    OfferSendOut,
    ReasonIn,
)
from pazira_api.services import lifecycle, offers
from pazira_api.services.context import Ctx

router = APIRouter(tags=["offers"], route_class=IdempotentRoute)


def out(ctx: Ctx, offer: Offer) -> OfferOut:
    return OfferOut(
        id=offer.id,
        new_hire_id=offer.new_hire_id,
        status=offer.status,
        summary=offer.summary,
        compensation=offers.compensation(ctx, offer),
        conditions=offer.conditions,
        has_document=offer.document_file_key is not None,
        expires_at=offer.expires_at,
        sent_at=offer.sent_at,
        responded_at=offer.responded_at,
        decline_reason=offer.decline_reason,
        withdraw_reason=offer.withdraw_reason,
        created_at=offer.created_at,
        version=offer.version,
    )


async def _offer(ctx: Ctx, offer_id: str, *, for_update: bool = False) -> Offer:
    ctx.require_hr()
    return await offers.get_offer(ctx, offer_id, for_update=for_update)


@router.post(
    "/new-hires/{new_hire_id}/offers",
    status_code=status.HTTP_201_CREATED,
    summary="A stand-alone offer (only when it did not come from Kadr)",
)
async def create_offer(
    new_hire_id: str, body: OfferCreate, ctx: NewHiresWrite, response: Response
) -> OfferOut:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    offer = await offers.create(ctx, hire, body.model_dump())
    tag(response, offer.version)
    return out(ctx, offer)


@router.get("/offers/{offer_id}", summary="An offer, exactly as the new hire sees it")
async def get_offer(offer_id: str, ctx: NewHiresRead, response: Response) -> OfferOut:
    offer = await _offer(ctx, offer_id)
    tag(response, offer.version)
    return out(ctx, offer)


@router.patch("/offers/{offer_id}", responses=ETAG_ERRORS, summary="Edit a draft offer")
async def patch_offer(
    offer_id: str,
    body: OfferPatch,
    ctx: NewHiresWrite,
    response: Response,
    if_match: IfMatch = None,
) -> OfferOut:
    offer = await _offer(ctx, offer_id, for_update=True)
    guarded(response, if_match, offer.version)
    await offers.update(ctx, offer, body.model_dump(exclude_unset=True))
    tag(response, offer.version)
    return out(ctx, offer)


@router.put(
    "/offers/{offer_id}/document",
    responses=problem_responses(413, 415),
    summary="Attach the company's own offer PDF",
)
async def put_offer_document(
    offer_id: str,
    ctx: NewHiresWrite,
    file: Annotated[UploadFile, File(description="PDF, at most 5 MB")],
) -> OfferOut:
    offer = await _offer(ctx, offer_id, for_update=True)
    content = await file.read(offers.PDF_MAX_BYTES + 1)
    await offers.attach_document(ctx, offer, content, file.content_type or "")
    return out(ctx, offer)


@router.post("/offers/{offer_id}/send", summary="Send the offer with a portal invite (a person)")
async def send_offer(offer_id: str, body: OfferSendIn, ctx: NewHiresHuman) -> OfferSendOut:
    offer = await _offer(ctx, offer_id, for_update=True)
    result = await offers.send(ctx, offer, channels=list(body.channels))
    return OfferSendOut(
        offer=out(ctx, offer),
        invite_expires_at=result["invite_expires_at"],
        portal_link=result["portal_link"],
    )


@router.post("/offers/{offer_id}/withdraw", summary="Withdraw a sent offer, with a reason")
async def withdraw_offer(offer_id: str, body: ReasonIn, ctx: NewHiresHuman) -> OfferOut:
    offer = await _offer(ctx, offer_id, for_update=True)
    await offers.withdraw(ctx, offer, body.reason)
    return out(ctx, offer)


@router.get(
    "/offers/{offer_id}/evidence", summary="Evidence of acceptance or decline (time, device, IP)"
)
async def offer_evidence(offer_id: str, ctx: NewHiresRead) -> OfferEvidence:
    offer = await _offer(ctx, offer_id)
    ctx.audit("offer.evidence_view", offer.id)
    return OfferEvidence(offer_id=offer.id, status=offer.status, evidence=offer.evidence)
