"""Оформление: цвета строк и календаря под текущую тему системы.

Раньше константы вычислялись при импорте окна статистики, и остальные окна
импортировали их оттуда. Теперь это отдельный слой, от которого зависят все.
"""

from __future__ import annotations

import darkdetect

LIGHT = {
    'stripe': '#bfbfbf',
    'stripe_foreground': 'black',
    'error': '#e57373',
    'calendar_foreground': 'black',
    'calendar_selectforeground': 'red',
    'calendar_background': 'gray',
    'calendar_headersforeground': 'black',
    'calendar_normalforeground': 'black',
}

DARK = {
    'stripe': '#353535',
    'stripe_foreground': 'white',
    'error': '#e53935',
    'calendar_foreground': 'white',
    'calendar_selectforeground': 'red',
    'calendar_background': 'gray',
    'calendar_headersforeground': 'white',
    'calendar_normalforeground': 'white',
}


def palette():
    return DARK if darkdetect.isDark() else LIGHT


_palette = palette()

color = _palette['stripe']
color_foreground = _palette['stripe_foreground']
color_error = _palette['error']
color_cal_foreground = _palette['calendar_foreground']
color_cal_selectforeground = _palette['calendar_selectforeground']
color_cal_background = _palette['calendar_background']
color_cal_headersforeground = _palette['calendar_headersforeground']
color_cal_normalforeground = _palette['calendar_normalforeground']


def style_stripes(tree):
    """Раскраска чётных строк с читаемым текстом в любой теме."""
    tree.tag_configure('gray', background=color, foreground=color_foreground)
    tree.tag_configure('error', background=color_error, foreground='black')
