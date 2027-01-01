"""Onboarding templates, tasks, equipment, first-week agenda, check-ins and probation reviews."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pazira_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class OnboardingTemplate(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "onboarding_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # otpl_…
    name: Mapped[str] = mapped_column(String(200))
    applies_to: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    tasks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = mapped_column(String(80), default=None)


class Task(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tsk_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    template_task_id: Mapped[str | None] = mapped_column(String(80), default=None)
    kind: Mapped[str] = mapped_column(String(30), default="generic")
    source: Mapped[str] = mapped_column(String(30), default="template")
    title_fa: Mapped[str] = mapped_column(String(300))
    title_en: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    owner_role: Mapped[str] = mapped_column(String(20))
    assignee_user_id: Mapped[str | None] = mapped_column(String(80), default=None)
    gate: Mapped[str] = mapped_column(String(20), default="contract_signed")
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    due_date: Mapped[date | None] = mapped_column(Date, default=None)
    due_date_fixed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    depends_on: Mapped[list[str]] = mapped_column(JSONB, default=list)
    access_items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    checklist: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    unassigned_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_by: Mapped[str | None] = mapped_column(String(80), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    skip_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    origin_checkin_id: Mapped[str | None] = mapped_column(String(40), default=None)
    created_by: Mapped[str | None] = mapped_column(String(80), default=None)

    __table_args__ = (
        Index(
            "uq_task_template",
            "new_hire_id",
            "template_task_id",
            unique=True,
            postgresql_where=text("template_task_id IS NOT NULL AND status <> 'cancelled'"),
        ),
        Index("ix_task_mine", "assignee_user_id", "status", "due_date"),
    )


class EquipmentItem(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "equipment_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # eqp_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(300))
    serial_no: Mapped[str | None] = mapped_column(String(120), default=None)
    high_value: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="planned")
    handed_over_by: Mapped[str | None] = mapped_column(String(80), default=None)
    handed_over_at: Mapped[datetime | None] = mapped_column(default=None)
    acknowledged_at: Mapped[datetime | None] = mapped_column(default=None)
    ack_method: Mapped[str | None] = mapped_column(String(10), default=None)
    ack_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)


class AgendaItem(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "agenda_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # agd_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None] = mapped_column(default=None)
    title: Mapped[str] = mapped_column(String(200))
    place: Mapped[str | None] = mapped_column(String(300), default=None)
    meeting_url: Mapped[str | None] = mapped_column(String(500), default=None)
    with_user_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    calendar_event_id: Mapped[str | None] = mapped_column(String(120), default=None)
    published_at: Mapped[datetime | None] = mapped_column(default=None)


class TeamIntro(TenantMixin, TimestampMixin, Base):
    """Teammates the manager chose to introduce on the new hire's "team" page."""

    __tablename__ = "team_intros"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tmi_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(120))
    intro: Mapped[str | None] = mapped_column(String(300), default=None)


class CheckInTemplate(TimestampMixin, Base):
    """Versioned questions per milestone and audience; NULL tenant = Pazira's defaults."""

    __tablename__ = "checkin_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ctq_…
    tenant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    milestone: Mapped[str] = mapped_column(String(10))
    audience: Mapped[str] = mapped_column(String(10))  # new_hire | manager
    number: Mapped[int] = mapped_column(Integer, default=1)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class CheckIn(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "check_ins"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # chk_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    milestone: Mapped[str] = mapped_column(String(10))
    respondent: Mapped[str] = mapped_column(String(10))  # new_hire | manager
    respondent_user_id: Mapped[str | None] = mapped_column(String(80), default=None)
    template_id: Mapped[str] = mapped_column(String(40))
    opens_on: Mapped[date] = mapped_column(Date)
    closes_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|answered|closed
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    free_text_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    share_with_manager: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime | None] = mapped_column(default=None)
    reminded_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("uq_checkin", "new_hire_id", "milestone", "respondent", unique=True),)


class ProbationReview(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "probation_reviews"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # prb_…
    new_hire_id: Mapped[str] = mapped_column(String(40), index=True)
    contract_id: Mapped[str] = mapped_column(String(40))
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    form: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    recommendation: Mapped[str | None] = mapped_column(String(20), default=None)
    recommended_by: Mapped[str | None] = mapped_column(String(80), default=None)
    votes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    decision: Mapped[str | None] = mapped_column(String(20), default=None)
    decision_note_cipher: Mapped[str | None] = mapped_column(Text, default=None)
    decided_by: Mapped[list[str]] = mapped_column(JSONB, default=list)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    extension_until: Mapped[date | None] = mapped_column(Date, default=None)
    alerts_sent: Mapped[list[str]] = mapped_column(JSONB, default=list)
    letter_id: Mapped[str | None] = mapped_column(String(40), default=None)

    __table_args__ = (
        Index(
            "uq_probation_review",
            "new_hire_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
    )
