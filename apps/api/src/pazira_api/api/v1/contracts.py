"""Contracts and signing (product doc §6 "منبع: قراردادها و امضا")."""

from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from sqlalchemy import select

from pazira_api import filelinks
from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    ContractsHuman,
    ContractsRead,
    ContractsWrite,
    IfMatch,
    Link,
    guarded,
    optional_guard,
    tag,
)
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem, problem_responses
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import Contract, NewHire
from pazira_api.pagination import Cursor, Limit, paginate
from pazira_api.schemas.contracts import (
    AuditTrail,
    BulkBatchOut,
    BulkConfirmIn,
    BulkPreviewIn,
    ChallengeIn,
    ChallengeOut,
    ChangeRequestList,
    ChangeRequestOut,
    ContractCreate,
    ContractCreated,
    ContractOut,
    ContractPage,
    ContractPatch,
    PendingList,
    PendingSignature,
    RemindOut,
    SendIn,
    SendOut,
    SignatureOut,
    SignIn,
    SignOut,
    ValidationOut,
    VoidIn,
    VoidOut,
)
from pazira_api.services import contracts, lifecycle
from pazira_api.services.context import Ctx

router = APIRouter(tags=["contracts"], route_class=IdempotentRoute)


async def out(ctx: Ctx, contract: Contract, *, full: bool = True) -> ContractOut:
    data = contracts.summary(ctx, contract, full=full)
    records = await contracts.signatures(ctx, contract.id)
    data["signers"] = [
        {
            "role": "employee",
            "status": "signed" if any(r.signer_role == "employee" for r in records) else "pending",
        },
        {
            "role": "employer",
            "status": "signed" if any(r.signer_role == "employer" for r in records) else "waiting",
        },
    ]
    if full:
        data["can_countersign"] = await contracts.can_countersign(
            ctx, contract, already_signed=any(r.signer_role == "employer" for r in records)
        )
    return ContractOut.model_validate(data)


async def _readable(ctx: Ctx, contract_id: str, *, for_update: bool = False) -> Contract:
    contract = await contracts.get_contract(ctx, contract_id, for_update=for_update)
    await contracts.require_reader(ctx, contract)
    return contract


@router.get("/contracts", summary="Contracts (filters: status, kind, signing_overdue, version)")
async def list_contracts(
    ctx: ContractsRead,
    limit: Limit = 20,
    cursor: Cursor = None,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    kind: str | None = None,
    signing_overdue: bool = False,
    template_version_id: str | None = None,
    new_hire_id: str | None = None,
) -> ContractPage:
    ctx.require_hr()
    stmt = contracts.list_query(
        ctx,
        {
            "status": status_,
            "kind": kind,
            "signing_overdue": signing_overdue,
            "template_version_id": template_version_id,
            "new_hire_id": new_hire_id,
        },
    )
    rows, next_cursor = await paginate(
        ctx.session,
        stmt,
        created_at=Contract.created_at,
        id_=Contract.id,
        limit=limit,
        cursor=cursor,
    )
    return ContractPage(
        items=[await out(ctx, c, full=False) for c in rows], next_cursor=next_cursor
    )


@router.post(
    "/new-hires/{new_hire_id}/contracts",
    status_code=status.HTTP_201_CREATED,
    summary="A contract from an approved version, prefilled and validated",
)
async def create_contract(
    new_hire_id: str, body: ContractCreate, ctx: ContractsWrite, response: Response
) -> ContractCreated:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    contract, state = await contracts.create(ctx, hire, body.model_dump())
    tag(response, contract.version)
    return ContractCreated(
        contract=await out(ctx, contract), validation=ValidationOut.model_validate(state)
    )


@router.get("/contracts/{contract_id}", summary="A contract, its text and signers")
async def get_contract(contract_id: str, ctx: ContractsRead, response: Response) -> ContractOut:
    contract = await _readable(ctx, contract_id)
    tag(response, contract.version)
    return await out(ctx, contract)


@router.patch(
    "/contracts/{contract_id}",
    responses=ETAG_ERRORS,
    summary="Change variables of a draft (an approved contract returns to draft)",
)
async def patch_contract(
    contract_id: str,
    body: ContractPatch,
    ctx: ContractsWrite,
    response: Response,
    if_match: IfMatch = None,
) -> ContractCreated:
    contract = await _readable(ctx, contract_id, for_update=True)
    guarded(response, if_match, contract.version)
    state = await contracts.update(ctx, contract, body.model_dump(exclude_unset=True))
    tag(response, contract.version)
    return ContractCreated(
        contract=await out(ctx, contract), validation=ValidationOut.model_validate(state)
    )


@router.post(
    "/contracts/{contract_id}/validate",
    summary="Run the rules again (e.g. after a new year's parameters)",
)
async def validate_contract(contract_id: str, ctx: ContractsWrite) -> ValidationOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    return ValidationOut.model_validate(await contracts.revalidate(ctx, contract))


@router.post(
    "/contracts/{contract_id}/approve",
    responses=ETAG_ERRORS,
    summary="HR approves the final text; the PDF is rendered and hashed",
)
async def approve_contract(
    contract_id: str, ctx: ContractsHuman, response: Response, if_match: IfMatch = None
) -> ContractOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    optional_guard(if_match, contract.version)
    await contracts.approve(ctx, contract)
    tag(response, contract.version)
    return await out(ctx, contract)


@router.post(
    "/contracts/{contract_id}/send",
    responses=ETAG_ERRORS,
    summary="Send for signature with a portal invite (same as the MCP tool)",
)
async def send_contract(
    contract_id: str,
    body: SendIn,
    ctx: ContractsHuman,
    response: Response,
    if_match: IfMatch = None,
) -> SendOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    optional_guard(if_match, contract.version)
    result = await contracts.send(
        ctx,
        contract,
        channels=list(body.channels),
        signing_deadline=body.signing_deadline,
        message=body.message,
    )
    hire: NewHire = result["hire"]
    signatory = await contracts.default_signatory(ctx, contract)
    tag(response, contract.version)
    return SendOut(
        id=contract.id,
        status=contract.status,
        new_hire_id=hire.id,
        contract_kind=contract.kind,
        template_version_id=contract.template_version_id,
        legal_parameter_set_id=contract.legal_parameter_set_id,
        document_sha256=contract.sha256,
        term={"start": contract.term_start, "end": contract.term_end},
        probation_end_date=contract.probation_end_date,
        signing_deadline=contract.signing_deadline,
        signers=[
            {"role": "employee", "status": "pending", "mobile_masked": hire.mobile_masked},
            {
                "role": "employer",
                "status": "waiting",
                "user_id": signatory.user_id if signatory else None,
            },
        ],
        portal_invite=result["portal_invite"],
    )


@router.post(
    "/contracts/{contract_id}/countersign/challenge",
    summary="Ask for the signatory's code (bound to this version)",
)
async def countersign_challenge(
    contract_id: str, body: ChallengeIn, ctx: ContractsHuman
) -> ChallengeOut:
    contract = await contracts.get_contract(ctx, contract_id, for_update=True)
    challenge, masked = await contracts.employer_challenge(
        ctx, contract, body.viewed_to_end, body.document_sha256
    )
    return ChallengeOut(
        challenge_id=challenge.id, expires_at=challenge.expires_at, destination_masked=masked
    )


@router.post(
    "/contracts/{contract_id}/countersign",
    responses=problem_responses(410),
    summary="The authorised signatory signs (a person, with a valid authority)",
)
async def countersign(contract_id: str, body: SignIn, ctx: ContractsHuman) -> SignOut:
    contract = await contracts.get_contract(ctx, contract_id, for_update=True)
    record, nxt = await contracts.countersign(
        ctx, contract, body.challenge_id, body.code, body.document_sha256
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
    "/contracts/{contract_id}/wet-ink",
    responses=problem_responses(413, 415),
    summary="Record a scanned paper signature, confirmed by HR",
)
async def wet_ink(
    contract_id: str,
    ctx: ContractsHuman,
    file: Annotated[UploadFile, File(description="Scan of the signed paper (PDF, JPG or PNG)")],
) -> ContractOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    content = await file.read(ctx.settings.upload_max_bytes + 1)
    await contracts.wet_ink(
        ctx, contract, content, file.content_type or "", file.filename or "scan"
    )
    return await out(ctx, contract)


@router.post(
    "/contracts/{contract_id}/void",
    summary="Void (or replace with a new version that is signed again)",
)
async def void_contract(contract_id: str, body: VoidIn, ctx: ContractsWrite) -> VoidOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    replacement = await contracts.void(ctx, contract, body.reason, body.replace)
    return VoidOut(
        contract=await out(ctx, contract),
        replacement=await out(ctx, replacement) if replacement else None,
    )


@router.get("/contracts/{contract_id}/pdf", summary="A short-lived link to the PDF")
async def contract_pdf(contract_id: str, ctx: ContractsRead) -> Link:
    contract = await _readable(ctx, contract_id)
    if not contract.pdf_file_key:
        raise DomainError("pdf-not-ready", "The contract PDF is still being rendered", 409)
    url, expires = filelinks.issue(
        ctx.settings.secret_bytes,
        str(ctx.settings.public_url),
        tenant_id=ctx.tenant_id,
        key=contract.pdf_file_key,
        content_type="application/pdf",
        filename=f"contract-{contract.id}.pdf",
        issued_to=ctx.actor,
        now=ctx.now,
        seconds=ctx.settings.file_link_seconds,
    )
    ctx.audit("contract.pdf_link", contract.id)
    return Link(url=url, expires_at=expires)


@router.get(
    "/contracts/{contract_id}/certificate",
    summary="A short-lived link to the signature certificate (signing trail page)",
)
async def contract_certificate(contract_id: str, ctx: ContractsRead) -> Link:
    contract = await _readable(ctx, contract_id)
    if not contract.certificate_file_key:
        raise Problem(404, "not-found", "No certificate yet")
    url, expires = filelinks.issue(
        ctx.settings.secret_bytes,
        str(ctx.settings.public_url),
        tenant_id=ctx.tenant_id,
        key=contract.certificate_file_key,
        content_type="application/pdf",
        filename=f"certificate-{contract.id}.pdf",
        issued_to=ctx.actor,
        now=ctx.now,
        seconds=ctx.settings.file_link_seconds,
    )
    return Link(url=url, expires_at=expires)


@router.get("/contracts/{contract_id}/audit-trail", summary="The signing trail (hash-chained)")
async def audit_trail(contract_id: str, ctx: ContractsRead) -> AuditTrail:
    contract = await _readable(ctx, contract_id)
    return AuditTrail.model_validate(await contracts.audit_trail(ctx, contract))


@router.post(
    "/contracts/{contract_id}/remind",
    summary="Remind whoever has not signed (at most once in 24 hours)",
)
async def remind_signer(contract_id: str, ctx: ContractsWrite) -> RemindOut:
    contract = await _readable(ctx, contract_id, for_update=True)
    return RemindOut(reminded=await contracts.remind(ctx, contract))


@router.get(
    "/contracts/{contract_id}/change-requests", summary="The new hire's change requests or decline"
)
async def change_requests(contract_id: str, ctx: ContractsRead) -> ChangeRequestList:
    contract = await _readable(ctx, contract_id)
    rows = await contracts.change_requests(ctx, contract)
    return ChangeRequestList(items=[ChangeRequestOut.model_validate(r) for r in rows])


@router.post(
    "/contracts/bulk-send",
    status_code=status.HTTP_201_CREATED,
    summary="Preview a bulk send: the full list with validation, before confirming",
)
async def bulk_preview(body: BulkPreviewIn, ctx: ContractsWrite) -> BulkBatchOut:
    batch = await contracts.bulk_preview(ctx, body.model_dump())
    return BulkBatchOut.model_validate(batch)


@router.post(
    "/contracts/bulk-send/{batch_id}/confirm",
    summary="Confirm exactly the previewed list once; sending runs in the background",
)
async def bulk_confirm(batch_id: str, body: BulkConfirmIn, ctx: ContractsHuman) -> BulkBatchOut:
    batch = await contracts.get_batch(ctx, batch_id, for_update=True)
    await contracts.bulk_confirm(ctx, batch, body.preview_sha256)
    return BulkBatchOut.model_validate(batch)


@router.get("/contracts/bulk-send/{batch_id}", summary="A bulk send and each contract's result")
async def bulk_status(batch_id: str, ctx: ContractsRead) -> BulkBatchOut:
    return BulkBatchOut.model_validate(await contracts.get_batch(ctx, batch_id))


@router.get("/signatures/pending", summary="Contracts waiting for my signature (signatory)")
async def pending_signatures(
    ctx: ContractsRead,
    q: Annotated[str | None, Query(max_length=100)] = None,
    employee_signed: bool | None = None,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
) -> PendingList:
    rows, count = await contracts.pending_signatures(
        ctx, q=q, employee_signed=employee_signed, offset=offset, limit=limit
    )
    hires = {
        h.id: h
        for h in (
            await ctx.session.scalars(
                select(NewHire).where(NewHire.id.in_([c.new_hire_id for c in rows]))
            )
        ).all()
    }
    return PendingList(
        count=count,
        items=[
            PendingSignature(
                contract_id=c.id,
                new_hire_id=c.new_hire_id,
                new_hire_name=hires[c.new_hire_id].name_fa,
                position_title=hires[c.new_hire_id].position_title,
                contract_kind=c.kind,
                signing_deadline=c.signing_deadline,
                employee_signed=c.status == "employee_signed",
            )
            for c in rows
        ],
    )
