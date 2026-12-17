"""Status lifecycles of the product doc (§5 "چرخه‌ی وضعیت"), enforced in one place.

Every status change in a service goes through :func:`ensure` so an illegal jump (for example
signing a contract HR never approved) fails with a stable problem slug instead of corrupting state.
"""

from collections.abc import Mapping
from enum import StrEnum


class DomainError(Exception):
    """A business rule refused the operation; the API maps it to an RFC 9457 problem."""

    def __init__(self, slug: str, title: str, status: int = 409, **extra: object) -> None:
        super().__init__(title)
        self.slug, self.title, self.status, self.extra = slug, title, status, extra


def not_null(patch: Mapping[str, object], *fields: str) -> None:
    """A PATCH clears an optional field with null; these fields must keep a value."""
    nulls = sorted(f for f in fields if f in patch and patch[f] is None)
    if nulls:
        raise DomainError("validation-error", "These fields cannot be empty", 422, fields=nulls)


class NewHireStatus(StrEnum):
    DRAFT = "draft"
    INVITED = "invited"
    OFFER_ACCEPTED = "offer_accepted"
    CONTRACT_SIGNED = "contract_signed"
    PREBOARDING = "preboarding"
    ONBOARDING = "onboarding"
    PROBATION = "probation"
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    LEFT = "left"
    WITHDRAWN = "withdrawn"


class ContractStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    SENT = "sent"
    EMPLOYEE_SIGNED = "employee_signed"
    COMPLETED = "completed"
    DECLINED = "declined"
    VOIDED = "voided"
    SUPERSEDED = "superseded"


class OfferStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class DocumentStatus(StrEnum):
    REQUESTED = "requested"
    UPLOADED = "uploaded"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WAIVED = "waived"
    PURGED = "purged"


class VersionStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    RETIRED = "retired"


class TaskStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


NEW_HIRE: dict[str, set[str]] = {
    "draft": {"invited", "withdrawn", "contract_signed"},
    "invited": {"offer_accepted", "contract_signed", "withdrawn"},
    "offer_accepted": {"contract_signed", "withdrawn"},
    "contract_signed": {"preboarding", "onboarding", "withdrawn"},
    "preboarding": {"onboarding", "withdrawn"},
    "onboarding": {"probation", "confirmed", "not_confirmed", "left"},
    "probation": {"confirmed", "not_confirmed", "left"},
    "confirmed": set(),
    "not_confirmed": set(),
    "left": set(),
    "withdrawn": {"draft", "invited", "offer_accepted", "contract_signed", "preboarding"},
}

CONTRACT: dict[str, set[str]] = {
    "draft": {"approved", "voided"},
    "approved": {"draft", "sent", "completed", "voided"},
    "sent": {"employee_signed", "declined", "superseded", "voided", "completed"},
    "employee_signed": {"completed", "voided", "superseded"},
    "completed": {"superseded"},
    "declined": set(),
    "voided": set(),
    "superseded": set(),
}

OFFER: dict[str, set[str]] = {
    "draft": {"sent", "withdrawn"},
    "sent": {"accepted", "declined", "expired", "withdrawn"},
    "accepted": set(),
    "declined": set(),
    "expired": set(),
    "withdrawn": set(),
}

DOCUMENT: dict[str, set[str]] = {
    "requested": {"uploaded", "waived", "purged"},
    "uploaded": {"accepted", "rejected", "uploaded", "purged"},
    "accepted": {"purged"},
    "rejected": {"uploaded", "purged", "waived"},
    "waived": {"requested"},
    "purged": set(),
}

VERSION: dict[str, set[str]] = {
    "draft": {"in_review", "retired"},
    "in_review": {"approved", "draft"},
    "approved": {"retired"},
    "retired": set(),
}

MACHINES: dict[str, dict[str, set[str]]] = {
    "new_hire": NEW_HIRE,
    "contract": CONTRACT,
    "offer": OFFER,
    "document": DOCUMENT,
    "template_version": VERSION,
}

OPEN_NEW_HIRE = frozenset(
    {
        "draft",
        "invited",
        "offer_accepted",
        "contract_signed",
        "preboarding",
        "onboarding",
        "probation",
    }
)
ACTIVE_CONTRACT = frozenset({"draft", "approved", "sent", "employee_signed"})
WITHDRAWABLE = frozenset({"draft", "invited", "offer_accepted", "contract_signed", "preboarding"})


def can(machine: str, current: str, target: str) -> bool:
    return target in MACHINES[machine].get(current, set())


def ensure(machine: str, current: str, target: str) -> None:
    if not can(machine, current, target):
        raise DomainError(
            "invalid-transition",
            f"Cannot move {machine} from {current} to {target}",
            current=current,
            target=target,
        )


def withdrawal_stage(status: str) -> str:
    """Stage reported on ``pazira.new_hire.withdrawn``."""
    if status in {"draft", "invited"}:
        return "before_offer"
    if status == "offer_accepted":
        return "before_contract"
    return "before_start"
