"""End of probation: who may decide, which outcomes the contract allows, and the two-person rule.

The decision is always a person's (``critical``): Pazira never decides, never recommends and never
turns a missing decision into an outcome. With ``decision_roles = [manager, hr]`` (the default)
both a manager-of and an HR user must record the same decision before it is final.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from pazira_api.domain.lifecycle import DomainError

DECISIONS = ("confirm", "not_confirm", "extend")
OUTCOME = {"confirm": "passed", "not_confirm": "not_passed"}


@dataclass(frozen=True)
class DecisionPolicy:
    roles: tuple[str, ...] = ("manager", "hr")
    allow_extension: bool = False
    max_extension_days: int = 0


@dataclass(frozen=True)
class Vote:
    user_id: str
    role: str
    decision: str
    extend_until: date | None = None


def check_vote(
    policy: DecisionPolicy, vote: Vote, probation_end: date, prior: Sequence[Vote]
) -> None:
    if vote.decision not in DECISIONS:
        raise DomainError("validation-error", "Unknown decision", 422)
    if vote.role not in policy.roles:
        raise DomainError("decision-not-allowed", "Not allowed to decide", 403)
    if vote.decision == "extend":
        if not policy.allow_extension:
            raise DomainError("decision-not-allowed", "The contract does not allow extension", 403)
        if vote.extend_until is None or vote.extend_until <= probation_end:
            raise DomainError("validation-error", "extend_until must be after the end date", 422)
        if vote.extend_until > probation_end + timedelta(days=policy.max_extension_days):
            raise DomainError(
                "decision-not-allowed", "Extension longer than the contract allows", 403
            )
    for earlier in prior:
        if earlier.user_id == vote.user_id:
            raise DomainError("conflict", "You already recorded this decision", 409)
        if earlier.decision != vote.decision or earlier.extend_until != vote.extend_until:
            raise DomainError(
                "decision-mismatch",
                "The other decision maker recorded a different decision",
                409,
                recorded=earlier.decision,
            )


def is_final(policy: DecisionPolicy, votes: Sequence[Vote]) -> bool:
    """Final when every decision role has voted (same decision, enforced by ``check_vote``)."""
    return set(policy.roles) <= {v.role for v in votes}


def outcome_of(decision: str) -> str | None:
    """Public outcome on ``pazira.probation.ended``; an extension publishes nothing."""
    return OUTCOME.get(decision)
