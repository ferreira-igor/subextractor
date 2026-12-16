"""Consistent stderr logging configuration."""

import logging


def setup_logging(level: str) -> None:
    root = logging.getLogger()
    # Remove handlers antigos para não duplicar mensagens em chamadas repetidas na mesma execução.
    root.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper()))
