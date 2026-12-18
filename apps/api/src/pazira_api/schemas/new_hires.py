"""Request and response bodies of ``/v1/new-hires`` and ``/v1/drafts``."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pazira_api.schemas.common import Id, PlausibleDate

EmploymentKind = Literal["temporary", "permanent", "part_time", "probation"]
Status = Literal[
    "draft",
    "invited",
    "offer_accepted",
    "contract_signed",
    "preboarding",
    "onboarding",
    "probation",
    "confirmed",
    "not_confirmed",
    "left",
    "withdrawn",
]
Readiness = Literal["ready", "at_risk", "blocked"]


Channel = Literal["sms", "email"]


def both_channels() -> list[Channel]:
    return ["sms", "email"]


class SourceRef(BaseModel):
    product: str = Field(max_length=20)
    ref_id: str = Field(max_length=80)


class NewHireCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_fa: str = Field(min_length=2, max_length=200, examples=["نیلوفر رضایی"])
    mobile: str = Field(min_length=7, max_length=30, examples=["0913 123 4567"])
    email: str | None = Field(None, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    position_title: str = Field(min_length=1, max_length=200, examples=["حسابدار ارشد"])
    department: str | None = Field(None, max_length=120)
    workplace_id: str | None = Field(None, max_length=40)
    location: str | None = Field(None, max_length=120)
    start_date: PlausibleDate = Field(examples=["2026-10-24"])
    employment_kind: EmploymentKind = "temporary"
    manager_user_id: str | None = Field(None, max_length=80)
    buddy_user_id: str | None = Field(None, max_length=80)
    employee_code: str | None = Field(None, max_length=40)
    language: Literal["fa", "en"] = "fa"
    onboarding_template_id: str | None = Field(None, max_length=40)


class NewHirePatch(BaseModel):
    """Start date, manager and buddy can always change (due dates and owners are recomputed);
    name, mobile, email and kind only while the person is a draft."""

    model_config = ConfigDict(extra="forbid")

    start_date: PlausibleDate | None = None
    manager_user_id: str | None = Field(None, max_length=80)
    buddy_user_id: str | None = Field(None, max_length=80)
    department: str | None = Field(None, max_length=120)
    workplace_id: str | None = Field(None, max_length=40)
    position_title: str | None = Field(None, min_length=1, max_length=200)
    employee_code: str | None = Field(None, max_length=40)
    language: Literal["fa", "en"] | None = None
    name_fa: str | None = Field(None, min_length=2, max_length=200)
    mobile: str | None = Field(None, min_length=7, max_length=30)
    email: str | None = Field(None, max_length=200)
    employment_kind: EmploymentKind | None = None


class HireWarning(BaseModel):
    code: str
    detail: str | None = None


class NewHireOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: Status
    name_fa: str
    mobile_masked: str | None = None
    position_title: str
    department: str | None = None
    workplace_id: str | None = None
    location: str | None = None
    start_date: date
    employment_kind: EmploymentKind
    manager_user_id: str | None = None
    buddy_user_id: str | None = None
    source: str
    source_ref: dict[str, Any] | None = None
    needs_review: bool = False
    readiness: Readiness
    readiness_gaps: list[dict[str, Any]] = []
    probation_end_date: date | None = None
    onboarding_template_id: str | None = None
    employee_code: str | None = None
    language: Literal["fa", "en"] = "fa"
    resana_user_id: str | None = None
    invited_at: datetime | None = None
    claimed_at: datetime | None = None
    consented_at: datetime | None = None
    offer_accepted_at: datetime | None = None
    contract_signed_at: datetime | None = None
    started_at: datetime | None = None
    onboarding_completed_at: datetime | None = None
    withdrawal: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
    version: int
    warnings: list[HireWarning] = []


class BuddyView(BaseModel):
    """What a buddy sees: name, team, start date (and the first week elsewhere)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name_fa: str
    position_title: str
    department: str | None = None
    start_date: date
    status: Status


class NewHirePage(BaseModel):
    items: list[NewHireOut]
    next_cursor: str | None = None
    total: int | None = None


class InviteIn(BaseModel):
    channels: list[Channel] = Field(default_factory=both_channels, max_length=2)


class InviteOut(BaseModel):
    invite_expires_at: datetime
    portal_link: str


class WithdrawIn(BaseModel):
    reason: Literal[
        "offer_declined", "contract_declined", "no_show", "candidate_withdrew", "employer_cancelled"
    ]
    note: str | None = Field(None, max_length=500)


class ConfirmIn(BaseModel):
    onboarding_template_id: str | None = Field(None, max_length=40)


class LeftIn(BaseModel):
    left_on: PlausibleDate
    reason_category: Literal["resigned", "terminated", "mutual", "other"]


class BulkIn(BaseModel):
    new_hire_ids: list[Id] = Field(min_length=1, max_length=200)
    action: Literal["confirm", "apply_template", "invite", "change_start_date"]
    onboarding_template_id: str | None = Field(None, max_length=40)
    start_date: PlausibleDate | None = None


class BulkResult(BaseModel):
    new_hire_id: str
    ok: bool
    error: str | None = None


class BulkOut(BaseModel):
    results: list[BulkResult]


class ImportRow(BaseModel):
    row: int
    ok: bool
    errors: list[str]
    name: str | None = None


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    dry_run: bool
    rows_total: int
    rows_ok: int
    rows_failed: int
    report: list[ImportRow]
    created_new_hire_ids: list[str]
    status: str
    created_at: datetime


class TimelineItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    at: datetime
    kind: str


class Timeline(BaseModel):
    items: list[TimelineItem]


class ReadinessOut(BaseModel):
    new_hire_id: str
    readiness: Readiness
    gaps: list[dict[str, Any]]
    start_date: date
    status: Status
    contract_status: str | None = None
    documents: dict[str, int]
    tasks: dict[str, int]


class DraftsOut(BaseModel):
    count: int
    items: list[NewHireOut]


class TeamItem(BaseModel):
    user_id: str = Field(max_length=80)
    role: str = Field("", max_length=120)
    intro: str | None = Field(None, max_length=300)


class TeamIn(BaseModel):
    items: list[TeamItem] = Field(max_length=12)


class TeamOut(BaseModel):
    items: list[TeamItem]


class ApplyTemplateIn(BaseModel):
    onboarding_template_id: str = Field(max_length=40)
    dry_run: bool = True


class ApplyTemplateOut(BaseModel):
    template_id: str
    add: list[dict[str, Any]]
    keep: list[dict[str, Any]]
    cancel: list[dict[str, Any]]
