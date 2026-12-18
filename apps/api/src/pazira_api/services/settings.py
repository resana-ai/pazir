"""Organisation settings, employer profile, signatories, named readers, document requirements,
holidays, the working calendar and the year's legal parameters."""

import copy
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pazira_api.catalog import DEFAULT_DOCUMENT_REQUIREMENTS
from pazira_api.db import one_at_a_time
from pazira_api.domain.calendar import FRIDAY, WorkCalendar
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    Contract,
    DocumentRequirement,
    Holiday,
    LegalParameterSet,
    OrgSettings,
    Signatory,
)
from pazira_api.platform import Platform
from pazira_api.services.context import Ctx
from pazira_common.jalali import to_jalali

DEFAULTS: dict[str, dict[str, Any]] = {
    "employer": {
        "legal_name": "",
        "national_company_id": "",
        "registration_no": "",
        "address": "",
        "workplaces": [],
    },
    "signing": {
        "methods": ["otp"],
        "paper_copy": False,
        "signing_deadline_days": 7,
        "offer_expiry_days": 7,
        "portal_invite_ttl_days": 7,
    },
    "reminders": {
        "task_offsets": [-3, 0, 1],
        "escalate_after_days": 3,
        "doc_reminder_days": [3, 10, 17],
        "channels": ["sms", "email", "bale", "in_app"],
        "quiet_hours": {"start": 22, "end": 8},
    },
    "retention": {
        "doc_kind_days": {"criminal_record_certificate": 30},
        "after_probation_days": 90,
        "withdrawn_days": 30,
        "checkin_months": 12,
        "unsigned_contract_days": 90,
        "declined_offer_days": 30,
    },
    "probation": {"alert_days": [14, 7], "decision_roles": ["manager", "hr"]},
    "checkins": {"schedule": [30, 60, 90], "share_default": False},
    "portal": {"welcome_fa": "", "welcome_en": "", "hr_contact": ""},
    "calendar": {"weekend": [FRIDAY]},
}
MAX_SENSITIVE_READERS = 3
RETENTION_CAPS = {
    "after_probation_days": 365,
    "withdrawn_days": 90,
    "checkin_months": 24,
    "unsigned_contract_days": 365,
    "declined_offer_days": 90,
}


def _merged(stored: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    return {**copy.deepcopy(defaults), **(stored or {})}


async def org_settings(session: AsyncSession, tenant_id: str) -> OrgSettings:
    row = await session.get(OrgSettings, tenant_id)
    if row is None:
        row = OrgSettings(tenant_id=tenant_id, **{k: copy.deepcopy(v) for k, v in DEFAULTS.items()})
        row.onboarding_rules = []
        row.sensitive_readers = []
        session.add(row)
        await session.flush()
    return row


def section(settings_row: OrgSettings, name: str) -> dict[str, Any]:
    value: dict[str, Any] = getattr(settings_row, name)
    return _merged(value, DEFAULTS[name])


async def company_name(session: AsyncSession, tenant_id: str) -> str:
    """The employer's legal name, as messages to the new hire sign off with it ("" if unset)."""
    employer = section(await org_settings(session, tenant_id), "employer")
    return str(employer.get("legal_name") or "")


async def update_section(ctx: Ctx, name: str, values: dict[str, Any]) -> OrgSettings:
    row = await org_settings(ctx.session, ctx.tenant_id)
    merged = {**section(row, name), **values}
    if name == "retention":
        for key, cap in RETENTION_CAPS.items():
            if int(merged.get(key, 0)) > cap or int(merged.get(key, 0)) < 1:
                raise DomainError(
                    "validation-error", f"{key} outside the allowed range", 422, field=key, max=cap
                )
    setattr(row, name, merged)
    row.version += 1
    await ctx.session.flush()
    ctx.audit("settings.update", f"org:{ctx.tenant_id}", section=name)
    return row


# --- signatories ---------------------------------------------------------------------------------


async def signatories(session: AsyncSession) -> list[Signatory]:
    return list(
        (
            await session.scalars(select(Signatory).order_by(Signatory.sign_order, Signatory.id))
        ).all()
    )


async def replace_signatories(ctx: Ctx, items: list[dict[str, Any]]) -> list[Signatory]:
    ctx.require_hr()
    wanted = {str(i["user_id"]) for i in items}
    if len(wanted) != len(items):
        raise DomainError("validation-error", "List each signatory only once", 422)
    plan = await ctx.platform.entitlements(ctx.tenant_id)
    cap = plan.limit("signatories")
    if cap >= 0 and len(items) > cap:
        raise Problem(403, "plan-limit-reached", "Plan limit reached", limit="signatories")
    await one_at_a_time(ctx.session, f"pazira-signatories:{ctx.tenant_id}")
    members = {m.user_id: m for m in await ctx.platform.org_members(ctx.tenant_id)}
    # Reject the entire request before changing any relationship at Core.
    if missing := wanted - members.keys():
        raise DomainError(
            "validation-error",
            "A signatory must be a member of the organisation",
            422,
            user_id=min(missing),
        )
    current = {s.user_id: s for s in await signatories(ctx.session)}
    for user_id, existing in current.items():
        if user_id not in wanted:
            await ctx.session.delete(existing)
            await ctx.platform.authz_delete(
                subject=f"user:{user_id}",
                relation="pazira_signatory",
                object=f"org:{ctx.tenant_id}",
            )
    for item in items:
        user_id = str(item["user_id"])
        row = current.get(user_id)
        if row is None:
            row = Signatory(
                id=new_id("sgn"),
                tenant_id=ctx.tenant_id,
                user_id=user_id,
                name=members[user_id].name,
                title=str(item.get("title", "")),
            )
            ctx.session.add(row)
            await ctx.platform.authz_write(
                subject=f"user:{user_id}",
                relation="pazira_signatory",
                object=f"org:{ctx.tenant_id}",
            )
        row.title = str(item.get("title", row.title))
        row.valid_until = (
            date.fromisoformat(item["valid_until"]) if item.get("valid_until") else None
        )
        row.sign_order = int(item.get("sign_order", 2))
        row.authority_evidence_file_key = item.get("authority_evidence_file_key")
        row.active = True
        row.version += 1
    await ctx.session.flush()
    ctx.audit("signatories.replace", f"org:{ctx.tenant_id}", count=len(items))
    return await signatories(ctx.session)


async def valid_signatory(session: AsyncSession, user_id: str, on: date) -> Signatory | None:
    row = (
        await session.scalars(
            select(Signatory).where(Signatory.user_id == user_id, Signatory.active.is_(True))
        )
    ).first()
    if row is None or (row.valid_until is not None and row.valid_until < on):
        return None
    return row


# --- named sensitive readers ---------------------------------------------------------------------


async def replace_sensitive_readers(ctx: Ctx, user_ids: list[str]) -> list[str]:
    ctx.require_admin()
    ctx.human_only()
    if len(set(user_ids)) > MAX_SENSITIVE_READERS:
        raise Problem(422, "too-many-readers", "At most three named readers")
    await one_at_a_time(ctx.session, f"pazira-sensitive-readers:{ctx.tenant_id}")
    row = await org_settings(ctx.session, ctx.tenant_id)
    members = {m.user_id for m in await ctx.platform.org_members(ctx.tenant_id)}
    for user_id in user_ids:
        if user_id not in members:
            raise DomainError("validation-error", "Readers must be members", 422, user_id=user_id)
    previous = set(row.sensitive_readers or [])
    for user_id in previous - set(user_ids):
        await ctx.platform.authz_delete(
            subject=f"user:{user_id}",
            relation="pazira_sensitive_reader",
            object=f"org:{ctx.tenant_id}",
        )
    for user_id in set(user_ids) - previous:
        await ctx.platform.authz_write(
            subject=f"user:{user_id}",
            relation="pazira_sensitive_reader",
            object=f"org:{ctx.tenant_id}",
        )
    row.sensitive_readers = sorted(set(user_ids))
    row.version += 1
    await ctx.session.flush()
    ctx.audit("sensitive_readers.replace", f"org:{ctx.tenant_id}", count=len(user_ids))
    return row.sensitive_readers


# --- document requirements -----------------------------------------------------------------------


async def document_requirements(session: AsyncSession, tenant_id: str) -> list[DocumentRequirement]:
    rows = list((await session.scalars(select(DocumentRequirement))).all())
    if rows:
        return sorted(rows, key=lambda r: r.kind)
    for item in DEFAULT_DOCUMENT_REQUIREMENTS:
        session.add(
            DocumentRequirement(id=new_id("drq"), tenant_id=tenant_id, applies_to={}, **item)
        )
    await session.flush()
    return sorted((await session.scalars(select(DocumentRequirement))).all(), key=lambda r: r.kind)


async def update_requirements(ctx: Ctx, items: list[dict[str, Any]]) -> list[DocumentRequirement]:
    ctx.require_hr()
    existing = {r.kind: r for r in await document_requirements(ctx.session, ctx.tenant_id)}
    for item in items:
        kind = str(item["kind"])
        row = existing.get(kind)
        if row is None:
            # the column defaults, set now: the checks below run before the row is flushed
            row = DocumentRequirement(
                id=new_id("drq"),
                tenant_id=ctx.tenant_id,
                kind=kind,
                title_fa=str(item.get("title_fa", kind)),
                title_en=str(item.get("title_en", kind)),
                justification="",
                applies_to={},
                sensitivity="normal",
                extraction_allowed=False,
                retention_days=90,
                enabled=True,
            )
            ctx.session.add(row)
        for attr in (
            "title_fa",
            "title_en",
            "justification",
            "applies_to",
            "sensitivity",
            "extraction_allowed",
            "retention_days",
            "enabled",
        ):
            if attr in item:
                setattr(row, attr, item[attr])
        if kind == "criminal_record_certificate":
            row.extraction_allowed = False  # never processed automatically (§7)
        if row.enabled and row.sensitivity == "high" and len(row.justification.strip()) < 10:
            raise Problem(
                422,
                "justification-required",
                "A sensitive document needs a written justification",
                kind=kind,
            )
        row.version += 1
    await ctx.session.flush()
    ctx.audit("document_requirements.update", f"org:{ctx.tenant_id}", count=len(items))
    return await document_requirements(ctx.session, ctx.tenant_id)


def requirement_applies(req: DocumentRequirement, employment_kind: str, role: str | None) -> bool:
    if not req.enabled:
        return False
    kinds = req.applies_to.get("contract_kinds") or []
    roles = req.applies_to.get("roles") or []
    return (not kinds or employment_kind in kinds) and (not roles or (role or "") in roles)


# --- holidays and calendar -----------------------------------------------------------------------


async def work_calendar(session: AsyncSession, tenant_id: str) -> WorkCalendar:
    row = await org_settings(session, tenant_id)
    weekend = section(row, "calendar").get("weekend", [FRIDAY])
    days = (await session.scalars(select(Holiday.day))).all()
    return WorkCalendar.of(days, weekend)


async def org_holidays(session: AsyncSession) -> list[Holiday]:
    return list((await session.scalars(select(Holiday).order_by(Holiday.day))).all())


async def replace_org_holidays(ctx: Ctx, items: list[dict[str, Any]]) -> list[Holiday]:
    ctx.require_hr()
    for row in (await ctx.session.scalars(select(Holiday).where(Holiday.kind == "org"))).all():
        await ctx.session.delete(row)
    for item in items:
        ctx.session.add(
            Holiday(
                id=new_id("hol"),
                tenant_id=ctx.tenant_id,
                day=date.fromisoformat(str(item["date"])),
                title=str(item.get("title", "")),
                kind="org",
            )
        )
    await ctx.session.flush()
    return await org_holidays(ctx.session)


async def sync_official_holidays(session: AsyncSession, platform: Platform, year: int) -> int:
    """Official holidays of a Jalali year from Core's reference data (needs a system session:
    shared rows can only be written with ``app.bypass_rls``)."""
    existing = set(
        (await session.scalars(select(Holiday.day).where(Holiday.tenant_id.is_(None)))).all()
    )
    added = 0
    for item in await platform.official_holidays(year=year):
        day = date.fromisoformat(str(item["date"]))
        if day not in existing:
            session.add(
                Holiday(
                    id=new_id("hol"),
                    tenant_id=None,
                    day=day,
                    title=str(item["title"]),
                    kind="official",
                    source_ref=f"core:reference:holidays:{year}",
                )
            )
            added += 1
    await session.flush()
    return added


# --- legal parameters ----------------------------------------------------------------------------


def jalali_year(on: date) -> int:
    return to_jalali(on).year


async def legal_parameters(session: AsyncSession, on: date) -> LegalParameterSet | None:
    return (
        await session.scalars(
            select(LegalParameterSet)
            .where(LegalParameterSet.active.is_(True), LegalParameterSet.effective_from <= on)
            .order_by(LegalParameterSet.effective_from.desc(), LegalParameterSet.revision.desc())
            .limit(1)
        )
    ).first()


async def sync_legal_parameters(
    session: AsyncSession, platform: Platform, as_of: date
) -> LegalParameterSet | None:
    """Snapshot Core's labour-law reference pack; a new revision flags draft contracts for
    re-validation (product doc §4 "همگام‌سازی پارامترهای قانونی").

    Row-level security decides which drafts are flagged: the daily system job flags every
    organisation's, a request inside one organisation only its own.
    """
    pack = await platform.labor_law_pack(as_of=as_of)
    if pack is None:
        return await legal_parameters(session, as_of)
    year, revision = int(pack["year"]), int(pack.get("revision", 1))
    set_id = f"lps_{year}_v{revision}"
    existing = await session.get(LegalParameterSet, set_id)
    if existing is not None:
        return existing
    await session.execute(
        update(LegalParameterSet).where(LegalParameterSet.year == year).values(active=False)
    )
    row = LegalParameterSet(
        id=set_id,
        year=year,
        revision=revision,
        values=dict(pack["values"]),
        source_ref=str(pack["source_ref"]),
        entered_by="core:reference",
        effective_from=date.fromisoformat(str(pack["effective_from"])),
        active=True,
    )
    session.add(row)
    await session.execute(
        update(Contract)
        .where(Contract.status.in_(("draft", "approved")))
        .values(needs_revalidation=True)
    )
    await session.flush()
    return row


async def ensure_legal_parameters(
    session: AsyncSession, platform: Platform, on: date
) -> LegalParameterSet:
    current = await legal_parameters(session, on)
    if current is None or current.year != jalali_year(on):
        current = await sync_legal_parameters(session, platform, on) or current
    if current is None:
        raise Problem(503, "upstream-unavailable", "Legal parameters are not available yet")
    return current


def expiring_signatories_filter(today: date) -> Any:
    return or_(Signatory.valid_until.is_(None), Signatory.valid_until >= today)


def invite_expiry(now: datetime, settings_row: OrgSettings) -> datetime:
    return now + timedelta(days=int(section(settings_row, "signing")["portal_invite_ttl_days"]))
