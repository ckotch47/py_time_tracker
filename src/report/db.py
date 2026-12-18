"""Схема и подключение к базе отчёта.

Данные лежат в той же `data.db`, что и настройки приложения: таблицы `report_*`.
Путь можно переопределить переменной `PYTIMETRACKER_DB` — это используется
тестами.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from src.sqlite.service import get_path, restrict_permissions

DB_PATH = Path(os.environ.get('PYTIMETRACKER_DB') or (Path(get_path()) / 'data.db'))

# Версия схемы отчёта хранится в report_meta; шаги добавляются по мере надобности.
SCHEMA_VERSION = 1

# Порядок колонок важен: по нему сравниваются старые и новые значения задачи.
ISSUE_FIELDS = (
    'queue', 'queue_name', 'type', 'summary', 'status',
    'assignee', 'qa', 'spent', 'created_at', 'resolved_at',
)

_SCHEMA = """
create table if not exists report_issues (
    key            text primary key,
    queue          text,
    queue_name     text,
    type           text,
    summary        text,
    status         text,
    assignee       text,
    qa             text,
    spent          text,
    created_at     text,
    resolved_at    text,
    worklog_loaded integer not null default 0
);
create table if not exists report_worklogs (
    issue_key text not null,
    author    text,
    duration  text,
    hours     real not null default 0,
    start     text,
    day       text
);
create index if not exists report_worklogs_day on report_worklogs(day);
create index if not exists report_worklogs_issue on report_worklogs(issue_key);
create table if not exists report_roles (
    name    text primary key,
    role    text not null default 'dev',
    comment text
);
create table if not exists report_meta (
    k text primary key,
    v text
);
"""


def connect():
    """Соединение с базой отчёта. Схема создаётся отдельно, через `ensure`."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=30)
    restrict_permissions(str(DB_PATH))
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA synchronous=NORMAL')
    return con


def ensure(con):
    con.executescript(_SCHEMA)
    con.execute(
        "insert into report_meta(k, v) values ('schema_version', ?) "
        'on conflict(k) do update set v = excluded.v', (str(SCHEMA_VERSION),))
    con.commit()


def has_cache():
    """Был ли уже хотя бы один sync (значит, отчёт можно считать локально)."""
    if not DB_PATH.exists():
        return False
    try:
        con = sqlite3.connect(str(DB_PATH), timeout=5)
        try:
            row = con.execute("select 1 from report_meta where k = 'last_sync'").fetchone()
        finally:
            con.close()
        return bool(row)
    except sqlite3.Error:
        return False


def meta(con):
    return {row['k']: row['v'] for row in con.execute('select k, v from report_meta')}


def set_meta(con, key, value):
    con.execute('insert into report_meta(k, v) values (?, ?) '
                'on conflict(k) do update set v = excluded.v', (key, str(value)))
