"""Окно отчёта: период, вкладки, фильтры, роли, экспорт.

Данные и правила живут в `aggregate`/`rules`, здесь только представление.
"""

from __future__ import annotations

import csv
import datetime as dt
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
import tkinter.messagebox as messagebox
from tkinter import filedialog, ttk

from .aggregate import snapshot
from .db import has_cache
from .errors import AuthError
from .format import fmt_h, fmt_int
from .export import months_table, people_table, projects_table, tasks_table
from .progress import progress
from .roles import set_role
from .sync import HISTORY_FROM
from .sync import reset_cache as reset_cache_db
from .ui_task import TaskWindow

# Оформление — штатное, как в остальных окнах приложения: цвета и фон берутся
# из темы Tk. Свои стили задают только шрифты и отступы, чтобы окно читалось
# одинаково в любой системной теме.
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


class Report:
    """Точка входа из меню: одно окно на приложение."""

    def __init__(self):
        self.window = None

    def init(self, root_frame):
        if self.window is not None and self.window.winfo_exists():
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
            return
        self.window = ReportWindow(root_frame)


class ReportWindow(tk.Toplevel):
    def __init__(self, root_frame):
        super().__init__(root_frame)
        self.title('Разработка vs тестирование — Yandex Tracker')
        self.geometry('1330x860')
        self.minsize(1040, 620)

        today = dt.date.today()
        self.period_from = tk.StringVar(value=f'{today.year}-01-01')
        self.period_to = tk.StringVar(value=today.isoformat())
        self.status = tk.StringVar(value='Готово')
        self.search = tk.StringVar()
        self.project_filter = tk.StringVar(value=ALL_PROJECTS)
        self.only_qa = tk.BooleanVar(value=False)
        self.task_limit = tk.StringVar(value='200')
        self.people_search = tk.StringVar()

        self.data = None
        self.roles = {}
        self.project_labels = {}
        self._queue = queue.Queue()
        self._busy = False
        self._sort = {}
        self._renderers = {}
        self._titles = {}

        self._init_fonts()
        self._init_styles()
        self._build()

        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.after(150, self._initial_reload)

    # ---------------------------------------------------------------- style

    def _init_fonts(self):
        base = tkfont.nametofont('TkDefaultFont')
        family = base.actual('family')
        size = base.actual('size')
        self.f_normal = (family, size)
        self.f_bold = (family, size, 'bold')
        self.f_small = (family, max(size - 1, 8))
        self.f_h1 = (family, max(size + 6, 15), 'bold')
        self.f_kpi = (family, max(size + 9, 19), 'bold')

    def _init_styles(self):
        style = ttk.Style(self)
        style.configure('Report.TLabel', font=self.f_normal)
        style.configure('Report.Muted.TLabel', font=self.f_small)
        style.configure('Report.H1.TLabel', font=self.f_h1)
        style.configure('Report.Kpi.TLabel', font=self.f_kpi)
        style.configure('Report.TButton', font=self.f_normal, padding=(9, 4))
        style.configure('Report.TNotebook', borderwidth=0)
        style.configure('Report.TNotebook.Tab', font=self.f_normal, padding=(18, 7))
        style.configure('Report.Treeview', font=self.f_normal, rowheight=25)
        style.configure('Report.Treeview.Heading', font=self.f_bold, padding=(6, 6))
        style.configure('Report.TEntry', font=self.f_normal)

    # ---------------------------------------------------------------- layout

    def _build(self):
        top = ttk.Frame(self, padding=(16, 12, 16, 4))
        top.pack(fill='x')
        ttk.Label(top, text='Разработка vs тестирование', style='Report.H1.TLabel').pack(side='left')

        presets = ttk.Frame(top)
        presets.pack(side='right')
        for text, handler in (
                ('Этот месяц', self._period_month),
                ('Прошлый месяц', self._period_prev_month),
                ('Квартал', self._period_quarter),
                ('Этот год', self._period_year),
                ('Прошлый год', self._period_prev_year),
                ('Всё время', self._period_all)):
            ttk.Button(presets, text=text, style='Report.TButton',
                       command=handler).pack(side='left', padx=2)

        bar = ttk.Frame(self, padding=(16, 0, 16, 8))
        bar.pack(fill='x')
        ttk.Label(bar, text='Период:', style='Report.TLabel').pack(side='left')
        ttk.Entry(bar, textvariable=self.period_from, width=11, style='Report.TEntry').pack(
            side='left', padx=(6, 2))
        ttk.Label(bar, text='—', style='Report.TLabel').pack(side='left')
        ttk.Entry(bar, textvariable=self.period_to, width=11, style='Report.TEntry').pack(
            side='left', padx=(2, 8))

        self.btn_apply = ttk.Button(bar, text='Применить', style='Report.TButton', command=self.reload)
        self.btn_apply.pack(side='left')
        self.btn_refresh = ttk.Button(bar, text='Обновить из Tracker', style='Report.TButton',
                                      command=lambda: self.reload(sync=True))
        self.btn_refresh.pack(side='left', padx=6)
        ttk.Button(bar, text='Экспорт CSV', style='Report.TButton', command=self.export_csv).pack(
            side='left', padx=(6, 0))
        ttk.Button(bar, text='Сбросить кеш', style='Report.TButton', command=self.reset_cache).pack(
            side='left', padx=6)

        self.status_label = ttk.Label(bar, textvariable=self.status, style='Report.Muted.TLabel')
        self.status_label.pack(side='right')
        self.progress = ttk.Progressbar(bar, length=150, mode='determinate')
        self.progress.pack(side='right', padx=10)

        kpi = ttk.Frame(self, padding=(16, 0, 16, 10))
        kpi.pack(fill='x')
        self.kpi_total = self._card(kpi, 'Всего часов')
        self.kpi_dev = self._card(kpi, 'Разработка')
        self.kpi_qa = self._card(kpi, 'Тестирование')
        self.kpi_share = self._card(kpi, 'Доля тестирования')
        self.kpi_tasks = self._card(kpi, 'Задач с часами')

        self.notebook = ttk.Notebook(self, style='Report.TNotebook')
        self.notebook.pack(fill='both', expand=True, padx=16, pady=(0, 6))

        self._build_projects_tab()
        self._build_tasks_tab()
        self._build_people_tab()
        self._build_months_tab()

        self.footer = ttk.Label(self, text='', style='Report.Muted.TLabel', padding=(16, 0, 16, 8))
        self.footer.pack(fill='x')

    def _card(self, parent, caption):
        card = ttk.Frame(parent, relief='groove', borderwidth=1)
        card.pack(side='left', fill='both', expand=True, padx=(0, 8))
        ttk.Label(card, text=caption, style='Report.Muted.TLabel').pack(
            anchor='w', padx=14, pady=(9, 0))
        value = ttk.Label(card, text='—', style='Report.Kpi.TLabel')
        value.pack(anchor='w', padx=14, pady=(0, 9))
        return value

    # ---------------------------------------------------------------- tabs

    def _build_projects_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text='Проекты')
        ttk.Label(tab, text='Двойной клик по проекту — показать его задачи',
                  style='Report.Muted.TLabel').pack(anchor='w', pady=(0, 6))
        self.tv_projects = self._make_tree(tab, PROJECT_COLS)
        self.tv_projects.bind('<Double-1>', self._open_project)
        self._renderers[self.tv_projects] = self._fill_projects

    def _build_tasks_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text='Задачи')
        ttk.Label(
            tab,
            text='Первые три числовые колонки — часы за выбранный период, '
                 '«Всего за всё время» — всё, что списано на задачу за всю историю.',
            style='Report.Muted.TLabel',
        ).pack(anchor='w', pady=(0, 6))

        bar = ttk.Frame(tab)
        bar.pack(fill='x', pady=(0, 8))
        ttk.Label(bar, text='Поиск:', style='Report.TLabel').pack(side='left')
        entry = ttk.Entry(bar, textvariable=self.search, width=30, style='Report.TEntry')
        entry.pack(side='left', padx=(6, 12))
        entry.bind('<KeyRelease>', lambda _e: self._fill_tasks())

        ttk.Label(bar, text='Проект:', style='Report.TLabel').pack(side='left')
        self.project_combo = ttk.Combobox(bar, textvariable=self.project_filter, width=28,
                                          state='readonly', font=self.f_normal)
        self.project_combo.pack(side='left', padx=(6, 12))
        self.project_combo.bind('<<ComboboxSelected>>', lambda _e: self._fill_tasks())

        ttk.Checkbutton(bar, text='только с QA', variable=self.only_qa,
                        command=self._fill_tasks).pack(side='left')

        ttk.Label(bar, text='Показать:', style='Report.TLabel').pack(side='left', padx=(14, 0))
        limit = ttk.Combobox(bar, textvariable=self.task_limit, width=6, state='readonly',
                             values=['200', '1000', 'все'], font=self.f_normal)
        limit.pack(side='left', padx=6)
        limit.bind('<<ComboboxSelected>>', lambda _e: self._fill_tasks())

        self.tasks_label = ttk.Label(bar, text='', style='Report.Muted.TLabel')
        self.tasks_label.pack(side='right')

        self.tv_tasks = self._make_tree(tab, TASK_COLS)
        self.tv_tasks.bind('<Double-1>', self._open_task)
        self._renderers[self.tv_tasks] = self._fill_tasks

    def _build_people_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text='Люди и роли')
        ttk.Label(
            tab,
            text='Кто отмечен QA — его часы считаются тестированием, все остальные — разработкой.\n'
                 'Двойной клик переключает роль и сразу пересчитывает отчёт.',
            style='Report.Muted.TLabel', justify='left',
        ).pack(anchor='w', pady=(0, 8))

        bar = ttk.Frame(tab)
        bar.pack(fill='x', pady=(0, 8))
        ttk.Label(bar, text='Поиск:', style='Report.TLabel').pack(side='left')
        entry = ttk.Entry(bar, textvariable=self.people_search, width=26, style='Report.TEntry')
        entry.pack(side='left', padx=(6, 12))
        entry.bind('<KeyRelease>', lambda _e: self._fill_people())

        ttk.Button(bar, text='Сделать QA', style='Report.TButton',
                   command=lambda: self._set_role('qa')).pack(side='left')
        ttk.Button(bar, text='Сделать разработчиком', style='Report.TButton',
                   command=lambda: self._set_role('dev')).pack(side='left', padx=6)

        self.people_label = ttk.Label(bar, text='', style='Report.Muted.TLabel')
        self.people_label.pack(side='right')

        self.tv_people = self._make_tree(tab, PEOPLE_COLS)
        self.tv_people.configure(selectmode='extended')
        self.tv_people.bind('<Double-1>', self._toggle_role)
        self._renderers[self.tv_people] = self._fill_people

    def _build_months_tab(self):
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text='Месяцы')
        self.tv_months = self._make_tree(tab, MONTH_COLS)
        self._renderers[self.tv_months] = self._fill_months

    def _make_tree(self, parent, columns):
        wrap = ttk.Frame(parent)
        wrap.pack(fill='both', expand=True)
        tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show='headings',
                            style='Report.Treeview', selectmode='browse')
        self._titles[tree] = {}
        for key, title, width, anchor in columns:
            self._titles[tree][key] = title
            tree.column(key, width=width, anchor=anchor, stretch=False)
            tree.heading(key, text=title,
                         command=lambda k=key, t=tree: self._sort_by(t, k))
        vertical = ttk.Scrollbar(wrap, orient='vertical', command=tree.yview)
        horizontal = ttk.Scrollbar(wrap, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        return tree

    def _sort_by(self, tree, key):
        current = self._sort.get(tree)
        self._sort[tree] = (key, not (current and current[0] == key and current[1]))
        self._update_headings(tree)
        self._renderers[tree]()

    def _update_headings(self, tree):
        current = self._sort.get(tree)
        for key, title in self._titles[tree].items():
            arrow = ''
            if current and current[0] == key:
                arrow = ' ↓' if current[1] else ' ↑'
            tree.heading(key, text=title + arrow)

    def _sorted(self, tree, rows, default='total'):
        key, reverse = self._sort.get(tree, (default, True))

        def value(row):
            item = row.get(key)
            if item is None:
                return (1, '')
            if isinstance(item, str):
                return (0, item.lower())
            return (0, item)

        try:
            return sorted(rows, key=value, reverse=reverse)
        except TypeError:
            return sorted(rows, key=lambda r: str(r.get(key) or ''), reverse=reverse)

    # ---------------------------------------------------------------- period

    def _set_period(self, begin, end):
        self.period_from.set(begin.isoformat())
        self.period_to.set(end.isoformat())
        self.reload()

    def _period_month(self):
        today = dt.date.today()
        self._set_period(today.replace(day=1), today)

    def _period_prev_month(self):
        first = dt.date.today().replace(day=1)
        end = first - dt.timedelta(days=1)
        self._set_period(end.replace(day=1), end)

    def _period_quarter(self):
        today = dt.date.today()
        month = ((today.month - 1) // 3) * 3 + 1
        self._set_period(dt.date(today.year, month, 1), today)

    def _period_year(self):
        today = dt.date.today()
        self._set_period(dt.date(today.year, 1, 1), today)

    def _period_prev_year(self):
        year = dt.date.today().year - 1
        self._set_period(dt.date(year, 1, 1), dt.date(year, 12, 31))

    def _period_all(self):
        self._set_period(HISTORY_FROM, dt.date.today())

    # ---------------------------------------------------------------- loading

    def _dates(self):
        try:
            begin = dt.date.fromisoformat(self.period_from.get().strip())
            end = dt.date.fromisoformat(self.period_to.get().strip())
        except ValueError:
            messagebox.showerror('Период', 'Даты должны быть в формате ГГГГ-ММ-ДД', parent=self)
            return None
        if begin > end:
            messagebox.showerror('Период', 'Дата начала позже даты конца', parent=self)
            return None
        return begin, end

    def _initial_reload(self):
        """Первый показ: тянем из Tracker только если кеша ещё нет."""
        self.reload(sync=not has_cache())

    def reload(self, sync=False):
        if self._busy:
            return
        dates = self._dates()
        if not dates:
            return
        begin, end = dates

        self._busy = True
        self.status.set('Загружаю данные…')
        self.progress.stop()
        self.progress.configure(mode='indeterminate')
        self.progress.start(12)
        self.btn_apply.state(['disabled'])
        self.btn_refresh.state(['disabled'])

        thread = threading.Thread(target=self._worker, args=(begin, end, sync), daemon=True)
        thread.start()
        self.after(150, self._poll)

    def _worker(self, begin, end, sync):
        try:
            self._queue.put(('ok', snapshot(begin, end, sync_data=sync)))
        except Exception as error:  # noqa: BLE001 - показываем пользователю
            self._queue.put(('error', error))

    def _poll(self):
        if not self.winfo_exists():
            return
        try:
            kind, payload = self._queue.get_nowait()
        except queue.Empty:
            state = progress()
            if state.get('stage') == 'issues' and state.get('total'):
                self.progress.stop()
                self.progress.configure(mode='determinate', maximum=state['total'],
                                        value=state['done'])
                self.status.set(f"Загружаю задачи: {state['done']} из {state['total']}")
            elif state.get('stage') == 'worklogs' and state.get('total'):
                self.progress.stop()
                self.progress.configure(mode='determinate', maximum=state['total'],
                                        value=state['done'])
                self.status.set(f"Докачиваю списания: {state['done']} из {state['total']}")
            self.after(250, self._poll)
            return

        self._busy = False
        self.progress.stop()
        self.progress.configure(mode='determinate', value=0)
        self.btn_apply.state(['!disabled'])
        self.btn_refresh.state(['!disabled'])

        if kind == 'error':
            self.status.set('Ошибка загрузки')
            if isinstance(payload, AuthError):
                messagebox.showerror('Yandex Tracker', str(payload), parent=self)
            else:
                messagebox.showerror('Yandex Tracker',
                                     f'Не удалось получить данные:\n{payload}', parent=self)
            return

        self.data = payload
        self.roles = payload.get('roles') or {}
        self.status.set(f"Период {payload['from']} — {payload['to']}")
        self._render_all()

    # ---------------------------------------------------------------- render

    def _render_all(self):
        summary = self.data['summary']
        self.kpi_total.configure(text=fmt_int(round(summary['total'])))
        self.kpi_dev.configure(text=fmt_int(round(summary['dev'])))
        self.kpi_qa.configure(text=fmt_int(round(summary['qa'])))
        self.kpi_share.configure(text=f"{summary['share']:.1f}%".replace('.', ','))
        self.kpi_tasks.configure(text=fmt_int(summary['tasks']))

        self._fill_projects()
        self._fill_project_combo()
        self._fill_tasks()
        self._fill_people()
        self._fill_months()
        self._update_headings(self.tv_projects)
        self._update_headings(self.tv_tasks)
        self._update_headings(self.tv_people)
        self._update_headings(self.tv_months)

        counts = self.data.get('counts') or {}
        coverage = self.data.get('coverage') or {}
        synced = (coverage.get('last_sync') or '—')[:16].replace('T', ' ')
        self.footer.configure(
            text=f"В кеше: {fmt_int(counts.get('issues', 0))} задач, "
                 f"{fmt_int(counts.get('worklogs', 0))} списаний · "
                 f"данные с {(coverage.get('coverage_from') or '—')[:10]} · "
                 f"обновлено {synced}")

    def _fill_projects(self):
        rows = self._sorted(self.tv_projects, self.data['projects'], default='total')
        self.project_labels = {row['label']: row['queue'] for row in self.data['projects']}
        self.tv_projects.delete(*self.tv_projects.get_children())
        for index, row in enumerate(rows):
            self.tv_projects.insert('', 'end', iid=row['queue'], values=(
                row['label'], fmt_int(row['tasks']), fmt_h(row['dev']), fmt_h(row['qa']),
                fmt_h(row['total']), f"{row['qa_share']:.1f}".replace('.', ','),
                fmt_h(row['dev_per_task']), fmt_h(row['qa_per_task']),
                f"{row['qa_share_avg']:.1f}".replace('.', ','),
                row['dev_people'], row['qa_people'],
            ))

    def _fill_project_combo(self):
        labels = [ALL_PROJECTS] + [row['label'] for row in self.data['projects']]
        self.project_combo.configure(values=labels)
        if self.project_filter.get() not in labels:
            self.project_filter.set(ALL_PROJECTS)

    def _filtered_tasks(self):
        # В таблице — задачи с часами за выбранный период; часы за всё время
        # показываются отдельной колонкой.
        rows = [row for row in self.data['tasks'] if row['total'] > 0]
        label = self.project_filter.get()
        if label and label != ALL_PROJECTS:
            queue_key = self.project_labels.get(label)
            if queue_key:
                rows = [row for row in rows if row['queue'] == queue_key]

        text = self.search.get().strip().lower()
        if text:
            rows = [row for row in rows
                    if text in (row['summary'] or '').lower() or text in row['key'].lower()]
        if self.only_qa.get():
            rows = [row for row in rows if row['qa_h'] > 0]
        return rows

    def _fill_tasks(self):
        if not self.data:
            return
        rows = self._sorted(self.tv_tasks, self._filtered_tasks(), default='total')
        limit = self.task_limit.get()
        shown = rows if limit == 'все' else rows[:int(limit or 200)]

        self.tv_tasks.delete(*self.tv_tasks.get_children())
        for row in shown:
            self.tv_tasks.insert('', 'end', iid=row['key'], values=(
                row['key'], row['summary'], row['queue_name'], row['type'],
                fmt_h(row['dev']), fmt_h(row['qa_h']), fmt_h(row['total']),
                fmt_h(row['total_all']), row['status'],
            ))
        self.tasks_label.configure(
            text=f'{len(shown)} из {len(rows)} задач · всего в кеше {len(self.data["tasks"])}')

    def _fill_people(self):
        if not self.data:
            return
        text = self.people_search.get().strip().lower()
        rows = [row for row in self.data['people'] if text in (row['name'] or '').lower()]
        if self.tv_people in self._sort:
            rows = self._sorted(self.tv_people, rows, default='total')
        else:
            rows = sorted(rows, key=lambda r: (r['role'] != 'qa', -r['total']))

        self.tv_people.delete(*self.tv_people.get_children())
        for index, row in enumerate(rows):
            comment = (self.roles.get(row['name']) or {}).get('comment', '')
            self.tv_people.insert('', 'end', iid=row['name'], values=(
                row['name'], 'QA' if row['role'] == 'qa' else 'разработка',
                fmt_h(row['total']), fmt_h(row['dev']), fmt_h(row['qa']),
                f"{row['share']:.1f}".replace('.', ','), comment,
            ))
        qa_count = sum(1 for row in rows if row['role'] == 'qa')
        self.people_label.configure(text=f'людей: {len(rows)}, из них QA: {qa_count}')

    def _fill_months(self):
        if not self.data:
            return
        rows = self._sorted(self.tv_months, self.data['months'], default='month')
        self.tv_months.delete(*self.tv_months.get_children())
        for index, row in enumerate(rows):
            self.tv_months.insert('', 'end', iid=row['month'], values=(
                row['month'], fmt_h(row['dev']), fmt_h(row['qa']), fmt_h(row['total']),
                f"{row['qa_share']:.1f}".replace('.', ','),
            ))

    # ---------------------------------------------------------------- actions

    def _open_project(self, _event=None):
        selection = self.tv_projects.selection()
        if not selection:
            return
        label = self.tv_projects.item(selection[0], 'values')[0]
        if label not in self.project_labels:
            return
        self.project_filter.set(label)
        self.notebook.select(1)
        self._fill_tasks()

    def _open_task(self, _event=None):
        selection = self.tv_tasks.selection()
        if not selection:
            return
        key = self.tv_tasks.item(selection[0], 'values')[0]
        TaskWindow(self, key)

    def _selected_people(self):
        return [self.tv_people.item(item, 'values')[0] for item in self.tv_people.selection()]

    def _toggle_role(self, _event=None):
        names = self._selected_people()
        if not names:
            return
        current = self.data['roles'].get(names[0], {}).get('role', 'dev') if self.data else 'dev'
        self._apply_roles(names, 'dev' if current == 'qa' else 'qa')

    def _set_role(self, role):
        names = self._selected_people()
        if not names:
            messagebox.showinfo('Роли', 'Выберите одного или нескольких человек в таблице',
                                parent=self)
            return
        self._apply_roles(names, role)

    def _apply_roles(self, names, role):
        for name in names:
            set_role(name, role)
        self.reload(sync=False)

    def export_csv(self):
        if not self.data:
            messagebox.showinfo('Экспорт', 'Данные ещё не загружены', parent=self)
            return

        tab = self.notebook.tab(self.notebook.select(), 'text')
        stamp = f"{self.data['from']}_{self.data['to']}"
        if tab == 'Проекты':
            headers, rows = projects_table(self.data['projects'])
            slug = 'projects'
        elif tab == 'Задачи':
            headers, rows = tasks_table(self._sorted(self.tv_tasks, self._filtered_tasks()))
            slug = 'tasks'
        elif tab == 'Люди и роли':
            headers, rows = people_table(self.data['people'], self.roles)
            slug = 'people'
        else:
            headers, rows = months_table(self.data['months'])
            slug = 'months'

        path = filedialog.asksaveasfilename(
            parent=self, title='Сохранить CSV', defaultextension='.csv',
            initialfile=f'dev_vs_qa_{stamp}_{slug}.csv',
            filetypes=[('CSV', '*.csv'), ('Все файлы', '*.*')])
        if not path:
            return
        with open(path, 'w', encoding='utf-8-sig', newline='') as file:
            writer = csv.writer(file, delimiter=';')
            writer.writerow(headers)
            writer.writerows(rows)
        self.status.set(f'Сохранено: {path}')

    def reset_cache(self):
        if not messagebox.askyesno(
                'Кеш',
                'Удалить загруженные задачи и списания? Список ролей сохранится.\n'
                'Следующая загрузка будет долгой — данные снова скачаются из Tracker.',
                parent=self):
            return
        reset_cache_db(keep_roles=True)
        self.data = None
        self.reload()
