"""Окно детализации задачи: кто, когда и сколько списал."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from .aggregate import task_detail
from .format import fmt_h


class TaskWindow(tk.Toplevel):
    def __init__(self, master, key):
        super().__init__(master)
        self.title(f'{key} — списания времени')
        self.geometry('860x540')

        data = task_detail(key)
        if not data:
            messagebox.showerror('Задача', f'Нет данных по {key}', parent=self)
            self.destroy()
            return

        head = ttk.Frame(self, padding=(16, 14, 16, 4))
        head.pack(fill='x')
        ttk.Label(head, text=key, style='Report.H1.TLabel').pack(side='left')
        ttk.Button(head, text='Открыть в Tracker', style='Report.TButton',
                   command=lambda: webbrowser.open(data['url'])).pack(side='right')

        issue = data['issue']
        info = ttk.Frame(self, padding=(16, 0, 16, 10))
        info.pack(fill='x')
        ttk.Label(info, text=issue['summary'], style='Report.TLabel',
                  wraplength=790, justify='left').pack(anchor='w')
        meta = (f"{issue['queue_name']} · {issue['type']} · {issue['status']} · "
                f"исполнитель: {issue['assignee'] or '—'} · "
                f"QA: {', '.join(issue['qa']) or '—'}")
        ttk.Label(info, text=meta, style='Report.Muted.TLabel',
                  wraplength=790, justify='left').pack(anchor='w', pady=(4, 0))

        wrap = ttk.Frame(self, padding=(16, 0, 16, 8))
        wrap.pack(fill='both', expand=True)
        tree = ttk.Treeview(wrap, columns=('date', 'author', 'role', 'hours', 'source'),
                            show='headings', style='Report.Treeview', selectmode='none')
        for column, title, width, anchor in (
                ('date', 'Дата', 150, 'w'),
                ('author', 'Кто', 220, 'w'),
                ('role', 'Роль', 140, 'w'),
                ('hours', 'Часы', 80, 'e'),
                ('source', 'Как определена роль', 240, 'w')):
            tree.heading(column, text=title)
            tree.column(column, width=width, anchor=anchor, stretch=False)
        tree.pack(fill='both', expand=True)

        total = 0.0
        for entry in data['entries']:
            total += entry['hours']
            tree.insert('', 'end', values=(
                (entry['start'] or '')[:10],
                entry['author'],
                'QA' if entry['role'] == 'qa' else ('разработка' if entry['role'] == 'dev' else 'прочее'),
                fmt_h(entry['hours']),
                entry['source'],
            ))

        ttk.Label(self, text=f'Итого за всё время: {fmt_h(total)} ч', style='Report.TLabel',
                  font=master.f_bold).pack(anchor='e', padx=16, pady=(0, 12))
