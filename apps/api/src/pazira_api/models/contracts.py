"""Contract and letter templates (shared Resana base + organisation copies), legal parameters,
contracts, the signing ceremony, change requests, bulk sends and letters."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class ContractTemplate(TimestampMixin, VersionMixin, Base):
    """``tenant_id`` is NULL for Resana's base templates, visible to every organisation."""

    __tablename__ = "contract_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tpl_…
    tenant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    kind: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str] = mapped_column(String(2), default="fa")
    base_template_id: Mapped[str | None] = mapped_column(String(40), default=None)
    applies_to: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = mapped_column(String(80), default=None)


class TemplateVersion(TimestampMixin, VersionMixin, Base):
    __tablename__ = "template_versions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tv_…
    tenant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    template_id: Mapped[str] = mapped_column(String(40), index=True)
    number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    title: Mapped[str] = mapped_column(String(200))
    clauses: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    variables_schema: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    limits: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    guidance: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    base_version_id: Mapped[str | None] = mapped_column(String(40), default=None)
    author_id: Mapped[str | None] = mapped_column(String(80), default=None)
    legal_review: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    review_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    submitted_at: Mapped[datetime | None] = mapped_column(default=None)
    approved_at: Mapped[datetime | None] = mapped_column(default=None)
    approved_by: Mapped[str | None] = mapped_column(String(80), default=None)
    retired_at: Mapped[datetime | None] = mapped_column(default=None)
    valid_from: Mapped[date | None] = mapped_column(Date, default=None)
    snapshot_ok: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (Index("uq_template_version", "template_id", "number", unique=True),)


class TemplateComment(TenantMixin, TimestampMixin, Base):
    __tablename__ = "template_comments"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tcm_…
    version_id: Mapped[str] = mapped_column(String(40), index=True)
    clause_id: Mapped[str | None] = mapped_column(String(80), default=None)
    author_id: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="comment")  # comment | request_changes
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


class LegalParameterSet(TimestampMixin, Base):
    """Yearly legal parameters from Core's labour-law reference pack (global, not per tenant)."""

    __tablename__ = "legal_parameter_sets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # lps_1405_v1
    year: Mapped[int] = mapped_column(Integer, index=True)  # Jalali year
    revision: Mapped[int] = mapped_column(Integer, default=1)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source_ref: Mapped[str] = mapped_column(String(200))
    entered_by: Mapped[str | None] = mapped_column(String(80), default=None)
    reviewed_by: Mapped[str | None] = mapped_column(String(80), default=None)
    effective_from: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Holiday(TimestampMixin, Base):
    """Official holidays (``tenant_id`` NULL) and the organisation's own days off."""

    __tablename__ = "holidays"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # hol_…
    tenant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10), default="official")  # official | org
    source_ref: Mapped[str | None] = mapped_column(String(200), default=None)


class Contract(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "contracts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ctr_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    template_version_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(2), default="fa")
    legal_parameter_set_id: Mapped[str | None] = mapped_column(String(40), default=None)
    variables_cipher: Mapped[str] = mapped_column(Text)
    body_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    validation: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    acknowledged_warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    needs_revalidation: Mapped[bool] = mapped_column(Boolean, default=False)
    pdf_status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|ready|failed
    pdf_file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    certificate_file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    signature_method: Mapped[str] = mapped_column(String(20), default="otp")
    paper_copy: Mapped[bool] = mapped_column(Boolean, default=False)
    term_start: Mapped[date | None] = mapped_column(Date, default=None)
    term_end: Mapped[date | None] = mapped_column(Date, default=None)
    probation_end_date: Mapped[date | None] = mapped_column(Date, default=None)
    allow_extension: Mapped[bool] = mapped_column(Boolean, default=False)
    max_extension_days: Mapped[int] = mapped_column(Integer, default=0)
    signing_deadline: Mapped[date | None] = mapped_column(Date, default=None)
    employer_signatory_id: Mapped[str | None] = mapped_column(String(40), default=None)
    employee_viewed_at: Mapped[datetime | None] = mapped_column(default=None)
    employer_viewed_at: Mapped[datetime | None] = mapped_column(default=None)
    approved_by: Mapped[str | None] = mapped_column(String(80), default=None)
    approved_at: Mapped[datetime | None] = mapped_column(default=None)
    sent_by: Mapped[str | None] = mapped_column(String(80), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    reminders_sent: Mapped[list[str]] = mapped_column(JSONB, default=list)
    last_manual_reminder_at: Mapped[datetime | None] = mapped_column(default=None)
    deadline_notified_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    supersedes_id: Mapped[str | None] = mapped_column(String(40), default=None)
    void_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    bulk_batch_id: Mapped[str | None] = mapped_column(String(40), default=None)
    created_by: Mapped[str] = mapped_column(String(80))

    __table_args__ = (
        Index(
            "uq_contract_active",
            "new_hire_id",
            unique=True,
            postgresql_where=text("status IN ('draft', 'approved', 'sent', 'employee_signed')"),
        ),
    )


class SignatureChallenge(TenantMixin, TimestampMixin, Base):
    __tablename__ = "signature_challenges"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sch_…
    contract_id: Mapped[str] = mapped_column(String(40), index=True)
    purpose: Mapped[str] = mapped_column(String(30), default="contract")  # | equipment
    signer_role: Mapped[str] = mapped_column(String(20))
    signer_user_id: Mapped[str] = mapped_column(String(80))
    document_sha256: Mapped[str] = mapped_column(String(64))
    otp_ref: Mapped[str] = mapped_column(String(80))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20), default="issued")


class SignatureRecord(TenantMixin, TimestampMixin, Base):
    """Append-only signing trail; each record hashes the previous one (tamper evidence)."""

    __tablename__ = "signature_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sig_…
    contract_id: Mapped[str] = mapped_column(String(40), index=True)
    signer_role: Mapped[str] = mapped_column(String(20))
    signer_user_id: Mapped[str | None] = mapped_column(String(80), default=None)
    signer_name: Mapped[str] = mapped_column(String(200))
    mobile_masked: Mapped[str | None] = mapped_column(String(32), default=None)
    method: Mapped[str] = mapped_column(String(20))  # otp | wet_ink_upload
    otp_challenge_id: Mapped[str | None] = mapped_column(String(40), default=None)
    document_sha256: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(300), default=None)
    signed_at: Mapped[datetime]
    evidence_file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    previous_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    record_hash: Mapped[str] = mapped_column(String(64))

    __table_args__ = (Index("uq_signature_role", "contract_id", "signer_role", unique=True),)


class ContractChangeRequest(TenantMixin, TimestampMixin, Base):
    __tablename__ = "contract_change_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ccr_…
    contract_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # request_change | decline
    message_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    resolved_by: Mapped[str | None] = mapped_column(String(80), default=None)
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)
    resolution: Mapped[str | None] = mapped_column(String(20), default=None)


class BulkSendBatch(TenantMixin, TimestampMixin, Base):
    __tablename__ = "bulk_send_batches"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # bsb_…
    contract_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    preview: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    preview_sha256: Mapped[str] = mapped_column(String(64))
    channels: Mapped[list[str]] = mapped_column(JSONB, default=list)
    signing_deadline: Mapped[date | None] = mapped_column(Date, default=None)
    message: Mapped[str | None] = mapped_column(String(300), default=None)
    created_by: Mapped[str] = mapped_column(String(80))
    confirmed_by: Mapped[str | None] = mapped_column(String(80), default=None)
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(20), default="previewed")
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class LetterTemplate(TimestampMixin, VersionMixin, Base):
    """Letters (welcome, probation outcomes, equipment receipt); NULL tenant = Resana base."""

    __tablename__ = "letter_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ltp_…
    tenant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    kind: Mapped[str] = mapped_column(String(30))
    number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="approved")
    author_id: Mapped[str | None] = mapped_column(String(80), default=None)
    legal_review: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)


class Letter(TenantMixin, TimestampMixin, Base):
    __tablename__ = "letters"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ltr_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    letter_template_id: Mapped[str] = mapped_column(String(40))
    body_cipher: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    created_by: Mapped[str] = mapped_column(String(80))
