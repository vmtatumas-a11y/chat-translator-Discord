"""«текст #456» в поле ввода заменяется переводом. Отправляешь сообщение ты сам."""
import ctypes
import re
import threading
from ctypes import wintypes

from PyQt6 import QtCore, QtWidgets

MARK = re.compile(r"\s*[#№]\s?456\s*$")


class KeyInput(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class Union(ctypes.Union):
    _fields_ = [("ki", KeyInput), ("pad", ctypes.c_byte * 32)]


class Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", Union)]


class Composer(QtCore.QObject):
    done = QtCore.pyqtSignal(object, object, object)  # окно, перевод, старый буфер
    failed = QtCore.pyqtSignal(str)

    def __init__(self, active, translate, status):
        super().__init__()
        self.active, self.translate, self.status = active, translate, status
        self.user = ctypes.windll.user32
        self.busy = False
        self.done.connect(self.type_over)
        self.failed.connect(lambda m: status.__setitem__("ошибка", m))

    def keys(self, *codes):
        for vk in codes:
            self.user.keybd_event(vk, self.user.MapVirtualKeyW(vk, 0), 0, 0)
        for vk in reversed(codes):
            self.user.keybd_event(vk, self.user.MapVirtualKeyW(vk, 0), 2, 0)

    def type_text(self, text):
        """Печатает как клавиатура. Перенос строки — Shift+Enter, чтобы не отправить."""
        for i, line in enumerate(text.replace("\r", "").split("\n")):
            if i:
                self.keys(0x10, 0x0D)
            data = line.encode("utf-16-le")
            for k in range(0, len(data), 2):
                unit = int.from_bytes(data[k:k + 2], "little")
                pair = (Input * 2)(Input(1, Union(ki=KeyInput(0, unit, 4, 0, 0))),
                                   Input(1, Union(ki=KeyInput(0, unit, 6, 0, 0))))
                self.user.SendInput(2, pair, ctypes.sizeof(Input))

    def start(self):
        if self.busy or not self.active():
            return
        if any(self.user.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x36)):
            QtCore.QTimer.singleShot(50, self.start)
            return
        self.busy = True
        board = QtWidgets.QApplication.clipboard()
        old = board.text()
        board.clear()
        window = self.user.GetForegroundWindow()
        self.keys(0x11, 0x41)  # Ctrl+A
        QtCore.QTimer.singleShot(80, lambda: (self.keys(0x11, 0x43), self.read(window, old, 0)))

    def read(self, window, old, tries):
        text = QtWidgets.QApplication.clipboard().text()
        if not text and tries < 15:
            return QtCore.QTimer.singleShot(100, lambda: self.read(window, old, tries + 1))
        body = MARK.sub("", text).strip()
        if not MARK.search(text) or not body:
            return self.cancel(old, "#456: не удалось прочитать поле ввода")

        def work():
            try:
                self.done.emit(window, self.translate(body), old)
            except Exception as e:
                self.done.emit(window, None, old)
                self.failed.emit("#456: " + str(e)[:120])
        threading.Thread(target=work, daemon=True).start()

    def type_over(self, window, result, old):
        if result and self.user.GetForegroundWindow() == window:
            self.keys(0x11, 0x41)
            self.type_text(result)
            self.finish(old)
        else:
            self.cancel(old, None)

    def cancel(self, old, message):
        self.keys(0x27)  # снять выделение
        if message:
            self.failed.emit(message)
        self.finish(old)

    def finish(self, old):
        QtWidgets.QApplication.clipboard().setText(old)
        self.busy = False
