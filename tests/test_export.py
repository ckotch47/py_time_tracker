"""Формат чисел, таблицы экспорта и офлайн-пересчёт."""

import datetime as dt

import pytest

from src.report import aggregate, export, format as fmt
from src.report import http


def test_fmt_hours():
    assert fmt.fmt_h(1234.45) == '1\u00a0234,5'
    assert fmt.fmt_h(None) == '—'
    assert fmt.fmt_int(10731) == '10\u00a0731'


def test_export_projects(snapshot):
    headers, rows = export.projects_table(snapshot['projects'])
    assert headers[0] == 'Проект' and 'Ср. QA на задачу, %' in headers
    osh = next(row for row in rows if row[0].startswith('Онлайн-Школа'))
    assert osh[1] == 2          # задач
    assert osh[8] == 50.0       # средний QA на задачу, %


def test_export_tasks(snapshot):
    tasks = [row for row in snapshot['tasks'] if row['total'] > 0]
    headers, rows = export.tasks_table(tasks)
    assert headers[-1] == 'Статус'
    assert 'Всего за всё время, ч' in headers
    first = rows[0]
    assert len(first) == len(headers)


def test_export_people_and_months(snapshot):
    headers, rows = export.people_table(snapshot['people'], snapshot['roles'])
    assert headers[-1] == 'Обоснование авто-разметки'
    assert any(row[1] == 'QA' for row in rows)

    headers, rows = export.months_table(snapshot['months'])
    assert headers[0] == 'Месяц'
    assert [row[0] for row in rows] == ['2026-05', '2026-06']


def test_snapshot_without_sync_does_not_touch_network(snapshot, monkeypatch):
    """Смена периода не должна требовать сети: данные считаются из кеша."""
    def boom(*args, **kwargs):
        raise AssertionError('сеть не должна вызываться без sync_data=True')

    monkeypatch.setattr(http, 'request', boom)
    data = aggregate.snapshot(dt.date(2020, 1, 1), dt.date(2030, 1, 1), sync_data=False)
    assert data['summary']['total'] == 42.0  # + часы 2024 года, они тоже в кеше
