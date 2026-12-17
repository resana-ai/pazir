"""Contract templates, versions and legal review; letter templates; legal parameters
(product doc §6 "منبع: قالب‌های قرارداد و نامه")."""

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from pazira_api.api.v1._shared import (
    ETAG_ERRORS,
    IfMatch,
    TemplatesRead,
    TemplatesWrite,
    guarded,
    optional_guard,
    tag,
)
from pazira_api.errors import Problem
from pazira_api.idempotency import IdempotentRoute
from pazira_api.models import ContractTemplate, LetterTemplate, TemplateVersion
from pazira_api.schemas.contracts import (
    ApproveIn,
    CommentIn,
    CommentList,
    CommentOut,
    DiffOut,
    LegalParameters,
    LegalParametersOut,
    LetterTemplateCreate,
    LetterTemplateList,
    LetterTemplateOut,
    LetterTemplatePatch,
    ReasonIn,
    RebaseOut,
    TemplateCreate,
    TemplateList,
    TemplateOut,
    TemplatePatch,
    VersionOut,
    VersionPatch,
    VersionSummary,
)
from pazira_api.services import templates as tpl
from pazira_api.services.context import Ctx

router = APIRouter(tags=["templates"], route_class=IdempotentRoute)


def _version_out(ctx: Ctx, version: TemplateVersion) -> VersionOut:
    return VersionOut.model_validate(version).model_copy(update=tpl.review_progress(ctx, version))


def _readable(ctx: Ctx) -> None:
    if not (ctx.access.hr or ctx.access.legal):
        raise Problem(
            403,
            "forbidden",
            "Not allowed",
            required_relation=["pazira_people_ops", "pazira_legal_reviewer"],
        )


async def template_out(ctx: Ctx, template: ContractTemplate) -> TemplateOut:
    versions = await tpl.versions_of(ctx, template.id)
    return TemplateOut(
        id=template.id,
        kind=template.kind,
        name=template.name,
        description=template.description,
        language=template.language,
        base=template.tenant_id is None,
        base_template_id=template.base_template_id,
        applies_to=template.applies_to,
        versions=[VersionSummary.model_validate(v) for v in versions],
        version=template.version,
    )


@router.get("/contract-templates", summary="The organisation's templates and Resana's base ones")
async def list_templates(ctx: TemplatesRead) -> TemplateList:
    _readable(ctx)
    return TemplateList(items=[await template_out(ctx, t) for t in await tpl.list_templates(ctx)])


@router.get("/base-templates", summary="Base contract templates and versions for review before use")
async def list_base_templates(ctx: TemplatesRead) -> TemplateList:
    _readable(ctx)
    rows = await tpl.list_templates(ctx, base=True)
    return TemplateList(items=[await template_out(ctx, t) for t in rows])


@router.post(
    "/contract-templates",
    status_code=status.HTTP_201_CREATED,
    summary="The organisation's own copy of a base template (a draft version)",
)
async def create_template(body: TemplateCreate, ctx: TemplatesWrite) -> TemplateOut:
    template, _ = await tpl.create_from_base(ctx, body.base_template_id, body.name, body.applies_to)
    return await template_out(ctx, template)


@router.get("/contract-templates/{template_id}", summary="A template and its versions")
async def get_template(template_id: str, ctx: TemplatesRead, response: Response) -> TemplateOut:
    _readable(ctx)
    template = await tpl.get_template(ctx, template_id)
    tag(response, template.version)
    return await template_out(ctx, template)


@router.patch(
    "/contract-templates/{template_id}",
    responses=ETAG_ERRORS,
    summary="Rename, describe or change where the template applies",
)
async def patch_template(
    template_id: str,
    body: TemplatePatch,
    ctx: TemplatesWrite,
    response: Response,
    if_match: IfMatch = None,
) -> TemplateOut:
    template = (
        await ctx.session.scalars(
            select(ContractTemplate).where(ContractTemplate.id == template_id).with_for_update()
        )
    ).first()
    if template is None:
        raise Problem(404, "not-found", "Not found")
    guarded(response, if_match, template.version)
    await tpl.update_template(ctx, template, body.model_dump(exclude_unset=True))
    tag(response, template.version)
    return await template_out(ctx, template)


@router.post(
    "/contract-templates/{template_id}/versions",
    status_code=status.HTTP_201_CREATED,
    summary="A new draft version from the latest one",
)
async def create_version(template_id: str, ctx: TemplatesWrite) -> VersionOut:
    template = await tpl.get_template(ctx, template_id)
    return VersionOut.model_validate(await tpl.new_version(ctx, template))


@router.post(
    "/contract-templates/{template_id}/rebase",
    summary="A fresh draft on the newest base version, with the diff",
)
async def rebase_template(template_id: str, ctx: TemplatesWrite) -> RebaseOut:
    template = await tpl.get_template(ctx, template_id)
    result = await tpl.rebase(ctx, template)
    return RebaseOut(version=VersionOut.model_validate(result["version"]), diff=result["diff"])


@router.get("/template-versions/{version_id}", summary="Text, variables, rules and guidance")
async def get_version(version_id: str, ctx: TemplatesRead, response: Response) -> VersionOut:
    _readable(ctx)
    version = await tpl.get_version(ctx, version_id)
    tag(response, version.version)
    return _version_out(ctx, version)


@router.patch(
    "/template-versions/{version_id}",
    responses=ETAG_ERRORS,
    summary="Edit a draft version (locked base clauses cannot change)",
)
async def patch_version(
    version_id: str,
    body: VersionPatch,
    ctx: TemplatesWrite,
    response: Response,
    if_match: IfMatch = None,
) -> VersionOut:
    version = await tpl.get_version(ctx, version_id, for_update=True)
    guarded(response, if_match, version.version)
    await tpl.update_version(ctx, version, body.model_dump(exclude_unset=True))
    tag(response, version.version)
    return _version_out(ctx, version)


async def _locked(ctx: Ctx, version_id: str) -> TemplateVersion:
    return await tpl.get_version(ctx, version_id, for_update=True)


@router.post(
    "/template-versions/{version_id}/submit-review",
    summary="Send for legal review",
    responses=ETAG_ERRORS,
)
async def submit_review(
    version_id: str, ctx: TemplatesWrite, response: Response, if_match: IfMatch = None
) -> VersionOut:
    version = await _locked(ctx, version_id)
    optional_guard(if_match, version.version)
    await tpl.submit_review(ctx, version)
    tag(response, version.version)
    return _version_out(ctx, version)


@router.post(
    "/template-versions/{version_id}/approve",
    summary="Legal approval (never by the author of the version)",
    description=(
        "Two-person reviews require one exact If-Match ETag. The first decision leaves the "
        "version in_review. Read the latest version before making the second decision."
    ),
    responses=ETAG_ERRORS,
)
async def approve_version(
    version_id: str,
    body: ApproveIn,
    ctx: TemplatesWrite,
    response: Response,
    if_match: IfMatch = None,
) -> VersionOut:
    version = await _locked(ctx, version_id)
    await tpl.approve(ctx, version, body.notes, if_match=if_match)
    tag(response, version.version)
    return _version_out(ctx, version)


@router.post(
    "/template-versions/{version_id}/request-changes",
    summary="Send the version back with a comment",
    description=(
        "A two-person review requires the exact current If-Match ETag. "
        "Returning the draft clears earlier votes."
    ),
    responses=ETAG_ERRORS,
)
async def request_changes(
    version_id: str,
    body: ReasonIn,
    ctx: TemplatesWrite,
    response: Response,
    if_match: IfMatch = None,
) -> VersionOut:
    version = await _locked(ctx, version_id)
    await tpl.request_changes(ctx, version, body.reason, if_match=if_match)
    tag(response, version.version)
    return _version_out(ctx, version)


@router.post(
    "/template-versions/{version_id}/retire",
    summary="No new contracts from this version; existing ones stay valid",
)
async def retire_version(version_id: str, ctx: TemplatesWrite) -> VersionOut:
    version = await _locked(ctx, version_id)
    await tpl.retire(ctx, version)
    return _version_out(ctx, version)


@router.get("/template-versions/{version_id}/comments", summary="Clause-by-clause comments")
async def list_comments(version_id: str, ctx: TemplatesRead) -> CommentList:
    version = await tpl.get_version(ctx, version_id)
    rows = await tpl.comments(ctx, version)
    return CommentList(items=[CommentOut.model_validate(r) for r in rows])


@router.post(
    "/template-versions/{version_id}/comments",
    status_code=status.HTTP_201_CREATED,
    summary="Comment on the version or one clause",
)
async def add_comment(version_id: str, body: CommentIn, ctx: TemplatesWrite) -> CommentOut:
    version = await tpl.get_version(ctx, version_id)
    row = await tpl.add_comment(ctx, version, body.body, body.clause_id)
    return CommentOut.model_validate(row)


@router.get(
    "/template-versions/{version_id}/diff",
    summary="Clause-by-clause diff with another version (default: base or previous)",
)
async def diff_version(version_id: str, ctx: TemplatesRead, against: str | None = None) -> DiffOut:
    _readable(ctx)
    version = await tpl.get_version(ctx, version_id)
    return DiffOut.model_validate(await tpl.diff(ctx, version, against))


@router.post(
    "/template-versions/{version_id}/preview",
    summary="A sample PDF with made-up data and a «نمونه» watermark",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "PDF"}},
)
async def preview_version(version_id: str, ctx: TemplatesWrite) -> Response:
    version = await tpl.get_version(ctx, version_id)
    content = await tpl.preview_pdf(ctx, version)
    return Response(
        content,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'inline; filename="sample-{version.id}.pdf"',
        },
    )


@router.get(
    "/legal-parameters",
    summary="This year's and next year's legal parameters (read only, from Core)",
)
async def legal_parameters(ctx: TemplatesRead) -> LegalParametersOut:
    _readable(ctx)
    found = await tpl.legal_parameters(ctx)
    return LegalParametersOut(
        current=LegalParameters.model_validate(found["current"]) if found["current"] else None,
        next=LegalParameters.model_validate(found["next"]) if found["next"] else None,
    )


def letter_out(row: LetterTemplate) -> LetterTemplateOut:
    view = LetterTemplateOut.model_validate(row)
    view.base = row.tenant_id is None
    return view


@router.get("/letter-templates", summary="Letter templates (organisation and Resana base)")
async def list_letter_templates(ctx: TemplatesRead) -> LetterTemplateList:
    _readable(ctx)
    return LetterTemplateList(items=[letter_out(r) for r in await tpl.letter_templates(ctx)])


@router.post(
    "/letter-templates",
    status_code=status.HTTP_201_CREATED,
    summary="The organisation's own letter (a draft that goes through review)",
)
async def create_letter_template(
    body: LetterTemplateCreate, ctx: TemplatesWrite
) -> LetterTemplateOut:
    return letter_out(await tpl.create_letter_template(ctx, body.model_dump()))


@router.patch(
    "/letter-templates/{letter_template_id}",
    responses=ETAG_ERRORS,
    summary="Edit a draft, submit it, approve it (legal) or send it back",
)
async def patch_letter_template(
    letter_template_id: str,
    body: LetterTemplatePatch,
    ctx: TemplatesWrite,
    response: Response,
    if_match: IfMatch = None,
) -> LetterTemplateOut:
    row = (
        await ctx.session.scalars(
            select(LetterTemplate).where(LetterTemplate.id == letter_template_id).with_for_update()
        )
    ).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    guarded(response, if_match, row.version)
    await tpl.update_letter_template(ctx, row, body.model_dump(exclude_unset=True))
    tag(response, row.version)
    return letter_out(row)
