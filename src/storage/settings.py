"""Настройки приложения с именованными полями.

Раньше весь код читал строку целиком и брал `settings[0][4]`, поэтому
добавление колонки ломало вызовы. Теперь — `Credentials` и явные методы.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Credentials:
    token: str = ''
    jwt: str = ''
    token_type: str = 'bearer'
    org_id: str = ''

    @property
    def has_login(self):
        return bool(self.token or self.jwt)


class SettingsStore:
    """Доступ к таблице `settings` через готовое соединение."""

    def __init__(self, connection_factory):
        self._connection = connection_factory

    def credentials(self):
        try:
            row = self._connection().execute(
                'select token, jwt, token_type, org_id from settings where id = 1'
            ).fetchone()
        except Exception:  # noqa: BLE001 - база может быть ещё не готова
            return Credentials()
        if row is None:
            return Credentials()
        token, jwt, token_type, org_id = row
        return Credentials(token or '', jwt or '', token_type or 'bearer', org_id or '')

    def save_tokens(self, token, jwt=None, token_type=None):
        current = self.credentials()
        con = self._connection()
        con.execute(
            'update settings set token = ?, jwt = ?, token_type = ? where id = 1',
            (token or '', jwt if jwt is not None else current.jwt,
             token_type or current.token_type),
        )
        con.commit()

    def set_org_id(self, org_id):
        con = self._connection()
        con.execute('update settings set org_id = ? where id = 1', (org_id or None,))
        con.commit()
