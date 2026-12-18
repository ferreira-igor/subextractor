from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import scheduler


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SCHEDULER", "60 * * * *"),
        ("SCHEDULER", "* * * * * *"),
        ("TZ", "Invalid/Timezone"),
    ],
)
def test_invalid_configuration_fails_before_scheduling(monkeypatch, name, value):
    monkeypatch.setenv("SCHEDULER", "0 5 * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    monkeypatch.setenv(name, value)
    assert scheduler.main(["/media"]) == 1


def test_scheduled_run_uses_requested_timezone_and_arguments(monkeypatch):
    monkeypatch.setenv("SCHEDULER", "0 5 * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    calls = []

    class Clock:
        @staticmethod
        def now(zone):
            assert zone == ZoneInfo("America/Sao_Paulo")
            return datetime(2026, 12, 18, 5, 0, 10, tzinfo=zone)

    def sleep(_):
        if calls:
            raise StopIteration

    def run(args):
        calls.append(args)
        return 0

    monkeypatch.setattr(scheduler, "datetime", Clock)
    monkeypatch.setattr(scheduler.time, "sleep", sleep)
    monkeypatch.setattr(scheduler, "_run", run)
    with pytest.raises(StopIteration):
        scheduler.main(["/media", "--langs", "pt"])
    assert calls == [["/media", "--langs", "pt"]]


def test_scheduled_failure_is_reported(monkeypatch, caplog):
    monkeypatch.setenv("SCHEDULER", "* * * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    calls = []

    def sleep(_):
        if calls:
            raise StopIteration

    def run(args):
        calls.append(True)
        return 2

    monkeypatch.setattr(scheduler.time, "sleep", sleep)
    monkeypatch.setattr(scheduler, "_run", run)
    with pytest.raises(StopIteration):
        scheduler.main(["/media"])
    assert "código 2" in caplog.text


def test_scheduler_does_not_run_outside_scheduled_minute(monkeypatch):
    monkeypatch.setenv("SCHEDULER", "0 5 * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    sleeps = []
    calls = []

    class Clock:
        @staticmethod
        def now(zone):
            return datetime(2026, 12, 18, 4, 59, tzinfo=zone)

    def sleep(_):
        sleeps.append(True)
        if len(sleeps) == 2:
            raise StopIteration

    monkeypatch.setattr(scheduler, "datetime", Clock)
    monkeypatch.setattr(scheduler.time, "sleep", sleep)
    monkeypatch.setattr(scheduler, "_run", lambda args: calls.append(args))
    with pytest.raises(StopIteration):
        scheduler.main(["/media"])
    assert not calls


def test_stopping_scheduler_terminates_running_process_group(monkeypatch):
    calls = []

    class Process:
        pid = 123

        def wait(self):
            if not calls:
                raise SystemExit(0)
            return -15

        def poll(self):
            return None

    monkeypatch.setattr(scheduler.subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(scheduler.os, "killpg", lambda pid, sig: calls.append((pid, sig)))
    with pytest.raises(SystemExit):
        scheduler._run(["/media"])
    assert calls == [(123, scheduler.signal.SIGTERM)]
