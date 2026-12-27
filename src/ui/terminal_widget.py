"""Terminal view: paints the emulated PTT screen and turns the user's keystrokes into terminal bytes.

Grid model: 80x24 cells; a double-byte (Chinese / box-drawing) character takes two cells. The cell width is derived
from the font's *Chinese* glyph (half of it), so ASCII keeps an even grid even in proportional fonts; ASCII glyphs
that are wider than a cell are squeezed to fit instead of overlapping.
Two layouts: fixed (cell size from the chosen font size) and fit (the font size is chosen automatically so the whole
80x24 grid fills the widget and follows window resizing, with crisp text -- no bitmap scaling).
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QScrollBar, QSizePolicy, QWidget

from ..terminal.reading import list_click_keys, merged_push_rows, reading_state
from . import mouse_map
from ..links import Link, find_links
from ..net.client import State
from ..net.paster import MAX_PASTE_CHARS, PREVIEW_CHARS, PasteSender, paste_preview, paste_stats, sanitize_paste
from ..net.poster import encode_big5
from ..net.session import PttSession
from ..terminal import selection as termsel
from ..terminal.screen import BOLD, REVERSE, UNDERLINE, WIDE2
from .theme import terminal_palette
from .image_viewer import InlineTerminalImages
_K = Qt.Key
_SPECIAL = {
    _K.Key_Return: b"\r", _K.Key_Enter: b"\r", _K.Key_Backspace: b"\x08", _K.Key_Tab: b"\t", _K.Key_Escape: b"\x1b",
    _K.Key_Up: b"\x1b[A", _K.Key_Down: b"\x1b[B", _K.Key_Right: b"\x1b[C", _K.Key_Left: b"\x1b[D",
    _K.Key_Home: b"\x1b[1~", _K.Key_Insert: b"\x1b[2~", _K.Key_Delete: b"\x1b[3~", _K.Key_End: b"\x1b[4~",
    _K.Key_PageUp: b"\x1b[5~", _K.Key_PageDown: b"\x1b[6~",
}


def key_to_bytes(key: int, mods, text: str) -> tuple[bytes | None, str | None]:
    """Translate one key press. Returns (bytes, None) | (bytes, warning) | (None, None) when ignored."""
    if key in _SPECIAL:
        return _SPECIAL[key], None
    if mods & Qt.KeyboardModifier.ControlModifier and _K.Key_A <= key <= _K.Key_Z:
        return bytes([key - _K.Key_A + 1]), None
    if text and text.isprintable():
        data, bad = encode_big5(text)
        if bad:
            return data, f"字元「{text}」無法以 Big5 輸入到 PTT，已以「?」代替。"
        return data, None
    return None, None


def cell_metrics(font: QFont) -> tuple[float, float]:
    """(cell width, cell height) for a font: width from the Chinese glyph so the grid stays even."""
    fm = QFontMetricsF(font)
    return max(fm.horizontalAdvance("M"), fm.horizontalAdvance("中") / 2.0, 4.0), fm.height() + 2.0


_BOX = {  # char -> (up, down, left, right) line weight: 0 none, 1 light, 2 heavy (double lines are drawn heavy)
    "─": (0, 0, 1, 1), "━": (0, 0, 2, 2), "│": (1, 1, 0, 0), "┃": (2, 2, 0, 0),
    "┌": (0, 1, 0, 1), "┐": (0, 1, 1, 0), "└": (1, 0, 0, 1), "┘": (1, 0, 1, 0),
    "├": (1, 1, 0, 1), "┤": (1, 1, 1, 0), "┬": (0, 1, 1, 1), "┴": (1, 0, 1, 1), "┼": (1, 1, 1, 1),
    "┏": (0, 2, 0, 2), "┓": (0, 2, 2, 0), "┗": (2, 0, 0, 2), "┛": (2, 0, 2, 0),
    "┣": (2, 2, 0, 2), "┫": (2, 2, 2, 0), "┳": (0, 2, 2, 2), "┻": (2, 0, 2, 2), "╋": (2, 2, 2, 2),
    "═": (0, 0, 2, 2), "║": (2, 2, 0, 0), "╔": (0, 2, 0, 2), "╗": (0, 2, 2, 0), "╚": (2, 0, 0, 2), "╝": (2, 0, 2, 0),
    "╠": (2, 2, 0, 2), "╣": (2, 2, 2, 0), "╦": (0, 2, 2, 2), "╩": (2, 0, 2, 2), "╬": (2, 2, 2, 2),
}
# block elements as fractions of the cell: (x0, y0, x1, y1)
_BLOCKS = {"▀": (0, 0, 1, .5), "▐": (.5, 0, 1, 1), "▔": (0, 0, 1, 1 / 8), "▕": (7 / 8, 0, 1, 1),
           "▘": (0, 0, .5, .5), "▝": (.5, 0, 1, .5), "▖": (0, .5, .5, 1), "▗": (.5, .5, 1, 1)}
for _i, _c in enumerate("▁▂▃▄▅▆▇█"):
    _BLOCKS[_c] = (0, 1 - (_i + 1) / 8, 1, 1)
for _i, _c in enumerate("▉▊▋▌▍▎▏"):
    _BLOCKS[_c] = (0, 0, (7 - _i) / 8, 1)
_QUADS = {"▙": ("▘", "▖", "▗"), "▚": ("▘", "▗"), "▛": ("▘", "▝", "▖"), "▜": ("▘", "▝", "▗"), "▟": ("▝", "▖", "▗")}
_SHADE = {"░": 64, "▒": 128, "▓": 192}
_TRI = {"◢": ((1, 0), (1, 1), (0, 1)), "◣": ((0, 0), (1, 1), (0, 1)), "◤": ((0, 0), (1, 0), (0, 1)), "◥": ((0, 0), (1, 0), (1, 1))}


def draw_special(p: QPainter, c: str, r: QRectF, color: QColor) -> bool:
    """Draw block / shade / triangle / box-drawing characters geometrically so ASCII art fills its cells exactly
    (font glyphs leave gaps or differ in size between fonts). Returns False for ordinary characters."""
    def frac(b):
        p.fillRect(QRectF(r.left() + b[0] * r.width(), r.top() + b[1] * r.height(),
                          (b[2] - b[0]) * r.width() + .6, (b[3] - b[1]) * r.height() + .6), color)
    if c in _BLOCKS:
        frac(_BLOCKS[c])
    elif c in _QUADS:
        for q in _QUADS[c]:
            frac(_BLOCKS[q])
    elif c in _SHADE:
        col = QColor(color)
        col.setAlpha(_SHADE[c])
        p.fillRect(r, col)
    elif c in _TRI:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPolygon(QPolygonF([QPointF(r.left() + x * r.width(), r.top() + y * r.height()) for x, y in _TRI[c]]))
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif c in _BOX:
        up, down, left, right = _BOX[c]
        cx, cy = r.center().x(), r.center().y()
        thin = max(1.0, r.height() / 14)
        for wgt, x1, y1, x2, y2 in ((up, cx, r.top(), cx, cy), (down, cx, cy, cx, r.bottom()),
                                    (left, r.left(), cy, cx, cy), (right, cx, cy, r.right(), cy)):
            if wgt:
                t = thin * (2 if wgt == 2 else 1)
                if x1 == x2:
                    p.fillRect(QRectF(x1 - t / 2, y1 - (t / 2 if wgt and y2 == cy else 0), t, abs(y2 - y1) + t / 2 + .6), color)
                else:
                    p.fillRect(QRectF(x1 - (t / 2 if x2 == cx else 0), y1 - t / 2, abs(x2 - x1) + t / 2 + .6, t), color)
    else:
        return False
    return True


class TerminalWidget(QWidget):
    notice = Signal(str)
    pasteStateChanged = Signal(bool)

    PREFERRED = ("MingLiU", "NSimSun", "Microsoft JhengHei Mono", "Consolas", "Courier New")

    def __init__(self, session: PttSession, parent=None, family: str = "", px: int = 17, fill: bool = False):
        super().__init__(parent)
        self.s = session
        self.theme_name = "dark"
        self.colors = terminal_palette(self.theme_name)
        self.fill = fill
        self.cw, self.ch = 9.0, 19.0
        self.sx, self.sy, self.ox, self.oy = 1.0, 1.0, 0.0, 0.0   # glyph stretch and grid offset (fit mode)
        self.locked = False                             # True while an automatic typing / login run owns the keyboard
        self.cursor_style = "outline"                   # outline / block / underline / bar
        self.notepad = False                            # disguise mode: plain black text on white, no ANSI colours
        self.links_enabled = True                       # disguise mode turns links off (they stay visible as text)
        self.mouse = {k: d for k, (d, _c) in mouse_map.SETTINGS.items()}   # mouse browsing (see mouse_map)
        self._right_wheel_used = False                  # right+wheel was used: swallow the context menu once
        self._sel_snapshot = ""                          # selected text when the selection was made
        self.push_merge = True                          # paint consecutive pushes by the same id as one block
        self._edge_hover = False                        # pointer on the left edge while reading: show "←"
        self._row_hover = False                         # pointer over a clickable article / board list row
        self._edge_notice_at = 0.0
        self.stretch = False                            # True: distort glyphs so the grid fills the area completely
        self._adv: dict[str, float] = {}
        self._links: list[Link] = []
        self._painted: list = []                        # per-row content already scheduled for painting
        self._hover_link: Link | None = None
        self._press_link: Link | None = None
        self.inline_images = InlineTerminalImages(self)
        self.inline_images.changed.connect(self._inline_images_changed)
        self._inline_cache_key = None
        self._inline_cache_value: tuple = ({}, [])
        self._press_image: str | None = None
        self._hover_image: str | None = None
        self.inline_width_ratio = 1.0
        self.SCROLLBAR_WIDTH = 12
        self._scroll_y = 0.0
        self._scroll_wheel = 0.0
        self._scrollbar = QScrollBar(Qt.Orientation.Vertical, self)
        self._scrollbar.setFixedWidth(self.SCROLLBAR_WIDTH)
        self._scrollbar.setVisible(False)
        self._scrollbar.valueChanged.connect(self._on_scroll_changed)
        self._press_pos = QPointF()
        self._press_dragged = False
        self._press_multi = False
        self._sel_anchor: tuple[int, int] | None = None
        self._sel_cursor: tuple[int, int] | None = None
        self._sel_rect = False
        self._sel_selecting = False
        self._click_count = 0
        self._last_click_time = 0.0
        self._last_click_pos = QPointF()
        self.pasting = False
        self._paster = PasteSender(self.s, self._paste_blocked_reason, self)
        self._paster.finished.connect(self._paste_finished)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)           # never grabs focus on its own
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.apply_font(family, px)
        self.set_fill(fill)
        self.s.screenChanged.connect(self._on_screen_changed)
        self._refresh_links()

    @classmethod
    def default_family(cls) -> str:
        fams = set(QFontDatabase.families())
        return next((f for f in cls.PREFERRED if f in fams), "monospace")

    # ----------------------------------------------------------------- font / layout
    def _make_font(self, family: str, px: int) -> QFont:
        f = QFont(family or self.default_family())
        f.setPixelSize(max(6, min(96, int(px))))
        f.setFixedPitch(True)
        return f

    def apply_font(self, family: str = "", px: int = 17) -> None:
        """Set the user's font (family + size). In fit mode the size is only the starting point."""
        self.font_ = self._make_font(family, px)           # the user's choice (tests / settings read this)
        self.draw_font = self.font_
        self._relayout()

    def set_fill(self, fill: bool) -> None:
        """Fit mode: the grid fills the widget and the font size follows the window size."""
        self.fill = fill
        if fill:
            self.setMinimumSize(240, 144)
            self.setMaximumSize(16777215, 16777215)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._relayout()

    def set_stretch(self, on: bool) -> None:
        self.stretch = bool(on)
        self._relayout()

    def set_theme(self, name: str) -> None:
        """Switch the terminal ANSI palette immediately (light/dark)."""
        self.theme_name = name if name in ("light", "dark") else "dark"
        self.colors = terminal_palette(self.theme_name)
        self.update()

    def set_notepad(self, on: bool) -> None:
        """Plain-text (Notepad) look: black text on white, no ANSI colours, bar caret."""
        on = bool(on)
        if on == self.notepad:
            return
        if on:
            self._notepad_cursor_style = self.cursor_style
            self.cursor_style = "bar"
            self.notepad = True
        else:
            self.notepad = False
            self.cursor_style = getattr(self, "_notepad_cursor_style", self.cursor_style)
        self.update()

    def set_links_enabled(self, on: bool) -> None:
        """Links remain readable text, but hover/click activation can be disabled (disguise mode)."""
        on = bool(on)
        if on == self.links_enabled:
            return
        self.links_enabled = on
        if not on:
            self._hover_link = None
            self.unsetCursor()
            self.linkHovered.emit("")
        self.update()

    # ----------------------------------------------------------------- links / mouse
    linkActivated = Signal(str)
    inlineImageActivated = Signal(str)
    linksChanged = Signal(object)
    linkHovered = Signal(str)                 # URL under the pointer, "" when none

    def _on_screen_changed(self) -> None:
        # Keep a finished selection while the text under it is unchanged: PTT redraws the clock /
        # status line on its own, and clearing on every redraw made the right-click "複製" useless.
        if self.has_selection() and not self._sel_selecting:
            if self.selection_text() != self._sel_snapshot:
                self.clear_selection()
        elif not self._sel_selecting:
            self.clear_selection()
        self._refresh_links()
        self._update_changed_rows()

    def _update_changed_rows(self) -> None:
        """Repaint only what changed: a full 24x80 repaint per received chunk froze the window."""
        scr = self.s.screen
        merged = merged_push_rows(scr) if self.push_merge and not self.notepad else {}
        links: dict[int, list] = {}
        for link in self._links:
            links.setdefault(link.row, []).append((link.start_col, link.end_col))
        rows = [(tuple(row), merged.get(y), links.get(y), scr.cur.x if scr.cur.y == y else None)
                for y, row in enumerate(scr.grid)]
        old, self._painted = self._painted, rows
        if len(old) != len(rows) or self.inline_images.images or self.has_selection():
            self.update()
            return
        for y, row in enumerate(rows):
            if row != old[y]:
                self.update(self._row_rect(y))

    def _row_rect(self, y: int) -> QRect:
        """Full-width strip of one grid row, with room for the pixels that spill over its edges."""
        top = self.oy - self._scroll_y + y * self.ch
        return QRectF(0, top - 2, self.width(), self.ch + 4).toAlignedRect()

    def _refresh_links(self) -> None:
        self._links = find_links(self.s.screen)
        if self._hover_link is not None and self._hover_link not in self._links:
            self._hover_link = None
            self.unsetCursor()
            self.linkHovered.emit("")
        self.linksChanged.emit(list(self._links))

    def links(self) -> list[Link]:
        return list(self._links)

    def link_at(self, pos) -> Link | None:
        if not self.links_enabled:
            return None
        rc = self._row_col(pos)
        if rc is None:
            return None
        row, col = rc
        return next((link for link in self._links if link.contains(row, col)), None)

    def _row_col(self, pos) -> tuple[int, int] | None:
        if self.cw <= 0 or self.ch <= 0:
            return None
        x = (pos.x() - self.ox) / self.cw
        y = pos.y() - self.oy + self._scroll_y
        if x < 0 or y < 0 or x >= self.s.screen.cols:
            return None
        col = int(x)
        bands, _placements = self._inline_info(self.cw)
        for row in range(self.s.screen.rows):
            if y < self.ch:
                return row, col
            y -= self.ch
            band = bands.get(row, 0.0)
            if band:
                if y < band:
                    return None
                y -= band
        return None

    def _cell_at(self, pos, clamp_to_grid: bool = False) -> tuple[int, int] | None:
        if self.cw <= 0 or self.ch <= 0:
            return None
        rows, cols = self.s.screen.rows, self.s.screen.cols
        if not self.inline_images.images:
            x = (pos.x() - self.ox) / self.cw
            y = (pos.y() - self.oy + self._scroll_y) / self.ch
            if not clamp_to_grid and (x < 0 or y < 0 or x >= cols or y >= rows):
                return None
            return termsel.clamp((int(y), int(x)), cols, rows)
        if not clamp_to_grid:
            rc = self._row_col(pos)
            return termsel.clamp(rc, cols, rows) if rc is not None else None
        x = int((pos.x() - self.ox) / self.cw)
        y = pos.y() - self.oy + self._scroll_y
        if y < 0:
            return termsel.clamp((0, x), cols, rows)
        bands, _placements = self._inline_info(self.cw)
        for row in range(rows):
            if y < self.ch:
                return termsel.clamp((row, x), cols, rows)
            y -= self.ch
            band = bands.get(row, 0.0)
            if band:
                if y < band:
                    return termsel.clamp((row, cols - 1), cols, rows)
                y -= band
        return termsel.clamp((rows - 1, x), cols, rows)

    def inline_image_at(self, pos) -> str | None:
        """URL of the inline image thumbnail under pos, or None."""
        if not self.inline_images.images:
            return None
        for url, rect in self._inline_image_rects():
            if rect.contains(pos):
                return url
        return None

    def _inline_entry_rows(self) -> list[tuple[str, int, int, int]]:
        rows = self.s.screen.rows
        return [(url, row, start, end) for url, row, start, end in self.inline_images.images
                if 0 <= row < rows]

    def _inline_info(self, cw: float):
        """Return ({row: band_height}, [(url, row, x, local_y, width, height)]) scaled to the grid width."""
        entries = tuple(self._inline_entry_rows())
        ratio = max(0.05, min(1.0, float(self.inline_width_ratio)))
        key = (round(cw, 3), round(ratio, 3), self.s.screen.cols, entries)
        if key == self._inline_cache_key:
            return self._inline_cache_value
        if not entries:
            value = ({}, [])
            self._inline_cache_key, self._inline_cache_value = key, value
            return value
        gap, pad_top, pad_bottom = 6.0, 4.0, 6.0
        content_right = max(float(self.s.screen.cols * cw), cw)
        image_w = max(1.0, min(content_right, content_right * ratio))
        max_x = max(0.0, content_right - image_w)
        by_row: dict[int, list[tuple[str, int, int]]] = {}
        for url, row, start, end in entries:
            by_row.setdefault(row, []).append((url, start, end))
        bands: dict[int, float] = {}
        placements: list[tuple[str, int, float, float, float, float]] = []
        for row, row_entries in sorted(by_row.items()):
            row_entries.sort(key=lambda item: item[1])
            lines: list[dict[str, float]] = []
            placed: list[tuple[str, float, int, float, float]] = []
            for url, start, _end in row_entries:
                pix = self.inline_images.pixmap(url)
                aspect = (pix.height() / pix.width()) if pix is not None and not pix.isNull() and pix.width() > 0 else 0.75
                w, h = image_w, max(1.0, image_w * aspect)
                pref = min(max(0.0, start * cw), max_x)
                if not lines:
                    lines.append({"right": pref + w, "height": h})
                    x, line = pref, 0
                else:
                    last = lines[-1]
                    if pref >= last["right"] + gap and pref + w <= content_right + 0.01:
                        x = pref
                        last["right"] = x + w
                        last["height"] = max(last["height"], h)
                    elif last["right"] + gap + w <= content_right + 0.01:
                        x = last["right"] + gap
                        last["right"] = x + w
                        last["height"] = max(last["height"], h)
                    else:
                        x = pref
                        lines.append({"right": pref + w, "height": h})
                    line = len(lines) - 1
                placed.append((url, x, line, w, h))
            bands[row] = pad_top + sum(line["height"] for line in lines) + max(0, len(lines) - 1) * gap + pad_bottom
            y = pad_top
            for idx, line in enumerate(lines):
                if idx:
                    y += gap
                for url, x, line_idx, w, h in placed:
                    if line_idx == idx:
                        placements.append((url, row, x, y, w, h))
                y += line["height"]
        value = (bands, placements)
        self._inline_cache_key, self._inline_cache_value = key, value
        return value

    def _inline_bands(self, cw: float) -> dict[int, float]:
        return self._inline_info(cw)[0]

    def _row_layout(self, cw: float, ch: float):
        bands, placements = self._inline_info(cw)
        tops: list[float] = []
        y = 0.0
        for row in range(self.s.screen.rows):
            tops.append(y)
            y += ch + bands.get(row, 0.0)
        return tops, y, bands, placements

    def _row_top(self, row: int) -> float:
        if not self.inline_images.images:
            return row * self.ch
        tops, _total, _bands, _placements = self._row_layout(self.cw, self.ch)
        if 0 <= row < len(tops):
            return tops[row]
        return row * self.ch

    def _inline_image_rects(self):
        if not self.inline_images.images:
            return []
        cw, ch = self.cw, self.ch
        tops, _total, _bands, placements = self._row_layout(cw, ch)
        return [(url, QRectF(self.ox + x, self.oy - self._scroll_y + tops[row] + ch + local_y, w, h))
                for url, row, x, local_y, w, h in placements]

    def _inline_images_changed(self) -> None:
        self._inline_cache_key = None
        self._relayout()
        self.update()

    def set_inline_images(self, images: list[tuple[str, int, int, int]], thumb_size: QSize,
                          width_ratio: float = 1.0) -> None:
        """Paint image previews under their links, scaled to the grid width and scrollable."""
        self._inline_cache_key = None
        self.inline_width_ratio = max(0.05, min(1.0, float(width_ratio)))
        self.inline_images.set_images(images, thumb_size)
        self._relayout()
        self.update()

    def clear_inline_images(self) -> None:
        if not self.inline_images.images:
            return
        self._inline_cache_key = None
        self.inline_images.clear()
        self._relayout()
        self.update()

    def _next_click_count(self, pos) -> int:
        now = time.monotonic()
        near = abs(pos.x() - self._last_click_pos.x()) + abs(pos.y() - self._last_click_pos.y()) <= QApplication.startDragDistance()
        within = now - self._last_click_time <= QApplication.doubleClickInterval() / 1000.0
        if near and within:
            count = self._click_count + 1
            if count > 3:
                count = 1
        else:
            count = 1
        self._click_count, self._last_click_time, self._last_click_pos = count, now, pos
        return count

    def _apply_click_selection(self, count: int, pos) -> None:
        cell = self._cell_at(pos)
        if cell is None:
            self.clear_selection()
            return
        row, col = cell
        if count >= 3:
            self._sel_anchor, self._sel_cursor = (row, 0), (row, len(self.s.screen.grid[row]) - 1)
        else:
            span = termsel.word_span(self.s.screen.grid, row, col)
            if span is None:
                self.clear_selection()
                return
            self._sel_anchor, self._sel_cursor = (row, span[0]), (row, span[1])
        self._sel_rect = False
        self._sel_selecting = False
        self._sel_snapshot = self.selection_text()
        self.update()

    def has_selection(self) -> bool:
        return self._sel_anchor is not None and self._sel_cursor is not None

    def selection_text(self) -> str:
        if not self.has_selection():
            return ""
        return termsel.selection_text(self.s.screen.grid, self._sel_anchor, self._sel_cursor, self._sel_rect)

    def clear_selection(self) -> None:
        if self._sel_anchor is None and self._sel_cursor is None:
            return
        self._sel_anchor = self._sel_cursor = None
        self._sel_rect = False
        self.update()

    def select_all(self) -> None:
        rows, cols = self.s.screen.rows, self.s.screen.cols
        self._sel_anchor, self._sel_cursor = (0, 0), (rows - 1, cols - 1)
        self._sel_rect = False
        self._sel_snapshot = self.selection_text()
        self.update()

    def copy_selection(self) -> bool:
        if not self.has_selection():
            return False
        text = self.selection_text()
        if not text:
            return False
        QGuiApplication.clipboard().setText(text)
        self.notice.emit(f"已複製選取的文字（{len(text)} 字）。")
        return True

    def copy_screen(self) -> bool:
        text = termsel.screen_text(self.s.screen.grid)
        if not text:
            self.notice.emit("畫面沒有可複製的文字。")
            return False
        QGuiApplication.clipboard().setText(text)
        self.notice.emit(f"已複製整個畫面（{len(text)} 字）。")
        return True

    def _paste_blocked_reason(self) -> str | None:
        if self.locked:
            return "自動輸入／登入輔助進行中，無法貼上。"
        return None

    def _set_pasting(self, on: bool) -> None:
        on = bool(on)
        if self.pasting == on:
            return
        self.pasting = on
        self.pasteStateChanged.emit(on)

    def _paste_finished(self, _ok: bool, msg: str) -> None:
        self._set_pasting(False)
        self.notice.emit(msg)

    def cancel_paste(self, why: str = "程式關閉，已停止貼上。") -> None:
        """Stop a clipboard paste and release its send lock (used by the window close path)."""
        if self._paster.running:
            self._paster.cancel(why)

    def paste_from_clipboard(self) -> bool:
        if self.pasting or self._paster.running:
            self.notice.emit("貼上進行中，請稍候。")
            return False
        if self.locked:
            self.notice.emit("自動輸入／登入輔助進行中，無法貼上。")
            return False
        if self.s.client.state is not State.CONNECTED:
            self.notice.emit("尚未連線，無法貼上。")
            return False
        raw = QGuiApplication.clipboard().text()
        if not raw:
            self.notice.emit("剪貼簿沒有文字。")
            return False
        text, removed = sanitize_paste(raw)
        if not text:
            self.notice.emit("剪貼簿沒有可貼上的文字（控制字元已忽略）。")
            return False
        data, bad = encode_big5(text)
        if bad:
            shown = "、".join(f"「{c}」" for _i, c in bad[:5])
            self.notice.emit(f"貼上內容有 {len(bad)} 個無法以 Big5 編碼的字元（{shown}），將以「?」代替。")
        chars, lines = paste_stats(text)
        if chars > MAX_PASTE_CHARS:
            msg = f"貼上內容共 {chars} 字，超過上限 {MAX_PASTE_CHARS} 字，已拒絕貼上。請分成較小的段落。"
            QMessageBox.warning(self, "貼上內容過長", msg)
            self.notice.emit(msg)
            return False
        if lines > 1 or chars > PREVIEW_CHARS:
            answer = QMessageBox.question(
                self, "確認貼上",
                f"將貼上 {chars} 字、{lines} 行（換行會送成 Enter）。\n\n{paste_preview(text)}\n\n確定要貼上嗎？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                self.notice.emit("已取消貼上。")
                return False
        self._set_pasting(True)
        why = self._paster.start(text)
        if why:
            self._set_pasting(False)
            self.notice.emit("無法貼上：" + why)
            return False
        if not self._paster.running:
            return False
        self.clear_selection()
        extra = f"，已忽略 {removed} 個控制字元" if removed else ""
        self.notice.emit(f"貼上中…（{chars} 字、{lines} 行{extra}）；已暫停輸入標題／內文、登入與前往看板。")
        return True

    def copy_link(self, url: str) -> bool:
        if not url:
            return False
        QGuiApplication.clipboard().setText(url)
        self.notice.emit(f"已複製連結：{url}")
        return True

    def _build_context_menu(self, link_url: str = "") -> QMenu:
        menu = QMenu(self)
        if link_url:
            menu.addAction("複製連結").triggered.connect(lambda: self.copy_link(link_url))
        act_copy = menu.addAction("複製" if self.has_selection() else "複製（先用左鍵拖曳選取文字）")
        act_copy.setEnabled(self.has_selection())
        act_copy.triggered.connect(self.copy_selection)
        menu.addAction("全選畫面").triggered.connect(self.select_all)
        menu.addAction("複製整個畫面").triggered.connect(self.copy_screen)
        menu.addSeparator()
        menu.addAction("貼上").triggered.connect(self.paste_from_clipboard)
        return menu

    def contextMenuEvent(self, e):
        if self._right_wheel_used:                         # right button was a wheel modifier, not a menu click
            self._right_wheel_used = False
            e.accept()
            return
        link = self.link_at(QPointF(e.pos())) if self.links_enabled else None
        menu = self._build_context_menu(link.url if link else "")
        menu.exec(e.globalPos())

    def _selection_spans(self) -> dict[int, list[tuple[int, int]]]:
        spans: dict[int, list[tuple[int, int]]] = {}
        if self.has_selection():
            for row, start, end in termsel.selection_rows(self.s.screen.grid, self._sel_anchor, self._sel_cursor, self._sel_rect):
                spans.setdefault(row, []).append((start, end))
        return spans

    def _in_back_edge(self, pos) -> bool:
        """Pointer on the left edge (margin + first column) while an article is open."""
        if self.notepad or self.locked or self.pasting or pos.x() > self.ox + self.cw * 1.5:
            return False
        return reading_state(self.s.screen) is not None

    def mouseMoveEvent(self, e):
        edge = self._in_back_edge(e.position()) and not (e.buttons() & Qt.MouseButton.LeftButton)
        if edge != self._edge_hover:
            self._edge_hover = edge
            self.update()
        link = self.link_at(e.position())
        image = self.inline_image_at(e.position())
        row_hover = link is None and image is None and not (e.buttons() & Qt.MouseButton.LeftButton) \
            and self._list_keys_at(e.position()) is not None
        if link != self._hover_link or row_hover != self._row_hover or image != self._hover_image:
            if link != self._hover_link:
                self._hover_link = link
                self.linkHovered.emit(link.url if link else "")
                self.update()
            self._row_hover = row_hover
            self._hover_image = image
            if link is None and image is None and not row_hover:
                self.unsetCursor()
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
        if e.buttons() & Qt.MouseButton.LeftButton:
            dx, dy = e.position().x() - self._press_pos.x(), e.position().y() - self._press_pos.y()
            if abs(dx) + abs(dy) > QApplication.startDragDistance():
                self._press_dragged = True
            if self._sel_selecting and self._sel_anchor is not None:
                cell = self._cell_at(e.position(), clamp_to_grid=True)
                if cell is not None:
                    self._sel_cursor = cell
                    self._sel_rect = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
                    self.update()
        super().mouseMoveEvent(e)

    def _send_nav(self, data: bytes, what: str) -> bool:
        """Mouse browsing: send navigation key bytes unless typing/login/paste owns the connection."""
        if not data:
            return False
        if self.locked or self.pasting:
            self.notice.emit(f"自動輸入、登入或貼上進行中，{what}已暫停。")
            return True
        if self.s.send_user_bytes(data) is False:
            self.notice.emit(f"尚未連線，{what}未送出。")
        else:
            self.clear_selection()
        return True

    def mousePressEvent(self, e):
        btn = e.button()
        if btn == Qt.MouseButton.RightButton:
            self._right_wheel_used = False
        elif btn in (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton):
            data = mouse_map.side_bytes(self.mouse["mouse.side"], btn == Qt.MouseButton.ForwardButton)
            if self._send_nav(data, "滑鼠側鍵"):
                e.accept()
                return
        elif btn == Qt.MouseButton.MiddleButton:
            if self._send_nav(mouse_map.middle_bytes(self.mouse["mouse.middle"]), "滑鼠中鍵"):
                e.accept()
                return
        if e.button() == Qt.MouseButton.LeftButton and self._edge_hover and self._in_back_edge(e.position()):
            self._edge_hover = False
            self._send_nav(b"\x1b[D", "返回文章列表")      # ← = leave the article (back to the list)
            self.update()
            e.accept()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            pos = e.position()
            self._press_image = self.inline_image_at(pos)
            if self._press_image is not None:
                self._press_pos = pos
                self._press_dragged = False
                self._press_multi = False
                e.accept()
                return
            self._press_link = self.link_at(pos)
            self._press_pos = pos
            self._press_dragged = False
            self._press_multi = False
            count = self._next_click_count(pos)
            if count >= 2:
                self._apply_click_selection(count, pos)
                self._press_multi = True
                self._press_dragged = True
            else:
                cell = self._cell_at(pos)
                if cell is None:
                    self.clear_selection()
                    self._sel_selecting = False
                else:
                    self._sel_anchor = self._sel_cursor = cell
                    self._sel_rect = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
                    self._sel_selecting = True
                    self.update()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            pos = e.position()
            count = self._next_click_count(pos)
            if count < 2:
                count = self._click_count = 2
            self._press_link = self.link_at(pos)
            self._press_pos = pos
            self._press_dragged = True
            self._press_multi = True
            self._apply_click_selection(count, pos)
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            pos = e.position()
            link, dragged, multi = self._press_link, self._press_dragged, self._press_multi
            image = self._press_image
            self._press_link, self._press_dragged, self._press_multi = None, False, False
            self._press_image = None
            if image is not None:
                if not dragged and self.inline_image_at(pos) == image:
                    self.inlineImageActivated.emit(image)
                e.accept()
                return
            if multi:
                self._sel_selecting = False
                e.accept()
                return
            if dragged:
                if self._sel_selecting and self._sel_anchor is not None:
                    cell = self._cell_at(pos, clamp_to_grid=True)
                    if cell is not None:
                        self._sel_cursor = cell
                    self.update()
                self._sel_selecting = False
                self._sel_snapshot = self.selection_text()
                e.accept()
                return
            self._sel_selecting = False
            self.clear_selection()
            if link is not None and self.link_at(pos) == link:
                self.linkActivated.emit(link.url)
                e.accept()
                return
            press_cell, cell = self._cell_at(self._press_pos), self._cell_at(pos)
            keys = self._list_keys_at(pos)
            if keys and press_cell is not None and cell is not None and press_cell[0] == cell[0]:
                self._send_nav(keys, "點選列表")          # move the PTT cursor to the row, then → opens it
                e.accept()
                return
        super().mouseReleaseEvent(e)

    def _list_keys_at(self, pos) -> bytes | None:
        """Keys that open the article / board list item under the pointer (PTT Star style click)."""
        if self.mouse.get("mouse.left_click") != "open" or self.notepad or self.locked or self.pasting:
            return None
        cell = self._cell_at(pos)
        return list_click_keys(self.s.screen, cell[0]) if cell is not None else None

    def leaveEvent(self, e):
        if self._row_hover:
            self._row_hover = False
            self.unsetCursor()
        if self._edge_hover:
            self._edge_hover = False
            self.update()
        if self._hover_link is not None:
            self._hover_link = None
            self.unsetCursor()
            self.linkHovered.emit("")
            self.update()
        if self._hover_image is not None:
            self._hover_image = None
            self.unsetCursor()
        super().leaveEvent(e)

    def _relayout(self) -> None:
        if self.fill:
            self._fit_fill(max(1, self.width()), max(1, self.height()))
        else:
            self.draw_font = self.font_
            self.cw, self.ch = cell_metrics(self.font_)
            self.sx, self.sy, self.ox, self.oy = 1.0, 1.0, 0.0, 0.0
            self._scroll_y = 0.0
            self._scrollbar.hide()
            self._adv.clear()
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            self.setFixedSize(self.base_size())
        self.updateGeometry()
        self.update()

    MAX_STRETCH = 1.25

    def _inline_total_height(self, cw: float) -> float:
        return sum(self._inline_bands(cw).values()) if self.inline_images.images else 0.0

    def _on_scroll_changed(self, value: int) -> None:
        self._scroll_y = float(value)
        self.update()

    def _update_scrollbar(self, view_h: float) -> None:
        """Show a vertical scrollbar for inline images instead of shrinking the terminal grid."""
        if not self.fill:
            self._scroll_y = 0.0
            self._scrollbar.hide()
            return
        content_h = self.ch * self.s.screen.rows + self._inline_total_height(self.cw)
        overflow = max(0, int(math.ceil(content_h - view_h)))
        if overflow <= 0:
            if self._scrollbar.value() != 0:
                self._scrollbar.blockSignals(True)
                self._scrollbar.setValue(0)
                self._scrollbar.blockSignals(False)
            self._scroll_y = 0.0
            self._scrollbar.hide()
            return
        self._scrollbar.blockSignals(True)
        self._scrollbar.setRange(0, overflow)
        self._scrollbar.setPageStep(max(1, int(view_h)))
        self._scrollbar.setSingleStep(max(1, int(self.ch)))
        value = min(self._scrollbar.value(), overflow)
        self._scrollbar.setValue(value)
        self._scrollbar.blockSignals(False)
        self._scroll_y = float(value)
        self._scrollbar.setGeometry(self.width() - self.SCROLLBAR_WIDTH, 0, self.SCROLLBAR_WIDTH, self.height())
        self._scrollbar.show()
        self._scrollbar.raise_()

    def _fit_fill(self, w: int, h: int) -> None:
        self._fit(w, h)
        if self.inline_images.images and self._content_height() > h + 0.5:
            self._fit(max(1, w - self.SCROLLBAR_WIDTH), h)
        self._update_scrollbar(h)

    def _content_height(self) -> float:
        return self.ch * self.s.screen.rows + self._inline_total_height(self.cw)

    def _fit(self, w: int, h: int) -> None:
        """Largest font whose cell fits W/cols x H/rows. The glyph aspect is kept (stretched at most MAX_STRETCH wide,
        and cells at most 1.25x taller than the font); any remaining space becomes an even black margin, so characters
        never end up spread far apart on wide windows. Inline images are inserted below the grid and scrolled, not
        allowed to shrink the grid."""
        cols, rows = self.s.screen.cols, self.s.screen.rows
        tw = max(1.0, w) / cols
        th = max(1.0, h) / rows
        best = 6
        lo, hi = 6, 96                                   # metrics grow with px: binary search, not 91 font builds
        while lo <= hi:
            px = (lo + hi) // 2
            cw, ch = cell_metrics(self._make_font(self.font_.family(), px))
            if cw <= tw and ch <= th:
                best = px
                lo = px + 1
            else:
                hi = px - 1
        self.draw_font = self._make_font(self.font_.family(), best)
        cwf, chf = cell_metrics(self.draw_font)
        if self.stretch:                                   # fill every pixel: distort the glyphs to the cell
            self.sx, self.sy = tw / cwf, th / chf
            self.cw, self.ch = tw, th
        else:
            self.sx = max(1.0, min(tw / cwf, self.MAX_STRETCH))
            self.sy = 1.0
            self.cw = cwf * self.sx
            self.ch = min(th, chf * 1.25)
        content_h = self.ch * rows + self._inline_total_height(self.cw)
        self.ox = max(0.0, (w - self.cw * cols) / 2)
        self.oy = max(0.0, (max(float(h), content_h) - content_h) / 2)
        self._adv.clear()

    def resizeEvent(self, e):
        if self.fill:
            self._fit_fill(max(1, self.width()), max(1, self.height()))
        super().resizeEvent(e)

    def base_size(self) -> QSize:
        cw, ch = cell_metrics(self.font_)
        bands = self._inline_bands(cw)
        return QSize(math.ceil(cw * self.s.screen.cols),
                     math.ceil(ch * self.s.screen.rows + sum(bands.values())))

    def sizeHint(self) -> QSize:
        return self.base_size()

    def cell_size(self) -> tuple[float, float]:
        return self.cw, self.ch

    # ----------------------------------------------------------------- input
    def _blocked(self) -> bool:
        if self.locked:
            self.notice.emit("自動輸入／登入進行中，鍵盤與捲動已暫停（可按「取消輸入」）。")
        return self.locked

    def keyPressEvent(self, e):
        mods = e.modifiers()
        if e.key() == Qt.Key.Key_C and (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)) == (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.copy_selection()
            e.accept()
            return
        if e.key() == Qt.Key.Key_V and (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)) == (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.paste_from_clipboard()
            e.accept()
            return
        if self.pasting:
            self.notice.emit("貼上進行中，鍵盤與捲動已暫停。")
            e.accept()
            return
        if self._blocked():
            e.accept()
            return
        data, why = key_to_bytes(e.key(), mods, e.text())
        if why:
            self.notice.emit(why)
        if data:
            if not self.s.send_user_bytes(data):
                self.notice.emit("尚未連線，按鍵未送出。")
            else:
                self.clear_selection()
            e.accept()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        """Touchpad / mouse wheel scrolls like the arrow keys (laptops have no PgUp/PgDn)."""
        if self.locked or self.pasting:
            e.accept()
            return
        if self.fill and self._scrollbar.isVisible():
            delta = e.angleDelta().y()
            self._scroll_wheel += delta
            steps = int(self._scroll_wheel / 60)
            if steps:
                self._scroll_wheel -= steps * 60
                self._scrollbar.setValue(self._scrollbar.value() - steps * max(1, int(self.ch * 3)))
            e.accept()
            return
        mode = self.mouse["mouse.wheel"]
        if e.buttons() & Qt.MouseButton.RightButton and self.mouse["mouse.right_wheel"] != "none":
            mode = self.mouse["mouse.right_wheel"]
            self._right_wheel_used = True                  # releasing the right button must not open the menu
        notch = 60 if mode == "arrows" else 120            # page / jump: one per full wheel notch
        self._wheel = getattr(self, "_wheel", 0) + e.angleDelta().y()
        steps = int(self._wheel / notch)
        if steps:
            self._wheel -= steps * notch
            self._send_nav(self._article_safe_wheel(mode, steps), "捲動")
        e.accept()

    def _article_safe_wheel(self, mode: str, steps: int) -> bytes:
        """While reading an article, never let the wheel leave it.

        pmore quits to the next article on KEY_DOWN at 100%; 'j' / 'k' scroll one line and never quit,
        and nothing is sent past the first / last line (pttbbs mbbsd/pmore.c key table).
        """
        data = mouse_map.wheel_bytes(mode, steps)
        rd = reading_state(self.s.screen)
        if rd is None or not data or mode == "home_end":
            return data
        if (steps < 0 and rd.at_end) or (steps > 0 and rd.at_top):
            now = time.monotonic()
            if now - self._edge_notice_at > 2:
                self._edge_notice_at = now
                self.notice.emit("已到文章結尾（不會跳到下一篇）。" if steps < 0 else "已在文章開頭（不會跳到上一篇）。")
            return b""
        if mode == "arrows":
            return (b"k" if steps > 0 else b"j") * min(abs(steps), 5)
        return data

    def inputMethodEvent(self, e):
        if self.pasting:                                   # IME commits must not interleave with paste chunks
            if e.commitString():
                self.notice.emit("貼上進行中，鍵盤與捲動已暫停。")
            e.accept()
            return
        if self._blocked():
            e.accept()
            return
        text = e.commitString()
        if text and not text.isprintable():
            self.notice.emit("輸入含有控制字元，已忽略。")
            text = ""
        if text:
            data, bad = encode_big5(text)
            if bad:
                self.notice.emit("輸入含有無法以 Big5 編碼的字元，已以「?」代替。")
            if not data:
                pass                                   # only invisible emoji glue: nothing to send
            elif not self.s.send_user_bytes(data):
                self.notice.emit("尚未連線，輸入未送出。")
            else:
                self.clear_selection()
        e.accept()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()                                      # cursor colour follows focus

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def inputMethodQuery(self, q):
        if q == Qt.InputMethodQuery.ImCursorRectangle:
            c = self.s.screen.cur
            return QRectF(self.ox + c.x * self.cw, self.oy - self._scroll_y + self._row_top(c.y),
                          self.cw, self.ch).toRect()
        return super().inputMethodQuery(q)

    # ----------------------------------------------------------------- paint
    def _advance(self, fm: QFontMetricsF, c: str) -> float:
        a = self._adv.get(c)
        if a is None:
            a = self._adv[c] = fm.horizontalAdvance(c)
        return a

    def _paint_inline_images(self, p: QPainter, ch: float, tops, placements, center) -> None:
        notepad = self.notepad
        fill = QColor(247, 247, 247) if notepad else QColor(28, 30, 34)
        border = QColor(180, 180, 180) if notepad else QColor(*self.colors.normal[7])
        border.setAlpha(150)
        text_color = QColor(80, 80, 80) if notepad else QColor(*self.colors.normal[7])
        for url, row, x, local_y, w, h in placements:
            if row >= len(tops):
                continue
            top = tops[row] + ch + local_y
            box = QRectF(x, top, w, h)
            p.setPen(QPen(border, 1))
            p.setBrush(fill)
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            pix = self.inline_images.pixmap(url)
            if pix is not None and not pix.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawPixmap(box, pix, QRectF(pix.rect()))
            else:
                p.setPen(text_color)
                p.setFont(self.draw_font)
                msg = "無法載入" if self.inline_images.failed(url) else "載入中…"
                p.drawText(box, center, msg)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def paintEvent(self, e):
        p = QPainter(self)
        dirty = None if self.inline_images.images else e.region()
        p.setFont(self.draw_font)
        scr, cw, ch = self.s.screen, self.cw, self.ch
        fm = QFontMetricsF(self.draw_font)
        notepad = self.notepad
        base_bg = (255, 255, 255) if notepad else self.colors.bg
        base_fg = (0, 0, 0)
        highlight = (232, 240, 254)                   # Notepad-like selection / reversed BBS bars
        p.fillRect(self.rect(), QColor(*base_bg))
        p.translate(self.ox, self.oy - self._scroll_y)
        sx = self.sx
        center = int(Qt.AlignmentFlag.AlignCenter)
        selection = self._selection_spans()
        merged = merged_push_rows(scr) if self.push_merge and not notepad else {}
        tops, _content_h, _bands, placements = self._row_layout(cw, ch)
        for y, row in enumerate(scr.grid):
            if dirty is not None and not dirty.intersects(self._row_rect(y)):
                continue
            top = tops[y] if y < len(tops) else y * ch
            spans = selection.get(y)
            picked = None
            if spans:
                picked = [False] * len(row)
                for start, end in spans:
                    for i in range(max(0, start), min(len(row) - 1, end) + 1):
                        picked[i] = True
            for x, (c, fg, bg, fl) in enumerate(row):
                if fl & WIDE2:
                    continue
                cells = 2 if x + 1 < len(row) and row[x + 1][3] & WIDE2 else 1
                left, w = x * cw, cells * cw
                selected = bool(picked is not None and (picked[x] or (cells == 2 and x + 1 < len(row) and picked[x + 1])))
                if notepad:
                    f = base_fg
                    b = highlight if (fl & REVERSE) or selected else base_bg
                else:
                    f = self.colors.bright[fg] if fl & BOLD else self.colors.normal[fg]
                    b = self.colors.bg_colors[bg]
                    if fl & REVERSE:
                        f, b = b, f
                    if selected:
                        f, b = b, f
                if selected or b != base_bg:
                    p.fillRect(QRectF(left, top, w + 0.6, ch + 0.6), QColor(*b))   # +0.6: no hairline gaps between cells
                if c.strip():
                    p.setPen(QColor(*f))
                    if draw_special(p, c, QRectF(left, top, w, ch), QColor(*f)):
                        continue
                    p.setPen(QColor(*f))
                    adv = self._advance(fm, c) * sx
                    k = sx if adv <= w * 1.04 else w / self._advance(fm, c)     # squeeze glyphs wider than their cell
                    p.save()
                    p.translate(left, top)
                    p.scale(k, self.sy)
                    p.drawText(QRectF(0, 0, w / k, ch / self.sy), center, c)
                    p.restore()
                    if fl & UNDERLINE:
                        p.drawLine(int(left), int(top + ch - 2), int(left + w), int(top + ch - 2))
        if merged:
            dim = QColor(*self.colors.normal[7])
            dim.setAlpha(110)
            for y, cells in merged.items():               # same id as the row above: hide the repeated "推 id:"
                top = tops[y] if y < len(tops) else y * ch
                p.fillRect(QRectF(0, top, cells * cw + 0.6, ch + 0.6), QColor(*base_bg))
                p.setPen(dim)
                p.drawText(QRectF(cw * 2, top, cw * 2, ch), center, "\u2514")   # └ continuation mark
        link_color = (0, 0, 0) if notepad else self.colors.cursor
        if self._links and self.links_enabled:
            p.setPen(QPen(QColor(*link_color), max(1.0, ch / 18)))
            for link in self._links:
                top = tops[link.row] if link.row < len(tops) else link.row * ch
                p.drawLine(int(link.start_col * cw), int(top + ch - 2),
                           int(link.end_col * cw), int(top + ch - 2))
        if self._hover_link is not None and self.links_enabled:
            link = self._hover_link
            p.setPen(QPen(QColor(*link_color), max(1.0, ch / 14)))
            top = tops[link.row] if link.row < len(tops) else link.row * ch
            p.drawLine(int(link.start_col * cw), int(top + ch - 2),
                       int(link.end_col * cw), int(top + ch - 2))
        if placements:
            self._paint_inline_images(p, ch, tops, placements, center)
        cur = scr.cur
        cursor = QColor(*link_color)
        if not self.hasFocus():
            cursor.setAlpha(140)
        rect = QRectF(cur.x * cw, tops[cur.y] if cur.y < len(tops) else cur.y * ch, cw - 1, ch - 1)
        style = getattr(self, "cursor_style", "outline")
        if style == "block":
            fill = QColor(cursor)
            fill.setAlpha(80 if self.hasFocus() else 45)
            p.fillRect(rect, fill)
            p.setPen(QPen(cursor, 1))
            p.drawRect(rect)
        elif style == "underline":
            p.setPen(QPen(cursor, max(2.0, ch / 10)))
            p.drawLine(int(rect.left()), int(rect.bottom()), int(rect.right()), int(rect.bottom()))
        elif style == "bar":
            p.setPen(QPen(cursor, max(2.0, cw / 8)))
            p.drawLine(int(rect.left() + 1), int(rect.top()), int(rect.left() + 1), int(rect.bottom()))
        else:
            p.setPen(QPen(cursor, 1))
            p.drawRect(rect)
        if self._edge_hover:
            p.resetTransform()
            box = QRectF(2, self.height() / 2 - 28, max(26.0, self.cw * 2.2), 56)
            back = QColor(0, 0, 0, 150)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor(255, 255, 255))
            p.drawText(box, center, "\u2190")               # ←
        p.end()
