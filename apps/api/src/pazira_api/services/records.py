"""Personal data, bank account and documents (module ``pazira-docs``, product doc §3–§4).

Every personal field is encrypted with the tenant key and only masked forms are stored in clear;
files are scanned by Core ``files`` and kept encrypted in Pazira's own bucket. Identity documents
and criminal-record certificates are seen only by named sensitive readers, each view through a
60-second watermarked link written to ``audit``.
"""

import hashlib
import json
import math
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, func, select

from pazira_api import filelinks
from pazira_api.domain.lifecycle import DomainError, ensure
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    BankAccount,
    Document,
    DocumentRequirement,
    NewHire,
    OrgSettings,
    PersonalInfo,
    Task,
    Upload,
    UploadChunk,
)
from pazira_api.ratelimit import limit
from pazira_api.services import lifecycle, notify
from pazira_api.services import settings as org
from pazira_api.services.context import Ctx
from pazira_common.identifiers import (
    bank_of_sheba,
    is_valid_national_id,
    is_valid_postal_code,
    is_valid_sheba,
    mask_national_id,
    mask_sheba,
    normalize_sheba,
)
from pazira_common.persian import normalize_text, search_key, to_latin_digits
from pazira_common.phone import mask_phone, normalize_phone

ALLOWED_TYPES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG",),
    "application/pdf": (b"%PDF",),
}
MAX_FILES_PER_PERSON = 30
EXTRACTION_KINDS = {
    "national_id_card": "pazira.national_id_card",
    "degree": "pazira.degree",
    "insurance_history": "pazira.insurance_history",
}
MIN_CONFIDENCE = 0.6
VIEW_LIMIT_PER_HOUR = 30
UPLOAD_TTL = timedelta(hours=24)

# Each field is asked only for a declared purpose (product doc §3 "field_purposes").
FIELD_PURPOSES: dict[str, dict[str, str]] = {
    "name_on_card": {
        "fa": "درج نام دقیق در قرارداد و لیست بیمه",
        "en": "Exact name for the contract and the insurance list",
    },
    "father_name": {
        "fa": "درج در قرارداد کار (ماده‌ی ۱۰ قانون کار)",
        "en": "Required in the employment contract",
    },
    "national_id": {
        "fa": "قرارداد، لیست بیمه و پرونده‌ی پرسنلی",
        "en": "Contract, insurance list and personnel file",
    },
    "birth_date": {"fa": "لیست بیمه‌ی تأمین اجتماعی", "en": "Social security insurance list"},
    "address": {"fa": "درج آدرس کارگر در قرارداد", "en": "Employee address in the contract"},
    "postal_code": {"fa": "پرونده‌ی پرسنلی", "en": "Personnel file"},
    "emergency_contact": {"fa": "تماس در شرایط اضطراری محل کار", "en": "Emergencies at work"},
    "sheba": {"fa": "واریز مزد", "en": "Paying wages"},
}


# --- personal information --------------------------------------------------------------------


async def personal_info_row(
    ctx: Ctx, hire_id: str, *, for_update: bool = False
) -> PersonalInfo | None:
    stmt = select(PersonalInfo).where(PersonalInfo.new_hire_id == hire_id)
    if for_update:
        stmt = stmt.with_for_update()
    return (await ctx.session.scalars(stmt)).first()


def _clean_profile(data: dict[str, Any], today: date) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key in ("name_on_card", "father_name", "address"):
        if data.get(key) is not None:
            clean[key] = normalize_text(str(data[key]))[:300] or None
    if data.get("national_id"):
        national_id = to_latin_digits(str(data["national_id"])).strip()
        if not is_valid_national_id(national_id):
            raise DomainError("invalid-identifier", "Invalid national id", 422, field="national_id")
        clean["national_id"] = national_id
    if data.get("postal_code"):
        postal = to_latin_digits(str(data["postal_code"])).replace("-", "").strip()
        if not is_valid_postal_code(postal):
            raise DomainError("invalid-identifier", "Invalid postal code", 422, field="postal_code")
        clean["postal_code"] = postal
    if data.get("birth_date"):
        birth = data["birth_date"]
        birth = birth if isinstance(birth, date) else date.fromisoformat(str(birth))
        if not date(1930, 1, 1) <= birth <= today.replace(year=today.year - 15):
            raise DomainError(
                "validation-error", "Birth date out of range", 422, field="birth_date"
            )
        clean["birth_date"] = birth.isoformat()
    contact = data.get("emergency_contact")
    if contact:
        phone = normalize_phone(str(contact.get("phone") or ""))
        if phone is None:
            raise DomainError(
                "validation-error", "Invalid emergency phone", 422, field="emergency_contact.phone"
            )
        clean["emergency_contact"] = {
            "name": normalize_text(str(contact.get("name") or ""))[:120],
            "phone": phone,
        }
    return clean


def _masked(info: dict[str, Any]) -> dict[str, Any]:
    contact = info.get("emergency_contact") or {}
    return {
        "name_on_card": info.get("name_on_card"),
        "father_name": info.get("father_name"),
        "national_id": mask_national_id(info["national_id"]) if info.get("national_id") else None,
        "birth_date": "****-**-**" if info.get("birth_date") else None,
        "address": "••••" if info.get("address") else None,
        "postal_code": f"*****{info['postal_code'][-5:]}" if info.get("postal_code") else None,
        "emergency_contact": {"name": contact.get("name"), "phone": mask_phone(contact["phone"])}
        if contact
        else None,
    }


async def save_profile(
    ctx: Ctx, hire: NewHire, data: dict[str, Any]
) -> tuple[PersonalInfo, list[str]]:
    """The new hire's own data from the portal; returns warnings (possible duplicate)."""
    row = await personal_info_row(ctx, hire.id, for_update=True)
    current = json.loads(ctx.dec(row.data_cipher)) if row else {}
    merged = {**current, **_clean_profile(data, lifecycle.today_of(ctx))}
    warnings: list[str] = []
    bidx = ctx.key_of(f"national_id:{merged['national_id']}") if merged.get("national_id") else None
    if bidx:
        duplicate = await ctx.session.scalar(
            select(func.count())
            .select_from(NewHire)
            .where(NewHire.national_id_bidx == bidx, NewHire.id != hire.id)
        )
        if duplicate:
            warnings.append("possible_duplicate")
    if row is None:
        row = PersonalInfo(
            new_hire_id=hire.id, tenant_id=ctx.tenant_id, data_cipher="", corrections_requested=[]
        )
        ctx.session.add(row)
    row.data_cipher = ctx.enc(json.dumps(merged, ensure_ascii=False))
    row.masked = _masked(merged)
    row.national_id_bidx = bidx
    row.submitted_at = ctx.now
    row.corrections_requested = [
        c for c in (row.corrections_requested or []) if not set(c.get("fields", [])) & set(data)
    ]
    row.version = (row.version or 0) + 1
    hire.national_id_bidx = bidx
    hire.version += 1
    await ctx.session.flush()
    from pazira_api.services.contracts import refresh_personal

    await refresh_personal(ctx, hire.id)
    await recheck_mismatches(ctx, hire.id, merged)
    await maybe_complete_portal_task(ctx, hire)
    ctx.audit("personal_info.save", hire.id, fields=sorted(data))
    return row, warnings


async def personal_info_view(ctx: Ctx, hire: NewHire, *, full: bool) -> dict[str, Any]:
    """Masked for HR; the full record only for a named sensitive reader (audited)."""
    lifecycle.ensure_can_see(ctx, hire)
    if not (ctx.access.hr or ctx.access.sensitive):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])
    row = await personal_info_row(ctx, hire.id)
    if row is None:
        return {
            "submitted": False,
            "fields": None,
            "purposes": FIELD_PURPOSES,
            "corrections_requested": [],
        }
    fields = row.masked
    if full:
        ctx.human_only()
        ctx.require_sensitive()
        fields = json.loads(ctx.dec(row.data_cipher))
        ctx.audit("personal_info.view_full", hire.id)
    return {
        "submitted": row.submitted_at is not None,
        "submitted_at": row.submitted_at,
        "fields": fields,
        "purposes": FIELD_PURPOSES,
        "corrections_requested": row.corrections_requested,
        "version": row.version,
    }


async def request_correction(ctx: Ctx, hire: NewHire, fields: list[str], message: str) -> None:
    ctx.require_hr()
    unknown = set(fields) - set(FIELD_PURPOSES)
    if not fields or unknown:
        raise DomainError("validation-error", "Unknown fields", 422, fields=sorted(unknown))
    row = await personal_info_row(ctx, hire.id, for_update=True)
    if row is None:
        raise DomainError("invalid-transition", "Nothing submitted yet", 409)
    row.corrections_requested = [
        *(row.corrections_requested or []),
        {
            "fields": sorted(set(fields)),
            "message": message.strip()[:500],
            "by": ctx.actor,
            "at": ctx.now.isoformat(),
        },
    ]
    row.version += 1
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="correction_requested",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "sms", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/profile",
            },
            key=f"correction:{hire.id}:{len(row.corrections_requested)}",
        )
    ctx.audit("personal_info.request_correction", hire.id, fields=sorted(fields))


# --- bank account --------------------------------------------------------------------------------


async def save_bank(ctx: Ctx, hire: NewHire, sheba: str, holder_name: str | None) -> BankAccount:
    value = normalize_sheba(sheba)
    if not is_valid_sheba(value):
        raise DomainError("invalid-identifier", "Invalid Sheba number", 422, field="sheba")
    bank = bank_of_sheba(value)
    row = (
        await ctx.session.scalars(
            select(BankAccount).where(BankAccount.new_hire_id == hire.id).with_for_update()
        )
    ).first()
    if row is None:
        row = BankAccount(
            new_hire_id=hire.id, tenant_id=ctx.tenant_id, sheba_cipher="", sheba_masked=""
        )
        ctx.session.add(row)
    row.sheba_cipher, row.sheba_masked = ctx.enc(value), mask_sheba(value)
    row.bank_code = value[4:7]
    row.bank_name = bank[0] if bank else None
    row.holder_name_cipher = ctx.enc(normalize_text(holder_name)[:200]) if holder_name else None
    row.verification = "format"
    row.version = (row.version or 0) + 1
    await ctx.session.flush()
    await maybe_complete_portal_task(ctx, hire)
    ctx.audit("bank_account.save", hire.id)
    return row


async def bank_view(ctx: Ctx, hire: NewHire, *, reveal_reason: str | None) -> dict[str, Any]:
    lifecycle.ensure_can_see(ctx, hire)
    if not (ctx.access.hr or ctx.access.sensitive):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])
    row = await ctx.session.get(BankAccount, hire.id)
    if row is None:
        return {"submitted": False}
    data: dict[str, Any] = {
        "submitted": True,
        "sheba_masked": row.sheba_masked,
        "bank_code": row.bank_code,
        "bank_name": row.bank_name,
        "verification": row.verification,
    }
    if reveal_reason is not None:
        ctx.human_only()
        ctx.require_sensitive()
        if len(reveal_reason.strip()) < 5:
            raise DomainError("reason-required", "A reason is required", 422)
        data["sheba"] = ctx.dec(row.sheba_cipher)
        data["holder_name"] = ctx.dec(row.holder_name_cipher) if row.holder_name_cipher else None
        ctx.audit("bank_account.reveal", hire.id, reason=reveal_reason.strip()[:200])
    return data


# --- documents: requirements and requests --------------------------------------------------------


def applies(req: DocumentRequirement, hire: NewHire) -> bool:
    if not req.enabled:
        return False
    kinds = req.applies_to.get("contract_kinds") or []
    roles = [search_key(r) for r in req.applies_to.get("roles") or []]
    return (not kinds or hire.employment_kind in kinds) and (
        not roles or search_key(hire.position_title) in roles
    )


async def ensure_requested(ctx: Ctx, hire: NewHire) -> int:
    """Create the requested documents of this hire's contract kind and role (after the hiring
    decision only: nothing is asked before the person is invited)."""
    existing = set(
        (
            await ctx.session.scalars(
                select(Document.kind).where(
                    Document.new_hire_id == hire.id, Document.status != "purged"
                )
            )
        ).all()
    )
    created = 0
    for req in await org.document_requirements(ctx.session, ctx.tenant_id):
        if req.kind in existing or not applies(req, hire):
            continue
        ctx.session.add(
            Document(
                id=new_id("doc"),
                tenant_id=ctx.tenant_id,
                new_hire_id=hire.id,
                requirement_id=req.id,
                kind=req.kind,
                title_fa=req.title_fa,
                title_en=req.title_en,
                justification=req.justification,
                sensitivity=req.sensitivity,
                status="requested",
                requested_at=ctx.now,
                retention_days=req.retention_days,
            )
        )
        created += 1
    await ctx.session.flush()
    return created


async def list_documents(ctx: Ctx, hire_id: str) -> list[Document]:
    return list(
        (
            await ctx.session.scalars(
                select(Document)
                .where(Document.new_hire_id == hire_id)
                .order_by(Document.requested_at, Document.kind)
            )
        ).all()
    )


async def request_document(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> Document:
    """Ask again (after a rejection or a waiver) or ask for an extra document, with a reason."""
    ctx.require_hr()
    reason = str(data.get("reason") or "").strip()
    if len(reason) < 5:
        raise DomainError("reason-required", "A reason is required", 422)
    kind = str(data.get("kind") or "other")
    if kind != "other":
        doc = (
            await ctx.session.scalars(
                select(Document)
                .where(
                    Document.new_hire_id == hire.id,
                    Document.kind == kind,
                    Document.status != "purged",
                )
                .with_for_update()
            )
        ).first()
        if doc is not None:
            if doc.status not in {"rejected", "waived"}:
                raise DomainError("invalid-transition", "This document is not waiting", 409)
            doc.status, doc.requested_reason, doc.requested_at = "requested", reason[:500], ctx.now
            doc.waiver_reason = None
            doc.version += 1
            await ctx.session.flush()
            await _after_document_change(ctx, hire)
            return doc
        req = next(
            (
                r
                for r in await org.document_requirements(ctx.session, ctx.tenant_id)
                if r.kind == kind
            ),
            None,
        )
        if req is None:
            raise DomainError("validation-error", "Unknown document kind", 422, field="kind")
        title_fa, title_en, sensitivity = req.title_fa, req.title_en, req.sensitivity
        justification, retention, requirement_id = req.justification, req.retention_days, req.id
    else:
        title_fa = str(data.get("title_fa") or "").strip()[:200]
        if not title_fa:
            raise DomainError("validation-error", "A title is required", 422, field="title_fa")
        title_en = str(data.get("title_en") or title_fa)[:200]
        sensitivity, justification, retention, requirement_id = "normal", reason, 90, None
    doc = Document(
        id=new_id("doc"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        requirement_id=requirement_id,
        kind=kind,
        title_fa=title_fa,
        title_en=title_en,
        justification=justification[:2000],
        sensitivity=sensitivity,
        status="requested",
        requested_reason=reason[:500],
        requested_at=ctx.now,
        retention_days=retention,
    )
    ctx.session.add(doc)
    await ctx.session.flush()
    await _after_document_change(ctx, hire)
    if hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="document_requested",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "sms", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "document_title": doc.title_fa,
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/documents",
            },
            key=f"document-requested:{doc.id}:{doc.version}",
        )
    ctx.audit("document.request", doc.id, new_hire_id=hire.id, kind=kind)
    return doc


async def _after_document_change(ctx: Ctx, hire: NewHire) -> None:
    await lifecycle.refresh_readiness(ctx, hire)
    await lifecycle.replan(ctx, hire)
    await maybe_complete_portal_task(ctx, hire)


# --- documents: resumable upload from the portal -------------------------------------------------


async def start_upload(ctx: Ctx, hire: NewHire, data: dict[str, Any]) -> Upload:
    """Open a resumable upload of 1 MB chunks for one requested document."""
    await limit(ctx.counter, f"upload:{hire.id}", max_hits=10, window_seconds=60)
    content_type = str(data["content_type"])
    if content_type not in ALLOWED_TYPES:
        raise Problem(415, "file-type-not-allowed", "Only JPG, PNG and PDF are accepted")
    size = int(data["size"])
    if size <= 0 or size > ctx.settings.upload_max_bytes:
        raise Problem(
            413, "file-too-large", "File too large", max_bytes=ctx.settings.upload_max_bytes
        )
    files = await ctx.session.scalar(
        select(func.count())
        .select_from(Upload)
        .where(Upload.new_hire_id == hire.id, Upload.status == "completed")
    )
    if int(files or 0) >= MAX_FILES_PER_PERSON:
        raise Problem(
            403, "plan-limit-reached", "At most 30 files per person", limit="files_per_new_hire"
        )
    doc = (
        await ctx.session.scalars(
            select(Document).where(
                Document.id == data["document_id"], Document.new_hire_id == hire.id
            )
        )
    ).first()
    if doc is None:
        raise Problem(404, "not-found", "Not found")
    if doc.status not in {"requested", "rejected", "uploaded"}:
        raise DomainError("invalid-transition", "This document is not waiting for a file", 409)
    chunk = ctx.settings.upload_chunk_bytes
    upload = Upload(
        id=new_id("upl"),
        tenant_id=ctx.tenant_id,
        new_hire_id=hire.id,
        document_id=doc.id,
        filename=normalize_text(str(data.get("filename") or "file"))[:200],
        content_type=content_type,
        size=size,
        chunk_size=chunk,
        chunks_total=max(1, math.ceil(size / chunk)),
        status="open",
        expires_at=ctx.now + UPLOAD_TTL,
    )
    ctx.session.add(upload)
    await ctx.session.flush()
    return upload


async def get_upload(ctx: Ctx, hire: NewHire, upload_id: str) -> Upload:
    upload = (
        await ctx.session.scalars(
            select(Upload)
            .where(Upload.id == upload_id, Upload.new_hire_id == hire.id)
            .with_for_update()
        )
    ).first()
    if upload is None:
        raise Problem(404, "not-found", "Not found")
    if upload.status != "open" or upload.expires_at < ctx.now:
        raise DomainError("invalid-transition", "This upload is closed", 409)
    return upload


async def received_chunks(ctx: Ctx, upload_id: str) -> list[int]:
    return list(
        (
            await ctx.session.scalars(
                select(UploadChunk.index)
                .where(UploadChunk.upload_id == upload_id)
                .order_by(UploadChunk.index)
            )
        ).all()
    )


async def put_chunk(ctx: Ctx, hire: NewHire, upload_id: str, index: int, data: bytes) -> list[int]:
    upload = await get_upload(ctx, hire, upload_id)
    if not 0 <= index < upload.chunks_total:
        raise DomainError("validation-error", "Chunk index out of range", 422, field="index")
    expected = (
        upload.chunk_size
        if index < upload.chunks_total - 1
        else upload.size - upload.chunk_size * (upload.chunks_total - 1)
    )
    if len(data) != expected:
        raise DomainError("validation-error", "Chunk size does not match", 422, expected=expected)
    existing = await ctx.session.get(UploadChunk, (upload_id, index))
    if existing is None:
        ctx.session.add(
            UploadChunk(upload_id=upload_id, index=index, tenant_id=ctx.tenant_id, data=data)
        )
    else:
        existing.data = data
    await ctx.session.flush()
    return await received_chunks(ctx, upload_id)


async def complete_upload(ctx: Ctx, hire: NewHire, upload_id: str) -> Document:
    """Assemble, scan (Core ``files``), extract when allowed, encrypt into Pazira's bucket."""
    upload = await get_upload(ctx, hire, upload_id)
    chunks = (
        await ctx.session.scalars(
            select(UploadChunk)
            .where(UploadChunk.upload_id == upload_id)
            .order_by(UploadChunk.index)
        )
    ).all()
    if [c.index for c in chunks] != list(range(upload.chunks_total)):
        raise DomainError(
            "upload-incomplete",
            "Not every chunk has arrived",
            409,
            received=[c.index for c in chunks],
        )
    content = b"".join(c.data for c in chunks)
    await ctx.session.execute(delete(UploadChunk).where(UploadChunk.upload_id == upload_id))
    if len(content) != upload.size or not content.startswith(ALLOWED_TYPES[upload.content_type]):
        upload.status = "failed"
        await ctx.session.flush()
        raise Problem(415, "file-type-not-allowed", "The file is not the declared type")
    doc = (
        await ctx.session.scalars(
            select(Document).where(Document.id == upload.document_id).with_for_update()
        )
    ).first()
    if doc is None:
        raise Problem(404, "not-found", "Not found")
    stored = await ctx.platform.upload_file(
        content=content,
        filename=upload.filename,
        content_type=upload.content_type,
        purpose="pazira.document",
        org_id=ctx.tenant_id,
    )
    if stored.scan == "infected":
        upload.status = "failed"
        await ctx.platform.delete_file(stored.file_id)
        await ctx.session.flush()
        ctx.audit("document.infected", doc.id)
        raise Problem(422, "file-infected", "The file failed the scan")
    extraction = None
    requirement = await ctx.session.get(DocumentRequirement, doc.requirement_id or "")
    if requirement is not None and requirement.extraction_allowed and doc.kind in EXTRACTION_KINDS:
        parsed = await ctx.platform.parse_document(
            file_id=stored.file_id, kind=EXTRACTION_KINDS[doc.kind], retain=False
        )
        confident = float(parsed.get("confidence", 0)) >= MIN_CONFIDENCE
        extraction = {
            "fields": parsed.get("fields", {}) if confident else {},
            "confidence": parsed.get("confidence", 0),
            "manual": not confident,
        }
    else:
        await ctx.platform.delete_file(stored.file_id)
    sha = hashlib.sha256(content).hexdigest()
    key = f"{ctx.tenant_id}/documents/{doc.id}/{sha[:16]}"
    if doc.file_key:
        await ctx.vault.delete(doc.file_key)
    await ctx.vault.put(ctx.tenant_id, key, content, upload.content_type)
    ensure("document", doc.status, "uploaded")
    doc.status, doc.file_key, doc.sha256 = "uploaded", key, sha
    doc.filename, doc.content_type, doc.size = upload.filename, upload.content_type, upload.size
    doc.uploaded_at, doc.reject_reason = ctx.now, None
    doc.extraction, doc.extraction_confirmed_at = extraction, None
    doc.version += 1
    upload.status = "completed"
    await ctx.session.flush()
    info = await _profile(ctx, hire.id)
    doc.mismatches = mismatches(doc, info)
    await _notify_readers(ctx, hire, doc)
    await _after_document_change(ctx, hire)
    ctx.audit("document.upload", doc.id, new_hire_id=hire.id, kind=doc.kind)
    return doc


async def _profile(ctx: Ctx, hire_id: str) -> dict[str, Any]:
    row = await personal_info_row(ctx, hire_id)
    data: dict[str, Any] = json.loads(ctx.dec(row.data_cipher)) if row else {}
    return data


def mismatches(doc: Document, info: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare extracted (or confirmed) fields with what the person entered; never a verdict on
    whether the document is genuine."""
    found = (doc.extraction or {}).get("confirmed_fields") or (doc.extraction or {}).get("fields")
    result = []
    for field in ("national_id", "birth_date"):
        extracted, entered = (found or {}).get(field), info.get(field)
        if extracted and entered and str(extracted) != str(entered):
            result.append({"field": field, "kind": "differs_from_profile"})
    return result


async def recheck_mismatches(ctx: Ctx, hire_id: str, info: dict[str, Any]) -> None:
    for doc in await list_documents(ctx, hire_id):
        if doc.extraction:
            doc.mismatches = mismatches(doc, info)


async def confirm_extraction(
    ctx: Ctx, hire: NewHire, doc_id: str, fields: dict[str, Any]
) -> Document:
    doc = await _own_document(ctx, hire, doc_id)
    if not doc.extraction:
        raise DomainError("invalid-transition", "Nothing was extracted from this document", 409)
    allowed = {"national_id", "birth_date", "insurance_no", "degree_title", "institution"}
    clean = {k: str(v).strip()[:120] for k, v in fields.items() if k in allowed and v}
    if clean.get("national_id") and not is_valid_national_id(to_latin_digits(clean["national_id"])):
        raise DomainError("invalid-identifier", "Invalid national id", 422, field="national_id")
    doc.extraction = {**doc.extraction, "confirmed_fields": clean}
    doc.extraction_confirmed_at = ctx.now
    doc.mismatches = mismatches(doc, await _profile(ctx, hire.id))
    doc.version += 1
    await ctx.session.flush()
    ctx.audit("document.confirm_extraction", doc.id)
    return doc


async def _own_document(ctx: Ctx, hire: NewHire, doc_id: str) -> Document:
    doc = (
        await ctx.session.scalars(
            select(Document)
            .where(Document.id == doc_id, Document.new_hire_id == hire.id)
            .with_for_update()
        )
    ).first()
    if doc is None:
        raise Problem(404, "not-found", "Not found")
    return doc


async def _notify_readers(ctx: Ctx, hire: NewHire, doc: Document) -> None:
    row = await org.org_settings(ctx.session, ctx.tenant_id)
    readers = list(row.sensitive_readers or [])
    if (
        doc.sensitivity == "normal"
        and hire.created_by
        and not hire.created_by.startswith("service:")
    ):
        readers.append(hire.created_by)
    for user_id in dict.fromkeys(readers):
        await notify.send(
            ctx.platform,
            template="document_uploaded",
            org_id=ctx.tenant_id,
            user_id=user_id,
            channels=["in_app"],
            data={
                "new_hire_name": hire.name_fa,
                "document_title": doc.title_fa,
                "link": f"{str(ctx.settings.web_url).rstrip('/')}/new-hires/{hire.id}/documents",
            },
            key=f"document-uploaded:{doc.id}:{doc.version}",
        )


# --- documents: review, view, waive, purge -------------------------------------------------------


def require_reader(ctx: Ctx, doc: Document) -> None:
    """High-sensitivity documents: named readers only (not even the owner)."""
    if doc.sensitivity == "high":
        ctx.require_sensitive()
    elif not (ctx.access.hr or ctx.access.sensitive):
        raise Problem(403, "forbidden", "Not allowed", required_relation=["pazira_people_ops"])


async def get_document(
    ctx: Ctx, doc_id: str, *, for_update: bool = False
) -> tuple[Document, NewHire]:
    stmt = select(Document).where(Document.id == doc_id)
    if for_update:
        stmt = stmt.with_for_update()
    doc = (await ctx.session.scalars(stmt)).first()
    if doc is None:
        raise Problem(404, "not-found", "Not found")
    hire = await lifecycle.get_hire(ctx, doc.new_hire_id)
    return doc, hire


async def review(
    ctx: Ctx, doc: Document, hire: NewHire, decision: str, reason: str | None
) -> Document:
    require_reader(ctx, doc)
    ctx.human_only()
    if decision not in {"accept", "reject"}:
        raise DomainError("validation-error", "Decision is accept or reject", 422)
    target = "accepted" if decision == "accept" else "rejected"
    ensure("document", doc.status, target)
    if target == "rejected" and len((reason or "").strip()) < 3:
        raise DomainError("reason-required", "Say what to correct", 422)
    doc.status, doc.reviewed_by, doc.reviewed_at = target, ctx.actor, ctx.now
    doc.reject_reason = (reason or "").strip()[:500] if target == "rejected" else None
    if target == "accepted" and doc.kind == "criminal_record_certificate":
        doc.purge_at = ctx.now + timedelta(days=doc.retention_days)
    doc.version += 1
    if target == "rejected" and hire.resana_user_id:
        await notify.send(
            ctx.platform,
            template="document_rejected",
            org_id=ctx.tenant_id,
            user_id=hire.resana_user_id,
            locale=hire.language,
            channels=["in_app", "sms", "email"],
            data={
                "company": await org.company_name(ctx.session, ctx.tenant_id),
                "document_title": doc.title_fa,
                "reason": doc.reject_reason,
                "link": f"{str(ctx.settings.portal_url).rstrip('/')}/documents",
            },
            key=f"document-rejected:{doc.id}:{doc.version}",
        )
    await ctx.session.flush()
    await _after_document_change(ctx, hire)
    ctx.audit("document.review", doc.id, decision=decision)
    return doc


async def waive(ctx: Ctx, doc: Document, hire: NewHire, reason: str) -> Document:
    ctx.require_hr()
    if len(reason.strip()) < 5:
        raise DomainError("reason-required", "A reason is required", 422)
    ensure("document", doc.status, "waived")
    doc.status, doc.waiver_reason = "waived", reason.strip()[:500]
    doc.reviewed_by, doc.reviewed_at = ctx.actor, ctx.now
    doc.version += 1
    await ctx.session.flush()
    await _after_document_change(ctx, hire)
    ctx.audit("document.waive", doc.id)
    return doc


async def _view_limit(ctx: Ctx) -> None:
    try:
        await limit(
            ctx.counter,
            f"doc-view:{ctx.tenant_id}:{ctx.actor}",
            max_hits=VIEW_LIMIT_PER_HOUR,
            window_seconds=3600,
        )
    except Problem:
        for member in await ctx.platform.org_members(ctx.tenant_id):
            if member.role == "owner":
                await notify.send(
                    ctx.platform,
                    template="security_alert",
                    org_id=ctx.tenant_id,
                    user_id=member.user_id,
                    channels=["in_app", "email"],
                    data={"message": "document_view_limit"},
                    key=f"doc-view-alert:{ctx.actor}:{ctx.now:%Y%m%d%H}",
                    urgent=True,
                )
        ctx.audit("document.view_limit_exceeded", f"user:{ctx.actor}")
        raise


async def view_link(
    ctx: Ctx, doc: Document, *, reason: str | None, download: bool
) -> dict[str, Any]:
    """A 60-second link with the viewer's name and the time as watermark; written to audit."""
    require_reader(ctx, doc)
    ctx.human_only()
    if doc.file_key is None or doc.status == "purged":
        raise DomainError("invalid-transition", "There is no file to show", 409)
    if download and len((reason or "").strip()) < 5:
        raise DomainError("reason-required", "A reason is required to download", 422)
    await _view_limit(ctx)
    user = await ctx.platform.get_user(ctx.actor)
    watermark = f"{user.name} · {ctx.now:%Y-%m-%d %H:%M} UTC"
    url, expires = filelinks.issue(
        ctx.settings.secret_bytes,
        str(ctx.settings.public_url),
        tenant_id=ctx.tenant_id,
        key=doc.file_key,
        content_type=doc.content_type or "application/octet-stream",
        filename=doc.filename or doc.kind,
        issued_to=ctx.actor,
        now=ctx.now,
        seconds=ctx.settings.file_link_seconds,
        disposition="attachment" if download else "inline",
        watermark=watermark,
    )
    ctx.audit(
        "document.download" if download else "document.view",
        doc.id,
        new_hire_id=doc.new_hire_id,
        reason=(reason or "").strip()[:200] or None,
    )
    return {"url": url, "expires_at": expires, "watermark": watermark}


async def purge_document(ctx: Ctx, doc: Document, reason: str) -> Document:
    """Delete the file now (wrong upload) or on schedule; only the review record remains."""
    row = await ctx.session.get(OrgSettings, ctx.tenant_id)
    if row is not None and row.legal_hold:
        raise DomainError("legal-hold-active", "This data is under legal hold", 409)
    if doc.status == "purged":
        return doc
    if doc.file_key:
        await ctx.vault.delete(doc.file_key)
    ensure("document", doc.status, "purged")
    doc.status, doc.file_key, doc.purged_at = "purged", None, ctx.now
    doc.purge_reason = reason[:200]
    doc.extraction = None
    doc.version += 1
    await ctx.session.flush()
    ctx.audit("document.purge", doc.id, reason=reason[:200])
    return doc


async def delete_early(ctx: Ctx, doc: Document, hire: NewHire, reason: str) -> Document:
    ctx.require_sensitive()
    ctx.human_only()
    if len(reason.strip()) < 5:
        raise DomainError("reason-required", "A reason is required", 422)
    purged = await purge_document(ctx, doc, f"early:{reason.strip()}")
    if doc.kind != "other" and hire.status not in {
        "withdrawn",
        "confirmed",
        "not_confirmed",
        "left",
    }:
        # the person must provide the right file
        ctx.session.add(
            Document(
                id=new_id("doc"),
                tenant_id=ctx.tenant_id,
                new_hire_id=hire.id,
                requirement_id=doc.requirement_id,
                kind=doc.kind,
                title_fa=doc.title_fa,
                title_en=doc.title_en,
                justification=doc.justification,
                sensitivity=doc.sensitivity,
                status="requested",
                requested_at=ctx.now,
                requested_reason="wrong_file",
                retention_days=doc.retention_days,
            )
        )
        await ctx.session.flush()
    await _after_document_change(ctx, hire)
    return purged


async def purge_due(ctx: Ctx) -> int:
    """Daily 03:00: files whose ``purge_at`` passed are deleted (legal hold respected)."""
    row = await ctx.session.get(OrgSettings, ctx.tenant_id)
    if row is not None and row.legal_hold:
        return 0
    due = (
        await ctx.session.scalars(
            select(Document)
            .where(Document.purge_at < ctx.now, Document.purged_at.is_(None))
            .with_for_update(skip_locked=True)
        )
    ).all()
    for doc in due:
        await purge_document(ctx, doc, "retention")
    return len(due)


async def maybe_complete_portal_task(ctx: Ctx, hire: NewHire) -> None:
    """The new hire's "complete your details and documents" task closes itself when done."""
    task = (
        await ctx.session.scalars(
            select(Task).where(
                Task.new_hire_id == hire.id,
                Task.template_task_id == "portal_profile",
                Task.status == "pending",
                Task.active.is_(True),
            )
        )
    ).first()
    if task is None:
        return
    profile = await personal_info_row(ctx, hire.id)
    bank = await ctx.session.get(BankAccount, hire.id)
    waiting = await ctx.session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.new_hire_id == hire.id, Document.status.in_(("requested", "rejected")))
    )
    if profile is not None and bank is not None and not waiting:
        task.status, task.completed_by, task.completed_at = "done", ctx.actor, ctx.now
        task.version += 1
        await lifecycle.check_onboarding_complete(ctx, hire)


def document_view(doc: Document, *, detail: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": doc.id,
        "kind": doc.kind,
        "title_fa": doc.title_fa,
        "title_en": doc.title_en,
        "justification": doc.justification,
        "sensitivity": doc.sensitivity,
        "status": doc.status,
        "requested_at": doc.requested_at,
        "requested_reason": doc.requested_reason,
        "uploaded_at": doc.uploaded_at,
        "reviewed_at": doc.reviewed_at,
        "reviewed_by": doc.reviewed_by,
        "reject_reason": doc.reject_reason,
        "waiver_reason": doc.waiver_reason,
        "purge_at": doc.purge_at,
        "purged_at": doc.purged_at,
        "has_file": doc.file_key is not None,
        "mismatch_count": len(doc.mismatches or []),
        "version": doc.version,
    }
    if detail:
        data.update(
            {
                "filename": doc.filename,
                "content_type": doc.content_type,
                "size": doc.size,
                "sha256": doc.sha256,
                "extraction": doc.extraction,
                "mismatches": doc.mismatches,
            }
        )
    return data


async def readiness_counts(ctx: Ctx, hire_id: str) -> dict[str, int]:
    rows = dict(
        (
            await ctx.session.execute(
                select(Document.status, func.count())
                .where(Document.new_hire_id == hire_id)
                .group_by(Document.status)
            )
        ).all()
    )
    required = sum(int(v) for k, v in rows.items() if k not in {"purged"})
    accepted = int(rows.get("accepted", 0)) + int(rows.get("waived", 0))
    return {
        "required": required,
        "accepted": accepted,
        "missing": int(rows.get("requested", 0)) + int(rows.get("rejected", 0)),
    }
