"""Клиент Yandex Tracker: только HTTP и разбор ответов.

Ни токенов из базы, ни Tkinter здесь нет: клиент получает готовые
`token`/`org_id` и возвращает данные, а не объекты `requests`.
"""

from __future__ import annotations

from src import network

API = 'https://api.tracker.yandex.net/v2'


class TrackerError(RuntimeError):
    """Tracker ответил ошибкой; текст пригоден для показа пользователю."""

    def __init__(self, message, status=None, payload=None):
        super().__init__(message)
        self.status = status
        self.payload = payload


class TrackerAuthError(TrackerError):
    """401: токен недействителен, нужен повторный вход или refresh."""


class TrackerClient:
    def __init__(self, token, org_id=''):
        self.token = token or ''
        self.org_id = org_id or ''

    def _headers(self):
        headers = {'Authorization': f'OAuth {self.token}'}
        if self.org_id:
            headers['X-Cloud-Org-ID'] = self.org_id
        return headers

    def _check(self, response, expected=(200,)):
        if response.status_code == 401:
            raise TrackerAuthError('Токен Yandex Tracker отклонён (401)', 401)
        if response.status_code not in expected:
            raise TrackerError(
                f'Tracker {response.status_code}: {response.text[:200]}',
                response.status_code, response.text[:500])
        return response

    def myself(self):
        """Пользователь, которому принадлежит токен."""
        response = network.get(f'{API}/myself', headers=self._headers())
        return self._check(response).json()

    def write_worklog(self, task_id, start, seconds, comment):
        """Отправляет списание; `start` — когда запустили таймер."""
        response = network.post(
            f'{API}/issues/{task_id}/worklog',
            headers=self._headers(),
            json={
                'start': start,
                'duration': f'PT{seconds}S',
                'comment': comment,
            },
        )
        return self._check(response, expected=(201,)).json()

    def worklogs(self, login, start_iso, end_iso):
        """Списания пользователя за интервал."""
        response = network.post(
            f'{API}/worklog/_search',
            headers=self._headers(),
            json={
                'createdBy': login,
                'createdAt': {'from': start_iso, 'to': end_iso},
            },
        )
        return self._check(response).json()

    def issues(self, query, page, per_page=10):
        """Задачи по запросу: (элементы, заголовки с общим числом страниц)."""
        response = network.post(
            f'{API}/issues/_search?expand=attachments&perPage={per_page}&page={page}',
            headers=self._headers(),
            json={'query': f'{query}'},
        )
        return self._check(response).json(), dict(response.headers)
