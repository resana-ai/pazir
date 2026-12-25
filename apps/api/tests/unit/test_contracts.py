"""README §7 contracts implemented once: cursors, ETags, problem titles, settings guards and
what a request may carry."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from pazira_api.concurrency import check_if_match, etag
from pazira_api.errors import Problem, install_problem_handlers
from pazira_api.i18n import register_titles
from pazira_api.pagination import decode_cursor, encode_cursor
from pazira_api.schemas.contracts import BulkPreviewIn
from pazira_api.schemas.new_hires import BulkIn, NewHireCreate
from pazira_api.schemas.people import ProbationSettingsIn, RemindersIn
from pazira_api.schemas.records import AgendaPatch, TaskBulkIn, TaskPatch
from pazira_api.settings import Settings


@given(
    created_at=st.datetimes(timezones=st.just(UTC)),
    row_id=st.text(alphabet="0123456789ABCDEFGHJKMNPQRSTVWXYZ", min_size=26, max_size=26),
)
def test_cursor_round_trip(created_at: datetime, row_id: str) -> None:
    assert decode_cursor(encode_cursor(created_at, row_id)) == (created_at, row_id)


def test_bad_cursor_is_a_400_problem() -> None:
    with pytest.raises(Problem) as exc:
        decode_cursor("not-a-cursor!!")
    assert exc.value.status == 400
    assert exc.value.slug == "invalid-cursor"


def test_if_match() -> None:
    assert etag(3) == '"3"'
    check_if_match('"3"', 3)
    check_if_match('W/"3", "4"', 4)
    check_if_match("*", 9)
    with pytest.raises(Problem) as stale:
        check_if_match('"2"', 3)
    assert stale.value.status == 412
    assert stale.value.extra == {"current_version": 3}
    with pytest.raises(Problem) as missing:
        check_if_match(None, 3)
    assert missing.value.status == 428


def _problem_app() -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    register_titles({"duplicate-thing": {"fa": "تکراری است", "en": "Duplicate"}})

    @app.get("/boom")
    async def boom() -> None:
        raise Problem(
            409, "duplicate-thing", "Duplicate", detail="seen before", first_seen="2026-10-01"
        )

    @app.get("/typed/{n}")
    async def typed(n: int) -> dict[str, int]:
        return {"n": n}

    return app


def test_problem_details_are_rfc9457_and_translated() -> None:
    client = TestClient(_problem_app())
    fa = client.get("/boom")
    assert fa.status_code == 409
    assert fa.headers["content-type"] == "application/problem+json"
    body = fa.json()
    assert body["type"] == "https://pazira.resana.ai/problems/duplicate-thing"
    assert body["code"] == "duplicate_thing"
    assert body["title"] == "تکراری است"
    assert body["first_seen"] == "2026-10-01"
    assert "trace_id" in body
    assert client.get("/boom", headers={"Accept-Language": "en-US"}).json()["title"] == "Duplicate"
    invalid = client.get("/typed/abc").json()
    assert invalid["status"] == 422
    assert invalid["errors"][0]["loc"] == ["path", "n"]
    missing = client.get("/nope")
    assert missing.status_code == 404
    assert missing.json()["type"].endswith("/not-found")


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://u:p@db/x",
        "oidc_issuer": "https://id.resana.ai",
        "oidc_jwks_url": "https://id.resana.ai/jwks",
        "secret_key": "x" * 40,
        "platform_token_url": "http://core:8000/oauth/token",
        "platform_client_secret": "a-synthetic-service-value",
    }
    return Settings(**(base | overrides))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("platform_token_url", None),
        ("platform_client_id", " "),
        ("platform_client_secret", " "),
        ("mcp_allowed_hosts", []),
    ],
)
def test_missing_core_configuration_is_rejected(field: str, value: Any) -> None:
    with pytest.raises(ValidationError, match=field):
        _settings(
            env="prod",
            redis_url="redis://v:6379/0",
            kafka_bootstrap="k:9092",
            **{field: value},
        )


def test_settings_refuse_unsafe_production_config() -> None:
    with pytest.raises(ValidationError, match="redis_url"):
        _settings(env="prod")
    with pytest.raises(ValidationError, match="secret_key"):
        _settings(
            env="prod", redis_url="redis://v:6379/0", kafka_bootstrap="k:9092", secret_key="short"
        )
    ok = _settings(env="prod", redis_url="redis://v:6379/0", kafka_bootstrap="k:9092")
    assert ok.secret_bytes == b"x" * 40


@pytest.mark.parametrize(
    ("model", "data", "loc", "kind"),
    [
        (NewHireCreate, {"start_date": "0001-01-01"}, ("start_date",), "date_out_of_range"),
        (TaskPatch, {"due_date": "9999-12-31"}, ("due_date",), "date_out_of_range"),
        (
            AgendaPatch,
            {"starts_at": "2101-01-01T09:00:00+03:30"},
            ("starts_at",),
            "date_out_of_range",
        ),
        (
            RemindersIn,
            {"task_offsets": [-2055482332734971], "doc_reminder_days": [3], "channels": []},
            ("task_offsets", 0),
            "greater_than_equal",
        ),
        (
            ProbationSettingsIn,
            {"alert_days": [10**9], "decision_roles": ["hr"]},
            ("alert_days", 0),
            "less_than_equal",
        ),
    ],
)
def test_requests_bound_dates_and_day_counts(
    model: type[BaseModel], data: dict[str, Any], loc: tuple[str | int, ...], kind: str
) -> None:
    with pytest.raises(ValidationError) as exc:
        model.model_validate(data)
    assert (loc, kind) in {(e["loc"], e["type"]) for e in exc.value.errors()}


def test_dates_from_1900_to_2100_are_accepted() -> None:
    assert TaskPatch.model_validate({"due_date": "1900-01-01"}).due_date is not None
    assert TaskPatch.model_validate({"due_date": "2100-12-31"}).due_date is not None
    assert AgendaPatch.model_validate({"starts_at": "2100-12-31T23:59:00-12:00"}).starts_at


@pytest.mark.parametrize(
    ("model", "data", "loc"),
    [
        (BulkIn, {"new_hire_ids": [""], "action": "invite"}, ("new_hire_ids", 0)),
        (TaskBulkIn, {"task_ids": ["a b"], "action": "done"}, ("task_ids", 0)),
        (BulkPreviewIn, {"contract_ids": ["ctr/1"]}, ("contract_ids", 0)),
    ],
)
def test_lists_of_ids_take_only_ids(
    model: type[BaseModel], data: dict[str, Any], loc: tuple[str | int, ...]
) -> None:
    with pytest.raises(ValidationError) as exc:
        model.model_validate(data)
    assert loc in {e["loc"] for e in exc.value.errors()}


def test_the_signature_certificate_reads_in_persian_and_english() -> None:
    from dataclasses import dataclass

    from pazira_api.services.contracts import certificate_lines

    @dataclass
    class Signed:
        signer_role: str
        method: str
        signed_at: datetime
        record_hash: str

    # 20:15 UTC on 20 March 2026 is 23:45 in Tehran on 29 Esfand 1404
    signed = Signed("employee", "otp", datetime(2026, 3, 20, 20, 15, tzinfo=UTC), "f" * 64)
    lines = certificate_lines("ctr_1", "ab" * 32, [signed])
    assert lines[0] == "گواهی امضای قرارداد ctr_1"
    assert lines[1] == "Signature certificate for contract ctr_1"
    assert "نیروی جدید: ۲۹ اسفند ۱۴۰۴ ساعت ۲۳:۴۵ به وقت تهران" in lines[-2]
    assert lines[-1].startswith("New hire: otp, 2026-03-20T23:45:00+03:30 (Tehran)")
