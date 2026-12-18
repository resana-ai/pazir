"""Bodies of documents, personal information, bank account, tasks, equipment and agenda."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pazira_api.schemas.common import Id, LinkHost, PlausibleDate, PlausibleDatetime

MeetingUrl = Annotated[str, Field(max_length=500, pattern=r"^https://"), LinkHost]
DocumentStatus = Literal["requested", "uploaded", "accepted", "rejected", "waived", "purged"]


class DocumentOut(BaseModel):
    id: str
    kind: str
    title_fa: str
    title_en: str
    justification: str
    sensitivity: Literal["normal", "high"]
    status: DocumentStatus
    requested_at: datetime
    requested_reason: str | None = None
    uploaded_at: datetime | None = None
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
    reject_reason: str | None = None
    waiver_reason: str | None = None
    purge_at: datetime | None = None
    purged_at: datetime | None = None
    has_file: bool
    mismatch_count: int
    version: int
    filename: str | None = None
    content_type: str | None = None
    size: int | None = None
    sha256: str | None = None
    extraction: dict[str, Any] | None = None
    mismatches: list[dict[str, Any]] | None = None
    open_upload: dict[str, Any] | None = None


class DocumentList(BaseModel):
    items: list[DocumentOut]


class DocumentRequestIn(BaseModel):
    kind: str = Field("other", max_length=40)
    reason: str = Field(min_length=5, max_length=500)
    title_fa: str | None = Field(None, max_length=200)
    title_en: str | None = Field(None, max_length=200)


class ReviewIn(BaseModel):
    decision: Literal["accept", "reject"]
    reason: str | None = Field(None, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class OptionalReason(BaseModel):
    reason: str | None = Field(None, max_length=500)


class PersonalInfoOut(BaseModel):
    submitted: bool
    submitted_at: datetime | None = None
    fields: dict[str, Any] | None = None
    purposes: dict[str, dict[str, str]]
    corrections_requested: list[dict[str, Any]]
    version: int | None = None


class CorrectionIn(BaseModel):
    fields: list[str] = Field(min_length=1, max_length=8)
    message: str = Field("", max_length=500)


class BankAccountOut(BaseModel):
    submitted: bool
    sheba_masked: str | None = None
    bank_code: str | None = None
    bank_name: str | None = None
    verification: str | None = None
    sheba: str | None = None
    holder_name: str | None = None


# --- onboarding ----------------------------------------------------------------------------------


class TemplateTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40, pattern=r"^[a-z0-9_]{1,40}$")
    title_fa: str = Field(min_length=1, max_length=300)
    title_en: str | None = Field(None, max_length=300)
    kind: Literal["generic", "equipment", "account_access", "document", "meeting", "follow_up"] = (
        "generic"
    )
    owner_role: Literal["hr", "it", "manager", "buddy", "new_hire"] = "hr"
    gate: Literal["offer_accepted", "contract_signed"] = "contract_signed"
    offset_days: int = Field(0, ge=-60, le=120)
    required: bool = True
    depends_on: list[str] = Field(default_factory=list, max_length=10)
    access_items: list[str] = Field(default_factory=list, max_length=20)


class AppliesTo(BaseModel):
    departments: list[str] = Field(default_factory=list, max_length=50)
    workplaces: list[str] = Field(default_factory=list, max_length=50)
    contract_kinds: list[str] = Field(default_factory=list, max_length=4)
    titles: list[str] = Field(default_factory=list, max_length=50)


class OnboardingTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    applies_to: AppliesTo = Field(default_factory=AppliesTo)
    is_default: bool = False
    tasks: list[TemplateTask] = Field(default_factory=list, max_length=60)


class OnboardingTemplatePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=200)
    applies_to: AppliesTo | None = None
    is_default: bool | None = None
    tasks: list[TemplateTask] | None = Field(None, max_length=60)


class OnboardingTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    applies_to: dict[str, Any]
    is_default: bool
    tasks: list[dict[str, Any]]
    created_at: datetime
    version: int


class OnboardingTemplateList(BaseModel):
    items: list[OnboardingTemplateOut]


class DuplicateIn(BaseModel):
    name: str | None = Field(None, max_length=200)


class NewHireBrief(BaseModel):
    id: str
    name_fa: str
    position_title: str
    start_date: date


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    new_hire_id: str
    template_task_id: str | None = None
    kind: str
    source: str
    title_fa: str
    title_en: str
    notes: str | None = None
    owner_role: str
    assignee_user_id: str | None = None
    gate: str
    active: bool
    due_date: date | None = None
    required: bool
    depends_on: list[str]
    access_items: list[dict[str, Any]]
    checklist: list[str]
    status: Literal["pending", "done", "skipped", "cancelled"]
    escalation_level: int
    unassigned_fallback: bool
    completed_by: str | None = None
    completed_at: datetime | None = None
    skip_reason: str | None = None
    origin_checkin_id: str | None = None
    created_at: datetime
    version: int
    new_hire: NewHireBrief | None = None


class TaskPage(BaseModel):
    total: int | None = None
    items: list[TaskOut]
    next_cursor: str | None = None


class AccessItem(BaseModel):
    name: str = Field(max_length=80)
    done: bool


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "done", "skipped"] | None = None
    skip_reason: str | None = Field(None, max_length=500)
    assignee_user_id: str | None = Field(None, max_length=80)
    due_date: PlausibleDate | None = None
    notes: str | None = Field(None, max_length=2000)
    access_items: list[AccessItem] | None = Field(None, max_length=20)


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title_fa: str = Field(min_length=1, max_length=300)
    title_en: str | None = Field(None, max_length=300)
    owner_role: Literal["hr", "it", "manager", "buddy", "new_hire"] = "hr"
    assignee_user_id: str | None = Field(None, max_length=80)
    due_date: PlausibleDate | None = None
    required: bool = False
    notes: str | None = Field(None, max_length=2000)


class TaskBulkIn(BaseModel):
    task_ids: list[Id] = Field(min_length=1, max_length=200)
    action: Literal["done", "assign"]
    assignee_user_id: str | None = Field(None, max_length=80)


class TaskBulkResult(BaseModel):
    task_id: str
    ok: bool
    error: str | None = None


class TaskBulkOut(BaseModel):
    results: list[TaskBulkResult]


class FeedOut(BaseModel):
    url: str


class EquipmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["laptop", "phone", "sim_card", "access_card", "uniform", "other"]
    description: str = Field(min_length=1, max_length=300)
    serial_no: str | None = Field(None, max_length=120)
    high_value: bool | None = None


class EquipmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["planned", "ready", "handed_over"] | None = None
    description: str | None = Field(None, min_length=1, max_length=300)
    serial_no: str | None = Field(None, max_length=120)
    high_value: bool | None = None


class EquipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    new_hire_id: str
    kind: str
    description: str
    serial_no: str | None = None
    high_value: bool
    status: str
    handed_over_at: datetime | None = None
    acknowledged_at: datetime | None = None
    ack_method: str | None = None
    version: int


class EquipmentList(BaseModel):
    items: list[EquipmentOut]


class AgendaIn(BaseModel):
    """One item, or ``{"preset": "first_day"}`` for the default first day."""

    model_config = ConfigDict(extra="forbid")

    preset: Literal["first_day"] | None = None
    starts_at: PlausibleDatetime | None = None
    ends_at: PlausibleDatetime | None = None
    title: str | None = Field(None, min_length=1, max_length=200)
    place: str | None = Field(None, max_length=300)
    meeting_url: MeetingUrl | None = None
    with_user_ids: list[str] = Field(default_factory=list, max_length=10)


class AgendaPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: PlausibleDatetime | None = None
    ends_at: PlausibleDatetime | None = None
    title: str | None = Field(None, min_length=1, max_length=200)
    place: str | None = Field(None, max_length=300)
    meeting_url: MeetingUrl | None = None
    with_user_ids: list[str] | None = Field(None, max_length=10)


class AgendaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    new_hire_id: str
    starts_at: datetime
    ends_at: datetime | None = None
    title: str
    place: str | None = None
    meeting_url: str | None = None
    with_user_ids: list[str]
    published_at: datetime | None = None
    version: int


class AgendaList(BaseModel):
    items: list[AgendaOut]
