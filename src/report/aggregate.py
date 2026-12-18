"""Срезы отчёта: агрегация кеша по проектам, задачам, людям и месяцам.

Считается из локальной базы, без обращений в Tracker. Часы задач копятся за
всё время (`*_all`), остальные разрезы — за выбранный период.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter

from .db import connect, ensure, meta
from .http import TRACKER_WEB
from .roles import read_roles_con, seed_roles
from .rules import EXCLUDE_QUEUES, EXCLUDE_SUMMARY, classify
from .sync import sync


def _task_fields(row):
    """Поля задачи из строки запроса."""
    return {
        'key': row['key'],
        'queue': row['queue'],
        'queue_name': row['queue_name'],
        'type': row['type'],
        'summary': row['summary'],
        'status': row['status'],
        'assignee': row['assignee'],
        'qa': json.loads(row['qa'] or '[]'),
        'dev': 0.0,
        'qa_h': 0.0,
        'dev_all': 0.0,
        'qa_all': 0.0,
    }


def _relevant(row):
    """Задача вообще попадает в отчёт: очередь и название не админ-контейнеры."""
    if row['queue'] in EXCLUDE_QUEUES:
        return False
    return not EXCLUDE_SUMMARY.search(row['summary'] or '')


def _load_rows(con, first, last):
    """Списания за период, свёрнутые по задаче, автору и месяцу.

    Группировка в SQL сокращает объём работы в Python примерно вдвое.
    """
    return con.execute(
        'select w.issue_key as key, w.author as author, substr(w.day, 1, 7) as month, '
        'sum(w.hours) as hours, i.queue as queue, i.queue_name as queue_name, '
        'i.type as type, i.summary as summary, i.status as status, '
        'i.assignee as assignee, i.qa as qa '
        'from report_worklogs w join report_issues i on i.key = w.issue_key '
        "where w.day >= '2000-01-01' and w.day >= ? and w.day <= ? "
        'group by w.issue_key, w.author, month',
        (first, last),
    ).fetchall()


def _load_totals(con):
    """Все часы по задачам за всё время, свёрнутые по задаче и автору."""
    return con.execute(
        'select w.issue_key as key, w.author as author, sum(w.hours) as hours, '
        'i.queue as queue, i.queue_name as queue_name, i.type as type, '
        'i.summary as summary, i.status as status, i.assignee as assignee, i.qa as qa '
        'from report_worklogs w join report_issues i on i.key = w.issue_key '
        "where w.day >= '2000-01-01' "
        'group by w.issue_key, w.author',
    ).fetchall()


def _aggregate(con, qa_names, start, end):
    first, last = start.isoformat(), end.isoformat()
    projects = {}
    tasks = {}
    people = {}
    months = {}
    sources = Counter()

    # 1. Накопленные часы задач за всё время.
    for row in _load_totals(con):
        if not _relevant(row):
            continue
        role, _source = classify(row['type'], row['author'], qa_names)
        if role == 'other':
            continue
        task = tasks.setdefault(row['key'], _task_fields(row))
        task['dev_all' if role == 'dev' else 'qa_all'] += row['hours'] or 0.0

    # 2. Часы за выбранный период — по проектам, людям, месяцам и задачам.
    for row in _load_rows(con, first, last):
        if not _relevant(row):
            continue
        role, source = classify(row['type'], row['author'], qa_names)
        if role == 'other':
            continue

        hours = row['hours'] or 0.0
        key = row['key']
        month = row['month'] or ''

        task = tasks.get(key) or tasks.setdefault(key, _task_fields(row))
        task['dev' if role == 'dev' else 'qa_h'] += hours

        project = projects.setdefault(row['queue'], {
            'queue': row['queue'],
            'name': row['queue_name'],
            'label': f"{row['queue_name']} [{row['queue']}]",
            'dev': 0.0, 'qa': 0.0,
            'dev_tasks': set(), 'qa_tasks': set(),
            'dev_people': set(), 'qa_people': set(),
        })
        project[role] += hours
        project['dev_tasks' if role == 'dev' else 'qa_tasks'].add(key)
        project['dev_people' if role == 'dev' else 'qa_people'].add(row['author'])

        person = people.setdefault(row['author'], {'name': row['author'], 'dev': 0.0, 'qa': 0.0})
        person[role] = person.get(role, 0.0) + hours

        month_row = months.setdefault(month, {'month': month, 'dev': 0.0, 'qa': 0.0})
        month_row[role] += hours

        sources[(role, source)] += hours

    project_rows = []
    for project in projects.values():
        dev, qa = project['dev'], project['qa']
        total = dev + qa
        project_rows.append({
            'queue': project['queue'],
            'name': project['name'],
            'label': project['label'],
            'tasks': len(project['dev_tasks'] | project['qa_tasks']),
            'dev': round(dev, 1),
            'qa': round(qa, 1),
            'total': round(total, 1),
            'qa_share': round(100 * qa / total, 1) if total else 0.0,
            'qa_share_avg': 0.0,
            'dev_per_task': round(dev / len(project['dev_tasks']), 1) if project['dev_tasks'] else 0.0,
            'qa_per_task': round(qa / len(project['qa_tasks']), 1) if project['qa_tasks'] else 0.0,
            'dev_people': len(project['dev_people']),
            'qa_people': len(project['qa_people']),
        })
    project_rows.sort(key=lambda r: -r['total'])

    task_rows = []
    for task in tasks.values():
        total = task['dev'] + task['qa_h']
        total_all = task['dev_all'] + task['qa_all']
        task_rows.append({
            'key': task['key'],
            'queue': task['queue'],
            'queue_name': task['queue_name'],
            'type': task['type'],
            'summary': task['summary'],
            'status': task['status'],
            'assignee': task['assignee'],
            'qa': task['qa'],
            'dev': round(task['dev'], 1),
            'qa_h': round(task['qa_h'], 1),
            'total': round(total, 1),
            'dev_all': round(task['dev_all'], 1),
            'qa_all': round(task['qa_all'], 1),
            'total_all': round(total_all, 1),
        })
    # Сначала задачи с часами за период, внутри группы — по съеденному времени.
    task_rows.sort(key=lambda r: (-r['total'], -r['total_all']))

    # Средний процент тестирования на задачу: невзвешенное среднее по задачам
    # проекта, у которых есть часы. Считается по тем же округлённым значениям,
    # что видны во вкладке «Задачи».
    queue_shares = {}
    for task in task_rows:
        if task['total'] > 0:
            queue_shares.setdefault(task['queue'], []).append(
                100 * task['qa_h'] / task['total'])
    for row in project_rows:
        shares = queue_shares.get(row['queue']) or []
        row['qa_share_avg'] = round(sum(shares) / len(shares), 1) if shares else 0.0

    people_rows = []
    for person in people.values():
        dev, qa = person['dev'], person['qa']
        total = dev + qa
        people_rows.append({
            'name': person['name'],
            'dev': round(dev, 1),
            'qa': round(qa, 1),
            'total': round(total, 1),
            'share': round(100 * qa / total, 1) if total else 0.0,
            'role': 'qa' if person['name'] in qa_names else 'dev',
        })
    people_rows.sort(key=lambda r: -r['total'])

    month_rows = sorted(months.values(), key=lambda r: r['month'])
    for row in month_rows:
        total = row['dev'] + row['qa']
        row['total'] = round(total, 1)
        row['qa_share'] = round(100 * row['qa'] / total, 1) if total else 0.0
        row['dev'] = round(row['dev'], 1)
        row['qa'] = round(row['qa'], 1)

    total_dev = sum(r['dev'] for r in project_rows)
    total_qa = sum(r['qa'] for r in project_rows)
    total = total_dev + total_qa

    return {
        'from': start.isoformat(),
        'to': end.isoformat(),
        'projects': project_rows,
        'tasks': task_rows,
        'people': people_rows,
        'months': month_rows,
        'sources': [
            {'role': role, 'source': source, 'hours': round(hours, 1)}
            for (role, source), hours in sources.most_common()
        ],
        'summary': {
            'dev': round(total_dev, 1),
            'qa': round(total_qa, 1),
            'total': round(total, 1),
            'share': round(100 * total_qa / total, 1) if total else 0.0,
            'tasks': sum(1 for row in task_rows if row['total'] > 0),
            'tasks_all': len(task_rows),
            'projects': len(project_rows),
        },
    }


def snapshot(start, end, sync_data=True):
    """Полный срез за период: проекты, задачи, люди, месяцы."""
    if sync_data:
        sync(start, end)

    con = connect()
    try:
        ensure(con)
        roles = read_roles_con(con)
        if not roles:
            seed_roles(con)
            roles = read_roles_con(con)
        qa_names = {name for name, info in roles.items() if info['role'] == 'qa'}

        data = _aggregate(con, qa_names, start, end)
        data['roles'] = roles
        data['coverage'] = meta(con)
        data['counts'] = {
            'issues': con.execute('select count(*) from report_issues').fetchone()[0],
            'worklogs': con.execute('select count(*) from report_worklogs').fetchone()[0],
        }
        return data
    finally:
        con.close()


def task_detail(key):
    """Списания по одной задаче с объяснением, почему час отнесён к роли."""
    con = connect()
    try:
        ensure(con)
        issue = con.execute('select * from report_issues where key = ?', (key,)).fetchone()
        if not issue:
            return None
        roles = read_roles_con(con)
        qa_names = {name for name, info in roles.items() if info['role'] == 'qa'}

        entries = []
        for row in con.execute(
                'select author, duration, hours, start from report_worklogs '
                'where issue_key = ? order by start', (key,)):
            role, source = classify(issue['type'], row['author'], qa_names)
            entries.append({
                'author': row['author'],
                'hours': round(row['hours'] or 0.0, 2),
                'start': row['start'],
                'role': role,
                'source': source,
            })

        return {
            'key': key,
            'issue': {
                'queue': issue['queue'],
                'queue_name': issue['queue_name'],
                'type': issue['type'],
                'summary': issue['summary'],
                'status': issue['status'],
                'assignee': issue['assignee'],
                'qa': json.loads(issue['qa'] or '[]'),
            },
            'url': f'{TRACKER_WEB}/{key}',
            'entries': entries,
        }
    finally:
        con.close()
