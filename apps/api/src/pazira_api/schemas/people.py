"""Bodies of check-ins, probation, reports, exports, settings, webhooks, ops and the portal."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pazira_api.schemas.common import Id, LinkHost, PlausibleDate

# --- check-ins -----------------------------------------------------------------------------------


class CheckInOut(BaseModel):
    id: str
    new_hire_id: str
    milestone: str
    respondent: Literal["new_hire", "manager"]
    status: Literal["open", "answered", "closed"]
    opens_on: date
    closes_on: date
    submitted_at: datetime | None = None
    template_id: str
    answers: dict[str, Any]
    share_with_manager: bool
    free_text: dict[str, str] | None = None
    version: int
    questions: list[dict[str, Any]] | None = None


class CheckInPage(BaseModel):
    items: list[CheckInOut]
    next_cursor: str | None = None


class AnswersIn(BaseModel):
    answers: dict[str, Any] = Field(max_length=20)
    share_with_manager: bool | None = None


class FollowUpIn(BaseModel):
    title_fa: str = Field(min_length=1, max_length=300)
    owner_role: Literal["hr", "it", "manager", "buddy", "new_hire"] = "manager"
    assignee_user_id: str | None = Field(None, max_length=80)
    due_date: PlausibleDate | None = None
    notes: str | None = Field(None, max_length=2000)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40)
    type: Literal["scale", "choice", "text"]
    text_fa: str = Field(min_length=1, max_length=300)
    text_en: str | None = Field(None, max_length=300)
    required: bool = False
    options: list[str] | None = Field(None, max_length=8)


class CheckInTemplateIn(BaseModel):
    audience: Literal["new_hire", "manager"]
    questions: list[Question] = Field(min_length=1, max_length=12)


class CheckInTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    milestone: str
    audience: str
    number: int
    questions: list[dict[str, Any]]
    default: bool = False


class CheckInTemplates(BaseModel):
    milestone: str
    new_hire: CheckInTemplateOut
    manager: CheckInTemplateOut


# --- probation -----------------------------------------------------------------------------------


class ProbationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hire_name: str | None = None
    id: str
    new_hire_id: str
    contract_id: str
    due_date: date
    status: str
    recommendation: str | None = None
    decision: str | None = None
    decided_at: datetime | None = None
    extension_until: date | None = None
    version: int


class ProbationPage(BaseModel):
    total: int | None = None
    items: list[ProbationSummary]
    next_cursor: str | None = None


class ProbationDetail(BaseModel):
    id: str
    new_hire_id: str
    new_hire: dict[str, Any]
    contract_id: str
    due_date: date
    status: str
    form: dict[str, Any]
    form_updated_at: str | None = None
    evaluators: list[str]
    recommendation: str | None = None
    votes: list[dict[str, Any]]
    decision: str | None = None
    decided_at: datetime | None = None
    extension_until: date | None = None
    decision_roles: list[str]
    allow_extension: bool
    max_extension_days: int
    guidance: dict[str, Any]
    letter_id: str | None = None
    version: int


class ProbationForm(BaseModel):
    """The evaluation: goals, progress, evidence, strengths, concerns and a recommendation.
    Identity documents and certificates never belong here."""

    model_config = ConfigDict(extra="forbid")

    goals: str = Field("", max_length=4000)
    progress: str = Field("", max_length=4000)
    evidence: str = Field("", max_length=4000)
    strengths: str = Field("", max_length=4000)
    concerns: str = Field("", max_length=4000)
    recommendation: Literal["confirm", "not_confirm", "extend"] | None = None


class EvaluatorsIn(BaseModel):
    evaluators: list[str] = Field(max_length=5)


class DecisionIn(BaseModel):
    decision: Literal["confirm", "not_confirm", "extend"]
    extend_until: PlausibleDate | None = None
    note: str | None = Field(None, max_length=1000)


class DecisionOut(BaseModel):
    status: str
    final: bool
    outcome: str | None = None
    waiting_for: list[str] | None = None
    extended_until: date | None = None


class LetterOut(BaseModel):
    id: str
    kind: str
    published_at: datetime | None = None
    body_html: str | None = None
    pdf_url: str | None = None


# --- reports and exports -------------------------------------------------------------------------


class Report(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    filters: dict[str, str]


CalendarKind = Literal["start", "signing_deadline", "check_in", "probation_due", "tasks_due"]


class CalendarEvent(BaseModel):
    """One thing on one day. ``status`` is the status in that thing's own lifecycle."""

    kind: CalendarKind
    day: date
    new_hire_id: str | None = None
    name_fa: str | None = None
    position_title: str | None = None
    status: str | None = None
    readiness: Literal["ready", "at_risk", "blocked"] | None = Field(
        None, description="A first day that has not come yet"
    )
    ref_id: str | None = Field(None, description="The new hire, contract or probation review")
    milestone: str | None = Field(None, description="A check-in: d30, d60 or d90")
    count: int | None = Field(None, description="Tasks due that day, or open check-in forms")
    overdue: bool = False


class CalendarHoliday(BaseModel):
    day: date
    title: str
    kind: Literal["official", "org"]


class MemberOut(BaseModel):
    """A colleague as a picker shows them: a name, never an email or a phone."""

    user_id: str
    name: str
    role: str
    department: str | None = None
    title: str | None = None


class MemberList(BaseModel):
    items: list[MemberOut]


class CalendarOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: date = Field(alias="from")
    to: date
    today: date
    kinds: list[CalendarKind] = Field(description="The kinds this token may read")
    weekend: list[int] = Field(description="Weekdays off, Monday = 0")
    holidays: list[CalendarHoliday]
    events: list[CalendarEvent]
    counts: dict[str, int]


class ExportIn(BaseModel):
    kind: Literal["bulk_personnel_files", "report"]
    new_hire_ids: list[Id] = Field(default_factory=list, max_length=500)
    report_name: str | None = Field(None, max_length=40)
    include_sensitive: bool = False
    reason: str | None = Field(None, max_length=500)


class ExportOut(BaseModel):
    id: str
    kind: str
    status: str
    include_sensitive: bool
    expires_at: datetime | None = None
    error: str | None = None
    created_at: datetime
    download: dict[str, Any] | None = None


# --- settings ------------------------------------------------------------------------------------


class Workplace(BaseModel):
    id: str = Field(max_length=40, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(max_length=200)
    address: str | None = Field(None, max_length=500)


class EmployerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_name: str = Field(min_length=1, max_length=200)
    national_company_id: str = Field("", max_length=20)
    registration_no: str = Field("", max_length=40)
    address: str = Field("", max_length=500)
    workplaces: list[Workplace] = Field(default_factory=list, max_length=50)
    it_user_id: str | None = Field(None, max_length=80)
    insurance_task_due_day: int | None = Field(None, ge=1, le=31)


class SigningIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    methods: list[Literal["otp", "wet_ink_upload"]] = Field(min_length=1, max_length=2)
    paper_copy: bool = False
    signing_deadline_days: int = Field(7, ge=1, le=60)
    offer_expiry_days: int = Field(7, ge=1, le=60)
    portal_invite_ttl_days: int = Field(7, ge=1, le=30)


class RemindersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_offsets: list[Annotated[int, Field(ge=-30, le=30)]] = Field(min_length=1, max_length=5)
    escalate_after_days: int = Field(3, ge=1, le=30)
    doc_reminder_days: list[Annotated[int, Field(ge=1, le=60)]] = Field(min_length=1, max_length=5)
    channels: list[Literal["sms", "email", "bale", "telegram", "in_app"]] = Field(max_length=5)
    quiet_hours: dict[str, Annotated[int, Field(ge=0, le=23)]] = Field(
        default_factory=lambda: {"start": 22, "end": 8}
    )


class RetentionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_kind_days: dict[str, Annotated[int, Field(ge=1, le=365)]] = Field(default_factory=dict)
    after_probation_days: int = Field(90, ge=1, le=365)
    withdrawn_days: int = Field(30, ge=1, le=90)
    checkin_months: int = Field(12, ge=1, le=24)
    unsigned_contract_days: int = Field(90, ge=1, le=365)
    declined_offer_days: int = Field(30, ge=1, le=90)


class ProbationSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_days: list[Annotated[int, Field(ge=1, le=90)]] = Field(min_length=1, max_length=4)
    decision_roles: list[Literal["manager", "hr", "signatory"]] = Field(min_length=1, max_length=3)


class CheckInSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule: list[Literal[30, 60, 90]] = Field(min_length=1, max_length=3)
    share_default: bool = False


class PortalSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    welcome_fa: str = Field("", max_length=1000)
    welcome_en: str = Field("", max_length=1000)
    hr_contact: str = Field("", max_length=200)


class SettingsSection(BaseModel):
    model_config = ConfigDict(extra="allow")

    section: str
    version: int


class SignatoryIn(BaseModel):
    user_id: str = Field(max_length=80)
    title: str = Field(min_length=1, max_length=200)
    valid_until: PlausibleDate | None = None
    sign_order: int = Field(2, ge=1, le=2)
    authority_evidence_file_key: str | None = Field(None, max_length=300)


class SignatoriesIn(BaseModel):
    items: list[SignatoryIn] = Field(max_length=20)


class SignatoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    title: str
    valid_until: date | None = None
    sign_order: int
    active: bool


class SignatoryList(BaseModel):
    items: list[SignatoryOut]


class ReadersIn(BaseModel):
    user_ids: list[str] = Field(max_length=3)


class ReadersOut(BaseModel):
    user_ids: list[str]


class RequirementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(min_length=1, max_length=40, pattern=r"^[a-z_]+$")
    title_fa: str | None = Field(None, max_length=200)
    title_en: str | None = Field(None, max_length=200)
    justification: str | None = Field(None, max_length=2000)
    applies_to: dict[str, list[str]] | None = None
    sensitivity: Literal["normal", "high"] | None = None
    extraction_allowed: bool | None = None
    retention_days: int | None = Field(None, ge=1, le=365)
    enabled: bool | None = None


class RequirementsIn(BaseModel):
    items: list[RequirementIn] = Field(max_length=30)


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    title_fa: str
    title_en: str
    justification: str
    applies_to: dict[str, Any]
    sensitivity: str
    extraction_allowed: bool
    retention_days: int
    enabled: bool


class RequirementList(BaseModel):
    items: list[RequirementOut]


class HolidayIn(BaseModel):
    date: PlausibleDate
    title: str = Field(min_length=1, max_length=200)


class HolidaysIn(BaseModel):
    items: list[HolidayIn] = Field(max_length=100)


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    day: date
    title: str
    kind: Literal["official", "org"]


class HolidayList(BaseModel):
    items: list[HolidayOut]


class WebhookIn(BaseModel):
    url: Annotated[str, Field(max_length=500, pattern=r"^https://"), LinkHost]
    events: list[
        Literal[
            "pazira.offer.accepted",
            "pazira.contract.signed",
            "pazira.onboarding.completed",
            "pazira.probation.ended",
            "pazira.new_hire.withdrawn",
            "pazira.task.assigned",
        ]
    ] = Field(min_length=1, max_length=6)


class WebhookPatch(BaseModel):
    url: Annotated[str, Field(max_length=500, pattern=r"^https://"), LinkHost] | None = None
    events: list[str] | None = Field(None, max_length=6)


class WebhookOut(BaseModel):
    id: str
    url: str
    events: list[str]
    active: bool
    created_at: datetime


class WebhookList(BaseModel):
    items: list[WebhookOut]


class SecretOut(BaseModel):
    secret: str


class DeliveryOut(BaseModel):
    id: str
    event_type: str
    status: str
    attempts: int
    last_status_code: int | None = None
    at: datetime


class DeliveryList(BaseModel):
    items: list[DeliveryOut]


# --- portal --------------------------------------------------------------------------------------


class ClaimIn(BaseModel):
    code: str = Field(min_length=8, max_length=64)


class ClaimOut(BaseModel):
    new_hire_id: str
    consent_required: bool


class ConsentIn(BaseModel):
    accepted: bool
    version: str = Field(max_length=20)


class Step(BaseModel):
    model_config = ConfigDict(extra="allow")

    key: str
    status: str


class PortalMe(BaseModel):
    new_hire_id: str
    name_fa: str
    position_title: str
    start_date: date
    status: str
    language: str
    company: str
    welcome: str | None = None
    hr_contact: str | None = None
    consent_required: bool
    consent: dict[str, Any]
    steps: list[Step]
    next_step: str | None = None
    progress: int


class PortalOffer(BaseModel):
    id: str
    status: str
    summary: dict[str, Any]
    compensation: dict[str, Any] | None = None
    conditions: list[str]
    expires_at: datetime | None = None
    responded_at: datetime | None = None
    document_url: str | None = None


class PortalContract(BaseModel):
    """The contract as the new hire reads it; amounts are theirs to see."""

    model_config = ConfigDict(extra="allow")

    id: str
    status: str
    contract_kind: str
    document_sha256: str | None = None
    pdf_status: str
    term: dict[str, Any]
    probation_end_date: date | None = None
    signing_deadline: date | None = None
    body_html: str | None = None
    viewed_to_end: bool
    employer_first: bool
    signers: list[dict[str, Any]]
    method_label: str
    separ_available: bool


class DeclineIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


class PortalChallengeIn(BaseModel):
    contract_id: str = Field(max_length=40)
    document_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    viewed_to_end: bool


class PortalSignIn(BaseModel):
    contract_id: str = Field(max_length=40)
    challenge_id: str = Field(max_length=40)
    code: str = Field(min_length=4, max_length=12)
    document_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")


class ChangeRequestIn(BaseModel):
    contract_id: str = Field(max_length=40)
    kind: Literal["request_change", "decline"]
    message: str | None = Field(None, max_length=2000)


class EmergencyContact(BaseModel):
    name: str = Field(max_length=120)
    phone: str = Field(max_length=30)


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_on_card: str | None = Field(None, max_length=200)
    father_name: str | None = Field(None, max_length=120)
    national_id: str | None = Field(None, max_length=20)
    birth_date: PlausibleDate | None = None
    address: str | None = Field(None, max_length=500)
    postal_code: str | None = Field(None, max_length=20)
    emergency_contact: EmergencyContact | None = None


class ProfileOut(BaseModel):
    fields: dict[str, Any]
    warnings: list[str]
    purposes: dict[str, dict[str, str]]
    corrections_requested: list[dict[str, Any]]


class BankIn(BaseModel):
    sheba: str = Field(min_length=24, max_length=40)
    holder_name: str | None = Field(None, max_length=200)


class UploadIn(BaseModel):
    document_id: str = Field(max_length=40)
    filename: str = Field(min_length=1, max_length=200)
    content_type: Literal["image/jpeg", "image/png", "application/pdf"]
    size: int = Field(gt=0, le=10 * 1024 * 1024)


class UploadOut(BaseModel):
    upload_id: str
    chunk_size: int
    chunks_total: int
    received: list[int]
    expires_at: datetime
    upload_url: str


class ChunkOut(BaseModel):
    upload_id: str
    received: list[int]
    complete: bool


class ExtractionIn(BaseModel):
    fields: dict[str, str] = Field(max_length=10)


class AckIn(BaseModel):
    challenge_id: str | None = Field(None, max_length=40)
    code: str | None = Field(None, max_length=12)


class AckOut(BaseModel):
    status: Literal["acknowledged", "code_required"]
    acknowledged_at: datetime | None = None
    challenge_id: str | None = None
    expires_at: datetime | None = None


class PortalTaskPatch(BaseModel):
    status: Literal["done", "pending"]


class FirstWeek(BaseModel):
    start_date: date
    address: str | None = None
    items: list[dict[str, Any]]


class TeamView(BaseModel):
    manager: dict[str, Any] | None = None
    buddy: dict[str, Any] | None = None
    team: list[dict[str, Any]]


class DataRequestIn(BaseModel):
    kind: Literal["export", "erase"]


class DataRequestOut(BaseModel):
    status: str
    url: str | None = None
    expires_at: datetime | None = None
    retained: list[str] | None = None
    retention_reason: str | None = None


# --- ops -----------------------------------------------------------------------------------------


class JourneyState(BaseModel):
    model_config = ConfigDict(extra="allow")

    new_hire_id: str
    found: bool


class LegalHoldIn(BaseModel):
    active: bool
    approved_by: list[str] = Field(min_length=2, max_length=2)
    ticket: str = Field(min_length=3, max_length=80)


class LegalParamsIn(BaseModel):
    values: dict[str, Annotated[int, Field(ge=0, le=10**12)]] = Field(max_length=30)
    source_ref: str = Field(min_length=3, max_length=200)
    effective_from: PlausibleDate
    approved_by: list[str] = Field(min_length=2, max_length=2)
