"""Числовые подписи в интерфейсе и CSV."""

from __future__ import annotations


def fmt_h(value):
    """Часы: 1 234,5 (неразрывный пробел, запятая)."""
    if value is None:
        return '—'
    return f'{value:,.1f}'.replace(',', '\u00a0').replace('.', ',')


def fmt_int(value):
    return f'{value:,}'.replace(',', '\u00a0')
