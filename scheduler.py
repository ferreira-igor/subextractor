#!/usr/bin/env python3
"""Run SubExtractor on a five-field cron schedule."""

import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter


logger = logging.getLogger(__name__)


def _stop(signum, frame):
    raise SystemExit(0)


def _run(args):
    process = subprocess.Popen(
        [sys.executable, "/app/subextractor.py", *args], start_new_session=True
    )
    try:
        return process.wait()
    finally:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            process.wait()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    schedule = os.environ.get("SCHEDULER", "0 5 * * *")
    timezone = os.environ.get("TZ", "America/Sao_Paulo")
    if not args:
        logger.error("Informe o caminho do vídeo ou da pasta.")
        return 1
    if len(schedule.split()) != 5 or not croniter.is_valid(schedule):
        logger.error("SCHEDULER deve ser uma expressão crontab válida de cinco campos: %r", schedule)
        return 1
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        logger.error("Fuso horário TZ inválido: %r", timezone)
        return 1

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    logger.info("Agendador iniciado: %s (%s)", schedule, timezone)
    while True:
        time.sleep(60 - time.time() % 60)
        now = datetime.now(zone).replace(second=0, microsecond=0)
        if croniter.match(schedule, now):
            logger.info("Iniciando execução agendada.")
            returncode = _run(args)
            if returncode:
                logger.error("Execução agendada terminou com código %d.", returncode)
            else:
                logger.info("Execução agendada concluída.")


if __name__ == "__main__":
    sys.exit(main())
