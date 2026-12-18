"""Contracts and the signing ceremony (module ``pazira-contracts``, product doc §4).

approved template version → variables prefilled and validated against the year's legal
parameters → HR approves the final text → PDF rendered by Core ``documents`` → SHA-256 → sent →
the new hire reads to the end, gets a step-up code bound to ``contract + sha256 + signer`` and signs
→ an authorised signatory countersigns → certificate page → ``pazira.contract.signed``.
Alternatives: a scanned wet-ink signature confirmed by HR. Voiding needs a new version.
"""

import hashlib
import json
from calendar import monthrange
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any, Protocol

import structlog
from sqlalchemy import func, select

from pazira_api.db import one_at_a_time
from pazira_api.domain.calendar import plausible
from pazira_api.domain.lifecycle import ACTIVE_CONTRACT, DomainError, ensure, not_null
from pazira_api.domain.templates import Violation, range_violation, render_html, validate
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    BulkSendBatch,
    Contract,
    ContractChangeRequest,
    NewHire,
    Offer,
    PersonalInfo,
    ProbationReview,
    Signatory,
    SignatureChallenge,
    SignatureRecord,
    TemplateVersion,
)
from pazira_api.services import lifecycle, new_hires, notify, search, stepup
from pazira_api.services import settings as org
from pazira_api.services import templates as tpl
from pazira_api.services.context import Ctx
from pazira_api.services.onboarding import open_gates
from pazira_common.identifiers import mask_national_id

log = structlog.get_logger()

PERSONAL_FIELDS = {"father_name", "national_id", "employee_address"}
METHODS = ("otp", "wet_ink_upload", "both")
SIGNED_RETENTION_YEARS = 10  # employer's legal hold; the exact period is open question 3
BULK_MAX = 200
SCAN_TYPES = {"application/pdf", "image/jpeg", "image/png"}


# --- helpers -------------------------------------------------------------------------------------


def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def probation_end(start: date, months: int) -> date | None:
    return add_months(start, months) - timedelta(days=1) if months > 0 else None


def _probation_in_range(clean: dict[str, Any]) -> bool:
    """The probation ends within the calendar, also under a template with no cap on its months."""
    start, months = clean.get("start_date"), clean.get("probation_months")
    if not start or not months:
        return True
    try:
        end = probation_end(date.fromisoformat(start), int(months))
    except ValueError, OverflowError:
        return False
    return end is None or plausible(end)


def variables(ctx: Ctx, contract: Contract) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(ctx.dec(contract.variables_cipher))
    return data


def body_html(ctx: Ctx, contract: Contract) -> str | None:
    return ctx.dec(contract.body_cipher) if contract.body_cipher else None


async def get_contract(ctx: Ctx, contract_id: str, *, for_update: bool = False) -> Contract:
    stmt = select(Contract).where(Contract.id == contract_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


async def require_reader(ctx: Ctx, contract: Contract) -> None:
    """HR, or an authorised signatory (full text and compensation are theirs to see)."""
    if ctx.access.hr:
        return
    if ctx.access.signatory and await org.valid_signatory(
        ctx.session, ctx.actor, lifecycle.today_of(ctx)
    ):
        return
    raise Problem(404, "not-found", "Not found")


async def personal_info(ctx: Ctx, hire_id: str) -> dict[str, Any]:
    row = await ctx.session.get(PersonalInfo, hire_id)
    if row is None:
        return {}
    data: dict[str, Any] = json.loads(ctx.dec(row.data_cipher))
    return data


async def prefill(ctx: Ctx, hire: NewHire, version: TemplateVersion) -> dict[str, Any]:
    """Values from the employer profile, the new hire, their own portal data and the offer."""
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    employer = org.section(row, "employer")
    workplace = next(
        (w for w in employer.get("workplaces", []) if w.get("id") == hire.workplace_id), None
    )
    info = await personal_info(ctx, hire.id)
    accepted = (
        await ctx.session.scalars(
            select(Offer)
            .where(Offer.new_hire_id == hire.id, Offer.status.in_(("accepted", "sent", "draft")))
            .order_by(Offer.created_at.desc())
        )
    ).first()
    wage = None
    if accepted is not None and accepted.compensation_cipher:
        comp = json.loads(ctx.dec(accepted.compensation_cipher))
        wage = (comp.get("monthly_wage") or {}).get("amount")
    sources: dict[str, Any] = {
        "employer_legal_name": employer.get("legal_name") or None,
        "employer_national_id": employer.get("national_company_id") or None,
        "employer_address": employer.get("address") or None,
        "workplace_address": (workplace or {}).get("address") or employer.get("address") or None,
        "employee_name": info.get("name_on_card") or hire.name_fa,
        "position_title": hire.position_title,
        "start_date": hire.start_date.isoformat(),
        "father_name": info.get("father_name"),
        "national_id": info.get("national_id"),
        "employee_address": info.get("address"),
        "monthly_wage": wage,
    }
    if hire.employment_kind in {"temporary", "part_time"}:
        sources["end_date"] = (add_months(hire.start_date, 12) - timedelta(days=1)).isoformat()
    legal = await org.legal_parameters(ctx.session, hire.start_date)
    values: dict[str, Any] = {}
    for field in version.variables_schema:
        name = str(field["name"])
        value = sources.get(name)
        if value is None and "default" in field:
            value = field["default"]
        if value is None and field.get("default_param") and legal is not None:
            value = legal.values.get(str(field["default_param"]))
        if value is not None:
            values[name] = value
    return values


async def usable_version(ctx: Ctx, version_id: str) -> TemplateVersion:
    version = await tpl.get_version(ctx, version_id)
    if version.status != "approved":
        raise DomainError("template-not-approved", "The template version is not approved", 409)
    return version


def _blocking(violations: list[Violation], acknowledged: list[dict[str, Any]]) -> dict[str, Any]:
    errors = [v.as_dict() for v in violations if v.severity == "error"]
    seen = {a["rule_id"] for a in acknowledged}
    warnings = [v.as_dict() for v in violations if v.severity == "warning"]
    return {
        "errors": errors,
        "hr_errors": [e for e in errors if e["field"] not in PERSONAL_FIELDS],
        "missing_personal": sorted({e["field"] for e in errors if e["field"] in PERSONAL_FIELDS}),
        "unacknowledged": [w for w in warnings if w["rule_id"] not in seen],
    }


def _acknowledge(
    ctx: Ctx, items: list[dict[str, Any]] | None, previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """A warning is only accepted knowingly, with a reason (product doc §3)."""
    acknowledged = {a["rule_id"]: a for a in previous}
    for item in items or []:
        reason = str(item.get("reason") or "").strip()
        if len(reason) < 5:
            raise DomainError(
                "warning-not-acknowledged",
                "Acknowledge warnings with a reason",
                422,
                rule_id=item.get("rule_id"),
            )
        acknowledged[str(item["rule_id"])] = {
            "rule_id": str(item["rule_id"]),
            "reason": reason[:500],
            "by": ctx.actor,
            "at": ctx.now.isoformat(),
        }
    return list(acknowledged.values())


async def _validate(
    ctx: Ctx, contract: Contract, version: TemplateVersion, values: dict[str, Any]
) -> tuple[dict[str, Any], list[Violation]]:
    legal = await org.ensure_legal_parameters(ctx.session, ctx.platform, lifecycle.today_of(ctx))
    clean, violations = validate(version.variables_schema, version.rules, values, legal.values)
    if not _probation_in_range(clean):
        field = next(f for f in version.variables_schema if f["name"] == "probation_months")
        violations.append(range_violation(field))
    contract.legal_parameter_set_id = legal.id
    contract.validation = [v.as_dict() for v in violations]
    contract.needs_revalidation = False
    return clean, violations


def _apply_terms(contract: Contract, version: TemplateVersion, clean: dict[str, Any]) -> None:
    start = date.fromisoformat(clean["start_date"]) if clean.get("start_date") else None
    contract.term_start = start
    contract.term_end = date.fromisoformat(clean["end_date"]) if clean.get("end_date") else None
    months = int(clean.get("probation_months") or 0)
    contract.probation_end_date = probation_end(start, months) if start else None
    contract.allow_extension = bool(version.limits.get("allow_extension", False))
    contract.max_extension_days = int(version.limits.get("max_extension_days", 0))


# --- create, edit, validate, approve -------------------------------------------------------------


async def create(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> tuple[Contract, dict[str, Any]]:
    ctx.require_hr()
    if hire.status in {"withdrawn", "confirmed", "not_confirmed", "left"} or hire.needs_review:
        raise DomainError("invalid-transition", "No contract for this new hire now", 409)
    version = await usable_version(ctx, str(data["template_version_id"]))
    template = await tpl.get_template(ctx, version.template_id)
    method = str(data.get("signature_method") or "otp")
    if method not in METHODS:
        raise DomainError(
            "validation-error", "Unknown signature method", 422, field="signature_method"
        )
    values = {**await prefill(ctx, hire, version), **(data.get("variables") or {})}
    contract = Contract(
        id=new_id("ctr"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        template_version_id=version.id,
        kind=template.kind,
        language=template.language,
        variables_cipher="",
        status="draft",
        signature_method=method,
        paper_copy=bool(data.get("paper_copy", False)),
        employer_signatory_id=data.get("employer_signatory_id"),
        supersedes_id=data.get("supersedes_id"),
        created_by=ctx.actor,
    )
    clean, violations = await _validate(ctx, contract, version, values)
    contract.acknowledged_warnings = _acknowledge(ctx, data.get("acknowledge_warnings"), [])
    state = _blocking(violations, contract.acknowledged_warnings)
    if state["hr_errors"]:
        raise Problem(
            422,
            "contract-validation-failed",
            "The contract breaks a template rule",
            errors=state["hr_errors"],
        )
    contract.variables_cipher = ctx.enc(json.dumps({**values, **clean}, ensure_ascii=False))
    _apply_terms(contract, version, clean)
    ctx.session.add(contract)
    await ctx.session.flush()
    ctx.audit("contract.create", contract.id, new_hire_id=hire.id, template_version_id=version.id)
    return contract, state


async def update(ctx: Ctx, contract: Contract, patch: dict[str, Any]) -> dict[str, Any]:
    """Variables change only in ``draft``; editing an approved contract sends it back to draft."""
    ctx.require_hr()
    if contract.status not in {"draft", "approved"}:
        raise DomainError("invalid-transition", "Only a draft contract can change", 409)
    not_null(patch, "signature_method", "paper_copy")
    version = await tpl.get_version(ctx, contract.template_version_id)
    values = {**variables(ctx, contract), **(patch.get("variables") or {})}
    clean, violations = await _validate(ctx, contract, version, values)
    contract.acknowledged_warnings = _acknowledge(
        ctx, patch.get("acknowledge_warnings"), contract.acknowledged_warnings
    )
    state = _blocking(violations, contract.acknowledged_warnings)
    if state["hr_errors"]:
        raise Problem(
            422,
            "contract-validation-failed",
            "The contract breaks a template rule",
            errors=state["hr_errors"],
        )
    contract.variables_cipher = ctx.enc(json.dumps({**values, **clean}, ensure_ascii=False))
    _apply_terms(contract, version, clean)
    for attr in ("paper_copy", "employer_signatory_id"):
        if attr in patch:
            setattr(contract, attr, patch[attr])
    if "signature_method" in patch:
        if patch["signature_method"] not in METHODS:
            raise DomainError("validation-error", "Unknown signature method", 422)
        contract.signature_method = patch["signature_method"]
    if contract.status == "approved":
        contract.status = "draft"
    _clear_render(contract)
    contract.version += 1
    await ctx.session.flush()
    ctx.audit("contract.update", contract.id, fields=sorted(patch))
    return state


def _clear_render(contract: Contract) -> None:
    contract.body_cipher = None
    contract.pdf_status, contract.pdf_file_key, contract.sha256 = "queued", None, None
    contract.approved_by = contract.approved_at = None


async def refresh_personal(ctx: Ctx, hire_id: str) -> None:
    """After the new hire saves their profile, draft contracts pick up the new values."""
    for contract in (
        await ctx.session.scalars(
            select(Contract)
            .where(Contract.new_hire_id == hire_id, Contract.status.in_(("draft", "approved")))
            .with_for_update()
        )
    ).all():
        version = await tpl.get_version(ctx, contract.template_version_id)
        info = await personal_info(ctx, hire_id)
        values = variables(ctx, contract)
        for field, key in (
            ("father_name", "father_name"),
            ("national_id", "national_id"),
            ("employee_address", "address"),
        ):
            if info.get(key) and any(f["name"] == field for f in version.variables_schema):
                values[field] = info[key]
        if info.get("name_on_card"):
            values["employee_name"] = info["name_on_card"]
        clean, _ = await _validate(ctx, contract, version, values)
        contract.variables_cipher = ctx.enc(json.dumps({**values, **clean}, ensure_ascii=False))
        if contract.status == "approved":
            contract.status = "draft"
        _clear_render(contract)
        contract.version += 1


async def revalidate(ctx: Ctx, contract: Contract) -> dict[str, Any]:
    ctx.require_hr()
    version = await tpl.get_version(ctx, contract.template_version_id)
    _, violations = await _validate(ctx, contract, version, variables(ctx, contract))
    contract.version += 1
    await ctx.session.flush()
    return _blocking(violations, contract.acknowledged_warnings)


async def approve(ctx: Ctx, contract: Contract) -> Contract:
    """HR approves the final text; the PDF is rendered and hashed (queued if Core is down)."""
    ctx.human_only()
    ctx.require_hr()
    ensure("contract", contract.status, "approved")
    version = await tpl.get_version(ctx, contract.template_version_id)
    if version.status == "retired":
        raise DomainError("template-not-approved", "The template version was retired", 409)
    values = variables(ctx, contract)
    clean, violations = await _validate(ctx, contract, version, values)
    state = _blocking(violations, contract.acknowledged_warnings)
    if state["errors"]:
        raise Problem(
            422,
            "contract-validation-failed",
            "The contract breaks a template rule",
            errors=state["errors"],
            missing_personal=state["missing_personal"],
        )
    if state["unacknowledged"]:
        raise Problem(
            422,
            "warning-not-acknowledged",
            "Acknowledge warnings with a reason",
            warnings=state["unacknowledged"],
        )
    template = await tpl.get_template(ctx, version.template_id)
    html = render_html(
        template.name, version.clauses, version.variables_schema, clean, contract.language
    )
    contract.body_cipher = ctx.enc(html)
    contract.status, contract.approved_by, contract.approved_at = "approved", ctx.actor, ctx.now
    contract.version += 1
    await render_pdf(ctx, contract)
    ctx.audit("contract.approve", contract.id)
    return contract


async def render_pdf(ctx: Ctx, contract: Contract) -> bool:
    """Render through Core ``documents``, keep the PDF encrypted, record its SHA-256."""
    html = body_html(ctx, contract)
    if html is None:
        return False
    source = hashlib.sha256(html.encode()).hexdigest()
    try:
        file_id = await ctx.platform.render_document(
            template="pazira.contract",
            data={
                "html": html,
                "language": contract.language,
                "source_sha256": source,
                "lines": [
                    f"Employment contract {contract.id} ({contract.kind})",
                    f"Template version: {contract.template_version_id}",
                    f"Legal parameters: {contract.legal_parameter_set_id}",
                    f"Approved at: {contract.approved_at or '-'}",
                    "Signature method: simple electronic signature with an SMS code",
                ],
            },
        )
        content = await ctx.platform.download_file(file_id)
        await ctx.platform.delete_file(file_id)
    except Problem as exc:
        log.warning("contract_render_queued", contract_id=contract.id, reason=exc.slug)
        contract.pdf_status = "queued"
        return False
    key = f"{ctx.tenant_id}/contracts/{contract.id}/{source[:16]}.pdf"
    await ctx.vault.put(ctx.tenant_id, key, content, "application/pdf")
    contract.pdf_file_key, contract.sha256 = key, hashlib.sha256(content).hexdigest()
    contract.pdf_status = "ready"
    await ctx.session.flush()
    return True


# --- send ----------------------------------------------------------------------------------------


async def default_signatory(ctx: Ctx, contract: Contract) -> Signatory | None:
    today = lifecycle.today_of(ctx)
    if contract.employer_signatory_id:
        row = await ctx.session.get(Signatory, contract.employer_signatory_id)
        if row is not None and row.active and (row.valid_until is None or row.valid_until >= today):
            return row
        return None
    for row in await org.signatories(ctx.session):
        if row.active and (row.valid_until is None or row.valid_until >= today):
            return row
    return None


async def check_mobile(ctx: Ctx, hire: NewHire) -> None:
    """The account that signs must be the mobile HR registered (product doc §4)."""
    if not hire.resana_user_id:
        return
    user = await ctx.platform.get_user(hire.resana_user_id)
    if user.phone and user.phone != ctx.dec(hire.mobile_cipher):
        raise DomainError(
            "mobile-mismatch", "The account's mobile differs from the registered one", 409
        )


async def send(
    ctx: Ctx,
    contract: Contract,
    *,
    channels: list[str] | None = None,
    signing_deadline: date | None = None,
    message: str | None = None,
) -> dict[str, Any]:
    """Send an approved contract for signature (REST ``send`` and MCP
    ``send_contract_for_signature``), inviting the new hire to the portal if needed."""
    ctx.require_hr()
    if contract.status != "approved":
        raise DomainError("contract-not-approved", "HR has not approved the final text", 409)
    if contract.pdf_status != "ready" or not contract.sha256:
        raise DomainError("pdf-not-ready", "The contract PDF is still being rendered", 409)
    hire = await lifecycle.get_hire(ctx, contract.new_hire_id, for_update=True)
    if hire.status == "withdrawn":
        raise DomainError("invalid-transition", "The new hire withdrew", 409)
    if contract.needs_revalidation:
        state = await revalidate(ctx, contract)
        if state["errors"]:
            raise Problem(
                422,
                "contract-validation-failed",
                "The contract breaks a template rule",
                errors=state["errors"],
            )
    await check_mobile(ctx, hire)
    if (
        contract.signature_method in {"otp", "both"}
        and await default_signatory(ctx, contract) is None
    ):
        raise DomainError("signatory-not-authorized", "Add a valid authorised signatory first", 409)
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    days = int(org.section(row, "signing")["signing_deadline_days"])
    deadline = signing_deadline or (lifecycle.today_of(ctx) + timedelta(days=days))
    if deadline < lifecycle.today_of(ctx):
        raise DomainError(
            "validation-error", "The signing deadline is in the past", 422, field="signing_deadline"
        )
    ensure("contract", contract.status, "sent")
    contract.status, contract.sent_by, contract.sent_at = "sent", ctx.actor, ctx.now
    contract.signing_deadline = deadline
    contract.reminders_sent = []
    contract.version += 1
    portal_invite = "already_claimed"
    if hire.claimed_at is None:
        await new_hires.invite(ctx, hire, channels=channels, reason="contract")
        portal_invite = "sent"
    else:
        await notify.send(
            ctx.platform,
            template="contract_sent",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=[c for c in (channels or ["sms", "email"]) if c in {"sms", "email"}],  # type: ignore[misc]
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "position_title": hire.position_title,
                "deadline": deadline.isoformat(),
                "message": (message or "")[:300] or None,
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/contract",
            },
            key=f"contract-sent:{contract.id}",
            urgent=True,
        )
    gates = await open_gates(ctx, hire)
    if gates:
        await lifecycle.activate_gate(ctx, hire, gates)
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("contract.send", contract.id, new_hire_id=hire.id, via_agent=ctx.principal.agent)
    return {"contract": contract, "portal_invite": portal_invite, "hire": hire}


# --- signing -------------------------------------------------------------------------------------


def record_hash(fields: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True, default=str).encode()).hexdigest()


def _record_fields(record: SignatureRecord) -> dict[str, Any]:
    return {
        "contract_id": record.contract_id,
        "signer_role": record.signer_role,
        "signer_user_id": record.signer_user_id,
        "method": record.method,
        "document_sha256": record.document_sha256,
        "signed_at": record.signed_at.isoformat(),
        "ip": record.ip,
        "user_agent": record.user_agent,
        "evidence_file_key": record.evidence_file_key,
        "previous_hash": record.previous_hash,
    }


async def signatures(ctx: Ctx, contract_id: str) -> list[SignatureRecord]:
    return list(
        (
            await ctx.session.scalars(
                select(SignatureRecord)
                .where(SignatureRecord.contract_id == contract_id)
                .order_by(SignatureRecord.signed_at, SignatureRecord.id)
            )
        ).all()
    )


async def _record(
    ctx: Ctx,
    contract: Contract,
    *,
    role: str,
    name: str,
    method: str,
    challenge: SignatureChallenge | None = None,
    mobile_masked: str | None = None,
    evidence_key: str | None = None,
) -> SignatureRecord:
    previous = await signatures(ctx, contract.id)
    record = SignatureRecord(
        id=new_id("sig"),
        tenant_id=ctx.tenant_id,
        contract_id=contract.id,
        signer_role=role,
        signer_user_id=ctx.actor if method == "otp" else None,
        signer_name=name,
        mobile_masked=mobile_masked,
        method=method,
        otp_challenge_id=challenge.id if challenge else None,
        document_sha256=contract.sha256 or "",
        ip=ctx.ip,
        user_agent=ctx.user_agent,
        signed_at=ctx.now,
        evidence_file_key=evidence_key,
        previous_hash=previous[-1].record_hash if previous else None,
    )
    record.record_hash = record_hash(_record_fields(record))
    ctx.session.add(record)
    await ctx.session.flush()
    ctx.audit(
        f"contract.signed_by_{role}",
        contract.id,
        method=method,
        document_sha256=contract.sha256,
        signature_id=record.id,
    )
    return record


def chain_ok(records: list[SignatureRecord]) -> bool:
    previous = None
    for record in records:
        if record.previous_hash != previous or record.record_hash != record_hash(
            _record_fields(record)
        ):
            return False
        previous = record.record_hash
    return True


def employer_first(signatory: Signatory | None) -> bool:
    return signatory is not None and signatory.sign_order < 2


async def employee_view(ctx: Ctx, hire: NewHire, contract_id: str | None) -> Contract:
    stmt = select(Contract).where(
        Contract.new_hire_id == hire.id,
        Contract.status.in_(("sent", "employee_signed", "completed", "declined")),
    )
    if contract_id:
        stmt = stmt.where(Contract.id == contract_id)
    contract = (await ctx.session.scalars(stmt.order_by(Contract.created_at.desc()))).first()
    if contract is None:
        raise Problem(404, "not-found", "No contract to sign yet")
    return contract


async def employee_challenge(
    ctx: Ctx, hire: NewHire, contract_id: str, viewed_to_end: bool, document_sha256: str
) -> SignatureChallenge:
    contract = await get_contract(ctx, contract_id, for_update=True)
    if contract.new_hire_id != hire.id or contract.status != "sent":
        raise DomainError("invalid-transition", "This contract is not waiting for you", 409)
    if document_sha256 != contract.sha256:
        raise DomainError("document-hash-mismatch", "This version is no longer valid", 409)
    if not viewed_to_end:
        raise DomainError("not-viewed-to-end", "Read the contract to the end first", 409)
    if employer_first(await default_signatory(ctx, contract)) and not await _signed_by(
        ctx, contract, "employer"
    ):
        raise DomainError("invalid-transition", "The employer signs first", 409)
    await check_mobile(ctx, hire)
    contract.employee_viewed_at = contract.employee_viewed_at or ctx.now
    return await stepup.issue(
        ctx,
        subject_id=contract.id,
        purpose="contract",
        signer_role="employee",
        document_sha256=contract.sha256,
        destination=ctx.dec(hire.mobile_cipher),
    )


async def _signed_by(ctx: Ctx, contract: Contract, role: str) -> bool:
    return any(r.signer_role == role for r in await signatures(ctx, contract.id))


async def employee_sign(
    ctx: Ctx, hire: NewHire, contract_id: str, challenge_id: str, code: str, document_sha256: str
) -> tuple[Contract, SignatureRecord, str]:
    contract = await get_contract(ctx, contract_id, for_update=True)
    if contract.new_hire_id != hire.id:
        raise Problem(404, "not-found", "Not found")
    if contract.status != "sent":
        raise DomainError("invalid-transition", "This contract is not waiting for you", 409)
    if document_sha256 != contract.sha256:
        raise DomainError("document-hash-mismatch", "This version is no longer valid", 409)
    if contract.employee_viewed_at is None:
        raise DomainError("not-viewed-to-end", "Read the contract to the end first", 409)
    if employer_first(await default_signatory(ctx, contract)) and not await _signed_by(
        ctx, contract, "employer"
    ):
        raise DomainError("invalid-transition", "The employer signs first", 409)
    challenge = await stepup.verify(
        ctx,
        challenge_id=challenge_id,
        subject_id=contract.id,
        purpose="contract",
        signer_role="employee",
        code=code,
        document_sha256=contract.sha256,
    )
    record = await _record(
        ctx,
        contract,
        role="employee",
        name=hire.name_fa,
        method="otp",
        challenge=challenge,
        mobile_masked=hire.mobile_masked,
    )
    if await _signed_by(ctx, contract, "employer"):
        await complete(ctx, contract, hire)
        return contract, record, "completed"
    ensure("contract", contract.status, "employee_signed")
    contract.status = "employee_signed"
    contract.version += 1
    signatory = await default_signatory(ctx, contract)
    if signatory is not None:
        await notify.send(
            ctx.platform,
            template="contract_awaiting_employer",
            org_id=ctx.tenant_id,
            user_id=signatory.user_id,
            channels=["in_app", "email", "bale"],
            data={
                "new_hire_name": hire.name_fa,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/signatures/{contract.id}",
            },
            key=f"awaiting-employer:{contract.id}",
        )
    await ctx.session.flush()
    return contract, record, "awaiting_employer_signature"


async def _signatory_for(ctx: Ctx, contract: Contract) -> Signatory:
    ctx.human_only()
    today = lifecycle.today_of(ctx)
    mine = await org.valid_signatory(ctx.session, ctx.actor, today)
    if not ctx.access.signatory or mine is None:
        raise DomainError("signatory-not-authorized", "You are not an authorised signatory", 403)
    if contract.employer_signatory_id and contract.employer_signatory_id != mine.id:
        raise DomainError("signatory-not-authorized", "Another signatory signs this contract", 403)
    return mine


async def employer_challenge(
    ctx: Ctx, contract: Contract, viewed_to_end: bool, document_sha256: str
) -> tuple[SignatureChallenge, str | None]:
    signatory = await _signatory_for(ctx, contract)
    if await _signed_by(ctx, contract, "employer"):
        raise DomainError("conflict", "Already signed", 409)
    employee_done = contract.status == "employee_signed"
    if not (employee_done or (contract.status == "sent" and employer_first(signatory))):
        raise DomainError("invalid-transition", "Not waiting for the employer's signature", 409)
    if document_sha256 != contract.sha256:
        raise DomainError("document-hash-mismatch", "This version is no longer valid", 409)
    if not viewed_to_end:
        raise DomainError("not-viewed-to-end", "Read the contract to the end first", 409)
    user = await ctx.platform.get_user(ctx.actor)
    if not user.phone:
        raise DomainError("signatory-not-authorized", "Your account has no verified mobile", 403)
    contract.employer_viewed_at = contract.employer_viewed_at or ctx.now
    challenge = await stepup.issue(
        ctx,
        subject_id=contract.id,
        purpose="contract",
        signer_role="employer",
        document_sha256=contract.sha256 or "",
        destination=user.phone,
    )
    return challenge, _mask(user.phone)


async def countersign(
    ctx: Ctx, contract: Contract, challenge_id: str, code: str, document_sha256: str
) -> tuple[SignatureRecord, str]:
    signatory = await _signatory_for(ctx, contract)
    if contract.status != "employee_signed" and not (
        contract.status == "sent" and employer_first(signatory)
    ):
        raise DomainError("invalid-transition", "Not waiting for the employer's signature", 409)
    if document_sha256 != contract.sha256:
        raise DomainError("document-hash-mismatch", "This version is no longer valid", 409)
    if await _signed_by(ctx, contract, "employer"):
        raise DomainError("conflict", "Already signed", 409)
    challenge = await stepup.verify(
        ctx,
        challenge_id=challenge_id,
        subject_id=contract.id,
        purpose="contract",
        signer_role="employer",
        code=code,
        document_sha256=contract.sha256 or "",
    )
    user = await ctx.platform.get_user(ctx.actor)
    record = await _record(
        ctx,
        contract,
        role="employer",
        name=f"{signatory.name} — {signatory.title}",
        method="otp",
        challenge=challenge,
        mobile_masked=_mask(user.phone),
    )
    hire = await lifecycle.get_hire(ctx, contract.new_hire_id, for_update=True)
    if await _signed_by(ctx, contract, "employee"):
        await complete(ctx, contract, hire)
        return record, "completed"
    contract.version += 1
    return record, "awaiting_employee_signature"


def _mask(phone: str | None) -> str | None:
    if not phone:
        return None
    from pazira_common.phone import mask_phone

    return mask_phone(phone)


SIGNER_ROLES = {"employee": ("نیروی جدید", "New hire"), "employer": ("کارفرما", "Employer")}


class Signed(Protocol):
    """What the certificate says about one signature (a ``SignatureRecord``)."""

    signer_role: str
    method: str
    signed_at: datetime
    record_hash: str


def certificate_lines(contract_id: str, sha256: str | None, records: Sequence[Signed]) -> list[str]:
    """The signature certificate, in Persian then English: the document's fingerprint, the
    method and each signature with its Tehran time (Jalali and ISO) and record hash."""
    from pazira_api.domain.calendar import TEHRAN
    from pazira_common.jalali import to_jalali
    from pazira_common.persian import to_persian_digits

    lines = [
        f"گواهی امضای قرارداد {contract_id}",
        f"Signature certificate for contract {contract_id}",
        f"اثر انگشت سند (SHA-256): {sha256}",
        f"Document fingerprint (SHA-256): {sha256}",
        "روش: امضای الکترونیکی ساده با کد پیامکی (امضای دیجیتال گواهی‌شده نیست)",
        "Method: simple electronic signature with an SMS code (not a certified digital signature)",
    ]
    for record in records:
        role_fa, role_en = SIGNER_ROLES.get(record.signer_role, (record.signer_role,) * 2)
        local = record.signed_at.astimezone(TEHRAN)
        day = to_jalali(local.date())
        lines += [
            f"{role_fa}: {to_persian_digits(day.format('fa'))} ساعت "
            f"{to_persian_digits(local.strftime('%H:%M'))} به وقت تهران · "
            f"شناسه‌ی رکورد {record.record_hash[:16]}",
            f"{role_en}: {record.method}, {local.isoformat()} (Tehran), "
            f"record {record.record_hash[:16]}",
        ]
    return lines


async def complete(ctx: Ctx, contract: Contract, hire: NewHire) -> None:
    """Both parties signed: lock the PDF, write the certificate, move the journey on."""
    ensure("contract", contract.status, "completed")
    contract.status, contract.completed_at = "completed", ctx.now
    contract.version += 1
    retain = ctx.now + timedelta(days=365 * SIGNED_RETENTION_YEARS)
    if contract.pdf_file_key:
        content = await ctx.vault.get(ctx.tenant_id, contract.pdf_file_key)
        signed_key = f"{ctx.tenant_id}/contracts/{contract.id}/signed.pdf"
        await ctx.vault.put(ctx.tenant_id, signed_key, content, "application/pdf", retain)
        contract.pdf_file_key = signed_key
    records = await signatures(ctx, contract.id)
    try:
        file_id = await ctx.platform.render_document(
            template="pazira.signature_certificate",
            data={
                "source_sha256": contract.sha256,
                "title": f"گواهی امضا · Signature certificate · {contract.id}",
                "lines": certificate_lines(contract.id, contract.sha256, records),
            },
        )
        certificate = await ctx.platform.download_file(file_id)
        await ctx.platform.delete_file(file_id)
        cert_key = f"{ctx.tenant_id}/contracts/{contract.id}/certificate.pdf"
        await ctx.vault.put(ctx.tenant_id, cert_key, certificate, "application/pdf", retain)
        contract.certificate_file_key = cert_key
    except Problem as exc:
        log.warning("certificate_render_failed", contract_id=contract.id, reason=exc.slug)
    if contract.supersedes_id:
        previous = await ctx.session.get(Contract, contract.supersedes_id)
        if previous is not None and previous.status == "completed":
            previous.status = "superseded"
            previous.version += 1
    hire.probation_end_date = contract.probation_end_date
    if hire.status in {"draft", "invited", "offer_accepted"}:
        lifecycle.set_status(hire, "contract_signed", ctx.now)
    hire.contract_signed_at = hire.contract_signed_at or ctx.now
    hire.version += 1
    await _schedule_probation(ctx, hire, contract)
    await lifecycle.activate_gate(ctx, hire, ("offer_accepted", "contract_signed"))
    await lifecycle.advance_status(ctx, hire)
    ctx.emit(
        "pazira.contract.signed",
        contract.id,
        {
            "contract_id": contract.id,
            "new_hire_id": hire.id,
            "tenant_id": ctx.tenant_id,
            "contract_kind": contract.kind,
            "template_version_id": contract.template_version_id,
            "signature_method": "wet_ink_upload"
            if any(r.method == "wet_ink_upload" for r in records)
            else "otp",
            "document_sha256": contract.sha256,
            "completed_at": ctx.now.isoformat(),
            "supersedes_contract_id": contract.supersedes_id,
        },
        key=hire.id,
    )
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="contract_completed",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/contract",
            },
            key=f"contract-completed:{contract.id}:employee",
        )
    if contract.sent_by:
        await notify.send(
            ctx.platform,
            template="contract_completed",
            org_id=ctx.tenant_id,
            user_id=contract.sent_by,
            channels=["in_app", "email"],
            data={
                "new_hire_name": hire.name_fa,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/contract",
            },
            key=f"contract-completed:{contract.id}:hr",
        )
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    ctx.audit("contract.complete", contract.id, new_hire_id=hire.id)


async def _schedule_probation(ctx: Ctx, hire: NewHire, contract: Contract) -> None:
    review = (
        await ctx.session.scalars(
            select(ProbationReview).where(
                ProbationReview.new_hire_id == hire.id, ProbationReview.status != "cancelled"
            )
        )
    ).first()
    if contract.probation_end_date is None:
        if review is not None and review.decided_at is None:
            review.status = "cancelled"
        return
    if review is None:
        ctx.session.add(
            ProbationReview(
                id=new_id("prb"),
                tenant_id=ctx.tenant_id,
                new_hire_id=hire.id,
                contract_id=contract.id,
                due_date=contract.probation_end_date,
                status="scheduled",
            )
        )
    elif review.decided_at is None:
        review.contract_id, review.due_date = contract.id, contract.probation_end_date
        review.version += 1
    await ctx.session.flush()


# --- wet ink, void, remind, change requests ------------------------------------------------------


async def wet_ink(
    ctx: Ctx, contract: Contract, content: bytes, content_type: str, filename: str
) -> Contract:
    """A scanned paper signature, confirmed by HR; records every signature still missing."""
    ctx.human_only()
    ctx.require_hr()
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    allowed = set(org.section(row, "signing")["methods"])
    if "wet_ink_upload" not in allowed and contract.signature_method not in {
        "wet_ink_upload",
        "both",
    }:
        raise DomainError("invalid-transition", "Paper signatures are not enabled", 409)
    if contract.status not in {"approved", "sent", "employee_signed"} or not contract.sha256:
        raise DomainError("invalid-transition", "Not waiting for signatures", 409)
    if content_type not in SCAN_TYPES:
        raise Problem(415, "file-type-not-allowed", "Only JPG, PNG and PDF are accepted")
    if len(content) > ctx.settings.upload_max_bytes:
        raise Problem(413, "file-too-large", "File too large")
    stored = await ctx.platform.upload_file(
        content=content,
        filename=filename[:200],
        content_type=content_type,
        purpose="pazira.wet_ink",
        org_id=ctx.tenant_id,
    )
    if stored.scan == "infected":
        raise Problem(422, "file-infected", "The file failed the scan")
    await ctx.platform.delete_file(stored.file_id)
    key = f"{ctx.tenant_id}/contracts/{contract.id}/wet-ink-{new_id('scn')}"
    retain = ctx.now + timedelta(days=365 * SIGNED_RETENTION_YEARS)
    await ctx.vault.put(ctx.tenant_id, key, content, content_type, retain)
    hire = await lifecycle.get_hire(ctx, contract.new_hire_id, for_update=True)
    if not await _signed_by(ctx, contract, "employee"):
        await _record(
            ctx,
            contract,
            role="employee",
            name=hire.name_fa,
            method="wet_ink_upload",
            evidence_key=key,
        )
    if not await _signed_by(ctx, contract, "employer"):
        signatory = await default_signatory(ctx, contract)
        await _record(
            ctx,
            contract,
            role="employer",
            name=f"{signatory.name} — {signatory.title}" if signatory else "—",
            method="wet_ink_upload",
            evidence_key=key,
        )
    contract.paper_copy = True
    await complete(ctx, contract, hire)
    return contract


async def void(ctx: Ctx, contract: Contract, reason: str, replace: bool) -> Contract | None:
    """Void an open contract, or replace a completed one with a new version (re-signed)."""
    ctx.require_hr()
    if not reason.strip():
        raise DomainError("reason-required", "A reason is required", 422)
    replacement = None
    if contract.status == "completed":
        if not replace:
            raise DomainError("invalid-transition", "A signed contract is only replaced", 409)
    else:
        ensure("contract", contract.status, "voided")
        contract.status, contract.void_reason = "voided", reason.strip()[:500]
        contract.version += 1
        await ctx.session.flush()
    if replace:
        hire = await lifecycle.get_hire(ctx, contract.new_hire_id)
        version = await tpl.get_version(ctx, contract.template_version_id)
        if version.status != "approved":
            template = await tpl.get_template(ctx, version.template_id)
            newest = await tpl.latest_approved(ctx, template.id)
            if newest is None:
                raise DomainError(
                    "template-not-approved", "No approved version to replace with", 409
                )
            version = newest
        replacement, _ = await create(
            ctx,
            hire,
            {
                "template_version_id": version.id,
                "variables": variables(ctx, contract),
                "signature_method": contract.signature_method,
                "paper_copy": contract.paper_copy,
                "employer_signatory_id": contract.employer_signatory_id,
                "supersedes_id": contract.id if contract.status == "completed" else None,
                "acknowledge_warnings": [
                    {"rule_id": a["rule_id"], "reason": a["reason"]}
                    for a in contract.acknowledged_warnings
                ],
            },
        )
    ctx.audit(
        "contract.void",
        contract.id,
        replace=replace,
        replacement_id=replacement.id if replacement else None,
    )
    return replacement


async def remind(ctx: Ctx, contract: Contract) -> str:
    """A manual reminder to whoever has not signed; at most once in 24 hours."""
    ctx.require_hr()
    if contract.last_manual_reminder_at and ctx.now - contract.last_manual_reminder_at < timedelta(
        hours=24
    ):
        raise Problem(
            429,
            "rate-limited",
            "One reminder per 24 hours",
            retry_after=int(
                (contract.last_manual_reminder_at + timedelta(hours=24) - ctx.now).total_seconds()
            ),
        )
    target = await _remind_pending(ctx, contract, "manual")
    contract.last_manual_reminder_at = ctx.now
    contract.version += 1
    ctx.audit("contract.remind", contract.id, reminded=target)
    return target


async def _remind_pending(ctx: Ctx, contract: Contract, label: str) -> str:
    hire = await lifecycle.get_hire(ctx, contract.new_hire_id)
    if contract.status == "sent":
        await notify.send(
            ctx.platform,
            template="contract_reminder",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            phone=None if hire.resana_user_id else ctx.dec(hire.mobile_cipher),
            locale=hire.language,
            channels=["sms", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "position_title": hire.position_title,
                "deadline": contract.signing_deadline.isoformat()
                if contract.signing_deadline
                else None,
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/contract",
            },
            key=f"contract-reminder:{contract.id}:{label}:{ctx.now.date()}",
        )
        return "employee"
    if contract.status == "employee_signed":
        signatory = await default_signatory(ctx, contract)
        if signatory is not None:
            await notify.send(
                ctx.platform,
                template="contract_awaiting_employer",
                org_id=ctx.tenant_id,
                user_id=signatory.user_id,
                channels=["in_app", "email", "bale"],
                data={
                    "new_hire_name": hire.name_fa,
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/signatures/{contract.id}",
                },
                key=f"contract-reminder:{contract.id}:{label}:{ctx.now.date()}",
            )
        return "employer"
    raise DomainError("invalid-transition", "Nobody is waiting to sign", 409)


async def signing_reminders(ctx: Ctx) -> int:
    """Hourly: reminders 24 and 72 hours after sending; a passed deadline only tells HR."""
    handled = 0
    for contract in (
        await ctx.session.scalars(
            select(Contract)
            .where(Contract.status.in_(("sent", "employee_signed")))
            .with_for_update(skip_locked=True)
        )
    ).all():
        if contract.sent_at is None:
            continue
        for hours in (24, 72):
            label = f"{hours}h"
            if label not in contract.reminders_sent and ctx.now - contract.sent_at >= timedelta(
                hours=hours
            ):
                await _remind_pending(ctx, contract, label)
                contract.reminders_sent = [*contract.reminders_sent, label]
                handled += 1
        today = lifecycle.today_of(ctx)
        if (
            contract.signing_deadline
            and contract.signing_deadline < today
            and contract.deadline_notified_at is None
            and contract.sent_by
        ):
            hire = await lifecycle.get_hire(ctx, contract.new_hire_id)
            await notify.send(
                ctx.platform,
                template="contract_deadline_passed",
                org_id=ctx.tenant_id,
                user_id=contract.sent_by,
                channels=["in_app", "email"],
                data={
                    "new_hire_name": hire.name_fa,
                    "deadline": contract.signing_deadline.isoformat(),
                    "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/contract",
                },
                key=f"contract-deadline:{contract.id}",
            )
            contract.deadline_notified_at = ctx.now
            handled += 1
    await ctx.session.flush()
    return handled


async def change_request(
    ctx: Ctx, hire: NewHire, contract_id: str, kind: str, message: str | None
) -> ContractChangeRequest:
    """The new hire asks for a change, or declines, before signing."""
    contract = await get_contract(ctx, contract_id, for_update=True)
    if contract.new_hire_id != hire.id or contract.status != "sent":
        raise DomainError("invalid-transition", "This contract is not waiting for you", 409)
    if kind not in {"request_change", "decline"}:
        raise DomainError("validation-error", "Unknown request kind", 422, field="kind")
    text = (message or "").strip()
    if kind == "request_change" and len(text) < 3:
        raise DomainError("reason-required", "Say what should change", 422)
    row = ContractChangeRequest(
        id=new_id("ccr"),
        tenant_id=ctx.tenant_id,
        contract_id=contract.id,
        kind=kind,
        message_cipher=ctx.enc(text[:2000]) if text else None,
    )
    ctx.session.add(row)
    if kind == "decline":
        ensure("contract", contract.status, "declined")
        contract.status = "declined"
        contract.version += 1
    if contract.sent_by:
        await notify.send(
            ctx.platform,
            template="contract_change_requested"
            if kind == "request_change"
            else "contract_declined",
            org_id=ctx.tenant_id,
            user_id=contract.sent_by,
            channels=["in_app", "email"],
            data={
                "new_hire_name": hire.name_fa,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/contract",
            },
            key=f"contract-change:{row.id}",
        )
    await ctx.session.flush()
    ctx.audit(f"contract.{kind}", contract.id)
    return row


async def change_requests(ctx: Ctx, contract: Contract) -> list[dict[str, Any]]:
    ctx.require_hr()
    rows = (
        await ctx.session.scalars(
            select(ContractChangeRequest)
            .where(ContractChangeRequest.contract_id == contract.id)
            .order_by(ContractChangeRequest.created_at)
        )
    ).all()
    return [
        {
            "id": r.id,
            "kind": r.kind,
            "message": ctx.dec(r.message_cipher) if r.message_cipher else None,
            "created_at": r.created_at,
            "resolution": r.resolution,
        }
        for r in rows
    ]


async def audit_trail(ctx: Ctx, contract: Contract) -> dict[str, Any]:
    records = await signatures(ctx, contract.id)
    challenges = (
        await ctx.session.scalars(
            select(SignatureChallenge)
            .where(
                SignatureChallenge.contract_id == contract.id,
                SignatureChallenge.purpose == "contract",
            )
            .order_by(SignatureChallenge.created_at)
        )
    ).all()
    return {
        "contract_id": contract.id,
        "document_sha256": contract.sha256,
        "status": contract.status,
        "method_label_fa": "امضای الکترونیکی ساده با کد پیامکی",
        "chain_valid": chain_ok(records),
        "events": [
            {"at": contract.created_at, "kind": "created", "by": contract.created_by},
            *(
                [{"at": contract.approved_at, "kind": "approved", "by": contract.approved_by}]
                if contract.approved_at
                else []
            ),
            *(
                [{"at": contract.sent_at, "kind": "sent", "by": contract.sent_by}]
                if contract.sent_at
                else []
            ),
            *(
                [{"at": contract.employee_viewed_at, "kind": "employee_viewed_to_end"}]
                if contract.employee_viewed_at
                else []
            ),
            *(
                [{"at": contract.employer_viewed_at, "kind": "employer_viewed_to_end"}]
                if contract.employer_viewed_at
                else []
            ),
            *[
                {
                    "at": c.created_at,
                    "kind": "code_requested",
                    "signer_role": c.signer_role,
                    "status": c.status,
                    "attempts": c.attempts,
                }
                for c in challenges
            ],
            *(
                [{"at": contract.completed_at, "kind": "completed"}]
                if contract.completed_at
                else []
            ),
        ],
        "signatures": [
            {
                "id": r.id,
                "signer_role": r.signer_role,
                "signer_name": r.signer_name,
                "mobile_masked": r.mobile_masked,
                "method": r.method,
                "signed_at": r.signed_at,
                "document_sha256": r.document_sha256,
                "ip": r.ip,
                "user_agent": r.user_agent,
                "previous_hash": r.previous_hash,
                "record_hash": r.record_hash,
            }
            for r in records
        ],
    }


# --- lists, pending signatures, bulk send --------------------------------------------------------


def list_query(ctx: Ctx, filters: dict[str, Any]) -> Any:
    stmt = select(Contract)
    if filters.get("status"):
        stmt = stmt.where(Contract.status.in_(filters["status"]))
    if filters.get("kind"):
        stmt = stmt.where(Contract.kind == filters["kind"])
    if filters.get("template_version_id"):
        stmt = stmt.where(Contract.template_version_id == filters["template_version_id"])
    if filters.get("new_hire_id"):
        stmt = stmt.where(Contract.new_hire_id == filters["new_hire_id"])
    if filters.get("signing_overdue"):
        stmt = stmt.where(
            Contract.status.in_(("sent", "employee_signed")),
            Contract.signing_deadline < lifecycle.today_of(ctx),
        )
    return stmt


async def can_countersign(ctx: Ctx, contract: Contract, *, already_signed: bool) -> bool:
    """Mirror the signing order in the panel. The submission rechecks authority under lock."""
    if (
        already_signed
        or not contract.sha256
        or contract.status not in {"sent", "employee_signed"}
        or ctx.principal.is_agent
        or "pazira.contracts:write" not in ctx.principal.scopes
        or not ctx.access.signatory
    ):
        return False
    signer = await org.valid_signatory(ctx.session, ctx.actor, lifecycle.today_of(ctx))
    if signer is None or contract.employer_signatory_id not in {None, signer.id}:
        return False
    return contract.status == "employee_signed" or employer_first(signer)


async def pending_signatures(
    ctx: Ctx, *, q: str | None, employee_signed: bool | None, offset: int, limit: int
) -> tuple[list[Contract], int]:
    ctx.human_only()
    mine = await org.valid_signatory(ctx.session, ctx.actor, lifecycle.today_of(ctx))
    if not ctx.access.signatory or mine is None:
        raise DomainError("signatory-not-authorized", "You are not an authorised signatory", 403)
    already_signed = (
        select(SignatureRecord.id)
        .where(
            SignatureRecord.contract_id == Contract.id, SignatureRecord.signer_role == "employer"
        )
        .exists()
    )
    states = ("employee_signed", "sent") if employer_first(mine) else ("employee_signed",)
    stmt = (
        select(Contract)
        .join(NewHire, NewHire.id == Contract.new_hire_id)
        .where(
            Contract.status.in_(states),
            Contract.employer_signatory_id.is_(None) | (Contract.employer_signatory_id == mine.id),
            ~already_signed,
        )
    )
    if employee_signed is not None:
        stmt = stmt.where(Contract.status == ("employee_signed" if employee_signed else "sent"))
    if q and q.strip():
        stmt = stmt.where(search.matches_key(q, NewHire.search_text.expression))
    count = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await ctx.session.scalars(
        stmt.order_by(Contract.signing_deadline, Contract.created_at, Contract.id)
        .offset(offset)
        .limit(limit)
    )
    return list(rows), count or 0


async def bulk_preview(ctx: Ctx, data: dict[str, Any]) -> BulkSendBatch:
    """The full list (name, kind, start date, validation) before HR's single explicit approval."""
    ctx.require_hr()
    ids = list(dict.fromkeys(str(i) for i in data.get("contract_ids", [])))
    plan = await ctx.platform.entitlements(ctx.tenant_id)
    cap = plan.limits.get("bulk_send_max", BULK_MAX)
    if not ids or len(ids) > (cap if cap >= 0 else 10_000):
        raise DomainError("validation-error", "Between 1 and the plan's batch size", 422, max=cap)
    preview = []
    for contract_id in ids:
        contract = (
            await ctx.session.scalars(select(Contract).where(Contract.id == contract_id))
        ).first()
        if contract is None:
            preview.append({"contract_id": contract_id, "ok": False, "errors": ["not_found"]})
            continue
        hire = await lifecycle.get_hire(ctx, contract.new_hire_id)
        errors = []
        if contract.status != "approved":
            errors.append("contract_not_approved")
        if contract.pdf_status != "ready" or not contract.sha256:
            errors.append("pdf_not_ready")
        if contract.needs_revalidation:
            errors.append("needs_revalidation")
        if hire.status == "withdrawn":
            errors.append("withdrawn")
        errors += [v["rule_id"] for v in contract.validation if v["severity"] == "error"]
        preview.append(
            {
                "contract_id": contract.id,
                "new_hire_id": hire.id,
                "name": hire.name_fa,
                "kind": contract.kind,
                "start_date": hire.start_date.isoformat(),
                "mobile_masked": hire.mobile_masked,
                "ok": not errors,
                "errors": errors,
            }
        )
    digest = hashlib.sha256(json.dumps(preview, sort_keys=True).encode()).hexdigest()
    deadline = data.get("signing_deadline")
    batch = BulkSendBatch(
        id=new_id("bsb"),
        tenant_id=ctx.tenant_id,
        contract_ids=ids,
        preview=preview,
        preview_sha256=digest,
        channels=[c for c in data.get("channels", ["sms", "email"]) if c in {"sms", "email"}],
        signing_deadline=deadline
        if isinstance(deadline, date) or deadline is None
        else date.fromisoformat(str(deadline)),
        message=(str(data.get("message") or "").strip()[:300]) or None,
        created_by=ctx.actor,
        status="previewed",
    )
    ctx.session.add(batch)
    await ctx.session.flush()
    ctx.audit("contract.bulk_preview", batch.id, count=len(ids))
    return batch


async def get_batch(ctx: Ctx, batch_id: str, *, for_update: bool = False) -> BulkSendBatch:
    ctx.require_hr()
    stmt = select(BulkSendBatch).where(BulkSendBatch.id == batch_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = (await ctx.session.scalars(stmt)).first()
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row


async def bulk_confirm(ctx: Ctx, batch: BulkSendBatch, preview_sha256: str) -> BulkSendBatch:
    """HR confirms exactly the list they saw; one batch at a time per organisation."""
    ctx.human_only()
    ctx.require_hr()
    if batch.status != "previewed":
        raise DomainError("invalid-transition", "This batch was already confirmed", 409)
    if preview_sha256 != batch.preview_sha256:
        raise DomainError("conflict", "The list changed; preview again", 409)
    cap = (await ctx.platform.entitlements(ctx.tenant_id)).limits.get("bulk_send_max", BULK_MAX)
    if cap >= 0 and len(batch.contract_ids) > cap:
        raise Problem(403, "plan-limit-reached", "Plan limit reached", limit="bulk_send_max")
    # Different preview rows have different row locks but share one sending queue.
    await one_at_a_time(ctx.session, f"pazira-bulk-send:{ctx.tenant_id}")
    running = await ctx.session.scalar(
        select(func.count()).select_from(BulkSendBatch).where(BulkSendBatch.status == "queued")
    )
    if running:
        raise DomainError("conflict", "Another bulk send is in progress", 409)
    batch.status, batch.confirmed_by, batch.confirmed_at = "queued", ctx.actor, ctx.now
    ctx.audit("contract.bulk_confirm", batch.id)
    await ctx.session.flush()
    return batch


async def bulk_process(ctx: Ctx, batch: BulkSendBatch) -> BulkSendBatch:
    """Send one by one (each in its own savepoint) and keep the result of every contract."""
    if batch.status != "queued":
        return batch
    results = []
    sendable = {p["contract_id"] for p in batch.preview if p.get("ok")}
    for contract_id in batch.contract_ids:
        if contract_id not in sendable:
            results.append({"contract_id": contract_id, "status": "skipped"})
            continue
        try:
            async with ctx.session.begin_nested():
                contract = await get_contract(ctx, contract_id, for_update=True)
                contract.bulk_batch_id = batch.id
                await send(
                    ctx,
                    contract,
                    channels=list(batch.channels),
                    signing_deadline=batch.signing_deadline,
                    message=batch.message,
                )
            results.append({"contract_id": contract_id, "status": "sent"})
        except (DomainError, Problem) as exc:
            results.append({"contract_id": contract_id, "status": "failed", "error": exc.slug})
    batch.results = results
    batch.status = "completed"
    await ctx.session.flush()
    return batch


def summary(ctx: Ctx, contract: Contract, *, full: bool) -> dict[str, Any]:
    """What the API returns; the full text and amounts only for HR and signatories."""
    data: dict[str, Any] = {
        "id": contract.id,
        "new_hire_id": contract.new_hire_id,
        "status": contract.status,
        "contract_kind": contract.kind,
        "template_version_id": contract.template_version_id,
        "legal_parameter_set_id": contract.legal_parameter_set_id,
        "language": contract.language,
        "document_sha256": contract.sha256,
        "pdf_status": contract.pdf_status,
        "term": {"start": contract.term_start, "end": contract.term_end},
        "probation_end_date": contract.probation_end_date,
        "signing_deadline": contract.signing_deadline,
        "signature_method": contract.signature_method,
        "paper_copy": contract.paper_copy,
        "validation": contract.validation,
        "acknowledged_warnings": contract.acknowledged_warnings,
        "needs_revalidation": contract.needs_revalidation,
        "supersedes_id": contract.supersedes_id,
        "void_reason": contract.void_reason,
        "sent_at": contract.sent_at,
        "completed_at": contract.completed_at,
        "created_at": contract.created_at,
        "version": contract.version,
    }
    if full:
        values = variables(ctx, contract)
        if values.get("national_id"):
            values["national_id"] = mask_national_id(str(values["national_id"]))
        data["variables"] = values
        data["body_html"] = body_html(ctx, contract)
    return data


def is_active(contract: Contract) -> bool:
    return contract.status in ACTIVE_CONTRACT


def as_of(day: datetime) -> date:
    return day.date()
