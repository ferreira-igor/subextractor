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
    monkeypatch.delenv("LANGS", raising=False)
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


def test_environment_options_translate_to_cli_arguments(monkeypatch):
    values = {
        "STARTUP_SCAN": "1",
        "LANGS": "en,pt,pt-BR",
        "INCLUDE_FORCED": "0",
        "INCLUDE_SDH": "0",
        "IGNORE_VOBSUB": "0",
        "IGNORE_COMMENTARY": "1",
        "IGNORE_SIGNS_SONGS": "1",
        "UNKNOWN_LANG": "skip",
        "OVERWRITE": "0",
        "DRY_RUN": "1",
        "LOG_LEVEL": "DEBUG",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    assert scheduler._environment_options() == (
        True,
        [
            "--include-forced", "n",
            "--include-sdh", "n",
            "--ignore-vobsub", "n",
            "--ignore-commentary", "y",
            "--ignore-signs-songs", "y",
            "--overwrite", "n",
            "--dry-run", "y",
            "--langs", "en,pt,pt-BR",
            "--unknown-lang", "skip",
            "--log-level", "DEBUG",
        ],
    )


def test_invalid_boolean_environment_value_fails(monkeypatch):
    monkeypatch.setenv("SCHEDULER", "0 5 * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    monkeypatch.setenv("INCLUDE_SDH", "m")
    assert scheduler.main(["/media"]) == 1


def test_startup_scan_runs_before_scheduled_scan(monkeypatch):
    monkeypatch.setenv("SCHEDULER", "0 5 * * *")
    monkeypatch.setenv("TZ", "America/Sao_Paulo")
    monkeypatch.setenv("STARTUP_SCAN", "1")
    monkeypatch.setenv("LANGS", "en,pt")
    calls = []
    sleeps = []

    class Clock:
        @staticmethod
        def now(zone):
            return datetime(2026, 12, 18, 5, 0, tzinfo=zone)

    def sleep(_):
        sleeps.append(True)
        if len(sleeps) == 2:
            raise StopIteration

    monkeypatch.setattr(scheduler, "datetime", Clock)
    monkeypatch.setattr(scheduler.time, "sleep", sleep)
    monkeypatch.setattr(scheduler, "_run", lambda args: calls.append(args) or 0)
    with pytest.raises(StopIteration):
        scheduler.main(["/media"])
    expected_args = ["/media", "--langs", "en,pt"]
    assert calls == [expected_args, expected_args]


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
