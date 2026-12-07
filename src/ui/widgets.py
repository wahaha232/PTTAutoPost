"""Modern reusable Qt widgets for PTT AutoPost's redesigned UI.

- NavTabWidget: Left navigation rail paired with an internal QTabWidget (hidden tabBar),
  keeping 100% API compatibility with QTabWidget callers and existing tests.
- SectionCard: Clean card container with optional RemixIcon header & subtitle for
  settings and workspace panels.
- ToastOverlay: Non-intrusive floating notification toast anchored to the bottom-right
  corner of the main window without stealing focus from the terminal.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTabBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.ui import icons, theme
from src.version import APP_NAME, __version__


class NavTabWidget(QWidget):
    """Left navigation rail + stacked tab pages, API-compatible with QTabWidget."""

    currentChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Left navigation rail ----
        self.nav_rail = QFrame(self)
        self.nav_rail.setObjectName("navRail")
        self.nav_rail.setFixedWidth(156)
        rail_lay = QVBoxLayout(self.nav_rail)
        rail_lay.setContentsMargins(10, 14, 10, 12)
        rail_lay.setSpacing(4)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 0, 4, 6)
        brand_row.setSpacing(8)
        self._brand_icon_lbl = QLabel(self.nav_rail)
        self._brand_icon_lbl.setFixedSize(22, 22)
        self._brand_title = QLabel(APP_NAME, self.nav_rail)
        self._brand_title.setObjectName("navBrand")
        brand_row.addWidget(self._brand_icon_lbl)
        brand_row.addWidget(self._brand_title, 1)
        rail_lay.addLayout(brand_row)

        self._version_pill = QLabel(f"v{__version__}", self.nav_rail)
        self._version_pill.setObjectName("navVersion")
        self._version_pill.setAlignment(Qt.AlignmentFlag.AlignLeft)
        rail_lay.addWidget(self._version_pill)
        rail_lay.addSpacing(10)

        # Navigation buttons container
        self._nav_btn_layout = QVBoxLayout()
        self._nav_btn_layout.setContentsMargins(0, 0, 0, 0)
        self._nav_btn_layout.setSpacing(4)
        rail_lay.addLayout(self._nav_btn_layout)
        rail_lay.addStretch(1)

        # Bottom quick-actions area
        sep = QFrame(self.nav_rail)
        sep.setObjectName("navSeparator")
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFixedHeight(1)
        rail_lay.addWidget(sep)
        rail_lay.addSpacing(6)

        self._footer_layout = QVBoxLayout()
        self._footer_layout.setContentsMargins(0, 0, 0, 0)
        self._footer_layout.setSpacing(4)
        rail_lay.addLayout(self._footer_layout)

        self._btn_group = QButtonGroup(self)
        self._btn_group.setExclusive(True)
        self._nav_buttons: list[tuple[QPushButton, str]] = []
        self._footer_buttons: list[tuple[QPushButton, str]] = []

        # ---- Right content area (real QTabWidget with hidden tabBar) ----
        self._tabs = QTabWidget(self)
        self._tabs.setObjectName("navContentTabs")
        self._tabs.setDocumentMode(True)
        self._tabs.tabBar().setVisible(False)
        self._tabs.currentChanged.connect(self._on_tab_changed)

        root.addWidget(self.nav_rail)
        root.addWidget(self._tabs, 1)

    def set_brand_icon(self, app_icon: QIcon) -> None:
        if not app_icon.isNull():
            self._brand_icon_lbl.setPixmap(app_icon.pixmap(22, 22))

    def addTab(self, widget: QWidget, label: str, icon_name: str = "") -> int:
        idx = self._tabs.addTab(widget, label)
        btn = QPushButton(label, self.nav_rail)
        btn.setObjectName("navItem")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(16, 16))
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._btn_group.addButton(btn, idx)
        self._nav_btn_layout.addWidget(btn)
        self._nav_buttons.append((btn, icon_name))
        btn.clicked.connect(lambda _checked=False, i=idx: self.setCurrentIndex(i))
        if idx == 0:
            btn.setChecked(True)
        return idx

    def add_footer_action(self, label: str, icon_name: str, callback, tooltip: str = "") -> QPushButton:
        btn = QPushButton(label, self.nav_rail)
        btn.setObjectName("navAction")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(15, 15))
        if tooltip:
            btn.setToolTip(tooltip)
        btn.clicked.connect(callback)
        self._footer_layout.addWidget(btn)
        self._footer_buttons.append((btn, icon_name))
        return btn

    def refresh_theme(self, t: theme.Theme) -> None:
        for idx, (btn, icon_name) in enumerate(self._nav_buttons):
            if not icon_name:
                continue
            active = idx == self._tabs.currentIndex()
            color = t.info if active else t.muted
            btn.setIcon(icons.icon(icon_name, color=color, color_active=t.info))
        for btn, icon_name in self._footer_buttons:
            if icon_name:
                btn.setIcon(icons.icon(icon_name, color=t.muted, color_active=t.text))

    def _on_tab_changed(self, idx: int) -> None:
        btn = self._btn_group.button(idx)
        if btn is not None:
            btn.setChecked(True)
        self.currentChanged.emit(idx)

    # ---- QTabWidget compatibility facade ----
    def count(self) -> int:
        return self._tabs.count()

    def tabText(self, index: int) -> str:
        return self._tabs.tabText(index)

    def currentIndex(self) -> int:
        return self._tabs.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        self._tabs.setCurrentIndex(index)

    def widget(self, index: int) -> QWidget | None:
        return self._tabs.widget(index)

    def currentWidget(self) -> QWidget | None:
        return self._tabs.currentWidget()

    def tabBar(self) -> QTabBar:
        return self._tabs.tabBar()


class SectionCard(QFrame):
    """Modern card container with an optional icon title bar and subtitle."""

    def __init__(self, title: str = "", subtitle: str = "", icon_name: str = "",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionCard")
        self._icon_name = icon_name
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(14, 12, 14, 12)
        self._outer.setSpacing(8)

        self._icon_lbl: QLabel | None = None
        if title or subtitle:
            hdr = QHBoxLayout()
            hdr.setContentsMargins(0, 0, 0, 2)
            hdr.setSpacing(8)
            if icon_name:
                self._icon_lbl = QLabel(self)
                self._icon_lbl.setObjectName("cardIcon")
                self._icon_lbl.setFixedSize(18, 18)
                hdr.addWidget(self._icon_lbl)
            title_col = QVBoxLayout()
            title_col.setContentsMargins(0, 0, 0, 0)
            title_col.setSpacing(1)
            if title:
                lbl_t = QLabel(title, self)
                lbl_t.setObjectName("cardTitle")
                title_col.addWidget(lbl_t)
            if subtitle:
                lbl_s = QLabel(subtitle, self)
                lbl_s.setObjectName("cardSubtitle")
                lbl_s.setWordWrap(True)
                title_col.addWidget(lbl_s)
            hdr.addLayout(title_col, 1)
            self._outer.addLayout(hdr)

        self.body_layout = QVBoxLayout()
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(6)
        self._outer.addLayout(self.body_layout)

    def refresh_icon(self, color: str) -> None:
        if self._icon_lbl is not None and self._icon_name:
            ic = icons.icon(self._icon_name, color=color)
            if not ic.isNull():
                self._icon_lbl.setPixmap(ic.pixmap(16, 16))


class ToastOverlay(QFrame):
    """Floating bottom-right notification toast that never steals focus."""

    _LEVEL_ICONS = {
        "info": icons.INFO,
        "success": icons.SUCCESS,
        "warning": icons.WARNING,
        "error": icons.ERROR,
    }

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toastOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setProperty("level", "info")
        self.setMaximumWidth(460)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(8)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(16, 16)
        self._msg_lbl = QLabel(self)
        self._msg_lbl.setObjectName("toastMessage")
        self._msg_lbl.setWordWrap(True)
        lay.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self._msg_lbl, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

        self._level = "info"
        self._theme: theme.Theme | None = None
        parent.installEventFilter(self)
        self.hide()

    def set_theme(self, t: theme.Theme) -> None:
        self._theme = t
        self._update_icon()

    def show_message(self, msg: str, level: str = "info", duration_ms: int = 4200) -> None:
        text = (msg or "").strip()
        if not text:
            return
        self._level = level if level in self._LEVEL_ICONS else "info"
        self.setProperty("level", self._level)
        self.style().unpolish(self)
        self.style().polish(self)
        self._msg_lbl.setText(text)
        self._update_icon()
        self.adjustSize()
        self._reposition()
        self.raise_()
        self.show()
        self._timer.start(max(1200, duration_ms))

    def _update_icon(self) -> None:
        if self._theme is None:
            return
        color_map = {
            "info": self._theme.info,
            "success": self._theme.success,
            "warning": self._theme.warning,
            "error": self._theme.error,
        }
        ic = icons.icon(self._LEVEL_ICONS.get(self._level, icons.INFO), color=color_map.get(self._level, self._theme.info))
        if not ic.isNull():
            self._icon_lbl.setPixmap(ic.pixmap(16, 16))

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin_r = 18
        margin_b = 34  # clear of QStatusBar
        w = min(self.sizeHint().width(), self.maximumWidth(), max(220, parent.width() - 36))
        self.setFixedWidth(w)
        self.adjustSize()
        x = max(12, parent.width() - self.width() - margin_r)
        y = max(12, parent.height() - self.height() - margin_b)
        self.move(x, y)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._reposition()
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._timer.stop()
        self.hide()
        event.accept()
