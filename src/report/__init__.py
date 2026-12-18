"""Отчёт «разработка vs тестирование» по worklog Yandex Tracker.

Публичная поверхность пакета — здесь. Внутри:

* `auth`      — откуда взять токен;
* `http`      — клиент Tracker с повторами и таймаутами;
* `db`        — схема и подключение к `data.db`;
* `sync`      — загрузка задач и списаний в кеш;
* `roles`     — кто QA и авто-разметка;
* `rules`     — правила классификации часов;
* `aggregate` — срезы по проектам, задачам, людям, месяцам;
* `export`    — таблицы для CSV;
* `ui`        — окно отчёта, `ui_task` — детализация задачи.
"""

from .aggregate import snapshot, task_detail
from .errors import AuthError
from .roles import read_roles, set_role
from .rules import classify, iso_hours
from .sync import HISTORY_FROM, reset_cache
from .ui import Report, ReportWindow

__all__ = [
    'snapshot', 'task_detail', 'reset_cache',
    'set_role', 'read_roles', 'classify', 'iso_hours', 'HISTORY_FROM',
    'AuthError', 'Report', 'ReportWindow',
]
