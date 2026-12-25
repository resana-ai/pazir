"""Process entrypoints: the OpenAPI export and the job runner."""

import json
from typing import Any

import pytest

from pazira_api.export_openapi import main as export_openapi
from pazira_api.jobs import JobContext, run_job


def test_export_openapi_prints_the_schema(capsys: pytest.CaptureFixture[str]) -> None:
    export_openapi()
    schema = json.loads(capsys.readouterr().out)
    assert schema["info"]["title"] == "pazira API"
    assert "/v1/me" in schema["paths"]


def test_jobs_run_to_completion() -> None:
    seen: list[Any] = []

    async def job(ctx: JobContext) -> int:
        seen.append(ctx.settings.env)
        return 3

    run_job("probe", job)
    assert seen == ["test"]
