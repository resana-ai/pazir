"""Background machinery: journey timers, import/export jobs, ICS feeds, DSR log, usage reports."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, TimestampMixin


class JourneyTimer(TenantMixin, TimestampMixin, Base):
    """A durable timer of one new hire's journey; the key makes (re)planning idempotent."""

    __tablename__ = "journey_timers"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tmr_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(40))
    due_at: Mapped[datetime]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    fired_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("ix_timer_due", "status", "due_at"),)


class ImportJob(TenantMixin, TimestampMixin, Base):
    __tablename__ = "import_jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # imp_…
    filename: Mapped[str] = mapped_column(String(200))
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True)
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_failed: Mapped[int] = mapped_column(Integer, default=0)
    report: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    created_new_hire_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    created_by: Mapped[str] = mapped_column(String(80))


class ExportJob(TenantMixin, TimestampMixin, Base):
    __tablename__ = "export_jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # exp_…
    kind: Mapped[str] = mapped_column(String(30))  # personnel_file | bulk_personnel_files | report
    new_hire_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    report_name: Mapped[str | None] = mapped_column(String(40), default=None)
    include_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str | None] = mapped_column(String(500), default=None)
    file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    error: Mapped[str | None] = mapped_column(Text, default=None)
    requested_by: Mapped[str] = mapped_column(String(80))


class IcsFeed(TenantMixin, TimestampMixin, Base):
    __tablename__ = "ics_feeds"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ics_…
    user_id: Mapped[str] = mapped_column(String(80), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)


class DsrRecord(TimestampMixin, Base):
    """What Pazira did for a data subject request (ops can look it up; no personal data)."""

    __tablename__ = "dsr_records"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # Core's dsr id
    kind: Mapped[str] = mapped_column(String(20))  # export | erase
    subject_user_id: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20))
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    export_file_key: Mapped[str | None] = mapped_column(String(300), default=None)


class UsageReport(TenantMixin, TimestampMixin, Base):
    __tablename__ = "usage_reports"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # tenant:metric:day
    day: Mapped[date] = mapped_column(Date)
    metric: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
