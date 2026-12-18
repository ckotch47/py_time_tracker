"""Настройки приложения в SQLite (`data.db`).

Соединение открывается при первом обращении, а не при импорте модуля: раньше
`import src.sqlite.service` уже создавал файл базы, что мешало тестам и
замедляло старт.
"""

import os
import sqlite3
import sys
from pathlib import Path
from typing import Any


def get_path() -> str:
    if sys.platform == 'darwin' or sys.platform == 'win32':
        return str(Path.home() / 'Documents' / 'pytimetracker')
    return str(Path.home() / 'Documents' / 'pytimetracker')


def restrict_permissions(path: str):
    """Токен лежит в базе открытым текстом — файл должен быть только для владельца."""
    if os.name != 'posix':
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


SCHEMA = {
    'settings': """
        create table settings (
            id integer constraint settings_pk primary key autoincrement,
            token text,
            jwt text,
            token_type text,
            org_id text
        )""",
    'query': """
        create table query (
            id integer constraint query_pk primary key autoincrement,
            query text
        )""",
    'icon_path': """
        create table icon_path (
            id integer constraint query_pk primary key autoincrement,
            path text
        )""",
}


class SQLite:
    def __init__(self, path: str = None):
        self.path = path or get_path()
        self.str_db = f'{self.path}/data.db'
        self.cursor = None
        self.connection: sqlite3.Connection | None = None

    def __call__(self):
        self.cursor = self._connection().cursor()

    # ---------------------------------------------------------------- соединение

    def _connection(self) -> sqlite3.Connection:
        if self.connection is None:
            self._connect()
        return self.connection

    def _connect(self):
        Path(self.path).mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.str_db)
        restrict_permissions(self.str_db)
        self.cursor = self.connection.cursor()
        self._ensure_schema()

    def _ensure_schema(self):
        """Создаёт недостающие таблицы и стартовые строки."""
        existing = {
            row[0] for row in self.connection.execute(
                "select name from sqlite_master where type = 'table'")
        }

        for name, ddl in SCHEMA.items():
            if name not in existing:
                self.connection.execute(ddl)

        if 'settings' not in existing:
            self.connection.commit()
            self.set_settings('', '')
        if 'icon_path' not in existing:
            self.connection.execute("insert into icon_path(path) values ('time')")
        self.connection.commit()

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    # ---------------------------------------------------------------- запросы

    def execute(self, sql, params: tuple = ()) -> Any:
        self.cursor = self._connection().cursor()
        return self.cursor.execute(sql, params)

    def execute_write(self, sql, params: tuple = ()) -> Any:
        result = self.execute(sql, params)
        self.connection.commit()
        return result

    # ---------------------------------------------------------------- settings

    def set_settings(self, token: str, jwt: str, token_type='bearer', org_id=None):
        self.execute('delete from settings where id = 1')
        self.execute(
            'insert into settings(id, token, jwt, token_type, org_id) values (1, ?, ?, ?, ?)',
            (token, jwt, token_type, org_id),
        )
        self.connection.commit()
        return self.get_settings()

    def update_settings(self, token: str = None, jwt: str = None,
                        token_type='bearer', org_id=None):
        values = {'token': token, 'jwt': jwt, 'org_id': org_id}
        values = {name: value for name, value in values.items() if value}
        values['token_type'] = token_type
        assignments = ', '.join(f'{name} = ?' for name in values)
        self.execute_write(
            f'update settings set {assignments} where id = 1', tuple(values.values()))
        return self.get_settings()

    def get_settings(self):
        return self.execute('select * from settings where id = 1').fetchall()

    # ---------------------------------------------------------------- query

    def query_get_last(self):
        return self.execute('select * from query order by id desc limit 1').fetchone()

    def query_save(self, q):
        return self.execute_write('insert into query(query) values (?)', (q,))

    # ---------------------------------------------------------------- иконка

    def get_icon_black_or_white(self):
        return self.execute('select * from icon_path where id = 1').fetchone()

    def revert_icon(self):
        icon = self.get_icon_black_or_white()[1]
        icon_final = 'time_black' if icon == 'time' else 'time'
        self.execute_write('update icon_path set path = ? where id = 1', (icon_final,))
        return icon_final


sqlite = SQLite()
