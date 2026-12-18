"""Агрегация отчёта: проекты, задачи, люди, месяцы, накопленные часы."""

import datetime as dt

from src.report import aggregate


def test_summary_counts_only_period_hours(snapshot):
    summary = snapshot['summary']
    assert summary['dev'] == 18.0      # OSH-1 10+2, PN-1 6
    assert summary['qa'] == 12.0       # OSH-2 8, PN-1 4
    assert summary['total'] == 30.0
    assert summary['share'] == 40.0
    assert summary['tasks'] == 3       # OSH-1, OSH-2, PN-1
    assert summary['tasks_all'] == 4   # + OSH-5 (часы только вне периода)


def test_excluded_rows_are_not_counted(snapshot):
    queues = {row['queue'] for row in snapshot['projects']}
    assert 'OT' not in queues
    keys = {row['key'] for row in snapshot['tasks']}
    assert 'OSH-3' not in keys   # отпуск
    assert 'OSH-4' not in keys   # встречи и звонки


def test_broken_year_worklog_is_ignored(snapshot):
    task = next(row for row in snapshot['tasks'] if row['key'] == 'OSH-1')
    assert task['dev_all'] == 17.0  # 10 + 2 + 5, без строки с годом 0124
    assert '0124-01' not in {row['month'] for row in snapshot['months']}


def test_task_all_time_hours(snapshot):
    task = next(row for row in snapshot['tasks'] if row['key'] == 'OSH-1')
    assert (task['dev'], task['qa_h'], task['total']) == (12.0, 0.0, 12.0)
    assert (task['dev_all'], task['qa_all'], task['total_all']) == (17.0, 0.0, 17.0)

    old = next(row for row in snapshot['tasks'] if row['key'] == 'OSH-5')
    assert old['total'] == 0.0
    assert old['total_all'] == 7.0


def test_project_rows(snapshot):
    projects = {row['queue']: row for row in snapshot['projects']}
    osh, pn = projects['OSH'], projects['PN']

    assert (osh['dev'], osh['qa'], osh['tasks']) == (12.0, 8.0, 2)
    assert osh['qa_share'] == 40.0
    assert osh['qa_share_avg'] == 50.0       # (0 % + 100 %) / 2
    assert pn['qa_share_avg'] == 40.0        # 4 / 10
    assert (osh['dev_per_task'], osh['qa_per_task']) == (12.0, 8.0)
    assert (osh['dev_people'], osh['qa_people']) == (2, 1)


def test_people_and_months(snapshot):
    people = {row['name']: row for row in snapshot['people']}
    assert (people['Иван']['dev'], people['Иван']['qa']) == (16.0, 0.0)
    assert (people['Анна']['dev'], people['Анна']['qa']) == (0.0, 12.0)
    assert (people['Пётр']['dev'], people['Пётр']['qa']) == (2.0, 0.0)
    assert people['Анна']['role'] == 'qa'
    assert people['Иван']['role'] == 'dev'

    months = {row['month']: row for row in snapshot['months']}
    assert set(months) == {'2026-05', '2026-06'}
    assert (months['2026-05']['dev'], months['2026-05']['qa']) == (12.0, 8.0)
    assert months['2026-06']['qa_share'] == 40.0


def test_sources_explain_roles(snapshot):
    sources = {(row['role'], row['source']): row['hours'] for row in snapshot['sources']}
    assert sources[('qa', 'тип «Тестирование»')] == 8.0
    assert sources[('qa', 'список QA')] == 4.0
    assert sources[('dev', 'разработчик')] == 18.0


def test_period_bounds_are_inclusive(db_connection):
    one_day = aggregate.snapshot(dt.date(2026, 5, 10), dt.date(2026, 5, 10), sync_data=False)
    assert one_day['summary']['dev'] == 10.0
    assert one_day['from'] == '2026-05-10' and one_day['to'] == '2026-05-10'
