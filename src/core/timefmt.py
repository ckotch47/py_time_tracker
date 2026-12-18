"""Форматирование времени: секунды ↔ ЧЧ:ММ:СС и рабочие дни.

Раньше эти функции жили в модуле авторизации (`yandex/service.py`), а
импортировались из окна статистики — теперь это общий `core`.
"""

from __future__ import annotations

import datetime


def timedelta_to_hms(duration, day_hours=24):
    days, seconds = duration.days, duration.seconds
    hours = days * day_hours + seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    return hours, minutes, seconds


def hms_to_second(duration, day_hours=8):
    days, seconds = duration.days, duration.seconds
    hours = days * day_hours + seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    return hours * 3600 + minutes * 60 + seconds


def second_to_human_view(sec, day_hours=8):
    """`3661` → `01:01:01`; нечисловое значение → `0:00:00`."""
    try:
        hours, minutes, seconds = timedelta_to_hms(
            datetime.timedelta(seconds=int(sec)), day_hours)
        return f'{hours:02d}:{minutes:02d}:{seconds:02d}'
    except (TypeError, ValueError):
        return '0:00:00'


def utcnow_iso():
    """Текущее время в UTC в формате, который принимает Tracker."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
