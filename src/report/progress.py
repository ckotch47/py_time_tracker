"""Прогресс синхронизации: что и сколько уже загружено.

Читается из UI-потока (`progress()`), пишется воркером синхронизации
(`set_progress`), поэтому доступ под замком.
"""

from __future__ import annotations

import threading

PROGRESS = {'stage': 'idle', 'done': 0, 'total': 0}
_lock = threading.Lock()


def set_progress(**kwargs):
    with _lock:
        PROGRESS.update(kwargs)


def progress():
    with _lock:
        return dict(PROGRESS)
