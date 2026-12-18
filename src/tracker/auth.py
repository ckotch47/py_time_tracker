"""OAuth Yandex: обмен кода на токены и обновление access token.

Без Tkinter и без записи в базу — только HTTP и разбор ответа. Сохранение
токенов и показ окна входа остаются вызывающему коду.
"""

from __future__ import annotations

import logging

from src import network
from src.yandex.yandex import yandex

OAUTH_URL = 'https://oauth.yandex.ru/token'

log = logging.getLogger(__name__)


def _token_request(payload):
    try:
        response = network.post(OAUTH_URL, data=payload)
    except Exception:  # noqa: BLE001 - нет сети: вызывающий покажет вход
        log.warning('OAuth недоступен', exc_info=True)
        return None
    if response.status_code != 200:
        log.warning('OAuth вернул %s', response.status_code)
        return None
    data = response.json()
    return data if data.get('access_token') else None


def exchange_code(code):
    """Меняет код авторизации на пару access/refresh."""
    if not code:
        return None
    return _token_request({
        'grant_type': 'authorization_code',
        'code': code,
        'client_id': yandex.app_id,
        'client_secret': yandex.app_password,
    })


def refresh(refresh_token):
    """Обновляет access token по refresh token."""
    if not refresh_token:
        return None
    return _token_request({
        'grant_type': 'refresh_token',
        'refresh_token': refresh_token,
        'client_id': yandex.app_id,
        'client_secret': yandex.app_password,
    })
