"""Роли: ручное переключение и авто-разметка QA."""

import json

import pytest

from src.report import db
from src.report import roles as roles_mod


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    """Отдельная пустая база на каждый тест ролей."""
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'data.db')
    con = db.connect()
    db.ensure(con)
    yield con
    con.close()


def _add_issue(con, key, qa):
    con.execute(
        'insert into report_issues(key, queue, queue_name, type, summary, status, '
        'assignee, qa, spent, created_at, resolved_at, worklog_loaded) '
        'values (?, ?, ?, ?, ?, ?, ?, ?, null, null, null, 1)',
        (key, 'OSH', 'Онлайн-Школа', 'Задача', key, 'Открыт', 'Иван',
         json.dumps(qa, ensure_ascii=False)),
    )


def _add_worklog(con, key, author, hours):
    con.execute(
        'insert into report_worklogs(issue_key, author, duration, hours, start, day) '
        'values (?, ?, ?, ?, ?, ?)',
        (key, author, f'PT{int(hours)}H', hours, '2026-05-01T10:00:00', '2026-05-01'),
    )


def test_set_role_roundtrip(fresh_db):
    roles_mod.set_role('Анна', 'qa')
    roles_mod.set_role('Иван', 'dev')
    roles_mod.set_role('Анна', 'dev')  # повторный вызов меняет роль, а не падает

    roles = roles_mod.read_roles()
    assert roles['Анна']['role'] == 'dev'
    assert roles['Иван']['role'] == 'dev'


def test_seed_marks_frequent_qa_engineer(fresh_db):
    con = fresh_db
    # 100 задач с Анной в QA-инженерах — порог достаточен даже без часов
    for index in range(100):
        _add_issue(con, f'OSH-{index}', ['Анна'])
    _add_issue(con, 'OSH-X', [])
    _add_worklog(con, 'OSH-X', 'Иван', 10.0)
    _add_worklog(con, 'OSH-0', 'Анна', 2.0)
    con.commit()

    roles_mod.seed_roles(con)
    roles = roles_mod.read_roles()
    assert roles['Анна']['role'] == 'qa'
    assert roles['Иван']['role'] == 'dev'
    assert roles['Анна']['comment'].startswith('авто:')


def test_seed_marks_qa_by_hours(fresh_db):
    con = fresh_db
    for index in range(20):
        _add_issue(con, f'PN-{index}', ['Анна'])
    for index in range(20):
        _add_worklog(con, f'PN-{index}', 'Анна', 5.0)
        _add_worklog(con, f'PN-{index}', 'Иван', 1.0)
    con.commit()

    roles_mod.seed_roles(con)
    roles = roles_mod.read_roles()
    # 20 задач и 83 % часов как QA — выше порога 30 %
    assert roles['Анна']['role'] == 'qa'


def test_seed_marks_suspicious_for_review(fresh_db):
    con = fresh_db
    for index in range(5):
        _add_issue(con, f'MAYAK-{index}', ['Пётр'])
    _add_worklog(con, 'MAYAK-0', 'Пётр', 3.0)
    con.commit()

    roles_mod.seed_roles(con)
    roles = roles_mod.read_roles()
    assert roles['Пётр']['role'] == 'dev'
    assert roles['Пётр']['comment'].startswith('проверить')


def test_seed_does_not_overwrite_existing_roles(fresh_db):
    con = fresh_db
    roles_mod.set_role('Анна', 'dev')
    for index in range(100):
        _add_issue(con, f'OSH-{index}', ['Анна'])
    con.commit()

    roles_mod.seed_roles(con)
    assert roles_mod.read_roles()['Анна']['role'] == 'dev'
