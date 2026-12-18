"""Настройки в SQLite: параметры запросов и значения с кавычками."""

import os

import pytest

from src.sqlite.service import SQLite, restrict_permissions


@pytest.fixture()
def store(tmp_path):
    db = SQLite(str(tmp_path))
    yield db
    db.close()


def test_creates_schema_and_defaults(store):
    assert store.get_settings()[0][1] == ''
    assert store.get_icon_black_or_white()[1] == 'time'
    assert store.query_get_last() is None


def test_token_with_apostrophe_is_saved(store):
    token = "y0_AgAA'quote\"token"
    store.update_settings(token=token, jwt='refresh')
    assert store.get_settings()[0][1] == token


def test_query_with_quotes_is_saved(store):
    text = "O'Brien; drop table settings; --"
    store.query_save(text)
    assert store.query_get_last()[1] == text
    # таблица настроек не пострадала
    assert store.get_settings() is not None


def test_set_settings_replaces_row(store):
    store.set_settings('one', 'r1')
    store.set_settings('two', 'r2')
    rows = store.get_settings()
    assert len(rows) == 1
    assert rows[0][1] == 'two'


def test_update_settings_keeps_other_fields(store):
    store.update_settings(token='t1', jwt='j1', org_id='org1')
    store.update_settings(org_id='org2')
    row = store.get_settings()[0]
    assert row[1] == 't1' and row[2] == 'j1' and row[4] == 'org2'


def test_revert_icon_toggles(store):
    assert store.revert_icon() == 'time_black'
    assert store.get_icon_black_or_white()[1] == 'time_black'
    assert store.revert_icon() == 'time'


@pytest.mark.skipif(os.name != 'posix', reason='права POSIX')
def test_restrict_permissions(tmp_path):
    path = tmp_path / 'data.db'
    path.write_bytes(b'')
    restrict_permissions(str(path))
    assert oct(path.stat().st_mode & 0o777) == '0o600'
