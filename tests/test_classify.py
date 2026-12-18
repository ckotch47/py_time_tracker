"""Правила классификации часов и разбор длительностей Tracker."""

import datetime as dt

import pytest

from src.report.rules import classify, iso_hours
from src.report.sync import quarters


@pytest.mark.parametrize('issue_type,author,expected', [
    ('Задача', 'Иван', ('dev', 'разработчик')),
    ('Тестирование', 'Иван', ('qa', 'тип «Тестирование»')),
    ('Задача', 'Анна', ('qa', 'список QA')),
    ('Встречи и звонки', 'Анна', ('other', 'тип-исключение')),
    ('Epic', 'Иван', ('other', 'тип-исключение')),
])
def test_classify(issue_type, author, expected):
    qa_names = {'Анна'}
    assert classify(issue_type, author, qa_names) == expected


@pytest.mark.parametrize('raw,expected', [
    ('PT0S', 0.0),
    ('PT30M', 0.5),
    ('PT1H30M', 1.5),
    ('P1D', 24.0),
    ('P2W', 336.0),
    ('P1DT2H', 26.0),
    ('', 0.0),
    ('мусор', 0.0),
])
def test_iso_hours(raw, expected):
    assert iso_hours(raw) == expected


def test_quarters_split_by_quarter():
    ranges = list(quarters(dt.date(2023, 1, 1), dt.date(2023, 12, 31)))
    assert len(ranges) == 4
    assert ranges[0] == (dt.date(2023, 1, 1), dt.date(2023, 3, 31))
    assert ranges[-1] == (dt.date(2023, 10, 1), dt.date(2023, 12, 31))


def test_quarters_clip_partial_edges():
    ranges = list(quarters(dt.date(2023, 2, 10), dt.date(2023, 4, 5)))
    assert ranges == [
        (dt.date(2023, 2, 10), dt.date(2023, 3, 31)),
        (dt.date(2023, 4, 1), dt.date(2023, 4, 5)),
    ]
