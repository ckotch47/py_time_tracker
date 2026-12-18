"""Откуда взять токен Yandex Tracker.

Порядок: переменные окружения → настройки приложения (`data.db`) →
файл токена trackermcp (`~/.qatoria/trackermcp/tokens.json`).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

from .db import DB_PATH
from .errors import AuthError

TOKEN_FALLBACK = Path.home() / '.qatoria' / 'trackermcp' / 'tokens.json'

_auth = None
_auth_lock = threading.Lock()


def load_auth():
    env_token = os.environ.get('TRACKER_TOKEN')
    if env_token:
        return env_token, os.environ.get('TRACKER_ORG_ID', '')

    if DB_PATH.exists():
        try:
            con = sqlite3.connect(str(DB_PATH), timeout=5)
            try:
                row = con.execute('select token, org_id from settings where id = 1').fetchone()
            finally:
                con.close()
            if row and row[0]:
                return row[0], row[1] or ''
        except sqlite3.Error:
            pass

    if TOKEN_FALLBACK.exists():
        try:
            data = json.loads(TOKEN_FALLBACK.read_text())
        except (OSError, ValueError):
            data = {}
        if data.get('access_token'):
            return data['access_token'], data.get('org_id') or ''

    raise AuthError(
        'Нет токена Yandex Tracker.\n\n'
        'Варианты:\n'
        '1. Войти в приложении: меню → Settings → Reset (QR-код).\n'
        '2. Задать переменные окружения TRACKER_TOKEN и TRACKER_ORG_ID.'
    )


def get_auth():
    """Токен и org-id; читаются один раз и кешируются до сброса."""
    global _auth
    with _auth_lock:
        if _auth is None:
            _auth = load_auth()
        return _auth


def invalidate():
    """Сбросить кеш токена, чтобы прочитать настройки заново."""
    global _auth
    with _auth_lock:
        _auth = None
