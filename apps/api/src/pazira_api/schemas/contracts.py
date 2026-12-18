"""Bodies of offers, templates, letters, legal parameters and contracts."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pazira_api.schemas.common import Id, PlausibleDate
from pazira_common.money import Money

ContractKind = Literal["temporary", "permanent", "part_time", "probation"]


# --- offers --------------------------------------------------------------------------------------


Channel = Literal["sms", "email"]


def both_channels() -> list[Channel]:
    return ["sms", "email"]


class OfferSummary(BaseModel):
    position_title: str | None = Field(None, max_length=200)
    start_date: PlausibleDate | None = None
    location: str | None = Field(None, max_length=200)
    employment_kind: ContractKind | None = None
    message: str | None = Field(None, max_length=1000)


class Compensation(BaseModel):
    monthly_wage: Money
    notes: str | None = Field(None, max_length=1000)


class OfferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: OfferSummary = Field(default_factory=OfferSummary)
    compensation: Compensation | None = None
    conditions: list[str] = Field(default_factory=list, max_length=10)


class OfferPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: OfferSummary | None = None
    compensation: Compensation | None = None
    conditions: list[str] | None = Field(None, max_length=10)


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    new_hire_id: str
    status: Literal["draft", "sent", "accepted", "declined", "expired", "withdrawn"]
    summary: dict[str, Any]
    compensation: dict[str, Any] | None = None
    conditions: list[str]
    has_document: bool = False
    expires_at: datetime | None = None
    sent_at: datetime | None = None
    responded_at: datetime | None = None
    decline_reason: str | None = None
    withdraw_reason: str | None = None
    created_at: datetime
    version: int


class OfferSendIn(BaseModel):
    channels: list[Channel] = Field(default_factory=both_channels, max_length=2)


class OfferSendOut(BaseModel):
    offer: OfferOut
    invite_expires_at: datetime
    portal_link: str


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class OfferEvidence(BaseModel):
    offer_id: str
    status: str
    evidence: dict[str, Any] | None = None


# --- templates -----------------------------------------------------------------------------------


class VersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    number: int
    status: Literal["draft", "in_review", "approved", "retired"]
    title: str
    approved_at: datetime | None = None
    valid_from: date | None = None
    base_version_id: str | None = None


class TemplateOut(BaseModel):
    id: str
    kind: ContractKind
    name: str
    description: str | None = None
    language: Literal["fa", "en"]
    base: bool
    base_template_id: str | None = None
    applies_to: dict[str, Any]
    versions: list[VersionSummary]
    version: int


class TemplateList(BaseModel):
    items: list[TemplateOut]


class TemplateCreate(BaseModel):
    """The organisation's own copy of one of Resana's base templates."""

    base_template_id: str = Field(max_length=40)
    name: str | None = Field(None, max_length=200)
    applies_to: dict[str, list[str]] | None = None


class TemplatePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    applies_to: dict[str, list[str]] | None = None
    archived: bool | None = None


class Clause(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(max_length=60)
    title: str = Field(max_length=300)
    body: str = Field(max_length=20_000)
    locked: bool = False


class VariableField(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str = Field(max_length=60)
    type: Literal["text", "integer", "money", "date", "months", "days", "enum", "boolean"] = "text"
    label_fa: str = Field("", max_length=200)
    label_en: str = Field("", max_length=200)
    required: bool = True


class Rule(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(max_length=60)
    kind: Literal["max", "min", "min_pro_rata", "date_order", "max_months_between"]
    args: dict[str, Any] = Field(default_factory=dict)
    severity: Literal["error", "warning"] = "error"
    message_fa: str = Field("", max_length=500)
    message_en: str = Field("", max_length=500)


class Limits(BaseModel):
    allow_extension: bool = False
    max_extension_days: int = Field(0, ge=0, le=90)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    template_id: str
    number: int
    status: Literal["draft", "in_review", "approved", "retired"]
    title: str
    clauses: list[dict[str, Any]]
    variables_schema: list[dict[str, Any]]
    rules: list[dict[str, Any]]
    limits: dict[str, Any]
    guidance: dict[str, Any]
    base_version_id: str | None = None
    author_id: str | None = None
    legal_review: dict[str, Any] | None = None
    approvals_required: int = Field(1, ge=1, le=2)
    approvals_received: int = Field(0, ge=0, le=2)
    approved_by_me: bool = False
    can_approve: bool = False
    submitted_at: datetime | None = None
    approved_at: datetime | None = None
    approved_by: str | None = None
    retired_at: datetime | None = None
    valid_from: date | None = None
    snapshot_ok: bool
    version: int


class VersionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, min_length=1, max_length=200)
    clauses: list[Clause] | None = Field(None, max_length=60)
    variables_schema: list[VariableField] | None = Field(None, max_length=60)
    rules: list[Rule] | None = Field(None, max_length=40)
    limits: Limits | None = None
    guidance: dict[str, Any] | None = None


class ApproveIn(BaseModel):
    notes: str | None = Field(None, max_length=2000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    clause_id: str | None = Field(None, max_length=60)


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_id: str
    clause_id: str | None = None
    author_id: str
    body: str
    kind: str
    resolved: bool
    created_at: datetime


class CommentList(BaseModel):
    items: list[CommentOut]


class DiffOut(BaseModel):
    version_id: str
    against: str | None
    clauses: list[dict[str, Any]]
    variables: dict[str, list[str]] = {}
    rules: dict[str, list[str]] = {}


class RebaseOut(BaseModel):
    version: VersionOut
    diff: list[dict[str, Any]]


class LegalParameters(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    year: int
    revision: int
    values: dict[str, Any]
    source_ref: str
    effective_from: date


class LegalParametersOut(BaseModel):
    current: LegalParameters | None
    next: LegalParameters | None


class LetterTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    number: int
    title: str
    body: str
    status: str
    base: bool = False
    legal_review: dict[str, Any] | None = None
    version: int


class LetterTemplateList(BaseModel):
    items: list[LetterTemplateOut]


class LetterTemplateCreate(BaseModel):
    kind: Literal[
        "welcome",
        "probation_confirmed",
        "probation_not_confirmed",
        "probation_extended",
        "equipment_receipt",
    ]
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)


class LetterTemplatePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, min_length=1, max_length=200)
    body: str | None = Field(None, min_length=1, max_length=20_000)
    status: Literal["draft", "in_review", "approved"] | None = None


# --- contracts -----------------------------------------------------------------------------------


class Acknowledgement(BaseModel):
    rule_id: str = Field(max_length=60)
    reason: str = Field(min_length=5, max_length=500)


class ContractCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_version_id: str = Field(max_length=40)
    variables: dict[str, Any] = Field(default_factory=dict)
    signature_method: Literal["otp", "wet_ink_upload", "both"] = "otp"
    paper_copy: bool = False
    employer_signatory_id: str | None = Field(None, max_length=40)
    acknowledge_warnings: list[Acknowledgement] = Field(default_factory=list, max_length=20)


class ContractPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variables: dict[str, Any] | None = None
    signature_method: Literal["otp", "wet_ink_upload", "both"] | None = None
    paper_copy: bool | None = None
    employer_signatory_id: str | None = Field(None, max_length=40)
    acknowledge_warnings: list[Acknowledgement] | None = Field(None, max_length=20)


class Term(BaseModel):
    start: date | None = None
    end: date | None = None


class ContractOut(BaseModel):
    can_countersign: bool = False
    id: str
    new_hire_id: str
    status: Literal[
        "draft",
        "approved",
        "sent",
        "employee_signed",
        "completed",
        "declined",
        "voided",
        "superseded",
    ]
    contract_kind: ContractKind
    template_version_id: str
    legal_parameter_set_id: str | None = None
    language: str
    document_sha256: str | None = None
    pdf_status: str
    term: Term
    probation_end_date: date | None = None
    signing_deadline: date | None = None
    signature_method: str
    paper_copy: bool
    validation: list[dict[str, Any]]
    acknowledged_warnings: list[dict[str, Any]]
    needs_revalidation: bool
    supersedes_id: str | None = None
    void_reason: str | None = None
    sent_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    version: int
    variables: dict[str, Any] | None = None
    body_html: str | None = None
    signers: list[dict[str, Any]] = []


class ContractPage(BaseModel):
    items: list[ContractOut]
    next_cursor: str | None = None


class ValidationOut(BaseModel):
    errors: list[dict[str, Any]]
    hr_errors: list[dict[str, Any]]
    missing_personal: list[str]
    unacknowledged: list[dict[str, Any]]


class ContractCreated(BaseModel):
    contract: ContractOut
    validation: ValidationOut


class SendIn(BaseModel):
    channels: list[Channel] = Field(default_factory=both_channels, max_length=2)
    signing_deadline: PlausibleDate | None = None
    message: str | None = Field(None, max_length=300)


class SendOut(BaseModel):
    id: str
    status: str
    new_hire_id: str
    contract_kind: ContractKind
    template_version_id: str
    legal_parameter_set_id: str | None
    document_sha256: str | None
    term: Term
    probation_end_date: date | None
    signing_deadline: date | None
    signers: list[dict[str, Any]]
    portal_invite: Literal["sent", "already_claimed"]


class ChallengeIn(BaseModel):
    document_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    viewed_to_end: bool


class ChallengeOut(BaseModel):
    challenge_id: str
    expires_at: datetime
    destination_masked: str | None = None


class SignIn(BaseModel):
    challenge_id: str = Field(max_length=40)
    code: str = Field(min_length=4, max_length=12)
    document_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")


class SignatureOut(BaseModel):
    id: str
    method: str
    signed_at: datetime
    document_sha256: str


class SignOut(BaseModel):
    contract_id: str
    status: str
    signature: SignatureOut
    next: str


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    replace: bool = False


class VoidOut(BaseModel):
    contract: ContractOut
    replacement: ContractOut | None = None


class RemindOut(BaseModel):
    reminded: Literal["employee", "employer"]


class ChangeRequestOut(BaseModel):
    id: str
    kind: str
    message: str | None
    created_at: datetime
    resolution: str | None = None


class ChangeRequestList(BaseModel):
    items: list[ChangeRequestOut]


class AuditTrail(BaseModel):
    contract_id: str
    document_sha256: str | None
    status: str
    method_label_fa: str
    chain_valid: bool
    events: list[dict[str, Any]]
    signatures: list[dict[str, Any]]


class BulkPreviewIn(BaseModel):
    contract_ids: list[Id] = Field(min_length=1, max_length=1000)
    channels: list[Channel] = Field(default_factory=both_channels, max_length=2)
    signing_deadline: PlausibleDate | None = None
    message: str | None = Field(None, max_length=300)


class BulkConfirmIn(BaseModel):
    preview_sha256: str = Field(min_length=64, max_length=64)


class BulkBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    contract_ids: list[str]
    preview: list[dict[str, Any]]
    preview_sha256: str
    channels: list[str]
    signing_deadline: date | None = None
    message: str | None = None
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None
    results: list[dict[str, Any]]
    created_at: datetime


class PendingSignature(BaseModel):
    contract_id: str
    new_hire_id: str
    new_hire_name: str
    position_title: str
    contract_kind: str
    signing_deadline: date | None
    employee_signed: bool


class PendingList(BaseModel):
    count: int
    items: list[PendingSignature]
