"""Disguise (Notepad) mode: fake menus, live notepad terminal, offline article page.

Mixed into MainWindow; methods use the window's widgets and state through self.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QPlainTextEdit, QStyle

from ..net.client import DEFAULT_URL, State
from ..terminal import selection as termsel
from ..version import APP_NAME, __version__
from . import theme
from .disguise import DISGUISE_TITLE
from .icon import app_icon

DISGUISE_MENU_QSS = """
QMenuBar { background: #f0f0f0; color: #000000; }
QMenuBar::item { background: transparent; color: #000000; }
QMenuBar::item:selected { background: #cce8ff; color: #000000; }
QMenu { background: #ffffff; color: #000000; border: 1px solid #b0b0b0; }
QMenu::item:selected { background: #cce8ff; color: #000000; }
"""


class DisguiseMixin:
    # ================================================================== disguise mode
    def _disguise_toggled(self, on: bool) -> None:
        self.set_disguise(bool(on))

    def _sync_disguise_action(self, on: bool) -> None:
        action = getattr(self, "act_disguise", None)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(on)
            action.blockSignals(False)
        checkbox = getattr(self, "chk_disguise", None)
        if checkbox is not None:
            checkbox.blockSignals(True)
            checkbox.setChecked(on)
            checkbox.blockSignals(False)

    def set_disguise(self, on: bool, save: bool = True) -> None:
        """Switch between the normal window and the interactive Notepad-style cover."""
        on = bool(on)
        if on == getattr(self, "_disguise", False):
            self._sync_disguise_action(on)
            return
        self._disguise = on
        if save:
            self.db.set_setting("ui.disguise", "1" if on else "0")
        self._sync_disguise_action(on)
        self._sync_disguise_open()
        if on:
            if hasattr(self, "toast"):
                self.toast.hide()
            self._close_image_viewer()
            self._hide_hover_preview()
            self._clear_terminal_images()                # disguise mode must not keep downloading images
            self.term.set_notepad(True)                  # black text on white; keep the BBS keyboard live
            self.term.set_links_enabled(False)           # links remain text, but hover/click do nothing
            self._refresh_disguise_text()
            self._show_disguise_page()
            self.setWindowTitle(DISGUISE_TITLE)
            self.setWindowIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
            theme.apply_window_chrome(self, False)
            self._status_was_visible = not self.statusBar().isHidden()
            self.statusBar().hide()
            self._show_disguise_menus()
            for action in (getattr(self, "act_toggle_article", None), getattr(self, "act_fullscreen", None),
                           getattr(self, "act_focus_terminal", None)):
                if action is not None:
                    action.setEnabled(False)
            self._focus_disguise_page()
        else:
            self._restore_terminal_to_panel()
            self.term.set_notepad(False)
            self.term.set_links_enabled(True)
            self._central_stack.setCurrentWidget(self.tabs)
            self.setWindowTitle(getattr(self, "_normal_window_title", f"{APP_NAME} {__version__}"))
            self.setWindowIcon(app_icon())
            t = getattr(self, "_theme_data", None)
            if t is not None:
                theme.apply_window_chrome(self, t.is_dark)
            if getattr(self, "_status_was_visible", True):
                self.statusBar().show()
            self._hide_disguise_menus()
            for action in (getattr(self, "act_toggle_article", None), getattr(self, "act_fullscreen", None),
                           getattr(self, "act_focus_terminal", None)):
                if action is not None:
                    action.setEnabled(True)
            self.term._relayout()
            self.term.setFocus(Qt.FocusReason.ShortcutFocusReason)
        if self._tray is not None:
            if on:
                self._tray.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
                self._tray.setToolTip(DISGUISE_TITLE)
            else:
                self._update_tray(self.session.client.state is State.CONNECTED)

    def _article_disguise_text(self) -> str:
        """The article as a plain text document: title, body, then personal notes."""
        if not hasattr(self, "body"):
            return ""
        parts = []
        title = self.w["post_title"].text().strip() if hasattr(self, "w") else ""
        if title:
            parts.append(title)
        body = self.body.toPlainText().rstrip()
        if body:
            parts.append(body)
        notes = self.notes.toPlainText().rstrip() if hasattr(self, "notes") else ""
        if notes:
            parts.append(notes)
        return "\n\n".join(parts)

    def _show_live_disguise(self) -> None:
        """Show the real BBS screen as black-on-white text so browsing/posting keys still work."""
        if self.term.parent() is not self.disguise_terminal:
            self.term_holder.removeWidget(self.term)
            self.disguise_terminal_layout.addWidget(self.term)
        self._central_stack.setCurrentWidget(self.disguise_terminal)
        self._align_terminal()
        self.term._relayout()
        if getattr(self, "_wrap_action", None) is not None:
            self._wrap_action.setEnabled(False)
        self.term.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _show_article_disguise(self, text: str) -> None:
        """Read-only plain text page used offline when an article is loaded but PTT is not connected."""
        self._restore_terminal_to_panel()
        self.disguise_view.set_text(text)
        self._central_stack.setCurrentWidget(self.disguise_view)
        if getattr(self, "_wrap_action", None) is not None:
            self._wrap_action.setEnabled(True)
        self.disguise_view.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _show_disguise_page(self) -> None:
        if self.session.client.state is State.CONNECTED:
            self._show_live_disguise()
            return
        article = self._article_disguise_text()
        if article:
            self._show_article_disguise(article)
        elif termsel.screen_text(self.term.s.screen.grid).strip():
            self._show_live_disguise()
        else:
            self._show_article_disguise("（目前沒有可顯示的文字）")

    def _restore_terminal_to_panel(self) -> None:
        if self.term.parent() is not self.disguise_terminal:
            return
        self.disguise_terminal_layout.removeWidget(self.term)
        self.term_holder.addWidget(self.term, 0, 0)
        self._align_terminal()
        self.term._relayout()

    def _focus_disguise_page(self) -> None:
        current = self._central_stack.currentWidget()
        if current is self.disguise_terminal:
            self.term.setFocus(Qt.FocusReason.ShortcutFocusReason)
        elif current is self.disguise_view:
            self.disguise_view.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _refresh_disguise_text(self) -> None:
        """Keep the offline article page ready; switch to the live screen once PTT is connected."""
        if not getattr(self, "_disguise", False) or not hasattr(self, "disguise_view"):
            return
        article = self._article_disguise_text()
        self.disguise_view.set_text(article or "（目前沒有可顯示的文字）")
        if self._central_stack.currentWidget() is self.disguise_view:
            if self.session.client.state is State.CONNECTED:
                self._show_live_disguise()
            elif not article and termsel.screen_text(self.term.s.screen.grid).strip():
                self._show_live_disguise()

    def _show_disguise_menus(self) -> None:
        for action in self._normal_menu_actions:
            action.setVisible(False)
        self.menuBar().setStyleSheet(DISGUISE_MENU_QSS)
        file_menu = self.menuBar().addMenu("檔案(F)")
        file_menu.addAction(self.act_disguise_open)
        file_menu.addSeparator()
        exit_action = file_menu.addAction("結束(X)")
        exit_action.triggered.connect(lambda: self.set_disguise(False))
        edit_menu = self.menuBar().addMenu("編輯(E)")
        copy_action = edit_menu.addAction("複製(C)")
        copy_action.triggered.connect(self._disguise_copy)
        select_action = edit_menu.addAction("全選(A)")
        select_action.triggered.connect(self._disguise_select_all)
        format_menu = self.menuBar().addMenu("格式(O)")
        wrap_action = format_menu.addAction("自動換行(W)")
        wrap_action.setCheckable(True)
        wrap_action.setChecked(self.disguise_view.editor.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth)
        wrap_action.setEnabled(self._central_stack.currentWidget() is self.disguise_view)
        wrap_action.toggled.connect(self.disguise_view.set_word_wrap)
        self._wrap_action = wrap_action
        help_menu = self.menuBar().addMenu("說明(H)")
        about_action = help_menu.addAction("關於記事本(A)")
        about_action.triggered.connect(self._show_notepad_about)
        self._fake_menus = [file_menu, edit_menu, format_menu, help_menu]

    def _sync_disguise_open(self, state: State | None = None) -> None:
        action = getattr(self, "act_disguise_open", None)
        if action is not None:
            state = self.session.client.state if state is None else state
            action.setEnabled(getattr(self, "_disguise", False) and state is State.DISCONNECTED)

    def _disguise_connect(self) -> None:
        """File > Open in disguise mode: connect to the endpoint chosen in the normal window."""
        if not getattr(self, "_disguise", False) or self.session.client.state is not State.DISCONNECTED:
            return
        if self._connect_bbs(self.url_box.currentText().strip() or DEFAULT_URL):
            self._show_live_disguise()                  # type the account / password straight into PTT

    def _disguise_copy(self) -> None:
        if self._central_stack.currentWidget() is self.disguise_terminal:
            self.term.copy_selection()
        else:
            self.disguise_view.editor.copy()

    def _disguise_select_all(self) -> None:
        if self._central_stack.currentWidget() is self.disguise_terminal:
            self.term.select_all()
        else:
            self.disguise_view.editor.selectAll()

    def _hide_disguise_menus(self) -> None:
        bar = self.menuBar()
        for menu in self._fake_menus:
            bar.removeAction(menu.menuAction())
            menu.deleteLater()
        self._fake_menus = []
        self._wrap_action = None
        bar.setStyleSheet("")
        for action in self._normal_menu_actions:
            action.setVisible(True)

    def _show_notepad_about(self) -> None:
        QMessageBox.about(self, "記事本", "Microsoft Windows\n記事本\n\n此文字檔為唯讀。")
