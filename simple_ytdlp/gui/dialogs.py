"""The windows next to the main one: settings, the options of one download, choosing the videos of a playlist,
About, and the countdown before the computer sleeps or shuts down."""
from __future__ import annotations

import platform
import shlex
import subprocess
import threading
import webbrowser

import PySide6
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QRadioButton, QSpinBox, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from .. import core
from ..i18n import LANGUAGES, tr
from .theme import COLORS, Binder, Switch, Var, current_theme, icon_pixmap, localize, muted, segments


def accent(button: QPushButton) -> QPushButton:
    button.setProperty("accent", True)
    button.setDefault(True)
    return button


def heading(text: str, delta: float = 2.0) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    font.setPointSizeF(font.pointSizeF() + delta)
    label.setFont(font)
    return label


class PlaylistDialog(QDialog):
    """Pick the videos of a playlist. An entry's "state" says what is known about it: what is new, missing or failed
    is ticked, what was downloaded before is not (unless again is set), and what is in the queue already cannot be
    added twice. After the window closes, .result is the chosen entries (or None)."""
    STATES = {"new": "", "done": "downloaded", "missing": "file is missing", "failed": "failed", "queued": "in the queue"}

    def __init__(self, parent, title: str, entries: list[dict], again: bool = False):
        super().__init__(parent)
        self.result = None
        self.entries = entries
        self.setWindowTitle("Select videos")
        self.resize(640, 540)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.addWidget(heading(core.shorten(title or "Playlist", 70)))
        self.states = [e.get("state") or "new" for e in entries]
        self.wanted = [state in ("new", "missing", "failed") or (again and state == "done") for state in self.states]
        self.known = any(state != "new" for state in self.states)
        self.hint = muted(QLabel(self._summary()))
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)
        self.list = QListWidget()
        self.list.setAccessibleName("Videos of the playlist")
        for i, e in enumerate(entries):
            dur = core.fmt_duration(e.get("duration"))
            state = self.states[i]
            row = QListWidgetItem(f"{i + 1}.  {e['title']}" + (f"   ({dur})" if dur else "")
                                  + (f"   ·  {tr(self.STATES[state])}" if state != "new" else ""))
            row.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsSelectable
                         | (Qt.NoItemFlags if state == "queued" else Qt.ItemIsEnabled))
            row.setCheckState(Qt.Checked if self.wanted[i] else Qt.Unchecked)
            row.setSizeHint(QSize(0, max(self.list.fontMetrics().height() + 8, 22)))
            if state in ("done", "queued"):
                row.setForeground(QColor(COLORS[current_theme()]["muted"]))
            self.list.addItem(row)
        self.list.itemChanged.connect(lambda _item: self._update_count())
        self.list.itemActivated.connect(self._flip)                # Enter / double click
        box.addWidget(self.list, 1)
        foot = QHBoxLayout()
        for text, value in (("All", True), ("Nothing", False)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, value=value: self.set_all(value))
            foot.addWidget(button)
        if self.known:
            missing = QPushButton("Only what is missing")
            missing.clicked.connect(self.set_missing)
            foot.addWidget(missing)
        foot.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        self.add_btn = accent(QPushButton())
        self.add_btn.clicked.connect(self.choose)
        foot.addWidget(self.add_btn)
        box.addLayout(foot)
        self._update_count()
        localize(self)
        first = next((i for i, on in enumerate(self.checked()) if on), 0)
        if first:                              # the new ones can be far down
            self.list.scrollToItem(self.list.item(first), QListWidget.PositionAtTop)

    def _summary(self) -> str:
        total = len(self.states)
        if not self.known:
            return f"{total} videos - untick the ones you do not want"
        parts = [tr("{new} of {total} videos are new", new=self.states.count("new"), total=total)]
        for state, text in (("done", "{n} downloaded already"), ("missing", "{n} whose file is missing"),
                            ("failed", "{n} failed"), ("queued", "{n} in the queue")):
            if state in self.states:
                parts.append(tr(text, n=self.states.count(state)))
        return "  ·  ".join(parts)

    def _flip(self, row: QListWidgetItem) -> None:
        if row.flags() & Qt.ItemIsEnabled:
            row.setCheckState(Qt.Unchecked if row.checkState() == Qt.Checked else Qt.Checked)

    def checked(self) -> list[bool]:
        return [self.list.item(i).checkState() == Qt.Checked for i in range(self.list.count())]

    def set_checked(self, i: int, value: bool) -> None:
        self.list.item(i).setCheckState(Qt.Checked if value and self.states[i] != "queued" else Qt.Unchecked)

    def set_all(self, value: bool) -> None:
        for i in range(self.list.count()):
            self.set_checked(i, value)

    def set_missing(self) -> None:
        """Tick what is not on the disk yet."""
        for i, state in enumerate(self.states):
            self.set_checked(i, state in ("new", "missing", "failed"))

    def _update_count(self) -> None:
        n = sum(self.checked())
        self.add_btn.setText(tr(f"Add {n} to queue"))
        self.add_btn.setEnabled(bool(n))

    def choose(self) -> None:
        self.result = [e for e, c in zip(self.entries, self.checked()) if c]
        self.accept()


class ItemDialog(QDialog):
    """Options of one queue item: format, time range, chapters and extra yt-dlp arguments.
    They are stored in item.overrides and win over the settings of the main window."""

    DEFAULT_MODE = "Default (as chosen in the main window)"
    SUBS = ("As in the settings", "Yes", "No")

    def __init__(self, app, item: core.Item):
        super().__init__(app)
        self.app, self.item = app, item
        o = item.overrides
        self.picked_format = o.get("format", "")
        self.rows: list[dict] = []
        self.bind = Binder()
        self.setWindowTitle("Download options")
        self.setMinimumWidth(620)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.addWidget(heading(core.shorten(item.title, 70)))
        hint = "  ·  ".join(x for x in (item.uploader, core.fmt_duration(item.duration)) if x)
        box.addWidget(muted(QLabel(hint)))
        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.setContentsMargins(0, 10, 0, 0)
        box.addLayout(form)

        self.modes = list(core.MODES)
        if core.valid_mode(o.get("mode")) and o["mode"] not in self.modes:     # a height picked on the card
            self.modes.insert(0, o["mode"])
        self.mode_var = Var(core.mode_label(o.get("mode", "")) or self.DEFAULT_MODE)
        form.addRow("Download as", self.bind.combo(self.mode_var, QComboBox(),
                                                   [self.DEFAULT_MODE, *[core.mode_label(k) for k in self.modes]]))

        line = QHBoxLayout()
        self.format_lbl = muted(QLabel())
        line.addWidget(self.format_lbl, 1)
        self.pick_btn = QPushButton("Choose …")
        self.pick_btn.clicked.connect(self.load_formats)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset_format)
        line.addWidget(self.pick_btn)
        line.addWidget(reset)
        form.addRow("Exact format", line)

        self.out_dir = o.get("out", "")         # a folder for this download alone ('' = where it would go anyway)
        place = QHBoxLayout()
        self.out_lbl = muted(QLabel())
        place.addWidget(self.out_lbl, 1)
        choose = QPushButton("Choose …")
        choose.clicked.connect(self.choose_folder)
        standard = QPushButton("Reset")
        standard.clicked.connect(lambda: self.set_folder(""))
        place.addWidget(choose)
        place.addWidget(standard)
        form.addRow("Save to", place)
        self.set_folder(self.out_dir)

        self.picker = QWidget()                 # the format list, shown on demand
        pick = QVBoxLayout(self.picker)
        pick.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["ID", "Resolution", "Type", "Codec", "Size", "Note"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setMinimumHeight(210)
        self.tree.itemSelectionChanged.connect(self._on_pick)
        pick.addWidget(self.tree)
        self.picker_msg = muted(QLabel("Pick one row, or a video-only row plus an audio-only row."))
        pick.addWidget(self.picker_msg)
        self.picker.hide()
        box.addWidget(self.picker)

        form2 = QFormLayout()
        form2.setVerticalSpacing(10)
        box.addLayout(form2)
        cut = QHBoxLayout()
        self.start_var, self.end_var = Var(o.get("start", "")), Var(o.get("end", ""))
        self.exact_var = Var(bool(o.get("exact", False)))
        for var, name in ((self.start_var, "Start"), (self.end_var, "End")):
            edit = self.bind.text(var, QLineEdit())
            edit.setFixedWidth(90)
            edit.setAccessibleName(f"{name} of the part")
            cut.addWidget(edit)
            if var is self.start_var:
                cut.addWidget(QLabel("to"))
        cut.addWidget(self.bind.check(self.exact_var, QCheckBox("Exact cut (slower, re-encodes)")))
        cut.addStretch(1)
        form2.addRow("Only this part", cut)
        form2.addRow("", muted(QLabel("Times like 90, 1:30 or 01:02:03; leave the end empty for 'until the end'.")))

        chap = QHBoxLayout()
        self.chap_var = Var(bool(o.get("chapters", app.chapters_var.get())))
        self.split_var = Var(bool(o.get("split", False)))
        self.subs_choice = Var({True: "Yes", False: "No"}.get(o.get("subs"), self.SUBS[0]))
        chap.addWidget(self.bind.check(self.chap_var, QCheckBox("Embed chapter markers")))
        chap.addWidget(self.bind.check(self.split_var, QCheckBox("One file per chapter")))
        chap.addStretch(1)
        form2.addRow("Chapters", chap)
        form2.addRow("Subtitles", self.bind.combo(self.subs_choice, QComboBox(), self.SUBS))
        self.extra_var = Var(o.get("extra", ""))
        form2.addRow("Extra arguments", self.bind.text(self.extra_var, QLineEdit()))
        form2.addRow("", muted(QLabel("Passed to yt-dlp for this item only, e.g. --write-info-json")))

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 12, 0, 0)
        to_all = QPushButton("Apply to all waiting")
        to_all.clicked.connect(lambda: self.apply(all_waiting=True))
        foot.addWidget(to_all)
        foot.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        ok = accent(QPushButton("OK"))
        ok.clicked.connect(lambda: self.apply())
        foot.addWidget(ok)
        box.addLayout(foot)
        self._show_format()

    # -- format picker
        localize(self)

    def _show_format(self) -> None:
        self.format_lbl.setText(self.picked_format or tr("Automatic"))

    def choose_folder(self) -> None:
        path = self.app.pick_folder(self.out_dir or self.app.out_var.get())
        if path:
            self.set_folder(path)

    def set_folder(self, path: str) -> None:
        self.out_dir = path
        usual = core.target_dir(self.app.out_var.get() or core.DEFAULT_OUT, core.Item(self.item.url),
                                self.app.groups.get(self.item.group))
        self.out_lbl.setText(core.tilde_path(path, 44) if path else tr("Standard") + f" ({core.tilde_path(usual, 36)})")

    def reset_format(self) -> None:
        self.picked_format = ""
        self.tree.clearSelection()
        self._show_format()

    def load_formats(self) -> None:
        self.picker.show()
        if self.rows:
            return
        self.pick_btn.setEnabled(False)
        self.picker_msg.setText(tr("Loading formats …"))
        cookies = self.app.cookies()

        def work():
            rows = core.fetch_formats(self.item.url, cookies_browser=cookies)
            self.app.ui(lambda: self._formats_loaded(rows))

        threading.Thread(target=work, daemon=True).start()

    def _formats_loaded(self, rows: list[dict] | None) -> None:
        if not self.isVisible():
            return
        self.pick_btn.setEnabled(True)
        if not rows:
            self.picker_msg.setText(tr("Could not read the formats of this link."))
            return
        self.rows = rows
        for r in rows:
            codec = "/".join(x for x in (r["vcodec"], r["acodec"]) if x)
            kind = "" if r["video"] and r["audio"] else ("video only" if r["video"] else "")
            note = "  ".join(x for x in (kind, r["note"], f"{r['fps']:g} fps" if r["fps"] > 30 else "") if x)
            row = QTreeWidgetItem([r["id"], r["res"], r["ext"], codec,
                                   core.fmt_size(r["size"]) if r["size"] else "", note])
            row.setData(0, Qt.UserRole, r["id"])
            self.tree.addTopLevelItem(row)
        for col in range(5):
            self.tree.resizeColumnToContents(col)
        self.picker_msg.setText(tr("Pick one row, or a video-only row plus an audio-only row."))

    def _on_pick(self) -> None:
        chosen = self.tree.selectedItems()
        if len(chosen) > 2:                              # at most video + audio
            for row in chosen[:-2]:
                row.setSelected(False)
            return
        by_id = {r["id"]: r for r in self.rows}
        ids = [row.data(0, Qt.UserRole) for row in chosen]
        self.picked_format = core.format_expression([by_id[i] for i in ids if i in by_id])
        self._show_format()

    # -- result

    def apply(self, all_waiting: bool = False) -> None:
        section, error = core.section_arg(self.start_var.get(), self.end_var.get())
        if error:
            self.app.warn("Only this part", error, parent=self)
            return
        extra = self.extra_var.get().strip()
        try:
            shlex.split(extra)
        except ValueError:
            self.app.warn("Extra arguments", "Unbalanced quotes in the extra arguments.", parent=self)
            return
        mode = next((k for k in self.modes if core.mode_label(k) == self.mode_var.get()), "")
        result = {"mode": mode, "format": self.picked_format, "section": section,
                  "start": self.start_var.get().strip(), "end": self.end_var.get().strip(),
                  "exact": self.exact_var.get(), "extra": extra, "split": self.split_var.get()}
        result = {k: v for k, v in result.items() if v}
        if self.chap_var.get() != self.app.chapters_var.get():         # only a difference is an override
            result["chapters"] = self.chap_var.get()
        if self.subs_choice.get() in ("Yes", "No"):
            result["subs"] = self.subs_choice.get() == "Yes"
        for key in ("name", "no_live"):                                # set by the program, not in this window
            if key in self.item.overrides:
                result[key] = self.item.overrides[key]
        if self.out_dir:
            result["out"] = self.out_dir
        self.item.overrides = result
        if all_waiting:
            for other in self.app.items:
                if other is not self.item and other.status == "queued":
                    keep = {k: v for k, v in other.overrides.items() if k in ("name", "no_live")}
                    shared = {k: v for k, v in result.items() if k not in ("name", "no_live")}
                    other.overrides = {**shared, **keep}
                    self.app.view.touch(other)
        self.app.view.touch(self.item)
        self.accept()


class SettingsDialog(QDialog):
    """All settings, a page per topic. The controls edit the window's values directly, so changes apply at once;
    they are stored when this window is closed."""

    PAGES = ("General", "Downloads", "Video and audio", "Login and network", "Advanced")

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.bind = Binder()
        self.setWindowTitle("Settings")
        self.resize(720, 470)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 12)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(180)
        self.nav.setAccessibleName("Settings pages")
        self.nav.addItems([tr(page) for page in self.PAGES])
        self.nav.setSpacing(1)
        for i in range(self.nav.count()):
            self.nav.item(i).setSizeHint(QSize(0, 36))
        body.addWidget(self.nav)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        for build in (self._general, self._downloads, self._media, self._network, self._advanced):
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(18, 4, 6, 4)
            grid.setVerticalSpacing(14)
            grid.setHorizontalSpacing(18)
            grid.setColumnStretch(0, 1)
            self._grid, self._row = grid, 0
            build()
            grid.setRowStretch(self._row, 1)
            self.stack.addWidget(page)
        self.nav.setCurrentRow(0)
        foot = QHBoxLayout()
        foot.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        outer.addLayout(foot)
        self.finished.connect(self._closed)
        app.sync_mode_options()                # e.g. subtitles are greyed out in audio mode

    # -- building blocks
        localize(self)

    def row(self, title: str, control, hint: str = "") -> None:
        """One setting: its name (and a hint under it) at the left, the control at the right."""
        text = QVBoxLayout()
        text.setSpacing(1)
        label = QLabel(title)
        text.addWidget(label)
        if hint:
            small = muted(QLabel(hint))
            small.setWordWrap(True)
            text.addWidget(small)
        self._grid.addLayout(text, self._row, 0)
        if isinstance(control, QWidget):
            label.setBuddy(control)
            control.setAccessibleName(title)
            self._grid.addWidget(control, self._row, 1, Qt.AlignRight | Qt.AlignVCenter)
        else:
            self._grid.addLayout(control, self._row, 1, Qt.AlignRight | Qt.AlignVCenter)
        self._row += 1

    def switch(self, title: str, var: Var, hint: str = "") -> Switch:
        control = self.bind.check(var, Switch())
        self.row(title, control, hint)
        return control

    def line(self, title: str, var: Var, hint: str = "", width: int = 220, placeholder: str = "") -> QLineEdit:
        edit = self.bind.text(var, QLineEdit())
        edit.setFixedWidth(width)
        edit.setPlaceholderText(placeholder)
        self.row(title, edit, hint)
        return edit

    def rule(self) -> None:
        line = QFrame()
        line.setObjectName("rule")
        self._grid.addWidget(line, self._row, 0, 1, 2)
        self._row += 1

    # -- pages

    def _general(self) -> None:
        app = self.app
        look = QHBoxLayout()
        look.setSpacing(0)
        buttons = {}
        group = QButtonGroup(self)
        for text, value in (("System", "system"), ("Light", "light"), ("Dark", "dark")):
            button = QPushButton(text)
            button.setCheckable(True)
            group.addButton(button)
            look.addWidget(button)
            buttons[value] = button
        segments(list(buttons.values()))
        self.bind.choice(app.theme_mode, buttons)
        app.theme_mode.watch(app.set_theme_mode)
        self._theme_watch = app.set_theme_mode
        self.row("Appearance", look, "System follows the light or dark setting of your computer.")
        language = QComboBox()
        language.addItem(tr("Same as the computer"), "system")
        for code, name in LANGUAGES.items():
            language.addItem(name, code)
        self.bind.combo(app.language_var, language)
        self.language_combo = language
        app.language_var.watch(self._language_changed)
        self.row("Language", language)
        self.rule()
        self.login_switch = self.switch("Start with the computer", app.login_var,
                                        "Starts quietly in the background when you log in.")
        closing = QVBoxLayout()
        keep = QRadioButton("Keep running in the background")
        quit_ = QRadioButton("Quit the app")
        closing.addWidget(keep)
        closing.addWidget(quit_)
        self.bind.choice(app.close_var, {"background": keep, "quit": quit_})
        where = ("menu bar and Dock" if core.IS_MAC else "notification area (tray)")
        self.row("When I close the window", closing,
                 f"In the background the downloads go on and the browser extension can send links; "
                 f"you find the app in the {where}.")
        self.rule()
        self.switch("Start as soon as a link is added", app.auto_var)
        self.switch("Watch the clipboard for links", app.clip_watch_var,
                    "Every link you copy anywhere is added. Off again at the next start.")

    def _downloads(self) -> None:
        app = self.app
        self.switch("Skip already downloaded", app.arch_var,
                    "Videos that are in the History and still on the disk are not downloaded again.")
        self.switch("Single video only (no playlist)", app.single_var,
                    "A link to a video inside a playlist downloads just that video.")
        self.switch("Folder per channel", app.uploader_var)
        self.switch("Folder per playlist and subscription", app.group_folder_var,
                    "Videos added as a playlist or by a subscription are saved in a folder named after it.")
        self.rule()
        spin = QSpinBox()
        spin.setRange(1, 4)
        spin.setValue(app.parallel())
        spin.valueChanged.connect(lambda n: app.parallel_var.set(str(n)))
        self.row("Parallel downloads", spin)
        self.line("Speed limit", app.limit_var, "Per download; empty for no limit.", 110, "e.g. 2M")
        self.line("File name", app.name_var, "A yt-dlp template.", 260, "%(title)s")

    def _media(self) -> None:
        app = self.app
        self.switch("MP4 files that play everywhere", app.compat_var,
                    "Prefers H.264 video and AAC sound, so phones, TVs and QuickTime open the file.")
        self.rule()
        app.subs_check = self.switch("Subtitles", app.subs_var)
        self.line("Subtitle languages", app.sub_langs_var, "", 150, "en,de or all")
        self.rule()
        self.switch("Music tags and square cover", app.tags_var,
                    "MP3, M4A and Opus files get artist, album and track number (a playlist counts as an album).")
        self.switch("Embed thumbnail", app.thumb_var)
        self.switch("Embed chapters", app.chapters_var)
        self.switch("Remove sponsor segments", app.sponsor_var, "Uses SponsorBlock (YouTube).")

    def _network(self) -> None:
        app = self.app
        combo = self.bind.combo(app.cookie_var, QComboBox(), [core.NO_BROWSER, *core.BROWSERS[1:]])
        self.row("Cookies from browser", combo, "For private or age-restricted videos.")
        pick = QHBoxLayout()
        edit = self.bind.text(app.cookiefile_var, QLineEdit())
        edit.setFixedWidth(210)
        edit.setAccessibleName("Cookies file")
        browse = QPushButton("Browse …")
        browse.clicked.connect(app.pick_cookie_file)
        pick.addWidget(edit)
        pick.addWidget(browse)
        self.row("Cookies file", pick, "A cookies.txt - if the browser's cookies cannot be read.")
        self.line("Proxy", app.proxy_var, "", 260, "http://host:8080")
        self.rule()
        self.switch("Accept links from the browser extension", app.bridge_var,
                    "Listens on this computer only; a new browser has to be allowed once.")
        forget = QPushButton("Forget paired browsers")
        forget.clicked.connect(app.forget_browsers)
        self.row("Paired browsers", forget)

    def _advanced(self) -> None:
        app = self.app
        self.line("Extra yt-dlp arguments", app.args_var, "Added to every download.", 300)
        self.rule()
        row = QHBoxLayout()
        self.profile_combo = QComboBox()
        self.profile_combo.setEditable(True)
        self.profile_combo.setMinimumWidth(170)
        self.profile_combo.setAccessibleName("Profile")
        self.profile_combo.addItems(sorted(core.load_settings().get("profiles", {})))
        self.profile_combo.setEditText(app.profile_var.get())
        self.profile_combo.editTextChanged.connect(app.profile_var.set)
        self.profile_combo.activated.connect(lambda _i: app.load_profile())
        app.profile_combo = self.profile_combo
        row.addWidget(self.profile_combo)
        for text, fn in (("Save", app.save_profile), ("Delete", app.delete_profile)):
            button = QPushButton(text)
            button.clicked.connect(fn)
            row.addWidget(button)
        self.row("Profiles", row, "Pick a profile to load it. Type a new name and press Save to store the "
                                  "current settings (quality, folder and everything here) under it.")

    def texts(self) -> list[str]:
        """Every visible caption (for the tests)."""
        out = []
        for kind in (QLabel, QPushButton, QRadioButton, QCheckBox, Switch):
            out += [w.text() for w in self.findChildren(kind)]
        return out + [self.nav.item(i).text() for i in range(self.nav.count())]

    def _language_changed(self) -> None:
        self.app.save_options()
        self.app.change_language()
        self.retranslate()

    def retranslate(self) -> None:
        """What theme.localize cannot know: the names of the pages and the first entry of the language box."""
        for i, page in enumerate(self.PAGES):
            self.nav.item(i).setText(tr(page))
        self.language_combo.setItemText(0, tr("Same as the computer"))

    def _closed(self, _code=0) -> None:
        self.bind.release()
        self.app.language_var.unwatch(self._language_changed)
        self.app.theme_mode.unwatch(self._theme_watch)
        self.app.subs_check = None
        self.app.profile_combo = None
        self.app.save_options()


class AboutDialog(QDialog):
    """Name, version and the tool versions in use - with a button that copies them for a bug report."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(f"About {core.APP_NAME}")
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        top = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(icon_pixmap(88))
        top.addWidget(icon, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.addWidget(heading(core.APP_NAME, 8))
        version = "development version" if core.__version__ == "dev" else f"Version {core.__version__}"
        text.addWidget(muted(QLabel(version)))
        text.addWidget(QLabel("A friendly graphical front end for yt-dlp."))
        text.addStretch(1)
        top.addSpacing(14)
        top.addLayout(text, 1)
        box.addLayout(top)
        self.info = muted(QLabel("Checking tools …"))
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.info)
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 0)
        copy = QPushButton("Copy diagnostics")
        copy.clicked.connect(self.copy_info)
        page = QPushButton("Project page")
        page.clicked.connect(lambda: webbrowser.open(f"https://github.com/{core.REPO}"))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(copy)
        row.addWidget(page)
        row.addStretch(1)
        row.addWidget(close)
        box.addLayout(row)
        threading.Thread(target=self._collect, daemon=True).start()
        localize(self)

    def _collect(self) -> None:
        try:
            base = core.find_ytdlp()
            ytdlp = subprocess.run(base + ["--version"], capture_output=True, text=True, timeout=10,
                                   **core._no_window()).stdout.strip() if base else "not installed yet"
        except Exception:
            ytdlp = "unknown"
        _ffmpeg, source = core.find_ffmpeg()
        js = core.find_js_runtime()
        lines = [f"{core.APP_NAME} {'(dev)' if core.__version__ == 'dev' else core.__version__}",
                 f"yt-dlp: {ytdlp}", f"ffmpeg: {source}", f"JS engine: {js[1].split(':')[0] if js else 'none'}",
                 f"Python {platform.python_version()}, Qt {PySide6.__version__}",
                 f"System: {platform.platform()}", f"Settings folder: {core.data_dir()}"]
        text = "\n".join(lines)
        self.app.ui(lambda: self._show(text))

    def _show(self, text: str) -> None:
        try:
            self.info.setText(text)
        except RuntimeError:                   # closed in the meantime
            pass

    def info_text(self) -> str:
        return self.info.text()

    def copy_info(self) -> None:
        tail = "\n".join(list(self.app.log_lines)[-40:])
        self.app.set_clipboard(self.info.text() + ("\n\nLog (last lines):\n" + tail if tail else ""))
        self.app.toast("Copied to the clipboard - paste it into your bug report")


class SubscriptionsDialog(QDialog):
    """The channels and playlists whose new videos are downloaded by themselves."""
    KEEP = (0, 5, 10, 20, 50)                  # how many videos can be kept (0: all)

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle("Subscriptions")
        self.resize(860, 480)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 14)
        box.addWidget(heading("Subscriptions"))
        hint = muted(QLabel("New videos of these channels and playlists are added to the queue and downloaded by "
                            "themselves - checked when the program starts and every few hours while it runs."))
        hint.setWordWrap(True)
        box.addWidget(hint)
        add = QHBoxLayout()
        add.setContentsMargins(0, 8, 0, 4)
        self.link = QLineEdit()
        self.link.setPlaceholderText("Link to a channel or playlist")
        self.link.setAccessibleName("Link to a channel or playlist")
        self.link.returnPressed.connect(self.subscribe)
        self.add_btn = accent(QPushButton("Subscribe"))
        self.add_btn.setDefault(False)
        self.add_btn.clicked.connect(self.subscribe)
        add.addWidget(self.link, 1)
        add.addWidget(self.add_btn)
        box.addLayout(add)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Subscriptions")
        self.tree.setHeaderLabels(["Channel or playlist", "Downloads as", "Keeps", "Folder", "Last checked"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, header.ResizeMode.Stretch)
        for column, width in ((1, 150), (2, 170), (3, 150), (4, 120)):
            self.tree.setColumnWidth(column, width)
        self.tree.itemSelectionChanged.connect(self._show_rules)
        box.addWidget(self.tree, 1)
        rules = QHBoxLayout()                  # what the selected subscriptions keep and leave out
        rules.setContentsMargins(0, 4, 0, 4)
        rules.setSpacing(10)
        self.keep_lbl = QLabel("Keep")
        self.keep_combo = QComboBox()
        self.keep_combo.setAccessibleName("How many videos to keep")
        self.keep_combo.setToolTip("When a new video has been downloaded, the oldest one goes to the trash. Only files "
                                   "this subscription downloaded are touched.")
        self.keep_lbl.setBuddy(self.keep_combo)
        self.keep_combo.activated.connect(lambda i: self.set_keep(self.keep_combo.itemData(i)))
        self.shorts_check = QCheckBox("Skip Shorts")
        self.shorts_check.setToolTip("YouTube Shorts, and YouTube videos of up to a minute")
        self.shorts_check.clicked.connect(lambda on: self.set_rule("no_shorts", on))
        self.live_check = QCheckBox("Skip live streams")
        self.live_check.setToolTip("Live streams and their recordings; premieres are still downloaded")
        self.live_check.clicked.connect(lambda on: self.set_rule("no_live", on))
        for widget in (self.keep_lbl, self.keep_combo, self.shorts_check, self.live_check):
            rules.addWidget(widget)
        rules.addStretch(1)
        box.addLayout(rules)
        row = QHBoxLayout()
        self.check_btn = QPushButton("Check now")
        self.check_btn.clicked.connect(lambda: app.check_subscriptions(manual=True))
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove)
        folder = QPushButton("Choose folder …")
        folder.setToolTip("Where the new videos of the selected subscriptions are saved")
        folder.clicked.connect(self.choose_folder)
        standard = QPushButton("Standard folder")
        standard.clicked.connect(lambda: self.set_folder(""))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(self.check_btn)
        row.addWidget(folder)
        row.addWidget(standard)
        row.addWidget(remove)
        row.addStretch(1)
        row.addWidget(close)
        box.addLayout(row)
        self.refresh()
        localize(self)

    def _fill_keep(self, chosen: int) -> None:
        self.keep_combo.clear()
        for n in sorted({*self.KEEP, chosen}):
            self.keep_combo.addItem(tr("The newest {n}", n=n) if n else tr("All videos"), n)
        self.keep_combo.setCurrentIndex(self.keep_combo.findData(chosen))

    def _show_rules(self) -> None:
        """Show the rules of the selected subscription (of the first one, if there are several)."""
        subs = self.app.subscriptions_of(self.selected_urls())
        self._fill_keep(core.keep_limit(subs[0]) if subs else 0)
        self.shorts_check.setChecked(bool(subs) and bool(subs[0].get("no_shorts")))
        self.live_check.setChecked(bool(subs) and bool(subs[0].get("no_live")))
        for widget in (self.keep_lbl, self.keep_combo, self.shorts_check, self.live_check):
            widget.setEnabled(bool(subs))

    def set_keep(self, n: int) -> None:
        self.app.set_subscription_keep(self.selected_urls(), n, parent=self)
        self.refresh()

    def set_rule(self, name: str, on: bool) -> None:
        self.app.set_subscription_rule(self.selected_urls(), name, on)
        self.refresh()

    def retranslate(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        selected = self.selected_urls()
        self.tree.clear()
        for sub in self.app.subscriptions:
            row = QTreeWidgetItem([sub.get("title") or sub["url"], core.mode_label(sub.get("mode", "")),
                                   core.subscription_rules(sub),
                                   core.tilde_path(sub["out"], 30) if sub.get("out") else tr("Standard"),
                                   core.humanize_when(sub.get("checked", 0))])
            row.setToolTip(2, core.subscription_rules(sub))
            row.setToolTip(3, sub.get("out") or "")
            row.setToolTip(0, sub["url"])
            row.setData(0, Qt.UserRole, sub["url"])
            self.tree.addTopLevelItem(row)
            row.setSelected(sub["url"] in selected)
        if not self.selected_urls() and self.tree.topLevelItemCount() == 1:
            self.tree.topLevelItem(0).setSelected(True)
        self._show_rules()

    def rows(self) -> list[list[str]]:
        return [[self.tree.topLevelItem(i).text(c) for c in range(5)] for i in range(self.tree.topLevelItemCount())]

    def selected_urls(self) -> set:
        return {row.data(0, Qt.UserRole) for row in self.tree.selectedItems()}

    def choose_folder(self) -> None:
        urls = self.selected_urls()
        if not urls:
            self.app.toast("Select a subscription first")
            return
        current = next((s.get("out") for s in self.app.subscriptions if s["url"] in urls and s.get("out")), "")
        path = self.app.pick_folder(current or self.app.out_var.get())
        if path:
            self.set_folder(path)

    def set_folder(self, path: str) -> None:
        urls = self.selected_urls()
        if not urls:
            self.app.toast("Select a subscription first")
            return
        self.app.set_subscription_folder(urls, path)
        self.refresh()

    def subscribe(self) -> None:
        url = self.link.text().strip()
        if not core.looks_like_url(url):
            self.app.toast("That does not look like a link")
            return
        self.add_btn.setEnabled(False)
        self.add_btn.setText(tr("Looking …"))
        self.app.subscribe(url, done=self._subscribed)

    def _subscribed(self, ok: bool) -> None:
        try:
            self.add_btn.setEnabled(True)
            self.add_btn.setText(tr("Subscribe"))
            if ok:
                self.link.clear()
            self.refresh()
        except RuntimeError:                   # closed in the meantime
            pass

    def remove(self) -> None:
        urls = {row.data(0, Qt.UserRole) for row in self.tree.selectedItems()}
        if urls:
            self.app.unsubscribe(urls)
            self.refresh()


class PowerDialog(QDialog):
    """Counts down before the computer sleeps or shuts down; Cancel (or closing it) stops that."""

    def __init__(self, app, kind: str, seconds: int):
        super().__init__(app)
        self.app, self.kind, self.left = app, kind, seconds
        self.setWindowTitle(core.APP_NAME)
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 22, 26, 20)
        self.label = heading("", 6)
        box.addWidget(self.label, 0, Qt.AlignCenter)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        box.addWidget(cancel, 0, Qt.AlignCenter)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.finished.connect(lambda _code: self.timer.stop())
        self.tick()
        self.timer.start()
        localize(self)

    def tick(self) -> None:
        if self.left <= 0:
            self.timer.stop()
            self.accept()
            self.app._run_power(self.kind)
            return
        word = "Shutting down" if self.kind == "shutdown" else "Going to sleep"
        self.label.setText(tr(f"{word} in {self.left} s"))
        self.left -= 1
