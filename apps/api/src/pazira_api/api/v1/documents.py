"""Documents, personal information and bank account (product doc §6 "منبع: مدارک و اطلاعات
شخصی"). Viewing and downloading are a person's acts, written to ``audit``."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from pazira_api.api.v1._shared import (
    DocumentsHuman,
    DocumentsRead,
    DocumentsWrite,
    Link,
)
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import NewHire
from pazira_api.schemas.records import (
    BankAccountOut,
    CorrectionIn,
    DocumentList,
    DocumentOut,
    DocumentRequestIn,
    PersonalInfoOut,
    ReasonIn,
    ReviewIn,
)
from pazira_api.services import lifecycle, records
from pazira_api.services.context import Ctx

router = APIRouter(tags=["documents"], route_class=IdempotentRoute)


async def _hire(ctx: Ctx, new_hire_id: str) -> NewHire:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    lifecycle.ensure_can_see(ctx, hire)
    return hire


@router.get(
    "/new-hires/{new_hire_id}/documents",
    summary="Status of the requested documents (never their content)",
)
async def list_documents(new_hire_id: str, ctx: DocumentsRead) -> DocumentList:
    await _hire(ctx, new_hire_id)
    if not (ctx.access.hr or ctx.access.sensitive):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])
    rows = await records.list_documents(ctx, new_hire_id)
    return DocumentList(
        items=[DocumentOut.model_validate(records.document_view(d, detail=False)) for d in rows]
    )


@router.post(
    "/new-hires/{new_hire_id}/documents/request",
    status_code=status.HTTP_201_CREATED,
    summary="Ask again or for an extra document, with a reason",
)
async def request_document(
    new_hire_id: str, body: DocumentRequestIn, ctx: DocumentsWrite
) -> DocumentOut:
    hire = await lifecycle.get_hire(ctx, new_hire_id, for_update=True)
    doc = await records.request_document(ctx, hire, body.model_dump())
    return DocumentOut.model_validate(records.document_view(doc, detail=False))


@router.get(
    "/documents/{document_id}",
    summary="Metadata, suggested extraction and mismatches (named readers)",
)
async def get_document(document_id: str, ctx: DocumentsHuman) -> DocumentOut:
    doc, _ = await records.get_document(ctx, document_id)
    records.require_reader(ctx, doc)
    ctx.audit("document.metadata_view", doc.id)
    return DocumentOut.model_validate(records.document_view(doc, detail=True))


@router.get(
    "/documents/{document_id}/view-url",
    summary="A 60-second watermarked view link (named readers; audited)",
)
async def view_url(document_id: str, ctx: DocumentsHuman) -> Link:
    doc, _ = await records.get_document(ctx, document_id)
    return Link.model_validate(await records.view_link(ctx, doc, reason=None, download=False))


@router.post(
    "/documents/{document_id}/download", summary="A download link, with the reason written to audit"
)
async def download(document_id: str, body: ReasonIn, ctx: DocumentsHuman) -> Link:
    doc, _ = await records.get_document(ctx, document_id)
    return Link.model_validate(await records.view_link(ctx, doc, reason=body.reason, download=True))


@router.post(
    "/documents/{document_id}/review", summary="Accept, or ask for a correction with a reason"
)
async def review(document_id: str, body: ReviewIn, ctx: DocumentsWrite) -> DocumentOut:
    doc, hire = await records.get_document(ctx, document_id, for_update=True)
    await records.review(ctx, doc, hire, body.decision, body.reason)
    return DocumentOut.model_validate(records.document_view(doc, detail=False))


@router.post("/documents/{document_id}/waive", summary="Waive a document, with a reason")
async def waive(document_id: str, body: ReasonIn, ctx: DocumentsWrite) -> DocumentOut:
    doc, hire = await records.get_document(ctx, document_id, for_update=True)
    await records.waive(ctx, doc, hire, body.reason)
    return DocumentOut.model_validate(records.document_view(doc, detail=False))


@router.delete(
    "/documents/{document_id}",
    summary="Delete a wrong file now, with a reason (it is requested again)",
)
async def delete_document(
    document_id: str,
    ctx: DocumentsHuman,
    reason: Annotated[str, Query(min_length=5, max_length=500)],
) -> DocumentOut:
    doc, hire = await records.get_document(ctx, document_id, for_update=True)
    await records.delete_early(ctx, doc, hire, reason)
    return DocumentOut.model_validate(records.document_view(doc, detail=False))


@router.get(
    "/new-hires/{new_hire_id}/personal-info",
    summary="Personal information: masked for HR, complete for named readers",
)
async def personal_info(
    new_hire_id: str, ctx: DocumentsRead, full: bool = False
) -> PersonalInfoOut:
    hire = await _hire(ctx, new_hire_id)
    return PersonalInfoOut.model_validate(await records.personal_info_view(ctx, hire, full=full))


@router.get(
    "/new-hires/{new_hire_id}/bank-account",
    summary="Sheba masked; complete only for a named reader, with a reason",
)
async def bank_account(
    new_hire_id: str, ctx: DocumentsRead, reveal_reason: str | None = None
) -> BankAccountOut:
    hire = await _hire(ctx, new_hire_id)
    return BankAccountOut.model_validate(
        await records.bank_view(ctx, hire, reveal_reason=reveal_reason)
    )


@router.post(
    "/new-hires/{new_hire_id}/personal-info/request-correction",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    response_description="The new hire is asked (no body)",
    summary="Ask the new hire to correct some fields",
)
async def request_correction(new_hire_id: str, body: CorrectionIn, ctx: DocumentsWrite) -> Response:
    hire = await lifecycle.get_hire(ctx, new_hire_id)
    await records.request_correction(ctx, hire, body.fields, body.message)
    return Response(status_code=status.HTTP_202_ACCEPTED)
