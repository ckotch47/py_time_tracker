"""Таблицы для экспорта в CSV: заголовки и строки без привязки к Tk.

Живут отдельно от окна, чтобы формат можно было проверить тестами.
"""

from __future__ import annotations

PROJECT_HEADERS = [
    'Проект', 'Задач', 'Разработка, ч', 'Тестирование, ч', 'Всего, ч', 'QA, %',
    'Ср. разр./задачу, ч', 'Ср. тест./задачу, ч', 'Ср. QA на задачу, %',
    'Разработчиков', 'QA',
]

TASK_HEADERS = [
    'Ключ', 'Задача', 'Проект', 'Тип', 'Разработка, ч',
    'Тестирование, ч', 'Итого, ч', 'Всего за всё время, ч', 'Статус',
]

PEOPLE_HEADERS = [
    'Сотрудник', 'Роль', 'Всего, ч', 'Разработка, ч', 'Тестирование, ч',
    'Доля QA, %', 'Обоснование авто-разметки',
]

MONTH_HEADERS = ['Месяц', 'Разработка, ч', 'Тестирование, ч', 'Всего, ч', 'QA, %']


def projects_table(projects):
    rows = [[row['label'], row['tasks'], row['dev'], row['qa'], row['total'],
             row['qa_share'], row['dev_per_task'], row['qa_per_task'],
             row['qa_share_avg'], row['dev_people'], row['qa_people']]
            for row in projects]
    return PROJECT_HEADERS, rows


def tasks_table(tasks):
    rows = [[row['key'], row['summary'], row['queue_name'], row['type'], row['dev'],
             row['qa_h'], row['total'], row['total_all'], row['status']]
            for row in tasks]
    return TASK_HEADERS, rows


def people_table(people, roles):
    rows = [[row['name'], 'QA' if row['role'] == 'qa' else 'разработка', row['total'],
             row['dev'], row['qa'], row['share'],
             (roles.get(row['name']) or {}).get('comment', '')]
            for row in people]
    return PEOPLE_HEADERS, rows


def months_table(months):
    rows = [[row['month'], row['dev'], row['qa'], row['total'], row['qa_share']]
            for row in months]
    return MONTH_HEADERS, rows
