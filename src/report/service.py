"""Совместимость: раньше окно отчёта жило в этом модуле.

Оставлено, чтобы старые импорты (`from src.report.service import Report`)
продолжали работать. Новый код должен импортировать из `src.report`.
"""

from .ui import Report, ReportWindow
from .ui_task import TaskWindow

__all__ = ['Report', 'ReportWindow', 'TaskWindow']
