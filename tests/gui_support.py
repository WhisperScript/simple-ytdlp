"""Shared helpers for the tests that open the real window (test_gui.py, test_resume_e2e.py, ...).

The app keeps its settings, queue and history in a fixed folder that is worked out when its core module is
imported, so the package is imported here with that folder redirected to a temporary one - a test run never
touches the data of an installed copy. Every test module gets the package through load_app().

The window runs on Qt's 'offscreen' platform unless QT_QPA_PLATFORM says otherwise, so the tests need no display
and run the same on Linux, Windows and macOS.
"""
import atexit
import importlib
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_ENV = ("HOME", "USERPROFILE", "XDG_DATA_HOME", "LOCALAPPDATA")

_cache: dict = {}


def load_app():
    """(core module, data_dir): the package imported once with its data folder inside a temp dir."""
    if "module" not in _cache:
        home = Path(tempfile.mkdtemp(prefix="simple-ytdlp-test-"))
        atexit.register(shutil.rmtree, home, ignore_errors=True)
        saved = {k: os.environ.get(k) for k in _ENV}
        os.environ.update({"HOME": str(home), "USERPROFILE": str(home),
                           "XDG_DATA_HOME": str(home / "share"), "LOCALAPPDATA": str(home / "local")})
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        for name in [n for n in sys.modules if n == "simple_ytdlp" or n.startswith("simple_ytdlp.")]:
            del sys.modules[name]              # a copy imported elsewhere would point at the real data folder
        try:
            core = importlib.import_module("simple_ytdlp.core")
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        _cache.update(module=core, data=core.SETTINGS_FILE.parent, home=home)     # the folder it really uses
    return _cache["module"], _cache["data"]


def scratch_dir(prefix: str) -> Path:
    """A fresh temporary folder that is removed when the test run ends."""
    return Path(tempfile.mkdtemp(prefix=prefix, dir=_cache.get("home")))


def qt_app():
    """The one QApplication of the test run (skips the calling test if Qt cannot be used)."""
    if "qt" not in _cache:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError as e:
            raise unittest.SkipTest(f"PySide6 is not usable ({e})")
        qt = QApplication.instance() or QApplication(["simple-ytdlp-test"])
        qt.setQuitOnLastWindowClosed(False)
        _cache["qt"] = qt
    return _cache["qt"]


def gui():
    """The window module (simple_ytdlp.gui.window) of the isolated package."""
    load_app()
    qt_app()
    return importlib.import_module("simple_ytdlp.gui.window")


def start_app(settings: dict, **kwargs):
    """(core, qt, app): the window with a clean data folder and the given settings."""
    core, data = load_app()
    qt = qt_app()
    if _cache["home"] not in data.parents:               # never wipe anything but the test's own folder
        raise RuntimeError(f"refusing to clear {data}: it is not inside {_cache['home']}")
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True, exist_ok=True)
    core.save_settings({"theme": "dark", "language": "en", **settings})
    kwargs.setdefault("tray", False)                     # no real notification-area icon in tests
    app = gui().App(**kwargs)
    app.resize(920, 760)
    pump(qt, 100)
    return core, qt, app


def pump(qt, ms: int = 50) -> None:
    """Handle events for a while (worker threads hand their results to the window through queued signals)."""
    end = time.monotonic() + ms / 1000
    while True:
        qt.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.003)


def wait_until(qt, condition, timeout: float = 20.0) -> bool:
    """Handle events until condition() is true; False after the timeout."""
    end = time.monotonic() + timeout
    while True:
        qt.processEvents()
        if condition():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.003)


def close_app(app) -> None:
    """Take the window down without leaving timers, threads or its local server behind."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    app._closing = app._quitting = True
    for it in app.items:
        it.removed = True
        it.stop.set()
    if app.bridge is not None:
        app.bridge.stop()
        app.bridge = None
    if app.tray is not None:
        app.tray.stop()
    for timer in app.findChildren(QTimer):
        timer.stop()
    for widget in QApplication.topLevelWidgets():
        if widget is not app and widget.parent() is app:      # its dialogs - not another window under test
            widget.close()
            widget.deleteLater()
    app.close()
    app.deleteLater()
    pump(QApplication.instance(), 20)


def dump_texts(path) -> None:
    """Write every text the program showed during this run (needs SIMPLE_YTDLP_COLLECT_TEXTS=1): the list a
    translation has to cover."""
    i18n = importlib.import_module("simple_ytdlp.i18n")
    Path(path).write_text("\n".join(repr(t) for t in i18n.seen_texts()), encoding="utf-8")
