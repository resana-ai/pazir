"""Text PostgreSQL cannot store (U+0000, unpaired surrogates) is a 422 problem at the edge."""

import json

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from pazira_api.errors import ProblemDetail, ValidationIssue, install_problem_handlers
from pazira_api.textguard import MAX_ISSUES, TextGuard, json_issues, url_issues

JSON = {"content-type": "application/json"}


def _echo_app() -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    app.add_middleware(TextGuard)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, str]:
        return {"body": (await request.body()).decode()}

    return app


def test_keys_and_strings_are_checked_in_document_order() -> None:
    document = json.loads(
        '{"ok": "\\ud83d\\ude00", "a\\u0000": 1, "b": ["x", "\\ud800", {"c": "y\\u0000"}]}'
    )
    assert [(i["loc"], i["type"]) for i in json_issues(document)] == [
        (["body", "a\\u0000"], "null_character"),
        (["body", "b", 1], "unpaired_surrogate"),
        (["body", "b", 2, "c"], "null_character"),
    ]
    assert json_issues({"name": "نیلوفر", "n": 3, "items": [None, True, 1.5]}) == []
    assert len(json_issues(["\x00"] * (MAX_ISSUES + 5))) == MAX_ISSUES


def test_null_characters_in_the_path_and_query_are_found() -> None:
    scope = {"path": "/v1/new-hires/a\x00b", "query_string": b"status=x%00y&q=ok&k%00=1"}
    assert [i["loc"] for i in url_issues(scope)] == [
        ["path"],
        ["query", "status"],
        ["query", "k\\u0000"],
    ]
    assert url_issues({"path": "/v1/tasks", "query_string": b"status=%D8%A8&limit=5"}) == []


def test_unstorable_json_is_a_422_problem_with_validation_issues() -> None:
    client = TestClient(_echo_app())
    refused = client.post(
        "/echo?limit=5",
        content=b'{"legal_name": "\\u0000\\u00e7", "quiet_hours": {"\\udbf9x": 1}}',
        headers={**JSON, "Accept-Language": "en"},
    )
    assert refused.status_code == 422
    assert refused.headers["content-type"] == "application/problem+json"
    problem = ProblemDetail.model_validate(refused.json())
    assert (problem.code, problem.title, problem.instance) == (
        "validation_error",
        "Invalid input",
        "/echo",
    )
    assert problem.errors is not None
    assert all(isinstance(issue, ValidationIssue) for issue in problem.errors)
    assert [issue.model_dump(include={"loc", "type"}) for issue in problem.errors] == [
        {"loc": ["body", "legal_name"], "type": "null_character"},
        {"loc": ["body", "quiet_hours", "\\udbf9x"], "type": "unpaired_surrogate"},
    ]
    in_query = client.post("/echo?status=a%00", content=b"{}", headers=JSON)
    assert in_query.status_code == 422
    assert in_query.json()["errors"][0]["loc"] == ["query", "status"]


def test_the_route_gets_the_same_bytes_and_other_bodies_pass_untouched() -> None:
    client = TestClient(_echo_app())
    body = '{"name": "نیلوفر", "emoji": "\\ud83d\\ude00"}'
    for media_type in ("application/json", "application/merge-patch+json; charset=utf-8"):
        sent = client.post("/echo", content=body.encode(), headers={"content-type": media_type})
        assert sent.json() == {"body": body}
    assert client.post("/echo", content=b"a\x00b", headers={"content-type": "text/csv"}).json() == {
        "body": "a\x00b"
    }
    not_json = client.post("/echo", content=b'{"name": "\\u0000', headers=JSON)
    assert not_json.json() == {"body": '{"name": "\\u0000'}
