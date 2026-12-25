import pytest
import structlog

from resana_core.kit.telemetry import setup_logging


def test_a_traceback_shows_no_local_values(capsys: pytest.CaptureFixture[str]) -> None:
    structlog.reset_defaults()
    setup_logging("core-test")
    held = "a-value-only-the-program-holds"
    try:
        [].pop(len(held))
    except IndexError:
        structlog.get_logger().exception("job_failed")
    out = capsys.readouterr().out
    assert "job_failed" in out
    assert "IndexError" in out
    assert held not in out
