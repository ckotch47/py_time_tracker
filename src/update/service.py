"""Проверка новой версии на GitHub.

Сеть может быть недоступна — приложение должно запускаться всё равно,
поэтому любые ошибки здесь только логируются.
"""

import logging

from tkinter import messagebox

from src import network

log = logging.getLogger(__name__)

self_version = 'v0.0.4'


def latest_version(timeout=(3, 5)):
    response = network.get('https://github.com/ckotch47/py_time_tracker/releases/latest',
                           allow_redirects=True, timeout=timeout)
    return response.url.rstrip('/').split('/')[-1]


def check_last_releases():
    try:
        latest = latest_version()
    except Exception:  # noqa: BLE001 - нет сети/таймаут: не мешаем запуску
        log.debug('Не удалось проверить обновления', exc_info=True)
        return None

    if latest and latest != self_version:
        messagebox.showinfo(message=f'Update to new releases {latest}')
    return latest
