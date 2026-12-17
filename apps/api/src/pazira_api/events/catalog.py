"""JSON Schema of every event this product publishes (``contracts/events/``, attached to releases).

Each entry maps a CloudEvents ``type`` to the Pydantic model of its ``data``. Payloads carry ids
only — consumers fetch details through the API with their own permissions (README §7).

    python -m pazira_api.events.catalog contracts/events
"""

import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    product: str
    ref_id: str


class OfferAccepted(EventData):
    """The new hire accepted a stand-alone offer in the Pazira portal. No amounts."""

    new_hire_id: str
    tenant_id: str
    source_ref: SourceRef | None = None
    resana_user_id: str | None = None
    start_date: date
    employment_kind: Literal["temporary", "permanent", "part_time", "probation"]
    accepted_at: datetime


class ContractSigned(EventData):
    """Both parties signed (or HR confirmed a wet-ink scan). No contract text, no amounts."""

    contract_id: str
    new_hire_id: str
    tenant_id: str
    contract_kind: Literal["temporary", "permanent", "part_time", "probation"]
    template_version_id: str
    signature_method: Literal["otp", "wet_ink_upload"]
    document_sha256: str | None = None
    completed_at: datetime
    supersedes_contract_id: str | None = None


class OnboardingCompleted(EventData):
    """Every required task is done or skipped with a reason."""

    new_hire_id: str
    tenant_id: str
    source_ref: SourceRef | None = None
    completed_at: datetime
    required_tasks: int
    on_time_ratio: float
    days_accept_to_ready: int | None = None


class ProbationEnded(EventData):
    """A person's decision (never Pazira's), or the person left during probation. No form."""

    new_hire_id: str
    tenant_id: str
    source_ref: SourceRef | None = None
    resana_user_id: str | None = None
    outcome: Literal["passed", "not_passed", "left"]
    ended_at: datetime


class NewHireRescheduled(EventData):
    """Only an operational date changed. Original signed terms are immutable."""

    new_hire_id: str
    tenant_id: str
    source_ref: SourceRef
    version: int
    previous_start_date: date
    start_date: date


class NewHireWithdrawn(EventData):
    """The person will not start; only the stage and a general reason."""

    new_hire_id: str
    tenant_id: str
    source_ref: SourceRef | None = None
    resana_user_id: str | None = None
    stage: Literal["before_offer", "before_contract", "before_start"]
    reason: Literal[
        "offer_declined", "contract_declined", "no_show", "candidate_withdrew", "employer_cancelled"
    ]
    withdrawn_at: datetime


class TaskAssigned(EventData):
    """An onboarding task was created or (re)assigned, e.g. to open an IT ticket."""

    task_id: str
    new_hire_id: str
    tenant_id: str
    kind: str
    owner_role: Literal["hr", "it", "manager", "buddy", "new_hire"]
    assignee_user_id: str | None = None
    due_at: date | None = None


EVENTS: dict[str, type[EventData]] = {
    "pazira.offer.accepted": OfferAccepted,
    "pazira.contract.signed": ContractSigned,
    "pazira.onboarding.completed": OnboardingCompleted,
    "pazira.probation.ended": ProbationEnded,
    "pazira.new_hire.rescheduled": NewHireRescheduled,
    "pazira.new_hire.withdrawn": NewHireWithdrawn,
    "pazira.task.assigned": TaskAssigned,
}


def schema_for(event_type: str, model: type[EventData]) -> dict[str, Any]:
    """The JSON Schema of the whole CloudEvent. Pydantic writes the ``$defs`` of the data next to
    it and points at them with ``#/$defs/…``, which resolves against the document root, so they
    move to the root."""
    data = model.model_json_schema()
    defs = data.pop("$defs", None)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://pazira.resana.ai/events/{event_type}.json",
        "title": event_type,
        "description": (model.__doc__ or "").strip(),
        **({"$defs": defs} if defs else {}),
        "type": "object",
        "required": ["specversion", "id", "source", "type", "time", "subject", "data"],
        "properties": {
            "specversion": {"const": "1.0"},
            "id": {"type": "string"},
            "source": {"type": "string", "format": "uri"},
            "type": {"const": event_type},
            "time": {"type": "string", "format": "date-time"},
            "subject": {"type": "string"},
            "tenantid": {"type": "string"},
            "datacontenttype": {"const": "application/json"},
            "data": data,
        },
    }


def main(out_dir: str = "contracts/events") -> None:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    for event_type, model in sorted(EVENTS.items()):
        schema = json.dumps(schema_for(event_type, model), indent=2, ensure_ascii=False)
        (target / f"{event_type}.json").write_text(schema + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
