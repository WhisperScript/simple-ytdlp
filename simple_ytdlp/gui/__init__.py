"""The graphical interface (Qt)."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from .. import core
from . import theme
from .window import App


def run(background: bool = False) -> int:
    """Start the window. background: out of sight at the start (how 'Start with the computer' launches it)."""
    lock = core.InstanceLock()
    wait = 20.0 if os.environ.get("SIMPLE_YTDLP_RELAUNCH") else 0.0        # right after a self-update
    if not lock.claim(show=not background, wait=wait):
        return 0                               # already running: its window was brought to the front
    core.cleanup_old_versions()                # leftovers of a previous self-update
    core.integrate_desktop()                   # Linux AppImage: an entry in the application menu

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    qt.setApplicationName(core.APP_NAME)
    qt.setApplicationDisplayName(core.APP_NAME)
    qt.setDesktopFileName(core.APP_NAME)       # Linux: ties the window to its launcher entry and icon
    qt.setQuitOnLastWindowClosed(False)        # the program lives on in the tray / menu bar
    qt.setWindowIcon(theme.app_icon())

    app = App(background=background)
    app.instance = lock
    lock.on_request(show=lambda: app.ui(app.show_window),
                    quit_=lambda: app.ui(lambda: app.on_close(ask=False)))      # an installer replaces the files
    return qt.exec()


def self_test() -> int:
    """Open the window off screen, paint it once and quit: 0 if that worked. The release build runs this on every
    system to make sure the packaged program starts at all. Nothing is downloaded or registered."""
    import threading
    watchdog = threading.Timer(90, os._exit, (3,))             # a start that hangs must not hang the build
    watchdog.daemon = True
    watchdog.start()
    try:
        return _self_test()
    except Exception as e:                     # a windowed program would show a dialog and wait for a click
        print(f"self-test FAILED: {e!r}")
        return 2
    finally:
        watchdog.cancel()


def _self_test() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    for name in ("_sync_login", "_startup_tools", "_check_app_update", "_bridge_apply"):
        setattr(App, name, lambda self, *args: None)
    app = App(tray=False)
    for _ in range(20):
        qt.processEvents()
    image = app.grab().toImage()
    colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 40) for y in range(0, image.height(), 40)}
    ok = image.width() >= 700 and len(colours) >= 3 and app.view.model().rowCount() == len(app.items)
    font = app.font()
    print(f"platform {qt.platformName()}, style {qt.style().objectName()}, font {font.family()} "
          f"{font.pointSizeF():g} pt ({app.fontMetrics().height()} px), window {app.width()}x{app.height()}")
    print("self-test ok" if ok else f"self-test FAILED: {image.width()}x{image.height()}, {len(colours)} colours")
    return 0 if ok else 1
