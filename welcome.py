"""Окно с объяснением при запуске."""
import ctypes

from PyQt6 import QtCore, QtWidgets

from panel import CONFIG, STYLE, save

TEXT = {
    "ru": ("Как это работает",
           "• Программа читает открытый чат с экрана и рисует перевод поверх него.\n\n"
           "• {toggle} — включить или выключить перевод, {quit} — выйти.\n\n"
           "• Напиши в поле ввода «привет #456»: текст заменится переводом. Отправляешь ты сам.\n\n"
           "• Значок возле часов открывает панель с настройками.",
           "🔒 Советуем режим «Без интернета (приватно)»: переписка не покидает компьютер.\n"
           "Если его выключить, текст чатов будет уходить в Google и MyMemory.",
           "Не показывать снова", "Понятно"),
    "en": ("How it works",
           "• The app reads the open chat from the screen and draws the translation over it.\n\n"
           "• {toggle} turns translation on or off, {quit} exits.\n\n"
           "• Type “hello #456” in the message box to replace it with a translation. You send it yourself.\n\n"
           "• The icon near the clock opens the settings panel.",
           "🔒 Keep “Offline (private)” on: your chats never leave this computer.\n"
           "If you turn it off, chat text is sent to Google and MyMemory.",
           "Don’t show again", "Got it"),
}


class Welcome(QtWidgets.QWidget):
    def __init__(self):
        F = QtCore.Qt.WindowType
        super().__init__(None, F.FramelessWindowHint | F.Tool | F.WindowStaysOnTopHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        outer = QtWidgets.QVBoxLayout(self)
        card = QtWidgets.QFrame(objectName="card")
        outer.addWidget(card)
        box = QtWidgets.QVBoxLayout(card)
        box.setContentsMargins(22, 20, 22, 20)
        box.setSpacing(14)
        top = QtWidgets.QHBoxLayout()
        self.title = QtWidgets.QLabel(objectName="title")
        top.addWidget(self.title)
        top.addStretch()
        for code, name in (("ru", "Русский"), ("en", "English")):
            b = QtWidgets.QPushButton(name)
            b.clicked.connect(lambda _, c=code: self.fill(c))
            top.addWidget(b)
        box.addLayout(top)
        self.body, self.warning = QtWidgets.QLabel(), QtWidgets.QLabel()
        for label in (self.body, self.warning):
            label.setWordWrap(True)
            box.addWidget(label)
        self.warning.setStyleSheet("font-weight:700; border:2px solid #23a55a; border-radius:10px; padding:10px;")
        self.never = QtWidgets.QCheckBox()
        self.never.setStyleSheet("color:#80848e;")
        box.addWidget(self.never)
        self.ok = QtWidgets.QPushButton(objectName="blue")
        self.ok.clicked.connect(self.finish)
        box.addWidget(self.ok)
        self.setFixedWidth(460)
        self.fill("ru" if CONFIG["lang"] in ("ru", "kk") else "en")

    def fill(self, code):
        title, body, warning, never, ok = TEXT[code]
        self.title.setText(title)
        self.body.setText(body.format(toggle=CONFIG["toggle"][1], quit=CONFIG["quit"][1]))
        self.warning.setText(warning)
        self.never.setText(never)
        self.ok.setText(ok)
        self.adjustSize()

    def finish(self):
        CONFIG["no_welcome"] = self.never.isChecked()
        save()
        self.close()

    def open(self):
        if CONFIG.get("no_welcome"):
            return
        area = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move(area.center() - self.rect().center())
        self.show()
        ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)
