"""Логи приложения: файл рядом с `data.db`, с ротацией.

Нужны, чтобы ошибки из `except` не пропадали молча: раньше часть из них
печаталась в stdout, которого у оконного приложения нет.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .sqlite.service import get_path

LOG_NAME = 'app.log'


def setup_logging(level=logging.INFO):
    root = logging.getLogger()
    if any(isinstance(handler, RotatingFileHandler) for handler in root.handlers):
        return root

    path = Path(get_path()) / LOG_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding='utf-8')
    except OSError:
        handler = logging.StreamHandler()

    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s %(name)s: %(message)s'))
    root.addHandler(handler)
    root.setLevel(level)
    return root
