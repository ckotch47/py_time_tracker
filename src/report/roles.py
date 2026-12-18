"""Кто QA: ручной список и его авто-заполнение.

Список — единственный ручной переключатель методики: часы отмеченных людей
считаются тестированием, всех остальных — разработкой.
"""

from __future__ import annotations

import json
from collections import Counter

from .db import connect, ensure

# Порог «достаточно задач в QA-инженерах» и доля часов, подтверждающая роль.
FREQUENT_QA_TASKS = 100
CONFIRMED_QA_TASKS = 20
CONFIRMED_QA_SHARE = 0.3


def read_roles_con(con):
    return {row['name']: {'role': row['role'], 'comment': row['comment'] or ''}
            for row in con.execute('select name, role, comment from report_roles')}


def read_roles():
    con = connect()
    try:
        ensure(con)
        return read_roles_con(con)
    finally:
        con.close()


def set_role(name, role):
    con = connect()
    try:
        ensure(con)
        con.execute(
            'insert into report_roles(name, role) values (?, ?) '
            'on conflict(name) do update set role = excluded.role', (name, role))
        con.commit()
    finally:
        con.close()


def seed_roles(con):
    """Заполняет список при первом запуске по полю «QA-инженер» задач."""
    if con.execute('select count(*) from report_roles').fetchone()[0]:
        return
    qa_count = Counter()
    for row in con.execute("select qa from report_issues where qa is not null and qa != '[]'"):
        try:
            names = json.loads(row['qa'])
        except ValueError:
            continue
        for name in set(names or []):
            qa_count[name] += 1

    hours = Counter()
    qa_hours = Counter()
    for row in con.execute(
            'select w.author as author, w.hours as hours, i.qa as qa '
            'from report_worklogs w join report_issues i on i.key = w.issue_key'):
        name = row['author']
        if not name:
            continue
        value = row['hours'] or 0.0
        hours[name] += value
        try:
            names = json.loads(row['qa'] or '[]')
        except ValueError:
            names = []
        if name in names:
            qa_hours[name] += value

    rows = []
    for name, total in hours.most_common():
        share = qa_hours[name] / total if total else 0.0
        is_qa = (qa_count[name] >= FREQUENT_QA_TASKS
                 or (qa_count[name] >= CONFIRMED_QA_TASKS and share >= CONFIRMED_QA_SHARE))
        comment = (f'авто: QA-инженер в {qa_count[name]} задачах, '
                   f'{share:.0%} часов как QA, всего {total:.0f} ч')
        if not is_qa and ((3 <= qa_count[name] < FREQUENT_QA_TASKS)
                          or (qa_count[name] < CONFIRMED_QA_TASKS and share >= 0.4)):
            comment = 'проверить · ' + comment
        rows.append((name, 'qa' if is_qa else 'dev', comment))

    con.executemany(
        'insert into report_roles(name, role, comment) values (?, ?, ?) '
        'on conflict(name) do nothing', rows)
    con.commit()
