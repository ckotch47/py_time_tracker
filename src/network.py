"""Общие настройки HTTP для приложения.

Раньше каждый вызов `requests` шёл без таймаута: при плохой сети окно
замирало на минуты. Здесь одно место, где задан таймаут и где его видно.
"""

from __future__ import annotations

import requests

# (соединение, чтение) в секундах
HTTP_TIMEOUT = (5, 20)


def get(url, **kwargs):
    kwargs.setdefault('timeout', HTTP_TIMEOUT)
    return requests.get(url, **kwargs)


def post(url, **kwargs):
    kwargs.setdefault('timeout', HTTP_TIMEOUT)
    return requests.post(url, **kwargs)
