"""Run external tools while keeping long extraction steps visible in the log."""

import logging
import queue
import re
import subprocess
import threading
import time
from typing import Callable, List, Optional, Sequence


_GUI_PERCENT = re.compile(r"#GUI#progress\s+(\d+(?:\.\d+)?)%")


def mkvextract_progress(line: str) -> Optional[float]:
    """Read the percentage emitted by mkvextract's GUI progress protocol."""
    match = _GUI_PERCENT.search(line)
    return float(match.group(1)) if match else None


def run_with_progress(
    command: Sequence[str],
    label: str,
    logger: logging.Logger,
    progress_parser: Optional[Callable[[str], Optional[float]]] = None,
    heartbeat_seconds: float = 10.0,
    capture_output: bool = True,
) -> subprocess.CompletedProcess:
    """Run a command, logging real percentages or periodic signs of activity."""
    started = time.monotonic()
    logger.info("%s iniciado", label)

    if not capture_output:
        process = subprocess.Popen(list(command))
        last_heartbeat = started
        while process.poll() is None:
            time.sleep(min(1.0, heartbeat_seconds))
            now = time.monotonic()
            if now - last_heartbeat >= heartbeat_seconds and process.poll() is None:
                elapsed = _elapsed(time.monotonic() - started)
                logger.info("%s em andamento há %s", label, elapsed)
                last_heartbeat = now
        return subprocess.CompletedProcess(list(command), process.returncode, "", "")

    process = subprocess.Popen(
        list(command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    lines: queue.Queue = queue.Queue()

    def collect_output() -> None:
        if process.stdout is None:
            return
        for output_line in process.stdout:
            lines.put(output_line.rstrip("\r\n"))
        lines.put(None)

    reader = threading.Thread(target=collect_output, daemon=True)
    reader.start()
    output_tail: List[str] = []
    last_percent = None
    last_heartbeat = time.monotonic()
    finished_reading = False

    while not finished_reading:
        try:
            line = lines.get(timeout=min(1.0, heartbeat_seconds))
        except queue.Empty:
            line = ""

        now = time.monotonic()
        if line is None:
            finished_reading = True
        elif line:
            output_tail.append(line)
            if len(output_tail) > 40:
                del output_tail[0]
            if progress_parser:
                percent = progress_parser(line)
                if percent is not None:
                    percent = max(0.0, min(100.0, percent))
                    rounded_percent = int(percent)
                    if rounded_percent != last_percent:
                        logger.info("%s: %d%%", label, rounded_percent)
                        last_percent = rounded_percent

        if now - last_heartbeat >= heartbeat_seconds and not finished_reading:
            elapsed = _elapsed(now - started)
            if last_percent is None:
                logger.info("%s em andamento há %s", label, elapsed)
            else:
                logger.info("%s em andamento: %d%% após %s", label, last_percent, elapsed)
            last_heartbeat = now

    returncode = process.wait()
    reader.join()
    return subprocess.CompletedProcess(list(command), returncode, "\n".join(output_tail), "")


def _elapsed(seconds: float) -> str:
    total = int(seconds)
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return "{:02d}:{:02d}:{:02d}".format(hours, minutes, seconds)
    return "{:02d}:{:02d}".format(minutes, seconds)
