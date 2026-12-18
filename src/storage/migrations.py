"""Версии схемы `data.db` и шаги миграции.

Раньше таблицы создавались набором `try: ... except: no such table` в
конструкторе SQLite. Теперь версия хранится в `schema_version`, а изменения
схемы добавляются новым шагом — существующие данные не пересоздаются.
"""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def _step_1(con):
    """Базовые таблицы приложения: настройки, поисковый запрос, иконка."""
    con.execute("""
        create table if not exists settings (
            id integer constraint settings_pk primary key autoincrement,
            token text,
            jwt text,
            token_type text,
            org_id text
        )""")
    con.execute("""
        create table if not exists query (
            id integer constraint query_pk primary key autoincrement,
            query text
        )""")
    con.execute("""
        create table if not exists icon_path (
            id integer constraint query_pk primary key autoincrement,
            path text
        )""")

    if not con.execute('select count(*) from settings').fetchone()[0]:
        con.execute('insert into settings(id, token, jwt, token_type, org_id) '
                    "values (1, '', '', 'bearer', null)")
    if not con.execute('select count(*) from icon_path').fetchone()[0]:
        con.execute("insert into icon_path(path) values ('time')")


STEPS = {1: _step_1}


def current_version(con):
    con.execute('create table if not exists schema_version (version integer not null)')
    row = con.execute('select version from schema_version limit 1').fetchone()
    return row[0] if row else 0


def migrate(con):
    """Доводит схему до `SCHEMA_VERSION`; возвращает итоговую версию."""
    con.execute('create table if not exists schema_version (version integer not null)')

    version = current_version(con)
    for number in sorted(STEPS):
        if number <= version:
            continue
        log.info('Миграция схемы data.db: шаг %s', number)
        STEPS[number](con)
        con.execute('delete from schema_version')
        con.execute('insert into schema_version(version) values (?)', (number,))
        con.commit()
        version = number

    return version
