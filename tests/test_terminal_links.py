from PySide6.QtCore import QEvent, QPointF, QSize, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from src.net.session import PttSession
from src.ui.terminal_widget import TerminalWidget


def make_term(text: str = "中文 https://example.com/a") -> TerminalWidget:
    term = TerminalWidget(PttSession())
    term.resize(720, 480)
    term.s.screen.feed(text.encode("cp950"))
    term._refresh_links()
    term.show()
    QApplication.processEvents()
    return term


def point_for(term: TerminalWidget, col: int, row: int) -> QPointF:
    return QPointF(term.ox + (col + 0.5) * term.cw, term.oy + (row + 0.5) * term.ch)


def mouse_event(kind, pos, button=Qt.MouseButton.NoButton, buttons=Qt.MouseButton.NoButton):
    return QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)


def test_hover_underlines_link_and_changes_cursor(qapp):
    term = make_term()
    link = term.links()[0]
    term.mouseMoveEvent(mouse_event(QEvent.Type.MouseMove, point_for(term, link.start_col + 1, link.row)))
    assert term._hover_link == link
    assert term.cursor().shape() == Qt.CursorShape.PointingHandCursor
    term.leaveEvent(QEvent(QEvent.Type.Leave))
    assert term._hover_link is None
    assert term.cursor().shape() != Qt.CursorShape.PointingHandCursor


def test_detected_links_are_underlined_without_hover(qapp):
    term = make_term()
    assert term.links()
    with_link = term.grab().toImage()
    term._links = []
    term._hover_link = None
    term.update()
    without_link = term.grab().toImage()
    assert with_link != without_link


def test_click_opens_once_and_does_not_send_terminal_bytes(qapp, monkeypatch):
    term = make_term()
    link = term.links()[0]
    sent = []
    monkeypatch.setattr(term.s, "send_user_bytes", lambda data: sent.append(data) or True)
    activated = []
    term.linkActivated.connect(activated.append)
    pos = point_for(term, link.start_col + 1, link.row)
    term.mousePressEvent(mouse_event(QEvent.Type.MouseButtonPress, pos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
    term.mouseReleaseEvent(mouse_event(QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.LeftButton))
    assert activated == [link.url]
    assert sent == []


def test_drag_does_not_open_link(qapp):
    term = make_term()
    link = term.links()[0]
    activated = []
    term.linkActivated.connect(activated.append)
    start = point_for(term, link.start_col + 1, link.row)
    end = QPointF(start.x() + QApplication.startDragDistance() + 20, start.y())
    term.mousePressEvent(mouse_event(QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
    term.mouseMoveEvent(mouse_event(QEvent.Type.MouseMove, end, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton))
    term.mouseReleaseEvent(mouse_event(QEvent.Type.MouseButtonRelease, end, Qt.MouseButton.LeftButton))
    assert activated == []


def test_click_on_plain_text_does_not_open(qapp):
    term = make_term()
    activated = []
    term.linkActivated.connect(activated.append)
    pos = point_for(term, 0, 0)
    term.mousePressEvent(mouse_event(QEvent.Type.MouseButtonPress, pos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
    term.mouseReleaseEvent(mouse_event(QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.LeftButton))
    assert activated == []

def test_inline_image_is_drawn_under_its_link_and_click_opens_it(qapp, monkeypatch):
    term = make_term("top\r\nhttps://i.imgur.com/a.jpg\r\nbottom")
    link = next(link for link in term.links() if link.url.endswith("a.jpg"))
    monkeypatch.setattr(term.inline_images._pool, "start", lambda task: None)
    term.set_inline_images([(link.url, link.row, link.start_col, link.end_col)], QSize(96, 72))
    rects = term._inline_image_rects()
    assert len(rects) == 1 and rects[0][0] == link.url
    rect = rects[0][1]
    assert rect.top() >= term.oy + (link.row + 1) * term.ch
    assert term.inline_image_at(rect.center()) == link.url
    assert term._cell_at(rect.center()) is None        # the image band is not selectable text
    activated = []
    term.inlineImageActivated.connect(activated.append)
    pos = rect.center()
    term.mousePressEvent(mouse_event(QEvent.Type.MouseButtonPress, pos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
    term.mouseReleaseEvent(mouse_event(QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.LeftButton))
    assert activated == [link.url]

def test_fill_mode_inline_images_scroll_without_compressing_the_grid(qapp, monkeypatch):
    term = TerminalWidget(PttSession(), fill=True)
    term.resize(900, 400)
    term.s.screen.feed(b"top\r\nhttps://i.imgur.com/a.jpg\r\nbottom")
    term._refresh_links()
    term.show()
    QApplication.processEvents()
    link = next(link for link in term.links() if link.url.endswith("a.jpg"))
    px_before, ch_before = term.draw_font.pixelSize(), term.ch
    monkeypatch.setattr(term.inline_images._pool, "start", lambda task: None)
    term.set_inline_images([(link.url, link.row, link.start_col, link.end_col)], QSize(96, 72))
    assert term.draw_font.pixelSize() == px_before and abs(term.ch - ch_before) < 1e-6
    assert term._scrollbar.isVisible() and term._scrollbar.maximum() > 0
    rect = term._inline_image_rects()[0][1]
    assert abs(rect.width() - term.cw * term.s.screen.cols) < 1e-6     # width follows the grid width
    assert rect.top() >= term.oy + (link.row + 1) * term.ch - 1e-6
    term._scrollbar.setValue(term._scrollbar.maximum())
    assert term._scroll_y == term._scrollbar.maximum() > 0
    term.clear_inline_images()
    assert not term._scrollbar.isVisible() and term._scroll_y == 0
