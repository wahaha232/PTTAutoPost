"""Tests for the redesigned modern UI chrome (NavTabWidget, SectionCard, ToastOverlay, RemixIcon)."""
from __future__ import annotations

from src.net.client import State
from src.net.session import Login
from src.storage.db import Database
from src.ui import icons
from src.ui.main_window import MainWindow
from src.ui.widgets import NavTabWidget, SectionCard, ToastOverlay
from tools.spec_filters import keep_entry


def test_remixicon_helper_loads_valid_icons(qapp):
    assert icons.available()
    for name in (icons.NAV_TERMINAL, icons.NAV_SITES, icons.NAV_DRAFTS, icons.NAV_SETTINGS,
                 icons.CONNECT, icons.LOGIN, icons.THEME, icons.DISGUISE):
        ic = icons.icon(name, color="#58a6ff")
        assert not ic.isNull(), f"icon failed to load: {name}"
    assert icons.icon("").isNull()


def test_nav_tab_widget_keeps_qtabwidget_compatibility_and_syncs_rail(qapp, tmp_path):
    db = Database(tmp_path / "ui.db")
    win = MainWindow(db)
    try:
        assert isinstance(win.tabs, NavTabWidget)
        assert win.tabs.count() == 4
        assert [win.tabs.tabText(i) for i in range(4)] == ["終端機與文章", "站台", "草稿", "設定"]

        win.tabs.setCurrentIndex(2)
        assert win.tabs.currentIndex() == 2
        assert win.tabs._nav_buttons[2][0].isChecked()

        # Clicking the settings rail button switches to tab 3
        win.tabs._nav_buttons[3][0].click()
        assert win.tabs.currentIndex() == 3
    finally:
        win.close()
        db.close()


def test_status_badges_and_quick_theme_toggle(qapp, tmp_path):
    db = Database(tmp_path / "ui2.db")
    win = MainWindow(db)
    try:
        win._on_conn_state(State.CONNECTED)
        assert win.lbl_conn.property("badge") == "ok"
        win._on_conn_state(State.DISCONNECTED)
        assert win.lbl_conn.property("badge") == "muted"

        win._on_login_state(Login.LOGGED_IN)
        assert win.lbl_login.property("badge") == "ok"

        before_dark = win._theme_data.is_dark
        win._toggle_quick_theme()
        assert win._theme_data.is_dark is (not before_dark)
    finally:
        win.close()
        db.close()


def test_toast_overlay_shows_without_stealing_focus_and_hides_in_disguise(qapp, tmp_path):
    db = Database(tmp_path / "ui3.db")
    win = MainWindow(db)
    try:
        assert isinstance(win.toast, ToastOverlay)
        win.show()
        qapp.processEvents()
        win._notice("測試浮動通知", level="success")
        assert win.toast.isVisible()
        assert win.toast.property("level") == "success"
        assert "測試浮動通知" in win.statusBar().currentMessage()

        # Disguise mode must hide any visible toast immediately
        win.set_disguise(True, save=False)
        assert not win.toast.isVisible()
    finally:
        win.close()
        db.close()


def test_section_card_and_qtawesome_font_filter(qapp):
    card = SectionCard("標題", "副標題說明", icons.NAV_SETTINGS)
    card.refresh_icon("#58a6ff")
    assert card.objectName() == "sectionCard"

    assert keep_entry(("qtawesome/fonts/remixicon-2.5.0.ttf", "", "DATA"))
    assert keep_entry(("qtawesome/fonts/remixicon-charmap-2.5.0.json", "", "DATA"))
    assert not keep_entry(("qtawesome/fonts/phosphor-1.3.0.ttf", "", "DATA"))
    assert not keep_entry(("qtawesome/fonts/materialdesignicons6-webfont-6.9.96.ttf", "", "DATA"))
