"""Точка входа: логи, ресурсы и запуск главного окна."""

from __future__ import annotations

from .app import WMain
from .logs import setup_logging

# Экземпляр создаётся в `run()`, а не при импорте: импорт модуля не должен
# открывать окно и ходить в сеть.
w_main = None


def run():
    global w_main
    setup_logging()

    # Ресурсы нужны до создания окна, но после настройки логов: при отсутствии
    # сети приложение всё равно запускается, причина остаётся в app.log.
    from .file.service import check_and_download_files
    check_and_download_files()

    if w_main is None:
        w_main = WMain()
    w_main.main()
