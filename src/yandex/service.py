"""Авторизация и операции Yandex Tracker для приложения.

Здесь только адаптер: транспорт — `src.tracker.client`, OAuth —
`src.tracker.auth`, окно входа — `src.features.auth_window`. Интерфейс и
транспорт больше не переплетены в одном классе.
"""

from __future__ import annotations

import calendar
import datetime
import logging

import isodate

from src.core.timefmt import hms_to_second, utcnow_iso
from src.features.auth_window import AuthWindow
from src.sqlite.service import sqlite
from src.tracker import auth as oauth
from src.tracker.client import TrackerAuthError, TrackerClient, TrackerError

log = logging.getLogger(__name__)


class Login:
    def __init__(self, store=None, client_factory=None, auth_window_factory=None):
        self.store = store or sqlite
        self.client_factory = client_factory or TrackerClient
        self.auth_window_factory = auth_window_factory or AuthWindow
        self.org_id = None
        self.access_token = None
        self.jwt = None
        self._refresh_tried = False

    # ---------------------------------------------------------------- токены

    def _credentials(self):
        try:
            row = self.store.get_settings()[0]
        except Exception:  # noqa: BLE001 - базы/настроек может не быть
            log.debug('Не удалось прочитать настройки', exc_info=True)
            return '', '', ''
        return (row[1] or ''), (row[2] or ''), (row[4] or '')

    def _client(self):
        return self.client_factory(self.access_token, self.org_id or '')

    def _save_tokens(self, tokens):
        self.access_token = tokens['access_token']
        self.jwt = tokens.get('refresh_token') or self.jwt
        self.store.update_settings(token=self.access_token, jwt=self.jwt)

    # ---------------------------------------------------------------- вход

    def isLogin(self):
        """Пользователь Tracker, False при ошибке или None после отмены входа."""
        self.access_token, self.jwt, self.org_id = self._credentials()
        if not self.access_token and not self.jwt:
            return self.GUI()
        try:
            return self._client().myself()
        except TrackerAuthError:
            return self.refreshJWT()
        except TrackerError as error:
            log.warning('Tracker недоступен при входе: %s', error)
            return False

    def refreshJWT(self):
        """Обновляет access token и сохраняет его в настройках."""
        if self._refresh_tried:
            return self.GUI()
        self._refresh_tried = True
        try:
            tokens = oauth.refresh(self.jwt)
            if not tokens:
                return self.GUI()
            self._save_tokens(tokens)
            self.access_token, self.jwt, self.org_id = self._credentials()
            return self._client().myself()
        except TrackerAuthError:
            return self.GUI()
        except TrackerError as error:
            log.warning('Не удалось войти после обновления токена: %s', error)
            return False
        finally:
            self._refresh_tried = False

    def GUI(self):
        if self.org_id is None:
            self.org_id = self._credentials()[2]
        return self.auth_window_factory(self.store).run()

    def set_org_id(self, org_id: str):
        self.org_id = org_id
        self.access_token, self.jwt, _ = self._credentials()

    def show(self):
        return bool(self.isLogin())

    # ---------------------------------------------------------------- данные

    def write_worklog(self, task_id: str, start: str, duration: str, comment: str):
        """Отправляет списание. `start` — когда запустили таймер."""
        return self._client().write_worklog(
            task_id, start or utcnow_iso(), int(duration), comment)

    def get_statistic_fro_month(self, user_login: str, from_data: str, to_data: str):
        return self._client().worklogs(user_login, from_data, to_data)

    def get_issue_by_query(self, query: str, page: int):
        """(задачи, заголовки) или ([], {}) при ошибке."""
        try:
            return self._client().issues(query, page)
        except TrackerError as error:
            log.warning('Поиск задач не удался: %s', error)
            return [], {}

    def get_month_array(self, month=None, year=None):
        today = datetime.datetime.now()
        month = month or today.date().month
        year = year or today.date().year

        user = self.isLogin()
        month_day_arr = {}

        count_days = calendar.monthrange(year, month)[1] + 1
        for day in range(1, count_days):
            month_day_arr[datetime.date(year, month, day).isoformat()] = 0

        entries = []
        for day in month_day_arr:
            try:
                day_entries = self.get_statistic_fro_month(
                    user['login'], f'{day}T00:00:00', f'{day}T23:59:59')
            except TrackerError as error:
                log.warning('Списания за %s не получены: %s', day, error)
                continue
            entries.extend(day_entries or [])

        all_month = 0
        for entry in entries:
            date = str(datetime.datetime.fromisoformat(entry['createdAt'].split('T')[0]).date())
            if date in month_day_arr:
                duration = isodate.parse_duration(entry['duration'])
                month_day_arr[date] += int(duration.total_seconds())
                all_month += int(hms_to_second(duration, 8))

        return month_day_arr, entries, all_month, count_days


login = Login()
