"""Personnel file ZIP for archiving or an HRIS, and asynchronous exports (product doc §3
"پرونده‌ی نیرو"): contract PDF and signing trail, JSON/CSV data, documents that are not purged,
the equipment receipt and the probation decision. The sensitive part only for named readers, with
a mandatory reason; every export is audited and its file is deleted after 24 hours.
"""

import csv
import io
import json
import zipfile
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from pazira_api import filelinks
from pazira_api.domain.lifecycle import DomainError
from pazira_api.errors import Problem
from pazira_api.ids import new_id
from pazira_api.models import (
    BankAccount,
    Contract,
    Document,
    EquipmentItem,
    ExportJob,
    Letter,
    NewHire,
    PersonalInfo,
    ProbationReview,
    Task,
)
from pazira_api.services import contracts, lifecycle, reports
from pazira_api.services.context import Ctx

LINK_SECONDS = 15 * 60
FILE_TTL = timedelta(hours=24)
MAX_CONCURRENT = 2


def _json(data: Any) -> str:
    def default(value: Any) -> str:
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        return str(value)

    return json.dumps(data, ensure_ascii=False, indent=2, default=default)


async def personnel_file(ctx: Ctx, hire: NewHire, *, include_sensitive: bool) -> bytes:
    """Build the ZIP in memory (a file is a few MB at most: 30 documents of 10 MB is the cap)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "new_hire.json",
            _json(
                {
                    "id": hire.id,
                    "name_fa": hire.name_fa,
                    "position_title": hire.position_title,
                    "department": hire.department,
                    "employment_kind": hire.employment_kind,
                    "start_date": hire.start_date,
                    "status": hire.status,
                    "manager_user_id": hire.manager_user_id,
                    "probation_end_date": hire.probation_end_date,
                    "source": hire.source,
                    "source_ref": hire.source_ref,
                    "mobile": ctx.dec(hire.mobile_cipher)
                    if include_sensitive
                    else hire.mobile_masked,
                }
            ),
        )
        info = await ctx.session.get(PersonalInfo, hire.id)
        if info is not None:
            archive.writestr(
                "personal_info.json",
                ctx.dec(info.data_cipher) if include_sensitive else _json(info.masked),
            )
        bank = await ctx.session.get(BankAccount, hire.id)
        if bank is not None:
            archive.writestr(
                "bank_account.json",
                _json(
                    {
                        "sheba": ctx.dec(bank.sheba_cipher)
                        if include_sensitive
                        else bank.sheba_masked,
                        "bank_name": bank.bank_name,
                    }
                ),
            )
        for contract in (
            await ctx.session.scalars(
                select(Contract).where(
                    Contract.new_hire_id == hire.id,
                    Contract.status.in_(("completed", "superseded")),
                )
            )
        ).all():
            folder = f"contracts/{contract.id}"
            if contract.pdf_file_key:
                archive.writestr(
                    f"{folder}/contract.pdf",
                    await ctx.vault.get(ctx.tenant_id, contract.pdf_file_key),
                )
            if contract.certificate_file_key:
                archive.writestr(
                    f"{folder}/certificate.pdf",
                    await ctx.vault.get(ctx.tenant_id, contract.certificate_file_key),
                )
            archive.writestr(
                f"{folder}/audit_trail.json", _json(await contracts.audit_trail(ctx, contract))
            )
        documents = (
            await ctx.session.scalars(select(Document).where(Document.new_hire_id == hire.id))
        ).all()
        archive.writestr(
            "documents.json",
            _json(
                [
                    {
                        "kind": d.kind,
                        "title": d.title_fa,
                        "status": d.status,
                        "reviewed_at": d.reviewed_at,
                        "reviewed_by": d.reviewed_by,
                        "purged_at": d.purged_at,
                    }
                    for d in documents
                ]
            ),
        )
        for doc in documents:
            if (
                doc.file_key
                and doc.status != "purged"
                and (include_sensitive or doc.sensitivity == "normal")
            ):
                extension = {"application/pdf": "pdf", "image/png": "png"}.get(
                    doc.content_type or "", "jpg"
                )
                archive.writestr(
                    f"documents/{doc.kind}-{doc.id}.{extension}",
                    await ctx.vault.get(ctx.tenant_id, doc.file_key),
                )
        items = (
            await ctx.session.scalars(
                select(EquipmentItem).where(EquipmentItem.new_hire_id == hire.id)
            )
        ).all()
        archive.writestr(
            "equipment.json",
            _json(
                [
                    {
                        "kind": i.kind,
                        "description": i.description,
                        "serial_no": i.serial_no,
                        "status": i.status,
                        "handed_over_at": i.handed_over_at,
                        "acknowledged_at": i.acknowledged_at,
                        "ack_method": i.ack_method,
                    }
                    for i in items
                ]
            ),
        )
        for letter in (
            await ctx.session.scalars(select(Letter).where(Letter.new_hire_id == hire.id))
        ).all():
            if letter.file_key:
                archive.writestr(
                    f"letters/{letter.kind}-{letter.id}.pdf",
                    await ctx.vault.get(ctx.tenant_id, letter.file_key),
                )
        review = (
            await ctx.session.scalars(
                select(ProbationReview).where(
                    ProbationReview.new_hire_id == hire.id, ProbationReview.decided_at.is_not(None)
                )
            )
        ).first()
        if review is not None:
            archive.writestr(
                "probation_decision.json",
                _json(
                    {
                        "decision": review.decision,
                        "decided_at": review.decided_at,
                        "decided_by": review.decided_by,
                        "due_date": review.due_date,
                    }
                ),
            )
        tasks = (await ctx.session.scalars(select(Task).where(Task.new_hire_id == hire.id))).all()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["title", "owner_role", "status", "due_date", "completed_at"])
        for task in tasks:
            writer.writerow(
                [task.title_fa, task.owner_role, task.status, task.due_date, task.completed_at]
            )
        archive.writestr("tasks.csv", "﻿" + out.getvalue())
        archive.writestr(
            "manifest.json",
            _json(
                {
                    "generated_at": ctx.now,
                    "generated_by": ctx.actor,
                    "new_hire_id": hire.id,
                    "include_sensitive": include_sensitive,
                    "product": "pazira",
                }
            ),
        )
    return buffer.getvalue()


def _require_export(ctx: Ctx, include_sensitive: bool, reason: str | None) -> None:
    ctx.require_hr() if not include_sensitive else ctx.require_sensitive()
    if include_sensitive:
        ctx.human_only()
        if len((reason or "").strip()) < 5:
            raise DomainError("reason-required", "A reason is required for the sensitive part", 422)


async def export_one(
    ctx: Ctx, hire: NewHire, *, include_sensitive: bool, reason: str | None
) -> bytes:
    _require_export(ctx, include_sensitive, reason)
    content = await personnel_file(ctx, hire, include_sensitive=include_sensitive)
    hire.exported_at = ctx.now
    ctx.audit(
        "new_hire.export",
        hire.id,
        include_sensitive=include_sensitive,
        reason=(reason or "").strip()[:200] or None,
    )
    return content


async def create_job(ctx: Ctx, data: dict[str, Any]) -> ExportJob:
    include_sensitive = bool(data.get("include_sensitive", False))
    reason = data.get("reason")
    _require_export(ctx, include_sensitive, reason)
    kind = str(data.get("kind"))
    if kind not in {"bulk_personnel_files", "report"}:
        raise DomainError("validation-error", "Unknown export kind", 422, field="kind")
    if kind == "report" and data.get("report_name") not in reports.REPORTS:
        raise DomainError("validation-error", "Unknown report", 422, field="report_name")
    running = await ctx.session.scalar(
        select(func.count())
        .select_from(ExportJob)
        .where(ExportJob.status.in_(("queued", "running")))
    )
    if int(running or 0) >= MAX_CONCURRENT:
        raise Problem(429, "rate-limited", "Two exports at a time", retry_after=60)
    ids = [str(i) for i in data.get("new_hire_ids", [])][:500]
    job = ExportJob(
        id=new_id("exp"),
        tenant_id=ctx.tenant_id,
        kind=kind,
        new_hire_ids=ids,
        report_name=data.get("report_name"),
        include_sensitive=include_sensitive,
        reason=(reason or "").strip()[:500] or None,
        status="queued",
        requested_by=ctx.actor,
    )
    ctx.session.add(job)
    await ctx.session.flush()
    ctx.audit("export.create", job.id, kind=kind, include_sensitive=include_sensitive)
    return job


async def run_job(ctx: Ctx, job: ExportJob) -> ExportJob:
    """Worker side: build the file, keep it encrypted for 24 hours."""
    job.status = "running"
    try:
        if job.kind == "report":
            report = await reports.build(ctx, str(job.report_name), {})
            content = reports.to_csv(report).encode("utf-8-sig")
            name, content_type = f"{job.report_name}.csv", "text/csv"
        else:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
                for hire_id in job.new_hire_ids:
                    hire = await lifecycle.get_hire(ctx, hire_id)
                    archive.writestr(
                        f"{hire.id}.zip",
                        await personnel_file(ctx, hire, include_sensitive=job.include_sensitive),
                    )
                    hire.exported_at = ctx.now
            content, name, content_type = (
                buffer.getvalue(),
                "personnel-files.zip",
                "application/zip",
            )
    except Problem as exc:
        job.status, job.error = "failed", exc.slug
        return job
    key = f"{ctx.tenant_id}/exports/{job.id}/{name}"
    await ctx.vault.put(ctx.tenant_id, key, content, content_type)
    job.file_key, job.expires_at, job.status = key, ctx.now + FILE_TTL, "completed"
    return job


async def get_job(ctx: Ctx, job_id: str) -> tuple[ExportJob, dict[str, Any] | None]:
    job = (await ctx.session.scalars(select(ExportJob).where(ExportJob.id == job_id))).first()
    if job is None or job.requested_by != ctx.actor:
        raise Problem(404, "not-found", "Not found")
    link = None
    if job.status == "completed" and job.file_key and job.expires_at and job.expires_at > ctx.now:
        url, expires = filelinks.issue(
            ctx.settings.secret_bytes,
            str(ctx.settings.public_url),
            tenant_id=ctx.tenant_id,
            key=job.file_key,
            content_type="application/zip" if job.file_key.endswith(".zip") else "text/csv",
            filename=job.file_key.rsplit("/", 1)[-1],
            issued_to=ctx.actor,
            now=ctx.now,
            seconds=LINK_SECONDS,
            disposition="attachment",
        )
        link = {"url": url, "expires_at": expires}
    return job, link


async def purge_expired(ctx: Ctx) -> int:
    """Hourly: export files are deleted 24 hours after they were made."""
    jobs = (
        await ctx.session.scalars(
            select(ExportJob).where(ExportJob.file_key.is_not(None), ExportJob.expires_at < ctx.now)
        )
    ).all()
    for job in jobs:
        await ctx.vault.delete(job.file_key or "")
        job.file_key, job.status = None, "expired"
    return len(jobs)


__all__ = ["NewHire"]
