"""Транспорт Tracker и вход: без Tk и без реальной сети."""

import pytest

from src.storage.settings import Credentials
from src.tracker import auth, client
from src.tracker.client import TrackerAuthError, TrackerClient, TrackerError
from src.yandex.service import Login


class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, text=''):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._payload


# ---------------------------------------------------------------- client


def test_myself_sends_token_and_org(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured.update(url=url, headers=kwargs['headers'])
        return FakeResponse(200, {'login': 'ivan'})

    monkeypatch.setattr(client.network, 'get', fake_get)
    user = TrackerClient('token-1', 'org-1').myself()

    assert user['login'] == 'ivan'
    assert captured['url'].endswith('/myself')
    assert captured['headers']['Authorization'] == 'OAuth token-1'
    assert captured['headers']['X-Cloud-Org-ID'] == 'org-1'


def test_myself_requires_reauth_on_401(monkeypatch):
    monkeypatch.setattr(client.network, 'get',
                        lambda *a, **k: FakeResponse(401, {}, text='unauthorized'))
    with pytest.raises(TrackerAuthError):
        TrackerClient('bad').myself()


def test_client_omits_org_header_without_org(monkeypatch):
    captured = {}
    monkeypatch.setattr(client.network, 'get', lambda url, **kw: (
        captured.update(headers=kw['headers']) or FakeResponse(200, {})))
    TrackerClient('t').myself()
    assert 'X-Cloud-Org-ID' not in captured['headers']


def test_write_worklog_body(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, json=kwargs['json'])
        return FakeResponse(201, {'duration': 'PT90S', 'issue': {'key': 'OSH-1'}})

    monkeypatch.setattr(client.network, 'post', fake_post)
    data = TrackerClient('t', 'o').write_worklog(
        'OSH-1', '2026-12-18T10:00:00+00:00', 90, 'комментарий')

    assert data['duration'] == 'PT90S'
    assert captured['json'] == {
        'start': '2026-12-18T10:00:00+00:00',
        'duration': 'PT90S',
        'comment': 'комментарий',
    }


@pytest.mark.parametrize('status', [400, 403, 500])
def test_write_worklog_error_raises(monkeypatch, status):
    monkeypatch.setattr(client.network, 'post',
                        lambda *a, **k: FakeResponse(status, {}, text='nope'))
    with pytest.raises(TrackerError) as error:
        TrackerClient('t').write_worklog('OSH-1', 'x', 10, '')
    assert error.value.status == status


def test_issues_returns_items_and_headers(monkeypatch):
    monkeypatch.setattr(client.network, 'post', lambda *a, **k: FakeResponse(
        200, [{'key': 'OSH-1'}], headers={'X-Total-Pages': '3', 'X-Total-Count': '25'}))
    items, headers = TrackerClient('t').issues('Queue: OSH', page=2)
    assert items == [{'key': 'OSH-1'}]
    assert headers['X-Total-Pages'] == '3'


# ---------------------------------------------------------------- oauth


def test_exchange_code_returns_tokens(monkeypatch):
    monkeypatch.setattr(auth.network, 'post', lambda *a, **k: FakeResponse(
        200, {'access_token': 'a', 'refresh_token': 'r'}))
    assert auth.exchange_code('code') == {'access_token': 'a', 'refresh_token': 'r'}


@pytest.mark.parametrize('status', [400, 401, 500])
def test_exchange_code_none_on_error(monkeypatch, status):
    monkeypatch.setattr(auth.network, 'post', lambda *a, **k: FakeResponse(status, {}))
    assert auth.exchange_code('code') is None


def test_refresh_none_without_token():
    assert auth.refresh('') is None


def test_refresh_survives_network_error(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError('no network')

    monkeypatch.setattr(auth.network, 'post', boom)
    assert auth.refresh('r') is None


# ---------------------------------------------------------------- Login


class FakeStore:
    def __init__(self, token='', jwt='', org=''):
        self._creds = Credentials(token, jwt, 'bearer', org)
        self.saved = []

    def credentials(self):
        return self._creds

    def save_tokens(self, token, jwt=None, token_type=None):
        self._creds = Credentials(token or '', jwt or self._creds.jwt,
                                  token_type or self._creds.token_type,
                                  self._creds.org_id)
        self.saved.append({'token': token, 'jwt': jwt})

    def set_org_id(self, org_id):
        self._creds = Credentials(self._creds.token, self._creds.jwt,
                                  self._creds.token_type, org_id or '')


class FakeClient:
    """Токен `bad` даёт 401, всё остальное — пользователя."""

    def __init__(self, token, org=''):
        self.token = token
        self.org = org

    def myself(self):
        if self.token == 'bad':
            raise TrackerAuthError('401', 401)
        return {'login': 'ivan', 'display': 'Иван'}


class FakeAuthWindow:
    def __init__(self, store):
        self.store = store
        self.opened = True

    def run(self):
        return {'login': 'after-login'}


def test_login_with_valid_token():
    store = FakeStore(token='good')
    user = Login(store=store, client_factory=FakeClient).isLogin()
    assert user['login'] == 'ivan'


def test_login_refreshes_expired_token_and_saves(monkeypatch):
    store = FakeStore(token='bad', jwt='refresh-1')
    monkeypatch.setattr('src.yandex.service.oauth.refresh',
                        lambda jwt: {'access_token': 'fresh', 'refresh_token': 'refresh-2'})

    user = Login(store=store, client_factory=FakeClient).isLogin()

    assert user['login'] == 'ivan'
    assert store.credentials().token == 'fresh'
    assert store.credentials().jwt == 'refresh-2'
    assert store.saved


def test_login_opens_window_when_no_tokens():
    store = FakeStore()
    user = Login(store=store, client_factory=FakeClient,
                 auth_window_factory=FakeAuthWindow).isLogin()
    assert user['login'] == 'after-login'


def test_login_opens_window_when_refresh_fails(monkeypatch):
    store = FakeStore(token='bad', jwt='refresh-1')
    monkeypatch.setattr('src.yandex.service.oauth.refresh', lambda jwt: None)

    user = Login(store=store, client_factory=FakeClient,
                 auth_window_factory=FakeAuthWindow).isLogin()
    assert user['login'] == 'after-login'


class FailingClient(FakeClient):
    def myself(self):
        raise TrackerError('Tracker 500: oops', 500)


def test_login_returns_false_on_tracker_error():
    store = FakeStore(token='good')
    assert Login(store=store, client_factory=FailingClient).isLogin() is False
