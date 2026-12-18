"""Таймер: считает реальное прошедшее время и отправляет worklog.

Время считается по `time.monotonic()` от момента старта, поэтому сон ноутбука
и подвисания системы не «съедают» часы. Сеть не блокирует интерфейс.
"""

import datetime
import logging
import re
import threading
import time
import tkinter
from tkinter import StringVar, messagebox

import isodate

from ..history.service import History
from ..yandex.service import login

# Ключ задачи в свободном тексте или ссылке: OSH-123, BACKLOG-477.
KEY_PATTERN = re.compile(r'\b([A-Z][A-Z0-9]{1,9}-\d{1,7})\b')

TICK = 0.5

log = logging.getLogger(__name__)


def parse_issue_key(link):
    """`https://tracker.yandex.ru/osh-123` или `OSH-123` → `OSH-123`."""
    if not link:
        return None
    match = KEY_PATTERN.search(link.upper())
    return match.group(1) if match else None


class Timer:
    def __init__(self, root_frame):
        self.name = None
        self.root_frame = root_frame
        self.history = History(root_frame)
        self._started = None       # time.monotonic() на момент старта
        self._started_iso = None   # время старта для worklog

        self.play = False
        self.timer_s = 0
        self.time = StringVar()
        self.time.set(str(datetime.timedelta(seconds=0)))

    # ---------------------------------------------------------------- счёт

    def elapsed(self):
        if self._started is None:
            return self.timer_s
        return int(time.monotonic() - self._started)

    def start(self):
        while self.play:
            self.timer_s = self.elapsed()
            self.time.set(str(datetime.timedelta(seconds=self.timer_s)))
            time.sleep(TICK)
        self.timer_s = self.elapsed()

    def loop(self, name: str = '1'):
        if self.play:
            return
        self.name = name
        self.timer_s = 0
        self._started = time.monotonic()
        self._started_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
        self.play = True
        self.time.set(str(datetime.timedelta(seconds=0)))
        threading.Thread(target=self.start, daemon=True).start()

    # ---------------------------------------------------------------- стоп

    def stop(self, name=None, link=None):
        if name:
            self.name = name

        seconds = self.elapsed() if (self.play or self._started is not None) else self.timer_s
        started = self._started_iso
        self.play = False
        self._started = None
        self._started_iso = None
        self.timer_s = 0
        self.time.set(str(datetime.timedelta(seconds=0)))

        if seconds <= 0:
            return

        key = parse_issue_key(link)
        if not key:
            self.history.save(str(seconds), self.name, datetime.datetime.now().isoformat(), link)
            return

        started = started or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
        threading.Thread(target=self._send, args=(key, seconds, self.name, link, started),
                         daemon=True).start()

    def _send(self, key, seconds, name, link, started):
        """Отправка в фоне: UI не ждёт сеть."""
        try:
            data = login.write_worklog(key, started, str(seconds), name)
            hours = isodate.parse_duration(data['duration']).total_seconds()
            self._in_ui(self.history.save, hours, data.get('comment', ''),
                        data['createdAt'], data['issue']['key'], data['issue']['display'])
        except Exception as error:  # noqa: BLE001 - показываем пользователю
            self._in_ui(self._save_failed, seconds, name, link, error)

    def _in_ui(self, func, *args):
        try:
            if not self.root_frame.winfo_exists():
                log.debug('Окно закрыто, отложенное действие пропущено')
                return
            self.root_frame.after(0, lambda: func(*args))
        except Exception:  # noqa: BLE001 - окно могли закрыть
            log.debug('Не удалось выполнить действие в UI', exc_info=True)

    def _save_failed(self, seconds, name, link, error):
        self.history.save(str(seconds), name, datetime.datetime.now().isoformat(), link, '', True)
        try:
            messagebox.showerror('Not sent into tracker', error)
        except tkinter.TclError:
            log.warning('Списание не отправлено, окно уже закрыто: %s', error)
