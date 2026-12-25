"""The Compose schedule and the Helm CronJobs name the same jobs at the same times."""

import importlib.util
import re
from pathlib import Path

import pytest

from pazira_api.jobs.schedule import JOBS
from pazira_common.cron import Job

VALUES = Path(__file__).resolve().parents[4] / "deploy/helm/pazira/values.yaml"


def helm_jobs() -> set[tuple[str, str, tuple[str, ...]]]:
    block = VALUES.read_text().split("\ncronJobs:\n", 1)[1].split("\n\n", 1)[0]
    rows = re.findall(r'name: ([\w-]+), schedule: "([^"]+)", args: \[([^\]]+)\]', block)
    return {(name, when, tuple(re.findall(r'"([^"]+)"', args))) for name, when, args in rows}


def test_compose_runs_what_kubernetes_runs() -> None:
    assert {(job.name, job.schedule, job.args) for job in JOBS} == helm_jobs()


@pytest.mark.parametrize("job", JOBS, ids=lambda job: job.name)
def test_every_job_exists(job: Job) -> None:
    assert importlib.util.find_spec(job.args[0]) is not None
