"""Contract templates and versions, legal review, diff and preview; letter templates; legal
parameters (product doc §3 "قالب قرارداد و بازبینی حقوقی").

An approved version never changes: any edit is a new draft version that goes through review again.
The author of a version can never approve it, and only ``pazira_legal_reviewer`` approves;
an organisation without a legal reviewer uses Resana's base versions only.
"""

import re
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, or_, select

from pazira_api.concurrency import check_if_match, etag
from pazira_api.db import one_at_a_time
from pazira_api.domain.lifecycle import DomainError, ensure, not_null
from pazira_api.domain.templates import (
    diff_clauses,
    locked_clause_violations,
    render_html,
    unknown_placeholders,
)
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    ContractTemplate,
    LegalParameterSet,
    LetterTemplate,
    TemplateComment,
    TemplateVersion,
)
from pazira_api.services import lifecycle, notify
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_common.persian import to_persian_digits

KINDS = ("temporary", "permanent", "part_time", "probation")
FIELD_TYPES = {"text", "integer", "money", "date", "months", "days", "enum", "boolean"}
RULE_KINDS = {"max", "min", "min_pro_rata", "date_order", "max_months_between"}
SLUG = re.compile(r"^[a-z][a-z0-9_]{0,59}$")
LETTER_KINDS = (
    "welcome",
    "probation_confirmed",
    "probation_not_confirmed",
    "probation_extended",
    "equipment_receipt",
)
SAMPLE_TEXT = {
    "employer_legal_name": "شرکت نمونه",
    "employee_name": "نام نمونه",
    "father_name": "نام پدر نمونه",
    "national_id": "0000000000",
    "position_title": "عنوان شغلی نمونه",
}


def _visible(model: type[ContractTemplate] | type[TemplateVersion], ctx: Ctx) -> Any:
    return or_(model.tenant_id.is_(None), model.tenant_id == ctx.tenant_id)


async def get_template(ctx: Ctx, template_id: str) -> ContractTemplate:
    row = (
        await ctx.session.scalars(
            select(ContractTemplate).where(
                ContractTemplate.id == template_id, _visible(ContractTemplate, ctx)
            )
        )
    ).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


async def versions_of(ctx: Ctx, template_id: str) -> list[TemplateVersion]:
    return list(
        (
            await ctx.session.scalars(
                select(TemplateVersion)
                .where(TemplateVersion.template_id == template_id)
                .order_by(TemplateVersion.number.desc())
            )
        ).all()
    )


async def list_templates(ctx: Ctx, *, base: bool | None = None) -> list[ContractTemplate]:
    stmt = select(ContractTemplate).where(
        _visible(ContractTemplate, ctx), ContractTemplate.archived.is_(False)
    )
    if base is True:
        stmt = stmt.where(ContractTemplate.tenant_id.is_(None))
    elif base is False:
        stmt = stmt.where(ContractTemplate.tenant_id == ctx.tenant_id)
    return list(
        (
            await ctx.session.scalars(
                stmt.order_by(ContractTemplate.tenant_id.is_(None), ContractTemplate.kind)
            )
        ).all()
    )


async def latest_approved(ctx: Ctx, template_id: str) -> TemplateVersion | None:
    return (
        await ctx.session.scalars(
            select(TemplateVersion)
            .where(TemplateVersion.template_id == template_id, TemplateVersion.status == "approved")
            .order_by(TemplateVersion.number.desc())
            .limit(1)
        )
    ).first()


async def get_version(ctx: Ctx, version_id: str, *, for_update: bool = False) -> TemplateVersion:
    stmt = select(TemplateVersion).where(
        TemplateVersion.id == version_id, _visible(TemplateVersion, ctx)
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


def _require_editor(ctx: Ctx) -> None:
    if not (ctx.access.hr or ctx.access.legal):
        raise Problem(
            403,
            "forbidden",
            "Not allowed",
            required_relation=["pazira_people_ops", "pazira_legal_reviewer"],
        )


def _own(ctx: Ctx, row: ContractTemplate | TemplateVersion) -> None:
    if row.tenant_id != ctx.tenant_id:
        raise DomainError("invalid-transition", "Resana's base templates cannot change here", 409)


async def create_from_base(
    ctx: Ctx, base_template_id: str, name: str | None, applies_to: dict[str, Any] | None
) -> tuple[ContractTemplate, TemplateVersion]:
    """The organisation's own copy: a draft on the latest available base version."""
    _require_editor(ctx)
    base = await get_template(ctx, base_template_id)
    if base.tenant_id is not None:
        raise DomainError("validation-error", "Copy from one of Resana's base templates", 422)
    plan = await ctx.platform.entitlements(ctx.tenant_id)
    cap = plan.limits.get("custom_templates", -1)
    if cap >= 0:
        await one_at_a_time(ctx.session, f"pazira-templates:{ctx.tenant_id}")
        used = await ctx.session.scalar(
            select(func.count())
            .select_from(ContractTemplate)
            .where(
                ContractTemplate.tenant_id == ctx.tenant_id, ContractTemplate.archived.is_(False)
            )
        )
        if int(used or 0) >= cap:
            raise Problem(403, "plan-limit-reached", "Plan limit reached", limit="custom_templates")
    base_version = await latest_approved(ctx, base.id)
    if base_version is None:
        raise DomainError("template-not-approved", "The base template has no approved version", 409)
    template = ContractTemplate(
        id=new_id("tpl"),
        tenant_id=ctx.tenant_id,
        kind=base.kind,
        name=(name or base.name)[:200],
        description=base.description,
        language=base.language,
        base_template_id=base.id,
        applies_to=applies_to or {},
        created_by=ctx.actor,
    )
    ctx.session.add(template)
    version = _copy_version(ctx, template, base_version, number=1)
    version.base_version_id = base_version.id
    await ctx.session.flush()
    ctx.audit("template.create", template.id, base_template_id=base.id)
    return template, version


def _copy_version(
    ctx: Ctx, template: ContractTemplate, source: TemplateVersion, *, number: int
) -> TemplateVersion:
    version = TemplateVersion(
        id=new_id("tv"),
        tenant_id=ctx.tenant_id,
        template_id=template.id,
        number=number,
        status="draft",
        title=source.title,
        clauses=[dict(c) for c in source.clauses],
        variables_schema=[dict(f) for f in source.variables_schema],
        rules=[dict(r) for r in source.rules],
        limits=dict(source.limits),
        guidance=dict(source.guidance),
        base_version_id=source.base_version_id or (source.id if source.tenant_id is None else None),
        author_id=ctx.actor,
    )
    ctx.session.add(version)
    return version


async def update_template(ctx: Ctx, template: ContractTemplate, patch: dict[str, Any]) -> None:
    ctx.require_hr()
    _own(ctx, template)
    not_null(patch, "name")
    if "name" in patch:
        template.name = str(patch["name"]).strip()[:200]
    if "description" in patch:
        template.description = (str(patch["description"] or "").strip()[:2000]) or None
    if "applies_to" in patch:
        template.applies_to = dict(patch["applies_to"] or {})
    if patch.get("archived"):
        template.archived = True
    template.version += 1
    ctx.audit("template.update", template.id)


async def new_version(ctx: Ctx, template: ContractTemplate) -> TemplateVersion:
    """A new draft from the template's latest version (one open draft at a time)."""
    _require_editor(ctx)
    _own(ctx, template)
    await one_at_a_time(ctx.session, f"pazira-template-version:{ctx.tenant_id}:{template.id}")
    versions = await versions_of(ctx, template.id)
    if any(v.status in {"draft", "in_review"} for v in versions):
        raise DomainError("conflict", "Finish the open draft first", 409)
    if not versions:
        raise Problem(404, "not-found", "Not found")
    version = _copy_version(ctx, template, versions[0], number=versions[0].number + 1)
    await ctx.session.flush()
    ctx.audit("template_version.create", version.id, template_id=template.id)
    return version


def _validate_schema(schema: list[dict[str, Any]]) -> None:
    names: set[str] = set()
    for field in schema:
        name = str(field.get("name", ""))
        if not SLUG.match(name) or name in names:
            raise DomainError(
                "validation-error", "Variable names must be unique slugs", 422, field=name
            )
        if field.get("type", "text") not in FIELD_TYPES:
            raise DomainError("validation-error", "Unknown variable type", 422, field=name)
        if field.get("type") == "enum" and not field.get("options"):
            raise DomainError("validation-error", "An enum needs options", 422, field=name)
        names.add(name)


def _validate_rules(rules: list[dict[str, Any]], schema: list[dict[str, Any]]) -> None:
    names = {str(f["name"]) for f in schema}
    for rule in rules:
        if rule.get("kind") not in RULE_KINDS or not SLUG.match(str(rule.get("id", ""))):
            raise DomainError("validation-error", "Unknown rule", 422, rule_id=rule.get("id"))
        args = rule.get("args") or {}
        for key in ("field", "hours_field", "before", "after", "start", "end"):
            if key in args and args[key] not in names:
                raise DomainError(
                    "validation-error",
                    "A rule names an unknown variable",
                    422,
                    rule_id=rule.get("id"),
                )
        if rule.get("severity", "error") not in {"error", "warning"}:
            raise DomainError(
                "validation-error", "Severity is error or warning", 422, rule_id=rule.get("id")
            )


async def _base_clauses(ctx: Ctx, version: TemplateVersion) -> list[dict[str, Any]]:
    if not version.base_version_id:
        return []
    base = await ctx.session.get(TemplateVersion, version.base_version_id)
    return list(base.clauses) if base else []


async def update_version(ctx: Ctx, version: TemplateVersion, patch: dict[str, Any]) -> None:
    _require_editor(ctx)
    _own(ctx, version)
    if version.status != "draft":
        raise DomainError("invalid-transition", "Only a draft version can change", 409)
    not_null(patch, "title", "clauses", "variables_schema", "rules")
    clauses = list(patch.get("clauses", version.clauses))
    schema = list(patch.get("variables_schema", version.variables_schema))
    rules = list(patch.get("rules", version.rules))
    ids = [str(c.get("id", "")) for c in clauses]
    if len(set(ids)) != len(ids) or not all(SLUG.match(i) for i in ids):
        raise DomainError("validation-error", "Clause ids must be unique slugs", 422)
    _validate_schema(schema)
    _validate_rules(rules, schema)
    unknown = unknown_placeholders(clauses, schema)
    if unknown:
        raise DomainError(
            "validation-error", "Clauses use undeclared variables", 422, variables=unknown
        )
    broken = locked_clause_violations(await _base_clauses(ctx, version), clauses)
    if broken:
        raise DomainError(
            "locked-clause-changed", "Locked clauses of the base cannot change", 422, clauses=broken
        )
    version.clauses, version.variables_schema, version.rules = clauses, schema, rules
    if "title" in patch:
        version.title = str(patch["title"]).strip()[:200]
    if "limits" in patch:
        limits = dict(patch["limits"] or {})
        version.limits = {
            "allow_extension": bool(limits.get("allow_extension", False)),
            "max_extension_days": max(0, min(int(limits.get("max_extension_days", 0)), 90)),
        }
    if "guidance" in patch:
        version.guidance = dict(patch["guidance"] or {})
    if patch and ctx.actor != version.author_id:
        # The review count is selected on submission, possibly after this draft was edited.
        editors = set((version.review_state or {}).get("editors", []))
        version.review_state = {"editors": sorted(editors | {ctx.actor})}
    version.snapshot_ok = False
    version.version += 1
    await ctx.session.flush()
    ctx.audit("template_version.update", version.id)


def sample_values(schema: list[dict[str, Any]], today: date) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for field in schema:
        name, kind = str(field["name"]), field.get("type", "text")
        if kind == "money":
            values[name] = 200_000_000
        elif kind in {"integer", "months", "days"}:
            values[name] = field.get("default") or field.get("min") or 1
        elif kind == "date":
            values[name] = (today + timedelta(days=365 if "end" in name else 7)).isoformat()
        elif kind == "enum":
            values[name] = field["options"][0]["value"]
        elif kind == "boolean":
            values[name] = True
        else:
            values[name] = SAMPLE_TEXT.get(name, "نمونه")
    return values


def snapshot(version: TemplateVersion, language: str, today: date) -> str:
    """The text, direction and digits checks run before a version can be reviewed."""
    html = render_html(
        version.title,
        version.clauses,
        version.variables_schema,
        sample_values(version.variables_schema, today),
        language,
    )
    problems = []
    if "{{" in html:
        problems.append("unrendered_placeholder")
    if language == "fa" and 'dir="rtl"' not in html:
        problems.append("direction")
    if language == "fa" and re.search(r'data-var="[a-z_]+">[^<]*[0-9]', html):
        problems.append("latin_digits")
    if problems:
        raise DomainError("validation-error", "The preview snapshot failed", 422, checks=problems)
    return html


def _authored_or_edited(version: TemplateVersion, actor: str) -> bool:
    state = version.review_state or {}
    return version.author_id == actor or (
        state.get("required") == 2
        and (actor == state.get("submitted_by") or actor in state.get("editors", []))
    )


def review_progress(ctx: Ctx, version: TemplateVersion) -> dict[str, Any]:
    """Expose progress without publishing previous reviewers or their notes."""
    state = version.review_state or {}
    required = state.get("required", 1)
    first = state.get("first")
    mine = ctx.actor in (first, version.approved_by)
    return {
        "approvals_required": required,
        "approvals_received": int(bool(first)) + int(bool(version.approved_by)),
        "approved_by_me": mine,
        "can_approve": (
            version.status == "in_review"
            and version.tenant_id == ctx.tenant_id
            and ctx.access.legal
            and "pazira.templates:write" in ctx.principal.scopes
            and not ctx.principal.is_agent
            and not mine
            and (required == 1 or bool(state.get("submitted_by")))
            and not _authored_or_edited(version, ctx.actor)
        ),
    }


def _review_revision(version: TemplateVersion, if_match: str | None) -> None:
    state = version.review_state or {}
    if state.get("required") == 2:
        if if_match is None:
            raise Problem(428, "precondition-required", "Read the template version first")
        # A wildcard, a weak validator or a list of versions cannot attest to a specific draft.
        if if_match.strip() != etag(version.version):
            raise Problem(412, "version-conflict", "Reload this template before reviewing it")
    elif if_match is not None:
        check_if_match(if_match, version.version)


async def submit_review(ctx: Ctx, version: TemplateVersion) -> None:
    _require_editor(ctx)
    _own(ctx, version)
    ensure("template_version", version.status, "in_review")
    template = await get_template(ctx, version.template_id)
    snapshot(version, template.language, lifecycle.today_of(ctx))
    version.status, version.submitted_at, version.snapshot_ok = "in_review", ctx.now, True
    version.version += 1
    editors = (version.review_state or {}).get("editors", [])
    if ctx.settings.template_approvals_required == 2:
        version.review_state = {
            "required": 2,
            "submitted_revision": version.version,
            "submitted_by": ctx.actor,
            "editors": editors,
        }
    else:
        # If the version is returned, it may be resubmitted for two-person review.
        version.review_state = {"editors": editors} if editors else None
    members = await ctx.platform.org_members(ctx.tenant_id)
    for member in members:
        if _authored_or_edited(version, member.user_id):
            continue
        if await ctx.platform.authz_check(
            subject=f"user:{member.user_id}",
            relation="pazira_legal_reviewer",
            object=f"org:{ctx.tenant_id}",
        ):
            await notify.send(
                ctx.platform,
                template="template_review_requested",
                org_id=ctx.tenant_id,
                user_id=member.user_id,
                channels=["in_app", "email"],
                data={
                    "contract_title": template.name,
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/templates/{template.id}"
                    f"/versions/{version.id}",
                },
                key=f"review:{version.id}:{version.version}",
            )
    ctx.audit("template_version.submit_review", version.id)


async def approve(
    ctx: Ctx, version: TemplateVersion, notes: str | None, *, if_match: str | None = None
) -> None:
    ctx.human_only()
    ctx.require_legal()
    _own(ctx, version)
    state = version.review_state or {}
    if _authored_or_edited(version, ctx.actor):
        raise DomainError("self-approval", "An independent legal reviewer is required", 403)
    ensure("template_version", version.status, "approved")
    _review_revision(version, if_match)
    if state.get("required") == 2:
        first = state.get("first")
        if not state.get("submitted_by") or (first and _authored_or_edited(version, first)):
            raise DomainError("review-reset-required", "Return the template for a new review", 409)
        if first == ctx.actor:
            raise DomainError("review-recorded", "Another legal reviewer must approve", 409)
        if version.version != state["submitted_revision"] + int(bool(first)):
            raise DomainError("review-reset-required", "Return the template for a new review", 409)
        if not first:
            version.review_state = {
                **state,
                "first": ctx.actor,
                "at": ctx.now.isoformat(),
                "notes": ctx.enc(notes.strip()[:2000]) if notes and notes.strip() else None,
            }
            version.version += 1
            ctx.audit("template_version.first_approval", version.id)
            return
        if not await ctx.platform.authz_check(
            subject=f"user:{first}",
            relation="pazira_legal_reviewer",
            object=f"org:{ctx.tenant_id}",
        ) or not await ctx.platform.authz_check(
            subject=f"user:{first}", relation="member", object=f"org:{ctx.tenant_id}"
        ):
            raise DomainError("review-reset-required", "Return the template for a new review", 409)
    else:
        version.review_state = None
    version.status, version.approved_at, version.approved_by = "approved", ctx.now, ctx.actor
    version.legal_review = {
        "reviewer_id": ctx.actor,
        "at": ctx.now.isoformat(),
        "notes": (notes or "").strip()[:2000] or None,
    }
    version.valid_from = lifecycle.today_of(ctx)
    version.version += 1
    ctx.audit("template_version.approve", version.id)


async def request_changes(
    ctx: Ctx, version: TemplateVersion, comment: str, *, if_match: str | None = None
) -> TemplateComment:
    ctx.require_legal()
    _own(ctx, version)
    if not comment.strip():
        raise DomainError("reason-required", "A comment is required", 422)
    ensure("template_version", version.status, "draft")
    state = version.review_state or {}
    if state.get("required") == 2:
        ctx.human_only()
    _review_revision(version, if_match)
    if state.get("required") == 2:
        version.review_state = {"editors": state.get("editors", [])}
        version.snapshot_ok = False
        version.submitted_at = None
    version.status = "draft"
    version.version += 1
    row = TemplateComment(
        id=new_id("tcm"),
        tenant_id=ctx.tenant_id,
        version_id=version.id,
        author_id=ctx.actor,
        body=comment.strip()[:4000],
        kind="request_changes",
    )
    ctx.session.add(row)
    await ctx.session.flush()
    ctx.audit("template_version.request_changes", version.id)
    return row


async def retire(ctx: Ctx, version: TemplateVersion) -> None:
    ctx.require_hr()
    _own(ctx, version)
    ensure("template_version", version.status, "retired")
    version.status, version.retired_at = "retired", ctx.now
    version.version += 1
    ctx.audit("template_version.retire", version.id)


async def comments(ctx: Ctx, version: TemplateVersion) -> list[TemplateComment]:
    _require_editor(ctx)
    return list(
        (
            await ctx.session.scalars(
                select(TemplateComment)
                .where(TemplateComment.version_id == version.id)
                .order_by(TemplateComment.created_at)
            )
        ).all()
    )


async def add_comment(
    ctx: Ctx, version: TemplateVersion, body: str, clause_id: str | None
) -> TemplateComment:
    _require_editor(ctx)
    _own(ctx, version)
    if clause_id and clause_id not in {str(c["id"]) for c in version.clauses}:
        raise DomainError("validation-error", "Unknown clause", 422, field="clause_id")
    row = TemplateComment(
        id=new_id("tcm"),
        tenant_id=ctx.tenant_id,
        version_id=version.id,
        clause_id=clause_id,
        author_id=ctx.actor,
        body=body.strip()[:4000],
    )
    ctx.session.add(row)
    await ctx.session.flush()
    return row


async def diff(ctx: Ctx, version: TemplateVersion, other_id: str | None) -> dict[str, Any]:
    """Against another version (default: the base version, else the previous number)."""
    other: TemplateVersion | None = None
    if other_id:
        other = await get_version(ctx, other_id)
    elif version.base_version_id and version.number == 1:
        other = await ctx.session.get(TemplateVersion, version.base_version_id)
    else:
        other = (
            await ctx.session.scalars(
                select(TemplateVersion)
                .where(
                    TemplateVersion.template_id == version.template_id,
                    TemplateVersion.number < version.number,
                )
                .order_by(TemplateVersion.number.desc())
                .limit(1)
            )
        ).first()
    if other is None:
        return {
            "version_id": version.id,
            "against": None,
            "clauses": diff_clauses([], version.clauses),
        }
    old_vars = {f["name"] for f in other.variables_schema}
    new_vars = {f["name"] for f in version.variables_schema}
    old_rules = {r["id"]: r for r in other.rules}
    new_rules = {r["id"]: r for r in version.rules}
    return {
        "version_id": version.id,
        "against": other.id,
        "clauses": diff_clauses(other.clauses, version.clauses),
        "variables": {"added": sorted(new_vars - old_vars), "removed": sorted(old_vars - new_vars)},
        "rules": {
            "added": sorted(set(new_rules) - set(old_rules)),
            "removed": sorted(set(old_rules) - set(new_rules)),
            "changed": sorted(
                k for k in set(new_rules) & set(old_rules) if new_rules[k] != old_rules[k]
            ),
        },
    }


async def preview_pdf(ctx: Ctx, version: TemplateVersion) -> bytes:
    """A sample PDF with made-up data and a «نمونه» (sample) watermark."""
    _require_editor(ctx)
    template = await get_template(ctx, version.template_id)
    html = snapshot(version, template.language, lifecycle.today_of(ctx))
    file_id = await ctx.platform.render_document(
        template="pazira.contract",
        data={
            "html": html,
            "watermark": "نمونه",
            "source_sha256": None,
            "lines": [
                f"SAMPLE - {template.kind} template, version {version.number}",
                f"Template version: {version.id}",
                "Watermark: SAMPLE (namune)",
            ],
        },
    )
    content = await ctx.platform.download_file(file_id)
    await ctx.platform.delete_file(file_id)
    return content


async def rebase(ctx: Ctx, template: ContractTemplate) -> dict[str, Any]:
    """A fresh draft of the organisation's copy on the newest base version, with the diff."""
    _require_editor(ctx)
    _own(ctx, template)
    if not template.base_template_id:
        raise DomainError("validation-error", "This template has no base", 422)
    await one_at_a_time(ctx.session, f"pazira-template-version:{ctx.tenant_id}:{template.id}")
    newest = await latest_approved(ctx, template.base_template_id)
    versions = await versions_of(ctx, template.id)
    if newest is None or not versions:
        raise Problem(404, "not-found", "Not found")
    if any(v.status in {"draft", "in_review"} for v in versions):
        raise DomainError("conflict", "Finish the open draft first", 409)
    current = versions[0]
    if current.base_version_id == newest.id:
        raise DomainError("conflict", "Already on the newest base version", 409)
    old_base = await ctx.session.get(TemplateVersion, current.base_version_id or "")
    added = [
        c
        for c in current.clauses
        if c["id"] not in {b["id"] for b in (old_base.clauses if old_base else [])}
    ]
    version = _copy_version(ctx, template, newest, number=current.number + 1)
    version.base_version_id = newest.id
    version.clauses = [*version.clauses, *[dict(c) for c in added if not c.get("locked")]]
    await ctx.session.flush()
    ctx.audit("template.rebase", template.id, base_version_id=newest.id)
    return {"version": version, "diff": diff_clauses(current.clauses, version.clauses)}


# --- legal parameters ----------------------------------------------------------------------------


async def legal_parameters(ctx: Ctx) -> dict[str, LegalParameterSet | None]:
    today = lifecycle.today_of(ctx)
    current = await org.ensure_legal_parameters(ctx.session, ctx.platform, today)
    following = (
        await ctx.session.scalars(
            select(LegalParameterSet)
            .where(LegalParameterSet.active.is_(True), LegalParameterSet.effective_from > today)
            .order_by(LegalParameterSet.effective_from)
            .limit(1)
        )
    ).first()
    return {"current": current, "next": following}


# --- letter templates ----------------------------------------------------------------------------


async def letter_templates(ctx: Ctx) -> list[LetterTemplate]:
    return list(
        (
            await ctx.session.scalars(
                select(LetterTemplate)
                .where(
                    or_(
                        LetterTemplate.tenant_id.is_(None),
                        LetterTemplate.tenant_id == ctx.tenant_id,
                    )
                )
                .order_by(
                    LetterTemplate.kind,
                    LetterTemplate.tenant_id.is_(None),
                    LetterTemplate.number.desc(),
                )
            )
        ).all()
    )


async def letter_template_for(ctx: Ctx, kind: str) -> LetterTemplate:
    """The organisation's approved letter of this kind, else Resana's base letter."""
    for row in await letter_templates(ctx):
        if row.kind == kind and row.status == "approved" and row.tenant_id == ctx.tenant_id:
            return row
    for row in await letter_templates(ctx):
        if row.kind == kind and row.tenant_id is None:
            return row
    raise Problem(404, "not-found", "No letter template of this kind")


async def create_letter_template(ctx: Ctx, data: dict[str, Any]) -> LetterTemplate:
    ctx.require_hr()
    kind = str(data["kind"])
    if kind not in LETTER_KINDS:
        raise DomainError("validation-error", "Unknown letter kind", 422, field="kind")
    number = await ctx.session.scalar(
        select(func.coalesce(func.max(LetterTemplate.number), 0)).where(
            LetterTemplate.kind == kind, LetterTemplate.tenant_id == ctx.tenant_id
        )
    )
    row = LetterTemplate(
        id=new_id("ltp"),
        tenant_id=ctx.tenant_id,
        kind=kind,
        number=int(number or 0) + 1,
        title=str(data["title"]).strip()[:200],
        body=str(data["body"]).strip()[:20_000],
        status="draft",
        author_id=ctx.actor,
    )
    ctx.session.add(row)
    await ctx.session.flush()
    ctx.audit("letter_template.create", row.id)
    return row


async def update_letter_template(ctx: Ctx, row: LetterTemplate, patch: dict[str, Any]) -> None:
    """Edit a draft, submit it (``in_review``), approve (legal, not the author) or send back."""
    _require_editor(ctx)
    if row.tenant_id != ctx.tenant_id:
        raise DomainError("invalid-transition", "Resana's base letters cannot change here", 409)
    if ("title" in patch or "body" in patch) and row.status != "draft":
        raise DomainError("invalid-transition", "Only a draft letter can change", 409)
    not_null(patch, "title", "body")
    if "title" in patch:
        row.title = str(patch["title"]).strip()[:200]
    if "body" in patch:
        row.body = str(patch["body"]).strip()[:20_000]
    status = patch.get("status")
    if status and status != row.status:
        ensure("template_version", row.status, status)
        if status == "approved":
            ctx.human_only()
            ctx.require_legal()
            if row.author_id == ctx.actor:
                raise DomainError(
                    "self-approval", "The author cannot approve their own version", 403
                )
            row.legal_review = {"reviewer_id": ctx.actor, "at": ctx.now.isoformat()}
        row.status = status
    row.version += 1
    ctx.audit("letter_template.update", row.id, status=row.status)


def digits(text: str, language: str) -> str:
    return to_persian_digits(text) if language == "fa" else text
