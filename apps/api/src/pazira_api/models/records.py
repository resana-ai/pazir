"""Personal data (encrypted), bank accounts, document requirements, documents and uploads."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, Index, Integer, LargeBinary, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class PersonalInfo(TenantMixin, TimestampMixin, VersionMixin, Base):
    """All fields encrypted with the tenant key; only masked forms are stored in clear."""

    __tablename__ = "personal_infos"

    new_hire_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    data_cipher: Mapped[str] = mapped_column(Text)
    masked: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    national_id_bidx: Mapped[str | None] = mapped_column(String(64), default=None)
    corrections_requested: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    submitted_at: Mapped[datetime | None] = mapped_column(default=None)


class BankAccount(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "bank_accounts"

    new_hire_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    sheba_cipher: Mapped[str] = mapped_column(Text)
    sheba_masked: Mapped[str] = mapped_column(String(40))
    bank_code: Mapped[str | None] = mapped_column(String(3), default=None)
    bank_name: Mapped[str | None] = mapped_column(String(120), default=None)
    holder_name_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    verification: Mapped[str] = mapped_column(String(20), default="format")


class DocumentRequirement(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "document_requirements"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # drq_…
    kind: Mapped[str] = mapped_column(String(40))
    title_fa: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str] = mapped_column(String(200))
    justification: Mapped[str] = mapped_column(Text, default="")
    applies_to: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    sensitivity: Mapped[str] = mapped_column(String(10), default="normal")
    extraction_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (Index("uq_requirement_kind", "tenant_id", "kind", unique=True),)


class Document(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # doc_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    requirement_id: Mapped[str | None] = mapped_column(String(40), default=None)
    kind: Mapped[str] = mapped_column(String(40))
    title_fa: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str] = mapped_column(String(200))
    justification: Mapped[str] = mapped_column(Text, default="")
    sensitivity: Mapped[str] = mapped_column(String(10), default="normal")
    status: Mapped[str] = mapped_column(String(20), default="requested")
    file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    filename: Mapped[str | None] = mapped_column(String(200), default=None)
    content_type: Mapped[str | None] = mapped_column(String(80), default=None)
    size: Mapped[int | None] = mapped_column(Integer, default=None)
    sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    extraction: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    extraction_confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    mismatches: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    reject_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    waiver_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    requested_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    requested_at: Mapped[datetime]
    uploaded_at: Mapped[datetime | None] = mapped_column(default=None)
    reviewed_by: Mapped[str | None] = mapped_column(String(80), default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    purge_at: Mapped[datetime | None] = mapped_column(default=None)
    purged_at: Mapped[datetime | None] = mapped_column(default=None)
    purge_reason: Mapped[str | None] = mapped_column(String(200), default=None)

    __table_args__ = (
        Index(
            "uq_document_active_kind",
            "new_hire_id",
            "kind",
            unique=True,
            postgresql_where=text("status NOT IN ('purged') AND kind <> 'other'"),
        ),
        Index("ix_document_purge", "purge_at", postgresql_where=text("purged_at IS NULL")),
    )


class Upload(TenantMixin, TimestampMixin, Base):
    """Resumable upload of one file in 1 MB chunks (weak mobile networks)."""

    __tablename__ = "uploads"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # upl_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(40), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    chunk_size: Mapped[int] = mapped_column(Integer)
    chunks_total: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | completed | failed
    expires_at: Mapped[datetime]


class UploadChunk(TenantMixin, Base):
    __tablename__ = "upload_chunks"

    upload_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    index: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
