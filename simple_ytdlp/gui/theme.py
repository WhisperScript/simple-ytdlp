"""Colours, the style sheet, the icon and a few small widgets shared by the window and its dialogs."""
from __future__ import annotations

import atexit
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QBrush, QColor, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import QAbstractButton, QApplication, QSizePolicy

from ..i18n import tr

# One look on every system: the widgets take these colours through the palette and the style sheet, the queue
# cards are painted with them directly.
COLORS = {
    "light": {"bg": "#f6f6f8", "surface": "#ffffff", "border": "#dedee3", "text": "#1b1b1f", "muted": "#6a6a73",
              "accent": "#2563eb", "on_accent": "#ffffff", "accent_soft": "#e4ecfd", "ok": "#15803d",
              "bad": "#c62828", "warn": "#a16207", "thumb": "#e6e6ea", "track": "#d3d3d9", "hover": "#eeeef1",
              "down": "#e2e2e7", "toast_bg": "#27272a", "toast_fg": "#ffffff", "disabled": "#a9a9b2"},
    "dark":  {"bg": "#18181b", "surface": "#222226", "border": "#35353c", "text": "#ececf0", "muted": "#a1a1aa",
              "accent": "#60a5fa", "on_accent": "#0b1220", "accent_soft": "#1e2c44", "ok": "#4ade80",
              "bad": "#f87171", "warn": "#fbbf24", "thumb": "#2d2d33", "track": "#45454d", "hover": "#2c2c31",
              "down": "#1d1d20", "toast_bg": "#ececf0", "toast_fg": "#18181b", "disabled": "#5e5e68"},
}
STATUS_COLOR = {"fetching": "muted", "queued": "muted", "downloading": "accent", "paused": "warn", "done": "ok",
                "skipped": "ok", "failed": "bad", "cancelled": "muted"}


def system_theme() -> str:
    """'dark' or 'light', as the operating system is set."""
    try:
        return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    except AttributeError:                     # Qt older than 6.5
        return "light"


def palette(theme: str) -> QPalette:
    c = COLORS[theme]
    p = QPalette()
    roles = {QPalette.Window: "bg", QPalette.WindowText: "text", QPalette.Base: "surface",
             QPalette.AlternateBase: "bg", QPalette.Text: "text", QPalette.Button: "surface",
             QPalette.ButtonText: "text", QPalette.ToolTipBase: "surface", QPalette.ToolTipText: "text",
             QPalette.Highlight: "accent", QPalette.HighlightedText: "on_accent", QPalette.PlaceholderText: "muted",
             QPalette.Link: "accent", QPalette.Mid: "border", QPalette.Dark: "border", QPalette.Light: "surface",
             QPalette.Midlight: "hover", QPalette.Shadow: "border"}
    for role, key in roles.items():
        p.setColor(role, QColor(c[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    return p


def style_sheet(theme: str) -> str:
    c = COLORS[theme]
    return """
QToolTip { background: %(surface)s; color: %(text)s; border: 1px solid %(border)s; padding: 5px 8px; }
QPushButton { background: %(surface)s; color: %(text)s; border: 1px solid %(border)s; border-radius: 6px;
              padding: 5px 14px; min-height: 20px; }
QPushButton:hover { background: %(hover)s; }
QPushButton:pressed { background: %(down)s; }
QPushButton:disabled { color: %(disabled)s; }
QPushButton:focus { border-color: %(accent)s; }
QPushButton[accent="true"] { background: %(accent)s; color: %(on_accent)s; border-color: %(accent)s; font-weight: 600; }
QPushButton[accent="true"]:hover { background: %(accent)s; border-color: %(text)s; }
QPushButton[accent="true"]:disabled { background: %(track)s; border-color: %(track)s; color: %(surface)s; }
QPushButton:checked { background: %(accent_soft)s; border-color: %(accent)s; color: %(accent)s; font-weight: 600; }
QPushButton[segment="true"] { border-radius: 0; border-left-width: 0; border-right-width: 0; padding: 5px 17px; }
QPushButton[segment="first"] { border-top-right-radius: 0; border-bottom-right-radius: 0; border-right-width: 0;
                               padding: 5px 17px 5px 16px; }
QPushButton[segment="last"] { border-top-left-radius: 0; border-bottom-left-radius: 0; border-left-width: 0;
                              padding: 5px 16px 5px 17px; }
QPushButton[divider="true"] { border-left-width: 1px; padding-left: 16px; }
QPushButton[segment="true"]:checked, QPushButton[segment="first"]:checked, QPushButton[segment="last"]:checked {
              border-width: 1px; padding: 5px 16px; }
QPushButton[quiet="true"] { border-color: transparent; background: transparent; padding: 4px 8px; }
QPushButton[quiet="true"]:hover { background: %(hover)s; }
QPushButton::menu-indicator { width: 0; }
QLineEdit, QPlainTextEdit, QTreeWidget, QListWidget { background: %(surface)s; color: %(text)s;
              border: 1px solid %(border)s; border-radius: 6px; selection-background-color: %(accent)s;
              selection-color: %(on_accent)s; }
QLineEdit { padding: 5px 8px; min-height: 20px; }
QCheckBox::indicator, QListWidget::indicator { width: 14px; height: 14px; border: 1px solid %(muted)s;
              border-radius: 4px; background: %(surface)s; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: %(accent)s; border-color: %(accent)s;
              image: url("%(tick)s"); }
QRadioButton::indicator { width: 14px; height: 14px; border: 1px solid %(muted)s; border-radius: 8px;
              background: %(surface)s; }
QRadioButton::indicator:checked { width: 6px; height: 6px; border: 5px solid %(accent)s; background: %(on_accent)s; }
QCheckBox::indicator:disabled, QListWidget::indicator:disabled { border-color: %(border)s; }
QLineEdit:focus, QPlainTextEdit:focus, QTreeWidget:focus, QListWidget:focus { border-color: %(accent)s; }
QLineEdit#link { padding: 8px 10px; }
QLineEdit#compact { padding: 2px 8px; }
QPushButton#compact { padding: 2px 10px; min-height: 18px; }
QComboBox, QSpinBox { background: %(surface)s; color: %(text)s; border: 1px solid %(border)s; border-radius: 6px;
              padding: 5px 8px; min-height: 20px; }
QComboBox:hover { background: %(hover)s; }
QComboBox:focus, QSpinBox:focus { border-color: %(accent)s; }
QComboBox:disabled, QSpinBox:disabled { color: %(disabled)s; }
QComboBox::drop-down { border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }
QComboBox::down-arrow { image: url("%(arrow)s"); width: 10px; height: 6px; }
QComboBox QAbstractItemView { background: %(surface)s; color: %(text)s; border: 1px solid %(border)s;
              selection-background-color: %(accent_soft)s; selection-color: %(text)s; outline: none; padding: 4px; }
QSpinBox::up-button, QSpinBox::down-button { border: none; width: 0; }
QRadioButton, QCheckBox { spacing: 8px; }
QTreeWidget::item, QListWidget::item { padding: 5px 4px; }
QTreeWidget::item:selected, QListWidget::item:selected { background: %(accent_soft)s; color: %(text)s; }
QHeaderView::section { background: %(bg)s; color: %(muted)s; border: none; border-bottom: 1px solid %(border)s;
                       padding: 6px 8px; }
QListWidget#nav { background: transparent; border: none; outline: none; }
QListWidget#nav::item { padding: 8px 12px; border-radius: 6px; }
QListWidget#nav::item:selected { background: %(accent_soft)s; color: %(accent)s; font-weight: 600; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: %(muted)s; padding: 8px 14px; border: none;
               border-bottom: 2px solid transparent; font-weight: 600; }
QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; }
QTabBar::tab:hover { color: %(text)s; }
QFrame#rule { background: %(border)s; max-height: 1px; min-height: 1px; border: none; }
QFrame#notice { background: %(surface)s; border: 1px solid %(border)s; border-radius: 8px; }
QLabel[muted="true"] { color: %(muted)s; }
QLabel#toast { background: %(toast_bg)s; color: %(toast_fg)s; border-radius: 8px; padding: 8px 16px; }
QMenu { background: %(surface)s; color: %(text)s; border: 1px solid %(border)s; padding: 4px; }
QMenu::item { padding: 6px 24px 6px 14px; border-radius: 4px; }
QMenu::item:selected { background: %(accent_soft)s; color: %(text)s; }
QMenu::item:disabled { color: %(disabled)s; }
QMenu::separator { height: 1px; background: %(border)s; margin: 4px 6px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: %(track)s; border-radius: 4px; min-height: 28px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: %(muted)s; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: %(track)s; border-radius: 4px; min-width: 28px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none;
              border: none; height: 0; width: 0; }
QProgressBar { background: %(track)s; border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }
QProgressBar::chunk { background: %(accent)s; border-radius: 2px; }
QListView#queue { background: transparent; border: none; outline: none; }
""" % {**c, "arrow": _arrow_file(theme), "tick": _tick_file(theme)}


_arrows: dict = {}


def _arrow_file(theme: str) -> str:
    """The small 'opens a list' arrow of the combo boxes."""
    return _drawn_file(f"arrow-{theme}", (40, 24), COLORS[theme]["muted"], ((5, 5), (20, 19), (35, 5)))


def _tick_file(theme: str) -> str:
    """The tick of a checked box."""
    return _drawn_file(f"tick-{theme}", (40, 40), COLORS[theme]["on_accent"], ((9, 21), (17, 29), (31, 12)))


def _drawn_file(name: str, size: tuple, colour: str, points: tuple) -> str:
    """A line drawn into an image file - a style sheet takes nothing else."""
    if name not in _arrows:
        if "dir" not in _arrows:
            _arrows["dir"] = tempfile.mkdtemp(prefix="simple-ytdlp-ui-")
            atexit.register(shutil.rmtree, _arrows["dir"], ignore_errors=True)
        pm = QPixmap(*size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(colour), 5.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
        p.end()
        path = Path(_arrows["dir"]) / f"{name}.png"
        pm.save(str(path))
        _arrows[name] = path.as_posix()
    return _arrows[name]


_current = "light"


def follow_system(mode: str) -> None:
    """Tell Qt which colour scheme the program wants ("system": the computer's), so that what the system draws
    itself - the title bar on Windows, native dialogs - matches the window."""
    scheme = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(mode, Qt.ColorScheme.Unknown)
    try:
        QGuiApplication.styleHints().setColorScheme(scheme)
    except AttributeError:                     # Qt older than 6.8
        pass


def current_theme() -> str:
    return _current


def apply_theme(theme: str) -> None:
    global _current
    _current = theme
    app = QApplication.instance()
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")                 # one style on every system - the look below is built on it
    app.setPalette(palette(theme))
    app.setStyleSheet(style_sheet(theme))


def draw_icon(p: QPainter, size: float, mono: QColor | None = None, progress: float | None = None) -> None:
    """The app icon - a rounded square with a download arrow and a tray - on a size x size area. mono: only the
    arrow and tray in that colour, larger (the menu-bar icon on a Mac). progress (0-100): a bar along the bottom
    edge, so the Dock / task bar shows how far the downloads are."""
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 1024.0
    k = 1.0 if mono is None else 1.5           # the glyph is drawn around (512, 502)
    if mono is None:
        grad = QLinearGradient(0, 0, 0, size)
        grad.setColorAt(0, QColor(92, 156, 255))
        grad.setColorAt(1, QColor(104, 72, 238))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(44 * s, 44 * s, 936 * s, 936 * s), 224 * s, 224 * s)
    ink = QColor("#ffffff") if mono is None else mono

    lift = 64 if progress is not None and mono is None else 0      # the glyph moves up to make room for the bar

    def pt(x: float, y: float) -> QPointF:
        return QPointF((512 + (x - 512) * k) * s, (502 - lift + (y - 502) * k) * s)

    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawRoundedRect(QRectF(pt(454, 214), pt(570, 560)), 44 * s * k, 44 * s * k)          # arrow shaft
    p.drawPolygon(QPolygonF([pt(298, 504), pt(726, 504), pt(512, 722)]))                   # arrow head
    p.setPen(QPen(ink, 68 * s * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    tray = QPainterPath(pt(262, 640))
    for x, y in ((262, 790), (762, 790), (762, 640)):
        tray.lineTo(pt(x, y))
    p.drawPath(tray)
    if lift:
        bar = QRectF(150 * s, 818 * s, 724 * s, 112 * s)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 24, 60, 150))
        p.drawRoundedRect(bar, 56 * s, 56 * s)
        done = QRectF(bar.left(), bar.top(), bar.width() * max(min(progress, 100.0), 0.0) / 100, bar.height())
        if done.width() >= 1:
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(bar, 56 * s, 56 * s)
            p.setClipPath(clip)
            p.fillRect(done, QColor("#4ade80"))
            p.restore()


def icon_pixmap(size: int, mono: QColor | None = None, dpr: float = 2.0, progress: float | None = None) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_icon(p, size, mono, progress)
    p.end()
    return pm


def app_icon(progress: float | None = None) -> QIcon:
    """The icon in all sizes; with progress (0-100) it carries a bar, see draw_icon."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(icon_pixmap(size, dpr=1.0, progress=progress))
    return icon


def tray_icon(mac: bool) -> QIcon:
    """The icon for the notification area; on a Mac a black template glyph that the menu bar tints itself."""
    if not mac:
        return app_icon()
    icon = QIcon()
    for size in (18, 22):
        icon.addPixmap(icon_pixmap(size, QColor("#000000")))
    icon.setIsMask(True)
    return icon


class Switch(QAbstractButton):
    """An on/off switch with its label to the right (a checkable button, so the keyboard works: Space toggles)."""

    W, H = 34, 20

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(self.W + 10 + fm.horizontalAdvance(self.text()) + 4, max(self.H, fm.height()) + 8)

    def paintEvent(self, _event) -> None:
        c = COLORS[current_theme()]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = (self.height() - self.H) / 2
        on, enabled = self.isChecked(), self.isEnabled()
        track = QColor(c["accent"] if on else c["track"])
        if not enabled:
            track.setAlphaF(0.45)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, y, self.W, self.H), self.H / 2, self.H / 2)
        p.setBrush(QColor(c["on_accent"] if on else c["surface"]))
        d = self.H - 6
        p.drawEllipse(QRectF(self.W - d - 3 if on else 3, y + 3, d, d))
        if self.hasFocus():
            p.setPen(QPen(QColor(c["accent"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(-0.5, y - 2.5, self.W + 1, self.H + 5).adjusted(1, 1, -1, -1), self.H / 2 + 2,
                              self.H / 2 + 2)
        p.setPen(QColor(c["text"] if enabled else c["disabled"]))
        p.drawText(QRectF(self.W + 10, 0, self.width() - self.W - 10, self.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   self.text())


class Var:
    """A value that widgets and code share: get(), set() and callbacks on change (the settings of the window are
    kept in these, so the code that reads them does not care which widget shows them)."""

    def __init__(self, value):
        self._value = value
        self._watchers: list = []

    def get(self):
        return self._value

    def set(self, value) -> None:
        if value != self._value:
            self._value = value
            for fn in list(self._watchers):
                fn()

    def trace_add(self, _mode, fn) -> None:
        """fn is called (with no meaningful arguments) after every change."""
        self._watchers.append(lambda: fn())

    def watch(self, fn) -> None:
        self._watchers.append(fn)

    def unwatch(self, fn) -> None:
        if fn in self._watchers:
            self._watchers.remove(fn)


class Binder:
    """Ties widgets to Vars both ways, and can undo it (a dialog unbinds when it closes)."""

    def __init__(self):
        self._undo: list = []

    def _watch(self, var: Var, fn) -> None:
        var.watch(fn)
        self._undo.append(lambda: var.unwatch(fn))

    def check(self, var: Var, button: QAbstractButton) -> QAbstractButton:
        button.setChecked(bool(var.get()))
        button.toggled.connect(lambda on: var.set(bool(on)))
        self._watch(var, lambda: button.setChecked(bool(var.get())))
        return button

    def text(self, var: Var, edit):
        edit.setText(str(var.get()))
        edit.textChanged.connect(lambda text: var.set(text))
        self._watch(var, lambda: edit.text() != str(var.get()) and edit.setText(str(var.get())))
        return edit

    def combo(self, var: Var, combo, values=None):
        """A combo box showing var's text (values: the entries, if they are not filled in yet)."""
        if values is not None:
            for value in values:               # shown in the user's language, kept as the value it stands for
                combo.addItem(tr(str(value)), str(value))
            combo.setProperty("translated-values", True)

        def current() -> str:
            data = combo.currentData()
            return combo.currentText() if data is None else data

        def show() -> None:
            if current() != str(var.get()):
                i = combo.findData(str(var.get()))
                if i >= 0:
                    combo.setCurrentIndex(i)
                elif combo.isEditable():
                    combo.setEditText(str(var.get()))
        show()
        combo.currentIndexChanged.connect(lambda _i: var.set(current()))
        self._watch(var, show)
        return combo

    def choice(self, var: Var, buttons: dict) -> None:
        """Checkable buttons (radio buttons, segments), one per value of var."""
        def show() -> None:
            for value, button in buttons.items():
                button.setChecked(var.get() == value)
        show()
        for value, button in buttons.items():
            button.clicked.connect(lambda _=False, value=value: (var.set(value), show()))
        self._watch(var, show)

    def release(self) -> None:
        for undo in self._undo:
            undo()
        self._undo.clear()


def segments(buttons: list) -> None:
    """Make checkable buttons that sit side by side look like one control. Neighbours share one line: the chosen
    button draws its whole border, the others only what is left over - which changes with the choice."""
    def refresh() -> None:
        for i, button in enumerate(buttons):
            divider = i > 0 and not button.isChecked() and not buttons[i - 1].isChecked()
            if button.property("divider") != divider:
                button.setProperty("divider", divider)
                button.style().unpolish(button)
                button.style().polish(button)
    for i, button in enumerate(buttons):
        button.setProperty("segment", "first" if i == 0 else "last" if i == len(buttons) - 1 else "true")
        button.toggled.connect(lambda _checked: refresh())
    refresh()


def localize(root) -> None:
    """Put the texts of a window into the chosen language: titles, labels, buttons, placeholders, tool tips, tabs,
    column headers and the entries of combo boxes. Texts that are not in the table (titles of videos, paths, names)
    stay. Each widget remembers its English text, so this can be called again after the language was changed."""
    from PySide6.QtWidgets import (QAbstractButton as Button, QGroupBox, QLabel, QLineEdit, QTabBar, QTreeWidget,
                                   QWidget)

    def put(w, slot: str, text: str, show) -> None:
        if not text:
            return
        english, shown = w.property("english-" + slot), w.property("shown-" + slot)
        if english is None or text != shown:   # new, or the program has set another text since
            english = text
            w.setProperty("english-" + slot, english)
        new = tr(english)
        w.setProperty("shown-" + slot, new)
        if new != text:
            show(new)

    for w in [root, *root.findChildren(QWidget)]:
        if w.isWindow():
            put(w, "title", w.windowTitle(), w.setWindowTitle)
        put(w, "tip", w.toolTip(), w.setToolTip)
        put(w, "name", w.accessibleName(), w.setAccessibleName)
        if isinstance(w, (QLabel, Button)):
            put(w, "text", w.text(), w.setText)
        elif isinstance(w, QGroupBox):
            put(w, "text", w.title(), w.setTitle)
        elif isinstance(w, QLineEdit):
            put(w, "text", w.placeholderText(), w.setPlaceholderText)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                put(w, f"tab{i}", w.tabText(i), lambda text, w=w, i=i: w.setTabText(i, text))
        elif isinstance(w, QTreeWidget):
            header = w.headerItem()
            for i in range(w.columnCount()):
                put(w, f"column{i}", header.text(i), lambda text, header=header, i=i: header.setText(i, text))
        elif w.property("translated-values"):
            for i in range(w.count()):
                w.setItemText(i, tr(w.itemData(i)))


def muted(label):
    label.setProperty("muted", True)
    return label


