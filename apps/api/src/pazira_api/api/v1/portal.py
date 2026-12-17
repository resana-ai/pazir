"""The new hire's portal (product doc §6 "منبع: پرتال نیروی جدید"): their own token only, no
organisation header — the person is bound to exactly one onboarding by ``claim``."""

import json
from typing import Annotated

from fastapi import APIRouter, Path, Request, Response, status
from fastapi.responses import JSONResponse

from pazira_api.api.v1._shared import (
    Link,
    PortalNoConsentRead,
    PortalNoConsentWrite,
    PortalRead,
    PortalUnclaimed,
    PortalWrite,
)
from pazira_api.errors import Problem, problem_responses
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import BankAccount
from pazira_api.ratelimit import limit
from pazira_api.schemas.contracts import ChallengeOut, ChangeRequestOut, SignatureOut, SignOut
from pazira_api.schemas.people import (
    AckIn,
    AckOut,
    AnswersIn,
    BankIn,
    ChangeRequestIn,
    CheckInOut,
    ClaimIn,
    ClaimOut,
    ConsentIn,
    DataRequestIn,
    DataRequestOut,
    DeclineIn,
    ExtractionIn,
    FirstWeek,
    LetterOut,
    PortalChallengeIn,
    PortalContract,
    PortalMe,
    PortalOffer,
    PortalSignIn,
    PortalTaskPatch,
    ProfileIn,
    ProfileOut,
    TeamView,
    UploadIn,
    UploadOut,
)
from pazira_api.schemas.records import (
    BankAccountOut,
    DocumentList,
    DocumentOut,
    EquipmentList,
    EquipmentOut,
    TaskOut,
)
from pazira_api.services import contracts, offers, portal, records
from pazira_api.services.context import PortalCtx

router = APIRouter(prefix="/portal", tags=["portal"], route_class=IdempotentRoute)
NO_STORE = {"Cache-Control": "no-store"}


async def _throttle(ctx: PortalCtx) -> None:
    """60 requests a minute for each new hire (product doc §6 "محدودیت نرخ")."""
    await limit(ctx.counter, f"portal:{ctx.actor}", max_hits=60, window_seconds=60)


@router.post(
    "/claim",
    responses=problem_responses(410),
    summary="Link the invite to the signed-in account (same mobile only)",
)
async def portal_claim(body: ClaimIn, ctx: PortalUnclaimed) -> ClaimOut:
    await _throttle(ctx)
    return ClaimOut.model_validate(await portal.claim(ctx, body.code))


@router.post("/consent", summary="Consent to processing (recorded as a grant in Core consent)")
async def portal_consent(body: ConsentIn, ctx: PortalNoConsentWrite) -> PortalMe:
    await _throttle(ctx)
    await portal.give_consent(ctx, body.accepted, body.version)
    return PortalMe.model_validate(await portal.me(ctx))


@router.get("/me", summary="Status and the next step")
async def portal_me(ctx: PortalNoConsentRead, response: Response) -> PortalMe:
    await _throttle(ctx)
    response.headers.update(NO_STORE)
    return PortalMe.model_validate(await portal.me(ctx))


@router.get("/offer", summary="The offer (visible before consent)")
async def portal_get_offer(ctx: PortalNoConsentRead, response: Response) -> PortalOffer:
    await _throttle(ctx)
    response.headers.update(NO_STORE)
    return PortalOffer.model_validate(await portal.offer_view(ctx))


@router.post("/offer/accept", summary="Accept the offer (evidence: time, device, IP)")
async def portal_accept_offer(ctx: PortalNoConsentWrite) -> PortalOffer:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx, for_update=True)
    await offers.accept(ctx, hire)
    return PortalOffer.model_validate(await portal.offer_view(ctx))


@router.post("/offer/decline", summary="Decline the offer (a reason is optional)")
async def portal_decline_offer(body: DeclineIn, ctx: PortalNoConsentWrite) -> PortalOffer:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx, for_update=True)
    await offers.decline(ctx, hire, body.reason)
    return PortalOffer.model_validate(await portal.offer_view(ctx))


@router.get("/contract", summary="The contract to read (RTL, selectable text) and its signers")
async def portal_get_contract(ctx: PortalRead, response: Response) -> PortalContract:
    await _throttle(ctx)
    response.headers.update(NO_STORE)
    return PortalContract.model_validate(await portal.contract_view(ctx))


@router.get("/contract/pdf", summary="A short-lived link to the contract PDF")
async def portal_contract_pdf(ctx: PortalRead) -> Link:
    await _throttle(ctx)
    return Link.model_validate(await portal.contract_pdf(ctx))


@router.post(
    "/contract/challenge",
    summary="Ask for the signing code (after reading to the end; bound to this version)",
)
async def portal_challenge(body: PortalChallengeIn, ctx: PortalWrite) -> ChallengeOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx)
    found = await contracts.employee_challenge(
        ctx, hire, body.contract_id, body.viewed_to_end, body.document_sha256
    )
    return ChallengeOut(
        challenge_id=found.id, expires_at=found.expires_at, destination_masked=hire.mobile_masked
    )


@router.post(
    "/contract/sign",
    responses=problem_responses(410),
    summary="Sign with the code (Persian or Arabic digits are fine)",
)
async def portal_sign(body: PortalSignIn, ctx: PortalWrite) -> SignOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx, for_update=True)
    contract, record, nxt = await contracts.employee_sign(
        ctx, hire, body.contract_id, body.challenge_id, body.code, body.document_sha256
    )
    return SignOut(
        contract_id=contract.id,
        status=contract.status,
        signature=SignatureOut(
            id=record.id,
            method=record.method,
            signed_at=record.signed_at,
            document_sha256=record.document_sha256,
        ),
        next=nxt,
    )


@router.post(
    "/contract/change-request",
    status_code=status.HTTP_201_CREATED,
    summary="Ask for a change, or decline, before signing",
)
async def portal_change_request(body: ChangeRequestIn, ctx: PortalWrite) -> ChangeRequestOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx)
    row = await contracts.change_request(ctx, hire, body.contract_id, body.kind, body.message)
    return ChangeRequestOut(
        id=row.id, kind=row.kind, message=body.message, created_at=row.created_at
    )


@router.post(
    "/contract/separ",
    summary="Hand the same PDF to Separ for an independent review "
    "(only if Separ is active; nothing about it reaches HR)",
)
async def portal_separ(ctx: PortalWrite) -> Link:
    await _throttle(ctx)
    return Link.model_validate(await portal.separ_handoff(ctx))


@router.get("/profile", summary="My personal information and why each field is asked")
async def portal_get_profile(ctx: PortalRead, response: Response) -> ProfileOut:
    await _throttle(ctx)
    response.headers.update(NO_STORE)
    row = await records.personal_info_row(ctx, ctx.new_hire_id)
    fields = json.loads(ctx.dec(row.data_cipher)) if row else {}
    return ProfileOut(
        fields=fields,
        warnings=[],
        purposes=records.FIELD_PURPOSES,
        corrections_requested=row.corrections_requested if row else [],
    )


@router.put("/profile", summary="Save my personal information (national id, postal code checked)")
async def portal_put_profile(body: ProfileIn, ctx: PortalWrite, response: Response) -> ProfileOut:
    await _throttle(ctx)
    response.headers.update(NO_STORE)
    hire = await portal.hire_of(ctx, for_update=True)
    # a possible duplicate is HR's concern; the new hire is not told about other records
    row, _ = await records.save_profile(ctx, hire, body.model_dump(exclude_none=True, mode="json"))
    return ProfileOut(
        fields=json.loads(ctx.dec(row.data_cipher)),
        warnings=[],
        purposes=records.FIELD_PURPOSES,
        corrections_requested=row.corrections_requested,
    )


@router.get("/bank-account", summary="My Sheba (masked)")
async def portal_get_bank(ctx: PortalRead) -> BankAccountOut:
    await _throttle(ctx)
    row = await ctx.session.get(BankAccount, ctx.new_hire_id)
    if row is None:
        return BankAccountOut(submitted=False)
    return BankAccountOut(
        submitted=True,
        sheba_masked=row.sheba_masked,
        bank_code=row.bank_code,
        bank_name=row.bank_name,
        verification=row.verification,
    )


@router.put("/bank-account", summary="Save my Sheba (IR + 24 digits, mod-97 checked)")
async def portal_put_bank(body: BankIn, ctx: PortalWrite) -> BankAccountOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx, for_update=True)
    row = await records.save_bank(ctx, hire, body.sheba, body.holder_name)
    return BankAccountOut(
        submitted=True,
        sheba_masked=row.sheba_masked,
        bank_code=row.bank_code,
        bank_name=row.bank_name,
        verification=row.verification,
    )


@router.get("/documents", summary="The documents I need to provide, why, and their status")
async def portal_list_documents(ctx: PortalRead) -> DocumentList:
    await _throttle(ctx)
    return DocumentList(items=[DocumentOut.model_validate(d) for d in await portal.documents(ctx)])


@router.post(
    "/documents",
    status_code=status.HTTP_201_CREATED,
    responses=problem_responses(413),
    summary="Start a resumable upload (1 MB chunks; JPG, PNG or PDF up to 10 MB)",
)
async def portal_start_upload(body: UploadIn, ctx: PortalWrite) -> UploadOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx)
    upload = await records.start_upload(ctx, hire, body.model_dump())
    return UploadOut(
        upload_id=upload.id,
        chunk_size=upload.chunk_size,
        chunks_total=upload.chunks_total,
        received=[],
        expires_at=upload.expires_at,
        upload_url=f"/v1/portal/uploads/{upload.id}/chunks/{{index}}",
    )


@router.put(
    "/uploads/{upload_id}/chunks/{index}",
    responses=problem_responses(413),
    summary="Send one chunk (resend safely after a dropped connection)",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def portal_put_chunk(
    upload_id: str, index: Annotated[int, Path(ge=0, le=100)], request: Request, ctx: PortalWrite
) -> JSONResponse:
    hire = await portal.hire_of(ctx)
    body = await request.body()
    if len(body) > ctx.settings.upload_chunk_bytes:
        raise Problem(413, "file-too-large", "Chunk too large")
    received = await records.put_chunk(ctx, hire, upload_id, index, body)
    upload = await records.get_upload(ctx, hire, upload_id)
    return JSONResponse(
        {
            "upload_id": upload_id,
            "received": received,
            "complete": len(received) == upload.chunks_total,
        }
    )


@router.post(
    "/uploads/{upload_id}/complete",
    responses=problem_responses(415),
    summary="Assemble, scan and store the file (encrypted)",
)
async def portal_complete_upload(upload_id: str, ctx: PortalWrite) -> DocumentOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx, for_update=True)
    doc = await records.complete_upload(ctx, hire, upload_id)
    view = records.document_view(doc, detail=False)
    view["extraction"] = doc.extraction
    return DocumentOut.model_validate(view)


@router.post(
    "/documents/{document_id}/confirm-extraction",
    summary="Confirm or correct the fields read from my document",
)
async def portal_confirm_extraction(
    document_id: str, body: ExtractionIn, ctx: PortalWrite
) -> DocumentOut:
    await _throttle(ctx)
    hire = await portal.hire_of(ctx)
    doc = await records.confirm_extraction(ctx, hire, document_id, body.fields)
    view = records.document_view(doc, detail=False)
    view["extraction"] = doc.extraction
    return DocumentOut.model_validate(view)


@router.get("/equipment", summary="Items handed over to me")
async def portal_list_equipment(ctx: PortalRead) -> EquipmentList:
    await _throttle(ctx)
    return EquipmentList(
        items=[EquipmentOut.model_validate(i) for i in await portal.equipment(ctx)]
    )


@router.post(
    "/equipment/{item_id}/acknowledge",
    responses=problem_responses(410),
    summary="Confirm receipt (a code for high-value items)",
)
async def portal_acknowledge(item_id: str, body: AckIn, ctx: PortalWrite) -> AckOut:
    await _throttle(ctx)
    return AckOut.model_validate(
        await portal.acknowledge(ctx, item_id, body.challenge_id, body.code)
    )


@router.get("/tasks", summary="My own onboarding tasks")
async def portal_my_tasks(ctx: PortalRead) -> dict[str, list[TaskOut]]:
    await _throttle(ctx)
    return {"items": [TaskOut.model_validate(t) for t in await portal.my_tasks(ctx)]}


@router.patch("/tasks/{task_id}", summary="Mark my task done (or reopen it)")
async def portal_patch_task(task_id: str, body: PortalTaskPatch, ctx: PortalWrite) -> TaskOut:
    await _throttle(ctx)
    return TaskOut.model_validate(await portal.update_my_task(ctx, task_id, body.status))


@router.get("/first-week", summary="My first week: times, places and people")
async def portal_first_week(ctx: PortalRead) -> FirstWeek:
    await _throttle(ctx)
    return FirstWeek.model_validate(await portal.first_week(ctx))


@router.get("/team", summary="My manager, buddy and teammates")
async def portal_team(ctx: PortalRead) -> TeamView:
    await _throttle(ctx)
    return TeamView.model_validate(await portal.team_view(ctx))


@router.get("/check-ins", summary="My check-ins")
async def portal_my_checkins(ctx: PortalRead) -> dict[str, list[CheckInOut]]:
    await _throttle(ctx)
    return {"items": [CheckInOut.model_validate(c) for c in await portal.my_checkins(ctx)]}


@router.post(
    "/check-ins/{checkin_id}",
    summary="Answer a check-in (free text: HR only, unless I share it with my manager)",
)
async def portal_answer_checkin(checkin_id: str, body: AnswersIn, ctx: PortalWrite) -> CheckInOut:
    await _throttle(ctx)
    return CheckInOut.model_validate(
        await portal.answer_checkin(ctx, checkin_id, body.answers, body.share_with_manager)
    )


@router.get("/letters", summary="Letters I received")
async def portal_my_letters(ctx: PortalRead) -> dict[str, list[LetterOut]]:
    await _throttle(ctx)
    return {"items": [LetterOut.model_validate(x) for x in await portal.my_letters(ctx)]}


@router.post("/data-request", summary="Export my data now, or ask for erasure")
async def portal_data_request(body: DataRequestIn, ctx: PortalWrite) -> DataRequestOut:
    await _throttle(ctx)
    return DataRequestOut.model_validate(await portal.data_request(ctx, body.kind))
