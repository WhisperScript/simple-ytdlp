"""The main window: link input, download queue, history and log - and everything that happens in it."""
from __future__ import annotations

import collections
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

from PySide6.QtCore import QEvent, QFile, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QStackedWidget, QSystemTrayIcon, QTabBar, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import core
from ..core import Group  # noqa: I001
from ..core import (ALSO_AUDIO_NONE, APP_NAME, AUDIO_MODES, DEFAULT_OUT, IS_MAC, MODES,
                    NO_BROWSER, STATUS_ORDER, Item, Jobs, fmt_size, shorten)
from . import theme
from .dialogs import (AboutDialog, ItemDialog, PlaylistDialog, PowerDialog, SettingsDialog, SubscriptionsDialog,
                      accent, heading)
from .queue import QueueView, fetch_thumb_image
from ..i18n import set_language, tr
from .theme import COLORS, Binder, Var, muted


def current_theme() -> str:
    return theme.current_theme()


class LinkEdit(QLineEdit):
    """The link field: pasting something that contains links adds them right away."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("link")
        self.setAccessibleName("Link")
        self.setClearButtonEnabled(True)

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.Paste) and self.app.paste_into_entry():
            return
        super().keyPressEvent(event)


class FitLabel(QLabel):
    """Shows the most detailed of several texts (longest first) that fits its width."""

    def __init__(self):
        super().__init__()
        self.options = [""]
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setMinimumWidth(10)

    def set_options(self, options: list[str]) -> None:
        self.options = options or [""]
        self.updateGeometry()                  # the shortest text is what the label insists on, see below
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        fm, room = self.fontMetrics(), self.width()
        text = next((t for t in self.options if fm.horizontalAdvance(t) <= room), None)
        if text is None:
            text = fm.elidedText(self.options[-1], Qt.ElideRight, max(room, 40))
        if text != self.text():
            self.setText(text)

    def minimumSizeHint(self) -> QSize:
        # room for the shortest text: before that is cut, the things next to the label give way (the search field)
        return QSize(self.fontMetrics().horizontalAdvance(self.options[-1]) + 2, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self.options[0]) + 2, super().sizeHint().height())


class HistoryRow(QTreeWidgetItem):
    """A row of the History that sorts by what it means, not by how it is written ('Today 14:05' is a time)."""
    KEY = Qt.UserRole + 1

    def __lt__(self, other) -> bool:
        column = self.treeWidget().sortColumn() if self.treeWidget() is not None else 0
        mine, theirs = self.data(column, self.KEY), other.data(column, self.KEY)
        if mine is None or theirs is None:
            return self.text(column).lower() < other.text(column).lower()
        return mine < theirs


class Tray:
    """The icon in the notification area (Windows, Linux) or the menu bar (Mac), so the program can keep running
    after its window is closed. Its menu shows how the downloads are doing and does the usual things without the
    window: add a link, pause, resume, open what was just downloaded."""
    RUNNING, RECENT = 4, 8                     # how many running / finished downloads the menu lists

    def __init__(self, app):
        self.app = app
        self.icon: QSystemTrayIcon | None = None
        self.on_click = None                   # what a click on the last notification does

    def start(self) -> bool:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        icon = QSystemTrayIcon(theme.tray_icon(IS_MAC), self.app)
        self.menu = self._build_menu()
        icon.setContextMenu(self.menu)
        icon.setToolTip(APP_NAME)
        icon.activated.connect(self._activated)
        icon.messageClicked.connect(self._message_clicked)
        icon.show()
        self.icon = icon
        return True

    def _build_menu(self) -> QMenu:
        """All entries are made once; refresh() only changes their texts and hides what does not apply. That way
        the menu can be kept up to date while it is open."""
        app, menu = self.app, QMenu()
        self.texts: list = []                  # (menu entry, its English text) for a change of the language

        def add(text: str, fn) -> QAction:
            action = menu.addAction(tr(text), fn)
            self.texts.append((action, text))
            return action

        self.status = menu.addAction("")
        self.status.setEnabled(False)
        self.lines = []
        for n in range(self.RUNNING):
            self.lines.append(menu.addAction("", lambda n=n: self._show_running(n)))
        self.running: list[Item] = []
        menu.addSeparator()
        add("Add link from clipboard", app.tray_paste)
        self.resume = menu.addAction("", app.start_all)
        self.pause = add("Pause all", app.pause_all)
        self.check = add("Check subscriptions now", lambda: app.check_subscriptions(manual=True))
        menu.addSeparator()
        self.recent = menu.addMenu(tr("Recently downloaded"))
        self.texts.append((self.recent.menuAction(), "Recently downloaded"))
        add("Open download folder", app.open_out_folder)
        menu.addSeparator()
        add(f"Open {APP_NAME}", app.show_window)
        add("Settings …", lambda: (app.show_window(), app.open_settings()))
        self.update = menu.addAction("", app.tray_update)
        add("Quit", app.quit_from_tray)
        for action in menu.actions():          # a Mac would take 'Settings' and 'Quit' for the program menu's
            action.setMenuRole(QAction.NoRole)
        self.timer = QTimer(menu)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        menu.aboutToShow.connect(self._opening)
        menu.aboutToHide.connect(self.timer.stop)
        self._opening()
        self.timer.stop()
        return menu

    def retranslate(self) -> None:
        for action, text in self.texts:
            action.setText(tr(text))
        self.refresh()

    def _opening(self) -> None:
        self._fill_recent()
        self.refresh()
        self.timer.start()

    def refresh(self) -> None:
        """The part of the menu that changes while downloads run."""
        app = self.app
        counts = app.status_counts()
        summary = core.summary_options(counts, app.total_speed())[0]
        percent = f"{app.icon_percent}%  ·  " if app.icon_percent is not None else ""
        self.status.setText(percent + summary if summary else tr("No downloads"))
        self.running = [it for it in app.items if it.status == "downloading"][:self.RUNNING]
        for n, action in enumerate(self.lines):
            action.setVisible(n < len(self.running))
            if n < len(self.running):
                action.setText(self._running_text(self.running[n]))
        self.resume.setText(tr("Resume all" if counts["paused"] else "Download all"))
        self.resume.setVisible(bool(counts["paused"] or (counts["queued"] and not app.running)))
        self.pause.setVisible(bool(counts["downloading"]))
        self.check.setVisible(bool(app.subscriptions))
        self.update.setText(tr("Update available: v{version}", version=app.found_update["version"])
                            if app.found_update else tr("Check for updates"))

    @staticmethod
    def _plain(text: str) -> str:
        return text.replace("&", "&&")         # in a menu a single & would underline the next letter

    def _running_text(self, item: Item) -> str:
        parts = [f"{item.pct:.0f}%  {shorten(item.title, 38)}"]
        parts += [x for x in (item.speed, item.eta) if x and x != "Unknown"]
        return self._plain("  ·  ".join(parts))

    def _show_running(self, n: int) -> None:
        self.app.show_window()
        if n < len(self.running):
            self.app.reveal_in_queue(self.running[n])

    def _fill_recent(self) -> None:
        self.recent.clear()
        for entry in self.app.recent_files(self.RECENT):
            path = Path(entry["path"])
            self.recent.addAction(self._plain(shorten(entry.get("title") or path.name, 48)),
                                  lambda path=path: core.open_path(path))
        self.recent.menuAction().setVisible(not self.recent.isEmpty())

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) and not IS_MAC:
            self.app.show_window()             # on a Mac a click opens the menu, as for every menu-bar icon

    def set_title(self, text: str) -> None:
        if self.icon is not None:
            self.icon.setToolTip(text)

    def _message_clicked(self) -> None:
        (self.on_click or self.app.show_window)()

    def notify(self, text: str, click=None) -> None:
        """A system notification; click: what a click on it does (default: open the window)."""
        self.on_click = click
        if self.icon is not None and QSystemTrayIcon.supportsMessages():
            self.icon.showMessage(APP_NAME, tr(text), theme.app_icon(), 6000)

    def stop(self) -> None:
        icon, self.icon = self.icon, None
        if icon is not None:
            icon.hide()


class App(QMainWindow):
    """The main window: link input, download queue, history and log."""

    NOTICE_ORDER = ("setup-error", "setup", "disk", "schedule", "restore", "update", "background", "installer")
    STALL_SECONDS = 1.5
    # The resolutions of playlist videos are looked up one by one: a pause (ms) between two lookups, and a long rest
    # when several fail in a row - the site probably wants to be left alone.
    FORMATS_PAUSE, FORMATS_REST, FORMATS_FAILURES = 2500, 10 * 60 * 1000, 3
    _call = Signal(object)                     # carries a function from a worker thread to the window's thread

    def __init__(self, background: bool = False, tray: bool = True):
        """background: started at login - out of sight. tray: use the notification-area / menu-bar icon."""
        super().__init__()
        self._call.connect(self._run_call, Qt.QueuedConnection)
        self.cfg = core.load_settings()
        self.items: list[Item] = []
        self.groups: dict[str, Group] = {}     # playlists and subscriptions whose downloads sit under one header
        self.selected: set[int] = set()        # ids of the selected queue items
        self.anchor: int | None = None         # where a shift-click range starts
        self.cursor: int | None = None         # the item the arrow keys move from
        self.running = False                   # True after "Download all" until the queue is empty
        self.tools_busy = False                # yt-dlp is being installed/updated
        self.tools_ready = threading.Event()   # set once yt-dlp is usable (or the setup failed)
        self.batch = {"ok": 0, "bad": 0}
        self.batch_ids: set[int] = set()       # items of the current run (for the progress in the title)
        self.jobs = Jobs(3)
        self.history = core.load_history()
        self.log_lines: "collections.deque[str]" = collections.deque(maxlen=3000)
        self.notices: dict[str, dict] = {}
        self.restored = False
        self.watch_last: str | None = None     # clipboard text the watcher has seen (None: not read yet)
        self._clip_reading = False
        self._closing = False
        self._quitting = False
        self.last_clip = ""
        self._setup_panel_shown = False
        self.icon_percent: "int | None" = None  # the progress the icon shows right now
        self.subscriptions = core.load_subscriptions()
        self.subs_win = None
        self._subs_checking = False
        self._formats_loading = False
        self._formats_failed = 0               # how many lookups in a row have failed
        self.start_at = None                   # when the queue starts by itself (Queue > Start at ...)
        self._power_win = None
        self.setup_error = ""
        self.bridge: core.Bridge | None = None  # the local endpoint of the browser extension
        self.tray: Tray | None = None
        self.found_update: dict | None = None  # a newer version of the program, once one was found
        self.instance: core.InstanceLock | None = None
        self._login_busy = False
        self._hidden_since = 0.0
        self._search_asked = False             # Ctrl+F: show the search field even where there is little room
        self._quiet_until = 0.0                # Mac: until when an activation is the start itself, see _app_state_changed
        self.settings_win = None
        self.subs_check = None
        self.profile_combo = None
        self.trusted: set[str] = set(self.cfg.get("trusted_origins") or [])   # approved browser extensions
        self.bind = Binder()

        self.theme_mode = Var(self.cfg.get("theme") if self.cfg.get("theme") in ("system", "light", "dark")
                              else "system")
        self.theme = self._resolve_theme()
        theme.apply_theme(self.theme)

        self.base_title = APP_NAME + ("" if core.__version__ == "dev" else f"  v{core.__version__}")
        self.setWindowTitle(self.base_title)
        self.setWindowIcon(theme.app_icon())
        self.setMinimumSize(760, 520)
        self.setAcceptDrops(True)
        size = re.fullmatch(r"(\d{3,4})x(\d{3,4})", str(self.cfg.get("size", "")))
        w, h = (int(size.group(1)), int(size.group(2))) if size else (940, 760)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:                 # never larger than the screen it opens on
            room = screen.availableGeometry()
            w, h = min(w, room.width() - 40), min(h, room.height() - 60)
        self.resize(max(w, 760), max(h, 520))

        set_language(self.cfg.get("language") or "system")
        self._timers()
        self._init_vars(self.cfg)
        self._build()
        self._build_menu()
        theme.localize(self)
        self.select_tab(0)
        self.sync_mode_options()
        self.refresh_history()
        self.update_state()
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _scheme: self._system_theme_changed())
        except AttributeError:
            pass

        self.log((APP_NAME + " " + ("(dev)" if core.__version__ == "dev" else f"v{core.__version__}"))
                 + f" ready. Output folder: {self.out_var.get()}")
        if core.find_ffmpeg()[1] == "none":
            self.log("Note: " + core.ffmpeg_hint())

        self._restore_queue()
        self.bridge_var.trace_add("write", self._bridge_apply)
        self._bridge_apply()
        self._setup_background(background, tray)
        self.login_var.trace_add("write", self._login_changed)
        self._start_stall_watch()
        self._startup_tools()
        threading.Thread(target=self._check_app_update, daemon=True).start()
        self._offer_installer()
        self.subs_timer.start()
        QTimer.singleShot(4000, self.check_subscriptions)

    # ------------------------------------------------------------ threads and timers

    def ui(self, fn) -> None:
        """Run fn on the window's thread (called from worker threads; silent once the window is gone)."""
        try:
            self._call.emit(fn)
        except RuntimeError:
            pass

    def _run_call(self, fn) -> None:
        try:
            fn()
        except RuntimeError as e:              # a widget of a closed dialog
            if "already deleted" not in str(e):
                raise

    def _timers(self) -> None:
        def single(ms: int, fn) -> QTimer:
            t = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(ms)
            t.timeout.connect(fn)
            return t
        self.toast_timer = single(3500, self._hide_toast)
        self.save_timer = single(400, self._save_queue)
        self.retry_timer = single(1000, self._retry_tick)
        self.clip_timer = QTimer(self)
        self.clip_timer.setInterval(1000)
        self.clip_timer.timeout.connect(self._watch_clipboard)
        self.schedule_timer = single(15000, self._schedule_tick)
        self.formats_timer = single(self.FORMATS_PAUSE, self._load_next_formats)
        self.subs_timer = QTimer(self)             # looks every few minutes whether a check is due
        self.subs_timer.setInterval(5 * 60 * 1000)
        self.subs_timer.timeout.connect(self.check_subscriptions)

    # ------------------------------------------------------------ small dialogs (one place, so tests can answer)

    def ask(self, title: str, text: str, parent=None) -> bool:
        return QMessageBox.question(parent or self, tr(title), tr(text)) == QMessageBox.Yes

    def info(self, title: str, text: str, parent=None) -> None:
        QMessageBox.information(parent or self, tr(title), tr(text))

    def warn(self, title: str, text: str, parent=None) -> None:
        QMessageBox.warning(parent or self, tr(title), tr(text))

    def ask_text(self, title: str, label: str) -> str:
        text, ok = QInputDialog.getText(self, tr(title), tr(label))
        return text if ok else ""

    def pick_file(self, title: str, filters: str) -> str:
        return QFileDialog.getOpenFileName(self, tr(title), "", filters)[0]

    def pick_folder(self, start: str) -> str:
        return QFileDialog.getExistingDirectory(self, tr("Download folder"), start)

    # ------------------------------------------------------------ theme

    def _resolve_theme(self) -> str:
        mode = self.theme_mode.get()
        theme.follow_system(mode)
        return theme.system_theme() if mode == "system" else mode

    def apply_theme(self, name: str) -> None:
        self.theme = name
        theme.apply_theme(name)
        self.view.refresh_rows()
        self.refresh_history()

    def set_theme_mode(self) -> None:
        """Apply the mode chosen in the View menu or the settings (system follows the operating system)."""
        self.apply_theme(self._resolve_theme())
        core.save_settings({"theme": self.theme_mode.get()})

    def _system_theme_changed(self) -> None:
        if self.theme_mode.get() == "system":
            self.apply_theme(self._resolve_theme())

    # ------------------------------------------------------------ language

    def change_language(self) -> None:
        """Put everything that is on screen into the language chosen in the settings."""
        set_language(self.language_var.get())
        for thing, text in self.menu_texts:
            thing.setTitle(tr(text)) if isinstance(thing, QMenu) else thing.setText(tr(text))
        theme.localize(self)                   # (this window and its dialogs)
        self.sort_btn.setText(tr("Sort") + "  ▾")
        self._update_folder_label()
        self._render_notice()
        self._refresh_subs_win()
        self.refresh_history()
        self.view.refresh_rows()
        self.update_state()
        if self.tray is not None and self.tray.icon is not None:
            self.tray.retranslate()

    # ------------------------------------------------------------ layout

    def _init_vars(self, cfg: dict) -> None:
        """The values behind the controls (the settings window edits the same ones)."""
        mode = cfg.get("mode", "video")
        if mode not in MODES:
            mode = "video"
        self.url_var = Var("")
        self.kind_var = Var(core.mode_kind(mode))
        self.quality_var = Var(core.quality_label(mode))
        self.also_var = Var(cfg.get("also_audio") or ALSO_AUDIO_NONE)
        self.out_var = Var(cfg.get("out") or str(DEFAULT_OUT))
        self.hist_filter, self.log_filter, self.queue_filter = Var(""), Var(""), Var("")
        self.subs_var = Var(bool(cfg.get("subs", False)))
        self.thumb_var = Var(bool(cfg.get("thumb", False)))
        self.tags_var = Var(bool(cfg.get("tags", True)))                   # music tags and a square cover
        self.arch_var = Var(bool(cfg.get("archive", True)))
        self.group_folder_var = Var(bool(cfg.get("group_folder", True)))   # playlists get a folder of their own
        self.uploader_var = Var(bool(cfg.get("uploader", False)))
        self.single_var = Var(bool(cfg.get("single", True)))
        self.sponsor_var = Var(bool(cfg.get("sponsorblock", False)))
        self.language_var = Var(cfg.get("language") if cfg.get("language") in ("en", "de") else "system")
        self.auto_var = Var(bool(cfg.get("autostart", True)))
        self.bridge_var = Var(bool(cfg.get("bridge", True)))               # accept links from the browser extension
        self.close_var = Var(cfg.get("close_action") if cfg.get("close_action") in ("background", "quit")
                             else "background")                            # what the close button does
        self.login_var = Var(bool(cfg.get("launch_at_login", True)))       # start with the computer
        self.after_var = Var("none")           # what to do when the queue is done (never saved)
        self.chapters_var = Var(bool(cfg.get("chapters", False)))
        self.clip_watch_var = Var(False)       # never on at startup
        self.clip_watch_var.trace_add("write", self._clip_watch_toggled)
        self.cookie_var = Var(cfg.get("cookies") or NO_BROWSER)
        self.cookiefile_var = Var(cfg.get("cookie_file", ""))
        self.compat_var = Var(bool(cfg.get("compat", True)))
        self.limit_var = Var(cfg.get("limit", ""))
        self.parallel_var = Var(str(cfg.get("parallel", 2)))
        self.sub_langs_var = Var(cfg.get("sub_langs", "en,de"))
        self.name_var = Var(cfg.get("name", ""))
        self.proxy_var = Var(cfg.get("proxy", ""))
        self.args_var = Var(cfg.get("args", ""))
        self.profile_var = Var("")

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main = QVBoxLayout(central)
        main.setContentsMargins(18, 16, 18, 12)
        main.setSpacing(0)

        # the link
        add = QHBoxLayout()
        add.setSpacing(8)
        self.url_entry = self.bind.text(self.url_var, LinkEdit(self))
        self.url_entry.setPlaceholderText("Paste a video or playlist link here")
        self.url_entry.returnPressed.connect(self.on_add)
        font = self.url_entry.font()
        font.setPointSizeF(font.pointSizeF() + 1)
        self.url_entry.setFont(font)
        add.addWidget(self.url_entry, 1)
        self.paste_btn = QPushButton("Paste")
        self.paste_btn.clicked.connect(self._on_global_paste_menu)
        self.add_btn = accent(QPushButton("Add"))
        self.add_btn.setDefault(False)
        self.add_btn.clicked.connect(self.on_add)
        for button in (self.paste_btn, self.add_btn):
            button.setMinimumWidth(84)
            button.setMinimumHeight(self.url_entry.sizeHint().height())
            add.addWidget(button)
        main.addLayout(add)

        # what to download
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 10, 0, 0)
        bar.setSpacing(0)
        kinds, group = {}, QButtonGroup(self)
        for text, value in (("Video", "video"), ("Audio", "audio")):
            button = QPushButton(text)
            button.setCheckable(True)
            group.addButton(button)
            bar.addWidget(button)
            kinds[value] = button
        self.kind_buttons = kinds
        theme.segments(list(kinds.values()))
        self.bind.choice(self.kind_var, kinds)
        self.kind_var.trace_add("write", self._on_kind)
        bar.addSpacing(12)
        self.quality_combo = QComboBox()
        self.quality_combo.setAccessibleName("Quality")
        self.quality_combo.setMinimumWidth(140)
        self.quality_combo.setProperty("translated-values", True)
        self.quality_combo.currentIndexChanged.connect(self._quality_picked)
        bar.addWidget(self.quality_combo)
        bar.addSpacing(18)
        self.also_lbl = QLabel("Also save audio")
        bar.addWidget(self.also_lbl)
        bar.addSpacing(8)
        self.also_combo = self.bind.combo(self.also_var, QComboBox(), [ALSO_AUDIO_NONE, *AUDIO_MODES])
        self.also_combo.setAccessibleName("Also save audio")
        self.also_combo.setToolTip("Keeps the video and saves the sound as a separate file next to it")
        self.also_lbl.setBuddy(self.also_combo)
        bar.addWidget(self.also_combo)
        bar.addStretch(1)
        self.settings_btn = QPushButton("Settings …")
        self.settings_btn.clicked.connect(self.open_settings)
        bar.addWidget(self.settings_btn)
        main.addLayout(bar)

        # queue / history / log
        tabs = QHBoxLayout()
        tabs.setContentsMargins(0, 12, 0, 0)
        self.tabbar = QTabBar()
        self.tabbar.setExpanding(False)
        self.tabbar.setDrawBase(False)
        self.tabbar.setFocusPolicy(Qt.TabFocus)
        for name in ("Queue", "History", "Log"):
            self.tabbar.addTab(name)
        self.tabbar.currentChanged.connect(self._show_page)
        tabs.addWidget(self.tabbar)
        tabs.addSpacing(10)
        self.queue_search = self.bind.text(self.queue_filter, QLineEdit())
        self.queue_search.setObjectName("compact")
        self.queue_search.setPlaceholderText("Search the queue")
        self.queue_search.setAccessibleName("Search the queue")
        self.queue_search.setClearButtonEnabled(True)
        self.queue_search.setMinimumWidth(70)                  # it gives way to the summary in a narrow window
        self.queue_search.setMaximumWidth(190)
        self.queue_filter.trace_add("write", self._items_changed)
        self.queue_search.editingFinished.connect(self._search_left)
        tabs.addWidget(self.queue_search)
        tabs.addSpacing(6)
        self.sort_btn = QPushButton(tr("Sort") + "  ▾")        # the same as Queue > Sort by, where it is seen
        self.sort_btn.setObjectName("compact")
        self.sort_btn.setAccessibleName("Sort the queue")
        self.sort_btn.setToolTip("Put the downloads in order - they start from the top")
        self.sort_menu = QMenu(self.sort_btn)
        self.menu_texts: list = []             # (menu or entry, its English text) for a change of the language
        for name in self.SORT_KEYS:
            action = self.sort_menu.addAction(tr(name), lambda name=name: self.sort_queue(name))
            self.menu_texts.append((action, name))
        self.sort_btn.setMenu(self.sort_menu)
        tabs.addWidget(self.sort_btn)
        self.summary = muted(FitLabel())
        tabs.addWidget(self.summary, 1)
        main.addLayout(tabs)
        rule = QFrame()
        rule.setObjectName("rule")
        main.addWidget(rule)

        self.notice = QFrame()
        self.notice.setObjectName("notice")
        self.notice_row = QHBoxLayout(self.notice)
        self.notice_row.setContentsMargins(12, 8, 8, 8)
        self.notice.hide()
        main.addSpacing(10)
        main.addWidget(self.notice)

        self.stack = QStackedWidget()
        main.addWidget(self.stack, 1)
        self.stack.addWidget(self._build_queue_page())
        self.stack.addWidget(self._build_history_page())
        self.stack.addWidget(self._build_log_page())
        self.toast_lbl = QLabel(self.stack)
        self.toast_lbl.setObjectName("toast")
        self.toast_lbl.hide()

        # footer
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 10, 0, 0)
        foot.setSpacing(6)
        self.folder_btn = QPushButton()
        self.folder_btn.setAccessibleName("Download folder")
        self.folder_menu = QMenu(self.folder_btn)
        self.folder_menu.aboutToShow.connect(self._fill_folder_menu)
        self.folder_btn.setMenu(self.folder_menu)
        foot.addWidget(self.folder_btn)
        foot.addStretch(1)
        self.clear_btn = QPushButton("Clear finished")
        self.clear_btn.clicked.connect(self.clear_finished)
        self.stop_btn = QPushButton("Pause all")
        self.stop_btn.clicked.connect(self.pause_all)
        self.start_btn = accent(QPushButton("Download all"))
        self.start_btn.setDefault(False)
        self.start_btn.clicked.connect(self.start_all)
        for button in (self.clear_btn, self.stop_btn, self.start_btn):
            foot.addWidget(button)
        main.addLayout(foot)
        self._update_folder_label()

        paste = QShortcut(QKeySequence(QKeySequence.Paste), self)
        paste.activated.connect(self._on_global_paste)

    def _build_queue_page(self) -> QWidget:
        page = QStackedWidget()
        page.setContentsMargins(0, 10, 0, 0)
        self.queue_pages = page
        self.view = QueueView(self)
        self.view.verticalScrollBar().valueChanged.connect(lambda _value: self.schedule_formats())
        page.addWidget(self.view)
        self.empty = QWidget()                 # shown instead of the list while it is empty (also the first-run screen)
        box = QVBoxLayout(self.empty)
        box.addStretch(4)
        icon = QLabel()
        icon.setPixmap(theme.icon_pixmap(76))
        box.addWidget(icon, 0, Qt.AlignHCenter)
        box.addSpacing(12)
        self.empty_title = heading("", 7)
        box.addWidget(self.empty_title, 0, Qt.AlignHCenter)
        self.empty_hint = muted(QLabel())
        self.empty_hint.setAlignment(Qt.AlignHCenter)
        box.addWidget(self.empty_hint, 0, Qt.AlignHCenter)
        box.addSpacing(14)
        self.empty_actions = QWidget()
        row = QHBoxLayout(self.empty_actions)
        row.setContentsMargins(0, 0, 0, 0)
        paste = accent(QPushButton("Paste from clipboard"))
        paste.setDefault(False)
        paste.clicked.connect(self._on_global_paste_menu)
        imp = QPushButton("Import list …")
        imp.clicked.connect(self.on_import)
        row.addWidget(paste)
        row.addWidget(imp)
        box.addWidget(self.empty_actions, 0, Qt.AlignHCenter)
        self.empty_bar = QProgressBar()
        self.empty_bar.setRange(0, 0)
        self.empty_bar.setTextVisible(False)
        self.empty_bar.setFixedWidth(220)
        box.addWidget(self.empty_bar, 0, Qt.AlignHCenter)
        self.empty_retry = accent(QPushButton("Try again"))
        self.empty_retry.setDefault(False)
        self.empty_retry.clicked.connect(self._startup_tools)
        box.addWidget(self.empty_retry, 0, Qt.AlignHCenter)
        box.addStretch(5)
        page.addWidget(self.empty)
        return page

    def _build_history_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        search = self.bind.text(self.hist_filter, QLineEdit())
        search.setPlaceholderText("Search the history")
        search.setAccessibleName("Search the history")
        search.setClearButtonEnabled(True)
        top.addWidget(search, 1)
        self.hist_filter.trace_add("write", self.refresh_history)
        self.hist_count = muted(QLabel())
        top.addWidget(self.hist_count)
        box.addLayout(top)
        self.hist = QTreeWidget()
        self.hist.setAccessibleName("History")
        self.hist.setHeaderLabels(["Title", "Format", "Downloaded", "File"])
        self.hist.setRootIsDecorated(False)
        self.hist.setUniformRowHeights(True)
        self.hist.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.hist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.hist.customContextMenuRequested.connect(self._hist_menu)
        self.hist.itemDoubleClicked.connect(lambda *_: self.hist_open())
        self.hist.setSortingEnabled(True)                      # a click on a column title sorts by it
        self.hist.sortByColumn(2, Qt.DescendingOrder)          # newest first
        header = self.hist.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, header.ResizeMode.Stretch)
        for col, width in ((1, 170), (2, 150), (3, 70)):
            self.hist.setColumnWidth(col, width)
        box.addWidget(self.hist, 1)
        row = QHBoxLayout()
        for text, fn in (("Open file", self.hist_open), ("Show in folder", self.hist_reveal),
                         ("Download again", self.hist_again)):
            button = QPushButton(text)
            button.clicked.connect(fn)
            row.addWidget(button)
        row.addStretch(1)
        for text, fn in (("Remove", self.hist_remove), ("Clear history", self.hist_clear)):
            button = QPushButton(text)
            button.clicked.connect(fn)
            row.addWidget(button)
        box.addLayout(row)
        return page

    def _build_log_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        search = self.bind.text(self.log_filter, QLineEdit())
        search.setPlaceholderText("Filter the log")
        search.setAccessibleName("Filter the log")
        search.setClearButtonEnabled(True)
        top.addWidget(search, 1)
        self.log_filter.trace_add("write", self._refilter_log)
        for text, fn in (("Copy", self.copy_log), ("Clear", self.clear_log)):
            button = QPushButton(text)
            button.clicked.connect(fn)
            top.addWidget(button)
        box.addLayout(top)
        self.log_box = QPlainTextEdit()
        self.log_box.setAccessibleName("Log")
        self.log_box.setReadOnly(True)
        self.log_box.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_box.setMaximumBlockCount(3000)
        font = self.log_box.font()
        font.setPointSizeF(max(font.pointSizeF() - 1, 7))
        self.log_box.setFont(font)
        box.addWidget(self.log_box, 1)
        return page

    # ------------------------------------------------------------ tabs, toast, notices

    def select_tab(self, i: int) -> None:
        self.tabbar.setCurrentIndex(i)
        self.stack.setCurrentIndex(i)

    def _show_page(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self._show_queue_tools()
        if i == 2:
            bar = self.log_box.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _search_left(self) -> None:
        if not self.queue_filter.get():
            self._search_asked = False
            self._show_queue_tools()

    def _show_queue_tools(self) -> None:
        """Search and sort sit next to the tabs while the queue is in front and has something to search or sort."""
        on_queue = self.stack.currentIndex() == 0
        several = len(self.items) > 1
        self.sort_btn.setVisible(on_queue and several)
        # In a narrow window the summary comes first: the search field steps aside (Ctrl+F still brings it up).
        room = (self.centralWidget().width() - 36 - self.tabbar.sizeHint().width() - 28
                - (self.sort_btn.sizeHint().width() + 6 if several else 0) - self.summary.minimumSizeHint().width())
        wanted = bool(self.queue_filter.get()) or self._search_asked
        self.queue_search.setVisible(on_queue and (wanted or (several and room >= 110)))

    def toast(self, text: str, ms: int = 3500) -> None:
        """A short message at the bottom of the list that goes away by itself (instead of a dialog)."""
        self.toast_lbl.setText(tr(text))
        self.toast_lbl.adjustSize()
        self._place_toast()
        self.toast_lbl.show()
        self.toast_lbl.raise_()
        self.toast_timer.start(ms)

    def toast_text(self) -> str:
        return self.toast_lbl.text() if self.toast_lbl.isVisibleTo(self.stack) or self.toast_timer.isActive() else ""

    def _place_toast(self) -> None:
        w, h = self.toast_lbl.width(), self.toast_lbl.height()
        self.toast_lbl.move((self.stack.width() - w) // 2, self.stack.height() - h - 14)

    def _hide_toast(self) -> None:
        self.toast_lbl.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "sort_btn"):
            self._show_queue_tools()
        if self.toast_lbl.isVisible():
            self._place_toast()

    def set_notice(self, key: str, text: str, *, actions=(), busy: bool = False, dismiss: bool = True) -> None:
        """A bar above the list for things that need attention (setup, update). One shows at a time."""
        self.notices[key] = {"text": text, "actions": list(actions), "busy": busy, "dismiss": dismiss}
        self._render_notice()

    def clear_notice(self, key: str) -> None:
        if self.notices.pop(key, None) is not None:
            self._render_notice()

    def notice_shown(self) -> dict | None:
        """The notice that is on screen (key, text, the captions of its buttons), or None."""
        covered = ("setup", "setup-error") if self._setup_panel_shown else ()     # the big screen says the same
        keys = [k for k in self.NOTICE_ORDER if k in self.notices and k not in covered]
        if not keys:
            return None
        n = self.notices[keys[0]]
        return {"key": keys[0], "text": tr(n["text"]), "actions": [tr(label) for label, _fn in n["actions"]]}

    def _render_notice(self) -> None:
        while self.notice_row.count():
            child = self.notice_row.takeAt(0)
            if child.widget() is not None:
                child.widget().deleteLater()
        shown = self.notice_shown()
        if shown is None:
            self.notice.hide()
            self._update_empty()
            return
        key, n = shown["key"], self.notices[shown["key"]]
        label = QLabel(shown["text"])
        label.setWordWrap(True)
        self.notice_row.addWidget(label, 1)
        if n["busy"]:
            bar = QProgressBar()
            bar.setRange(0, 0)
            bar.setTextVisible(False)
            bar.setFixedWidth(90)
            self.notice_row.addWidget(bar)
        for caption, command in n["actions"]:
            button = QPushButton(tr(caption))
            button.clicked.connect(lambda _=False, command=command: command())
            self.notice_row.addWidget(button)
        if n["dismiss"]:
            close = QPushButton("✕")
            close.setProperty("quiet", True)
            close.setAccessibleName(tr("Dismiss"))
            close.clicked.connect(lambda: self.clear_notice(key))
            self.notice_row.addWidget(close)
        self.notice.show()
        self._update_empty()

    def _setup_panel(self) -> bool:
        """True while the empty list shows the big 'Setting up' screen (_setup_panel_shown also covers the
        'Setup did not finish' screen)."""
        return not self.items and self.tools_busy and "setup" in self.notices and core.find_ytdlp() is None

    def _update_empty(self) -> None:
        """The empty list shows one of three screens: setting up, setup failed, or 'paste a link'."""
        setting_up = self._setup_panel()
        covered = setting_up or (not self.items and bool(self.setup_error))
        if covered != self._setup_panel_shown:
            self._setup_panel_shown = covered
            self._render_notice()              # the bar says the same as the big screen: hide it (calls back here)
            return
        if self.items:
            self.queue_pages.setCurrentWidget(self.view)
            return
        self.empty_actions.setVisible(not setting_up and not self.setup_error)
        self.empty_bar.setVisible(setting_up)
        self.empty_retry.setVisible(bool(self.setup_error) and not setting_up)
        if setting_up:
            self.empty_title.setText(tr("Setting up …"))
            self.empty_hint.setText(tr("Downloading yt-dlp - this happens once, on the first start."))
        elif self.setup_error:
            self.empty_title.setText(tr("Setup did not finish"))
            self.empty_hint.setText(tr(self.setup_error))
        else:
            self.empty_title.setText(tr("Paste a link to get started"))
            self.empty_hint.setText(tr("Press {key}V anywhere in this window, or drop a link on it.\n"
                                       "Playlists let you choose the videos first.", key="⌘" if IS_MAC else "Ctrl+"))
        self.queue_pages.setCurrentWidget(self.empty)

    def open_settings(self) -> None:
        """Show the settings window (one instance)."""
        if self.settings_win is not None and self.settings_win.isVisible():
            self.settings_win.raise_()
            self.settings_win.activateWindow()
            return
        self.settings_win = SettingsDialog(self)
        self.settings_win.show()

    # ------------------------------------------------------------ what to download

    def _on_kind(self) -> None:
        if core.mode_kind(self.mode_key()) != self.kind_var.get():
            self.quality_var.set(core.quality_label("mp3" if self.kind_var.get() == "audio" else "video"))
        self.sync_mode_options()

    def _quality_picked(self, _index: int) -> None:
        label = self.quality_combo.currentData()
        if label and not self.quality_combo.signalsBlocked():
            self.quality_var.set(label)
            self.sync_mode_options()

    def mode_key(self) -> str:
        for key, label in core.UI_QUALITY.items():
            if label == self.quality_var.get():
                return key
        return "video"

    def sync_mode_options(self) -> None:
        """Offer the qualities of the chosen kind and grey out options without effect in audio mode."""
        kind = self.kind_var.get()
        keys = [k for k in MODES if core.mode_kind(k) == kind]
        if self.mode_key() not in keys:
            self.quality_var.set(core.quality_label(keys[0]))
        labels = [core.quality_label(k) for k in keys]
        combo = self.quality_combo
        combo.blockSignals(True)
        if [combo.itemData(i) for i in range(combo.count())] != labels:
            combo.clear()
            for label in labels:
                combo.addItem(tr(label), label)
        combo.setCurrentIndex(labels.index(self.quality_var.get()))
        combo.blockSignals(False)
        audio_only = self.mode_key() in AUDIO_MODES
        self.also_combo.setEnabled(not audio_only)
        self.also_lbl.setEnabled(not audio_only)
        if self.subs_check is not None:
            try:
                self.subs_check.setEnabled(not audio_only)
            except RuntimeError:
                self.subs_check = None

    # ------------------------------------------------------------ the download folder

    def _update_folder_label(self) -> None:
        self.folder_btn.setText(tr("Save to") + "  " + core.tilde_path(Path(self.out_var.get() or DEFAULT_OUT), 34) + "   ▾")
        self.folder_btn.setToolTip(tr("Downloads are saved in") + f"\n{self.out_var.get()}")

    def set_out_dir(self, path: str) -> None:
        self.out_var.set(path)
        self._update_folder_label()
        recent = [p for p in core.load_settings().get("recent_out", []) if p != path][:5]
        core.save_settings({"out": path, "recent_out": [path, *recent][:6]})

    def pick_dir(self) -> None:
        d = self.pick_folder(self.out_var.get() or str(Path.home()))
        if d:
            self.set_out_dir(d)

    def _fill_folder_menu(self) -> None:
        menu = self.folder_menu
        menu.clear()
        menu.addAction(tr("Change folder …"), self.pick_dir)
        menu.addAction(tr("Open folder"), self.open_out_folder)
        recent = [p for p in core.load_settings().get("recent_out", []) if p != self.out_var.get()][:5]
        if recent:
            menu.addSeparator()
            for p in recent:
                menu.addAction(core.tilde_path(p, 60), lambda p=p: self.set_out_dir(p))

    def collect_options(self) -> dict:
        """The download settings of the main window (also what a profile stores)."""
        return {"mode": self.mode_key(), "out": self.out_var.get(), "cookies": self.cookies(),
                "subs": self.subs_var.get(), "thumb": self.thumb_var.get(), "tags": self.tags_var.get(),
                "archive": self.arch_var.get(), "uploader": self.uploader_var.get(),
                "single": self.single_var.get(), "also_audio": self.also_var.get(),
                "sponsorblock": self.sponsor_var.get(), "chapters": self.chapters_var.get(),
                "compat": self.compat_var.get(), "cookie_file": self.cookiefile_var.get().strip(),
                "sub_langs": self.sub_langs_var.get().strip(), "name": self.name_var.get().strip(),
                "proxy": self.proxy_var.get().strip(), "args": self.args_var.get().strip(),
                "limit": self.limit_var.get().strip()}

    def apply_options(self, d: dict) -> None:
        mode = d.get("mode") if d.get("mode") in MODES else self.mode_key()
        self.quality_var.set(core.quality_label(mode))
        self.kind_var.set(core.mode_kind(mode))
        if d.get("out"):
            self.out_var.set(d["out"])
            self._update_folder_label()
        self.cookie_var.set(d.get("cookies") or NO_BROWSER)
        self.also_var.set(d.get("also_audio") or ALSO_AUDIO_NONE)
        for var, key in ((self.subs_var, "subs"), (self.thumb_var, "thumb"), (self.tags_var, "tags"), (self.arch_var, "archive"),
                         (self.uploader_var, "uploader"), (self.single_var, "single"),
                         (self.sponsor_var, "sponsorblock"), (self.chapters_var, "chapters"),
                         (self.compat_var, "compat")):
            if key in d:
                var.set(bool(d[key]))
        for var, key in ((self.sub_langs_var, "sub_langs"), (self.name_var, "name"),
                         (self.proxy_var, "proxy"), (self.args_var, "args"), (self.limit_var, "limit"),
                         (self.cookiefile_var, "cookie_file")):
            if key in d:
                var.set(str(d[key]))
        self.sync_mode_options()

    def save_options(self) -> None:
        core.save_settings({**self.collect_options(), "autostart": self.auto_var.get(),
                            "bridge": self.bridge_var.get(), "close_action": self.close_var.get(),
                            "parallel": self.parallel(), "theme": self.theme_mode.get(),
                            "language": self.language_var.get(), "group_folder": self.group_folder_var.get()})

    def save_profile(self) -> None:
        name = self.profile_var.get().strip()
        if not name:
            self.toast("Type a name for the profile first")
            return
        profiles = dict(core.load_settings().get("profiles", {}))
        profiles[name] = self.collect_options()
        core.save_settings({"profiles": profiles})
        self._refresh_profile_list(profiles)
        self.toast(f"Profile '{name}' saved")

    def _refresh_profile_list(self, profiles: dict) -> None:
        combo = self.profile_combo
        if combo is None:
            return
        try:
            text = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(sorted(profiles))
            combo.setEditText(text)
            combo.blockSignals(False)
        except RuntimeError:
            self.profile_combo = None          # the settings window is closed

    def load_profile(self) -> None:
        d = core.load_settings().get("profiles", {}).get(self.profile_var.get())
        if d:
            self.apply_options(d)
            self.toast(f"Profile '{self.profile_var.get()}' loaded")

    def delete_profile(self) -> None:
        name = self.profile_var.get().strip()
        profiles = dict(core.load_settings().get("profiles", {}))
        if name in profiles and self.ask("Profile", f"Delete the profile '{name}'?"):
            del profiles[name]
            core.save_settings({"profiles": profiles})
            self.profile_var.set("")
            self._refresh_profile_list(profiles)
            if self.profile_combo is not None:
                self.profile_combo.setEditText("")

    def cookies(self) -> str:
        """The cookie source for yt-dlp: 'file:<path>' (a cookies.txt wins), a browser name, or ''."""
        path = self.cookiefile_var.get().strip()
        if path:
            return "file:" + path
        value = self.cookie_var.get()
        return "" if value == NO_BROWSER else value

    def pick_cookie_file(self) -> None:
        path = self.pick_file("Cookies file (cookies.txt)", "Cookies (*.txt);;All files (*)")
        if path:
            self.cookiefile_var.set(path)

    def parallel(self) -> int:
        try:
            return min(4, max(1, int(self.parallel_var.get())))
        except ValueError:
            return 1

    def limit_rate(self) -> str:
        value = self.limit_var.get().strip()
        return value if re.fullmatch(r"\d+(\.\d+)?[KkMmGg]?", value) else ""

    # ------------------------------------------------------------ drag and drop

    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        mime = event.mimeData()
        files = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        links = " ".join(u.toString() for u in mime.urls() if not u.isLocalFile())
        self.on_drop((links + " " + (mime.text() if mime.hasText() and not files else "")).strip(), files)
        event.acceptProposedAction()

    def on_drop(self, text: str, files=()) -> None:
        """Links, text with links, or files (.txt lists, internet shortcuts) were dropped on the window."""
        urls = core.links_from_drop(text, files)
        if urls:
            self.add_urls(urls)
        else:
            self.toast("No link found in what you dropped")

    # ------------------------------------------------------------ browser extension

    def _bridge_apply(self) -> None:
        """Start or stop the local endpoint of the browser extension to match the setting."""
        want = self.bridge_var.get()
        if want and self.bridge is None:
            bridge = core.Bridge(self._bridge_status, self._bridge_add, lambda origin: origin in self.trusted,
                                 self._bridge_pair)
            port = bridge.start()
            if port:
                self.bridge = bridge
                self.log(f"Browser extension: listening on 127.0.0.1:{port}")
            else:
                self.log("Browser extension: no free port, the extension cannot connect.")
        elif not want and self.bridge is not None:
            self.bridge.stop()
            self.bridge = None
            self.log("Browser extension: off")

    def _on_ui_thread(self, fn, timeout: float = 20.0):
        """Run fn on the window's thread and wait for its result (called from the bridge's request threads)."""
        box: dict = {}
        done = threading.Event()

        def run() -> None:
            try:
                box["value"] = fn()
            except Exception as exc:
                box["error"] = exc
            finally:
                done.set()

        self.ui(run)
        if not done.wait(timeout):
            raise TimeoutError("the window did not answer")
        if "error" in box:
            raise box["error"]
        return box["value"]

    def _bridge_status(self) -> dict:
        return {"version": core.__version__, "queued": len(self.items), "mode": self.mode_key(),
                "modes": dict(MODES)}

    def out_of_sight(self) -> bool:
        return not self.isVisible() or self.isMinimized()

    def _bridge_add(self, urls: list[str], mode: str) -> dict:
        def add() -> dict:
            result = self.add_urls(urls, mode=mode)
            self.log(f"Browser extension: {len(urls)} link(s) received, {result['added']} added")
            if self.tray is not None and self.out_of_sight():
                self.tray.notify("Added to the download list" if result["added"] else "Already in the download list")
            return result
        return self._on_ui_thread(add)

    def _bridge_pair(self, origin: str) -> bool:
        """A browser extension asks to be allowed for the first time: ask the user (blocks the request)."""
        def ask() -> bool:
            self.show_window()
            return self.ask("Browser extension",
                            "A browser extension wants to add downloads to " + APP_NAME + ".\n\n"
                            "Allow it only if you just installed the " + APP_NAME + " extension yourself.\n\n"
                            f"Extension: {origin}")
        try:
            allowed = bool(self._on_ui_thread(ask, timeout=120.0))
        except TimeoutError:
            return False
        if allowed:
            self.trusted.add(origin)
            core.save_settings({"trusted_origins": sorted(self.trusted)})
            self.log(f"Browser extension allowed: {origin}")
        return allowed

    def forget_browsers(self) -> None:
        self.trusted.clear()
        core.save_settings({"trusted_origins": []})
        self.toast("Browsers forgotten - the extension asks again")

    # ------------------------------------------------------------ subscriptions

    def open_subscriptions(self) -> None:
        if self.subs_win is not None and self.subs_win.isVisible():
            self.subs_win.raise_()
            self.subs_win.activateWindow()
            return
        self.subs_win = SubscriptionsDialog(self)
        self.subs_win.show()

    def _refresh_subs_win(self) -> None:
        try:
            if self.subs_win is not None and self.subs_win.isVisible():
                self.subs_win.refresh()
        except RuntimeError:
            self.subs_win = None

    def subscribe(self, url: str, done=None) -> None:
        """Watch a channel or playlist: what it has today counts as seen, later videos are downloaded.
        done(ok) is called on the window's thread when the link has been looked at."""
        url = core.subscription_url(url)
        mode, cookies = self.mode_key(), self.cookies()
        finish = done or (lambda ok: None)
        if any(core.url_key(s["url"]) == core.url_key(url) for s in self.subscriptions):
            self.toast("You are subscribed to that already")
            finish(False)
            return

        def work() -> None:
            self.tools_ready.wait(timeout=180)
            info = core.fetch_info(url, cookies_browser=cookies, newest=core.SUBSCRIPTION_NEWEST)

            def apply() -> None:
                if not info or not info.get("is_playlist"):
                    self.toast("That link is not a channel or playlist" if info else
                               "Could not read that link - see the Log")
                    finish(False)
                    return
                self.subscriptions.append(core.new_subscription(url, info, mode))
                core.save_subscriptions(self.subscriptions)
                self.log(f"Subscribed to '{info.get('title') or url}' ({core.mode_label(mode)}).")
                self.toast(f"Subscribed to {shorten(info.get('title') or url, 40)} - new videos download by themselves")
                finish(True)
            self.ui(apply)
        threading.Thread(target=work, daemon=True, name="subscribe").start()

    def subscriptions_of(self, urls) -> list[dict]:
        return [s for s in self.subscriptions if s["url"] in urls]

    def set_subscription_rule(self, urls, name: str, value) -> None:
        for sub in self.subscriptions_of(urls):
            sub[name] = value
        core.save_subscriptions(self.subscriptions)

    def set_subscription_keep(self, urls, n: int, parent=None) -> bool:
        """Keep only the newest n videos of these subscriptions (0: all). As that throws files away, it is asked
        first; the files go to the trash, never further."""
        subs = self.subscriptions_of(urls)
        if n and subs:
            now = sum(len(core.surplus_files({**s, "keep": n}, [o for o in self.subscriptions if o is not s]))
                      for s in subs)
            text = tr("Only the newest {n} videos are kept: whenever a new one has been downloaded, the oldest one is "
                      "moved to the trash.\n\nOnly files this subscription downloads are touched, nothing else in the "
                      "folder.", n=n)
            if now:
                text += "\n\n" + tr("Files that go to the trash right now: {n}", n=now)
            if not self.ask("Keep only the newest videos", text, parent=parent):
                return False
        self.set_subscription_rule(urls, "keep", n)
        for sub in subs:
            self._clear_surplus(sub)
        return True

    def _subscription_file(self, item: Item) -> None:
        """A download of a subscription is finished: note its file, clear away what is too much."""
        sub = next((s for s in self.subscriptions if item.group == "s:" + core.url_key(s["url"])), None)
        if sub is not None and item.path:
            core.remember_file(sub, item.url, item.path)
            self._clear_surplus(sub)
            core.save_subscriptions(self.subscriptions)

    def _clear_surplus(self, sub: dict) -> None:
        """Move the oldest files of a subscription that keeps only so many to the trash. If the system refuses,
        they stay where they are."""
        for entry in core.surplus_files(sub, self.subscriptions):
            name = Path(entry["path"]).name
            if self.trash(entry["path"]):
                for extra in core.files_with(entry["path"])[1:]:
                    self.trash(str(extra))
                sub["files"] = [f for f in sub["files"] if f is not entry]
                self.log(f"Subscription '{sub.get('title')}': '{name}' moved to the trash "
                         f"(keeps the newest {core.keep_limit(sub)}).")
                self.refresh_history()
            else:
                self.log(f"Subscription '{sub.get('title')}': '{name}' could not be moved to the trash, it stays.")
        core.save_subscriptions(self.subscriptions)

    @staticmethod
    def trash(path: str) -> bool:
        result = QFile.moveToTrash(path)
        return bool(result[0] if isinstance(result, tuple) else result)

    def unsubscribe(self, urls) -> None:
        self.subscriptions = [s for s in self.subscriptions if s["url"] not in urls]
        core.save_subscriptions(self.subscriptions)

    def check_subscriptions(self, manual: bool = False) -> None:
        """Look for new videos where a look is due (manual: everywhere, now) and queue them."""
        now = time.time()
        due = [s for s in self.subscriptions
               if manual or now - float(s.get("checked") or 0) >= core.SUBSCRIPTION_INTERVAL]
        if not due or self._subs_checking or self._closing:
            if manual and not self.subscriptions:
                self.toast("No subscriptions yet")
            return
        self._subs_checking = True
        cookies = self.cookies()

        def work() -> None:
            self.tools_ready.wait(timeout=180)
            found = []
            for sub in due:
                if self._closing:
                    break
                info = core.fetch_info(sub["url"], cookies_browser=cookies, newest=core.SUBSCRIPTION_NEWEST)
                found.append((sub, info))
            self.ui(lambda: self._subscriptions_checked(found, manual))
        threading.Thread(target=work, daemon=True, name="subscriptions").start()

    def _subscriptions_checked(self, found: list, manual: bool) -> None:
        self._subs_checking = False
        total = 0
        for sub, info in found:
            if sub not in self.subscriptions:              # removed while the check ran
                continue
            if not info or not info.get("is_playlist"):
                self.log(f"Subscription '{sub.get('title') or sub['url']}': could not be checked.")
                sub["checked"] = time.time()               # try again at the next round, not every five minutes
                continue
            new = core.unseen_entries(sub, info.get("entries") or [])
            fresh = core.wanted_entries(sub, new)
            if len(new) > len(fresh):
                self.log(f"Subscription '{sub.get('title')}': {len(new) - len(fresh)} new video(s) left out "
                         f"({core.subscription_rules(sub)}).")
            if fresh:
                gid = self.new_group("s:" + core.url_key(sub["url"]), sub.get("title") or sub["url"], "subscription")
                self.groups[gid].path = sub.get("out") or self.groups[gid].path
                result = self.add_urls([e["url"] for e in fresh], mode=sub.get("mode", ""), group=gid,
                                       no_live=bool(sub.get("no_live")))
                total += result["added"]
                self.log(f"Subscription '{sub.get('title')}': {len(fresh)} new video(s), {result['added']} added.")
        core.save_subscriptions(self.subscriptions)
        self._refresh_subs_win()
        if total:
            if self.tray is not None and self.out_of_sight():
                self.tray.notify(f"{total} new video{'s' if total != 1 else ''} from your subscriptions")
            self.start_all()                               # that is the point of subscribing
        elif manual:
            self.tell("No new videos")

    # ------------------------------------------------------------ start at a set time

    def schedule_start(self) -> None:
        text = self.ask_text("Start the queue at", "Time (24 h, like 02:30):")
        if not text:
            return
        when = core.parse_clock_time(text)
        if when is None:
            self.toast("Times look like 02:30")
            return
        self.start_at = when
        stamp = time.strftime("%H:%M", time.localtime(when))
        self.set_notice("schedule", f"The queue starts at {stamp}. Leave the app open.",
                        actions=[("Cancel", self.cancel_schedule)], dismiss=False)
        self._schedule_tick()

    def cancel_schedule(self) -> None:
        self.start_at = None
        self.schedule_timer.stop()
        self.clear_notice("schedule")

    def _schedule_tick(self) -> None:
        if self.start_at is None:
            return
        if time.time() >= self.start_at:
            self.cancel_schedule()
            self.start_all()
            return
        self.schedule_timer.start()

    # ------------------------------------------------------------ clipboard & input

    def _clipboard(self) -> str:
        return QGuiApplication.clipboard().text() or ""

    def set_clipboard(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)

    def _clipboard_async(self, done) -> None:
        """Hand the clipboard's text to done(text) without ever blocking the window. On a Mac the pasteboard can
        take seconds to answer (a copy from another device, big content), and asking from the window's thread
        freezes the whole window meanwhile - so a helper thread asks pbpaste with a time limit. Elsewhere it is
        instant. If the clipboard does not answer in time, done is not called."""
        if not core.IS_MAC:
            done(self._clipboard())
            return
        if self._clip_reading:
            return
        self._clip_reading = True

        def work() -> None:
            text = None
            try:
                out = subprocess.run(["pbpaste"], capture_output=True, timeout=1.5,
                                     env={**os.environ, "LANG": "en_US.UTF-8"}).stdout
                text = out.decode("utf-8", "replace")
            except (OSError, subprocess.SubprocessError):
                pass
            self.ui(lambda: self._clipboard_read(text, done))
        threading.Thread(target=work, daemon=True, name="clipboard").start()

    def _clipboard_read(self, text: str | None, done) -> None:
        self._clip_reading = False
        if text is not None:
            done(text)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, "url_entry"):
            self.on_focus()

    def on_focus(self) -> None:
        """Back in the window: look at the clipboard."""
        self._clipboard_async(self._offer_clipboard)

    def _offer_clipboard(self, text: str) -> None:
        """A new link in the clipboard is offered in the empty link field."""
        clip = text.strip()
        if not core.looks_like_url(clip) or clip == self.last_clip:
            return
        if self.url_var.get():
            return
        if any(it.url == clip for it in self.items):
            return
        self.last_clip = clip
        self.url_var.set(clip)
        self.url_entry.selectAll()

    def paste_into_entry(self) -> bool:
        """Paste in the link field: links are added right away (True); other text is pasted as usual (False)."""
        urls = core.extract_urls(self._clipboard())
        if not urls:
            return False
        self.url_var.set("")
        self.add_urls(urls)
        return True

    def _on_global_paste(self) -> None:
        urls = core.extract_urls(self._clipboard())
        if urls:
            self.add_urls(urls)

    def _on_global_paste_menu(self) -> None:
        urls = core.extract_urls(self._clipboard())
        if urls:
            self.add_urls(urls)
        else:
            self.toast("There is no link in the clipboard")

    def on_add(self) -> None:
        text = self.url_var.get()
        urls = core.extract_urls(text)
        if not urls:
            if text.strip():
                self.toast("That does not look like a link - it must start with http:// or https://")
            return
        self.url_var.set("")
        self.add_urls(urls)

    def on_import(self) -> None:
        path = self.pick_file("Text file with one link per line", "Text (*.txt *.list);;All files (*)")
        if path:
            try:
                self.add_urls(core.read_url_file(path))
            except OSError as e:
                self.warn("Import", str(e))

    # ------------------------------------------------------------ queue

    def _file_exists(self, item: Item) -> bool:
        return bool(item.path) and Path(item.path).exists()

    def _downloaded_before(self, vkey: str, mode: str) -> bool:
        """True if History has this video in this format and the file is still there."""
        return any(core.url_key(h.get("url", "")) == vkey and h.get("mode") == mode and h.get("path")
                   and Path(h["path"]).exists() for h in self.history)

    def _name_for_other_format(self, vkey: str, mode: str) -> str:
        """A file name template that keeps this download apart from another format of the same video (same kind,
        e.g. 720p next to 1080p - they would get the same file name), or ''."""
        kind = core.mode_kind(mode)
        clash = any(it.vkey == vkey and (it.overrides.get("mode") or it.added_mode) not in ("", mode)
                    and core.mode_kind(it.overrides.get("mode") or it.added_mode) == kind for it in self.items)
        clash = clash or any(core.url_key(h.get("url", "")) == vkey and h.get("mode") not in (None, "", mode)
                             and core.mode_kind(h["mode"]) == kind and h.get("path") and Path(h["path"]).exists()
                             for h in self.history)
        if not clash:
            return ""
        return (self.name_var.get().strip() or "%(title)s") + f" [{core.quality_label(mode)}]"

    def add_urls(self, urls: list[str], again: bool = False, mode: str = "", group: str = "",
                 no_live: bool = False) -> dict:
        """Queue links. A video is in the list once per format: adding it again jumps to its card (a failed or
        cancelled one is retried; a finished one whose file is gone is downloaded again). A video that History
        has in this format, file still there, is skipped while 'Skip already downloaded' is on.
        again=True (History > Download again) replaces a finished card. mode: a format other than the one
        selected in the window (the browser extension's 'audio only'). no_live: skip what turns out to be a live
        stream or its recording. Returns the counts."""
        self.select_tab(0)
        window_mode = self.mode_key()
        mode = mode if mode in MODES else window_mode
        known = {it.key: it for it in self.items}
        no_playlist, cookies = self.single_var.get(), self.cookies()
        added, seen, done_before, first = 0, [], 0, None
        for url in urls:
            vkey = core.url_key(url)
            key = f"{vkey}|{mode}"
            old = known.get(key)
            if old is not None and old.finished and (again or (old.status == "done" and not self._file_exists(old))):
                self._drop([old])                                      # nothing to jump to: start it again
                old = None
            if old is not None:
                if old not in seen:
                    seen.append(old)
                continue
            if not again and self.arch_var.get() and self._downloaded_before(vkey, mode):
                done_before += 1
                continue
            item = Item(url)
            item.added_mode = mode
            item.group = group
            if mode != window_mode:
                item.overrides["mode"] = mode
            if no_live:
                item.overrides["no_live"] = True
            name = self._name_for_other_format(vkey, mode)
            if name:
                item.overrides["name"] = name
            known[item.key] = item
            self.items.append(item)
            first = first or item
            self.jobs.submit(0, self._info_job, item, no_playlist, cookies)
            added += 1
        retry = [it for it in seen if it.status in ("failed", "cancelled")]
        self._items_changed()
        if retry:
            self.retry_items(retry)
        if seen:                                                       # show what is already there
            self.selected = {seen[-1].id}
            self.anchor = self.cursor = seen[-1].id
            self.view.refresh_rows()
        target = seen[-1] if seen and not added else (self.items[-1] if added == 1 else first)
        if target is not None and (added or seen):
            self.view.scroll_to(target)
        skipped = len(seen) + done_before
        if skipped and not added:
            if skipped > 1:
                self.toast(f"{skipped} links are already in the queue or downloaded")
            elif done_before:
                self.toast("Already downloaded - it is in the History")
            elif retry:
                self.toast("Already in the queue - trying again")
            elif seen[0].status in ("done", "skipped"):
                self.toast("Already downloaded")
            else:
                self.toast("Already in the queue")
        elif added > 1 or skipped:
            self.toast(f"Added {added} links" + (f" ({skipped} already there)" if skipped else ""))
        return {"added": added, "skipped": skipped, "queued": len(self.items)}

    def _items_changed(self) -> None:
        """The list of items changed (added, removed, moved): drop stale selection, redraw, update counters."""
        used = {it.group for it in self.items if it.group}
        for it in self.items:
            if it.group and it.group not in self.groups:   # (a group cannot be shown without its header)
                it.group = ""
        self.groups = {gid: g for gid, g in self.groups.items() if gid in used}
        self.items[:] = core.grouped_order(self.items)
        ids = {it.id for it in self.items}
        self.selected &= ids
        if self.anchor not in ids:
            self.anchor = None
        if self.cursor not in ids:
            self.cursor = None
        self.view.layout()
        self.update_state()

    def _info_job(self, item: Item, no_playlist: bool, cookies: str) -> None:
        """Worker thread: title, channel, duration and thumbnail of a new link."""
        if item.removed:
            return
        if core.find_ytdlp() is None:
            self.tools_ready.wait(timeout=180)             # first start: the tools are still being downloaded
        info = None
        if core.find_ytdlp() is not None and not item.removed:
            info = core.fetch_info(item.url, no_playlist=no_playlist, cookies_browser=cookies)
        thumb = fetch_thumb_image(info["thumbnail"]) if info and not info["is_playlist"] else None
        self.ui(lambda: self._info_done(item, info, thumb))

    def _info_done(self, item: Item, info: dict | None, thumb) -> None:
        if item.removed:
            return
        if info and info["is_playlist"] and info["entries"]:
            at, mode = self.items.index(item), self.mode_key()
            self._drop([item])
            self._mark_known(info["entries"], mode)
            chosen = self._pick_playlist(info)
            if chosen:
                subs, retry, skipped = [], [], 0
                have = {it.key: it for it in self.items}
                album = core.album_tag(info) if len(info["entries"]) > 1 else {}
                for e in chosen:
                    sub = Item(e["url"])
                    sub.added_mode = mode
                    old = have.get(sub.key)
                    if old is not None and old.status in ("failed", "cancelled"):
                        retry.append(old)
                        continue
                    if old is not None and old.finished and old in self.items:
                        self._drop([old])                  # its file is gone, or it was ticked all the same
                    elif old is not None or (e["state"] == "done" and self.arch_var.get()
                                             and len(info["entries"]) == 1):
                        skipped += 1                       # already in the list, or downloaded before
                        continue
                    name = self._name_for_other_format(sub.vkey, mode)
                    if name:
                        sub.overrides["name"] = name
                    have[sub.key] = sub
                    sub.album = {**album, "track": e["index"]} if album else {}
                    sub.title = e["title"]
                    sub.uploader = e.get("uploader") or info["uploader"]
                    sub.duration = e.get("duration")
                    sub.status = "queued"
                    sub.thumb_url = e.get("thumbnail", "")
                    subs.append(sub)
                gid = "p:" + core.url_key(item.url)
                # Several videos stay together as a group - and so does the one that was missing from a playlist.
                if len(subs) > 1 or gid in self.groups or any(e["state"] != "new" for e in info["entries"]):
                    self.new_group(gid, info["title"], "playlist")
                    for sub in subs:
                        sub.group = gid
                at = min(at, len(self.items))
                self.items[at:at] = subs                   # where the placeholder was
                self.log(f"Playlist '{info['title']}': {len(subs)} videos added"
                         + (f", {skipped} skipped (already there)." if skipped else "."))
                self._items_changed()
                self.retry_items(retry)
            self._items_changed()
            self._autostart()
            return
        if info:
            item.title = info["title"] or item.url
            item.uploader = info["uploader"]
            item.duration = info["duration"]
            item.live = info.get("live", False)
            item.heights, item.sizes = info.get("heights") or [], info.get("sizes") or {}
            item.formats_asked = True
            item.thumb_url = info["thumbnail"]
            item.thumb = QPixmap.fromImage(thumb) if thumb is not None else None
            item.thumb_state = "done" if thumb is not None else "failed"
        else:
            item.uploader = core.NO_PREVIEW
        item.status = "queued"
        self.view.touch(item)
        self.update_state()
        self._autostart()

    def _mark_known(self, entries: list[dict], mode: str) -> None:
        """Note for each video of a playlist its place in it and what became of it so far ("state", see
        PlaylistDialog)."""
        files = core.downloaded_files(self.history, mode)
        queued = {it.key: it for it in self.items}
        for n, e in enumerate(entries, 1):
            vkey = core.url_key(e["url"])
            item, there = queued.get(f"{vkey}|{mode}"), files.get(vkey)
            if item is not None and item.status in ("failed", "cancelled"):
                state = "failed"
            elif item is not None and not item.finished:
                state = "queued"
            elif there or (item is not None and self._file_exists(item)):
                state = "done"
            else:
                state = "new" if there is None and item is None else "missing"
            e["index"], e["state"] = n, state

    # -- the resolutions of playlist videos (a playlist only tells their titles)

    def _next_without_formats(self) -> "Item | None":
        """The video whose formats are looked up next: one that is on screen, or - while nothing is downloading -
        the next one that waits as a video (audio is the same for all)."""
        def lacks(it: Item) -> bool:
            return it.status == "queued" and not it.heights and not it.formats_asked and not it.live

        on_screen = self.isVisible() and self.stack.currentIndex() == 0 and self.items
        for it in self.view.visible_items() if on_screen else ():
            if lacks(it):
                return it
        if any(it.status == "downloading" for it in self.items):
            return None
        return next((it for it in self.items if lacks(it) and it.wanted_mode not in AUDIO_MODES), None)

    def schedule_formats(self) -> None:
        if not (self._formats_loading or self._closing or self.formats_timer.isActive()) \
                and self.tools_ready.is_set() and self._next_without_formats() is not None:
            resting = self._formats_failed >= self.FORMATS_FAILURES
            self.formats_timer.start(self.FORMATS_REST if resting else self.FORMATS_PAUSE)

    def _load_next_formats(self) -> None:
        item = None if self._closing or self._formats_loading else self._next_without_formats()
        if item is None:
            return
        self._formats_loading = item.formats_asked = True
        self.jobs.submit(2, self._formats_job, item, self.cookies())

    def _formats_job(self, item: Item, cookies: str) -> None:
        info = None
        try:
            if not item.removed:
                info = core.fetch_info(item.url, no_playlist=True, cookies_browser=cookies)
        finally:
            self.ui(lambda: self._formats_loaded(item, info))

    def _formats_loaded(self, item: Item, info: dict | None) -> None:
        self._formats_loading = False
        if not item.removed:
            self._formats_failed = 0 if info else self._formats_failed + 1
            if self._formats_failed == self.FORMATS_FAILURES:
                self.log("The resolutions of some videos could not be looked up - trying again in a few minutes.")
        if info and not item.removed:
            item.heights, item.sizes = info.get("heights") or [], info.get("sizes") or {}
            item.live = info.get("live", False)
            item.duration = item.duration or info.get("duration")
            self.view.touch(item)
            self._schedule_queue_save()
        self.schedule_formats()

    def request_thumb(self, item: Item) -> None:
        """Called when a card is painted: load its thumbnail if it does not have one yet."""
        if item.thumb is not None or item.thumb_state is not None or not item.thumb_url:
            return
        item.thumb_state = "loading"
        self.jobs.submit(1, self._thumb_job, item)

    def _thumb_job(self, item: Item) -> None:
        if item.removed:
            return
        img = fetch_thumb_image(item.thumb_url)

        def apply() -> None:
            item.thumb_state = "done" if img is not None else "failed"
            if img is not None and not item.removed:
                item.thumb = QPixmap.fromImage(img)
                self.view.touch(item)
        self.ui(apply)

    def _pick_playlist(self, info: dict) -> list[dict] | None:
        if len(info["entries"]) == 1:
            return info["entries"]
        self.show_window()
        dialog = PlaylistDialog(self, info["title"], info["entries"], again=not self.arch_var.get())
        dialog.exec()
        return dialog.result

    def _autostart(self) -> None:
        if self.auto_var.get() and any(it.status == "queued" for it in self.items):
            self.start_all()

    # -- selection and keyboard

    def shown_items(self) -> list:
        """The rows of the list, top to bottom: the items - all of them, or those that match the search - with the
        header of each group above its members. The members of a folded group are left out (unless a search is
        looking for them)."""
        needle = self.queue_filter.get().strip().lower()
        rows, headed = [], set()
        for it in self.items:
            group = self.groups.get(it.group)
            if needle:
                where = f"{it.title}\n{it.uploader}\n{it.url}\n{group.title if group else ''}".lower()
                if needle not in where:
                    continue
            if group is not None and group.id not in headed:
                headed.add(group.id)
                rows.append(group)
            if group is None or needle or not group.collapsed:
                rows.append(it)
        return rows

    # -- groups

    def new_group(self, gid: str, title: str, kind: str) -> str:
        """The id of the group for a playlist or subscription (the one that is there already, or a new one)."""
        if gid not in self.groups:
            self.groups[gid] = Group(gid, title, kind, folder=self.group_folder_var.get())
        return gid

    def group_members(self, group: Group) -> list[Item]:
        return [it for it in self.items if it.group == group.id]

    def toggle_group(self, group: Group) -> None:
        """Fold a group to its header, or unfold it."""
        group.collapsed = not group.collapsed
        if group.collapsed:
            self.selected -= {it.id for it in self.group_members(group)}
        self._items_changed()

    def group_primary(self, group: Group) -> None:
        """The main button of a group's header: pause what runs, else resume what is paused, else download."""
        members = self.group_members(group)
        action = core.group_action(members)
        if action == "Pause":
            for it in members:
                self.pause_item(it)
        elif action == "Resume":
            for it in members:
                self.resume_item(it)
        elif action == "Download":
            first = next(it for it in members if it.status == "queued")
            self.start_item(first)             # (starting one starts the queue, as everywhere)

    def start_group(self, group: Group) -> None:
        """Resume what is paused in the group and start what waits."""
        members = self.group_members(group)
        for it in members:
            self.resume_item(it)
        first = next((it for it in members if it.status == "queued"), None)
        if first is not None:
            self.start_item(first)

    def set_group_mode(self, group: Group, mode: str) -> None:
        """Download everything in the group that still waits in this quality (or as audio)."""
        changed = sum(1 for it in self.group_members(group)
                      if core.can_change_quality(it) and it.wanted_mode != mode and self.set_item_mode(it, mode))
        self.toast(tr("Quality changed for {n} downloads", n=changed) if changed else "Nothing to change")

    def set_group_folder(self, group: Group, on: bool) -> None:
        group.folder = on
        self._schedule_queue_save()

    def choose_group_folder(self, group: Group) -> None:
        """Pick the folder the downloads of this group go to (a subscription remembers it for later videos)."""
        path = self.pick_folder(group.path or self.out_var.get() or str(DEFAULT_OUT))
        if path:
            self.set_group_path(group, path)

    def set_group_path(self, group: Group, path: str) -> None:
        group.path = path
        for sub in self.subscriptions:
            if group.id == "s:" + core.url_key(sub["url"]):
                sub["out"] = path
                core.save_subscriptions(self.subscriptions)
        self.view.refresh_rows()
        self._schedule_queue_save()
        self._refresh_subs_win()

    def set_subscription_folder(self, urls, path: str) -> None:
        """Where the new videos of these subscriptions are saved ('' = the standard folder again)."""
        for sub in self.subscriptions:
            if sub["url"] in urls:
                sub["out"] = path
                group = self.groups.get("s:" + core.url_key(sub["url"]))
                if group is not None:
                    group.path = path
        core.save_subscriptions(self.subscriptions)
        self._schedule_queue_save()

    def group_out_dir(self, item: Item, out: Path) -> Path:
        """Where the item's files go: the download folder, or the folder of its group inside it."""
        return core.target_dir(out, item, self.groups.get(item.group))

    def build_group_menu(self, group: Group) -> QMenu:
        members = self.group_members(group)
        menu = QMenu(self)

        def add(text: str, fn, enabled: bool = True):
            action = menu.addAction(tr(text), fn)
            action.setEnabled(enabled)
            return action

        add("Download all", lambda: self.start_group(group), any(it.status in ("queued", "paused") for it in members))
        add("Pause all", lambda: [self.pause_item(it) for it in members],
            any(it.status == "downloading" for it in members))
        add("Retry failed", lambda: self.retry_items(members), any(it.status == "failed" for it in members))
        quality = menu.addMenu(tr("Quality for all"))
        quality.setEnabled(any(core.can_change_quality(it) for it in members))
        for mode in MODES:
            if mode == AUDIO_MODES[0]:
                quality.addSeparator()
            quality.addAction(tr(core.mode_label(mode)), lambda mode=mode: self.set_group_mode(group, mode))
        menu.addSeparator()
        own = add("Save in its own folder", lambda: self.set_group_folder(group, not group.folder), not group.path)
        own.setCheckable(True)
        own.setChecked(group.folder and not group.path)
        add("Choose folder …", lambda: self.choose_group_folder(group))
        if group.path:
            add("Use the standard folder", lambda: self.set_group_path(group, ""))
        add("Open folder", lambda: core.open_folder(self.group_out_dir(
            members[0], Path(self.out_var.get() or DEFAULT_OUT)) if members else Path(self.out_var.get())))
        add("Fold" if not group.collapsed else "Unfold", lambda: self.toggle_group(group))
        menu.addSeparator()
        add("Clear finished", lambda: self.remove_items([it for it in members if it.finished]),
            any(it.finished for it in members))
        add("Remove the whole group", lambda: self.remove_items(members))
        return menu

    def group_menu(self, group: Group, pos) -> None:
        self.build_group_menu(group).exec(pos)

    SORT_KEYS = {"Title": lambda it: it.title.lower(), "Channel": lambda it: (it.uploader.lower(), it.title.lower()),
                 "Length": lambda it: it.duration or 0, "Size": lambda it: core.estimated_size(it),
                 "Status": lambda it: STATUS_ORDER.index(it.status)}

    def sort_queue(self, by: str) -> None:
        """Put the list in order once (downloads start from the top). Sorting again the same way turns it round."""
        key = self.SORT_KEYS[by]
        ordered = sorted(self.items, key=key)
        if [it.id for it in ordered] == [it.id for it in self.items]:
            ordered.reverse()
        self.items[:] = ordered
        self._items_changed()

    def drag_files(self, item: Item) -> list[str]:
        """The files a drag that starts on this card takes along: its finished file - and those of the other
        selected cards, if it is one of them."""
        group = self.selected_items() if item.id in self.selected else [item]
        return [it.path for it in group if it.status == "done" and self._file_exists(it)]

    def selected_items(self) -> list[Item]:
        return [it for it in self.items if it.id in self.selected]

    def row_click(self, item: Item, shift: bool = False, toggle: bool = False) -> None:
        """A click on a card; with Shift it extends the selection, with Ctrl (Command on a Mac) it toggles."""
        if shift and self.anchor is not None and any(it.id == self.anchor for it in self.view.item_rows()):
            self._select_range(self.anchor, item.id)
        elif toggle:
            self.selected ^= {item.id}
            self.anchor = item.id
        else:
            self.selected = {item.id}
            self.anchor = item.id
        self.cursor = item.id
        self.view.refresh_rows()

    def _select_range(self, a: int, b: int) -> None:
        ids = [it.id for it in self.view.item_rows()]
        i, j = sorted((ids.index(a), ids.index(b)))
        self.selected = set(ids[i:j + 1])

    def _cursor_index(self) -> int:
        for i, it in enumerate(self.view.item_rows()):
            if it.id == self.cursor:
                return i
        return -1

    def key_move(self, delta: int, extend: bool = False) -> None:
        """Up/Down (with Shift: extend the selection); Home/End jump to the ends."""
        if not self.view.item_rows():
            return
        cur = self._cursor_index()
        if abs(delta) > 1:
            i = 0 if delta < 0 else len(self.view.item_rows()) - 1
        else:
            i = 0 if cur < 0 else min(max(cur + delta, 0), len(self.view.item_rows()) - 1)
        item = self.view.item_rows()[i]
        if extend and self.anchor is not None and any(it.id == self.anchor for it in self.view.item_rows()):
            self._select_range(self.anchor, item.id)
        else:
            self.selected = {item.id}
            self.anchor = item.id
        self.cursor = item.id
        self.view.scroll_to(item)
        self.view.refresh_rows()

    def select_all(self) -> None:
        self.selected = {it.id for it in self.view.item_rows()}
        self.view.refresh_rows()

    def clear_selection(self) -> None:
        self.selected = set()
        self.view.refresh_rows()

    def key_activate(self) -> None:
        targets = self.selected_items()
        if len(targets) == 1:
            self.card_activate(targets[0])

    def key_remove(self) -> None:
        targets = self.selected_items()
        if targets:
            self.remove_items(targets)

    def move_selected(self, delta: int) -> None:
        """Move the selected items up (-1) or down (+1) - downloads start in list order."""
        ids = self.selected
        if not ids:
            return
        order = range(len(self.items)) if delta < 0 else range(len(self.items) - 1, -1, -1)
        for i in order:
            j = i + delta
            item = self.items[i]
            if item.id not in ids or not 0 <= j < len(self.items) or self.items[j].id in ids:
                continue
            other = self.items[j]
            if other.group == item.group:
                self.items[i], self.items[j] = other, item
            elif not item.group:               # next to a group: step over all of it - a group stays together
                k = j
                while 0 <= k + delta < len(self.items) and self.items[k + delta].group == other.group:
                    k += delta
                self.items.insert(k, self.items.pop(i))
            # (a member at the edge of its group stays inside it)
        self._items_changed()
        if self.cursor is not None:
            cur = next((it for it in self.items if it.id == self.cursor), None)
            if cur is not None:
                self.view.scroll_to(cur)

    # -- actions on items

    def _drop(self, items: list[Item]) -> None:
        for item in items:
            item.removed = True
            item.stop.set()
            if item in self.items:
                self.items.remove(item)

    def remove_items(self, items: list[Item]) -> None:
        self._drop(items)
        self._items_changed()
        self.pump()

    def remove_item(self, item: Item) -> None:
        self.remove_items([item])

    def cancel_item(self, item: Item) -> None:
        if item.status == "paused":            # nothing is running: just drop the hold (the partial data stays)
            item.status = "cancelled"
            self.view.touch(item)
            self.update_state()
        else:
            item.stop.set()

    def pause_item(self, item: Item) -> None:
        """Stop the download but keep what has been downloaded: 'Resume' continues from there."""
        if item.status == "downloading" and not item.pause_requested:
            item.pause_requested = True
            item.stop.set()                    # the card turns to 'Paused' when the process has ended
            self.view.touch(item)

    def resume_item(self, item: Item) -> None:
        if item.status != "paused":
            return
        item.stop = threading.Event()
        item.pause_requested = False
        item.status = "queued"
        item.retry_at = 0.0
        self.view.touch(item)
        self.start_item(item)

    def pause_all(self) -> None:
        """Pause everything that is running and hold the rest of the queue until 'Resume all'."""
        self.running = False
        for it in self.items:
            self.pause_item(it)
        self.update_state()

    def cancel_running(self) -> None:
        self.running = False
        for it in self.items:
            if it.status == "downloading":
                it.stop.set()
        self.update_state()

    def start_over(self, items: list[Item]) -> None:
        """Delete the partial data and download again from the beginning."""
        freed = 0
        todo = [it for it in items if it.status in ("paused", "failed", "cancelled")]
        for it in todo:
            freed += core.discard_partial(it.dests)
            it.dests, it.interrupted, it.resumed = [], False, False
            self._reset(it)
        if todo:
            self.toast(f"Deleted {fmt_size(freed)} of partial data" if freed else "Starting over")
            self.update_state()
            self.start_all()

    def toggle_pause(self) -> None:
        """Space: pause what is running in the selection, resume what is paused."""
        for it in self.selected_items():
            if it.status == "downloading":
                self.pause_item(it)
            elif it.status == "paused":
                self.resume_item(it)

    def _ensure_retry_tick(self) -> None:
        if not self.retry_timer.isActive():
            self.retry_timer.start()

    def _retry_tick(self) -> None:
        """Once a second while an automatic retry is pending: update the countdown, start it when due."""
        now = time.time()
        waiting = [it for it in self.items if it.status == "queued" and it.retry_at]
        for it in waiting:
            self.view.touch(it)
        if any(it.retry_at <= now for it in waiting):
            self.pump()
        if waiting:
            self._ensure_retry_tick()

    def _reset(self, item: Item) -> None:
        item.stop = threading.Event()
        item.status, item.pct, item.error = "queued", 0.0, ""
        item.speed = item.eta = item.size = ""
        item.retries, item.retry_at, item.pause_requested = 0, 0.0, False
        self.view.touch(item)

    def retry_item(self, item: Item) -> None:
        self.retry_items([item])

    def retry_items(self, items: list[Item]) -> None:
        todo = [it for it in items if it.status in ("failed", "cancelled")]
        for it in todo:
            self._reset(it)
        if todo:
            self.update_state()
            self.start_all()

    def retry_failed(self) -> None:
        self.retry_items([it for it in self.items if it.status == "failed"])

    def update_and_retry(self, items: list[Item]) -> None:
        self.on_update_ytdlp(after=lambda: self.retry_items(items))

    def get_ffmpeg_tools(self, after=None) -> None:
        """Download ffmpeg + ffprobe (macOS: explain brew)."""
        if core.ffmpeg_build_name() is None:
            self.info("ffmpeg tools", core.ffmpeg_hint())
            return
        if self.tools_busy or any(it.status == "downloading" for it in self.items):
            self.toast("Please wait until the current downloads have finished")
            return
        self.set_tools_busy(True, "Downloading ffmpeg with ffprobe (about 150 MB, one time) …")

        def work():
            ok = core.install_ffmpeg(self.log)

            def done():
                self.set_tools_busy(False)
                self.toast("ffmpeg tools are ready" if ok else "Could not download ffmpeg - see the Log")
                if ok and after is not None:
                    after()
            self.ui(done)
        threading.Thread(target=work, daemon=True).start()

    def start_item(self, item: Item) -> None:
        """Start one waiting item right now (even if 'Download all' has not been pressed)."""
        if item.status != "queued":
            return
        if self.tools_busy:
            self.toast("yt-dlp is being set up - try again in a moment")
            return
        if not self.running:
            self.batch = {"ok": 0, "bad": 0}
            self.batch_ids = set()
        self.running = True
        self.batch_ids.add(item.id)
        self._launch(item)
        self.pump()

    def show_item(self, item: Item) -> None:
        if item.path and Path(item.path).exists():
            core.reveal_file(Path(item.path))
        else:
            core.open_folder(Path(self.out_var.get() or DEFAULT_OUT))

    def open_item_options(self, item: Item) -> None:
        if item.status == "downloading":
            self.toast("Cancel the download first to change its options")
            return
        ItemDialog(self, item).exec()
        self.view.touch(item)
        self.update_state()

    def card_primary(self, item: Item) -> None:
        """The main button of a card: what it does depends on the state of the download."""
        {"fetching": self.remove_item, "queued": self.start_item, "downloading": self.pause_item,
         "paused": self.resume_item, "done": self.show_item, "skipped": self.show_item, "failed": self.retry_item,
         "cancelled": self.retry_item}[item.status](item)

    def card_activate(self, item: Item) -> None:
        """Double click or Enter: open the finished file, otherwise the options of the item."""
        if item.status in ("done", "skipped"):
            if item.path and Path(item.path).exists():
                core.open_path(Path(item.path))
        elif item.status != "downloading":
            self.open_item_options(item)

    def copy_links(self, items: list[Item]) -> None:
        self.set_clipboard("\n".join(it.url for it in items))
        self.toast("Link copied" if len(items) == 1 else f"{len(items)} links copied")

    def build_card_menu(self, item: Item) -> QMenu:
        """The menu of a card (right click or the '⋯' button). It works on the whole selection."""
        if item.id not in self.selected:
            self.selected, self.anchor, self.cursor = {item.id}, item.id, item.id
            self.view.refresh_rows()
        targets = self.selected_items() or [item]
        menu = QMenu(self)

        def add(text: str, fn) -> None:
            menu.addAction(tr(text), fn)
        if len(targets) == 1:
            st = item.status
            if st in ("queued", "failed", "cancelled"):
                add("Options …", lambda: self.open_item_options(item))
            if st == "queued":
                add("Download now", lambda: self.start_item(item))
            if st == "downloading":
                add("Pause", lambda: self.pause_item(item))
                add("Cancel", lambda: self.cancel_item(item))
            if st == "paused":
                add("Resume", lambda: self.resume_item(item))
                add("Cancel", lambda: self.cancel_item(item))
            if st in ("failed", "cancelled"):
                add("Retry (continues where it stopped)", lambda: self.retry_item(item))
            if st in ("paused", "failed", "cancelled") and core.partial_size(item.dests):
                add(f"Start over (delete {fmt_size(core.partial_size(item.dests))} partial data)",
                    lambda: self.start_over([item]))
            if st == "failed" and core.needs_ffprobe(item.error):
                add("Get ffmpeg tools, then retry",
                    lambda: self.get_ffmpeg_tools(after=lambda: self.retry_items([item])))
            if st == "failed" and core.suggests_update(item.error):
                add("Update yt-dlp, then retry", lambda: self.update_and_retry([item]))
            if st in ("done", "skipped"):
                if item.path and Path(item.path).exists():
                    add("Open file", lambda: core.open_path(Path(item.path)))
                add("Show in folder", lambda: self.show_item(item))
            menu.addSeparator()
            add("Copy link", lambda: self.copy_links([item]))
            add("Open link in browser", lambda: webbrowser.open(item.url))
            if item.error and st == "failed":
                add("Copy error message", lambda: self.set_clipboard(item.error))
        else:
            failed = [it for it in targets if it.status in ("failed", "cancelled")]
            running = [it for it in targets if it.status == "downloading"]
            paused = [it for it in targets if it.status == "paused"]
            if failed:
                add(f"Retry {len(failed)}", lambda: self.retry_items(failed))
            if running:
                add(f"Pause {len(running)}", lambda: [self.pause_item(it) for it in running])
                add(f"Cancel {len(running)}", lambda: [self.cancel_item(it) for it in running])
            if paused:
                add(f"Resume {len(paused)}", lambda: [self.resume_item(it) for it in paused])
            add(f"Copy {len(targets)} links", lambda: self.copy_links(targets))
        menu.addSeparator()
        add("Move up", lambda: self.move_selected(-1))
        add("Move down", lambda: self.move_selected(1))
        menu.addSeparator()
        add("Remove" if len(targets) == 1 else f"Remove {len(targets)} items", lambda: self.remove_items(targets))
        return menu

    def build_quality_menu(self, item: Item) -> QMenu:
        """The menu of a card's quality button: the resolutions this video really has, and audio only."""
        menu = QMenu(self)
        choices = core.quality_choices(item)
        current = item.wanted_mode if not item.overrides.get("format") else ""
        if current and current not in [c[0] for c in choices if c]:        # e.g. 'up to 1440p' for a 1080p video:
            height = core.chosen_height(item.heights, current)             # tick what that comes down to
            current = next((c[0] for c in choices if c and core.chosen_height(item.heights, c[0]) == height), "")
        for entry in choices:
            if entry is None:
                menu.addSeparator()
                continue
            mode, text = entry
            action = menu.addAction(text, lambda mode=mode: self.set_item_mode(item, mode))
            action.setCheckable(True)
            action.setChecked(mode == current)
        return menu

    def quality_menu(self, item: Item, pos) -> None:
        self.build_quality_menu(item).exec(pos)

    def set_item_mode(self, item: Item, mode: str) -> bool:
        """Download this item in another quality (or as audio). False if that is already in the list."""
        if not core.can_change_quality(item) or not core.valid_mode(mode):
            return False
        if any(it is not item and it.key == f"{item.vkey}|{mode}" for it in self.items):
            self.toast("This video is already in the list in that quality")
            return False
        if mode == item.wanted_mode and not item.overrides.get("format"):
            return True
        freed = core.discard_partial(item.dests)           # what was downloaded so far is another format
        item.dests, item.interrupted, item.resumed, item.pct = [], False, False, 0.0
        item.overrides.pop("format", None)
        item.overrides.pop("mode", None)
        if mode != item.added_mode:
            item.overrides["mode"] = mode
        name = self._name_for_other_format(item.vkey, mode)
        if name:
            item.overrides["name"] = name
        if freed:
            self.toast(f"Quality changed - deleted {fmt_size(freed)} of the old partial download")
        self.view.touch(item)
        self.update_state()
        return True

    def card_menu(self, item: Item, pos) -> None:
        self.build_card_menu(item).exec(pos)

    def clear_finished(self) -> None:
        self._drop([it for it in self.items if it.finished])
        self._items_changed()

    def check_disk(self) -> None:
        """A notice while the download folder is nearly full."""
        free = core.free_space(self.out_var.get() or DEFAULT_OUT)
        if free is not None and free < core.LOW_DISK:
            self.set_notice("disk", f"Only {fmt_size(free)} free in the download folder - downloads may fail.")
        else:
            self.clear_notice("disk")

    def start_all(self) -> None:
        self.check_disk()
        if not self.running:
            self.batch = {"ok": 0, "bad": 0}
            self.batch_ids = set()
        self.running = True
        for it in self.items:                  # 'Download all' also resumes paused items and skips retry waits
            if it.status == "paused":
                it.stop = threading.Event()
                it.pause_requested = False
                it.status = "queued"
            if it.status == "queued":
                it.retry_at = 0.0
                self.view.touch(it)
        self.batch_ids |= {it.id for it in self.items if it.status in ("queued", "downloading")}
        self.save_options()
        self.pump()

    def pump(self) -> None:
        """Start waiting downloads while there is a free slot; finish the batch when nothing is left."""
        if self.running and not self.tools_busy:
            active = sum(1 for it in self.items if it.status == "downloading")
            now = time.time()
            for it in self.items:
                if active >= self.parallel():
                    break
                if it.status == "queued" and it.retry_at <= now:
                    self._launch(it)
                    active += 1
            if not any(it.active for it in self.items):
                self.running = False
                self._batch_done()
        self.update_state()

    def _batch_done(self) -> None:
        ok, bad = self.batch["ok"], self.batch["bad"]
        if ok or bad:
            summary = f"{ok} succeeded" + (f", {bad} failed" if bad else "")
            self.log("Done. " + summary)
            self.notify("Done: " + summary, click=self.show_latest_file if ok else None)
            if ok and self.after_var.get() != "none":
                self.power_countdown(self.after_var.get())

    def show_latest_file(self) -> None:
        """A click on the 'Done' notification: the newest file, in its folder."""
        latest = self.recent_files(1)
        if latest:
            core.reveal_file(Path(latest[0]["path"]))
        else:
            self.show_window()

    def notify(self, message: str, click=None) -> None:
        """Announce something while the user may be elsewhere: a system notification, and the task bar entry
        (Dock icon) asks for attention."""
        try:
            if self.tray is not None and self.tray.icon is not None:
                self.tray.notify(message, click)
            elif IS_MAC:
                subprocess.Popen(["osascript", "-e",
                                  f'display notification "{message}" with title "{APP_NAME}"'])
            elif os.name != "nt" and shutil.which("notify-send"):
                subprocess.Popen(["notify-send", APP_NAME, message])
        except Exception:
            pass
        QApplication.alert(self)

    def _run_power(self, kind: str) -> None:
        try:
            subprocess.Popen(core.power_command(kind), **core._no_window())
        except OSError as e:
            self.log(f"ERROR: {e}")

    def power_countdown(self, kind: str, seconds: int = 30) -> None:
        """Sleep or shut down after a countdown that can be cancelled (the choice is used up once)."""
        self.after_var.set("none")
        if core.power_command(kind) is None:
            return
        self._power_win = PowerDialog(self, kind, seconds)
        self._power_win.show()

    def snapshot(self) -> dict:
        return {"mode": self.mode_key(), "out": Path(self.out_var.get() or DEFAULT_OUT).expanduser(),
                "subs": self.subs_var.get(), "thumb": self.thumb_var.get(), "tags": self.tags_var.get(),
                "archive": False,                      # "skip already downloaded" is decided by add_urls (History)
                "cookies": self.cookies(), "uploader": self.uploader_var.get(),
                "single": self.single_var.get(), "sponsor": self.sponsor_var.get(),
                "also": "" if self.also_var.get() == ALSO_AUDIO_NONE else self.also_var.get(),
                "limit": self.limit_rate(), "sub_langs": self.sub_langs_var.get().strip() or "en,de",
                "name": self.name_var.get().strip(), "proxy": self.proxy_var.get().strip(),
                "compat": self.compat_var.get(),
                "args": self.args_var.get().strip(), "chapters": self.chapters_var.get(),
                "format": "", "section": "", "exact": False, "split": False, "no_live": False}

    def _launch(self, item: Item) -> None:
        opts = self.snapshot()
        opts["out"] = self.group_out_dir(item, opts["out"])
        free = core.free_space(opts["out"])
        if free is not None and free < core.MIN_DISK:          # nothing to write to: say so instead of failing oddly
            item.status, item.error, item.retry_at = "failed", "No space left on device", 0.0
            self.batch["bad"] += 1
            self.batch_ids.add(item.id)
            self.view.touch(item)
            return
        ov = item.overrides                    # what was changed for this item wins
        for key in ("mode", "format", "section", "exact", "split", "chapters", "name", "subs", "no_live"):
            if key in ov:
                opts[key] = ov[key]
        if ov.get("extra"):
            opts["args"] = (opts["args"] + " " + ov["extra"]).strip()
        if item.interrupted:
            self._repair_partial(item)
        item.status, item.mode = "downloading", opts["mode"]
        if not item.dests:                     # fresh start; with partial data yt-dlp continues and reports real progress
            item.pct = 0.0
        item.speed = item.eta = item.size = item.error = ""
        item.retry_at, item.resumed, item.pause_requested = 0.0, False, False
        self.batch_ids.add(item.id)
        self.view.touch(item)
        threading.Thread(target=self._download_worker, args=(item, opts), daemon=True).start()

    def _repair_partial(self, item: Item) -> None:
        """The last run ended uncleanly: fetch the end of the partial files again instead of trusting it."""
        item.interrupted = False
        cut = core.trim_partial_tail(item.dests)
        if cut:
            self.log(f"[{shorten(item.title, 28)}] Interrupted earlier - re-fetching the last "
                     f"{fmt_size(cut)} of the partial file to be safe.")

    def _download_worker(self, item: Item, o: dict) -> None:
        audio = o["mode"] in AUDIO_MODES
        try:
            extra = shlex.split(o["args"])
        except ValueError:
            extra = None

        def arguments(cover: bool = True) -> list[str]:
            return core.build_args(o["mode"], o["out"], subs=o["subs"], thumb=o["thumb"], archive=o["archive"],
                                   cookies_browser=o["cookies"], sort_by_uploader=o["uploader"],
                                   no_playlist=o["single"], also_audio=o["also"], limit_rate=o["limit"],
                                   sponsorblock=o["sponsor"], sub_langs=o["sub_langs"], format_override=o["format"],
                                   section=o["section"], exact_cut=o["exact"], embed_chapters=o["chapters"],
                                   compat=o["compat"], split_chapters=o["split"], proxy=o["proxy"],
                                   name_template=o["name"], tags=o["tags"], album=item.album, cover=cover,
                                   no_live=o["no_live"], extra=extra)

        def without_cover() -> list[str] | None:
            """A picture that cannot be converted or embedded must not cost the song: once more without it."""
            if not (audio and o["tags"] and core.COVER_ERROR_RE.search(item.error)):
                return None
            self.log(f"[{shorten(item.title, 28)}] The cover did not work out - downloading without it.")
            item.error, state["error_open"] = "", False
            again = core.prepare_command(arguments(cover=False), self.log)
            return again[1] if again else None

        found: dict = {}
        state = {"skipped": False, "last": 0.0, "error_open": False}

        def refresh_card() -> None:
            if not item.removed:
                self.view.touch(item)
                self._update_title()

        def on_line(line: str) -> None:
            prog = core.parse_progress(line)
            if prog:
                item.pct, item.size = prog["pct"], prog["size"] or item.size
                item.speed, item.eta = prog["speed"], prog["eta"]
                now = time.monotonic()
                if now - state["last"] > 0.15 or prog["pct"] >= 100:
                    state["last"] = now
                    self.ui(refresh_card)
                return
            core.track_output_file(found, line, audio)
            dest = core.DEST_RE.match(line.strip())
            if dest:
                if dest.group("path") not in item.dests:
                    item.dests.append(dest.group("path"))
                    self.ui(self._schedule_queue_save)
                if item.title == item.url:
                    item.title = core.INTERMEDIATE_RE.sub("", Path(dest.group("path")).name)
                    self.ui(refresh_card)
            if core.RESUME_RE.search(line):
                item.resumed = True
                self.ui(refresh_card)
            if core.ARCHIVED_RE.search(line):
                state["skipped"] = True
            if core.FILTERED_RE.search(line):
                state["skipped"] = item.live = True
            if line.startswith("ERROR"):
                item.error = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", line).strip()
                state["error_open"] = not item.error           # yt-dlp sometimes puts the message on the next line
            elif line.strip() and (state.get("error_open") or ("giving up after" in line.lower() and not item.error)):
                item.error = re.sub(r"^\[[^\]]+\]\s*", "", line.strip())
                state["error_open"] = False
            self.log(f"[{shorten(item.title, 28)}] {line}" if line.strip() else "")

        rc = 1
        try:
            prepared = core.prepare_command(arguments(), self.log) if extra is not None else None
            if extra is None:
                item.error = "Unbalanced quotes in the extra yt-dlp arguments"
            elif prepared is None:
                item.error = "yt-dlp is not available (offline?)"
            else:
                base, args = prepared
                rc = core.download_one(base, args, item.url, o["out"], on_line, item.stop,
                                       clean_intermediates=bool(o["also"]) and not audio, second_try=without_cover)
        except Exception as e:                 # never leave a card stuck on "downloading"
            item.error = str(e)
            self.log(f"ERROR: {e}")
        path = core.output_file(found)
        self.ui(lambda: self._download_done(item, rc, path, state["skipped"]))

    def _download_done(self, item: Item, rc: int, path: str, skipped: bool) -> None:
        if item.removed:
            self.pump()
            return
        item.path = path
        if rc == 0:
            item.pct = 100.0
            if skipped and not path:
                item.status = "skipped"
            else:
                item.status = "done"
                try:
                    item.size = fmt_size(Path(path).stat().st_size)
                except OSError:
                    item.size = item.size.lstrip("~")
                self._add_history(item)
                self._subscription_file(item)
            self.batch["ok"] += 1
            item.retries = 0
        elif rc == -1:
            item.status = "paused" if item.pause_requested else "cancelled"
            item.pause_requested = False
        else:
            delay = self._auto_retry_delay(item)
            if delay is None:
                item.status = "failed"
                self.batch["bad"] += 1
            else:                              # network trouble: wait a little, then continue where it stopped
                item.status = "queued"
                item.retry_at = time.time() + delay
                self.log(f"[{shorten(item.title, 28)}] Network problem - retrying in {delay} s "
                         f"(attempt {item.retries} of {len(core.AUTO_RETRY_DELAYS)}).")
                self._ensure_retry_tick()
        self.view.touch(item)
        self.pump()

    def _auto_retry_delay(self, item: Item) -> "int | None":
        """Seconds until the next automatic retry, or None if the error is not worth one (or they are used up)."""
        if not core.is_transient_error(item.error) or item.retries >= len(core.AUTO_RETRY_DELAYS):
            return None
        delay = core.AUTO_RETRY_DELAYS[item.retries]
        item.retries += 1
        return delay

    # ------------------------------------------------------------ state display

    def status_counts(self) -> dict:
        counts = {s: 0 for s in STATUS_ORDER}
        for it in self.items:
            counts[it.status] += 1
        return counts

    def total_speed(self) -> float:
        return sum(core.parse_speed(it.speed) for it in self.items if it.status == "downloading")

    def update_state(self) -> None:
        counts, speed = self.status_counts(), self.total_speed()
        self.summary.set_options(core.summary_options(counts, speed))
        self.tabbar.setTabText(0, tr("Queue") + (f" ({len(self.items)})" if self.items else ""))

        startable = counts["queued"] + counts["paused"]
        self.start_btn.setEnabled(bool(startable) and not self.tools_busy)
        self.start_btn.setText(tr("Resume all" if counts["paused"] else "Download all")
                               + (f" ({startable})" if startable else ""))
        self.clear_btn.setVisible(any(it.finished for it in self.items))
        self._show_queue_tools()
        self.stop_btn.setVisible(bool(counts["downloading"] or self.running))
        self._update_empty()
        self._update_title()
        self.schedule_formats()
        if self.restored:                      # not before the old queue is back, or it would be overwritten
            self._schedule_queue_save()

    def _update_title(self) -> None:
        """While downloading, the window title shows the overall progress (visible in the task bar / Dock)."""
        batch = [it for it in self.items if it.id in self.batch_ids and it.status != "cancelled"]
        percent = None
        if self.running and batch:
            done = sum(100.0 if it.status in ("done", "skipped", "failed") else it.pct for it in batch)
            percent = int(done / len(batch))
            title = f"{done / len(batch):.0f}%  ·  {self.base_title}"
        else:
            title = self.base_title
        if self.windowTitle() != title:
            self.setWindowTitle(title)
            if self.tray is not None:
                self.tray.set_title(title)
        if percent != self.icon_percent:
            self._show_icon_progress(percent)

    def _show_icon_progress(self, percent: "int | None") -> None:
        """The icon in the Dock / task bar (and in the tray) carries a progress bar while downloads run."""
        self.icon_percent = percent
        icon = theme.app_icon(percent)
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)        # the Dock icon on a Mac
        if self.tray is not None and not IS_MAC and getattr(self.tray, "icon", None) is not None \
                and hasattr(self.tray.icon, "setIcon"):
            self.tray.icon.setIcon(icon)                   # (a Mac's menu-bar icon stays a plain glyph)

    # ------------------------------------------------------------ queue on disk, clipboard watcher

    def _schedule_queue_save(self) -> None:
        if not self.save_timer.isActive():
            self.save_timer.start()

    def _save_queue(self) -> None:
        """Keep everything that is not finished successfully, so a restart does not lose the queue."""
        self.save_timer.stop()
        keep = []
        for it in self.items:
            if it.status in ("done", "skipped"):
                continue
            # a download that is running when this is written counts as interrupted if the app never gets to
            # save it as paused (crash, power loss): the next start repairs its partial files before resuming
            status = "paused" if it.status in ("downloading", "paused") else (
                it.status if it.status in ("failed", "cancelled") else "queued")
            keep.append({"url": it.url, "title": it.title, "uploader": it.uploader, "duration": it.duration,
                         "thumb_url": it.thumb_url, "overrides": it.overrides, "status": status,
                         "pct": it.pct, "size": it.size, "dests": it.dests, "added_mode": it.added_mode,
                         "heights": it.heights, "sizes": it.sizes, "album": it.album,
                         "group": self.groups[it.group].to_dict() if it.group in self.groups else None,
                         "interrupted": it.status == "downloading" or it.interrupted})
        core.save_queue(keep)

    def _restore_queue(self) -> None:
        no_playlist, cookies = self.single_var.get(), self.cookies()
        for d in core.load_queue():
            item = Item(d["url"])
            item.title = d.get("title") or item.url
            item.uploader = d.get("uploader") or ""
            item.duration = d.get("duration")
            item.thumb_url = d.get("thumb_url") or ""
            item.overrides = d.get("overrides") if isinstance(d.get("overrides"), dict) else {}
            item.status = d.get("status") if d.get("status") in ("failed", "cancelled", "paused") else "queued"
            item.pct = float(d.get("pct") or 0)
            item.size = str(d.get("size") or "")
            item.dests = [str(x) for x in d.get("dests") or []]
            item.interrupted = bool(d.get("interrupted"))
            item.added_mode = d.get("added_mode") or self.mode_key()
            group = Group.from_dict(d.get("group"))
            if group is not None:
                self.groups.setdefault(group.id, group)
                item.group = group.id
            item.heights = [int(h) for h in d.get("heights") or [] if isinstance(h, (int, float))]
            item.sizes = d.get("sizes") if isinstance(d.get("sizes"), dict) else {}
            item.album = d.get("album") if isinstance(d.get("album"), dict) else {}
            if item.title == item.url and item.status == "queued":       # never got its preview
                item.status = "fetching"
                self.jobs.submit(0, self._info_job, item, no_playlist, cookies)
            self.items.append(item)
        self.restored = True
        if self.items:
            self.log(f"{len(self.items)} item(s) restored from the last session.")
        self._items_changed()
        paused = sum(1 for it in self.items if it.status == "paused")
        if paused:
            self.set_notice("restore", f"{paused} download{'s were' if paused > 1 else ' was'} paused when the app "
                                       "was closed. They continue where they stopped.",
                            actions=[("Resume all", lambda: (self.clear_notice("restore"), self.start_all()))])

    def _clip_watch_toggled(self) -> None:
        """While enabled in the settings, every new link copied anywhere is added to the queue. While it is off,
        the clipboard is not touched at all."""
        self.watch_last = None                 # what is in the clipboard right now is not "new"
        if self.clip_watch_var.get():
            self._watch_clipboard()
            self.clip_timer.start()
        else:
            self.clip_timer.stop()

    def _watch_clipboard(self) -> None:
        if self.clip_watch_var.get():
            self._clipboard_async(self._clipboard_polled)

    def _clipboard_polled(self, text: str) -> None:
        clip = text.strip()
        if self.watch_last is None:
            self.watch_last = clip
        elif clip != self.watch_last:
            self.watch_last = clip
            if self.clip_watch_var.get() and core.looks_like_url(clip) and not any(it.url == clip for it in self.items):
                self.add_urls([clip])

    # ------------------------------------------------------------ freeze detector

    def _start_stall_watch(self) -> None:
        """Notes in the Log when the window stops answering and where it was stuck. A helper thread notices that
        the window's heartbeat stopped and looks at what its thread is doing at that moment."""
        main_id = threading.get_ident()
        state = {"beat": time.monotonic(), "since": 0.0, "stack": ""}

        def beat() -> None:
            now = time.monotonic()
            if state["stack"]:
                self.log(f"Note: the window did not answer for {now - state['since']:.1f} s, busy in: {state['stack']}")
                state["stack"] = ""
            state["beat"] = now

        def watch() -> None:
            while not self._closing:
                time.sleep(min(0.5, self.STALL_SECONDS / 3))
                if not state["stack"] and time.monotonic() - state["beat"] > self.STALL_SECONDS:
                    frame = sys._current_frames().get(main_id)
                    if frame is not None:
                        steps = traceback.extract_stack(frame)[-5:]
                        state["since"] = state["beat"]
                        state["stack"] = " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}"
                                                    for f in reversed(steps))
        self.beat_timer = QTimer(self)
        self.beat_timer.setInterval(200)
        self.beat_timer.timeout.connect(beat)
        self.beat_timer.start()
        threading.Thread(target=watch, daemon=True, name="stall-watch").start()

    # ------------------------------------------------------------ history

    def _add_history(self, item: Item) -> None:
        self.history.append({"title": item.title, "url": item.url, "path": item.path, "mode": item.mode,
                             "time": time.time(), "uploader": item.uploader,
                             "group": self.groups[item.group].title if item.group in self.groups else ""})
        core.save_history(self.history)
        self.refresh_history()

    def refresh_history(self) -> None:
        self.hist.clear()
        needle = self.hist_filter.get().strip().lower()
        grey = QColor(COLORS[self.theme]["muted"])
        shown = 0
        for i in range(len(self.history) - 1, -1, -1):
            h = self.history[i]
            if needle and needle not in f"{h.get('title', '')} {h.get('url', '')} {h.get('group', '')}".lower():
                continue
            missing = bool(h.get("path")) and not Path(h["path"]).exists()
            row = HistoryRow([h.get("title", ""), core.mode_label(h.get("mode", "")),
                              core.humanize_when(h.get("time", 0)), tr("missing") if missing else "✓"])
            row.setData(0, Qt.UserRole, i)
            row.setData(2, HistoryRow.KEY, float(h.get("time") or 0))
            row.setData(3, HistoryRow.KEY, 1 if missing else 0)
            row.setToolTip(0, "\n".join(x for x in (h.get("group", ""), h.get("url", "")) if x))
            if missing:
                for col in range(4):
                    row.setForeground(col, grey)
            self.hist.addTopLevelItem(row)
            shown += 1
        total = len(self.history)
        self.hist_count.setText((tr("{shown} of {total}", shown=shown, total=total) if needle
                                 else tr("{total} downloads", total=total)) if total else "")

    def history_rows(self) -> list[list[str]]:
        """What the History list shows, row by row."""
        return [[self.hist.topLevelItem(i).text(c) for c in range(4)] for i in range(self.hist.topLevelItemCount())]

    def select_history(self, rows: list[int]) -> None:
        self.hist.clearSelection()
        for i in rows:
            self.hist.topLevelItem(i).setSelected(True)

    def _selected_history_ids(self) -> list[int]:
        return [row.data(0, Qt.UserRole) for row in self.hist.selectedItems()]

    def _selected_history(self) -> list[dict]:
        return [self.history[i] for i in self._selected_history_ids()]

    def build_hist_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction(tr("Open file"), self.hist_open)
        menu.addAction(tr("Show in folder"), self.hist_reveal)
        menu.addSeparator()
        menu.addAction(tr("Copy link"), self.hist_copy)
        menu.addAction(tr("Download again"), self.hist_again)
        menu.addSeparator()
        menu.addAction(tr("Remove from history"), self.hist_remove)
        return menu

    def _hist_menu(self, pos) -> None:
        if self.hist.selectedItems():
            self.build_hist_menu().exec(self.hist.viewport().mapToGlobal(pos))

    def hist_open(self) -> None:
        for h in self._selected_history()[:1]:
            if h.get("path") and Path(h["path"]).exists():
                core.open_path(Path(h["path"]))
            else:
                self.toast("The file is no longer at its old location")

    def hist_reveal(self) -> None:
        for h in self._selected_history()[:1]:
            if h.get("path"):
                core.reveal_file(Path(h["path"]))

    def hist_copy(self) -> None:
        urls = [h["url"] for h in self._selected_history() if h.get("url")]
        if urls:
            self.set_clipboard("\n".join(urls))
            self.toast("Link copied" if len(urls) == 1 else f"{len(urls)} links copied")

    def hist_again(self) -> None:
        self.add_urls([h["url"] for h in self._selected_history() if h.get("url")], again=True)

    def hist_remove(self) -> None:
        drop = set(self._selected_history_ids())
        self.history = [h for i, h in enumerate(self.history) if i not in drop]
        core.save_history(self.history)
        self.refresh_history()

    def hist_clear(self) -> None:
        if self.history and self.ask("History", "Remove all entries from the history?\n"
                                                "(Downloaded files are not touched.)"):
            self.history = []
            core.save_history(self.history)
            self.refresh_history()

    # ------------------------------------------------------------ log

    def log(self, msg: str) -> None:
        def _append() -> None:
            line = str(msg)
            self.log_lines.append(line)
            needle = self.log_filter.get().strip().lower()
            if needle and needle not in line.lower():
                return
            bar = self.log_box.verticalScrollBar()
            at_end = bar.value() >= bar.maximum() - 2                  # do not yank the view while reading
            self.log_box.appendPlainText(line)
            if at_end:
                bar.setValue(bar.maximum())
        self.ui(_append)

    def log_text(self) -> str:
        return self.log_box.toPlainText()

    def _refilter_log(self) -> None:
        needle = self.log_filter.get().strip().lower()
        self.log_box.setPlainText("\n".join(ln for ln in self.log_lines if not needle or needle in ln.lower()))
        bar = self.log_box.verticalScrollBar()
        bar.setValue(bar.maximum())

    def copy_log(self) -> None:
        needle = self.log_filter.get().strip().lower()
        self.set_clipboard("\n".join(ln for ln in self.log_lines if not needle or needle in ln.lower()))
        self.toast("Log copied to the clipboard")

    def clear_log(self) -> None:
        self.log_lines.clear()
        self._refilter_log()

    # ------------------------------------------------------------ menu bar

    def _build_menu(self) -> None:
        """Native menu bar: at the top of the screen on macOS, inside the window on Windows/Linux."""
        bar = self.menuBar()
        self.menu_actions: dict[str, QAction] = {}

        def submenu(parent, text: str) -> QMenu:
            menu = parent.addMenu(tr(text))
            self.menu_texts.append((menu, text))
            return menu

        def add(menu: QMenu, text: str, fn, shortcut=None, role=None) -> QAction:
            action = QAction(tr(text), self)
            action.triggered.connect(lambda _=False: fn())
            if shortcut is not None:
                action.setShortcut(QKeySequence(shortcut))
            if role is not None:
                action.setMenuRole(role)
            menu.addAction(action)
            self.menu_actions[text] = action
            self.menu_texts.append((action, text))
            return action

        def radio(menu: QMenu, var: Var, entries, after=None) -> None:
            group = QActionGroup(self)
            actions = {}
            for text, value in entries:
                action = QAction(tr(text), self, checkable=True)
                action.setMenuRole(QAction.NoRole)
                group.addAction(action)
                menu.addAction(action)
                actions[value] = action
                action.triggered.connect(lambda _=False, value=value: (var.set(value), after() if after else None))
                self.menu_actions[text] = action
                self.menu_texts.append((action, text))

            def show() -> None:
                if var.get() in actions:
                    actions[var.get()].setChecked(True)
            show()
            var.watch(show)

        m = submenu(bar, "&File")
        add(m, "Paste links", self._on_global_paste_menu)
        add(m, "Import list …", self.on_import, QKeySequence.Open)
        m.addSeparator()
        add(m, "Open download folder", self.open_out_folder, "Ctrl+Shift+O")
        m.addSeparator()
        add(m, "Quit", self.on_close, QKeySequence.Quit, QAction.QuitRole)

        m = submenu(bar, "&Queue")
        add(m, "Download / resume all", self.start_all, "Ctrl+Return")
        add(m, "Pause all", self.pause_all, "Ctrl+.")
        add(m, "Cancel running", self.cancel_running)
        add(m, "Retry failed", self.retry_failed)
        m.addSeparator()
        add(m, "Select all", self.select_all)
        add(m, "Remove selected", self.key_remove)
        add(m, "Move up", lambda: self.move_selected(-1))
        add(m, "Move down", lambda: self.move_selected(1))
        m.addSeparator()
        sort = submenu(m, "Sort by")
        for name in self.SORT_KEYS:
            add(sort, name, lambda name=name: self.sort_queue(name), role=QAction.NoRole)
        add(m, "Search …", self.focus_search, QKeySequence.Find)
        m.addSeparator()
        add(m, "Start at a set time …", self.schedule_start)
        radio(submenu(m, "When the queue is done"), self.after_var,
              (("Do nothing", "none"), ("Put the computer to sleep", "sleep"), ("Shut the computer down", "shutdown")))
        m.addSeparator()
        add(m, "Clear finished", self.clear_finished)

        m = submenu(bar, "&View")
        radio(m, self.theme_mode, (("Follow system theme", "system"), ("Light theme", "light"),
                                   ("Dark theme", "dark")), after=self.set_theme_mode)
        m.addSeparator()
        add(m, "Settings …", self.open_settings, QKeySequence.Preferences, QAction.PreferencesRole)
        for i, name in enumerate(("Queue", "History", "Log")):
            add(m, f"Show {name}", lambda i=i: self.select_tab(i), f"Ctrl+{i + 1}")

        m = submenu(bar, "&Tools")
        add(m, "Subscriptions …", self.open_subscriptions)
        m.addSeparator()
        add(m, "Update yt-dlp", self.on_update_ytdlp)
        add(m, "Get ffmpeg tools (ffmpeg + ffprobe) …", self.get_ffmpeg_tools)
        add(m, f"Check for {APP_NAME} updates …", self.check_app_update_manually, role=QAction.NoRole)
        m.addSeparator()
        add(m, "Open settings folder", lambda: core.open_folder(core.data_dir()), role=QAction.NoRole)

        m = submenu(bar, "&Help")
        add(m, "Project page", lambda: webbrowser.open(f"https://github.com/{core.REPO}"))
        add(m, "Report a problem", lambda: webbrowser.open(f"https://github.com/{core.REPO}/issues"))
        m.addSeparator()
        add(m, f"About {APP_NAME}", self.show_about, role=QAction.AboutRole)

    def focus_search(self) -> None:
        self.select_tab(0)
        self._search_asked = True              # until it is left empty again
        self._show_queue_tools()
        self.queue_search.setFocus()
        self.queue_search.selectAll()

    def menu_titles(self) -> dict[str, list[str]]:
        """The entries of the menu bar, per menu (separators left out)."""
        out = {}
        for top in self.menuBar().actions():
            menu = top.menu()
            out[top.text().replace("&", "")] = [a.text() for a in menu.actions() if not a.isSeparator()]
        return out

    def open_out_folder(self) -> None:
        core.open_folder(Path(self.out_var.get() or DEFAULT_OUT))

    def show_about(self) -> None:
        self.about_win = AboutDialog(self)
        self.about_win.show()

    # ------------------------------------------------------------ in the background

    def _setup_background(self, start_hidden: bool, use_tray: bool) -> None:
        if use_tray:
            tray = Tray(self)
            if tray.start():
                self.tray = tray
            elif os.name == "nt" or not IS_MAC:
                self.log("Note: this desktop shows no notification-area icons; closing the window "
                         + ("quits the program." if os.name == "nt" else "minimizes it."))
        self._sync_login()
        if IS_MAC:
            QApplication.instance().applicationStateChanged.connect(self._app_state_changed)
        if start_hidden and self._can_hide():
            self._quiet_until = time.monotonic() + self.QUIET_START
            self.hide_window(quietly=True)
        else:
            self.show()

    QUIET_START = 45.0                         # seconds after a start at login in which the Mac may activate us

    def _app_state_changed(self, state) -> None:
        """Mac: a click on the Dock icon while the window is hidden brings it back. Being started activates the
        program as well - at login that can take a while - and that must not open the window of a program that
        was asked to start out of sight: the first activation after such a start is not a click."""
        if state != Qt.ApplicationActive or self.isVisible() or self._closing:
            return
        if self._quiet_until:
            started_quietly = time.monotonic() < self._quiet_until
            self._quiet_until = 0.0
            if started_quietly:
                return
        if time.monotonic() - self._hidden_since > 1.0:                    # (hiding the window is not a click either)
            self.show_window()

    def _sync_login(self) -> None:
        """Make the system's 'start with the computer' entry match the setting (and repair a stale one). The very
        first start of an installed program turns it on - once, with a note - but a run from the source never
        registers itself."""
        first = "launch_at_login" not in self.cfg
        if first and not getattr(sys, "frozen", False):
            return
        want = self.login_var.get()
        if want or core.autostart_enabled():
            core.set_autostart(want)
        if first:
            core.save_settings({"launch_at_login": want})
            if want:
                self.set_notice("background", f"{APP_NAME} now starts with your computer and keeps running when you "
                                              "close the window. You can change that in the settings.",
                                actions=[("Settings", self.open_settings)])

    def _login_changed(self) -> None:
        if self._login_busy:
            return
        want = self.login_var.get()
        if core.set_autostart(want):
            core.save_settings({"launch_at_login": want})
            return
        self._login_busy = True
        self.login_var.set(not want)
        self._login_busy = False
        self.toast("The system did not allow changing this")

    def _can_hide(self) -> bool:
        """Can the window go out of sight and come back? With the tray icon, or through the Dock on a Mac; a
        Linux desktop without tray icons gets a minimized window. Windows without a tray icon: no."""
        return self.tray is not None or os.name != "nt"

    def hide_window(self, quietly: bool = False) -> None:
        self._hidden_since = time.monotonic()
        if self.tray is not None or IS_MAC:
            self.hide()
        else:
            self.showMinimized()
        if not quietly and self.tray is not None and not self.cfg.get("background_hint"):
            self.cfg["background_hint"] = True
            core.save_settings({"background_hint": True})
            self.tray.notify(f"{APP_NAME} keeps running here. Click the icon to open it, right-click to quit.")

    def show_window(self) -> None:
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        if self._quitting:
            event.accept()
            return
        event.ignore()
        self.on_window_close()

    def on_window_close(self) -> None:
        """The close button: keep running in the background, or quit - as chosen in the settings."""
        if self.close_var.get() == "background" and self._can_hide():
            self.hide_window()
        else:
            self.on_close()

    def tell(self, text: str) -> None:
        """Say something where the user is looking: in the window, or as a notification while it is hidden."""
        if self.out_of_sight() and self.tray is not None:
            self.tray.notify(text)
        else:
            self.toast(text)

    def tray_paste(self) -> None:
        """'Add link from clipboard' in the tray menu: works without opening the window."""
        urls = core.extract_urls(self._clipboard())
        if not urls:
            self.tell("There is no link in the clipboard")
            return
        result = self.add_urls(urls)
        if self.out_of_sight() and self.tray is not None:
            self.tray.notify("Added to the download list" if result["added"] else "Already in the download list")

    def tray_update(self) -> None:
        """The update entry of the tray menu: show the update that was found, or look for one."""
        if self.found_update:
            self.show_window()
            self.show_app_update(self.found_update)
            self.select_tab(0)
        else:
            self.check_app_update_manually()

    def recent_files(self, limit: int) -> list[dict]:
        """The newest downloads whose files are still there, each file once."""
        out, seen = [], set()
        for h in reversed(self.history):
            path = h.get("path")
            if path and path not in seen and Path(path).exists():
                seen.add(path)
                out.append(h)
                if len(out) == limit:
                    break
        return out

    def reveal_in_queue(self, item: Item) -> None:
        """Bring an item's card into view and select it (unfolding its group, dropping a search that hides it)."""
        if item not in self.items:
            return
        self.select_tab(0)
        group = self.groups.get(item.group)
        if group is not None and group.collapsed:
            group.collapsed = False
        if item not in self.shown_items():
            self.queue_filter.set("")
        self.selected, self.anchor, self.cursor = {item.id}, item.id, item.id
        self._items_changed()
        self.view.scroll_to(item)

    def quit_from_tray(self) -> None:
        if any(it.status == "downloading" for it in self.items):
            self.show_window()                 # the question about running downloads needs a window
        self.on_close()

    def on_close(self, ask: bool = True) -> None:
        """Quit: ask first while downloads run (not when an installer needs the program gone), and stop their
        yt-dlp/ffmpeg processes."""
        running = [it for it in self.items if it.status == "downloading"]
        if running and ask and not self.ask(
                "Quit", f"{len(running)} download(s) are still running. Pause them and quit?\n"
                        "They continue where they stopped the next time you start the app."):
            return
        self.running = False
        self._closing = True
        if self.bridge is not None:
            self.bridge.stop()
        if self.tray is not None:
            self.tray.stop()
        if self.instance is not None:
            self.instance.release()
        for it in running:
            it.status, it.interrupted = "paused", False    # saved as paused - a clean stop, nothing to repair
            it.pause_requested = True
            it.stop.set()                                   # the watcher threads kill the process trees
        self._save_queue()
        if self.isVisible() and not self.isMinimized() and not self.isMaximized():
            core.save_settings({"size": f"{self.width()}x{self.height()}"})
        self._quitting = True
        self.hide()
        QTimer.singleShot(800 if running else 0, QApplication.instance().quit)

    # ------------------------------------------------------------ tools & updates

    def set_tools_busy(self, busy: bool, text: str = "") -> None:
        self.tools_busy = busy
        if busy:
            self.set_notice("setup", text, busy=True, dismiss=False)
        else:
            self.clear_notice("setup")
        self.update_state()
        if not busy:
            self.pump()

    def _startup_tools(self) -> None:
        """Fetch missing tools, otherwise check for a yt-dlp update once a day (YouTube changes often;
        an outdated yt-dlp is the most common reason downloads fail)."""
        missing = core.find_ytdlp() is None or core.find_js_runtime() is None
        update_due = (core.managed_ytdlp().exists()
                      and time.time() - float(self.cfg.get("last_update", 0)) > core.UPDATE_INTERVAL)
        if not (missing or update_due):
            self.tools_ready.set()
            return
        if core.find_ytdlp() is not None:
            self.tools_ready.set()             # usable already - only deno or an update is pending
        self.setup_error = ""
        self.clear_notice("setup-error")
        self.set_tools_busy(True, "Setting up: downloading yt-dlp (first start only) …" if missing
                            else "Checking for yt-dlp updates …")

        def work():
            ok = True
            try:
                if missing:
                    core.ensure_tools(self.log)
                    ok = core.find_ytdlp() is not None
                else:
                    ok = core.update_ytdlp(self.log)
                if ok:
                    core.save_settings({"last_update": time.time()})
            finally:
                def done():
                    self.tools_ready.set()
                    self.set_tools_busy(False)
                    if missing and core.find_ytdlp() is None:
                        self.setup_error = "Could not download yt-dlp. Check your internet connection."
                        self.set_notice("setup-error", self.setup_error, dismiss=False,
                                        actions=[("Try again", self._startup_tools)])
                self.ui(done)

        threading.Thread(target=work, daemon=True).start()

    def on_update_ytdlp(self, after=None) -> None:
        if self.tools_busy or any(it.status == "downloading" for it in self.items):
            self.toast("Please wait until the current downloads have finished")
            return
        self.set_tools_busy(True, "Updating yt-dlp …")

        def work():
            try:
                if core.update_ytdlp(self.log):
                    core.save_settings({"last_update": time.time()})
                if core.find_js_runtime() is None:
                    core.install_deno(self.log)
            finally:
                def done():
                    self.set_tools_busy(False)
                    self.toast("yt-dlp is up to date")
                    if after is not None:
                        after()
                self.ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _offer_installer(self) -> None:
        """The single-file program says once that there is an installed kind now (it starts much faster)."""
        url = core.installer_offer()
        if not url or self.cfg.get("installer_hint"):
            return
        self.cfg["installer_hint"] = True
        core.save_settings({"installer_hint": True})
        what = "an installer" if core.IS_WINDOWS else "an AppImage"
        self.set_notice("installer", f"New: {APP_NAME} is available as {what}. It starts much faster than this "
                                     "single-file version; your settings, queue and history are kept.",
                        actions=[("Download it", lambda: webbrowser.open(url))])

    def _check_app_update(self) -> None:       # newer release on GitHub? (silent if not)
        found = core.check_app_update()
        if found:
            self.ui(lambda: self.show_app_update(found))

    def check_app_update_manually(self) -> None:
        def work():
            found = core.check_app_update()
            if found:
                self.ui(lambda: (self.show_window(), self.show_app_update(found), self.select_tab(0)))
            else:
                self.ui(lambda: self.tell(f"{APP_NAME} is up to date" if core.__version__ != "dev"
                                           else "Development version - the update check is disabled"))
        threading.Thread(target=work, daemon=True).start()

    def show_app_update(self, update: dict) -> None:
        self.found_update = update
        actions = [("What's new", lambda: self.show_whats_new(update)),
                   ("Release page", lambda: webbrowser.open(update["page"]))]
        if core.can_self_update() and update["asset_url"]:
            actions.insert(0, ("Update now", lambda: self.run_self_update(update)))
        self.set_notice("update", f"A new version of {APP_NAME} is available: v{update['version']}",
                        actions=actions)
        self.log(f"New version available: v{update['version']}  ->  {update['page']}")

    def show_whats_new(self, update: dict) -> None:
        text = core.release_notes_text(update.get("notes", ""))
        self.info(f"What's new in {update['version']}", text or "See the release page for the details.")

    def run_self_update(self, update: dict) -> None:
        if any(it.status == "downloading" for it in self.items) or self.tools_busy:
            self.toast("Please wait until the current downloads have finished (or cancel them)")
            return
        self.set_tools_busy(True, f"Updating {APP_NAME} …")

        def work():
            done = core.install_app_update(update, self.log)

            def finish():
                if done:                       # the new version has already been started
                    self._save_queue()
                    self._closing = self._quitting = True
                    if self.tray is not None:
                        self.tray.stop()
                    if self.instance is not None:
                        self.instance.release()
                    QApplication.instance().quit()
                    return
                self.set_tools_busy(False)
                self.warn("Update failed", "The automatic update did not work (see the log).\n"
                                           "Use 'Release page' to download the new version manually.")
            self.ui(finish)

        threading.Thread(target=work, daemon=True).start()
