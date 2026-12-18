"""HTTP-клиент Tracker: авторизация, повторы, разбор ошибок."""

from __future__ import annotations

import time

import requests

from .auth import get_auth, invalidate
from .errors import AuthError, NotFound

V3 = 'https://api.tracker.yandex.net/v3'
TRACKER_WEB = 'https://tracker.yandex.ru'

# Tracker отдаёт до 1000 задач за страницу, ответы бывают тяжёлыми.
TIMEOUT = (10, 60)

_session = requests.Session()
_session.trust_env = False  # корпоративный прокси ломает api.tracker.yandex.net


def request(method, url, params=None, body=None):
    last = None
    auth_retried = False
    for attempt in range(6):
        token, org = get_auth()
        headers = {'Authorization': f'OAuth {token}'}
        if org:
            headers['X-Cloud-Org-ID'] = org
        try:
            response = _session.request(method, url, params=params, json=body,
                                        headers=headers, timeout=TIMEOUT)
        except requests.RequestException as error:
            last = error
            time.sleep(1 + attempt * 2)
            continue

        if response.status_code == 404:
            raise NotFound(url)
        if response.status_code == 401:
            if auth_retried:
                raise AuthError(
                    'Yandex Tracker отклонил токен (401).\n'
                    'Переавторизуйтесь в приложении: меню → Settings → Reset.'
                )
            auth_retried = True
            invalidate()
            continue
        if response.status_code == 429 or response.status_code >= 500:
            last = response
            time.sleep(2 + attempt * 3)
            continue
        if response.status_code >= 400:
            raise RuntimeError(f'Tracker API {response.status_code}: {response.text[:200]}')
        return response.json()

    raise RuntimeError(f'Yandex Tracker недоступен: {last}')


def search(query, page, per_page=1000):
    return request('POST', f'{V3}/issues/_search',
                   params={'perPage': per_page, 'page': page},
                   body={'query': query})
