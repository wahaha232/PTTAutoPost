"""Window geometry persistence and the system tray icon.

Mixed into MainWindow; methods use the window's widgets and state through self.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..version import APP_NAME, __version__
from .icon import tray_icon


class TrayMixin:
    # ================================================================== window geometry / tray
    def _init_geometry(self) -> None:
        """Adapt to the device: restore the last geometry when it still fits, otherwise size to the screen;
        never leave the window smaller than its content or larger than the available screen."""
        raw = self.db.get_setting("window.geometry", "")
        restored = bool(raw and self.restoreGeometry(QByteArray.fromBase64(raw.encode("ascii"))))
        scr = QGuiApplication.primaryScreen()
        if restored:
            scr = QGuiApplication.screenAt(self.frameGeometry().center()) or scr
        area = scr.availableGeometry() if scr else None
        hint = self.minimumSizeHint()
        w = self.width() if restored else 1280
        h = self.height() if restored else 860
        w, h = max(w, hint.width()), max(h, hint.height())
        if area is not None:
            w, h = min(w, int(area.width() * 0.98)), min(h, int(area.height() * 0.98))
        self.resize(max(w, self.minimumWidth()), max(h, self.minimumHeight()))
        if area is not None:
            if restored:
                x = min(max(self.x(), area.left()), area.right() - self.width() + 1)
                y = min(max(self.y(), area.top()), area.bottom() - self.height() + 1)
            else:
                x, y = area.center().x() - self.width() // 2, area.center().y() - self.height() // 2
            self.move(x, y)

    def _save_geometry(self) -> None:
        self.db.set_setting("window.geometry", bytes(self.saveGeometry().toBase64()).decode("ascii"))
        self._save_article_panel_state()

    def _build_tray(self) -> None:
        self._tray_ok = QSystemTrayIcon.isSystemTrayAvailable()
        if not self._tray_ok:
            return
        t = QSystemTrayIcon(tray_icon(False), self)
        menu = QMenu(self)
        act_show = QAction("顯示主視窗", menu)
        act_show.triggered.connect(self.restore_from_tray)
        act_login = QAction("開啟 PTT 登入小幫手", menu)
        act_login.triggered.connect(self.launch_pttlogin)
        act_quit = QAction("離開", menu)
        act_quit.triggered.connect(self.quit_app)
        menu.addAction(act_show)
        menu.addAction(act_login)
        menu.addSeparator()
        menu.addAction(act_quit)
        t.setContextMenu(menu)
        t.activated.connect(lambda r: self.restore_from_tray() if r in (QSystemTrayIcon.ActivationReason.Trigger,
                                                                        QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self._tray, self._tray_menu = t, menu
        self._update_tray(False)
        self._tray_settings_changed()

    def _tray_settings_changed(self) -> None:
        self.db.set_setting("tray.minimize", "1" if self.chk_tray_min.isChecked() else "0")
        self.db.set_setting("tray.close", "1" if self.chk_tray_close.isChecked() else "0")
        usable = self._tray is not None
        for c in (self.chk_tray_min, self.chk_tray_close):
            c.setEnabled(usable)
        self.lbl_tray_note.setText("" if usable else "這個環境沒有系統匣，無法使用此功能。")
        if usable:
            self._tray.setVisible(self.chk_tray_min.isChecked() or self.chk_tray_close.isChecked() or not self.isVisible())

    def _update_tray(self, connected: bool) -> None:
        if self._tray is not None:
            self._tray.setIcon(tray_icon(connected))
            self._tray.setToolTip(f"{APP_NAME} {__version__}\n{'已連線' if connected else '未連線'}")

    def _to_tray(self) -> None:
        if self._tray is None:
            return
        self._close_image_viewer()
        self._save_geometry()
        self._tray.setVisible(True)
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self._tray.showMessage(APP_NAME, "程式仍在執行，點系統匣圖示可還原；按右鍵可選「離開」。",
                                   QSystemTrayIcon.MessageIcon.Information, 4000)

    def restore_from_tray(self) -> None:
        self._was_minimized = False
        self.showMaximized()                              # enlarging from the tray fills the screen
        self.raise_()
        self.activateWindow()
        self._tray_settings_changed()

    def quit_app(self) -> None:
        self._quitting = True
        self.close()
