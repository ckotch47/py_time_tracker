"""Иконки приложения в каталоге данных.

Скачивание идёт с таймаутом и не роняет запуск: если сети нет, приложение
стартует без части иконок, а причина остаётся в логе.
"""

import logging
import os

from src import network
from ..sqlite.service import get_path

log = logging.getLogger(__name__)

path = get_path()
folder = 'assets'
files = [
    "play.png",
    "stop.png",
    "history.png",
    "time.png",
    "time_black.png"
]

ASSETS_URL = 'https://raw.githubusercontent.com/ckotch47/py_time_tracker/origin/assets'


def check_and_download_files():
    os.makedirs(f'{path}/{folder}', exist_ok=True)

    for name in files:
        target = f'{path}/{folder}/{name}'
        if os.path.isfile(target):
            continue
        try:
            response = network.get(f'{ASSETS_URL}/{name}', allow_redirects=True)
        except Exception:  # noqa: BLE001 - нет сети: работаем с тем, что есть
            log.warning('Не удалось скачать %s', name, exc_info=True)
            continue
        if response.status_code != 200:
            log.warning('Ресурс %s вернул %s', name, response.status_code)
            continue
        with open(target, 'wb') as file:
            file.write(response.content)
