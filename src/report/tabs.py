"""Вкладки отчёта: проекты, задачи, люди и роли, месяцы.

Каждая вкладка сама строит свои элементы и заполняет таблицу из данных,
которые посчитал `aggregate`. `ReportWindow` отвечает за период, загрузку,
KPI и общий экспорт.
"""

from __future__ import annotations

from tkinter import messagebox, ttk

from .export import months_table, people_table, projects_table, tasks_table
from .format import fmt_h, fmt_int
from .widgets import make_tree, percent, sort_rows, update_headings

ALL_PROJECTS = 'Все проекты'

PROJECT_COLS = [
    ('label', 'Проект', 245, 'w'),
    ('tasks', 'Задач', 66, 'e'),
    ('dev', 'Разработка, ч', 115, 'e'),
    ('qa', 'Тестирование, ч', 128, 'e'),
    ('total', 'Всего, ч', 92, 'e'),
    ('qa_share', 'QA, %', 66, 'e'),
    ('dev_per_task', 'Ср. разр./задачу', 132, 'e'),
    ('qa_per_task', 'Ср. тест./задачу', 132, 'e'),
    ('qa_share_avg', 'Ср. QA на задачу, %', 150, 'e'),
    ('dev_people', 'Разраб.', 64, 'e'),
    ('qa_people', 'QA', 44, 'e'),
]

TASK_COLS = [
    ('key', 'Ключ', 95, 'w'),
    ('summary', 'Задача', 285, 'w'),
    ('queue_name', 'Проект', 160, 'w'),
    ('type', 'Тип', 105, 'w'),
    ('dev', 'Разр., ч', 85, 'e'),
    ('qa_h', 'Тест., ч', 85, 'e'),
    ('total', 'Итого, ч', 92, 'e'),
    ('total_all', 'Всего за всё время, ч', 170, 'e'),
    ('status', 'Статус', 145, 'w'),
]

PEOPLE_COLS = [
    ('name', 'Сотрудник', 260, 'w'),
    ('role', 'Роль', 120, 'w'),
    ('total', 'Всего, ч', 95, 'e'),
    ('dev', 'Разработка, ч', 125, 'e'),
    ('qa', 'Тестирование, ч', 130, 'e'),
    ('share', 'Доля QA, %', 95, 'e'),
    ('comment', 'Обоснование авто-разметки', 380, 'w'),
]

MONTH_COLS = [
    ('month', 'Месяц', 110, 'w'),
    ('dev', 'Разработка, ч', 130, 'e'),
    ('qa', 'Тестирование, ч', 130, 'e'),
    ('total', 'Всего, ч', 110, 'e'),
    ('qa_share', 'QA, %', 80, 'e'),
]


class TableTab(ttk.Frame):
    """Вкладка с одной таблицей и собственной сортировкой."""

    title = ''
    columns = []
    default_sort = 'total'
    slug = ''

    def __init__(self, app, notebook):
        super().__init__(notebook, padding=8)
        self.app = app
        self.notebook = notebook
        self.sort_key = self.default_sort
        self.sort_reverse = True
        self.tree = None
        notebook.add(self, text=self.title)

    # ---------------------------------------------------------------- таблица

    def create_tree(self, parent=None):
        self.tree = make_tree(parent or self, self.columns, self.sort_by)
        update_headings(self.tree, self.columns, self.sort_state)
        return self.tree

    @property
    def sort_state(self):
        return (self.sort_key, self.sort_reverse) if self.sort_key else None

    def sort_by(self, key):
        if key == self.sort_key:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_key, self.sort_reverse = key, True
        update_headings(self.tree, self.columns, self.sort_state)
        self.fill()

    def rows(self):
        raise NotImplementedError

    def fill(self):
        if not self.app.data:
            return
        rows = sort_rows(self.rows(), self.sort_key, self.sort_reverse)
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert('', 'end', **self.row_values(row))

    def row_values(self, row):
        raise NotImplementedError

    def export_table(self):
        raise NotImplementedError


class ProjectsTab(TableTab):
    title = 'Проекты'
    columns = PROJECT_COLS
    default_sort = 'total'
    slug = 'projects'

    def __init__(self, app, notebook):
        super().__init__(app, notebook)
        ttk.Label(self, text='Двойной клик по проекту — показать его задачи',
                  style='Report.Muted.TLabel').pack(anchor='w', pady=(0, 6))
        self.create_tree()
        self.tree.bind('<Double-1>', self.open_project)

    def rows(self):
        return self.app.data['projects']

    def row_values(self, row):
        return {'iid': row['queue'], 'values': (
            row['label'], fmt_int(row['tasks']), fmt_h(row['dev']), fmt_h(row['qa']),
            fmt_h(row['total']), percent(row['qa_share']),
            fmt_h(row['dev_per_task']), fmt_h(row['qa_per_task']),
            percent(row['qa_share_avg']),
            row['dev_people'], row['qa_people'],
        )}

    def fill(self):
        if self.app.data:
            self.app.project_labels = {row['label']: row['queue']
                                       for row in self.app.data['projects']}
        super().fill()

    def open_project(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        label = self.tree.item(selection[0], 'values')[0]
        if label not in self.app.project_labels:
            return
        self.app.open_project(label)

    def export_table(self):
        return projects_table(self.app.data['projects'])


class TasksTab(TableTab):
    title = 'Задачи'
    columns = TASK_COLS
    default_sort = 'total'
    slug = 'tasks'

    def __init__(self, app, notebook):
        super().__init__(app, notebook)
        self.search = app.search
        self.project_filter = app.project_filter
        self.only_qa = app.only_qa
        self.limit = app.task_limit

        ttk.Label(
            self,
            text='Первые три числовые колонки — часы за выбранный период, '
                 '«Всего за всё время» — всё, что списано на задачу за всю историю.',
            style='Report.Muted.TLabel',
        ).pack(anchor='w', pady=(0, 6))

        bar = ttk.Frame(self)
        bar.pack(fill='x', pady=(0, 8))
        ttk.Label(bar, text='Поиск:', style='Report.TLabel').pack(side='left')
        entry = ttk.Entry(bar, textvariable=self.search, width=30, style='Report.TEntry')
        entry.pack(side='left', padx=(6, 12))
        entry.bind('<KeyRelease>', lambda _e: self.refill())

        ttk.Label(bar, text='Проект:', style='Report.TLabel').pack(side='left')
        self.project_combo = ttk.Combobox(bar, textvariable=self.project_filter, width=28,
                                          state='readonly', font=app.f_normal)
        self.project_combo.pack(side='left', padx=(6, 12))
        self.project_combo.bind('<<ComboboxSelected>>', lambda _e: self.refill())

        ttk.Checkbutton(bar, text='только с QA', variable=self.only_qa,
                        command=self.refill).pack(side='left')

        ttk.Label(bar, text='Показать:', style='Report.TLabel').pack(side='left', padx=(14, 0))
        limit = ttk.Combobox(bar, textvariable=self.limit, width=6, state='readonly',
                             values=['200', '1000', 'все'], font=app.f_normal)
        limit.pack(side='left', padx=6)
        limit.bind('<<ComboboxSelected>>', lambda _e: self.refill())

        self.counter = ttk.Label(bar, text='', style='Report.Muted.TLabel')
        self.counter.pack(side='right')

        self.create_tree()
        self.tree.bind('<Double-1>', self.open_task)

    # ---------------------------------------------------------------- данные

    def filtered(self):
        rows = [row for row in self.app.data['tasks'] if row['total'] > 0]

        label = self.project_filter.get()
        if label and label != ALL_PROJECTS:
            queue_key = self.app.project_labels.get(label)
            if queue_key:
                rows = [row for row in rows if row['queue'] == queue_key]

        text = self.search.get().strip().lower()
        if text:
            rows = [row for row in rows
                    if text in (row['summary'] or '').lower() or text in row['key'].lower()]
        if self.only_qa.get():
            rows = [row for row in rows if row['qa_h'] > 0]
        return rows

    def rows(self):
        return self.filtered()

    def shown(self):
        rows = sort_rows(self.filtered(), self.sort_key, self.sort_reverse)
        limit = self.limit.get()
        return rows if limit == 'все' else rows[:int(limit or 200)]

    def fill(self):
        if not self.app.data:
            return
        self._refresh_combo()
        rows = self.filtered()
        shown = self.shown()
        self.tree.delete(*self.tree.get_children())
        for row in shown:
            self.tree.insert('', 'end', **self.row_values(row))
        self.counter.configure(
            text=f'{len(shown)} из {len(rows)} задач · всего в кеше {len(self.app.data["tasks"])}')

    def refill(self):
        """Фильтр поменялся: сбрасывать сортировку не нужно, только перерисовать."""
        self.fill()

    def row_values(self, row):
        return {'iid': row['key'], 'values': (
            row['key'], row['summary'], row['queue_name'], row['type'],
            fmt_h(row['dev']), fmt_h(row['qa_h']), fmt_h(row['total']),
            fmt_h(row['total_all']), row['status'],
        )}

    def _refresh_combo(self):
        labels = [ALL_PROJECTS] + [row['label'] for row in self.app.data['projects']]
        self.project_combo.configure(values=labels)
        if self.project_filter.get() not in labels:
            self.project_filter.set(ALL_PROJECTS)

    def open_task(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        key = self.tree.item(selection[0], 'values')[0]
        self.app.open_task(key)

    def export_table(self):
        return tasks_table(self.shown())


class PeopleTab(TableTab):
    title = 'Люди и роли'
    columns = PEOPLE_COLS
    default_sort = None
    slug = 'people'

    def __init__(self, app, notebook):
        super().__init__(app, notebook)
        self.search = app.people_search

        ttk.Label(
            self,
            text='Кто отмечен QA — его часы считаются тестированием, все остальные — разработкой.\n'
                 'Двойной клик переключает роль и сразу пересчитывает отчёт.',
            style='Report.Muted.TLabel', justify='left',
        ).pack(anchor='w', pady=(0, 8))

        bar = ttk.Frame(self)
        bar.pack(fill='x', pady=(0, 8))
        ttk.Label(bar, text='Поиск:', style='Report.TLabel').pack(side='left')
        entry = ttk.Entry(bar, textvariable=self.search, width=26, style='Report.TEntry')
        entry.pack(side='left', padx=(6, 12))
        entry.bind('<KeyRelease>', lambda _e: self.fill())

        ttk.Button(bar, text='Сделать QA', style='Report.TButton',
                   command=lambda: self.set_role('qa')).pack(side='left')
        ttk.Button(bar, text='Сделать разработчиком', style='Report.TButton',
                   command=lambda: self.set_role('dev')).pack(side='left', padx=6)

        self.counter = ttk.Label(bar, text='', style='Report.Muted.TLabel')
        self.counter.pack(side='right')

        self.create_tree()
        self.tree.configure(selectmode='extended')
        self.tree.bind('<Double-1>', self.toggle_role)

    def visible(self):
        text = self.search.get().strip().lower()
        return [row for row in self.app.data['people']
                if text in (row['name'] or '').lower()]

    def rows(self):
        return self.visible()

    def ordered(self):
        rows = self.visible()
        if self.sort_key:
            return sort_rows(rows, self.sort_key, self.sort_reverse)
        return sorted(rows, key=lambda row: (row['role'] != 'qa', -row['total']))

    def fill(self):
        if not self.app.data:
            return
        rows = self.ordered()
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert('', 'end', **self.row_values(row))
        qa_count = sum(1 for row in rows if row['role'] == 'qa')
        self.counter.configure(text=f'людей: {len(rows)}, из них QA: {qa_count}')

    def row_values(self, row):
        comment = (self.app.roles.get(row['name']) or {}).get('comment', '')
        return {'iid': row['name'], 'values': (
            row['name'], 'QA' if row['role'] == 'qa' else 'разработка',
            fmt_h(row['total']), fmt_h(row['dev']), fmt_h(row['qa']),
            percent(row['share']), comment,
        )}

    def selection(self):
        return [self.tree.item(item, 'values')[0] for item in self.tree.selection()]

    def toggle_role(self, _event=None):
        names = self.selection()
        if not names or not self.app.data:
            return
        current = self.app.data['roles'].get(names[0], {}).get('role', 'dev')
        self.app.apply_roles(names, 'dev' if current == 'qa' else 'qa')

    def set_role(self, role):
        names = self.selection()
        if not names:
            messagebox.showinfo('Роли', 'Выберите одного или нескольких человек в таблице',
                                parent=self)
            return
        self.app.apply_roles(names, role)

    def export_table(self):
        return people_table(self.app.data['people'], self.app.roles)


class MonthsTab(TableTab):
    title = 'Месяцы'
    columns = MONTH_COLS
    default_sort = 'month'
    slug = 'months'

    def __init__(self, app, notebook):
        super().__init__(app, notebook)
        self.create_tree()

    def rows(self):
        return self.app.data['months']

    def row_values(self, row):
        return {'iid': row['month'], 'values': (
            row['month'], fmt_h(row['dev']), fmt_h(row['qa']), fmt_h(row['total']),
            percent(row['qa_share']),
        )}

    def export_table(self):
        return months_table(self.app.data['months'])
