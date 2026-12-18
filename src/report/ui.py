"""Окно отчёта: период, KPI, загрузка и экспорт.

Таблицы и их сортировка живут во вкладках (`report/tabs.py`), расчёты —
в `aggregate`, правила — в `rules`.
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
from .format import fmt_int
from .progress import progress
from .roles import set_role
from .sync import HISTORY_FROM
from .sync import reset_cache as reset_cache_db
from .tabs import MonthsTab, PeopleTab, ProjectsTab, TasksTab
from .ui_task import TaskWindow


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
        self.project_filter = tk.StringVar(value='Все проекты')
        self.only_qa = tk.BooleanVar(value=False)
        self.task_limit = tk.StringVar(value='200')
        self.people_search = tk.StringVar()

        self.data = None
        self.roles = {}
        self.project_labels = {}
        self._queue = queue.Queue()
        self._busy = False

        self._init_fonts()
        self._init_styles()
        self._build()

        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.after(150, self._initial_reload)

    # ---------------------------------------------------------------- стили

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

    # ---------------------------------------------------------------- разметка

    def _build(self):
        top = ttk.Frame(self, padding=(16, 12, 16, 4))
        top.pack(fill='x')
        ttk.Label(top, text='Разработка vs тестирование',
                  style='Report.H1.TLabel').pack(side='left')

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
        ttk.Entry(bar, textvariable=self.period_from, width=11,
                  style='Report.TEntry').pack(side='left', padx=(6, 2))
        ttk.Label(bar, text='—', style='Report.TLabel').pack(side='left')
        ttk.Entry(bar, textvariable=self.period_to, width=11,
                  style='Report.TEntry').pack(side='left', padx=(2, 8))

        self.btn_apply = ttk.Button(bar, text='Применить', style='Report.TButton',
                                    command=self.reload)
        self.btn_apply.pack(side='left')
        self.btn_refresh = ttk.Button(bar, text='Обновить из Tracker', style='Report.TButton',
                                      command=lambda: self.reload(sync=True))
        self.btn_refresh.pack(side='left', padx=6)
        ttk.Button(bar, text='Экспорт CSV', style='Report.TButton',
                   command=self.export_csv).pack(side='left', padx=(6, 0))
        ttk.Button(bar, text='Сбросить кеш', style='Report.TButton',
                   command=self.reset_cache).pack(side='left', padx=6)

        self.status_label = ttk.Label(bar, textvariable=self.status,
                                      style='Report.Muted.TLabel')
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

        self.projects_tab = ProjectsTab(self, self.notebook)
        self.tasks_tab = TasksTab(self, self.notebook)
        self.people_tab = PeopleTab(self, self.notebook)
        self.months_tab = MonthsTab(self, self.notebook)
        self.tabs = [self.projects_tab, self.tasks_tab, self.people_tab, self.months_tab]

        self.footer = ttk.Label(self, text='', style='Report.Muted.TLabel',
                                padding=(16, 0, 16, 8))
        self.footer.pack(fill='x')

    def _card(self, parent, caption):
        card = ttk.Frame(parent, relief='groove', borderwidth=1)
        card.pack(side='left', fill='both', expand=True, padx=(0, 8))
        ttk.Label(card, text=caption, style='Report.Muted.TLabel').pack(
            anchor='w', padx=14, pady=(9, 0))
        value = ttk.Label(card, text='—', style='Report.Kpi.TLabel')
        value.pack(anchor='w', padx=14, pady=(0, 9))
        return value

    # ---------------------------------------------------------------- период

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

    # ---------------------------------------------------------------- загрузка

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

    # ---------------------------------------------------------------- отрисовка

    def _render_all(self):
        summary = self.data['summary']
        self.kpi_total.configure(text=fmt_int(round(summary['total'])))
        self.kpi_dev.configure(text=fmt_int(round(summary['dev'])))
        self.kpi_qa.configure(text=fmt_int(round(summary['qa'])))
        self.kpi_share.configure(text=f"{summary['share']:.1f}%".replace('.', ','))
        self.kpi_tasks.configure(text=fmt_int(summary['tasks']))

        # Проекты заполняются первыми: они обновляют подписи для фильтра задач.
        for tab in self.tabs:
            tab.fill()

        counts = self.data.get('counts') or {}
        coverage = self.data.get('coverage') or {}
        synced = (coverage.get('last_sync') or '—')[:16].replace('T', ' ')
        self.footer.configure(
            text=f"В кеше: {fmt_int(counts.get('issues', 0))} задач, "
                 f"{fmt_int(counts.get('worklogs', 0))} списаний · "
                 f"данные с {(coverage.get('coverage_from') or '—')[:10]} · "
                 f"обновлено {synced}")

    # ---------------------------------------------------------------- действия

    def open_project(self, label):
        self.project_filter.set(label)
        self.notebook.select(self.tasks_tab)
        self.tasks_tab.fill()

    def open_task(self, key):
        TaskWindow(self, key)

    def apply_roles(self, names, role):
        for name in names:
            set_role(name, role)
        self.reload(sync=False)

    def export_csv(self):
        if not self.data:
            messagebox.showinfo('Экспорт', 'Данные ещё не загружены', parent=self)
            return

        tab = self.notebook.nametowidget(self.notebook.select())
        headers, rows = tab.export_table()
        stamp = f"{self.data['from']}_{self.data['to']}"

        path = filedialog.asksaveasfilename(
            parent=self, title='Сохранить CSV', defaultextension='.csv',
            initialfile=f'dev_vs_qa_{stamp}_{tab.slug}.csv',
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

    # ---------------------------------------------------------------- совместимость

    # Старые имена оставлены для скриптов проверки: ими пользуются тестовые
    # харнессы. Новый код должен обращаться к вкладкам напрямую.
    tv_projects = property(lambda self: self.projects_tab.tree)
    tv_tasks = property(lambda self: self.tasks_tab.tree)
    tv_people = property(lambda self: self.people_tab.tree)
    tv_months = property(lambda self: self.months_tab.tree)
    project_combo = property(lambda self: self.tasks_tab.project_combo)
    tasks_label = property(lambda self: self.tasks_tab.counter)
    people_label = property(lambda self: self.people_tab.counter)

    def _fill_tasks(self):
        self.tasks_tab.fill()

    def _filtered_tasks(self):
        return self.tasks_tab.filtered()

    def _sort_by(self, tree, key):
        for tab in self.tabs:
            if tab.tree is tree:
                tab.sort_by(key)
                return
