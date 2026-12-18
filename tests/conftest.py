"""Общие фикстуры тестов отчёта.

База отчёта создаётся один раз во временном каталоге: `db.DB_PATH` читается
из переменной `PYTIMETRACKER_DB` при импорте, поэтому она выставляется до
импорта пакета.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP_DIR = Path(tempfile.mkdtemp(prefix='timetracker-report-tests-'))
os.environ['PYTIMETRACKER_DB'] = str(_TMP_DIR / 'data.db')

from src.report import aggregate, db  # noqa: E402  (после настройки окружения)


ISSUES = [
    # key, queue, queue_name, type, summary, status, assignee, qa
    ('OSH-1', 'OSH', 'Онлайн-Школа', 'Задача', 'Разработка фичи', 'Открыт', 'Иван', '[]'),
    ('OSH-2', 'OSH', 'Онлайн-Школа', 'Тестирование', 'Тестирование фичи', 'Открыт', 'Анна', '[]'),
    ('PN-1', 'PN', 'Понимаю', 'Ошибка', 'Баг на проде', 'Решен', 'Иван', '["Анна"]'),
    ('OSH-5', 'OSH', 'Онлайн-Школа', 'Задача', 'Старая задача', 'Закрыт', 'Иван', '[]'),
    ('OT-1', 'OT', 'Оргвопросы', 'Задача', 'Орг', 'Открыт', 'Иван', '[]'),
    ('OSH-3', 'OSH', 'Онлайн-Школа', 'Задача', 'Отпуск сотрудника', 'Закрыт', 'Иван', '[]'),
    ('OSH-4', 'OSH', 'Онлайн-Школа', 'Встречи и звонки', 'Созвон', 'Закрыт', 'Иван', '[]'),
]

# key, author, duration, hours, start, day
WORKLOGS = [
    ('OSH-1', 'Иван', 'PT10H', 10.0, '2026-05-10T10:00:00.000+0000', '2026-05-10'),
    ('OSH-1', 'Пётр', 'PT2H', 2.0, '2026-05-11T10:00:00.000+0000', '2026-05-11'),
    ('OSH-1', 'Иван', 'PT5H', 5.0, '2024-03-01T10:00:00.000+0000', '2024-03-01'),
    ('OSH-2', 'Анна', 'PT8H', 8.0, '2026-05-12T10:00:00.000+0000', '2026-05-12'),
    ('PN-1', 'Анна', 'PT4H', 4.0, '2026-06-01T10:00:00.000+0000', '2026-06-01'),
    ('PN-1', 'Иван', 'PT6H', 6.0, '2026-06-01T12:00:00.000+0000', '2026-06-01'),
    ('OSH-5', 'Иван', 'PT7H', 7.0, '2024-04-01T10:00:00.000+0000', '2024-04-01'),
    # мусорные данные: исключаемая очередь, контейнер и тип
    ('OT-1', 'Иван', 'PT100H', 100.0, '2026-05-01T10:00:00.000+0000', '2026-05-01'),
    ('OSH-3', 'Иван', 'PT50H', 50.0, '2026-05-02T10:00:00.000+0000', '2026-05-02'),
    ('OSH-4', 'Иван', 'PT30H', 30.0, '2026-05-03T10:00:00.000+0000', '2026-05-03'),
    # опечатка года в Tracker — должна отбрасываться
    ('OSH-1', 'Иван', 'PT1H', 1.0, '0124-01-02T19:06:00.000+0000', '0124-01-02'),
]

ROLES = [('Анна', 'qa', ''), ('Иван', 'dev', ''), ('Пётр', 'dev', '')]


@pytest.fixture(scope='session')
def db_connection():
    con = db.connect()
    db.ensure(con)
    con.executemany(
        'insert into report_issues(key, queue, queue_name, type, summary, status, '
        'assignee, qa, spent, created_at, resolved_at, worklog_loaded) '
        'values (?, ?, ?, ?, ?, ?, ?, ?, null, null, null, 1)',
        ISSUES,
    )
    con.executemany(
        'insert into report_worklogs(issue_key, author, duration, hours, start, day) '
        'values (?, ?, ?, ?, ?, ?)',
        WORKLOGS,
    )
    con.executemany('insert into report_roles(name, role, comment) values (?, ?, ?)', ROLES)
    con.commit()
    yield con
    con.close()


@pytest.fixture(scope='session')
def snapshot(db_connection):
    import datetime as dt

    return aggregate.snapshot(dt.date(2026, 1, 1), dt.date(2026, 12, 31), sync_data=False)
