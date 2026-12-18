"""Общие элементы таблиц отчёта: дерево, сортировка, заголовки."""

from __future__ import annotations

from tkinter import ttk


def make_tree(parent, columns, on_sort):
    """Treeview с прокруткой; клик по заголовку сортирует через `on_sort(key)`."""
    wrap = ttk.Frame(parent)
    wrap.pack(fill='both', expand=True)

    tree = ttk.Treeview(wrap, columns=[column[0] for column in columns],
                        show='headings', style='Report.Treeview', selectmode='browse')
    for key, title, width, anchor in columns:
        tree.column(key, width=width, anchor=anchor, stretch=False)
        tree.heading(key, text=title, command=lambda k=key: on_sort(k))

    vertical = ttk.Scrollbar(wrap, orient='vertical', command=tree.yview)
    horizontal = ttk.Scrollbar(wrap, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

    tree.grid(row=0, column=0, sticky='nsew')
    vertical.grid(row=0, column=1, sticky='ns')
    horizontal.grid(row=1, column=0, sticky='ew')
    wrap.rowconfigure(0, weight=1)
    wrap.columnconfigure(0, weight=1)
    return tree


def update_headings(tree, columns, sort):
    """Стрелка у активной колонки: ↓ по убыванию, ↑ по возрастанию."""
    key, reverse = sort if sort else (None, True)
    for column, title, _width, _anchor in columns:
        arrow = ''
        if column == key:
            arrow = ' ↓' if reverse else ' ↑'
        tree.heading(column, text=title + arrow)


def sort_rows(rows, key, reverse):
    """Сортировка строк отчёта; пустые значения уходят в конец."""
    if key is None:
        return list(rows)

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
        return sorted(rows, key=lambda row: str(row.get(key) or ''), reverse=reverse)


def percent(value):
    return f'{value:.1f}'.replace('.', ',')
