"""Окно входа в Yandex: QR-код и поле для кода.

Вынесено из `yandex/service.py`, который раньше совмещал транспорт, токены и
интерфейс. Окно модальное через `wait_window()` — без вложенного `mainloop()`,
который мог «зависнуть» вместе с приложением.
"""

from __future__ import annotations

import logging
import tkinter
from tkinter import messagebox

import qrcode
from PIL import Image, ImageTk

from src.sqlite.service import get_path
from src.tracker.auth import exchange_code
from src.tracker.client import TrackerClient, TrackerError
from src.yandex.yandex import yandex

log = logging.getLogger(__name__)

QR_PATH = f'{get_path()}/qr_code.png'


class AuthWindow:
    """Возвращает пользователя Tracker или None, если вход отменён."""

    def __init__(self, store, parent=None):
        self.store = store
        self.parent = parent
        self.window = None
        self.code = None
        self.result = None
        self._photo = None

    def run(self):
        self._build()
        self.window.wait_window()
        return self.result

    # ---------------------------------------------------------------- окно

    def _build(self):
        self.window = tkinter.Toplevel(self.parent) if self.parent else tkinter.Toplevel()
        self.window.title('Yandex auth')

        tkinter.Label(self.window, text='scan qr or past link into browser').pack(pady=5)

        image = self._qr_image()
        if image is not None:
            canvas = tkinter.Canvas(self.window, height=image.height, width=image.width)
            self._photo = ImageTk.PhotoImage(image)
            canvas.create_image(0, 0, anchor='nw', image=self._photo)
            canvas.pack(pady=5)

        link = tkinter.Entry(self.window, width=65)
        link.insert(0, yandex.url)
        link.pack(pady=5)

        tkinter.Label(self.window, text='CODE').pack()

        frame = tkinter.Frame(self.window)
        frame.pack(side='bottom', fill='none')

        self.code = tkinter.Entry(frame, width=60)
        self.code.pack(side='left')
        self.code.bind('<Return>', lambda _event: self.submit())

        tkinter.Button(frame, text='Ok', command=self.submit).pack(side='right')
        tkinter.Button(frame, text='Cancel', command=self.cancel).pack(side='right', padx=6)

        self.window.protocol('WM_DELETE_WINDOW', self.cancel)

    @staticmethod
    def _qr_image():
        try:
            qrcode.make(yandex.url).save(QR_PATH)
            return Image.open(QR_PATH)
        except Exception:  # noqa: BLE001 - без QR можно ввести код вручную
            log.warning('Не удалось подготовить QR-код', exc_info=True)
            return None

    # ---------------------------------------------------------------- действия

    def submit(self):
        code = (self.code.get() or '').strip()
        if not code:
            messagebox.showwarning('Yandex auth', 'Введите код из браузера', parent=self.window)
            return

        tokens = exchange_code(code)
        if not tokens:
            messagebox.showerror('Yandex auth',
                                 'Не удалось получить токен. Проверьте код и сеть.',
                                 parent=self.window)
            return

        refresh = tokens.get('refresh_token') or ''
        self.store.update_settings(token=tokens['access_token'], jwt=refresh)

        try:
            org_id = self.store.get_settings()[0][4] or ''
            user = TrackerClient(tokens['access_token'], org_id).myself()
        except TrackerError as error:
            messagebox.showerror('Yandex auth', str(error), parent=self.window)
            return

        self.result = user
        self.window.destroy()

    def cancel(self):
        self.result = None
        self.window.destroy()
