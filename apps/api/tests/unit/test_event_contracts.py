"""The event schemas Pazira publishes in ``contracts/events`` are the generator's output and
validate real events whole, as the CloudEvents partners receive on Core's bus.

``tests/unit/events/`` holds one real event of each type from the integration suite's flows on real
Core: the outbox row, which the relay publishes to Redpanda byte for byte
(``PAZIRA_EVENT_SAMPLES=apps/api/tests/unit/events`` refreshes them). Every event the integration
tests read is checked the same way (``scenario.events``). Core's shared checker replaces this once
it lands."""

import copy
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from pazira_api.events.catalog import EVENTS, schema_for

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts" / "events"
SAMPLES = Path(__file__).with_name("events")


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _validate(event: dict[str, Any], schema: dict[str, Any]) -> None:
    jsonschema.validate(
        event, schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )


def test_every_published_type_has_its_schema_and_a_real_sample() -> None:
    assert {p.stem for p in CONTRACTS.glob("*.json")} == set(EVENTS)
    assert {p.stem for p in SAMPLES.glob("*.json")} == set(EVENTS)


@pytest.mark.parametrize("event_type", sorted(EVENTS))
def test_the_published_schema_is_the_generators(event_type: str) -> None:
    schema = _json(CONTRACTS / f"{event_type}.json")
    assert schema == schema_for(event_type, EVENTS[event_type]), "run make events"
    jsonschema.Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize("event_type", sorted(EVENTS))
def test_a_real_event_validates_whole(event_type: str) -> None:
    schema = _json(CONTRACTS / f"{event_type}.json")
    event = _json(SAMPLES / f"{event_type}.json")
    assert event["type"] == event_type
    _validate(event, schema)

    # the envelope and the data are both held to the contract
    for broken in (
        {**event, "specversion": "0.3"},
        {k: v for k, v in event.items() if k != "subject"},
        {**event, "data": {**event["data"], "unexpected": 1}},
        {**event, "data": {k: v for k, v in event["data"].items() if k != "tenant_id"}},
    ):
        with pytest.raises(jsonschema.ValidationError):
            _validate(broken, schema)


@pytest.mark.parametrize(
    "event_type",
    sorted(t for t, model in EVENTS.items() if "source_ref" in model.model_fields),
)
def test_the_hire_reference_resolves_from_the_root(event_type: str) -> None:
    """``source_ref`` refers to ``#/$defs/SourceRef``, which a validator looks up from the root
    of the whole event's schema."""
    schema = _json(CONTRACTS / f"{event_type}.json")
    event = copy.deepcopy(_json(SAMPLES / f"{event_type}.json"))
    event["data"]["source_ref"] = {"product": "fori", "ref_id": "app_01"}
    _validate(event, schema)
    event["data"]["source_ref"] = {"product": "fori"}
    with pytest.raises(jsonschema.ValidationError):
        _validate(event, schema)
