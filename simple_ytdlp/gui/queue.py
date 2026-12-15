"""The download queue as a list of cards. Qt only creates what is in view, so a playlist with thousands of videos
costs the same as one with ten. The cards are painted (not built from widgets): crisp on every screen scale."""
from __future__ import annotations

import urllib.request

from PySide6.QtCore import (QAbstractListModel, QEvent, QMimeData, QModelIndex, QPoint, QRect, QRectF, QSize, Qt,
                            QTimer, QUrl)
from PySide6.QtGui import (QColor, QDrag, QFont, QFontMetrics, QImage, QKeySequence, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import QAbstractItemView, QApplication, QListView, QStyledItemDelegate, QToolTip

from .. import core
from ..i18n import tr
from .theme import COLORS, STATUS_COLOR, current_theme

THUMB_W, THUMB_H = 128, 72
CARD_H, CARD_GAP = 92, 8
BTN_W, MORE_W, BTN_H = 110, 40, 30
QUALITY_W = 78                                  # the quality button of a waiting card
BUTTONS = ("primary", "more", "quality")        # the parts of a card (or group header) that act like buttons
HEAD_H, HEAD_GAP = 40, 6                        # the header of a group of downloads
TEXT_X = 166                                    # where the text starts (after strip and thumbnail)


def fetch_thumb_image(url: str) -> QImage | None:
    """Download a thumbnail and crop it to the cards' 16:9 (at twice the size, for sharp high-density screens).
    Runs in a worker thread: QImage may be used there, QPixmap may not."""
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": core.APP_NAME})
        with urllib.request.urlopen(req, timeout=15, context=core._ssl_context()) as r:
            img = QImage.fromData(r.read(4_000_000))
        if img.isNull():
            return None
        w, h = THUMB_W * 2, THUMB_H * 2
        img = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        return img.copy((img.width() - w) // 2, (img.height() - h) // 2, w, h)
    except Exception:
        return None


class Fonts:
    """The fonts of a card, derived from the application's font (the system's, on every platform)."""

    def __init__(self, base: QFont):
        size = base.pointSizeF() if base.pointSizeF() > 0 else 10.0

        def make(delta: float, bold: bool = False) -> QFont:
            f = QFont(base)
            f.setPointSizeF(size + delta)
            f.setBold(bold)
            return f

        self.title, self.status, self.small, self.badge = make(1, True), make(0), make(-1), make(-2, True)
        self.fm = {k: QFontMetrics(getattr(self, k)) for k in ("title", "status", "small", "badge")}


def card_layout(item: core.Item, width: int, fonts: Fonts) -> dict:
    """Where everything of a card goes (rectangles relative to the card's top-left corner) and the texts as they
    are shown (cut with an ellipsis where they do not fit)."""
    fm = fonts.fm
    th, mh, sh = fm["title"].height(), fm["small"].height(), fm["status"].height()
    has_bar = item.status in ("fetching", "downloading", "paused")
    more = QRect(width - 12 - MORE_W, (CARD_H - BTN_H) // 2, MORE_W, BTN_H)
    primary = QRect(more.left() - 6 - BTN_W, more.top(), BTN_W, BTN_H)
    quality, chip = None, ""
    if core.can_change_quality(item):          # the resolution / audio format, changeable while it waits
        chip = core.quality_chip(item)
        quality = QRect(primary.left() - 6 - QUALITY_W, more.top(), QUALITY_W, BTN_H)
    tw = max((quality or primary).left() - 14 - TEXT_X, 40)
    block = th + mh + sh + (10 if has_bar else 0)
    top = 10 + (THUMB_H - block) // 2
    texts = {"title": item.title, "meta": core.card_meta(item), "status": core.status_text(item)}
    shown = {"title": fm["title"].elidedText(texts["title"], Qt.ElideRight, tw),
             "meta": fm["small"].elidedText(texts["meta"], Qt.ElideRight, tw),
             "status": fm["status"].elidedText(texts["status"], Qt.ElideRight, tw)}
    thumb = QRect(26, 10, THUMB_W, THUMB_H)
    out = {"card": QRect(0, 0, width, CARD_H), "strip": QRect(12, 13, 4, 66), "thumb": thumb,
           "title": QRect(TEXT_X, top, tw, th), "meta": QRect(TEXT_X, top + th, tw, mh),
           "status": QRect(TEXT_X, top + th + mh, tw, sh), "primary": primary, "more": more,
           "bar": QRect(TEXT_X, top + th + mh + sh + 5, tw, 3) if has_bar else None,
           "text": shown, "full": texts, "primary_text": tr(core.PRIMARY_ACTION[item.status]), "badge": None,
           "badge_text": "", "quality": quality, "quality_text": chip}
    if item.duration or item.live:
        text = "LIVE" if item.live else core.fmt_duration(item.duration)
        bw, bh = fm["badge"].horizontalAdvance(text) + 10, fm["badge"].height() + 2
        out["badge"] = QRect(thumb.right() - 4 - bw, thumb.bottom() - 4 - bh, bw, bh)
        out["badge_text"] = text
    return out


def header_layout(group: core.Group, members: list, width: int, fonts: Fonts) -> dict:
    """Where everything of a group's header goes and what it says (rectangles relative to its top-left corner)."""
    fm = fonts.fm
    more = QRect(width - 12 - MORE_W, (HEAD_H - 26) // 2, MORE_W, 26)
    action = core.group_action(members)
    primary = QRect(more.left() - 6 - 96, more.top(), 96, 26) if action else None
    right = (primary or more).left() - 12
    tag = tr(core.Group.KINDS[group.kind])
    tag_w = fm["badge"].horizontalAdvance(tag) + 12
    summary = core.group_summary(members)
    x = 34
    room = max(right - x, 40)
    summary_w = min(fm["small"].horizontalAdvance(summary) + 6, max(room - 90 - tag_w, 0))
    title_w = max(min(fm["title"].horizontalAdvance(group.title), room - tag_w - 10 - (summary_w + 12 if summary_w else 0)), 30)
    title = QRect(x, 0, title_w, HEAD_H)
    tag_rect = QRect(title.right() + 9, (HEAD_H - fm["badge"].height() - 4) // 2, tag_w, fm["badge"].height() + 4)
    return {"card": QRect(0, 0, width, HEAD_H), "arrow": QRect(10, 0, 22, HEAD_H), "title": title, "tag": tag_rect,
            "summary": QRect(right - summary_w, 0, summary_w, HEAD_H) if summary_w else None,
            "primary": primary, "more": more, "quality": None, "primary_text": tr(action) if action else "",
            "text": {"title": fm["title"].elidedText(group.title, Qt.ElideRight, title_w), "tag": tag,
                     "summary": fm["small"].elidedText(summary, Qt.ElideRight, summary_w) if summary_w else ""},
            "full": {"title": group.title, "summary": summary}}


class QueueModel(QAbstractListModel):
    """The rows of the list: the window's items, or those of them that match the search."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.view.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.view.rows):
            return None
        item = self.view.rows[index.row()]
        if role == Qt.UserRole:
            return item
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):        # what a screen reader says
            if isinstance(item, core.Group):
                return f"{item.title}, {core.group_summary(self.view.app.group_members(item))}"
            return f"{item.title}, {core.status_text(item)}"
        return None


class CardDelegate(QStyledItemDelegate):
    def __init__(self, view: "QueueView"):
        super().__init__(view)
        self.view = view

    def sizeHint(self, _option, index) -> QSize:
        if isinstance(index.data(Qt.UserRole), core.Group):
            return QSize(200, HEAD_H + HEAD_GAP)
        return QSize(200, CARD_H + CARD_GAP)

    def paint_header(self, p: QPainter, option, group: core.Group) -> None:
        view = self.view
        c = COLORS[current_theme()]
        fonts = view.fonts
        lay = header_layout(group, view.app.group_members(group), option.rect.width(), fonts)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(option.rect.topLeft())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["hover"]))
        p.drawRoundedRect(QRectF(lay["card"]).adjusted(1, 1, -1, -1), 8, 8)
        # the fold arrow
        cx, cy = lay["arrow"].center().x() + 1, lay["arrow"].center().y() + 1
        arrow = QPainterPath()
        if group.collapsed:
            arrow.moveTo(cx - 3, cy - 5); arrow.lineTo(cx + 4, cy); arrow.lineTo(cx - 3, cy + 5)       # noqa: E702
        else:
            arrow.moveTo(cx - 5, cy - 3); arrow.lineTo(cx, cy + 4); arrow.lineTo(cx + 5, cy - 3)       # noqa: E702
        p.setPen(QPen(QColor(c["muted"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(arrow)
        p.setFont(fonts.title)
        p.setPen(QColor(c["text"]))
        p.drawText(lay["title"], Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine, lay["text"]["title"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["accent_soft"]))
        p.drawRoundedRect(QRectF(lay["tag"]), 4, 4)
        p.setFont(fonts.badge)
        p.setPen(QColor(c["accent"]))
        p.drawText(lay["tag"], Qt.AlignCenter, lay["text"]["tag"])
        if lay["summary"] is not None:
            p.setFont(fonts.small)
            p.setPen(QColor(c["muted"]))
            p.drawText(lay["summary"], Qt.AlignRight | Qt.AlignVCenter | Qt.TextSingleLine, lay["text"]["summary"])
        p.setFont(fonts.small)
        buttons = [("more", "⋯")] + ([("primary", lay["primary_text"])] if lay["primary"] is not None else [])
        for name, text in buttons:
            state = view.button_state(group, name)
            p.setPen(QPen(QColor(c["border"]), 1))
            p.setBrush(QColor(c["down"] if state == "down" else c["bg"] if state == "hover" else c["surface"]))
            p.drawRoundedRect(QRectF(lay[name]).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            p.setPen(QColor(c["text"]))
            p.drawText(lay[name], Qt.AlignCenter, text)
        p.restore()

    def paint(self, p: QPainter, option, index) -> None:
        item = index.data(Qt.UserRole)
        if item is None:
            return
        if isinstance(item, core.Group):
            self.paint_header(p, option, item)
            return
        view, app = self.view, self.view.app
        c = COLORS[current_theme()]
        fonts = view.fonts
        r = option.rect
        lay = card_layout(item, r.width(), fonts)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.translate(r.topLeft())
        color = QColor(c[STATUS_COLOR[item.status]])
        selected = item.id in app.selected
        # the card
        box = QRectF(lay["card"]).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(c["surface"]))
        p.setPen(QPen(QColor(c["accent"]), 2) if selected else QPen(QColor(c["border"]), 1))
        p.drawRoundedRect(box, 8, 8)
        if view.hasFocus() and app.cursor == item.id and not selected:
            p.setPen(QPen(QColor(c["accent"]), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 8, 8)
        # status strip
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(lay["strip"]), 2, 2)
        # thumbnail
        self._thumb(p, item, lay, c)
        # texts
        for kind, font, fg in (("title", fonts.title, c["text"]), ("meta", fonts.small, c["muted"]),
                               ("status", fonts.status, color)):
            p.setFont(font)
            p.setPen(QColor(fg))
            p.drawText(lay[kind], Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine, lay["text"][kind])
        # progress
        if lay["bar"] is not None:
            bar = QRectF(lay["bar"])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["track"]))
            p.drawRoundedRect(bar, 1.5, 1.5)
            p.setBrush(QColor(c["accent"] if item.status != "paused" else c["warn"]))
            if item.status == "fetching":
                span = bar.width() + 90
                phase = (view.phase + item.id * 37) % span
                x0 = bar.left() + min(max(phase - 60, 0), bar.width())
                x1 = bar.left() + min(max(phase, 0), bar.width())
                p.drawRoundedRect(QRectF(x0, bar.top(), max(x1 - x0, 0), bar.height()), 1.5, 1.5)
            else:
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(min(item.pct, 100), 0) / 100,
                                         bar.height()), 1.5, 1.5)
        # buttons
        p.setFont(fonts.status)
        buttons = [("primary", lay["primary_text"]), ("more", "⋯")]
        if lay["quality"] is not None:
            buttons.append(("quality", lay["quality_text"] + "  ▾"))
        for name, text in buttons:
            state = view.button_state(item, name)
            p.setPen(QPen(QColor(c["accent"] if state == "focus" else c["border"]), 1))
            p.setBrush(QColor(c["down"] if state == "down" else c["hover"] if state == "hover" else c["surface"]))
            p.drawRoundedRect(QRectF(lay[name]).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            p.setPen(QColor(c["text"]))
            p.drawText(lay[name], Qt.AlignCenter, text)
        p.restore()
        app.request_thumb(item)

    def _thumb(self, p: QPainter, item, lay: dict, c: dict) -> None:
        rect = QRectF(lay["thumb"])
        clip = QPainterPath()
        clip.addRoundedRect(rect, 6, 6)
        p.save()
        p.setClipPath(clip)
        if isinstance(item.thumb, QPixmap) and not item.thumb.isNull():
            p.drawPixmap(rect, item.thumb, QRectF(item.thumb.rect()))
        else:
            p.fillRect(rect, QColor(c["thumb"]))
            cx, cy = rect.center().x(), rect.center().y()
            tri = QPainterPath()
            tri.moveTo(cx - 8, cy - 11)
            tri.lineTo(cx - 8, cy + 11)
            tri.lineTo(cx + 12, cy)
            tri.closeSubpath()
            p.fillPath(tri, QColor(c["muted"]))
        p.restore()
        if lay["badge"] is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#c62828") if item.live else QColor(0, 0, 0, 200))
            p.drawRoundedRect(QRectF(lay["badge"]), 3, 3)
            p.setFont(self.view.fonts.badge)
            p.setPen(QColor("#ffffff"))
            p.drawText(lay["badge"], Qt.AlignCenter, lay["badge_text"])


class QueueView(QListView):
    """The list. Selection, keys and the buttons on the cards are handled here and passed on to the window."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("queue")
        self.fonts = Fonts(self.font())
        self.rows: list = []                   # what is shown, top to bottom
        self.press: tuple | None = None        # (item, position) of a press that may become a drag
        self.model_ = QueueModel(self)
        self.setModel(self.model_)
        self.setItemDelegate(CardDelegate(self))
        self.setUniformItemSizes(False)        # group headers are lower than cards
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setFrameShape(QListView.NoFrame)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Download queue")
        self.hover: tuple | None = None        # (item id, "primary" | "more") under the pointer
        self.down: tuple | None = None         # ... being pressed
        self.phase = 0
        self._busy = QTimer(self)
        self._busy.setInterval(40)
        self._busy.timeout.connect(self._busy_tick)

    # -- what the window calls

    def layout(self) -> None:                  # noqa: A003 - the name the window uses for "the list changed"
        """The list of items changed: show it (keeping the scroll position)."""
        bar = self.verticalScrollBar()
        pos = bar.value()
        self.model_.beginResetModel()
        self.rows = self.app.shown_items()
        self.model_.endResetModel()
        bar.setValue(min(pos, bar.maximum()))
        self._animate()

    schedule = layout

    def touch(self, item) -> None:
        """One item changed: repaint its card."""
        try:
            row = self.rows.index(item)
        except ValueError:
            return
        self.viewport().update(self.visualRect(self.model_.index(row)))
        if item.group:                         # its group's header counts it
            head = next((i for i in range(row - 1, -1, -1) if isinstance(self.rows[i], core.Group)), None)
            if head is not None:
                self.viewport().update(self.visualRect(self.model_.index(head)))
        self._animate()

    def refresh_rows(self) -> None:
        self.viewport().update()
        self._animate()

    def scroll_to(self, item) -> None:
        if item in self.rows:
            self.scrollTo(self.model_.index(self.rows.index(item)), QAbstractItemView.EnsureVisible)

    def card(self, item) -> dict:
        """The card's layout as it is painted (texts, rectangles in viewport coordinates under 'at')."""
        rect = self.item_rect(item)
        if isinstance(item, core.Group):
            lay = header_layout(item, self.app.group_members(item), rect.width(), self.fonts)
        else:
            lay = card_layout(item, rect.width(), self.fonts)
        lay["at"] = rect
        return lay

    def item_rows(self) -> list:
        """The downloads among the rows (without the headers of groups)."""
        return [r for r in self.rows if not isinstance(r, core.Group)]

    def item_rect(self, item) -> QRect:
        return self.visualRect(self.model_.index(self.rows.index(item))) if item in self.rows else QRect()

    def visible_items(self) -> list:
        area = self.viewport().rect()
        first, last = self.indexAt(area.topLeft() + QPoint(4, 1)), self.indexAt(area.bottomLeft() + QPoint(4, -1))
        if not first.isValid():
            return []
        end = last.row() if last.isValid() else len(self.rows) - 1
        return [r for r in self.rows[first.row():end + 1] if not isinstance(r, core.Group)]

    def set_base_font(self, font: QFont) -> None:
        self.fonts = Fonts(font)
        self.viewport().update()

    # -- the moving bar of cards that are still loading their info

    def _animate(self) -> None:
        busy = any(it.status == "fetching" for it in self.visible_items())
        if busy and not self._busy.isActive():
            self._busy.start()
        elif not busy and self._busy.isActive():
            self._busy.stop()

    def _busy_tick(self) -> None:
        self.phase += 6
        for it in self.visible_items():
            if it.status == "fetching":
                self.viewport().update(self.item_rect(it))
        self._animate()

    # -- pointer

    def target(self, pos: QPoint) -> tuple:
        """(item, part) at a viewport position; part is 'primary', 'more', 'title', 'status' or ''."""
        index = self.indexAt(pos)
        if not index.isValid():
            return None, ""
        item = index.data(Qt.UserRole)
        rect = self.visualRect(index)
        local = pos - rect.topLeft()
        if isinstance(item, core.Group):       # a header: its two buttons, the rest folds and unfolds
            if local.y() > HEAD_H:
                return None, ""
            lay = header_layout(item, self.app.group_members(item), rect.width(), self.fonts)
            for part in ("primary", "more"):
                if lay[part] is not None and lay[part].contains(local):
                    return item, part
            return item, "head"
        if pos.y() > rect.top() + CARD_H:      # the gap below the card
            return None, ""
        lay = card_layout(item, rect.width(), self.fonts)
        for part in ("primary", "more", "quality", "title", "status"):
            if lay[part] is not None and lay[part].contains(local):
                return item, part
        return item, ""

    def button_state(self, item, name: str) -> str:
        key = (item.id, name)
        if self.down == key and self.hover == key:
            return "down"
        return "hover" if self.hover == key else ""

    def _set_hover(self, key) -> None:
        if key != self.hover:
            self.hover = key
            self.viewport().setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.rows and self.app.items:   # the search hides everything
            p = QPainter(self.viewport())
            p.setPen(QColor(COLORS[current_theme()]["muted"]))
            p.drawText(self.viewport().rect().adjusted(0, 40, 0, 0), Qt.AlignHCenter | Qt.AlignTop,
                       tr("No download matches the search"))
            p.end()

    def mouseMoveEvent(self, event) -> None:
        if self.press is not None and event.buttons() & Qt.LeftButton:
            item, start = self.press
            if (event.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance():
                self.press = None
                self.start_drag(item)
                return
        item, part = self.target(event.position().toPoint())
        self._set_hover((item.id, part) if item is not None and part in BUTTONS else None)

    def leaveEvent(self, event) -> None:
        self._set_hover(None)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self.setFocus(Qt.MouseFocusReason)
        item, part = self.target(event.position().toPoint())
        if event.button() != Qt.LeftButton:
            return
        if item is None:
            self.app.clear_selection()
        elif part in BUTTONS:
            self.down = self.hover = (item.id, part)
            self.viewport().update()
        elif isinstance(item, core.Group):
            self.app.toggle_group(item)
        else:
            mods = event.modifiers()
            self.app.row_click(item, shift=bool(mods & Qt.ShiftModifier), toggle=bool(mods & Qt.ControlModifier))
            self.press = (item, event.position().toPoint())

    def start_drag(self, item) -> bool:
        """Drag the finished file(s) out of the window - into a folder, a chat, an editor. True if a drag started."""
        files = self.app.drag_files(item)
        if not files:
            return False
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(f) for f in files])
        drag = QDrag(self)
        drag.setMimeData(data)
        if isinstance(item.thumb, QPixmap) and not item.thumb.isNull():
            drag.setPixmap(item.thumb.scaledToWidth(96, Qt.SmoothTransformation))
        drag.exec(Qt.CopyAction)
        return True

    def mouseReleaseEvent(self, event) -> None:
        self.press = None
        down, self.down = self.down, None
        self.viewport().update()
        if down is None or event.button() != Qt.LeftButton:
            return
        item, part = self.target(event.position().toPoint())
        if item is not None and (item.id, part) == down:
            if isinstance(item, core.Group):
                if part == "primary":
                    self.app.group_primary(item)
                else:
                    rect = self.card(item)
                    self.app.group_menu(item, self.viewport().mapToGlobal(rect["at"].topLeft()
                                                                          + rect["more"].bottomLeft()))
            elif part == "primary":
                self.app.card_primary(item)
            else:
                rect = self.card(item)
                at = self.viewport().mapToGlobal(rect["at"].topLeft() + rect[part].bottomLeft())
                if part == "quality":
                    self.app.quality_menu(item, at)
                else:
                    self.app.card_menu(item, at)

    def mouseDoubleClickEvent(self, event) -> None:
        item, part = self.target(event.position().toPoint())
        if isinstance(item, core.Group):       # the first click has folded it already
            return
        if event.button() == Qt.LeftButton and item is not None and part not in BUTTONS:
            self.app.card_activate(item)

    def contextMenuEvent(self, event) -> None:
        item, _part = self.target(event.pos())
        if isinstance(item, core.Group):
            self.app.group_menu(item, event.globalPos())
        elif item is not None:
            self.app.card_menu(item, event.globalPos())
        elif event.reason() == event.Reason.Keyboard and self.app.selected_items():
            cur = self.app.selected_items()[0]
            self.app.card_menu(cur, self.viewport().mapToGlobal(self.item_rect(cur).center()))

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            item, part = self.target(event.pos())
            text = ""
            if item is not None:
                if isinstance(item, core.Group):
                    members = self.app.group_members(item)
                    text = (tr("Saved in") + " " + core.tilde_path(self.app.group_out_dir(
                        members[0], self.app.out_var.get() or core.DEFAULT_OUT), 60)) if members and part == "head" else ""
                elif part == "more":
                    text = tr("More actions (or right-click the card)")
                elif part == "quality":
                    text = tr("Choose the quality for this download")
                elif part == "status" and item.status == "failed":
                    text = item.error
                elif part == "title":
                    text = core.card_tooltip(item)
            if text:
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if self.app.cursor is None and self.rows and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self.app.key_move(0)               # arriving with Tab: the first card is the current one
        self.viewport().update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.viewport().update()

    # -- keys

    def keyPressEvent(self, event) -> None:
        app, key, mods = self.app, event.key(), event.modifiers()
        shift, alt = bool(mods & Qt.ShiftModifier), bool(mods & Qt.AltModifier)
        if event.matches(QKeySequence.SelectAll):
            app.select_all()
        elif key in (Qt.Key_Up, Qt.Key_Down):
            delta = -1 if key == Qt.Key_Up else 1
            if alt:
                app.move_selected(delta)
            else:
                app.key_move(delta, extend=shift)
        elif key == Qt.Key_Home:
            app.key_move(-2)
        elif key == Qt.Key_End:
            app.key_move(2)
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            step = max(self.viewport().height() // (CARD_H + CARD_GAP) - 1, 1)
            for _ in range(step):
                app.key_move(-1 if key == Qt.Key_PageUp else 1, extend=shift)
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            app.key_activate()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            app.key_remove()
        elif key == Qt.Key_Escape:
            app.clear_selection()
        elif key == Qt.Key_Space:
            app.toggle_pause()
        elif key == Qt.Key_Menu:
            super().keyPressEvent(event)
        else:
            event.ignore()                     # e.g. Tab moves on, shortcuts of the window still work
