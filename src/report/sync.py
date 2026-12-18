"""Загрузка задач и списаний из Tracker в кеш.

История берётся целиком (`HISTORY_FROM`), дальше — только изменённое:
поиск по `Updated:` и перечитывание worklog у изменившихся задач.
"""

from __future__ import annotations

import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from .db import ISSUE_FIELDS, connect, ensure, meta, set_meta
from .errors import AuthError, NotFound
from .http import V3, request, search
from .progress import set_progress
from .rules import iso_hours

# Задачи с worklog собираются за всю историю, независимо от выбранного периода.
HISTORY_FROM = dt.date(2023, 1, 1)

ISSUES_PER_PAGE = 1000
WORKLOGS_PER_PAGE = 500
MAX_PAGES = 10


def quarters(start, end):
    """Квартальные бакеты: `/issues/_search` отдаёт максимум 10 страниц по 1000."""
    year, month = start.year, ((start.month - 1) // 3) * 3 + 1
    while dt.date(year, month, 1) <= end:
        next_year, next_month = (year + 1, 1) if month == 10 else (year, month + 3)
        first = max(dt.date(year, month, 1), start)
        last = min(dt.date(next_year, next_month, 1) - dt.timedelta(days=1), end)
        if first <= last:
            yield first, last
        year, month = next_year, next_month


def sync_ranges(start, today, coverage, last_sync):
    ranges = []
    if coverage is None or start < coverage:
        backfill_end = (coverage - dt.timedelta(days=1)) if coverage else today
        ranges.extend(quarters(start, backfill_end))
    if last_sync:
        ranges.append((max(last_sync - dt.timedelta(days=1), start), today))
    elif coverage:
        ranges.append((coverage, today))
    if not ranges:
        ranges.append((start, max(start, today)))
    return ranges


def issue_values(issue):
    qa = []
    raw = issue.get('qaEngineer')
    if raw:
        for user in (raw if isinstance(raw, list) else [raw]):
            if isinstance(user, dict) and user.get('display'):
                qa.append(user['display'])
    return (
        issue['queue']['key'],
        issue['queue']['display'],
        issue['type']['display'],
        (issue.get('summary') or '')[:300],
        issue['status']['display'],
        (issue.get('assignee') or {}).get('display'),
        json.dumps(qa, ensure_ascii=False),
        issue.get('spent'),
        issue['createdAt'],
        issue.get('resolvedAt'),
    )


def upsert_issue(con, key, values):
    """Сохраняет задачу; возвращает True, если что-то изменилось."""
    row = con.execute(
        f"select {', '.join(ISSUE_FIELDS)} from report_issues where key = ?", (key,)
    ).fetchone()
    if row is not None and tuple(row) == values:
        return False

    columns = ', '.join(ISSUE_FIELDS)
    placeholders = ', '.join('?' for _ in ISSUE_FIELDS)
    updates = ', '.join(f'{name} = excluded.{name}' for name in ISSUE_FIELDS)
    con.execute(
        f'insert into report_issues(key, {columns}, worklog_loaded) '
        f'values (?, {placeholders}, 0) '
        f'on conflict(key) do update set {updates}, worklog_loaded = 0',
        (key, *values),
    )
    return True


def sync_issues(con, ranges):
    set_progress(stage='issues', done=0, total=len(ranges))
    for number, (begin, end) in enumerate(ranges, 1):
        page = 1
        while page <= MAX_PAGES:
            data = search(f'Updated: {begin} .. {end}', page, ISSUES_PER_PAGE)
            if not data:
                break
            for issue in data:
                upsert_issue(con, issue['key'], issue_values(issue))
            con.commit()
            if len(data) < ISSUES_PER_PAGE:
                break
            page += 1
        set_progress(stage='issues', done=number, total=len(ranges))


def fetch_worklogs(key):
    entries = []
    page = 1
    while page <= MAX_PAGES:
        try:
            data = request('GET', f'{V3}/issues/{key}/worklog',
                           params={'perPage': WORKLOGS_PER_PAGE, 'page': page})
        except NotFound:
            return key, []
        except AuthError:
            raise
        except Exception:  # noqa: BLE001 - одна задача не должна рушить весь sync
            return key, None
        if not data:
            break
        for entry in data:
            entries.append([
                (entry.get('createdBy') or {}).get('display'),
                entry.get('duration'),
                entry.get('start'),
            ])
        if len(data) < WORKLOGS_PER_PAGE:
            break
        page += 1
    return key, entries


def sync_worklogs(con):
    todo = [
        row['key'] for row in con.execute(
            "select key, spent from report_issues "
            "where worklog_loaded = 0 and spent is not null and spent != ''"
        )
        if row['spent'] not in ('PT0S', 'P0D')
    ]

    set_progress(stage='worklogs', done=0, total=len(todo))
    if not todo:
        return

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(fetch_worklogs, key) for key in todo]
        for number, future in enumerate(as_completed(futures), 1):
            key, entries = future.result()
            if entries is None:
                continue
            con.execute('delete from report_worklogs where issue_key = ?', (key,))
            rows = []
            for author, duration, start in entries:
                rows.append((key, author, duration, iso_hours(duration), start,
                             (start or '')[:10]))
            if rows:
                con.executemany(
                    'insert into report_worklogs(issue_key, author, duration, hours, start, day) '
                    'values (?, ?, ?, ?, ?, ?)', rows)
            con.execute('update report_issues set worklog_loaded = 1 where key = ?', (key,))
            if number % 100 == 0:
                con.commit()
                set_progress(stage='worklogs', done=number, total=len(todo))
    con.commit()
    set_progress(stage='worklogs', done=len(todo), total=len(todo))


def sync(start, end=None, full=True):
    """Догружает задачи и worklog за всю историю, а не за выбранный период.

    ``start`` — начало просматриваемого периода: история всё равно берётся
    с ``HISTORY_FROM`` (или раньше, если пользователь запросил более старые
    данные). Смена периода после первого sync в Tracker не ходит.
    """
    today = min(end or dt.date.today(), dt.date.today())
    begin = min(start, HISTORY_FROM) if full else start
    con = connect()
    try:
        ensure(con)
        info = meta(con)
        coverage = (dt.date.fromisoformat(info['coverage_from'][:10])
                    if info.get('coverage_from') else None)
        last_sync = (dt.date.fromisoformat(info['last_sync'][:10])
                     if info.get('last_sync') else None)

        ranges = sync_ranges(begin, today, coverage, last_sync)
        sync_issues(con, ranges)
        sync_worklogs(con)

        new_coverage = min(coverage, begin) if coverage else begin
        set_meta(con, 'coverage_from', new_coverage.isoformat())
        set_meta(con, 'last_sync', dt.datetime.now().isoformat(timespec='seconds'))
        con.commit()
    finally:
        con.close()


def reset_cache(keep_roles=True):
    con = connect()
    try:
        ensure(con)
        con.execute('delete from report_worklogs')
        con.execute('delete from report_issues')
        con.execute('delete from report_meta')
        if not keep_roles:
            con.execute('delete from report_roles')
        con.commit()
    finally:
        con.close()
