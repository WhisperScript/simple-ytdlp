"""Tests of the real window, driven with a fake yt-dlp (tests/fake_ytdlp.py).

They run on Qt's offscreen platform, so they need no display and work on Linux, Windows and macOS alike.
All tests share one window; every test starts from an empty queue (see GuiCase.setUp).
"""
import faulthandler
import http.client
import json
import os
import re
import sys
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_support as gs  # noqa: E402

FAKE = Path(__file__).resolve().parent / "fake_ytdlp.py"
FULL_SIZE = 4_000_000                       # what the fake "downloads"

mod = qt = app = None                       # the core module, the QApplication and the window (see setUpModule)
win = dialogs = theme = queue = cli = None  # the GUI modules of the isolated package
Qt = QTest = QPoint = None
WORK = None                                 # folder of the fake's call log, counters and thumbnails
DEFAULT_AUTOSTART = None
_patches: list = []


def setUpModule():
    global mod, qt, app, win, dialogs, theme, queue, cli, Qt, QTest, QPoint, WORK, DEFAULT_AUTOSTART
    mod, _ = gs.load_app()
    qt = gs.qt_app()
    import importlib
    from PySide6.QtCore import QPoint as _QPoint, Qt as _Qt
    from PySide6.QtGui import QImage
    from PySide6.QtTest import QTest as _QTest
    Qt, QTest, QPoint = _Qt, _QTest, _QPoint
    win = gs.gui()
    dialogs, theme, queue, cli = (importlib.import_module(f"simple_ytdlp.{name}")
                                  for name in ("gui.dialogs", "gui.theme", "gui.queue", "cli"))
    WORK = gs.scratch_dir("fake-")
    for name, size, colour in (("t.jpg", (640, 360), 0xC84646), ("p.jpg", (360, 640), 0x4646C8)):
        image = QImage(*size, QImage.Format_RGB32)
        image.fill(colour)
        assert image.save(str(WORK / name)), "Qt cannot write JPEG files here"
    os.environ["FAKE_YTDLP_DIR"] = str(WORK)
    _patches.extend([                        # the fake replaces yt-dlp: no network, nothing gets installed
        mock.patch.object(mod, "find_ytdlp", lambda: [sys.executable, str(FAKE)]),
        mock.patch.object(mod, "ensure_tools", lambda log=print: True),
        mock.patch.object(mod, "find_js_runtime", lambda: []),
        mock.patch.object(mod, "find_ffmpeg", lambda: ("ffmpeg", "system")),
        mock.patch.object(mod, "check_app_update", lambda: None),
    ])
    for p in _patches:
        p.start()
    mod, qt, app = gs.start_app({"mode": "video", "parallel": 2})
    DEFAULT_AUTOSTART = app.auto_var.get()
    faulthandler.dump_traceback_later(420, exit=True)        # a stuck window must not hang the CI job


def tearDownModule():
    faulthandler.cancel_dump_traceback_later()
    for it in list(app.items):
        it.stop.set()
    gs.pump(qt, 300)
    gs.close_app(app)
    for p in _patches:
        p.stop()
    os.environ.pop("FAKE_YTDLP_DIR", None)


def U(name):
    return f"https://x.test/watch?v={name}"


def pump(ms=50):
    gs.pump(qt, ms)


def wait(condition, timeout=20.0):
    return gs.wait_until(qt, condition, timeout)


def mk(n, status="queued", title=None):
    it = mod.Item(U(f"t{n}"))
    it.title, it.status, it.duration = title or f"Video number {n}", status, 60 + n
    return it


def add(url):
    """Add a link and wait for its preview: returns the queued item."""
    before = len(app.items)
    app.add_urls([url])
    assert wait(lambda: len(app.items) > before and app.items[-1].status == "queued", 15), "no preview arrived"
    return app.items[-1]


def calls():
    """The argument lists the fake was started with."""
    path = WORK / "args.log"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []


def labels(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def shown(widget):
    """Is the widget on screen (itself and everything it sits in)?"""
    return widget.isVisible()


def card(item):
    """The card of an item as it is painted: texts and rectangles."""
    return app.view.card(item)


def colour_at(item, part):
    """The colour painted in the middle of a part of the item's card."""
    lay = card(item)
    spot = lay["at"].topLeft() + lay[part].center()
    return app.view.viewport().grab().toImage().pixelColor(spot).name()


def clip():
    return qt.clipboard().text()


def set_clip(text):
    qt.clipboard().setText(text)


class GuiCase(unittest.TestCase):
    def setUp(self):
        for it in list(app.items):
            it.stop.set()
        app._drop(list(app.items))
        app.selected.clear()
        app.anchor = app.cursor = None
        app.running = False
        app.batch_ids = set()
        for key in list(app.notices):
            app.clear_notice(key)
        app.auto_var.set(False)
        app.kind_var.set("video")
        app.quality_var.set(mod.quality_label("video"))
        app.sync_mode_options()
        app.hist_filter.set("")
        app.log_filter.set("")
        app.queue_filter.set("")
        app._search_asked = False
        app.clear_log()
        app.select_tab(0)
        self.out = gs.scratch_dir("out-")
        app.set_out_dir(str(self.out))
        (WORK / "args.log").unlink(missing_ok=True)
        app._items_changed()
        pump(30)

    def log_text(self):
        return app.log_text()


# ------------------------------------------------------------------------------------------ the list

class LongList(GuiCase):
    def test_thousand_items_are_one_list_that_paints_only_what_is_visible(self):
        app.items.extend(mk(i) for i in range(1000))
        painted = []
        real = queue.card_layout
        with mock.patch.object(queue, "card_layout", lambda item, *a: painted.append(item) or real(item, *a)):
            app._items_changed()
            pump(100)
        self.assertEqual(app.view.model().rowCount(), 1000)
        self.assertLessEqual(len(set(painted)), 12, "only the cards in view are laid out and painted")
        self.assertLessEqual(len(app.view.visible_items()), 10)
        self.assertEqual(app.view.item_rect(app.items[1]).top() - app.view.item_rect(app.items[0]).top(),
                         queue.CARD_H + queue.CARD_GAP)

    def test_scrolling_shows_other_items(self):
        app.items.extend(mk(i) for i in range(1000))
        app._items_changed()
        v = app.view
        v.verticalScrollBar().setValue(v.verticalScrollBar().maximum())
        pump(100)
        self.assertIn(app.items[-1], v.visible_items())
        self.assertNotIn(app.items[0], v.visible_items())
        self.assertTrue(card(app.items[-1])["text"]["title"].startswith("Video number 999"))
        v.scroll_to(app.items[500])
        pump(100)
        self.assertIn(app.items[500], v.visible_items())

    def test_five_thousand_items_are_fine_too(self):
        app.items.extend(mk(i) for i in range(5000))
        t0 = time.monotonic()
        app._items_changed()
        pump(100)
        self.assertLess(time.monotonic() - t0, 3)
        self.assertLessEqual(len(app.view.visible_items()), 10)

    def test_many_loading_cards_do_not_freeze_the_window(self):
        app.items.extend(mod.Item(U(f"f{i}")) for i in range(200))       # 200 cards with a busy indicator
        app._items_changed()
        pump(100)
        rounds, t0 = 0, time.monotonic()
        while time.monotonic() - t0 < 1.0:
            qt.processEvents()
            rounds += 1
        self.assertGreater(rounds, 300, f"{rounds} event-loop rounds in one second")


class CardLayout(GuiCase):
    def test_long_titles_end_with_an_ellipsis_that_fits(self):
        for title in ("An extremely long video title that keeps going and going " * 4,
                      "日本語のとても長いタイトルのテストです。これは二行に収まるでしょうか？ 🎵 音楽 ライブ映像 完全版" * 3):
            with self.subTest(title=title[:12]):
                app._drop(list(app.items))
                app.items.append(mk(1, title=title))
                app._items_changed()
                pump(100)
                lay = card(app.items[0])
                text = lay["text"]["title"]
                self.assertTrue(text.endswith("…"), text[-12:])
                self.assertLessEqual(app.view.fonts.fm["title"].horizontalAdvance(text), lay["title"].width())

    def test_titles_follow_the_window_width(self):
        app.items.append(mk(1, title="An extremely long video title that keeps going and going " * 4))
        app._items_changed()
        self.addCleanup(lambda: app.resize(920, 760))
        app.resize(780, 560)
        pump(150)
        narrow = len(card(app.items[0])["text"]["title"])
        app.resize(1200, 760)
        pump(150)
        self.assertGreater(len(card(app.items[0])["text"]["title"]), narrow)

    def test_the_queue_summary_shrinks_instead_of_being_cut(self):
        states = ("downloading", "paused", "queued", "done", "failed")
        app.items.extend(mk(i, states[i % 5]) for i in range(10))
        for it in app.items:
            it.speed = "11.20MiB/s" if it.status == "downloading" else ""
        self.addCleanup(lambda: app.resize(920, 760))
        seen = []
        for size in ((1400, 760), (1000, 760), (760, 560)):
            app.resize(*size)
            app._items_changed()
            pump(150)
            text = app.summary.text()
            with self.subTest(size=size):
                self.assertLessEqual(app.summary.fontMetrics().horizontalAdvance(text), app.summary.width(), text)
                self.assertIn("failed", text)
                self.assertNotIn("…", text)
            seen.append(text)
        self.assertIn("MiB/s", seen[0], "there is room for the speed in a wide window")
        self.assertEqual([len(t) for t in seen], sorted((len(t) for t in seen), reverse=True))

    def test_a_running_card_fits_its_fixed_height(self):
        it = mk(1, "downloading")
        it.pct, it.size, it.speed, it.eta, it.uploader = 40, "42.10MiB", "3.20MiB/s", "00:07", "Channel"
        it.overrides = {"mode": "mp3", "section": "*0:00:10-0:00:30"}
        app.items.append(it)
        app._items_changed()
        pump(100)
        lay = card(it)
        for part in ("title", "meta", "status", "primary", "more", "thumb", "strip", "bar", "badge"):
            self.assertTrue(lay["card"].contains(lay[part]), f"{part} {lay[part]} leaves the card {lay['card']}")
        self.assertLess(lay["status"].right(), lay["primary"].left(), "the text runs into the buttons")
        self.assertLess(lay["status"].bottom(), lay["bar"].top())
        self.assertEqual(lay["badge_text"], "1:01")
        self.assertEqual(lay["primary_text"], "Pause")
        self.assertEqual(colour_at(it, "strip"), theme.COLORS["dark"]["accent"])

    def test_failed_card_explains_the_error_and_offers_retry(self):
        it = mk(1, "failed")
        it.error = "ERROR: [youtube] abc: Sign in to confirm your age"
        app.items.append(it)
        app._items_changed()
        pump(100)
        lay = card(it)
        self.assertIn("Age-restricted", lay["full"]["status"])
        self.assertEqual(lay["primary_text"], "Retry")
        self.assertEqual(colour_at(it, "strip"), theme.COLORS["dark"]["bad"])

    def test_the_light_theme_paints_light_cards(self):
        it = mk(1)
        app.items.append(it)
        app._items_changed()
        self.addCleanup(app.apply_theme, "dark")
        app.apply_theme("light")
        pump(100)
        self.assertEqual(colour_at(it, "strip"), theme.COLORS["light"][theme.STATUS_COLOR["queued"]])


class CardMouse(GuiCase):
    """Clicks on the painted cards: the buttons answer, the rest of the card selects."""

    def setUp(self):
        super().setUp()
        self.item = mk(1, "downloading")
        app.items.append(self.item)
        app._items_changed()
        pump(100)
        self.port = app.view.viewport()

    def at(self, part, dx=0.5, dy=0.5):
        lay = card(self.item)
        r = lay[part]
        return lay["at"].topLeft() + QPoint(int(r.left() + r.width() * dx), int(r.top() + r.height() * dy))

    def press_release(self, down, up=None):
        QTest.mousePress(self.port, Qt.LeftButton, Qt.NoModifier, down)
        QTest.mouseRelease(self.port, Qt.LeftButton, Qt.NoModifier, up or down)

    def test_the_primary_button_acts_and_does_not_select_the_card(self):
        with mock.patch.object(app, "pause_item") as pause:
            self.press_release(self.at("primary"))
        pause.assert_called_once_with(self.item)
        self.assertFalse(app.selected)

    def test_releasing_outside_the_button_does_nothing(self):
        with mock.patch.object(app, "pause_item") as pause:
            self.press_release(self.at("primary"), up=self.at("title"))
        pause.assert_not_called()

    def test_clicking_the_card_selects_it_and_the_right_button_opens_the_menu(self):
        from PySide6.QtGui import QContextMenuEvent
        QTest.mouseClick(self.port, Qt.LeftButton, Qt.NoModifier, self.at("title"))
        self.assertEqual(app.selected, {self.item.id})
        with mock.patch.object(app, "card_menu") as menu:
            spot = self.at("meta", 0.9)
            qt.sendEvent(self.port, QContextMenuEvent(QContextMenuEvent.Mouse, spot, self.port.mapToGlobal(spot)))
        menu.assert_called_once()
        self.assertIs(menu.call_args.args[0], self.item)

    def test_ctrl_and_shift_clicks_extend_the_selection(self):
        app.items.extend(mk(i) for i in range(2, 5))
        app._items_changed()
        pump(50)
        first, third = app.items[0], app.items[2]
        self.item = first
        QTest.mouseClick(self.port, Qt.LeftButton, Qt.NoModifier, self.at("title"))
        self.item = third
        QTest.mouseClick(self.port, Qt.LeftButton, Qt.ShiftModifier, self.at("title"))
        self.assertEqual(app.selected, {it.id for it in app.items[:3]})
        QTest.mouseClick(self.port, Qt.LeftButton, Qt.ControlModifier, self.at("title"))
        self.assertEqual(app.selected, {it.id for it in app.items[:2]})

    def test_the_more_button_opens_the_menu_below_itself(self):
        with mock.patch.object(app, "card_menu") as menu:
            self.press_release(self.at("more"))
        item, pos = menu.call_args.args
        self.assertIs(item, self.item)
        lay = card(self.item)
        below = self.port.mapToGlobal(lay["at"].topLeft() + lay["more"].bottomLeft())
        self.assertEqual((pos.x(), pos.y()), (below.x(), below.y()))

    def test_a_double_click_opens_the_options(self):
        self.item.status = "queued"
        with mock.patch.object(app, "open_item_options") as options:
            QTest.mouseDClick(self.port, Qt.LeftButton, Qt.NoModifier, self.at("title"))
        options.assert_called_once_with(self.item)

    def test_keys_work_on_the_list(self):
        app.items.extend(mk(i) for i in range(2, 5))
        app._items_changed()
        app.view.setFocus()
        QTest.keyClick(app.view, Qt.Key_Down)
        QTest.keyClick(app.view, Qt.Key_Down, Qt.ShiftModifier)
        self.assertEqual(app.selected, {it.id for it in app.items[:2]})
        QTest.keyClick(app.view, Qt.Key_End)
        self.assertEqual(app.selected, {app.items[-1].id})
        QTest.keyClick(app.view, Qt.Key_Delete)
        self.assertEqual(len(app.items), 3)
        QTest.keyClick(app.view, Qt.Key_A, Qt.ControlModifier)
        self.assertEqual(len(app.selected), 3)
        QTest.keyClick(app.view, Qt.Key_Escape)
        self.assertFalse(app.selected)

    def test_loading_cards_animate_their_bar(self):
        app._drop(list(app.items))
        loading = mod.Item(U("loading1"))
        app.items.append(loading)
        app._items_changed()
        pump(100)
        first = app.view.phase
        pump(300)
        self.assertNotEqual(first, app.view.phase)
        loading.status = "queued"
        app.view.touch(loading)
        pump(100)
        self.assertFalse(app.view._busy.isActive(), "nothing is loading: the animation rests")


# ----------------------------------------------------------------------------- selection and keyboard

class Selection(GuiCase):
    def setUp(self):
        super().setUp()
        app.items.extend(mk(i) for i in range(10))
        app._items_changed()
        pump(80)
        self.items = list(app.items)

    def ids(self, *indexes):
        return {self.items[i].id for i in indexes}

    def test_click_shift_and_ctrl(self):
        I = self.items
        app.row_click(I[2])
        self.assertEqual(app.selected, self.ids(2))
        before = app.view.viewport().grab().toImage()
        app.row_click(I[5], shift=True)
        self.assertEqual(app.selected, self.ids(2, 3, 4, 5))
        app.row_click(I[8], toggle=True)
        self.assertEqual(app.selected, self.ids(2, 3, 4, 5, 8))
        app.row_click(I[8], toggle=True)
        self.assertEqual(app.selected, self.ids(2, 3, 4, 5))
        pump(30)
        self.assertNotEqual(before, app.view.viewport().grab().toImage(), "the selection is visible")

    def test_select_all_and_clear(self):
        app.select_all()
        self.assertEqual(len(app.selected), 10)
        app.clear_selection()
        self.assertFalse(app.selected)

    def test_arrow_keys_home_and_end(self):
        I = self.items
        app.row_click(I[0])
        app.key_move(1)
        self.assertEqual(app.selected, self.ids(1))
        app.key_move(1, extend=True)
        self.assertEqual(app.selected, self.ids(1, 2))
        app.key_move(2)
        self.assertEqual(app.selected, self.ids(9))
        app.key_move(-2)
        self.assertEqual(app.selected, self.ids(0))

    def test_move_up_and_down(self):
        I = self.items
        app.row_click(I[4])
        app.move_selected(-1)
        self.assertEqual(app.items.index(I[4]), 3)
        self.assertIs(app.items[4], I[3])
        app.move_selected(1)
        app.move_selected(1)
        self.assertEqual(app.items.index(I[4]), 5)

    def test_delete_removes_exactly_the_selection(self):
        I = self.items
        app.row_click(I[4])
        app.row_click(I[6], shift=True)
        gone = app.selected_items()
        app.key_remove()
        pump(50)
        self.assertEqual(len(gone), 3)
        self.assertEqual(len(app.items), 7)
        self.assertFalse(app.selected)
        self.assertTrue(all(it.removed and it not in app.items for it in gone))

    def test_enter_opens_the_options_of_the_selected_item(self):
        seen = []
        with mock.patch.object(app, "open_item_options", lambda it: seen.append(it)):
            app.row_click(self.items[0])
            app.key_activate()
        self.assertEqual(seen, [self.items[0]])


# ------------------------------------------------------------------------------------------ menus

class Menus(GuiCase):
    def popup(self, item):
        return labels(app.build_card_menu(item))

    def test_failed_item_offers_retry_options_and_an_update(self):
        it = mk(1, "failed")
        it.error = "ERROR: Unable to extract uploader id"
        app.items.append(it)
        app._items_changed()
        pump(80)
        found = self.popup(it)
        self.assertTrue(any(x.startswith("Retry") for x in found))
        for wanted in ("Update yt-dlp, then retry", "Options …", "Remove", "Copy error message"):
            self.assertIn(wanted, found)

    def test_finished_item_offers_the_file(self):
        it = mk(2, "done")
        it.path = "/nonexistent/file.mp4"
        app.items.append(it)
        app._items_changed()
        found = self.popup(it)
        self.assertIn("Show in folder", found)
        self.assertIn("Copy link", found)
        self.assertFalse(any(x.startswith("Retry") for x in found))

    def test_running_and_paused_items(self):
        running, paused = mk(1, "downloading"), mk(2, "paused")
        app.items.extend([running, paused])
        app._items_changed()
        found = self.popup(running)
        self.assertEqual([x for x in found if x in ("Pause", "Cancel", "Resume")], ["Pause", "Cancel"])
        found = self.popup(paused)
        self.assertEqual([x for x in found if x in ("Pause", "Cancel", "Resume")], ["Resume", "Cancel"])

    def test_partial_data_can_be_thrown_away(self):
        it = mk(1, "paused")
        it.dests = [str(self.out / "x.mp4")]
        (self.out / "x.mp4.part").write_bytes(b"x" * 3_000_000)
        app.items.append(it)
        app._items_changed()
        found = self.popup(it)
        self.assertTrue(any(re.fullmatch(r"Start over \(delete .* partial data\)", x) for x in found), found)

    def test_several_selected_items_get_bulk_entries(self):
        a, b, c = mk(1, "failed"), mk(2, "downloading"), mk(3, "paused")
        app.items.extend([a, b, c])
        app._items_changed()
        app.selected = {a.id, b.id, c.id}
        found = self.popup(a)
        for wanted in ("Retry 1", "Pause 1", "Cancel 1", "Resume 1", "Copy 3 links", "Remove 3 items"):
            self.assertIn(wanted, found)

    def test_a_menu_entry_does_what_it_says(self):
        it = mk(1)
        app.items.append(it)
        app._items_changed()
        menu = app.build_card_menu(it)
        next(a for a in menu.actions() if a.text() == "Copy link").trigger()
        self.assertEqual(clip(), it.url)
        next(a for a in menu.actions() if a.text() == "Remove").trigger()
        self.assertEqual(app.items, [])

    def test_theme_is_switched_from_the_view_menu_and_remembered(self):
        app.items.append(mk(1))
        app._items_changed()
        self.addCleanup(lambda: (app.theme_mode.set("dark"), app.set_theme_mode()))
        app.menu_actions["Light theme"].trigger()
        pump(100)
        self.assertEqual((app.theme, mod.load_settings()["theme"]), ("light", "light"))
        self.assertTrue(app.menu_actions["Light theme"].isChecked())
        self.assertFalse(app.menu_actions["Dark theme"].isChecked())
        self.assertEqual(colour_at(app.items[0], "strip"), theme.COLORS["light"][theme.STATUS_COLOR["queued"]])
        self.assertEqual(app.palette().window().color().name(), theme.COLORS["light"]["bg"])

    def test_the_system_theme_is_followed_while_that_is_chosen(self):
        self.addCleanup(lambda: (app.theme_mode.set("dark"), app.set_theme_mode()))
        with mock.patch.object(theme, "system_theme", return_value="light"):
            app.theme_mode.set("system")
            app.set_theme_mode()
            self.assertEqual(app.theme, "light")
        with mock.patch.object(theme, "system_theme", return_value="dark"):
            app._system_theme_changed()
            self.assertEqual(app.theme, "dark")
            app.theme_mode.set("light")
            app.set_theme_mode()
            app._system_theme_changed()
            self.assertEqual(app.theme, "light", "a fixed choice does not follow the system")

    def test_number_shortcuts_switch_between_queue_history_and_log(self):
        for number, index in ((2, 1), (3, 2), (1, 0)):
            name = ("Queue", "History", "Log")[index]
            action = app.menu_actions[f"Show {name}"]
            self.assertEqual(action.shortcut().toString(), f"Ctrl+{number}")
            action.trigger()
            self.assertEqual((app.tabbar.currentIndex(), app.stack.currentIndex()), (index, index))

    def test_menu_bar_has_the_queue_commands(self):
        menus = app.menu_titles()
        self.assertEqual(list(menus), ["File", "Queue", "View", "Tools", "Help"])
        for wanted in ("Download / resume all", "Pause all", "Cancel running", "Retry failed", "Clear finished"):
            self.assertIn(wanted, menus["Queue"])
        self.assertIn("Settings …", menus["View"])
        self.assertIn("About simple-ytdlp", menus["Help"])


# ------------------------------------------------------------------ feedback: toast, notices, screens

class Feedback(GuiCase):
    def notice_text(self):
        seen = app.notice_shown()
        return seen["text"] if seen else None

    def test_toast_shows_and_hides_by_itself(self):
        app.toast("Hello toast", ms=200)
        pump(60)
        self.assertTrue(shown(app.toast_lbl))
        self.assertEqual(app.toast_lbl.text(), "Hello toast")
        inside = app.stack.rect().contains(app.toast_lbl.geometry())
        self.assertTrue(inside, "the toast sits inside the list area")
        pump(350)
        self.assertFalse(shown(app.toast_lbl))

    def test_adding_a_link_twice_says_so(self):
        app.add_urls([U("dup")])
        pump(20)
        app.add_urls([U("dup")])
        pump(30)
        self.assertEqual(app.toast_lbl.text(), "Already in the queue")
        self.assertEqual(len(app.items), 1)

    def finished(self, url, name="f.mp4", exists=True):
        item = mod.Item(url)
        item.added_mode, item.status, item.path = app.mode_key(), "done", str(self.out / name)
        if exists:
            (self.out / name).write_bytes(b"x")
        app.items.append(item)
        app._items_changed()
        return item

    def test_another_link_to_the_same_video_jumps_to_its_card(self):
        done = self.finished("https://www.youtube.com/watch?v=dupVID00001")
        app.add_urls(["https://youtu.be/dupVID00001?si=abc", "https://x.test/other"])
        pump(30)
        self.assertEqual(len(app.items), 2, "the same video must not get a second card")
        self.assertEqual(app.selected, {done.id})
        app.add_urls(["https://youtu.be/dupVID00001"])
        self.assertEqual(app.toast_lbl.text(), "Already downloaded")

    def test_the_same_video_in_another_format_is_another_download(self):
        self.finished("https://youtu.be/fmtVID00001")
        app.kind_var.set("audio")
        app.add_urls(["https://youtu.be/fmtVID00001"])
        self.assertEqual(len(app.items), 2)
        self.assertEqual(app.items[1].added_mode, "mp3")
        self.assertNotIn("name", app.items[1].overrides, "video and mp3 do not share a file name")

    def test_another_quality_of_the_same_video_gets_its_own_file_name(self):
        app.quality_var.set(mod.quality_label("video1080"))
        app.sync_mode_options()
        app.add_urls(["https://youtu.be/qltVID00001"])
        app.quality_var.set(mod.quality_label("video720"))
        app.sync_mode_options()
        app.add_urls(["https://youtu.be/qltVID00001"])
        self.assertEqual(len(app.items), 2)
        self.assertEqual(app.items[1].overrides["name"], "%(title)s [Up to 720p]")
        self.assertIn("file named by quality", mod.overrides_summary(app.items[1].overrides))

    def test_a_finished_download_whose_file_is_gone_is_downloaded_again(self):
        gone = self.finished("https://youtu.be/gonVID00001", exists=False)
        app.toast("x")
        app.add_urls(["https://youtu.be/gonVID00001"])
        self.assertEqual(len(app.items), 1)
        self.assertIsNot(app.items[0], gone)
        self.assertNotIn("Already", app.toast_lbl.text())

    def test_history_skips_a_video_that_is_still_on_disk_but_not_one_that_was_deleted(self):
        (self.out / "h.mp4").write_bytes(b"x")
        app.history = [{"title": "H", "url": "https://youtu.be/hisVID00001", "path": str(self.out / "h.mp4"),
                        "mode": "video", "time": time.time()},
                       {"title": "G", "url": "https://youtu.be/hisVID00002", "path": str(self.out / "nope.mp4"),
                        "mode": "video", "time": time.time()}]
        self.addCleanup(lambda: (setattr(app, "history", []), app.refresh_history()))
        app.arch_var.set(True)
        app.add_urls(["https://youtu.be/hisVID00001"])
        self.assertEqual(app.items, [])
        self.assertIn("History", app.toast_lbl.text())
        app.add_urls(["https://youtu.be/hisVID00002"])
        self.assertEqual(len(app.items), 1, "the file was deleted: download it again")
        app.arch_var.set(False)
        self.addCleanup(app.arch_var.set, True)
        app.add_urls(["https://youtu.be/hisVID00001"])
        self.assertEqual(len(app.items), 2, "with the setting off it is always added")

    def test_yt_dlps_own_archive_is_not_used_by_the_window(self):
        app.arch_var.set(True)
        self.assertIs(app.snapshot()["archive"], False)

    def test_notices_by_priority(self):
        app.set_notice("update", "New version", actions=[("Release page", lambda: None)])
        pump(30)
        self.assertTrue(shown(app.notice))
        self.assertEqual(app.notice_shown()["actions"], ["Release page"])
        app.set_notice("setup", "Setting up", busy=True, dismiss=False)
        pump(30)
        self.assertEqual(self.notice_text(), "Setting up")
        app.clear_notice("setup")
        pump(30)
        self.assertEqual(self.notice_text(), "New version")
        app.clear_notice("update")
        pump(30)
        self.assertFalse(shown(app.notice))

    def test_the_buttons_of_a_notice_work_and_it_can_be_dismissed(self):
        from PySide6.QtWidgets import QPushButton
        pressed = []
        app.set_notice("update", "New version", actions=[("Go", lambda: pressed.append(1))])
        pump(30)
        buttons = {b.text() or b.accessibleName(): b for b in app.notice.findChildren(QPushButton)}
        buttons["Go"].click()
        self.assertEqual(pressed, [1])
        buttons["✕"].click()
        pump(30)
        self.assertNotIn("update", app.notices)
        self.assertFalse(shown(app.notice))

    def test_empty_list_shows_the_welcome_screen(self):
        pump(50)
        self.assertIs(app.queue_pages.currentWidget(), app.empty)
        self.assertEqual(app.empty_title.text(), "Paste a link to get started")
        app.items.append(mk(1))
        app._items_changed()
        pump(50)
        self.assertIs(app.queue_pages.currentWidget(), app.view)

    def test_first_start_and_failed_setup_screens(self):
        with mock.patch.object(mod, "find_ytdlp", lambda: None):
            app.set_tools_busy(True, "Setting up: downloading yt-dlp (first start only) …")
            pump(50)
            self.assertEqual(app.empty_title.text(), "Setting up …")
            self.assertTrue(shown(app.empty_bar))
            self.assertFalse(shown(app.empty_actions))
            self.assertFalse(shown(app.notice), "the bar would repeat what the big screen says")
            app.items.append(mk(1))
            app._items_changed()
            pump(50)
            self.assertFalse(app.start_btn.isEnabled())
            self.assertTrue(shown(app.notice), "with links in the list the bar is the only hint")
            app._drop(list(app.items))
            app._items_changed()
            app.set_tools_busy(False)
            app.setup_error = "Could not download yt-dlp."
            app._update_empty()
            pump(50)
            self.assertEqual(app.empty_title.text(), "Setup did not finish")
            self.assertTrue(shown(app.empty_retry))
            self.assertFalse(shown(app.empty_bar))
            app.setup_error = ""
        app._update_empty()
        self.assertTrue(shown(app.empty_actions))

    def test_footer_buttons_appear_when_they_make_sense(self):
        pump(30)
        self.assertFalse(shown(app.clear_btn))
        self.assertFalse(shown(app.stop_btn))
        app.items.extend([mk(1, "done"), mk(2)])
        app._items_changed()
        pump(50)
        self.assertTrue(shown(app.clear_btn))
        self.assertEqual(app.start_btn.text(), "Download all (1)")
        app.clear_btn.click()
        pump(30)
        self.assertEqual([it.status for it in app.items], ["queued"])

    def test_tab_order_follows_the_visual_order(self):
        app.items.extend([mk(1, "done"), mk(2), mk(3, "downloading")])
        app._items_changed()
        pump(50)
        order, w = [], app.url_entry
        for _ in range(200):
            w = w.nextInFocusChain()
            if w is app.url_entry:
                break
            order.append(w)
        wanted = [app.paste_btn, app.add_btn, app.quality_combo, app.settings_btn, app.view, app.folder_btn,
                  app.clear_btn, app.stop_btn, app.start_btn]
        places = [order.index(w) for w in wanted]
        self.assertEqual(places, sorted(places))

    def test_window_title_shows_the_overall_progress(self):
        a, b = mk(1, "done"), mk(2, "downloading")
        b.pct = 50
        app.items.extend([a, b])
        app.batch_ids, app.running = {a.id, b.id}, True
        app._items_changed()
        pump(30)
        self.assertTrue(app.windowTitle().startswith("75%"), app.windowTitle())
        app.running = False
        app._update_title()
        self.assertEqual(app.windowTitle(), app.base_title)

    def test_the_folder_button_names_the_folder_and_offers_recent_ones(self):
        other = gs.scratch_dir("other-")
        first = app.out_var.get()
        app.set_out_dir(str(other))
        self.assertIn(other.name[-8:], app.folder_btn.text())
        app._fill_folder_menu()
        entries = labels(app.folder_menu)
        self.assertEqual(entries[:2], ["Change folder …", "Open folder"])
        self.assertTrue(any(Path(first).name in e for e in entries[2:]), entries)
        with mock.patch.object(app, "pick_folder", return_value=first):
            app.folder_menu.actions()[0].trigger()
        self.assertEqual(app.out_var.get(), first)


class QueueExtras(GuiCase):
    def test_low_disk_space_shows_a_notice_and_a_full_disk_fails_the_download_clearly(self):
        with mock.patch.object(mod, "free_space", lambda path: 200 << 20):
            app.check_disk()
        self.assertIn("disk", app.notices)
        with mock.patch.object(mod, "free_space", lambda path: 10 << 20):
            it = add(U("nospace"))
            app.start_item(it)
        self.assertEqual(it.status, "failed")
        self.assertIn("disk is full", mod.friendly_error(it.error))
        with mock.patch.object(mod, "free_space", lambda path: 500 << 30):
            app.check_disk()
        self.assertNotIn("disk", app.notices)

    def test_the_queue_can_be_started_at_a_set_time(self):
        it = add(U("later"))
        with mock.patch.object(app, "ask_text", return_value="03:15"):
            app.schedule_start()
        self.assertIn("03:15", app.notice_shown()["text"])
        self.assertEqual(it.status, "queued")
        app.start_at = time.time() - 1                       # the time has come
        app._schedule_tick()
        self.assertIsNone(app.start_at)
        self.assertTrue(wait(lambda: it.status == "done", 30), it.status)

    def test_a_bad_time_is_refused(self):
        with mock.patch.object(app, "ask_text", return_value="25:99"):
            app.schedule_start()
        self.assertIsNone(app.start_at)
        self.assertIn("02:30", app.toast_lbl.text())

    def test_sleep_or_shutdown_follows_the_queue_after_a_countdown(self):
        it = add(U("power1"))
        app.after_var.set("shutdown")
        self.assertTrue(app.menu_actions["Shut the computer down"].isChecked())
        app._power_win = None
        started = []
        with mock.patch.object(app, "_run_power", lambda kind: started.append(kind)):
            app.start_all()
            self.assertTrue(wait(lambda: it.status == "done" and app._power_win is not None, 30))
            self.assertEqual(app.after_var.get(), "none", "the choice is used up")
            self.assertTrue(app.menu_actions["Do nothing"].isChecked())
            self.assertEqual(started, [], "there is a countdown first")
            self.assertIn("Shutting down in", app._power_win.label.text())
            app._power_win.reject()                          # Cancel
            pump(1300)
            self.assertEqual(started, [])
            app.power_countdown("sleep", seconds=1)          # left alone, it goes through
            self.assertTrue(wait(lambda: started == ["sleep"], 6))

    def test_nothing_happens_when_the_queue_only_failed(self):
        it = add(U("fail_power"))
        app.after_var.set("shutdown")
        app._power_win = None
        app.start_all()
        self.assertTrue(wait(lambda: it.status == "failed", 20))
        pump(200)
        self.assertIsNone(app._power_win)
        app.after_var.set("none")


class SearchSortDragAndIcon(GuiCase):
    def fill(self):
        for n, (title, channel, secs, status) in enumerate((("Zebra documentary", "Nature", 3000, "queued"),
                                                            ("Alpine hike", "Outdoor", 600, "done"),
                                                            ("Mountain bike trails", "Outdoor", 1200, "failed"),
                                                            ("Bread baking", "Kitchen", 300, "queued"))):
            it = mk(n, status, title)
            it.uploader, it.duration = channel, secs
            app.items.append(it)
        app._items_changed()
        pump(50)
        return list(app.items)

    def titles(self):
        return [it.title.split()[0] for it in app.view.rows]

    def test_the_search_narrows_the_list_and_selection_stays_inside_it(self):
        items = self.fill()
        self.assertTrue(shown(app.queue_search))
        QTest.keyClicks(app.queue_search, "outdoor")
        pump(30)
        self.assertEqual(self.titles(), ["Alpine", "Mountain"])
        self.assertEqual(app.view.model().rowCount(), 2)
        self.assertEqual(len(app.items), 4, "nothing is removed")
        app.select_all()
        self.assertEqual(app.selected, {items[1].id, items[2].id})
        app.clear_selection()
        app.key_move(2)
        self.assertEqual(app.selected, {items[2].id}, "End goes to the last one shown")
        app.queue_filter.set("no such thing")
        pump(30)
        self.assertEqual((self.titles(), app.queue_pages.currentWidget()), ([], app.view))
        self.assertTrue(shown(app.queue_search), "the way back must stay visible")
        app.queue_filter.set("")
        self.assertEqual(len(app.view.rows), 4)
        app.view.touch(items[0])                               # must not trip over rows that are hidden
        app.queue_filter.set("bread")
        app.view.touch(items[0])
        app.view.scroll_to(items[0])
        app.queue_filter.set("")

    def test_the_search_field_only_shows_when_there_is_something_to_search(self):
        self.assertFalse(shown(app.queue_search))
        self.fill()
        self.assertTrue(shown(app.queue_search))
        app.select_tab(1)
        self.assertFalse(shown(app.queue_search), "it belongs to the queue")
        app.menu_actions["Search …"].trigger()
        self.assertEqual(app.tabbar.currentIndex(), 0)
        self.assertTrue(shown(app.queue_search))

    def test_sorting_reorders_the_real_list(self):
        self.fill()
        app.menu_actions["Title"].trigger()
        self.assertEqual(self.titles(), ["Alpine", "Bread", "Mountain", "Zebra"])
        self.assertEqual([it.title.split()[0] for it in app.items], self.titles(), "downloads start from the top")
        app.sort_queue("Title")
        self.assertEqual(self.titles(), ["Zebra", "Mountain", "Bread", "Alpine"], "again: the other way round")
        app.sort_queue("Length")
        self.assertEqual(self.titles(), ["Bread", "Alpine", "Mountain", "Zebra"])
        app.sort_queue("Status")
        self.assertEqual([it.status for it in app.items], ["queued", "queued", "failed", "done"])
        app.sort_queue("Channel")
        self.assertEqual(self.titles(), ["Bread", "Zebra", "Alpine", "Mountain"])
        self.assertIn("Sort by", app.menu_titles()["Queue"])

    def test_in_a_narrow_window_the_search_field_makes_room_for_the_summary(self):
        self.fill()
        self.addCleanup(lambda: app.resize(920, 760))
        with mock.patch.object(app.summary, "minimumSizeHint", lambda: win.QSize(420, 20)):   # a long summary
            app.resize(760, 560)
            pump(100)
            self.assertFalse(shown(app.queue_search))
            self.assertTrue(shown(app.sort_btn))
            app.focus_search()
            pump(50)
            self.assertTrue(shown(app.queue_search), "asked for by Ctrl+F it comes back")
            app.queue_filter.set("bread")
            app.view.setFocus()
            app._show_queue_tools()
            self.assertTrue(shown(app.queue_search), "a search that is in use stays in sight")
            app.queue_filter.set("")
            app.resize(1300, 760)
            pump(100)
            self.assertTrue(shown(app.queue_search))

    def test_the_sort_button_next_to_the_search_does_the_same_as_the_menu(self):
        self.assertFalse(shown(app.sort_btn), "nothing to sort yet")
        self.fill()
        self.assertTrue(shown(app.sort_btn))
        self.assertEqual(labels(app.sort_menu), ["Title", "Channel", "Length", "Size", "Status"])
        next(a for a in app.sort_menu.actions() if a.text() == "Length").trigger()
        self.assertEqual(self.titles(), ["Bread", "Alpine", "Mountain", "Zebra"])
        app.select_tab(2)
        self.assertFalse(shown(app.sort_btn), "it belongs to the queue")
        app.select_tab(0)
        self.assertTrue(shown(app.sort_btn))

    def test_finished_files_can_be_dragged_out_of_the_window(self):
        items = self.fill()
        done, waiting = items[1], items[0]
        done.path = str(self.out / "alpine.mp4")
        self.assertEqual(app.drag_files(done), [], "the file is gone: nothing to drag")
        (self.out / "alpine.mp4").write_bytes(b"x")
        other = mk(9, "done", "Second file")
        other.path = str(self.out / "second.mp4")
        (self.out / "second.mp4").write_bytes(b"y")
        app.items.append(other)
        app._items_changed()
        self.assertEqual(app.drag_files(done), [done.path])
        self.assertEqual(app.drag_files(waiting), [])
        app.selected = {done.id, other.id, waiting.id}
        self.assertEqual(app.drag_files(done), [done.path, other.path], "the selection comes along")
        app.selected = set()
        started = []
        with mock.patch.object(queue.QDrag, "exec", lambda drag, *a: started.append(drag.mimeData().urls()) or Qt.CopyAction):
            self.assertFalse(app.view.start_drag(waiting))
            lay = card(done)
            spot = lay["at"].topLeft() + lay["title"].center()
            port = app.view.viewport()
            QTest.mousePress(port, Qt.LeftButton, Qt.NoModifier, spot)
            self.assertEqual(started, [], "a press alone is a click")
            from PySide6.QtCore import QPointF
            from PySide6.QtGui import QMouseEvent
            there = QPointF(spot + QPoint(40, 30))
            move = QMouseEvent(QMouseEvent.MouseMove, there, port.mapToGlobal(there), Qt.NoButton, Qt.LeftButton,
                               Qt.NoModifier)
            qt.sendEvent(port, move)
            QTest.mouseRelease(port, Qt.LeftButton, Qt.NoModifier, there.toPoint())
        self.assertEqual(len(started), 1)
        self.assertEqual([Path(u.toLocalFile()) for u in started[0]], [Path(done.path)])

    def test_the_icon_carries_the_progress_while_downloads_run(self):
        plain = theme.icon_pixmap(64, dpr=1.0).toImage()
        half = theme.icon_pixmap(64, dpr=1.0, progress=50).toImage()
        self.assertEqual(half.pixelColor(16, 54).name(), "#4ade80", "the done part of the bar")
        self.assertNotEqual(half.pixelColor(48, 54).name(), "#4ade80")
        self.assertNotEqual(plain.pixelColor(16, 54).name(), "#4ade80")
        a, b = mk(1, "done"), mk(2, "downloading")
        b.pct = 50
        app.items.extend([a, b])
        app.batch_ids, app.running = {a.id, b.id}, True
        with mock.patch.object(theme, "app_icon", wraps=theme.app_icon) as drawn:
            app._items_changed()
            self.assertEqual((app.icon_percent, drawn.call_args.args), (75, (75,)))
            b.pct = 50.4
            app._update_title()
            self.assertEqual(drawn.call_count, 1, "no new icon for a change nobody can see")
            app.running = False
            app._update_title()
            self.assertEqual((app.icon_percent, drawn.call_args.args), (None, (None,)))
        shown_icon = app.windowIcon().pixmap(64, 64).toImage()
        self.assertNotEqual(shown_icon.pixelColor(16, 54).name(), "#4ade80", "the plain icon is back")


class Groups(GuiCase):
    """The videos of a playlist or subscription sit under one header: folded, acted on and filed together."""

    def setUp(self):
        super().setUp()
        app.groups.clear()
        self.addCleanup(app.groups.clear)
        self.addCleanup(app.group_folder_var.set, True)

    def playlist(self, count=3, title="My Mix: best/of"):
        gid = app.new_group(f"p:test{len(app.groups)}", title, "playlist")
        members = []
        for n in range(count):
            it = mk(100 + len(app.items), title=f"Track {n}")
            it.group = gid
            app.items.append(it)
            members.append(it)
        app._items_changed()
        pump(30)
        return app.groups[gid], members

    def kinds(self):
        return ["G" if isinstance(r, mod.Group) else "i" for r in app.view.rows]

    def test_a_playlist_arrives_as_a_group_with_a_header(self):
        app.single_var.set(False)
        self.addCleanup(app.single_var.set, True)
        with mock.patch.object(app, "_pick_playlist", lambda info: info["entries"][:3]):
            app.add_urls([U("playlist1")])
            self.assertTrue(wait(lambda: len(app.items) == 3, 15))
        group = next(iter(app.groups.values()))
        self.assertEqual((group.title, group.kind, group.collapsed, group.folder), ("My Test Playlist", "playlist", False, True))
        self.assertEqual(self.kinds(), ["G", "i", "i", "i"])
        self.assertEqual({it.group for it in app.items}, {group.id})
        head = card(group)
        self.assertEqual((head["text"]["tag"], head["primary_text"]), ("Playlist", "Download"))
        self.assertEqual(head["full"]["summary"].split("  ·  ")[0], "3 videos")
        self.assertEqual(head["at"].height(), queue.HEAD_H + queue.HEAD_GAP)
        self.assertLess(head["at"].height(), card(app.items[0])["at"].height(), "a header is lower than a card")
        self.assertEqual(app.tabbar.tabText(0), "Queue (3)", "headers are not downloads")

    def test_a_single_video_picked_from_a_playlist_is_no_group(self):
        app.single_var.set(False)
        self.addCleanup(app.single_var.set, True)
        with mock.patch.object(app, "_pick_playlist", lambda info: info["entries"][:1]):
            app.add_urls([U("playlist1")])
            self.assertTrue(wait(lambda: len(app.items) == 1 and app.items[0].status == "queued", 15))
        self.assertEqual((app.groups, app.items[0].group, self.kinds()), ({}, "", ["i"]))

    def test_folding_hides_the_members_and_the_header_still_tells(self):
        single = mk(1)
        app.items.append(single)
        group, members = self.playlist(4)
        members[0].status, members[1].status, members[1].pct = "done", "downloading", 50
        app.row_click(members[2])
        port = app.view.viewport()
        head = card(group)
        QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, head["at"].topLeft() + head["title"].center())
        self.assertTrue(group.collapsed)
        self.assertEqual(self.kinds(), ["i", "G"])
        self.assertEqual(app.selected, set(), "what is folded away is not selected any more")
        self.assertEqual(len(app.items), 5, "nothing is removed")
        summary = card(group)["full"]["summary"]
        self.assertTrue(summary.startswith("1 of 4 done  ·  1 downloading"), summary)
        self.assertEqual(card(group)["primary_text"], "Pause")
        app.select_all()
        self.assertEqual(app.selected, {single.id}, "selection works on what is shown")
        app.queue_filter.set("track 3")
        self.assertEqual(self.kinds(), ["G", "i"], "a search looks into folded groups")
        app.queue_filter.set("my mix")
        self.assertEqual(self.kinds(), ["G", "i", "i", "i", "i"], "the name of the group finds its members")
        app.queue_filter.set("")
        QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, card(group)["at"].topLeft() + card(group)["title"].center())
        self.assertFalse(group.collapsed)
        self.assertEqual(self.kinds(), ["i", "G", "i", "i", "i", "i"])

    def test_the_header_buttons_act_on_the_whole_group(self):
        group, members = self.playlist(3)
        port = app.view.viewport()
        with mock.patch.object(app, "start_item") as start:
            lay = card(group)
            spot = lay["at"].topLeft() + lay["primary"].center()
            QTest.mousePress(port, Qt.LeftButton, Qt.NoModifier, spot)
            QTest.mouseRelease(port, Qt.LeftButton, Qt.NoModifier, spot)
        start.assert_called_once_with(members[0])
        self.assertFalse(group.collapsed, "a button does not fold the group")
        members[0].status = members[1].status = "downloading"
        with mock.patch.object(app, "pause_item") as pause:
            app.group_primary(group)
        self.assertEqual(pause.call_count, 3)
        members[0].status, members[1].status = "paused", "done"
        with mock.patch.object(app, "resume_item") as resume:
            app.group_primary(group)
        self.assertEqual(resume.call_count, 3)
        for it in members:
            it.status = "done"
        self.assertEqual((mod.group_action(members), card(group)["primary"]), ("", None), "nothing left to do")
        with mock.patch.object(app, "group_menu") as menu:
            lay = card(group)
            spot = lay["at"].topLeft() + lay["more"].center()
            QTest.mousePress(port, Qt.LeftButton, Qt.NoModifier, spot)
            QTest.mouseRelease(port, Qt.LeftButton, Qt.NoModifier, spot)
        menu.assert_called_once()

    def test_the_group_menu(self):
        group, members = self.playlist(3)
        members[0].status = "done"
        menu = app.build_group_menu(group)
        entries = labels(menu)
        self.assertEqual(entries, ["Download all", "Pause all", "Retry failed", "Quality for all", "Save in its own folder",
                                   "Choose folder …", "Open folder", "Fold", "Clear finished", "Remove the whole group"])
        state = {a.text(): a.isEnabled() for a in menu.actions()}
        self.assertEqual((state["Download all"], state["Pause all"], state["Retry failed"]), (True, False, False))
        quality = next(a.menu() for a in menu.actions() if a.text() == "Quality for all")
        next(a for a in quality.actions() if a.text() == "Audio · MP3").trigger()
        self.assertEqual([it.wanted_mode for it in members], ["video", "mp3", "mp3"], "only what still waits")
        self.assertIn("2 downloads", app.toast_lbl.text())
        next(a for a in menu.actions() if a.text() == "Clear finished").trigger()
        self.assertEqual(len(app.items), 2)
        next(a for a in app.build_group_menu(group).actions() if a.text() == "Remove the whole group").trigger()
        self.assertEqual((app.items, app.groups), ([], {}), "a group without downloads is gone")

    def test_a_group_gets_a_folder_of_its_own(self):
        group, members = self.playlist(2, title="My Mix: best/of")
        out = Path(app.out_var.get())
        self.assertEqual(app.group_out_dir(members[0], out), out / "My Mix best of")
        self.assertEqual(app.group_out_dir(mk(1), out), out, "single videos stay where they were")
        (WORK / "args.log").unlink(missing_ok=True)
        app.start_item(members[0])
        self.assertTrue(wait(lambda: all(it.status == "done" for it in members), 40), [it.status for it in members])
        self.assertTrue(all(Path(it.path).parent == out / "My Mix best of" for it in members), members[0].path)
        own = next(a for a in app.build_group_menu(group).actions() if a.text() == "Save in its own folder")
        self.assertTrue(own.isChecked())
        own.trigger()
        self.assertEqual((group.folder, app.group_out_dir(members[0], out)), (False, out))
        app.group_folder_var.set(False)
        other, _ = self.playlist(2, title="Another")
        self.assertFalse(other.folder, "the setting decides for new groups")
        self.assertTrue(mod.load_history()[-1]["group"] == "My Mix: best/of")

    def test_a_folder_can_be_chosen_for_a_group_and_for_a_single_download(self):
        music, special = gs.scratch_dir("music-"), gs.scratch_dir("special-")
        group, members = self.playlist(3, title="Album")
        out = Path(app.out_var.get())
        with mock.patch.object(app, "pick_folder", return_value=str(music)) as pick:
            next(a for a in app.build_group_menu(group).actions() if a.text() == "Choose folder …").trigger()
        pick.assert_called_once()
        self.assertEqual(group.path, str(music))
        self.assertEqual(app.group_out_dir(members[0], out), music, "the chosen folder, not one named after the group")
        menu = app.build_group_menu(group)
        own = next(a for a in menu.actions() if a.text() == "Save in its own folder")
        self.assertFalse(own.isEnabled() or own.isChecked(), "the chosen folder has the say")

        dialog = dialogs.ItemDialog(app, members[1])
        self.addCleanup(dialog.close)
        self.assertIn("Standard", dialog.out_lbl.text())
        with mock.patch.object(app, "pick_folder", return_value=str(special)):
            dialog.choose_folder()
        self.assertIn(special.name[-6:], dialog.out_lbl.text())
        dialog.apply()
        self.assertEqual(members[1].overrides.get("out"), str(special))
        self.assertIn("folder", card(members[1])["full"]["meta"])
        self.assertEqual(app.group_out_dir(members[1], out), special, "the single download's folder beats the group's")

        app._save_queue()
        self.assertEqual(Group_from(group).path, str(music), "the choice is kept for the next start")

        app.start_item(members[0])
        self.assertTrue(wait(lambda: all(it.status == "done" for it in members), 40), [it.status for it in members])
        self.assertEqual([Path(it.path).parent for it in members], [music, special, music])
        next(a for a in app.build_group_menu(group).actions() if a.text() == "Use the standard folder").trigger()
        self.assertEqual((group.path, app.group_out_dir(members[0], out)), ("", out / "Album"))
        again = dialogs.ItemDialog(app, members[1])
        self.addCleanup(again.close)
        again.set_folder("")
        again.apply()
        self.assertNotIn("out", members[1].overrides)

    def test_a_subscription_keeps_its_folder_for_the_videos_to_come(self):
        shows = gs.scratch_dir("shows-")
        channel = {"title": "Nature Channel", "is_playlist": True, "entries": [{"url": U("old1"), "title": "Old"}]}
        app.subscriptions.clear()
        self.addCleanup(app.subscriptions.clear)
        self.addCleanup(mod.save_subscriptions, [])
        with mock.patch.object(mod, "fetch_info", lambda url, **kw: channel if "@" in url else None), \
                mock.patch.object(app, "start_all"):
            done = []
            app.subscribe("https://www.youtube.com/@nature", done=done.append)
            self.assertTrue(wait(lambda: done, 10))
            app.open_subscriptions()
            window = app.subs_win
            self.addCleanup(window.close)
            self.assertEqual(window.rows()[0][3], "Standard")
            self.assertEqual(len(window.selected_urls()), 1, "the only one there is is selected")
            window.tree.clearSelection()
            with mock.patch.object(app, "pick_folder", return_value=str(shows)) as pick:
                window.choose_folder()
                pick.assert_not_called()
                self.assertIn("Select a subscription", app.toast_lbl.text())
                window.tree.topLevelItem(0).setSelected(True)
                window.choose_folder()
            self.assertEqual((app.subscriptions[0]["out"], mod.load_subscriptions()[0]["out"]), (str(shows), str(shows)))
            self.assertIn(shows.name[-6:], window.rows()[0][3])
            channel["entries"] = [{"url": U("new1"), "title": "New"}, *channel["entries"]]
            app.check_subscriptions(manual=True)
            self.assertTrue(wait(lambda: len(app.items) == 1, 10))
            group = next(iter(app.groups.values()))
            self.assertEqual((group.path, app.group_out_dir(app.items[0], Path("/x"))), (str(shows), shows))
            window.tree.topLevelItem(0).setSelected(True)
            window.set_folder("")
            self.assertEqual((app.subscriptions[0]["out"], group.path, window.rows()[0][3]), ("", "", "Standard"))

    def test_groups_stay_together_when_sorting_and_moving(self):
        single = mk(1, title="Zzz single")
        app.items.append(single)
        group, members = self.playlist(3)
        late = mk(2, title="Aaa late")
        app.items.append(late)
        stray = mk(3, title="Stray member")
        stray.group = group.id
        app.items.append(stray)                                # arrives later, e.g. from a subscription
        app._items_changed()
        self.assertEqual([it.title for it in app.items],
                         ["Zzz single", "Track 0", "Track 1", "Track 2", "Stray member", "Aaa late"])
        app.row_click(late)
        app.move_selected(-1)
        self.assertEqual([it.title for it in app.items][:2], ["Zzz single", "Aaa late"], "over the whole group")
        app.move_selected(1)
        self.assertEqual(app.items[-1], late)
        app.row_click(members[0])
        app.move_selected(-1)
        self.assertEqual(app.items[1], members[0], "a member does not leave its group")
        app.move_selected(1)
        self.assertEqual([it.title for it in app.items][1:3], ["Track 1", "Track 0"])
        app.sort_queue("Title")
        titles = [it.title for it in app.items]
        self.assertEqual(titles, ["Aaa late", "Stray member", "Track 0", "Track 1", "Track 2", "Zzz single"])
        self.assertEqual(self.kinds(), ["i", "G", "i", "i", "i", "i", "i"])

    def test_groups_survive_a_restart(self):
        group, members = self.playlist(2)
        group.collapsed, group.folder = True, False
        app._save_queue()
        app._drop(list(app.items))
        app.groups.clear()
        app._restore_queue()
        back = next(iter(app.groups.values()))
        self.assertEqual((back.title, back.kind, back.collapsed, back.folder), ("My Mix: best/of", "playlist", True, False))
        self.assertEqual(self.kinds(), ["G"])
        self.assertEqual(len(app.items), 2)

    def test_new_videos_of_a_subscription_form_its_group(self):
        channel = {"title": "Nature Channel", "is_playlist": True, "entries": [{"url": U("old1"), "title": "Old"}]}
        app.subscriptions.clear()
        self.addCleanup(app.subscriptions.clear)
        self.addCleanup(mod.save_subscriptions, [])
        with mock.patch.object(mod, "fetch_info", lambda url, **kw: channel if "@" in url else None), \
                mock.patch.object(app, "start_all"):
            done = []
            app.subscribe("https://www.youtube.com/@nature", done=done.append)
            self.assertTrue(wait(lambda: done, 10))
            channel["entries"] = [{"url": U("new1"), "title": "New"}, {"url": U("new2"), "title": "Newer"}, *channel["entries"]]
            app.check_subscriptions(manual=True)
            self.assertTrue(wait(lambda: len(app.items) == 2, 10))
        group = next(iter(app.groups.values()))
        self.assertEqual((group.kind, group.title, card(group)["text"]["tag"]), ("subscription", "Nature Channel", "Subscription"))
        self.assertEqual({it.group for it in app.items}, {group.id})
        self.assertEqual(app.group_out_dir(app.items[0], Path("/x")), Path("/x") / "Nature Channel")

    def test_many_groups_and_items_stay_fast(self):
        t0 = time.monotonic()
        for g in range(40):
            gid = app.new_group(f"p:big{g}", f"Playlist {g}", "playlist")
            for n in range(100):
                it = mk(g * 100 + n)
                it.group = gid
                app.items.append(it)
        app._items_changed()
        pump(100)
        self.assertLess(time.monotonic() - t0, 4)
        self.assertEqual(len(app.view.rows), 4040)
        t0 = time.monotonic()
        for group in list(app.groups.values()):
            group.collapsed = True
        app._items_changed()
        pump(50)
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(len(app.view.rows), 40)


class Subscriptions(GuiCase):
    """New videos of subscribed channels and playlists are queued and downloaded by themselves."""

    def setUp(self):
        super().setUp()
        app.subscriptions.clear()
        app._subs_checking = False
        self.channel = {"title": "Nature Channel", "is_playlist": True,
                        "entries": [{"url": U(f"old{i}"), "title": f"Old video {i}"} for i in range(3)]}
        self.asked = []

        def fetch(url, **kw):
            self.asked.append((url, kw.get("newest")))
            return self.channel if "channel" in url or "list=" in url else {"title": "One video", "is_playlist": False}

        patch = mock.patch.object(mod, "fetch_info", fetch)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(app.subscriptions.clear)
        self.addCleanup(mod.save_subscriptions, [])

    def subscribe(self, url="https://www.youtube.com/@naturechannel"):
        result = []
        app.subscribe(url, done=result.append)
        self.assertTrue(wait(lambda: result, 10))
        return result[0]

    def test_subscribing_remembers_what_is_there_and_downloads_only_what_comes_later(self):
        self.assertTrue(self.subscribe())
        sub = app.subscriptions[0]
        self.assertEqual(sub["url"], "https://www.youtube.com/@naturechannel/videos", "a channel's list of videos")
        self.assertEqual((sub["title"], sub["mode"], len(sub["seen"])), ("Nature Channel", "video", 3))
        self.assertEqual(self.asked[-1][1], mod.SUBSCRIPTION_NEWEST, "only the newest entries are looked at")
        self.assertEqual(mod.load_subscriptions()[0]["title"], "Nature Channel")
        self.assertEqual(app.items, [], "what is there already is not downloaded")
        app.check_subscriptions(manual=True)
        self.assertTrue(wait(lambda: not app._subs_checking, 10))
        self.assertEqual(app.items, [])
        self.assertEqual(app.toast_lbl.text(), "No new videos")

        self.channel["entries"] = [{"url": U("new2"), "title": "Newest"}, {"url": U("new1"), "title": "Newer"},
                                   *self.channel["entries"]]
        with mock.patch.object(app, "start_all") as start:
            app.check_subscriptions(manual=True)
            self.assertTrue(wait(lambda: len(app.items) == 2, 10))
            start.assert_called_once()
        self.assertEqual([it.url for it in app.items], [U("new1"), U("new2")], "in the order they came out")
        pump(30)
        self.assertIn("2 new video(s), 2 added", self.log_text())
        app._drop(list(app.items))
        app.check_subscriptions(manual=True)
        self.assertTrue(wait(lambda: not app._subs_checking, 10))
        self.assertEqual(app.items, [], "seen once, never queued again")

    def test_checks_happen_only_when_they_are_due(self):
        self.subscribe()
        before = len(self.asked)
        app.check_subscriptions()
        pump(200)
        self.assertEqual(len(self.asked), before, "it was looked at a moment ago")
        app.subscriptions[0]["checked"] = time.time() - mod.SUBSCRIPTION_INTERVAL - 5
        app.check_subscriptions()
        self.assertTrue(wait(lambda: len(self.asked) == before + 1 and not app._subs_checking, 10))
        self.assertGreater(app.subscriptions[0]["checked"], time.time() - 60)

    def test_a_single_video_or_the_same_channel_twice_is_refused(self):
        self.assertFalse(self.subscribe(U("single")))
        self.assertIn("not a channel or playlist", app.toast_lbl.text())
        self.assertTrue(self.subscribe())
        self.assertFalse(self.subscribe("https://youtube.com/@naturechannel/"))
        self.assertIn("already", app.toast_lbl.text())
        self.assertEqual(len(app.subscriptions), 1)

    def test_the_format_chosen_when_subscribing_is_used_for_new_videos(self):
        app.kind_var.set("audio")
        self.subscribe("https://x.test/playlist?list=PLsongs")
        app.kind_var.set("video")
        self.channel["entries"].insert(0, {"url": U("song9"), "title": "New song"})
        with mock.patch.object(app, "start_all"):
            app.check_subscriptions(manual=True)
            self.assertTrue(wait(lambda: len(app.items) == 1, 10))
        self.assertEqual(app.items[0].wanted_mode, "mp3")

    def test_a_channel_that_cannot_be_read_is_tried_again_later_and_the_window_lists_them(self):
        self.subscribe()
        self.channel = None
        app.subscriptions[0]["checked"] = 0
        app.check_subscriptions()
        self.assertTrue(wait(lambda: not app._subs_checking and app.subscriptions[0]["checked"] > 0, 10))
        pump(30)
        self.assertIn("could not be checked", self.log_text())
        app.open_subscriptions()
        first = app.subs_win
        self.addCleanup(first.close)
        app.open_subscriptions()
        self.assertIs(app.subs_win, first)
        self.assertEqual([r[:2] for r in first.rows()], [["Nature Channel", "Video · Best quality"]])
        first.tree.topLevelItem(0).setSelected(True)
        first.remove()
        self.assertEqual((first.rows(), app.subscriptions, mod.load_subscriptions()), ([], [], []))
        self.assertIn("Subscriptions …", app.menu_titles()["Tools"])


def i18n_texts():
    import importlib
    return importlib.import_module("simple_ytdlp.lang_de").TEXTS


class SubscriptionRules(GuiCase):
    """A subscription can keep only its newest videos and leave Shorts and live streams out."""

    def setUp(self):
        super().setUp()
        app.groups.clear()
        self.trashed = []
        self.sub = {"url": "https://x.test/list", "title": "Nature", "mode": "video", "seen": []}
        app.subscriptions[:] = [self.sub]

        def trash(path):
            self.trashed.append(Path(path).name)
            Path(path).unlink()
            return True
        patch = mock.patch.object(app, "trash", trash)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(mod.save_subscriptions, [])
        self.addCleanup(app.subscriptions.clear)

    def files(self, count):
        for n in range(count):
            path = self.out / f"v{n}.mp4"
            path.write_text("x")
            mod.remember_file(self.sub, U(f"v{n}"), str(path))

    def test_a_limit_is_asked_for_and_only_then_clears_the_oldest_files_away(self):
        self.files(4)
        (self.out / "mine.mp4").write_text("x")
        with mock.patch.object(app, "ask", return_value=False) as ask:
            self.assertFalse(app.set_subscription_keep({self.sub["url"]}, 3))
            self.assertIn("right now: 1", ask.call_args[0][1])
        self.assertEqual((mod.keep_limit(self.sub), self.trashed), (0, []), "no without a yes")
        with mock.patch.object(app, "ask", return_value=True):
            self.assertTrue(app.set_subscription_keep({self.sub["url"]}, 3))
        self.assertEqual(self.trashed, ["v0.mp4"])
        self.assertEqual(len(mod.load_subscriptions()[0]["files"]), 3)
        self.assertTrue((self.out / "mine.mp4").exists(), "what it did not download is none of its business")
        with mock.patch.object(app, "ask") as ask:
            app.set_subscription_keep({self.sub["url"]}, 0)
            ask.assert_not_called()

    def test_a_finished_download_pushes_the_oldest_out(self):
        self.files(2)
        self.sub["keep"] = 2
        gid = app.new_group("s:" + mod.url_key(self.sub["url"]), "Nature", "subscription")
        app.add_urls([U("fresh1")], group=gid)
        self.assertTrue(wait(lambda: app.items and app.items[0].status == "queued", 15))
        app.start_all()
        self.assertTrue(wait(lambda: app.items[0].status == "done", 20))
        self.assertEqual(self.trashed, ["v0.mp4"])
        self.assertEqual([Path(f["path"]).name for f in self.sub["files"]][0], "v1.mp4")
        self.assertTrue(Path(app.items[0].path).exists())

    def test_a_file_the_system_does_not_take_stays_noted(self):
        self.files(2)
        self.sub["keep"] = 1
        with mock.patch.object(app, "trash", return_value=False):
            app._clear_surplus(self.sub)
        pump(30)
        self.assertEqual(len(self.sub["files"]), 2)
        self.assertIn("could not be moved to the trash", self.log_text())

    def test_the_real_trash_is_used(self):
        path = self.out / "really.txt"
        path.write_text("x")
        if win.App.trash(str(path)):                           # (some systems without a desktop have none)
            self.assertFalse(path.exists())
        self.assertFalse(win.App.trash(str(self.out / "never there.txt")))

    def test_a_check_leaves_out_what_the_rules_say(self):
        self.sub.update(no_shorts=True, no_live=True)
        found = {"is_playlist": True, "title": "Nature", "entries": [
            {"url": "https://www.youtube.com/shorts/abcdefghijk", "title": "Short"},
            {"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "title": "Now", "live_status": "is_live"},
            {"url": U("normal"), "title": "Normal"}]}
        with mock.patch.object(app, "start_all"):
            app._subscriptions_checked([(self.sub, found)], False)
        self.assertEqual([it.url for it in app.items], [U("normal")])
        self.assertTrue(app.items[0].overrides["no_live"])
        self.assertEqual(len(self.sub["seen"]), 3, "left out for good")
        pump(30)
        self.assertIn("2 new video(s) left out", self.log_text())
        wait(lambda: app.items[0].status == "queued", 15)
        app.start_all()
        self.assertTrue(wait(lambda: any("-o" in c for c in calls()), 15))
        self.assertIn(mod.NO_LIVE_FILTER, [c for c in calls() if "-o" in c][0])

    def test_the_window_shows_and_changes_the_rules(self):
        app.open_subscriptions()
        window = app.subs_win
        self.addCleanup(window.close)
        self.assertEqual(window.rows()[0][2], "All videos")
        window.shorts_check.click()
        window.live_check.click()
        self.assertEqual((self.sub["no_shorts"], self.sub["no_live"]), (True, True))
        self.assertEqual(window.rows()[0][2], "All videos · no Shorts · no live streams")
        with mock.patch.object(app, "ask", return_value=False):
            window.set_keep(5)
        self.assertEqual(window.keep_combo.currentText(), "All videos", "declined: shown as it is")
        with mock.patch.object(app, "ask", return_value=True):
            window.set_keep(5)
        self.assertEqual(window.keep_combo.currentText(), "The newest 5")
        window.tree.clearSelection()
        self.assertFalse(window.keep_combo.isEnabled())


class PlaylistAgain(GuiCase):
    """A playlist that is added again: what is new or missing is ticked, the rest is there already."""

    def setUp(self):
        super().setUp()
        app.groups.clear()
        app.single_var.set(False)
        self.addCleanup(app.single_var.set, True)
        history = list(app.history)
        self.addCleanup(lambda: app.history.__setitem__(slice(None), history))
        app.history.clear()
        self.dialogs = []

    def note(self, n, there=True):
        path = self.out / f"{n}.mp4"
        if there:
            path.write_text("x")
        app.history.append({"url": U(str(n)), "mode": "video", "path": str(path), "title": str(n), "time": 1})

    def add_playlist(self, choose=lambda d: d.choose()):
        def run(dialog):
            self.dialogs.append(dialog)
            choose(dialog)
        with mock.patch.object(dialogs.PlaylistDialog, "exec", run):
            app.add_urls([U("playlist1")])
            count = len(self.dialogs)
            self.assertTrue(wait(lambda: len(self.dialogs) > count or (self.dialogs and not any(
                it.status == "fetching" for it in app.items)), 15))
        pump(30)
        return self.dialogs[-1]

    def test_new_and_missing_videos_are_ticked(self):
        for n in (1, 2, 3):
            self.note(n)
        self.note(4, there=False)
        dialog = self.add_playlist()
        self.assertEqual(dialog.states, ["done"] * 3 + ["missing"] + ["new"] * 3)
        self.assertEqual(dialog.hint.text(), "3 of 7 videos are new  ·  3 downloaded already  ·  1 whose file is missing")
        self.assertIn("downloaded", dialog.list.item(0).text())
        self.assertEqual([it.url for it in app.items], [U(str(n)) for n in (4, 5, 6, 7)])
        self.assertEqual([it.album["track"] for it in app.items], [4, 5, 6, 7], "the place in the whole playlist")
        self.assertEqual(app.items[0].album["title"], "My Test Playlist")
        dialog = self.add_playlist(lambda d: d.reject())
        self.assertEqual(dialog.states, ["done"] * 3 + ["queued"] * 4)
        dialog.set_all(True)
        self.assertEqual(dialog.checked(), [True] * 3 + [False] * 4, "what waits already is not added twice")
        dialog.set_missing()
        self.assertFalse(dialog.add_btn.isEnabled())
        self.assertEqual(len(app.items), 4)

    def test_one_missing_song_goes_back_to_its_playlist(self):
        for n in range(1, 7):
            self.note(n)
        self.add_playlist()
        self.assertEqual([it.url for it in app.items], [U("7")])
        self.assertEqual(app.groups[app.items[0].group].title, "My Test Playlist", "so it lands in the same folder")

    def test_downloaded_ones_can_be_ticked_and_failed_ones_are_retried(self):
        self.note(1)
        failed, done = mod.Item(U("2")), mod.Item(U("3"))
        for it, status in ((failed, "failed"), (done, "done")):
            it.added_mode, it.status, it.title = "video", status, "x"
            app.items.append(it)
        app._items_changed()

        def choose(dialog):
            self.assertEqual(dialog.states[:3], ["done", "failed", "missing"])
            dialog.set_all(False)
            for i in (0, 1, 2):
                dialog.set_checked(i, True)
            dialog.choose()
        with mock.patch.object(app, "start_all"):
            self.add_playlist(choose)
        self.assertEqual(sorted(it.url for it in app.items), [U("1"), U("2"), U("3")])
        self.assertIn(failed, app.items)
        self.assertEqual(failed.status, "queued")
        self.assertNotIn(done, app.items, "replaced: its file is gone")

    def test_everything_is_ticked_when_downloaded_videos_are_not_skipped(self):
        self.note(1)
        app.arch_var.set(False)
        self.addCleanup(app.arch_var.set, True)
        dialog = self.add_playlist(lambda d: d.reject())
        self.assertEqual(dialog.checked(), [True] * 7)


class CoverTrouble(GuiCase):
    def test_a_cover_that_fails_does_not_cost_the_song(self):
        app.kind_var.set("audio")
        it = add(U("badcover"))
        app.start_all()
        self.assertTrue(wait(lambda: it.finished, 20))
        self.assertEqual((it.status, it.error), ("done", ""))
        runs = [c for c in calls() if "-o" in c]
        self.assertEqual(["--embed-thumbnail" in c for c in runs], [True, False])
        self.assertIn("--parse-metadata", runs[1], "the tags are still written")
        self.assertFalse((self.out / "failed.log").exists())

    def test_other_failures_are_not_tried_twice(self):
        app.kind_var.set("audio")
        it = add(U("fail_song"))
        app.start_all()
        self.assertTrue(wait(lambda: it.finished, 20))
        self.assertEqual(it.status, "failed")
        self.assertEqual(len([c for c in calls() if "-o" in c]), 1)


class PlaylistFormats(GuiCase):
    """The resolutions of playlist videos are looked up in the background, one at a time."""

    def setUp(self):
        super().setUp()
        app._formats_failed = 0
        app._formats_loading = False
        app.formats_timer.stop()
        for name, value in (("FORMATS_PAUSE", 20), ("FORMATS_REST", 60_000)):
            patch = mock.patch.object(app, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(app.formats_timer.stop)

    def fill(self, count, mode="video"):
        for n in range(count):
            it = mk(n)
            it.added_mode = mode
            app.items.append(it)
        app._items_changed()

    def test_cards_get_their_real_resolutions(self):
        self.fill(12)
        self.assertEqual(card(app.items[0])["quality_text"], "Best")
        self.assertTrue(wait(lambda: all(it.heights for it in app.items), 30))
        self.assertEqual(card(app.items[0])["quality_text"], "4K")
        self.assertIn("about", card(app.items[0])["full"]["status"])
        self.assertEqual(len(calls()), 12, "each one once")

    def test_music_out_of_sight_is_left_alone_and_downloads_come_first(self):
        self.fill(30, mode="mp3")
        seen = len(app.view.visible_items())
        self.assertLess(seen, 30)
        self.assertTrue(wait(lambda: sum(it.formats_asked for it in app.items) >= seen and not app._formats_loading, 30))
        pump(150)
        self.assertEqual(sum(it.formats_asked for it in app.items), seen)
        app.items[-1].added_mode = "video"
        self.assertIs(app._next_without_formats(), app.items[-1])
        app.items[0].status = "downloading"
        self.assertIsNone(app._next_without_formats())
        app.items[0].status = "queued"

    def test_after_several_failures_it_takes_a_rest(self):
        with mock.patch.object(mod, "fetch_info", return_value=None) as fetch:
            self.fill(10)
            self.assertTrue(wait(lambda: app._formats_failed == 3, 15))
            pump(200)
            self.assertEqual(fetch.call_count, 3)
            self.assertGreater(app.formats_timer.remainingTime(), 30_000)
        self.assertIn("trying again in a few minutes", self.log_text())


class InGerman(GuiCase):
    def test_a_window_started_in_german_speaks_german_and_still_works(self):
        import importlib
        i18n = importlib.import_module("simple_ytdlp.i18n")
        settings = dict(mod.load_settings())
        self.addCleanup(mod.save_settings, settings)
        self.addCleanup(i18n.set_language, "en")
        mod.save_settings({"language": "de", "bridge": False})
        app.save_timer.stop()
        mod.save_queue([])                                     # not what an earlier test left in the queue
        german = win.App(tray=False)
        self.addCleanup(gs.close_app, german)
        german.resize(920, 760)
        pump(50)
        self.assertEqual(list(german.menu_titles()), ["Datei", "Warteschlange", "Ansicht", "Extras", "Hilfe"])
        self.assertEqual(german.add_btn.text(), "Hinzufügen")
        self.assertEqual(german.url_entry.placeholderText(), "Link zu einem Video oder einer Playlist hier einfügen")
        self.assertEqual(german.empty_title.text(), "Füge einen Link ein, um loszulegen")
        self.assertEqual([german.tabbar.tabText(i) for i in range(3)], ["Warteschlange", "Verlauf", "Protokoll"])
        self.assertEqual(german.hist.headerItem().text(0), "Titel")
        combo = german.quality_combo
        self.assertEqual(combo.itemText(0), "Beste Qualität")
        combo.setCurrentIndex(3)
        self.assertEqual((combo.currentText(), german.mode_key()), ("Bis 1080p", "video1080"),
                         "shown in German, understood as before")
        german.kind_buttons["audio"].click()
        self.assertEqual((german.mode_key(), german.also_combo.currentText(), german.also_var.get()),
                         ("mp3", "Nein", "None"))
        german.kind_buttons["video"].click()
        item = mk(1, "paused")
        item.pct = 40
        german.items.extend([item, mk(2), mk(3)])
        german._items_changed()
        self.assertEqual(german.view.card(item)["full"]["status"], "Pausiert bei 40 %")
        self.assertEqual(german.view.card(item)["primary_text"], "Fortsetzen")
        self.assertEqual(german.start_btn.text(), "Alle fortsetzen (3)")
        self.assertEqual(german.tabbar.tabText(0), "Warteschlange (3)")
        self.assertIn("1 pausiert", german.summary.text())
        self.assertIn("Entfernen", labels(german.build_card_menu(item)))
        german.copy_links(german.items)
        self.assertEqual(german.toast_lbl.text(), "3 Links kopiert")
        german.set_notice("update", "A new version of simple-ytdlp is available: v9.9", actions=[("Update now", print)])
        self.assertEqual(german.notice_shown(), {"key": "update", "actions": ["Jetzt aktualisieren"],
                                                 "text": "Eine neue Version von simple-ytdlp ist verfügbar: v9.9"})
        dialog = dialogs.SettingsDialog(german)
        self.addCleanup(dialog.close)
        texts = dialog.texts()
        for wanted in ("Mit dem Computer starten", "Sprache", "Allgemein", "Anmeldung und Netzwerk", "Schließen"):
            self.assertIn(wanted, texts)
        self.assertEqual(dialog.windowTitle(), "Einstellungen")
        german_words = set(i18n._table.values())               # ('Profile' is English and German)
        leftovers = [t for t in texts if t in i18n._table and i18n._table[t] != t and t not in german_words]
        self.assertEqual(leftovers, [], "English texts that have a translation but were not translated")
        german.items.clear()

    def test_the_language_is_chosen_in_the_settings_and_kept(self):
        dialog = dialogs.SettingsDialog(app)
        self.addCleanup(dialog.close)
        dialog.show()
        combo = next(w for w in dialog.findChildren(win.QComboBox) if w.accessibleName() == "Language")
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["Same as the computer", "English", "Deutsch"])
        self.addCleanup(lambda: (app.language_var.set("en"), mod.save_settings({"language": "en"})))
        combo.setCurrentIndex(2)
        self.assertEqual((app.language_var.get(), mod.load_settings()["language"]), ("de", "de"))
        self.assertEqual(app.add_btn.text(), "Hinzufügen", "without a restart")

    def snapshot_of_texts(self, *windows):
        """Every text on screen, to compare before and after."""
        out = []
        for window in windows:
            for w in window.findChildren(win.QWidget):
                if window.notice.isAncestorOf(w):              # made anew each time, the old ones go a bit later
                    continue
                for name in ("text", "toolTip", "accessibleName", "placeholderText", "windowTitle"):
                    if hasattr(w, name) and w is not app.toast_lbl:
                        out.append((type(w).__name__, name, getattr(w, name)()))
                if isinstance(w, win.QComboBox):
                    out.append([w.itemText(i) for i in range(w.count())])
        return out

    def test_the_language_changes_while_the_program_runs_and_back_again(self):
        app.subscriptions[:] = [{"url": "https://x.test/list", "title": "L", "mode": "video", "keep": 5}]
        self.addCleanup(app.subscriptions.clear)
        self.addCleanup(lambda: (app.language_var.set("en"), app.change_language(), app.save_options()))
        a, b = mk(1, "paused"), mk(2)
        b.uploader = mod.NO_PREVIEW
        app.items.extend([a, b])
        app._items_changed()
        app.set_notice("update", "A new version of simple-ytdlp is available: v9.9", actions=[("Update now", print)])
        tray = win.Tray(app)
        tray.menu = tray._build_menu()
        self.addCleanup(tray.timer.stop)
        app.open_subscriptions()
        self.addCleanup(app.subs_win.close)
        app.open_settings()
        settings = app.settings_win
        self.addCleanup(settings.close)
        settings.nav.setCurrentRow(2)
        pump(30)
        before = self.snapshot_of_texts(app)
        menus = app.menu_titles()
        combo = settings.language_combo
        combo.setCurrentIndex(combo.findData("de"))
        pump(30)
        tray.retranslate()
        self.assertEqual(list(app.menu_titles()), ["Datei", "Warteschlange", "Ansicht", "Extras", "Hilfe"])
        self.assertEqual((app.start_btn.text(), app.sort_btn.text()), ("Alle fortsetzen (2)", "Sortieren  ▾"))
        self.assertEqual(app.quality_combo.itemText(0), "Beste Qualität")
        self.assertEqual(app.notice_shown()["actions"], ["Jetzt aktualisieren"])
        self.assertIn("Keine Vorschau", card(b)["full"]["meta"])
        self.assertEqual((settings.windowTitle(), settings.nav.item(0).text(), settings.nav.currentRow()),
                         ("Einstellungen", "Allgemein", 2), "the page stays open")
        self.assertEqual(combo.itemText(0), "Wie der Computer")
        self.assertEqual(app.subs_win.rows()[0][2], "5 neueste")
        self.assertEqual(app.subs_win.keep_combo.currentText(), "Die neuesten 5")
        self.assertEqual(app.hist.headerItem().text(0), "Titel")
        self.assertIn("Beenden", [x.text() for x in tray.menu.actions()])
        self.assertEqual(app.also_var.get(), "None", "what the texts stand for stays the same")
        combo.setCurrentIndex(combo.findData("en"))
        pump(30)
        self.assertEqual(self.snapshot_of_texts(app), before, "nothing German is left over")
        self.assertEqual(app.menu_titles(), menus)

    def test_a_window_started_in_german_can_be_switched_to_english(self):
        import importlib
        i18n = importlib.import_module("simple_ytdlp.i18n")
        settings = dict(mod.load_settings())
        self.addCleanup(mod.save_settings, settings)
        self.addCleanup(i18n.set_language, "en")
        mod.save_settings({"language": "de", "bridge": False})
        app.save_timer.stop()
        mod.save_queue([])
        window = win.App(tray=False)
        self.addCleanup(gs.close_app, window)
        window.resize(920, 760)
        window.language_var.set("en")
        window.change_language()
        pump(30)
        german = {de for en, de in i18n_texts().items() if de != en} - set(i18n_texts())
        shown = {t for row in self.snapshot_of_texts(window) for t in ([row[2]] if isinstance(row, tuple) else row)}
        self.assertEqual(shown & german, set())
        self.assertEqual((window.start_btn.text(), window.empty_title.text()), ("Download all", "Paste a link to get started"))


class QualityOnTheCard(GuiCase):
    """A waiting card has a button for the quality; it offers what this video really has."""

    def menu(self, item):
        menu = app.build_quality_menu(item)
        return menu, labels(menu), next((a.text() for a in menu.actions() if a.isChecked()), None)

    def test_only_the_resolutions_the_video_has_are_offered_with_their_sizes(self):
        it = add(U("sd480_old"))
        self.assertEqual((it.heights, it.sizes["480"], it.sizes["audio"]), ([480, 360], 23_000_000, 3_000_000))
        lay = card(it)
        self.assertEqual(lay["quality_text"], "480p", "the window says 'best quality' - for this video that is 480p")
        self.assertEqual(lay["full"]["status"], "Waiting  ·  about 21.9 MiB")
        self.assertLess(lay["title"].right(), lay["quality"].left(), "the text makes room for the button")
        menu, entries, ticked = self.menu(it)
        self.assertEqual(entries[:2], ["Best available (480p)  ·  ~21.9 MiB", "360p  ·  ~13.4 MiB"])
        self.assertEqual(entries[2:], ["Audio only  ·  MP3  ·  ~2.9 MiB", "Audio only  ·  M4A (AAC)  ·  ~2.9 MiB",
                                       "Audio only  ·  Opus  ·  ~2.9 MiB"])
        self.assertEqual(ticked, entries[0])
        self.assertFalse(any("1080" in e or "4K" in e for e in entries), "nothing the video does not have")

    def test_a_video_with_many_resolutions(self):
        it = add(U("hd"))
        _menu, entries, ticked = self.menu(it)
        self.assertEqual([e.split("  ·  ")[0] for e in entries[:4]], ["Best available (4K)", "1080p", "720p", "360p"])
        self.assertIn("~99.2 MiB", entries[1], "the better of the two 1080p formats plus the sound")
        self.assertEqual(card(it)["quality_text"], "4K")
        self.assertEqual(ticked, entries[0])

    def test_picking_a_quality_changes_this_download_only(self):
        a, b = add(U("pickA")), add(U("pickB"))
        menu, entries, _ = self.menu(a)
        next(x for x in menu.actions() if x.text().startswith("720p")).trigger()
        self.assertEqual((a.overrides.get("mode"), a.wanted_mode, b.wanted_mode), ("video720", "video720", "video"))
        self.assertEqual(card(a)["quality_text"], "720p")
        self.assertTrue(self.menu(a)[2].startswith("720p"))
        self.assertIn("⚙", card(a)["full"]["meta"])
        (WORK / "args.log").unlink(missing_ok=True)
        app.start_item(a)
        self.assertTrue(wait(lambda: a.status == "done", 30), a.status)
        sent = [c for c in calls() if "-o" in c and a.url in c][0]
        self.assertEqual(sent[sent.index("-f") + 1], "bv*[height<=720]+ba/b[height<=720]/b")
        self.assertEqual(a.mode, "video720")
        self.assertIsNone(card(a)["quality"], "a finished download has nothing to choose any more")
        app.set_item_mode(b, "video")
        self.assertNotIn("mode", b.overrides, "back to what the window is set to: nothing special about it")

    def test_audio_only_from_the_card(self):
        it = add(U("toAudio"))
        app.set_item_mode(it, "mp3")
        self.assertEqual((card(it)["quality_text"], core_status(it)), ("MP3", "Waiting  ·  about 3.8 MiB"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "done", 30), it.status)
        self.assertTrue(it.path.endswith(".mp3"))

    def test_the_window_setting_shows_as_what_it_comes_down_to(self):
        app.quality_var.set(mod.quality_label("video1440"))
        app.sync_mode_options()
        it = add(U("capped"))
        self.assertEqual(card(it)["quality_text"], "1080p", "up to 1440p of a video that has 4K and 1080p")
        self.assertTrue(self.menu(it)[2].startswith("1080p"))

    def test_the_same_video_twice_in_one_quality_is_refused(self):
        a = add(U("twice"))
        app.kind_var.set("audio")
        b = add(U("twice"))
        self.assertEqual(len(app.items), 2)
        self.assertFalse(app.set_item_mode(b, "video"))
        self.assertIn("already in the list", app.toast_lbl.text())
        self.assertEqual(b.wanted_mode, "mp3")
        self.assertTrue(app.set_item_mode(a, "video1080"))
        self.assertEqual(a.overrides["mode"], "video1080")

    def test_changing_the_quality_throws_away_the_old_partial_download(self):
        it = add(U("slow_requality"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "downloading" and it.pct >= 20, 15))
        app.cancel_item(it)
        self.assertTrue(wait(lambda: it.status == "cancelled", 15))
        self.assertGreater(mod.partial_size(it.dests), 0)
        dests = list(it.dests)
        app.set_item_mode(it, "video720")
        self.assertEqual((mod.partial_size(dests), it.dests, it.pct), (0, [], 0.0))
        self.assertIn("deleted", app.toast_lbl.text())

    def test_unknown_formats_offer_the_usual_list_and_running_cards_no_button(self):
        it = add(U("noformats_x"))
        self.assertEqual((it.heights, card(it)["quality_text"], card(it)["full"]["status"]), ([], "Best", "Waiting"))
        self.assertEqual(self.menu(it)[1][:3], ["Best quality", "Up to 4K", "Up to 1440p"])
        for status in ("downloading", "paused", "done", "fetching"):
            other = mk(9, status)
            self.assertIsNone(queue.card_layout(other, 800, app.view.fonts)["quality"], status)
        live = mk(8)
        live.live = True
        self.assertIsNone(queue.card_layout(live, 800, app.view.fonts)["quality"])

    def test_clicking_the_button_opens_the_menu_below_it(self):
        it = add(U("click"))
        lay = card(it)
        spot = lay["at"].topLeft() + lay["quality"].center()
        with mock.patch.object(app, "quality_menu") as menu, mock.patch.object(app, "card_primary") as primary:
            QTest.mouseClick(app.view.viewport(), Qt.LeftButton, Qt.NoModifier, spot)
        menu.assert_called_once()
        self.assertIs(menu.call_args.args[0], it)
        primary.assert_not_called()
        self.assertFalse(app.selected, "the button does not select the card")

    def test_the_heights_survive_a_restart_and_the_options_window_keeps_an_unusual_height(self):
        it = add(U("keep"))
        app.set_item_mode(it, "video360")
        app._save_queue()
        app._drop(list(app.items))
        app._restore_queue()
        back = app.items[0]
        self.assertEqual((back.heights, back.wanted_mode, card(back)["quality_text"]), ([2160, 1080, 720, 360], "video360", "360p"))
        dialog = dialogs.ItemDialog(app, back)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.mode_var.get(), "Video · Up to 360p")
        dialog.apply()
        self.assertEqual(back.overrides.get("mode"), "video360")
        app.clear_notice("restore")


def Group_from(group):
    """The group as the saved queue has it."""
    saved = next(d["group"] for d in mod.load_queue() if d.get("group") and d["group"]["id"] == group.id)
    return mod.Group.from_dict(saved)


def core_status(item):
    return mod.status_text(item)


class DropAndItemOptions(GuiCase):
    def test_dropping_links_adds_them_and_dropping_nothing_says_so(self):
        app.on_drop("https://x.test/watch?v=dropped1 https://x.test/watch?v=dropped2")
        self.assertEqual(len(app.items), 2)
        app.on_drop("nothing useful")
        self.assertIn("No link", app.toast_lbl.text())

    def test_a_real_drop_of_links_and_files(self):
        from PySide6.QtCore import QMimeData, QPointF, QUrl
        from PySide6.QtGui import QDragEnterEvent, QDropEvent
        listing = self.out / "list.txt"
        listing.write_text("https://x.test/watch?v=fromfile1\n", encoding="utf-8")
        for urls, text, count in (([QUrl("https://x.test/watch?v=dragged1")], "", 1),
                                  ([QUrl.fromLocalFile(str(listing))], "", 2),
                                  ([], "see https://x.test/watch?v=astext1", 3)):
            data = QMimeData()
            if urls:
                data.setUrls(urls)
            if text:
                data.setText(text)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)        # Qt offers no other constructor
                enter = QDragEnterEvent(QPoint(50, 50), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
            app.dragEnterEvent(enter)
            self.assertTrue(enter.isAccepted())
            app.dropEvent(QDropEvent(QPointF(50, 50), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
            self.assertEqual(len(app.items), count)
        self.assertEqual([it.url.rsplit("=", 1)[1] for it in app.items], ["dragged1", "fromfile1", "astext1"])

    def test_live_cards_show_a_live_badge(self):
        live = mk(1)
        live.live, live.duration = True, None
        app.items.append(live)
        app._items_changed()
        pump(100)
        lay = card(live)
        self.assertEqual(lay["badge_text"], "LIVE")
        self.assertIn("live stream", lay["full"]["status"])

    def test_item_subtitles_and_apply_to_all_waiting(self):
        a, b = add(U("subA")), add(U("subB"))
        b.overrides["name"] = "%(title)s [Up to 720p]"
        dialog = dialogs.ItemDialog(app, a)
        self.addCleanup(dialog.close)
        dialog.subs_choice.set("Yes")
        dialog.apply(all_waiting=True)
        self.assertIs(a.overrides["subs"], True)
        self.assertIs(b.overrides["subs"], True, "copied to the waiting item")
        self.assertEqual(b.overrides["name"], "%(title)s [Up to 720p]", "its own file name stays")
        self.assertIn("subtitles", mod.overrides_summary(a.overrides))

    def test_the_subtitle_choice_reaches_yt_dlp(self):
        it = add(U("subC"))
        it.overrides["subs"] = True
        app.subs_var.set(False)
        app.start_all()
        self.assertTrue(wait(lambda: any("-o" in c for c in calls()), 15))
        self.assertIn("--write-subs", [c for c in calls() if "-o" in c][0])

    def test_the_playlist_window_lets_you_choose(self):
        entries = [{"url": U(f"pl{i}"), "title": f"Entry {i}", "duration": 60} for i in range(4)]
        dialog = dialogs.PlaylistDialog(app, "My list", entries)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.checked(), [True] * 4)
        dialog.set_all(False)
        self.assertFalse(dialog.add_btn.isEnabled(), "nothing chosen, nothing to add")
        dialog.set_checked(1, True)
        dialog.set_checked(3, True)
        self.assertIn("2", dialog.add_btn.text())
        dialog.choose()
        self.assertEqual([e["title"] for e in dialog.result], ["Entry 1", "Entry 3"])


class BrowserExtension(GuiCase):
    """The browser extension's side of the conversation, against the real window."""
    EXT = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"

    def setUp(self):
        super().setUp()
        app.trusted.clear()
        if app.bridge is None:
            app.bridge_var.set(True)
        self.questions = []
        self.answer = True

        def ask(title, message, **kw):
            self.questions.append(message)
            return self.answer

        patch = mock.patch.object(app, "ask", ask)
        patch.start()
        self.addCleanup(patch.stop)

    def post(self, path, body, origin=EXT):
        """A request from the extension while the window keeps running: (status, json)."""
        port, box = app.bridge.port, {}

        def run():
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            conn.request("POST", path, body=json.dumps(body).encode(),
                         headers={"Host": f"127.0.0.1:{port}", "Origin": origin, "Content-Type": "application/json"})
            resp = conn.getresponse()
            box["result"] = (resp.status, json.loads(resp.read()))
            conn.close()

        thread = threading.Thread(target=run)
        thread.start()
        self.assertTrue(wait(lambda: "result" in box, 20), "no answer")
        thread.join()
        return box["result"]

    def test_the_first_link_asks_in_the_app_then_it_is_queued(self):
        code, out = self.post("/v1/add", {"urls": [U("fromBrowser")]})
        self.assertEqual((code, out["ok"], out["added"]), (200, True, 1))
        self.assertEqual(len(self.questions), 1)
        self.assertIn(self.EXT, self.questions[0])
        self.assertEqual([it.url for it in app.items], [U("fromBrowser")])
        self.assertIn(self.EXT, mod.load_settings()["trusted_origins"])
        self.post("/v1/add", {"urls": [U("second")]})
        self.assertEqual(len(self.questions), 1, "asked only once")
        self.assertEqual(len(app.items), 2)
        pump(30)
        self.assertIn("Browser extension", self.log_text())

    def test_denying_adds_nothing(self):
        self.answer = False
        code, out = self.post("/v1/add", {"urls": [U("nope")]})
        self.assertEqual((code, out["error"]), (403, "denied"))
        self.assertEqual(app.items, [])
        self.assertEqual(app.trusted, set())

    def test_audio_only_from_the_extension_and_the_same_link_again(self):
        app.trusted.add(self.EXT)
        code, out = self.post("/v1/add", {"urls": [U("song")], "mode": "mp3"})
        self.assertEqual(out["added"], 1)
        item = app.items[0]
        self.assertEqual((item.added_mode, item.overrides.get("mode")), ("mp3", "mp3"))
        self.assertEqual(item.key, f"{item.vkey}|mp3")
        code, out = self.post("/v1/add", {"urls": [U("song")], "mode": "mp3"})
        self.assertEqual((out["added"], out["skipped"], len(app.items)), (0, 1, 1), "no duplicate card")
        code, out = self.post("/v1/add", {"urls": [U("song")]})
        self.assertEqual(out["added"], 1, "the same video in the window's format is a different download")
        self.assertEqual(len(app.items), 2)
        self.assertNotIn("mode", app.items[1].overrides)

    def test_status_reports_the_queue(self):
        app.trusted.add(self.EXT)
        add(U("one"))
        code, out = self.post("/v1/status", {})
        self.assertEqual((out["paired"], out["queued"]), (True, 1))
        self.assertIn("mp3", out["modes"])

    def test_added_links_start_by_themselves_when_that_is_on(self):
        app.trusted.add(self.EXT)
        app.auto_var.set(True)
        self.addCleanup(app.auto_var.set, False)
        self.post("/v1/add", {"urls": [U("bridgeauto")]})
        self.assertTrue(wait(lambda: app.items and app.items[0].status == "done", 30))

    def test_switching_it_off_closes_the_port_and_forgetting_asks_again(self):
        port = app.bridge.port
        app.bridge_var.set(False)
        self.assertIsNone(app.bridge)
        with self.assertRaises(OSError):
            http.client.HTTPConnection("127.0.0.1", port, timeout=2).request("POST", "/v1/status")
        app.bridge_var.set(True)
        self.assertIsNotNone(app.bridge)
        app.trusted.add(self.EXT)
        app.forget_browsers()
        self.assertEqual(mod.load_settings()["trusted_origins"], [])
        self.post("/v1/add", {"urls": [U("again")]})
        self.assertEqual(len(self.questions), 1)

    def test_settings_dialog_has_the_switch(self):
        dialog = dialogs.SettingsDialog(app)
        self.addCleanup(dialog.close)
        texts = dialog.texts()
        self.assertIn("Accept links from the browser extension", texts)
        self.assertIn("Forget paired browsers", texts)


class Responsiveness(GuiCase):
    """The window must not freeze: the clipboard is read off the window's thread on a Mac (the pasteboard can take
    seconds) and never while the watcher is off; freezes are noted in the Log."""

    def setUp(self):
        super().setUp()
        self.assertTrue(wait(lambda: not app._clip_reading, 5), "a read of the previous test is still running")
        app.watch_last = None
        app.last_clip = ""
        app.url_var.set("")
        self.pasteboard = {"text": "", "delay": 0.0, "calls": 0}
        real_run = mod.subprocess.run

        def fake_run(cmd, *args, **kwargs):
            if cmd != ["pbpaste"]:
                return real_run(cmd, *args, **kwargs)
            self.pasteboard["calls"] += 1
            time.sleep(self.pasteboard["delay"])
            if self.pasteboard["delay"] > kwargs.get("timeout", 99):
                raise mod.subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            return mod.subprocess.CompletedProcess(cmd, 0, stdout=self.pasteboard["text"].encode(), stderr=b"")

        for patch in (mock.patch.object(mod, "IS_MAC", True), mock.patch.object(mod.subprocess, "run", fake_run)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(app.clip_watch_var.set, False)

    def test_a_disabled_watcher_never_touches_the_clipboard(self):
        app.clip_watch_var.set(False)
        with mock.patch.object(app, "_clipboard", side_effect=AssertionError("read the clipboard on the window's thread")):
            pump(2300)
        self.assertEqual(self.pasteboard["calls"], 0)

    def test_the_watcher_reads_through_a_helper_and_adds_only_new_links(self):
        self.pasteboard["text"] = U("mac_before")
        app.clip_watch_var.set(True)
        with mock.patch.object(app, "_clipboard", side_effect=AssertionError("read on the window's thread")):
            pump(2300)
            self.assertFalse(any("mac_before" in i.url for i in app.items), "what was there before is not new")
            self.pasteboard["text"] = U("mac_new")
            self.assertTrue(wait(lambda: any("mac_new" in i.url for i in app.items), 6))
        self.assertGreater(self.pasteboard["calls"], 1)

    def test_a_slow_pasteboard_does_not_freeze_the_window(self):
        from PySide6.QtCore import QTimer
        self.pasteboard.update(text=U("slow"), delay=2.0)
        beats = []
        timer = QTimer(app)
        timer.timeout.connect(lambda: beats.append(time.monotonic()))
        self.addCleanup(timer.stop)
        app.clip_watch_var.set(True)
        timer.start(50)
        pump(2000)
        timer.stop()
        gaps = [b - a for a, b in zip(beats, beats[1:])]
        self.assertGreater(len(beats), 15)
        self.assertLess(max(gaps), 0.4, "the window stood still while the pasteboard was slow")
        self.assertEqual(app.items, [], "an answer that comes too late is dropped")

    def test_coming_back_to_the_window_offers_a_new_link(self):
        self.pasteboard["text"] = U("offered")
        app.on_focus()
        self.assertTrue(wait(lambda: app.url_var.get() == U("offered"), 5))
        self.assertEqual(app.url_entry.text(), U("offered"))
        self.assertEqual(app.url_entry.selectedText(), U("offered"), "typing replaces the offer")

    def test_a_freeze_is_noted_in_the_log_with_its_place(self):
        from PySide6.QtCore import QTimer
        app.STALL_SECONDS = 0.5
        self.addCleanup(setattr, app, "STALL_SECONDS", type(app).STALL_SECONDS)

        def block_the_window_for_a_moment():
            time.sleep(1.4)
        QTimer.singleShot(0, block_the_window_for_a_moment)
        self.assertTrue(wait(lambda: "did not answer" in self.log_text(), 8), self.log_text())
        text = self.log_text()
        self.assertIn("block_the_window_for_a_moment", text)
        self.assertRegex(text, r"did not answer for 1\.\d s")


class Background(GuiCase):
    """The program keeps running when the window is closed: close button, tray, Dock, start with the computer."""

    class FakeTray:
        def __init__(self):
            self.icon, self.notes, self.title = object(), [], ""

        def notify(self, text, click=None):
            self.notes.append(text)
            self.click = click

        def set_title(self, text):
            self.title = text

        def stop(self):
            self.icon = None

    def setUp(self):
        super().setUp()
        self.tray = self.FakeTray()
        self.saved = (app.tray, app.close_var.get(), app.login_var.get(), dict(app.cfg))
        app.tray = self.tray
        app.close_var.set("background")
        self.addCleanup(self.restore)
        self.config = gs.scratch_dir("xdg-")
        patch = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.config)})
        patch.start()
        self.addCleanup(patch.stop)

    def restore(self):
        app.tray, close, login, cfg = self.saved
        app.close_var.set(close)
        app._login_busy = True
        app.login_var.set(login)
        app._login_busy = False
        app.cfg.clear()
        app.cfg.update(cfg)
        app.clear_notice("background")

    def close_with(self, choice):
        """Press the window's close button: (quit, hide, minimize) as mocks."""
        from PySide6.QtGui import QCloseEvent
        app.close_var.set(choice)
        with mock.patch.object(app, "on_close") as quit_, mock.patch.object(app, "hide") as hide, \
                mock.patch.object(app, "showMinimized") as minimize:
            event = QCloseEvent()
            app.closeEvent(event)
            self.assertFalse(event.isAccepted(), "the window decides itself what closing means")
        return quit_, hide, minimize

    def test_the_close_button_keeps_the_program_running_when_chosen(self):
        quit_, hide, minimize = self.close_with("background")
        quit_.assert_not_called()
        hide.assert_called_once()
        minimize.assert_not_called()

    def test_without_a_tray_a_linux_window_is_minimized_instead(self):
        app.tray = None
        with mock.patch.object(win, "IS_MAC", False), mock.patch.object(win.os, "name", "posix"):
            quit_, hide, minimize = self.close_with("background")
        quit_.assert_not_called()
        hide.assert_not_called()
        minimize.assert_called_once()

    def test_the_close_button_quits_when_chosen(self):
        quit_, hide, minimize = self.close_with("quit")
        quit_.assert_called_once()
        hide.assert_not_called()
        minimize.assert_not_called()

    def test_without_a_way_back_the_window_is_not_hidden(self):
        with mock.patch.object(app, "_can_hide", return_value=False):
            quit_, hide, minimize = self.close_with("background")
        quit_.assert_called_once()
        hide.assert_not_called()

    def test_the_tray_explains_itself_once(self):
        app.cfg.pop("background_hint", None)
        self.close_with("background")
        self.close_with("background")
        self.assertEqual(len(self.tray.notes), 1)
        self.assertIn("keeps running", self.tray.notes[0])

    def test_hiding_and_showing_the_real_window(self):
        app.hide_window(quietly=True)
        self.assertTrue(app.out_of_sight())
        app.show_window()
        pump(30)
        self.assertFalse(app.out_of_sight())
        self.assertTrue(app.isVisible())

    def test_quit_from_the_tray_shows_the_window_for_the_question_and_quits(self):
        app.items.append(mk(1, "downloading"))
        with mock.patch.object(app, "on_close") as quit_, mock.patch.object(app, "show_window") as show:
            app.quit_from_tray()
        show.assert_called_once()
        quit_.assert_called_once()

    def test_quitting_asks_while_downloads_run_and_saves_them_as_paused(self):
        running = mk(1, "downloading")
        app.items.append(running)
        app._items_changed()
        with mock.patch.object(app, "ask", return_value=False) as ask:
            app.on_close()
            ask.assert_called_once()
            self.assertFalse(app._closing)
            self.assertEqual(running.status, "downloading")
        saved = (app.bridge, app.instance)
        app.bridge = None
        try:
            with mock.patch.object(app, "ask", return_value=True), mock.patch.object(app, "hide") as hide, \
                    mock.patch.object(win.QTimer, "singleShot") as later:
                app.on_close()
            hide.assert_called_once()
            later.assert_called_once()
            self.assertEqual(mod.load_queue()[0]["status"], "paused")
            self.assertFalse(mod.load_queue()[0]["interrupted"], "a clean stop needs no repair")
            self.assertTrue(running.stop.is_set())
        finally:
            app._closing = app._quitting = False              # the shared window lives on for the other tests
            app.bridge = saved[0]
            app._start_stall_watch()
            self.tray.icon = object()

    def test_an_installer_can_make_it_quit_without_a_question(self):
        running = mk(1, "downloading")
        app.items.append(running)
        app._items_changed()
        saved = app.bridge
        app.bridge = None
        try:
            with mock.patch.object(app, "ask", side_effect=AssertionError("nobody is there to answer")), \
                    mock.patch.object(app, "hide"), mock.patch.object(win.QTimer, "singleShot") as later:
                app.on_close(ask=False)
            later.assert_called_once()
            self.assertEqual(mod.load_queue()[0]["status"], "paused", "the download continues after the update")
        finally:
            app._closing = app._quitting = False              # the shared window lives on for the other tests
            app.bridge = saved
            app._start_stall_watch()
            self.tray.icon = object()

    def test_the_single_file_program_points_to_the_installer_once(self):
        app.cfg.pop("installer_hint", None)
        url = "https://github.com/WhisperScript/simple-ytdlp/releases/latest/download/simple-ytdlp-setup.exe"
        with mock.patch.object(mod, "installer_offer", return_value=url), \
                mock.patch.object(win.webbrowser, "open") as browser:
            app._offer_installer()
            shown = app.notice_shown()
            self.assertEqual((shown["key"], shown["actions"]), ("installer", ["Download it"]))
            app.notices["installer"]["actions"][0][1]()
            browser.assert_called_once_with(url)
            app.clear_notice("installer")
            app.cfg.update(mod.load_settings())
            app._offer_installer()
            self.assertIsNone(app.notice_shown(), "said once, not at every start")
        mod.save_settings({"installer_hint": False})
        app.cfg.pop("installer_hint", None)
        with mock.patch.object(mod, "installer_offer", return_value=""):
            app._offer_installer()
        self.assertIsNone(app.notice_shown(), "an installed program has nothing to offer")

    def test_start_with_the_computer_writes_and_removes_the_entry(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("writes the real login entry on this system")
        entry = self.config / "autostart" / "simple-ytdlp.desktop"
        app.login_var.set(False)
        app.login_var.set(True)
        self.assertTrue(entry.exists())
        self.assertIn("--background", entry.read_text())
        self.assertIs(mod.load_settings()["launch_at_login"], True)
        app.login_var.set(False)
        self.assertFalse(entry.exists())
        self.assertIs(mod.load_settings()["launch_at_login"], False)

    def test_a_refusal_from_the_system_puts_the_switch_back(self):
        with mock.patch.object(mod, "set_autostart", return_value=True):
            app.login_var.set(False)
        with mock.patch.object(mod, "set_autostart", return_value=False):
            app.login_var.set(True)
        self.assertIs(app.login_var.get(), False)
        self.assertIn("did not allow", app.toast_lbl.text())

    def test_the_first_start_of_an_installed_program_turns_it_on_once_with_a_note(self):
        app.cfg.pop("launch_at_login", None)
        app._login_busy = True
        app.login_var.set(True)
        app._login_busy = False
        with mock.patch.object(mod.sys, "frozen", True, create=True), \
                mock.patch.object(mod, "set_autostart", return_value=True) as register:
            app._sync_login()
        register.assert_called_once_with(True)
        self.assertIs(mod.load_settings()["launch_at_login"], True)
        self.assertIn("starts with your computer", app.notices["background"]["text"])

    def test_a_run_from_the_source_does_not_register_itself(self):
        app.cfg.pop("launch_at_login", None)
        with mock.patch.object(mod, "set_autostart") as register:
            app._sync_login()
        register.assert_not_called()
        self.assertNotIn("background", app.notices)

    def test_a_moved_program_is_registered_again_at_the_next_start(self):
        app.cfg["launch_at_login"] = True
        app._login_busy = True
        app.login_var.set(True)
        app._login_busy = False
        with mock.patch.object(mod, "set_autostart", return_value=True) as register:
            app._sync_login()
        register.assert_called_once_with(True)
        self.assertNotIn("background", app.notices, "no note the second time")

    def test_started_at_login_the_window_stays_out_of_sight(self):
        with mock.patch.object(app, "hide_window") as hide, mock.patch.object(app, "_sync_login"):
            app._setup_background(True, False)
            hide.assert_called_once_with(quietly=True)
        with mock.patch.object(app, "hide_window") as hide, mock.patch.object(app, "_sync_login"):
            app._setup_background(False, False)
            hide.assert_not_called()

    def test_on_a_mac_a_start_at_login_stays_hidden_and_a_dock_click_still_opens_the_window(self):
        self.addCleanup(app.show)
        self.addCleanup(setattr, app, "_quiet_until", 0.0)
        with mock.patch.object(app, "_sync_login"), mock.patch.object(app, "hide_window", lambda quietly=False: app.hide()):
            app._setup_background(True, False)                 # what a start with --background does
        self.assertFalse(app.isVisible())
        self.assertGreater(app._quiet_until, time.monotonic() + 10)
        with mock.patch.object(app, "show_window") as show:
            app._hidden_since -= 30                            # logging in takes its time
            app._app_state_changed(Qt.ApplicationActive)       # the system activates what it has just started
            show.assert_not_called()
            app._app_state_changed(Qt.ApplicationInactive)
            show.assert_not_called()
            app._app_state_changed(Qt.ApplicationActive)       # later: the user clicks the Dock icon
            show.assert_called_once()
        app._quiet_until = time.monotonic() - 1                # started quietly long ago, never activated since
        with mock.patch.object(app, "show_window") as show:
            app._app_state_changed(Qt.ApplicationActive)
            show.assert_called_once()
        app.show()
        app.hide()
        app._hidden_since = time.monotonic()                   # closing the window is not a Dock click either
        with mock.patch.object(app, "show_window") as show:
            app._app_state_changed(Qt.ApplicationActive)
            show.assert_not_called()

    def test_the_tray_shows_the_progress_in_its_tooltip(self):
        item = mk(1, status="downloading")
        item.pct = 40.0
        app.items.append(item)
        app.running, app.batch_ids = True, {item.id}
        app._update_title()
        self.assertTrue(self.tray.title.startswith("40%"), self.tray.title)

    def test_a_link_from_the_browser_while_hidden_is_confirmed_by_the_tray(self):
        box = {}

        def run():
            box["result"] = app._bridge_add([U("hidden_add")], "")
        with mock.patch.object(app, "out_of_sight", return_value=True):
            thread = threading.Thread(target=run)
            thread.start()
            self.assertTrue(wait(lambda: "result" in box, 10))
            thread.join()
        self.assertEqual(box["result"]["added"], 1)
        self.assertEqual(self.tray.notes, ["Added to the download list"])

    def test_the_done_message_goes_through_the_tray_when_there_is_one(self):
        with mock.patch.object(win.subprocess, "Popen") as popen:
            app.notify("Done: 3 succeeded")
        self.assertEqual(self.tray.notes, ["Done: 3 succeeded"])
        popen.assert_not_called()

    def test_the_command_line_flag_starts_the_window_out_of_sight(self):
        with mock.patch.object(cli, "run_gui", return_value=0) as run:
            cli.main(["--background"])
            cli.main(["--gui"])
            cli.main([])
        self.assertEqual([c.kwargs for c in run.call_args_list],
                         [{"background": True}, {"background": False}, {"background": False}])

    def test_the_real_tray_icon_has_open_and_quit(self):
        calls_ = []
        window = mock.Mock(wraps=None, show_window=lambda: calls_.append("show"),
                           quit_from_tray=lambda: calls_.append("quit"))
        with mock.patch.object(win.QSystemTrayIcon, "isSystemTrayAvailable", return_value=False):
            self.assertFalse(win.Tray(window).start())
        tray = win.Tray(app)
        with mock.patch.object(win.QSystemTrayIcon, "isSystemTrayAvailable", return_value=True), \
                mock.patch.object(app, "show_window", lambda: calls_.append("show")), \
                mock.patch.object(app, "quit_from_tray", lambda: calls_.append("quit")):
            self.assertTrue(tray.start())
            self.addCleanup(tray.stop)
            entries = labels(tray.menu)
            self.assertEqual(entries[-4:], ["Open simple-ytdlp", "Settings …", "Check for updates", "Quit"])
            next(a for a in tray.menu.actions() if a.text() == "Quit").trigger()
            self.assertEqual(calls_.pop(), "quit")
            self.assertFalse(tray.icon.icon().isNull())
            tray._activated(win.QSystemTrayIcon.Trigger)
        self.assertEqual(calls_, ["show"] if not win.IS_MAC else [], "a click opens the window (a Mac shows the menu)")
        tray.set_title("42%")
        self.assertEqual(tray.icon.toolTip(), "42%")
        tray.notify("hello")                                   # must not raise where messages are not supported
        tray.stop()
        self.assertIsNone(tray.icon)
        tray.set_title("x")
        tray.notify("x")

    def tray_menu(self):
        """A real tray menu (without an icon) and what it shows right now."""
        tray = win.Tray(app)
        tray.menu = tray._build_menu()
        self.addCleanup(tray.timer.stop)

        def seen():
            return [a.text() for a in tray.menu.actions() if a.isVisible() and not a.isSeparator()]
        return tray, seen

    def test_the_tray_menu_shows_what_is_going_on_and_offers_what_fits(self):
        app.history.clear()
        app.subscriptions.clear()
        tray, seen = self.tray_menu()
        self.assertEqual(seen(), ["No downloads", "Add link from clipboard", "Open download folder",
                                  "Open simple-ytdlp", "Settings …", "Check for updates", "Quit"])
        self.assertFalse(tray.status.isEnabled(), "the first line only informs")
        a, b = mk(1, "downloading", "Rock & Roll"), mk(2, "downloading", "Second " * 20)
        a.pct, a.speed, a.eta, b.pct = 64, "11.20MiB/s", "00:22", 10
        app.items.extend([a, b, mk(3), mk(4)])
        app.running, app.batch_ids = True, {it.id for it in app.items}
        app._items_changed()
        tray.refresh()
        entries = seen()
        self.assertEqual(entries[0], "18%  ·  2 downloading · 11.2 MiB/s  ·  2 waiting")
        self.assertEqual(entries[1], "64%  Rock && Roll  ·  11.20MiB/s  ·  00:22", "a menu eats single ampersands")
        self.assertTrue(entries[2].startswith("10%  Second") and len(entries[2]) < 50, entries[2])
        self.assertIn("Pause all", entries)
        self.assertNotIn("Resume all", entries)
        a.pct = 90                                             # while the menu is open
        tray.refresh()
        self.assertTrue(seen()[1].startswith("90%"))
        a.status, b.status, app.running = "paused", "done", False
        app._items_changed()
        tray.refresh()
        entries = seen()
        self.assertIn("Resume all", entries)
        self.assertNotIn("Pause all", entries)
        self.assertNotIn("%", entries[1], "nothing runs: no lines for running downloads")
        a.status = "done"
        app._items_changed()
        tray.refresh()
        self.assertIn("Download all", seen())
        app.items.extend(mk(10 + n, "downloading") for n in range(9))
        app._items_changed()
        tray.refresh()
        self.assertEqual(sum("Video number" in e for e in seen()), tray.RUNNING, "the menu stays short")

    def test_the_tray_menu_is_kept_up_to_date_only_while_it_is_open(self):
        tray, _seen = self.tray_menu()
        self.assertFalse(tray.timer.isActive())
        tray.menu.aboutToShow.emit()
        self.assertTrue(tray.timer.isActive())
        tray.menu.aboutToHide.emit()
        self.assertFalse(tray.timer.isActive())

    def test_recent_files_in_the_tray_menu(self):
        self.addCleanup(lambda: (app.history.clear(), app.refresh_history()))
        app.history.clear()
        for n in range(12):
            path = self.out / f"r{n}.mp4"
            if n != 11:
                path.write_bytes(b"x")                         # the newest one was deleted meanwhile
            app.history.append({"title": f"File {n}", "url": U(n), "path": str(path), "mode": "video", "time": n})
        app.history.append(dict(app.history[10]))              # downloaded twice: listed once
        tray, seen = self.tray_menu()
        self.assertIn("Recently downloaded", seen())
        self.assertEqual(labels(tray.recent), [f"File {n}" for n in range(10, 10 - tray.RECENT, -1)])
        with mock.patch.object(mod, "open_path") as opened:
            tray.recent.actions()[0].trigger()
        opened.assert_called_once_with(self.out / "r10.mp4")
        with mock.patch.object(mod, "reveal_file") as shown_file:
            app.batch = {"ok": 1, "bad": 0}
            with mock.patch.object(app, "power_countdown"):
                app._batch_done()
            self.tray.click()
        shown_file.assert_called_once_with(self.out / "r10.mp4")

    def test_a_link_is_added_from_the_tray_without_opening_the_window(self):
        with mock.patch.object(app, "out_of_sight", return_value=True), mock.patch.object(app, "show_window") as show:
            set_clip(U("from_tray"))
            app.tray_paste()
            app.tray_paste()
            set_clip("no link here")
            app.tray_paste()
            show.assert_not_called()
        self.assertEqual([it.url for it in app.items], [U("from_tray")])
        self.assertEqual(self.tray.notes, ["Added to the download list", "Already in the download list",
                                           "There is no link in the clipboard"])
        app.tell("In the window")
        self.assertEqual(app.toast_lbl.text(), "In the window")

    def test_looking_for_updates_from_the_tray(self):
        self.addCleanup(setattr, app, "found_update", None)
        self.addCleanup(app.clear_notice, "update")
        tray, seen = self.tray_menu()
        with mock.patch.object(app, "out_of_sight", return_value=True), mock.patch.object(app, "show_window") as show:
            tray.update.trigger()
            self.assertTrue(wait(lambda: self.tray.notes, 10))
            show.assert_not_called()
            found = {"version": "9.9", "page": "https://example.invalid", "asset_url": None, "notes": ""}
            with mock.patch.object(mod, "check_app_update", lambda: found):
                tray.update.trigger()
                self.assertTrue(wait(lambda: app.found_update, 10))
            show.assert_called_once()                          # there is something to decide now
            self.assertIn("v9.9", app.notice_shown()["text"])
            tray.refresh()
            self.assertIn("Update available: v9.9", seen())
            app.clear_notice("update")
            with mock.patch.object(app, "check_app_update_manually") as look:
                tray.update.trigger()
            look.assert_not_called()
            self.assertIn("v9.9", app.notice_shown()["text"], "the notice comes back")

    def test_a_running_download_in_the_tray_menu_leads_to_its_card(self):
        gid = app.new_group("p:tray", "Mix", "playlist")
        items = [mk(n) for n in range(30)]
        for it in items:
            it.group = gid
        items[25].status = "downloading"
        app.items.extend(items)
        app.groups[gid].collapsed = True
        app.queue_filter.set("something else")
        app._items_changed()
        app.select_tab(2)
        tray, _seen = self.tray_menu()
        with mock.patch.object(app, "show_window") as show:
            tray.lines[0].trigger()
        show.assert_called_once()
        pump(50)
        self.assertEqual((app.tabbar.currentIndex(), app.queue_filter.get(), app.groups[gid].collapsed), (0, "", False))
        self.assertEqual(app.selected, {items[25].id})
        self.assertIn(items[25], app.view.visible_items())

    def test_settings_offer_both_choices(self):
        dialog = dialogs.SettingsDialog(app)
        self.addCleanup(dialog.close)
        texts = dialog.texts()
        for wanted in ("Start with the computer", "When I close the window", "Quit the app"):
            self.assertIn(wanted, texts)
        self.assertTrue(any(t.startswith("Keep running in the") for t in texts))
        dialog.show()
        app.close_var.set("quit")
        dialog.close()
        self.assertEqual(mod.load_settings()["close_action"], "quit")

    def test_settings_fit_a_small_screen(self):
        dialog = dialogs.SettingsDialog(app)
        self.addCleanup(dialog.close)
        dialog.show()
        pump(50)
        for i in range(dialog.nav.count()):
            dialog.nav.setCurrentRow(i)
            pump(20)
            self.assertEqual(dialog.stack.currentIndex(), i)
        self.assertLessEqual(dialog.height(), 600)
        self.assertLessEqual(dialog.width(), 900)


class HistoryAndLog(GuiCase):
    def fill(self):
        t = time.localtime()
        midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        app.history = [{"title": title, "url": U(i), "path": f"/nope/{i}.mp4", "mode": mode, "time": when}
                       for i, (title, mode, when) in enumerate([("Gamma talk", "video", midnight - 86400 * 10),
                                                                ("Beta clip", "video1080", midnight - 3600),
                                                                ("Alpha song", "mp3", time.time())])]
        self.addCleanup(lambda: (setattr(app, "history", []), app.refresh_history()))
        app.refresh_history()
        pump(30)

    def test_history_list_and_search(self):
        self.fill()
        rows = app.history_rows()                                                 # newest first
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[1] for r in rows], ["Audio · MP3", "Video · Up to 1080p", "Video · Best quality"])
        self.assertTrue(rows[0][2].startswith("Today") and rows[1][2].startswith("Yesterday"), rows)
        self.assertRegex(rows[2][2], r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(all(r[3] == "missing" for r in rows), "files that do not exist are marked")
        app.hist_filter.set("beta")
        pump(30)
        self.assertEqual(len(app.history_rows()), 1)
        self.assertIn("of 3", app.hist_count.text())

    def test_a_click_on_a_column_title_sorts_the_history(self):
        self.fill()
        header = app.hist.header()
        self.addCleanup(app.hist.sortByColumn, 2, Qt.DescendingOrder)
        self.assertEqual([r[0] for r in app.history_rows()], ["Alpha song", "Beta clip", "Gamma talk"], "newest first")
        app.hist.sortByColumn(2, Qt.AscendingOrder)
        self.assertEqual([r[0] for r in app.history_rows()], ["Gamma talk", "Beta clip", "Alpha song"],
                         "by the time itself - 'Today' and 'Yesterday' are not sorted as words")
        app.hist.sortByColumn(0, Qt.DescendingOrder)
        self.assertEqual([r[0] for r in app.history_rows()], ["Gamma talk", "Beta clip", "Alpha song"])
        app.hist.sortByColumn(0, Qt.AscendingOrder)
        self.assertEqual([r[0] for r in app.history_rows()], ["Alpha song", "Beta clip", "Gamma talk"])
        self.assertTrue(header.isSortIndicatorShown() and header.sectionsClickable())
        app.select_history([0])
        self.assertEqual(app._selected_history()[0]["title"], "Alpha song", "actions follow the row, however sorted")
        app.hist_filter.set("beta")
        self.assertEqual([r[0] for r in app.history_rows()], ["Beta clip"])
        app.hist_filter.set("")
        self.assertEqual([r[0] for r in app.history_rows()], ["Alpha song", "Beta clip", "Gamma talk"], "the order stays")

    def test_history_actions_work_on_the_selected_rows(self):
        self.fill()
        app.select_history([0, 1])
        self.assertEqual(labels(app.build_hist_menu())[:2], ["Open file", "Show in folder"])
        app.hist_copy()
        self.assertEqual(clip(), f"{U(2)}\n{U(1)}")
        app.hist_open()
        self.assertIn("no longer", app.toast_lbl.text())
        app.select_history([2])
        app.hist_again()
        self.assertEqual([it.url for it in app.items], [U(0)])
        self.assertEqual(app.tabbar.currentIndex(), 0, "the queue comes to the front")
        app.select_history([0])
        app.hist_remove()
        self.assertEqual([h["title"] for h in app.history], ["Gamma talk", "Beta clip"])
        with mock.patch.object(app, "ask", return_value=True):
            app.hist_clear()
        self.assertEqual((app.history, app.history_rows(), mod.load_history()), ([], [], []))

    def test_log_filter_copy_and_clear(self):
        for i in range(30):
            app.log(f"line {i} " + ("ERROR boom" if i == 7 else "ok"))
        pump(120)
        app.log_filter.set("error")
        pump(50)
        seen = self.log_text()
        self.assertIn("boom", seen)
        self.assertEqual(seen.strip().count("\n"), 0)
        app.log_filter.set("")
        pump(50)
        self.assertGreaterEqual(self.log_text().count("line "), 30)
        app.copy_log()
        self.assertIn("ERROR boom", clip())
        app.clear_log()
        self.assertEqual(self.log_text().strip(), "")

    def test_the_log_keeps_a_limited_number_of_lines(self):
        for i in range(3200):
            app.log(f"row {i}")
        pump(300)
        self.assertEqual(len(app.log_lines), 3000)
        self.assertLessEqual(app.log_box.blockCount(), 3000)
        self.assertIn("row 3199", self.log_text())
        self.assertNotIn("row 100\n", self.log_text())


# ------------------------------------------------------------------------------------- downloads

class Downloads(GuiCase):
    def test_a_link_gets_its_preview_with_thumbnail(self):
        it = add(U("preview"))
        self.assertTrue(it.title.startswith("Rick Astley"))
        self.assertEqual(it.uploader, "Rick Astley")
        self.assertEqual(it.duration, 213)
        self.assertTrue(wait(lambda: it.thumb is not None, 10), "thumbnail was not loaded")
        self.assertIn("(1)", app.start_btn.text())

    def test_pasting_adds_every_link_once(self):
        set_clip(f"look: {U('a')} and {U('b')}\n{U('a')}")
        app.url_entry.setFocus()
        QTest.keySequence(app.url_entry, win.QKeySequence(win.QKeySequence.Paste))
        self.assertEqual(len(app.items), 2)
        self.assertEqual(app.url_entry.text(), "", "the links went to the queue, not into the field")
        set_clip("just some text")
        QTest.keySequence(app.url_entry, win.QKeySequence(win.QKeySequence.Paste))
        self.assertEqual(app.url_entry.text(), "just some text")
        self.assertEqual(len(app.items), 2)
        app.url_var.set("")

    def test_typing_a_link_and_pressing_enter_adds_it(self):
        app.url_entry.setFocus()
        QTest.keyClicks(app.url_entry, U("typed"))
        QTest.keyClick(app.url_entry, Qt.Key_Return)
        self.assertEqual([it.url for it in app.items], [U("typed")])
        self.assertEqual(app.url_var.get(), "")
        QTest.keyClicks(app.url_entry, "not a link")
        app.add_btn.click()
        self.assertIn("does not look like a link", app.toast_lbl.text())
        app.url_var.set("")

    def test_unreadable_link_is_still_queued(self):
        it = add(U("bad_link"))
        self.assertIn("No preview available", it.uploader)

    def test_video_download_runs_to_the_end(self):
        it = add(U("video1"))
        app.start_all()
        self.assertTrue(wait(lambda: it.status == "done", 30), it.status)
        self.assertTrue(it.path.endswith(".mp4") and Path(it.path).stat().st_size == FULL_SIZE)
        self.assertEqual(it.pct, 100)
        self.assertEqual(mod.load_history()[-1]["url"], U("video1"))
        pump(50)
        self.assertIn("1 done", app.summary.text())
        self.assertTrue(shown(app.clear_btn))
        self.assertFalse(app.running)

    def test_audio_mode(self):
        app.kind_var.set("audio")
        self.assertEqual(app.mode_key(), "mp3")
        self.assertEqual(app.also_combo.isEnabled(), False)
        it = add(U("audio1"))
        app.start_all()
        self.assertTrue(wait(lambda: it.status == "done", 30), it.status)
        self.assertTrue(it.path.endswith(".mp3"))

    def test_links_start_on_their_own_by_default(self):
        self.assertTrue(DEFAULT_AUTOSTART, "new installs should start downloads without an extra click")
        app.auto_var.set(True)
        app.add_urls([U("auto1")])
        self.assertTrue(wait(lambda: app.items and app.items[0].status == "done", 30), app.items[0].status)

    def test_parallel_limit_is_respected(self):
        app.parallel_var.set("2")
        items = [add(U(f"slow_par{i}")) for i in range(3)]
        app.start_all()
        self.assertTrue(wait(lambda: sum(i.status == "downloading" for i in items) == 2, 10))
        self.assertEqual([i.status for i in items].count("queued"), 1)
        self.assertTrue(wait(lambda: all(i.status == "done" for i in items), 40))

    def test_cancel_keeps_the_partial_file_and_retry_continues(self):
        it = add(U("slow_cancel"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "downloading" and it.pct >= 20, 15))
        app.cancel_item(it)
        self.assertTrue(wait(lambda: it.status == "cancelled", 15), it.status)
        kept = mod.partial_size(it.dests)
        self.assertGreater(kept, 0)
        self.assertIn("kept", card(it)["full"]["status"])
        app.retry_item(it)
        self.assertTrue(wait(lambda: it.status == "done", 40), it.status)
        self.assertTrue(it.resumed)
        self.assertEqual(Path(it.path).stat().st_size, FULL_SIZE)
        self.assertEqual(mod.partial_size(it.dests), 0)

    def test_removing_a_running_download_stops_it(self):
        it = add(U("slow_remove"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "downloading", 15))
        app.remove_item(it)
        pump(800)
        self.assertEqual(app.items, [])
        self.assertFalse(app.running)

    def test_private_video_fails_with_a_friendly_message_and_is_not_retried(self):
        it = add(U("fail_private"))
        app.start_all()
        self.assertTrue(wait(lambda: it.status == "failed", 15), it.status)
        self.assertIn("Private video", mod.friendly_error(it.error))
        self.assertEqual(it.retries, 0)
        self.assertIn("Private video", card(it)["full"]["status"])
        app.retry_item(it)
        self.assertTrue(wait(lambda: it.status == "failed", 15))

    def test_playlist_links_expand_into_the_chosen_videos(self):
        app.single_var.set(False)                              # "Single video only" is on by default
        self.addCleanup(app.single_var.set, True)
        with mock.patch.object(app, "_pick_playlist", lambda info: info["entries"][:3]):
            app.add_urls([U("playlist1")])
            self.assertTrue(wait(lambda: len(app.items) == 3, 15), len(app.items))
        self.assertTrue(all(it.status == "queued" for it in app.items))
        self.assertTrue(app.items[0].title.startswith("Playlist video number 1"))
        pump(50)
        self.assertIn("Playlist 'My Test Playlist': 3 videos added.", self.log_text())


# ----------------------------------------------------------------------------- pause and resume

class PauseResume(GuiCase):
    def start_slow(self, name, pct=20):
        it = add(U(f"slow_{name}"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "downloading" and it.pct >= pct, 20), (it.status, it.pct))
        return it

    def test_pause_keeps_the_data_and_resume_continues_there(self):
        it = self.start_slow("one")
        app.pause_item(it)
        self.assertTrue(wait(lambda: it.status == "paused", 15), it.status)
        kept = mod.partial_size(it.dests)
        self.assertTrue(0 < kept < FULL_SIZE, kept)
        pump(500)
        self.assertEqual(mod.partial_size(it.dests), kept, "the download kept running after 'Pause'")
        row = card(it)
        self.assertRegex(row["full"]["status"], r"^Paused at \d+%\s+·\s+.* kept$")
        self.assertEqual(row["primary_text"], "Resume")
        self.assertEqual(colour_at(it, "strip"), theme.COLORS["dark"]["warn"])
        self.assertIn("1 paused", app.summary.text())
        self.assertEqual(app.start_btn.text(), "Resume all (1)")
        app.resume_item(it)
        self.assertTrue(wait(lambda: it.status == "done", 40), it.status)
        self.assertTrue(it.resumed, "yt-dlp did not report that it continued")
        self.assertEqual(Path(it.path).stat().st_size, FULL_SIZE)
        self.assertEqual(mod.partial_size(it.dests), 0)

    def test_space_pauses_and_resumes_the_selection(self):
        it = self.start_slow("space")
        app.row_click(it)
        app.toggle_pause()
        self.assertTrue(wait(lambda: it.status == "paused", 15), it.status)
        app.toggle_pause()
        self.assertTrue(wait(lambda: it.status in ("downloading", "done"), 15), it.status)
        self.assertTrue(wait(lambda: it.status == "done", 30))

    def test_pause_all_holds_the_queue_and_resume_all_finishes_it(self):
        items = [add(U(f"slow_all{i}")) for i in range(3)]
        app.parallel_var.set("2")
        app.start_all()
        self.assertTrue(wait(lambda: sum(i.status == "downloading" and i.pct >= 10 for i in items) == 2, 20))
        self.assertTrue(shown(app.stop_btn))
        app.pause_all()
        self.assertTrue(wait(lambda: sum(i.status == "paused" for i in items) == 2, 15), [i.status for i in items])
        pump(400)
        self.assertEqual([i.status for i in items].count("queued"), 1, "the waiting item must not start")
        self.assertFalse(app.running)
        self.assertEqual(app.start_btn.text(), "Resume all (3)")
        self.assertFalse(shown(app.stop_btn))
        app.start_all()
        self.assertTrue(wait(lambda: all(i.status == "done" for i in items), 60), [i.status for i in items])

    def test_cancelling_a_paused_download_keeps_its_data_and_start_over_discards_it(self):
        it = self.start_slow("over")
        app.pause_item(it)
        self.assertTrue(wait(lambda: it.status == "paused", 15))
        kept = mod.partial_size(it.dests)
        app.cancel_item(it)
        self.assertEqual(it.status, "cancelled")
        self.assertEqual(mod.partial_size(it.dests), kept)
        app.start_over([it])
        self.assertIn("Deleted", app.toast_lbl.text())
        self.assertTrue(wait(lambda: it.status == "done", 40), it.status)
        self.assertFalse(it.resumed, "starting over must not continue the old data")
        self.assertEqual(Path(it.path).stat().st_size, FULL_SIZE)

    def test_download_all_also_resumes_paused_items(self):
        it = self.start_slow("dall")
        app.pause_item(it)
        self.assertTrue(wait(lambda: it.status == "paused", 15))
        app.start_all()
        self.assertTrue(wait(lambda: it.status == "done", 40), it.status)
        self.assertTrue(it.resumed)


class Persistence(GuiCase):
    def test_the_queue_is_saved_without_finished_items_and_restored(self):
        waiting, failed, done, paused = mk(1), mk(2, "failed"), mk(3, "done"), mk(4, "paused")
        waiting.overrides = {"mode": "mp3"}
        failed.error = "ERROR: boom"
        paused.pct, paused.dests = 42.0, [str(self.out / "p.mp4")]
        app.items.extend([waiting, failed, done, paused])
        app._save_queue()
        saved = {d["url"]: d for d in mod.load_queue()}
        self.assertEqual(set(saved), {waiting.url, failed.url, paused.url})
        self.assertEqual(saved[paused.url]["status"], "paused")
        self.assertFalse(saved[paused.url]["interrupted"])
        self.assertEqual(saved[waiting.url]["overrides"], {"mode": "mp3"})
        app._drop(list(app.items))
        app._restore_queue()
        self.assertEqual(sorted(it.status for it in app.items), ["failed", "paused", "queued"])
        back = {it.url: it for it in app.items}
        self.assertEqual(back[paused.url].pct, 42.0)
        self.assertEqual(back[paused.url].dests, [str(self.out / "p.mp4")])
        self.assertEqual(back[waiting.url].overrides, {"mode": "mp3"})
        pump(50)
        self.assertIn("paused when the app was closed", app.notice_shown()["text"])
        self.assertEqual(app.notice_shown()["actions"], ["Resume all"])

    def test_a_crash_during_a_download_is_repaired_before_resuming(self):
        it = add(U("slow_crash"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "downloading" and mod.partial_size(it.dests) > 2_000_000, 20),
                        (it.status, it.pct))
        app._save_queue()                                     # what the last periodic save looked like
        entry = [d for d in mod.load_queue() if d["url"] == it.url][0]
        self.assertEqual((entry["status"], entry["interrupted"]), ("paused", True))
        last_save = mod.QUEUE_FILE.read_text(encoding="utf-8")
        app._drop([it])                                       # the "crash": the process is gone, the file stays
        pump(800)
        mod.QUEUE_FILE.write_text(last_save, encoding="utf-8")         # a dead app writes nothing more
        app._restore_queue()
        back = app.items[0]
        self.assertEqual((back.status, back.interrupted), ("paused", True))
        before = mod.partial_size(back.dests)
        self.assertGreater(before, 1 << 20)
        app.resume_item(back)
        self.assertTrue(wait(lambda: back.status == "done", 40), back.status)
        pump(100)
        self.assertIn("re-fetching the last", self.log_text())
        self.assertRegex(self.log_text(), r"Resuming download at byte \d+")      # continued, not started over
        self.assertEqual(Path(back.path).stat().st_size, FULL_SIZE)


# -------------------------------------------------------------------------------- automatic retries

class AutoRetry(GuiCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(mod, "AUTO_RETRY_DELAYS", (1, 1, 1))
        patch.start()
        self.addCleanup(patch.stop)

    def test_network_errors_are_retried_and_continue_from_the_partial_file(self):
        it = add(U("flaky2_net"))
        app.start_item(it)
        seen = []
        self.assertTrue(wait(lambda: it.status == "done" or (
            seen.append(card(it)["full"]["status"]) or False), 40), it.status)
        self.assertTrue(any(re.match(r"Connection problem - retrying in \d+ s \(\d/3\)", t) for t in seen), seen[-3:])
        self.assertEqual(self.log_text().count("Network problem - retrying in"), 2)
        self.assertTrue(it.resumed)
        self.assertEqual(it.retries, 0, "the counter starts over after a success")
        self.assertEqual(Path(it.path).stat().st_size, FULL_SIZE)

    def test_the_error_on_the_line_after_ERROR_is_read_too(self):
        it = add(U("multiline1_net"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "done", 40), (it.status, it.error))
        self.assertIn("Network problem - retrying in", self.log_text())

    def test_retries_are_limited(self):
        with mock.patch.object(mod, "AUTO_RETRY_DELAYS", (1,)):
            it = add(U("flaky9_limit"))
            app.start_item(it)
            self.assertTrue(wait(lambda: it.status == "failed", 30), it.status)
        self.assertEqual(it.retries, 1)
        self.assertGreater(mod.partial_size(it.dests), 0, "the partial file must stay for a manual retry")

    def test_real_errors_are_not_retried(self):
        it = add(U("notfound_gone"))
        app.start_item(it)
        self.assertTrue(wait(lambda: it.status == "failed", 15), it.status)
        self.assertEqual(it.retries, 0)
        self.assertIn("404", it.error)

    def test_download_all_skips_the_wait(self):
        with mock.patch.object(mod, "AUTO_RETRY_DELAYS", (60,)):
            it = add(U("flaky1_skip"))
            app.start_item(it)
            self.assertTrue(wait(lambda: it.status == "queued" and it.retry_at > time.time() + 30, 15), it.status)
            app.start_all()
            self.assertTrue(wait(lambda: it.status == "done", 20), it.status)


# ------------------------------------------------------------------ options, profiles, settings

class Options(GuiCase):
    def setUp(self):
        super().setUp()
        saved = app.collect_options()
        self.addCleanup(app.apply_options, saved)

    def pick(self, dialog, *ids):
        dialog.tree.clearSelection()
        for i in range(dialog.tree.topLevelItemCount()):
            row = dialog.tree.topLevelItem(i)
            if row.text(0) in ids:
                row.setSelected(True)
        pump(20)

    def test_item_options_and_window_settings_reach_yt_dlp(self):
        it = add(U("opts"))
        dialog = dialogs.ItemDialog(app, it)
        self.addCleanup(dialog.close)
        dialog.show()
        dialog.mode_var.set(mod.mode_label("video720"))
        dialog.start_var.set("0:10")
        dialog.end_var.set("0:30")
        dialog.exact_var.set(True)
        dialog.split_var.set(True)
        dialog.extra_var.set("--restrict-filenames --foo 'a b'")
        dialog.load_formats()
        self.assertTrue(wait(lambda: len(getattr(dialog, "rows", [])) == 3, 15))
        self.assertEqual([r["id"] for r in dialog.rows], ["137", "18", "251"])      # storyboard skipped
        self.pick(dialog, "251", "137")
        self.assertEqual(dialog.picked_format, "137+251")
        self.pick(dialog, "137")
        self.assertEqual(dialog.picked_format, "137+ba/137")
        self.pick(dialog, "251", "137")
        dialog.chap_var.set(True)
        dialog.apply()
        ov = it.overrides
        self.assertEqual((ov.get("mode"), ov.get("format"), ov.get("section")),
                         ("video720", "137+251", "*0:00:10-0:00:30"))
        self.assertTrue(ov.get("exact") and ov.get("split") and ov.get("chapters") is True)
        app.view.touch(it)
        self.assertIn("⚙", card(it)["full"]["meta"])

        app.subs_var.set(True)
        app.sub_langs_var.set("en,fr")
        app.name_var.set("%(uploader)s - %(title)s")
        app.proxy_var.set("http://p:1")
        app.args_var.set("--global-flag 1")
        app.sponsor_var.set(True)
        app.limit_var.set("2M")
        (WORK / "args.log").unlink(missing_ok=True)
        app.start_all()
        self.assertTrue(wait(lambda: any("-o" in c for c in calls()), 15))
        a = [c for c in calls() if "-o" in c][0]

        def value(flag):
            return a[a.index(flag) + 1]
        self.assertEqual(value("-f"), "137+251")
        self.assertEqual(value("--download-sections"), "*0:00:10-0:00:30")
        self.assertIn("--force-keyframes-at-cuts", a)
        self.assertTrue("--embed-chapters" in a and "--split-chapters" in a)
        self.assertEqual(value("--sub-langs"), "en,fr")
        self.assertEqual((value("--proxy"), value("--limit-rate")), ("http://p:1", "2M"))
        self.assertIn("--sponsorblock-remove", a)
        self.assertTrue(value("-o").endswith("%(uploader)s - %(title)s.%(ext)s"))
        self.assertTrue("--global-flag" in a and "--restrict-filenames" in a and a[a.index("--foo") + 1] == "a b")
        self.assertEqual(it.mode, "video720")

    def test_an_invalid_cut_time_is_rejected(self):
        it = add(U("badtime"))
        dialog = dialogs.ItemDialog(app, it)
        self.addCleanup(dialog.close)
        dialog.start_var.set("abc")
        with mock.patch.object(app, "warn") as warned:
            dialog.apply()
        self.assertTrue(warned.called)
        self.assertEqual(it.overrides, {})

    def delete_test_profile(self):
        app.profile_var.set("Test1")
        with mock.patch.object(app, "ask", return_value=True):
            app.delete_profile()

    def test_profiles_store_and_restore_the_settings(self):
        app.quality_var.set(mod.quality_label("video1080"))
        app.name_var.set("XYZ")
        app.profile_var.set("Test1")
        app.save_profile()
        self.addCleanup(self.delete_test_profile)
        app.name_var.set("other")
        app.kind_var.set("audio")
        app.profile_var.set("Test1")
        app.load_profile()
        self.assertEqual((app.name_var.get(), app.mode_key(), app.kind_var.get()), ("XYZ", "video1080", "video"))
        self.assertIn("Test1", mod.load_settings()["profiles"])

    def test_video_and_audio_offer_their_own_qualities(self):
        combo = app.quality_combo
        video = [combo.itemText(i) for i in range(combo.count())]
        self.assertIn("Up to 1080p", video)
        app.kind_buttons["audio"].click()
        audio = [combo.itemText(i) for i in range(combo.count())]
        self.assertEqual((app.kind_var.get(), app.mode_key()), ("audio", "mp3"))
        self.assertFalse(set(video) & set(audio))
        self.assertFalse(app.also_combo.isEnabled(), "an audio download has no second audio file")
        combo.setCurrentIndex(1)
        self.assertEqual(app.mode_key(), [k for k in mod.MODES if mod.mode_kind(k) == "audio"][1])
        app.kind_buttons["video"].click()
        self.assertEqual(app.mode_key(), "video")
        self.assertTrue(app.kind_buttons["video"].isChecked() and not app.kind_buttons["audio"].isChecked())
        self.assertTrue(app.also_combo.isEnabled())

    def test_settings_window_is_a_single_instance_and_saves_on_close(self):
        app.open_settings()
        first = app.settings_win
        app.open_settings()
        pump(30)
        self.assertIs(app.settings_win, first)
        self.assertEqual(sum(isinstance(w, dialogs.SettingsDialog) and w.isVisible() for w in qt.topLevelWidgets()), 1)
        self.assertIsNotNone(app.subs_check)
        app.limit_var.set("3M")
        app.settings_win.close()
        pump(30)
        self.assertIsNone(app.subs_check)
        self.assertFalse(first.isVisible())
        self.assertEqual(mod.load_settings()["limit"], "3M")
        app.limit_var.set("")

    def test_the_switches_in_the_settings_change_the_real_options(self):
        dialog = dialogs.SettingsDialog(app)
        self.addCleanup(dialog.close)
        dialog.show()
        pump(30)
        before = app.thumb_var.get()
        switch = next(w for w in dialog.findChildren(theme.Switch) if w.accessibleName() == "Embed thumbnail")
        self.assertEqual(switch.isChecked(), before)
        switch.click()
        self.assertEqual(app.thumb_var.get(), not before)
        app.thumb_var.set(before)
        self.assertEqual(switch.isChecked(), before, "the switch follows the option")

    def test_clipboard_watcher_adds_only_new_links(self):
        patch = mock.patch.object(mod, "IS_MAC", False)       # a Mac asks pbpaste (see Responsiveness); this is
        patch.start()                                         # the path through Qt's clipboard
        self.addCleanup(patch.stop)
        set_clip(U("from_clip_before"))
        app.clip_watch_var.set(True)
        self.addCleanup(lambda: app.clip_watch_var.set(False))
        pump(1500)
        self.assertFalse(any("from_clip_before" in i.url for i in app.items), "existing clipboard text is not added")
        set_clip(U("from_clip_new"))
        self.assertTrue(wait(lambda: any("from_clip_new" in i.url for i in app.items), 6))


# ------------------------------------------------------------------------------------- about, icons

class AboutAndIcons(GuiCase):
    def test_about_shows_the_tool_versions_and_copies_them(self):
        dialog = dialogs.AboutDialog(app)
        self.addCleanup(dialog.close)
        self.assertTrue(wait(lambda: "yt-dlp:" in dialog.info_text(), 10), dialog.info_text())
        self.assertIn("Python", dialog.info_text())
        self.assertIn("Qt ", dialog.info_text())
        dialog.copy_info()
        self.assertIn("yt-dlp:", clip())

    def test_the_window_and_the_tray_have_an_icon(self):
        self.assertFalse(app.windowIcon().isNull())
        self.assertIn(256, [s.width() for s in theme.app_icon().availableSizes()])
        image = theme.icon_pixmap(64, dpr=1.0).toImage()
        self.assertEqual((image.width(), image.height()), (64, 64))
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0, "rounded corners")
        self.assertGreater(image.pixelColor(32, 8).alpha(), 250)
        self.assertFalse(theme.tray_icon(True).isNull())
        self.assertTrue(theme.tray_icon(True).isMask(), "a Mac menu-bar icon adapts to light and dark bars")

    def test_icons_for_the_release_build(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed (only the release build needs it)")
        names = mod.write_icons(str(self.out / "icons"))
        self.assertEqual(names, ["icon.png", "icon.ico", "icon.icns"])
        for name in names:
            self.assertGreater((self.out / "icons" / name).stat().st_size, 1000)
        with Image.open(self.out / "icons" / "icon.png") as icon:
            self.assertEqual(icon.size, (1024, 1024))

    def test_icon_command_line_flag(self):
        try:
            __import__("PIL")
        except ImportError:
            self.skipTest("Pillow is not installed (only the release build needs it)")
        import subprocess
        target = self.out / "flag"
        done = subprocess.run([sys.executable, str(gs.ROOT / "simple-ytdlp.py"), "--make-icons", str(target)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(p.name for p in target.iterdir()), ["icon.icns", "icon.ico", "icon.png"])


if __name__ == "__main__":
    unittest.main()


def tearDownModule_texts():
    if os.environ.get("SIMPLE_YTDLP_COLLECT_TEXTS"):
        gs.dump_texts(os.environ["SIMPLE_YTDLP_COLLECT_TEXTS"])


_plain_teardown = tearDownModule


def tearDownModule():                          # noqa: F811 - wraps the one above
    tearDownModule_texts()
    _plain_teardown()
