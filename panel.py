"""Панель управления в стиле Discord."""
import json, os
from PyQt6 import QtCore, QtGui, QtWidgets
from i18n import NAMES, STRINGS
Qt = QtCore.Qt
VERSION = "35"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ.get("APPDATA", "."), "ChatTranslator")
os.makedirs(DATA, exist_ok=True)
FILE = os.path.join(DATA, "settings.json")
CONFIG = {"toggle": [0x77, "F8"], "quit": [0x78, "F9"], "lang": "en", "source": "en", "target": "ru", "offline": True, "compose": "en"}
try:
    with open(FILE, encoding="utf-8") as f:
        CONFIG.update(json.load(f))
except (OSError, ValueError):
    pass

def tr(key):
    return STRINGS.get(CONFIG["lang"], STRINGS["en"])[key]


def save():
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(CONFIG, f)


if CONFIG.get("privacy", 0) < 1:
    CONFIG.update(offline=True, privacy=1)
    save()


STYLE = """
QComboBox { background:#1e1f22; color:#dbdee1; border:none; border-radius:8px; padding:6px 10px; min-width:100px; }
QComboBox QAbstractItemView { background:#2b2d31; color:#dbdee1; selection-background-color:#5865f2; }
#card { background:#313338; border:1px solid #1e1f22; border-radius:14px; }
QLabel { color:#dbdee1; font:14px 'Noto Sans','Segoe UI'; }
#title { color:#f2f3f5; font-size:16px; font-weight:700; }
QPushButton { background:#4e5058; color:white; border:none; border-radius:8px;
              padding:8px 14px; font:600 13px 'Noto Sans','Segoe UI'; }
QPushButton:hover { background:#6d6f78; }
#blue { background:#5865f2; } #blue:hover { background:#4752c4; }
#red { background:#da373c; } #red:hover { background:#a12828; }
"""


class Switch(QtWidgets.QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pos_ = 1.0
        self.anim = QtCore.QVariantAnimation(self, duration=220)
        self.anim.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self.anim.valueChanged.connect(lambda v: (setattr(self, "pos_", v), self.update()))
        self.setChecked(True)
        self.toggled.connect(self.slide)

    def slide(self, on):
        self.anim.stop()
        self.anim.setStartValue(float(self.pos_))
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        off, on, t = (128, 132, 142), (35, 165, 90), self.pos_
        p.setBrush(QtGui.QColor(*(int(a + (b - a) * t) for a, b in zip(off, on))))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setBrush(QtGui.QColor("white"))
        p.drawEllipse(QtCore.QRectF(3 + 20 * t, 3, 18, 18))


class Panel(QtWidgets.QWidget):
    def __init__(self, overlay, status):
        F = Qt.WindowType
        super().__init__(None, F.FramelessWindowHint | F.Tool | F.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.overlay, self.waiting, self.shown = overlay, None, False
        outer = QtWidgets.QVBoxLayout(self)
        card = QtWidgets.QFrame(objectName="card")
        outer.addWidget(card)
        self.setStyleSheet(STYLE)
        box = QtWidgets.QVBoxLayout(card)
        box.setContentsMargins(18, 16, 18, 18)
        box.setSpacing(14)

        def row(*items):
            line = QtWidgets.QHBoxLayout()
            for item in items:
                line.addStretch() if item is None else line.addWidget(item)
            box.addLayout(line)

        texts = []  # (виджет, функция текста): обновляются при смене языка

        def label(make, widget=None):
            widget = widget or QtWidgets.QLabel()
            texts.append((widget, make))
            return widget

        def choice(key, codes, changed):
            combo = QtWidgets.QComboBox()
            for code in codes:
                combo.addItem(NAMES[code], code)
            combo.setCurrentIndex(max(combo.findData(CONFIG[key]), 0))
            combo.currentIndexChanged.connect(lambda _: (CONFIG.__setitem__(key, combo.currentData()),
                                                         save(), changed()))
            return combo

        logo = QtWidgets.QLabel()
        logo.setPixmap(QtGui.QIcon(os.path.join(HERE, "icon.png")).pixmap(36, 36))
        mini = QtWidgets.QPushButton("—")
        mini.clicked.connect(self.close_smooth)
        title = label(lambda: f"{tr('title')}\n{tr('ver')} {VERSION}")
        title.setObjectName("title")
        row(logo, title, None, mini)
        self.switch = Switch()
        self.switch.toggled.connect(overlay.set_enabled)
        row(label(lambda: tr("on")), None, self.switch)
        share = Switch()
        share.setChecked(False)
        share.toggled.connect(overlay.set_visible_capture)
        row(label(lambda: tr("share")), None, share)

        def relabel():
            self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if CONFIG["lang"] == "ar"
                                    else Qt.LayoutDirection.LeftToRight)
            for widget, make in texts:
                widget.setText(make())
            refresh()
            self.adjustSize()

        row(label(lambda: tr("ui")), None, choice("lang", list(NAMES), relabel))
        for key, name in (("source", "from"), ("target", "to")):
            row(label(lambda n=name: tr(n)), None,
                choice(key, list(NAMES), lambda: overlay.set_target(None)))
        private = Switch()
        private.setChecked(bool(CONFIG["offline"]))
        private.toggled.connect(lambda on: (CONFIG.__setitem__("offline", on), save(),
                                            overlay.set_target(None)))
        row(label(lambda: tr("off")), None, private)
        row(label(lambda: tr("compose")), None, choice("compose", list(NAMES), lambda: None))
        self.buttons = {}
        for key, name in (("toggle", "k1"), ("quit", "k2")):
            b = QtWidgets.QPushButton(CONFIG[key][1])
            b.clicked.connect(lambda _, k=key: self.wait_key(k))
            self.buttons[key] = b
            row(label(lambda n=name: tr(n)), None, b)
        hide = label(lambda: tr("hide"), QtWidgets.QPushButton(objectName="blue"))
        hide.clicked.connect(self.close_smooth)
        leave = label(lambda: tr("exit"), QtWidgets.QPushButton(objectName="red"))
        leave.clicked.connect(QtWidgets.QApplication.quit)
        row(hide, leave)
        info = QtWidgets.QLabel()
        info.setWordWrap(True)
        box.addWidget(info)

        def refresh():
            v = status
            found = tr("yes") if v["окно"] == "найдено" else tr("no")
            info.setText(f"{tr('win')}: {found}\n{tr('lines')}: {v['строк']}\n"
                         f"{tr('todo')}: {v['блоков']}, {tr('done')}: {v['переведено']}\n"
                         f"{tr('screen')}: {v['показано']}\n{tr('service')}: {v['сервис']}\n"
                         f"⏱ {v['мс_экран']} ms · {tr('ocr')} {v['мс_ocr']} ms · "
                         f"{tr('tr')} {v['мс_пер']} ms\n{v['ошибка']}")
        timer = QtCore.QTimer(self)
        timer.timeout.connect(refresh)
        timer.start(500)
        relabel()
        self.setFixedWidth(340)
        self.adjustSize()

        self.fade = QtCore.QPropertyAnimation(self, b"windowOpacity")
        self.move_ = QtCore.QPropertyAnimation(self, b"pos")
        self.group = QtCore.QParallelAnimationGroup(self)
        for a in (self.fade, self.move_):
            a.setDuration(380)
            self.group.addAnimation(a)
        self.group.finished.connect(lambda: None if self.shown else self.hide())

    def animate(self, show):
        area = QtWidgets.QApplication.primaryScreen().availableGeometry()
        end = QtCore.QPoint(area.right() - self.width() - 8, area.bottom() - self.height() - 8)
        low = end + QtCore.QPoint(0, 70)
        self.group.stop()
        if show and not self.isVisible():
            self.setWindowOpacity(0)
            self.move(low)
            self.show()
        self.shown = show
        curve = QtCore.QEasingCurve.Type.OutQuint if show else QtCore.QEasingCurve.Type.InOutCubic
        for a, start, stop in ((self.fade, self.windowOpacity(), 1.0 if show else 0.0),
                               (self.move_, self.pos(), end if show else low)):
            a.setEasingCurve(curve)
            a.setStartValue(start)
            a.setEndValue(stop)
        self.group.start()

    def open_smooth(self):
        self.animate(True)
        self.activateWindow()

    def close_smooth(self):
        self.animate(False)

    def toggle(self):
        self.close_smooth() if self.shown else self.open_smooth()

    def wait_key(self, key):
        self.waiting = key
        self.buttons[key].setText(tr("press"))
        self.activateWindow()
        self.setFocus()
        self.grabKeyboard()

    def keyPressEvent(self, e):
        key = self.waiting
        if not key:
            return
        other = "quit" if key == "toggle" else "toggle"
        vk = e.nativeVirtualKey()
        if e.key() != Qt.Key.Key_Escape and vk != CONFIG[other][0]:
            name = QtGui.QKeySequence(e.key()).toString() or f"код {vk}"
            CONFIG[key] = [vk, name]
            save()
        self.buttons[key].setText(CONFIG[key][1])
        self.releaseKeyboard()
        # пауза, чтобы только что назначенная клавиша не сработала сразу
        QtCore.QTimer.singleShot(400, lambda: setattr(self, "waiting", None))
