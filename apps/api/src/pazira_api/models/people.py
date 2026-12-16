"""Organisation settings, signatories, new hires, portal invites and stand-alone offers."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Computed, Date, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, TimestampMixin, VersionMixin
from pazira_api.services.search import SEARCH_EXPRESSION


class SavedHireView(TenantMixin, Base):
    __tablename__ = "saved_hire_views"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[str] = mapped_column(Text)


class OrgSettings(TimestampMixin, VersionMixin, Base):
    """One row per organisation: employer profile and every product setting (§3 "تنظیمات")."""

    __tablename__ = "org_settings"

    tenant_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    employer: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    signing: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    reminders: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    retention: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    probation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    checkins: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    portal: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    calendar: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    onboarding_rules: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    sensitive_readers: Mapped[list[str]] = mapped_column(JSONB, default=list)
    knowledge: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # handbook
    insurance_task_due_day: Mapped[int | None] = mapped_column(Integer, default=None)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    legal_hold_by: Mapped[str | None] = mapped_column(String(80), default=None)


class Signatory(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "signatories"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sgn_…
    user_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(200))
    authority_evidence_file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    valid_until: Mapped[date | None] = mapped_column(Date, default=None)
    sign_order: Mapped[int] = mapped_column(Integer, default=2)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    expiry_warned_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("uq_signatory_user", "tenant_id", "user_id", unique=True),)


class NewHire(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "new_hires"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # nh_…
    resana_user_id: Mapped[str | None] = mapped_column(String(80), default=None, index=True)
    name_fa: Mapped[str] = mapped_column(String(200))
    search_text: Mapped[str] = mapped_column(
        Text, Computed(SEARCH_EXPRESSION, persisted=True), deferred=True
    )
    name_search: Mapped[str] = mapped_column(String(200))
    mobile_cipher: Mapped[str] = mapped_column(Text)
    mobile_key: Mapped[str] = mapped_column(String(64))
    mobile_masked: Mapped[str] = mapped_column(String(32))
    email_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    position_title: Mapped[str] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(120), default=None)
    workplace_id: Mapped[str | None] = mapped_column(String(40), default=None)
    location: Mapped[str | None] = mapped_column(String(120), default=None)
    employment_kind: Mapped[str] = mapped_column(String(20), default="temporary")
    manager_user_id: Mapped[str | None] = mapped_column(String(80), default=None, index=True)
    buddy_user_id: Mapped[str | None] = mapped_column(String(80), default=None, index=True)
    start_date: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    source_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    readiness: Mapped[str] = mapped_column(String(10), default="blocked")
    readiness_gaps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    probation_end_date: Mapped[date | None] = mapped_column(Date, default=None)
    onboarding_template_id: Mapped[str | None] = mapped_column(String(40), default=None)
    employee_code: Mapped[str | None] = mapped_column(String(40), default=None)
    language: Mapped[str] = mapped_column(String(2), default="fa")
    national_id_bidx: Mapped[str | None] = mapped_column(String(64), default=None)
    withdrawal: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    withdrawn_from: Mapped[str | None] = mapped_column(String(20), default=None)
    left: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    consent_grant_id: Mapped[str | None] = mapped_column(String(80), default=None)
    consented_at: Mapped[datetime | None] = mapped_column(default=None)
    consent_revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    invited_at: Mapped[datetime | None] = mapped_column(default=None)
    claimed_at: Mapped[datetime | None] = mapped_column(default=None)
    offer_accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    contract_signed_at: Mapped[datetime | None] = mapped_column(default=None)
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(default=None)
    probation_ended_at: Mapped[datetime | None] = mapped_column(default=None)
    exported_at: Mapped[datetime | None] = mapped_column(default=None)
    created_by: Mapped[str | None] = mapped_column(String(80), default=None)

    __table_args__ = (
        Index(
            "uq_new_hire_open_mobile",
            "tenant_id",
            "mobile_key",
            unique=True,
            postgresql_where=text(
                "status NOT IN ('withdrawn', 'confirmed', 'not_confirmed', 'left')"
            ),
        ),
        Index("ix_new_hire_board", "tenant_id", "status", "start_date"),
        Index("ix_new_hire_national_id", "tenant_id", "national_id_bidx"),
    )


class PortalInvite(TenantMixin, TimestampMixin, Base):
    """One-time invite link to the portal; only the hash of the code is stored."""

    __tablename__ = "portal_invites"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # inv_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    claimed_at: Mapped[datetime | None] = mapped_column(default=None)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    created_by: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(20), default="invite")


class Offer(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "offers"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ofr_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    compensation_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    conditions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    document_file_key: Mapped[str | None] = mapped_column(String(300), default=None)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    sent_by: Mapped[str | None] = mapped_column(String(80), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    responded_at: Mapped[datetime | None] = mapped_column(default=None)
    decline_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    withdraw_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    created_by: Mapped[str] = mapped_column(String(80))

    __table_args__ = (
        Index(
            "uq_offer_open",
            "new_hire_id",
            unique=True,
            postgresql_where=text("status IN ('draft', 'sent')"),
        ),
    )
