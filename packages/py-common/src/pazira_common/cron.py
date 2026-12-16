"""Runs a product's scheduled jobs where Kubernetes CronJobs are missing (Docker Compose).

One container per deployment. Each job is a process of its own (``python -m <module>``), so a fault
in one job never stops the others. Every job is safe to run twice, so an extra start is harmless.
"""

import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import structlog

TEHRAN = ZoneInfo("Asia/Tehran")
ALIVE = Path("/tmp/jobs-alive")  # noqa: S108 — touched every minute; the container's health check
MINUTE = timedelta(minutes=1)
LONGEST = 7200  # seconds; a job that hangs is stopped
CATCH_UP = 12 * 60  # minutes; jobs that came due while a long job ran still start


@dataclass(frozen=True)
class Job:
    name: str
    schedule: str  # five cron fields, Tehran time
    args: tuple[str, ...]


def _values(field: str, low: int, high: int) -> set[int]:
    found: set[int] = set()
    for part in field.split(","):
        span, _, step = part.partition("/")
        first, _, last = span.partition("-")
        if first == "*":
            start, end = low, high
        else:
            start = int(first)
            end = int(last) if last else (high if step else start)
        if not low <= start <= end <= high:
            raise ValueError(f"cron field out of range: {field}")
        found.update(range(start, end + 1, int(step or 1)))
    return found


def matches(schedule: str, at: datetime) -> bool:
    minute, hour, day, month, weekday = schedule.split()
    on_day = at.day in _values(day, 1, 31)
    on_weekday = at.isoweekday() % 7 in {value % 7 for value in _values(weekday, 0, 7)}
    # as cron does: with both fields given, one of them is enough
    right_day = on_day or on_weekday if "*" not in (day, weekday) else on_day and on_weekday
    return (
        at.minute in _values(minute, 0, 59)
        and at.hour in _values(hour, 0, 23)
        and at.month in _values(month, 1, 12)
        and right_day
    )


def due(jobs: Sequence[Job], after: datetime, until: datetime) -> list[Job]:
    """Jobs with a start in ``(after, until]``, each once."""
    minutes = min(int((until - after) / MINUTE), CATCH_UP)
    moments = [until - MINUTE * back for back in range(minutes)]
    return [job for job in jobs if any(matches(job.schedule, at) for at in moments)]


def start(job: Job) -> int:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", *job.args], check=False, timeout=LONGEST
    ).returncode


def run(
    jobs: Sequence[Job],
    stop: threading.Event,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(TEHRAN),
    launch: Callable[[Job], int] = start,
    alive: Path = ALIVE,
    pause: float = 5.0,
) -> None:
    log = structlog.get_logger()
    last = now().replace(second=0, microsecond=0)
    log.info("jobs_started", jobs=[job.name for job in jobs])
    while not stop.is_set():
        alive.touch()
        minute = now().replace(second=0, microsecond=0)
        ready = due(jobs, last, minute) if minute > last else []
        last = max(last, minute)
        for job in ready:
            if stop.is_set():
                return
            alive.touch()
            try:
                code = launch(job)
            except Exception:
                log.exception("job_failed", job=job.name)
                continue
            if code:
                log.error("job_failed", job=job.name, code=code)
        stop.wait(pause)


def main(jobs: Sequence[Job]) -> None:  # pragma: no cover - process entrypoint
    stop = threading.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.set())
    run(jobs, stop)
