"""The Compose scheduler starts each job at the minutes its cron line names."""

import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from pazira_common.cron import TEHRAN, Job, due, matches, run

DAY = datetime(2026, 12, 26, 3, 0, tzinfo=TEHRAN)  # a Saturday


@pytest.mark.parametrize(
    ("schedule", "at", "expected"),
    [
        ("0 3 * * *", DAY, True),
        ("0 3 * * *", DAY.replace(minute=1), False),
        ("*/15 * * * *", DAY.replace(minute=45), True),
        ("*/15 * * * *", DAY.replace(minute=46), False),
        ("0 3 * * 6", DAY, True),
        ("0 3 * * 5", DAY, False),
        ("47 8-18 * * 6,0,1,2,3", DAY.replace(hour=18, minute=47), True),
        ("47 8-18 * * 6,0,1,2,3", DAY.replace(hour=19, minute=47), False),
        ("0 10 1 * *", DAY.replace(month=12, day=1, hour=10), True),
        ("0 3 1 * 6", DAY, True),
    ],
)
def test_a_cron_line_names_its_minutes(schedule: str, at: datetime, expected: bool) -> None:
    assert matches(schedule, at) is expected


def test_a_field_out_of_range_is_refused() -> None:
    with pytest.raises(ValueError, match="out of range"):
        matches("61 * * * *", DAY)


def test_jobs_that_came_due_during_a_long_job_still_start_once() -> None:
    jobs = [Job("often", "*/5 * * * *", ("a",)), Job("daily", "0 9 * * *", ("b",))]
    assert [job.name for job in due(jobs, DAY, DAY + timedelta(minutes=30))] == ["often"]
    assert due(jobs, DAY, DAY) == []


def test_one_failing_job_does_not_stop_the_next(tmp_path: Path) -> None:
    stop = threading.Event()
    times = iter([DAY - timedelta(minutes=1), DAY])
    started: list[str] = []

    def launch(job: Job) -> int:
        started.append(job.name)
        if job.name == "first":
            raise RuntimeError("broken")
        stop.set()
        return 1

    jobs = [Job("first", "0 3 * * *", ("a",)), Job("second", "0 3 * * *", ("b",))]
    run(jobs, stop, now=lambda: next(times), launch=launch, alive=tmp_path / "alive", pause=0)
    assert started == ["first", "second"]
    assert (tmp_path / "alive").exists()
