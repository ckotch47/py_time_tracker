"""Бизнес-правила отчёта: что считаем тестированием и что вообще учитываем.

Правила намеренно живут отдельно от данных и UI: их меняют чаще всего, и
именно они объясняют цифры в отчёте.
"""

from __future__ import annotations

import re

EXCLUDE_TYPES = {'Встречи и звонки', 'Epic', 'Веха', 'Документы'}
QA_TYPES = {'Тестирование'}
EXCLUDE_QUEUES = {'OT'}
EXCLUDE_SUMMARY = re.compile(
    r'праздничн|больничн|отпуск|простой|дейлик|ежедневн|организационн|задача для лидов',
    re.IGNORECASE,
)

_DURATION = re.compile(r'P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?')


def iso_hours(value):
    """`PT1H30M` → 1.5 часа. Некорректная строка → 0."""
    match = _DURATION.fullmatch(value or '')
    if not match:
        return 0.0
    weeks, days, hours, minutes, seconds = match.groups()
    return (int(weeks or 0) * 7 + int(days or 0)) * 24 \
        + int(hours or 0) + int(minutes or 0) / 60 + float(seconds or 0) / 3600


def classify(issue_type, author, qa_names):
    """Роль часа: `dev`, `qa` или `other` (не учитывается) + причина."""
    if issue_type in EXCLUDE_TYPES:
        return 'other', 'тип-исключение'
    if issue_type in QA_TYPES:
        return 'qa', 'тип «Тестирование»'
    if author in qa_names:
        return 'qa', 'список QA'
    return 'dev', 'разработчик'
