"""Таймер: разбор ключа задачи и честный подсчёт времени."""

import threading
import time

import pytest

from src.timer.service import KEY_PATTERN, Timer, parse_issue_key


@pytest.mark.parametrize('text,expected', [
    ('OSH-123', 'OSH-123'),
    ('osh-123', 'OSH-123'),
    ('https://tracker.yandex.ru/osh-123', 'OSH-123'),
    ('https://tracker.yandex.ru/backlog-477?filter=1', 'BACKLOG-477'),
    ('Задача OSH-42, посмотреть', 'OSH-42'),
    ('', None),
    (None, None),
    ('просто текст', None),
    ('-', None),
    ('123', None),
])
def test_parse_issue_key(text, expected):
    assert parse_issue_key(text) == expected


def test_key_pattern_does_not_match_bare_dash():
    assert not KEY_PATTERN.search(' - ')
    assert not KEY_PATTERN.search('OSH-')


class FakeClock:
    """Подменяет time.monotonic, чтобы не ждать реальные секунды."""

    def __init__(self, value=1000.0):
        self.value = value

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def test_elapsed_uses_monotonic(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock)

    timer = Timer.__new__(Timer)     # без Tk: нужен только счётчик
    timer.timer_s = 0
    timer._started = clock()
    clock.advance(90)
    assert timer.elapsed() == 90

    clock.advance(3600)               # «ноутбук спал час»
    assert timer.elapsed() == 3690


def test_elapsed_without_start_returns_last_value():
    timer = Timer.__new__(Timer)
    timer._started = None
    timer.timer_s = 42
    assert timer.elapsed() == 42


class DummyVar:
    def __init__(self):
        self.value = None

    def set(self, value):
        self.value = value


def test_stop_without_start_does_nothing():
    timer = Timer.__new__(Timer)
    timer._started = None
    timer._started_iso = None
    timer.timer_s = 0
    timer.play = False
    timer.history = None
    timer.name = ''
    timer.time = DummyVar()
    timer.stop()  # не должно падать и не должно ничего сохранять
    assert timer.timer_s == 0
