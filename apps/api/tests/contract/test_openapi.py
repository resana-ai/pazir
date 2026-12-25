"""Contract: the OpenAPI document is valid 3.1 and documented; Schemathesis loads it.

Schemathesis also fuzzes the running stack in CI (the e2e job).
"""

from typing import Any

import pytest
from fastapi import FastAPI

pytestmark = pytest.mark.contract


@pytest.fixture(scope="module")
def app() -> FastAPI:
    from pazira_api.main import create_app

    return create_app()


@pytest.fixture
def schema(app: FastAPI) -> dict[str, Any]:
    document: dict[str, Any] = app.openapi()
    return document


def test_openapi_is_3_1_with_versioned_paths(schema: dict[str, Any]) -> None:
    assert schema["openapi"].startswith("3.1")
    assert all(path.startswith("/v1/") for path in schema["paths"])
    assert "/mcp" not in schema["paths"]


def test_every_operation_has_a_tag_and_summary_or_description(schema: dict[str, Any]) -> None:
    for path, ops in schema["paths"].items():
        for method, op in ops.items():
            assert op.get("tags"), f"{method.upper()} {path} has no tag"
            assert op.get("summary") or op.get("description"), (
                f"{method.upper()} {path} is undocumented"
            )


def test_schemathesis_validates_the_schema(app: FastAPI) -> None:
    import schemathesis

    loaded = schemathesis.openapi.from_dict(app.openapi())
    assert len(list(loaded.get_all_operations())) >= 1


def test_errors_are_documented_as_problems(schema: dict[str, Any]) -> None:
    ids = [op["operationId"] for path in schema["paths"].values() for op in path.values()]
    assert len(ids) == len(set(ids)), "operationIds must be unique (function names)"
    for path in schema["paths"].values():
        for operation in path.values():
            for status, response in operation["responses"].items():
                if status.startswith(("4", "5")):
                    assert list(response["content"]) == ["application/problem+json"], status
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def test_effectful_posts_document_the_idempotency_key(schema: dict[str, Any]) -> None:
    for path, operations in schema["paths"].items():
        if "post" in operations:
            names = [p["name"] for p in operations["post"].get("parameters", [])]
            assert "Idempotency-Key" in names, f"POST {path}"


def test_conditional_writes_document_412_and_428(schema: dict[str, Any]) -> None:
    checked = 0
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            header = next(
                (p for p in operation.get("parameters", []) if p["name"].lower() == "if-match"),
                None,
            )
            if header is not None:
                checked += 1
                # 428 means "you must send If-Match": an operation that says it is optional never
                # answers it
                optional = str(header.get("description", "")).startswith("Optional")
                wanted = {"412"} if optional else {"412", "428"}
                assert wanted <= set(operation["responses"]), f"{method} {path}"
    assert checked >= 10


def test_lists_are_cursor_paginated(schema: dict[str, Any]) -> None:
    components = schema["components"]["schemas"]
    for path, operations in schema["paths"].items():
        operation = operations.get("get")
        names = {p["name"] for p in (operation or {}).get("parameters", [])}
        if "cursor" not in names:
            continue
        assert "limit" in names, path
        ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        assert "next_cursor" in components[ref.rsplit("/", 1)[1]]["properties"], path


def test_only_signed_links_and_feeds_skip_the_token(schema: dict[str, Any]) -> None:
    open_paths = {"/v1/files/{token}", "/v1/tasks/feed.ics"}  # the link itself is the secret
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            assert bool(operation.get("security")) != (path in open_paths), f"{method} {path}"


def test_counts_that_move_dates_are_bounded_in_the_document(schema: dict[str, Any]) -> None:
    reminders = schema["components"]["schemas"]["RemindersIn"]["properties"]
    for field, bounds in {"task_offsets": (-30, 30), "doc_reminder_days": (1, 60)}.items():
        items = reminders[field]["items"]
        assert (items["minimum"], items["maximum"]) == bounds, field
    alerts = schema["components"]["schemas"]["ProbationSettingsIn"]["properties"]["alert_days"]
    assert (alerts["items"]["minimum"], alerts["items"]["maximum"]) == (1, 90)


def test_bodiless_answers_document_no_content(schema: dict[str, Any]) -> None:
    for path in (
        "/v1/check-ins/{checkin_id}/remind",
        "/v1/new-hires/{new_hire_id}/personal-info/request-correction",
    ):
        assert "content" not in schema["paths"][path]["post"]["responses"]["202"], path


def test_files_and_links_document_their_own_problems(schema: dict[str, Any]) -> None:
    expected = {
        ("/v1/new-hires/import", "post"): {"413"},
        ("/v1/offers/{offer_id}/document", "put"): {"413", "415"},
        ("/v1/contracts/{contract_id}/wet-ink", "post"): {"413", "415"},
        ("/v1/contracts/{contract_id}/countersign", "post"): {"410"},
        ("/v1/portal/claim", "post"): {"410"},
        ("/v1/portal/contract/sign", "post"): {"410"},
        ("/v1/portal/documents", "post"): {"413"},
        ("/v1/portal/uploads/{upload_id}/chunks/{index}", "put"): {"413"},
        ("/v1/portal/uploads/{upload_id}/complete", "post"): {"415"},
        ("/v1/portal/equipment/{item_id}/acknowledge", "post"): {"410"},
        ("/v1/files/{token}", "get"): {"410"},
    }
    for (path, method), statuses in expected.items():
        assert statuses <= set(schema["paths"][path][method]["responses"]), (method, path)


def test_problems_document_validation_issues_and_broken_rules(schema: dict[str, Any]) -> None:
    errors = schema["components"]["schemas"]["ProblemDetail"]["properties"]["errors"]
    items = next(option["items"] for option in errors["anyOf"] if option.get("type") == "array")
    assert [ref["$ref"].rsplit("/", 1)[1] for ref in items["anyOf"]] == [
        "ValidationIssue",
        "RuleViolation",
    ]


def test_available_stock_text_does_not_imply_legal_approval(schema: dict[str, Any]) -> None:
    paths = schema["paths"]
    base = paths["/v1/base-templates"]["get"]["summary"]
    probation = paths["/v1/probation-reviews/{review_id}/letter"]["post"]["summary"]
    assert "review before use" in base
    assert "portal" in probation
    for summary in (base, probation):
        assert "reviewed" not in summary.lower()
        assert "approved" not in summary.lower()
