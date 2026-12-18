"""Ошибки уровня данных отчёта."""


class AuthError(RuntimeError):
    """Нет токена или Tracker его отклонил."""


class NotFound(Exception):
    """Tracker вернул 404 — например, задача удалена."""
