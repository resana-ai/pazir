"""Day-one readiness (`ready` / `at_risk` / `blocked`) and the gaps behind it.

The North Star metric is "new hires ready on day one": a completed contract, every required
document accepted (or waived) and no overdue required pre-start task.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

Readiness = Literal["ready", "at_risk", "blocked"]
CLOSE_TO_START_DAYS = 3


@dataclass(frozen=True)
class ReadinessInput:
    start_date: date
    today: date
    contract_completed: bool
    documents_missing: int = 0
    documents_rejected: int = 0
    documents_pending_review: int = 0
    tasks_overdue: int = 0
    tasks_open_before_start: int = 0
    agenda_published: bool = False


@dataclass(frozen=True)
class ReadinessResult:
    readiness: Readiness
    gaps: list[dict[str, int | str]] = field(default_factory=list)


def assess(data: ReadinessInput) -> ReadinessResult:
    gaps: list[dict[str, int | str]] = []
    if not data.contract_completed:
        gaps.append({"code": "contract_not_signed"})
    if data.documents_missing:
        gaps.append({"code": "documents_missing", "count": data.documents_missing})
    if data.documents_rejected:
        gaps.append({"code": "documents_rejected", "count": data.documents_rejected})
    if data.documents_pending_review:
        gaps.append({"code": "documents_pending_review", "count": data.documents_pending_review})
    if data.tasks_overdue:
        gaps.append({"code": "tasks_overdue", "count": data.tasks_overdue})
    if data.tasks_open_before_start:
        gaps.append({"code": "tasks_open_before_start", "count": data.tasks_open_before_start})
    if not data.agenda_published:
        gaps.append({"code": "first_week_not_published"})
    if not gaps:
        return ReadinessResult("ready")
    if not data.contract_completed:
        return ReadinessResult("blocked", gaps)
    close = (data.start_date - data.today).days <= CLOSE_TO_START_DAYS
    blocking = data.documents_missing or data.documents_rejected or data.tasks_overdue
    return ReadinessResult("blocked" if close and blocking else "at_risk", gaps)
