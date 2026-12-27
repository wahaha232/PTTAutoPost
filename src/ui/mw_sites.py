"""BBS site bookmarks tab: list, form, validation, TCP check and connect.

Mixed into MainWindow; methods use the window's widgets and state through self.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QSpinBox, QWidget)

from .. import sites
from ..net.client import State
from . import icons
from .tasks import SiteCheckTask
from .widgets import SectionCard, note_label


class SitesMixin:
    # ================================================================== site bookmarks tab
    def _build_sites_tab(self) -> QWidget:
        w = QWidget()
        outer = QHBoxLayout(w)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)

        self._sites_list_card = SectionCard(
            "站台書籤",
            "雙擊清單即可連線；預設清單為 2026-10-23 唯讀連線實測結果。",
            icons.NAV_SITES,
            w,
        )
        self.site_list = QListWidget()
        self.site_list.setAlternatingRowColors(True)
        self.site_list.currentRowChanged.connect(self._site_selected)
        self.site_list.itemDoubleClicked.connect(lambda _i: self.connect_site())
        self._sites_list_card.body_layout.addWidget(self.site_list, 1)
        self.lbl_site_status = note_label("")
        self._sites_list_card.body_layout.addWidget(self.lbl_site_status)
        self._sites_list_card.body_layout.addWidget(note_label(
            "WSS、Telnet 與 SSH 都可使用內建終端機連線。PTT／PTT2 的 WSS 若失敗會自動改用 SSH（反之亦然）。"
            "Telnet 為明文傳輸，請避免在公用網路輸入重要密碼。測試連線僅檢查 TCP 可達性，不送出帳密。"))
        outer.addWidget(self._sites_list_card, 1)

        self._sites_form_card = SectionCard(
            "站台資料",
            "編輯、測試或連線選定的 BBS 站台。",
            icons.NETWORK,
            w,
        )
        form = QFormLayout()
        form.setSpacing(8)
        self.site_name = QLineEdit()
        self.site_protocol = QComboBox()
        for key in sites.PROTOCOLS:
            self.site_protocol.addItem(sites.PROTOCOL_LABELS[key], key)
        self.site_host = QLineEdit()
        self.site_host.setPlaceholderText("例如 ws.ptt.cc 或 bbs.example.edu.tw")
        self.site_user = QLineEdit()
        self.site_user.setPlaceholderText("SSH 帳號（預設 bbs）")
        self.site_port = QSpinBox()
        self.site_port.setRange(1, 65535)
        self.site_port.setValue(443)
        self.site_path = QLineEdit()
        self.site_path.setPlaceholderText("WSS 路徑，例如 /bbs")
        self.site_note = QLineEdit()
        self.site_note.setPlaceholderText("備註（選填）")
        form.addRow("名稱", self.site_name)
        form.addRow("協定", self.site_protocol)
        form.addRow("主機", self.site_host)
        form.addRow("SSH 帳號", self.site_user)
        form.addRow("連接埠", self.site_port)
        form.addRow("路徑", self.site_path)
        form.addRow("備註", self.site_note)
        browse = QHBoxLayout()
        browse.setSpacing(6)
        self.btn_site_connect = QPushButton("連線此站台")
        self.btn_site_connect.setProperty("variant", "primary")
        self.btn_site_test = QPushButton("測試連線")
        self.btn_site_copy = QPushButton("複製位址")
        for b in (self.btn_site_connect, self.btn_site_test, self.btn_site_copy):
            browse.addWidget(b)
        form.addRow(browse)
        manage = QHBoxLayout()
        manage.setSpacing(6)
        self.btn_site_add = QPushButton("新增書籤")
        self.btn_site_save = QPushButton("儲存變更")
        self.btn_site_delete = QPushButton("刪除")
        self.btn_site_delete.setProperty("variant", "danger")
        for b in (self.btn_site_add, self.btn_site_save, self.btn_site_delete):
            manage.addWidget(b)
        form.addRow(manage)
        self.lbl_site_test = note_label("")
        form.addRow(self.lbl_site_test)
        self._sites_form_card.body_layout.addLayout(form)
        self._sites_form_card.body_layout.addStretch(1)
        outer.addWidget(self._sites_form_card, 1)

        self.btn_site_connect.clicked.connect(self.connect_site)
        self.btn_site_test.clicked.connect(self.test_site)
        self.btn_site_copy.clicked.connect(self.copy_site)
        self.btn_site_add.clicked.connect(self.add_site_bookmark)
        self.btn_site_save.clicked.connect(self.save_site_bookmark)
        self.btn_site_delete.clicked.connect(self.delete_site_bookmark)
        self.site_protocol.currentIndexChanged.connect(lambda _i: self._sync_site_protocol_ui())
        self._reload_sites()
        self._sync_site_protocol_ui()
        return w

    def _reload_sites(self, select: int = 0) -> None:
        items = self.db.site_bookmarks()
        self.site_list.blockSignals(True)
        self.site_list.clear()
        for site in items:
            label = sites.PROTOCOL_LABELS.get(site["protocol"], site["protocol"])
            it = QListWidgetItem(f"{site['name']}  [{label}]\n{sites.site_address(site)}")
            it.setData(Qt.ItemDataRole.UserRole, dict(site))
            it.setToolTip(site.get("note", ""))
            self.site_list.addItem(it)
        self.site_list.blockSignals(False)
        self.lbl_site_status.setText(f"共 {len(items)} 個站台書籤。")
        if items:
            self.site_list.setCurrentRow(max(0, min(select, len(items) - 1)))
        else:
            self._clear_site_form()

    def _sync_site_protocol_ui(self) -> None:
        ssh = self.site_protocol.currentData() == "ssh"
        self.site_user.setEnabled(ssh)
        if not ssh:
            self.site_user.clear()

    def _clear_site_form(self) -> None:
        self.site_name.clear()
        self.site_protocol.setCurrentIndex(0)
        self.site_host.clear()
        self.site_user.clear()
        self.site_port.setValue(443)
        self.site_path.setText("/bbs")
        self.site_note.clear()

    def _site_selected(self, row: int) -> None:
        if row < 0:
            return
        site = self.site_list.item(row).data(Qt.ItemDataRole.UserRole)
        if not isinstance(site, dict):
            return
        self.site_name.setText(site.get("name", ""))
        idx = self.site_protocol.findData(site.get("protocol"))
        self.site_protocol.setCurrentIndex(max(0, idx))
        self.site_host.setText(site.get("host", ""))
        self.site_user.setText(site.get("user", ""))
        self.site_port.setValue(int(site.get("port") or 443))
        self.site_path.setText(site.get("path", ""))
        self.site_note.setText(site.get("note", ""))

    def _site_from_form(self) -> dict:
        return sites.normalize_site({
            "name": self.site_name.text(), "protocol": self.site_protocol.currentData(),
            "host": self.site_host.text(), "port": self.site_port.value(),
            "path": self.site_path.text(), "note": self.site_note.text(),
            "user": self.site_user.text(),
        })

    def _site_error(self, msg: str) -> None:
        self.lbl_site_test.setText(f"錯誤：{msg}")
        self._notice(msg)

    def add_site_bookmark(self) -> None:
        site = self._site_from_form()
        err = sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"])
        if err:
            self._site_error(err)
            return
        self._add_bookmark(site)

    def bookmark_pane(self, pane) -> None:
        """Add the station of a terminal tab (connected, or typed in the endpoint box) to the bookmarks."""
        try:
            site = sites.site_from_url(self._pane_url(pane), self._pane_title(pane)[2:])
        except ValueError:                                  # e.g. a port that is not a number
            self._site_error("端點格式不正確，無法加入書籤。")
            return
        err = sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"])
        if err:
            self._site_error(err)
            return
        self._add_bookmark(site)

    def _add_bookmark(self, site: dict) -> None:
        items = self.db.site_bookmarks()
        if any(s["protocol"] == site["protocol"] and s["host"].lower() == site["host"].lower()
               and int(s["port"]) == site["port"] for s in items):
            self._site_error("已有相同協定、主機與連接埠的書籤。")
            return
        items.append(site)
        self.db.save_site_bookmarks(items)
        self._reload_sites(len(items) - 1)
        self._notice(f"已新增站台書籤：{site['name']}。")

    def save_site_bookmark(self) -> None:
        row = self.site_list.currentRow()
        if row < 0:
            self._site_error("請先選擇要儲存的書籤。")
            return
        site = self._site_from_form()
        err = sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"])
        if err:
            self._site_error(err)
            return
        items = self.db.site_bookmarks()
        items[row] = site
        self.db.save_site_bookmarks(items)
        self._reload_sites(row)
        self._notice(f"已儲存站台書籤：{site['name']}。")

    def delete_site_bookmark(self) -> None:
        row = self.site_list.currentRow()
        if row < 0:
            self._site_error("請先選擇要刪除的書籤。")
            return
        site = self.db.site_bookmarks()[row]
        if QMessageBox.question(self, "刪除站台書籤", f"確定刪除「{site['name']}」？") != QMessageBox.StandardButton.Yes:
            return
        items = self.db.site_bookmarks()
        del items[row]
        self.db.save_site_bookmarks(items)
        self._reload_sites(max(0, row - 1))
        self._notice(f"已刪除站台書籤：{site['name']}。")

    def copy_site(self) -> None:
        site = self._site_from_form()
        address = sites.site_address(site)
        QGuiApplication.clipboard().setText(address)
        self.lbl_site_test.setText(f"已複製：{address}")
        self._notice(f"已複製站台位址：{address}")

    def test_site(self) -> None:
        site = self._site_from_form()
        err = sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"])
        if err:
            self._site_error(err)
            return
        self.lbl_site_test.setText("測試連線中…")
        task = SiteCheckTask(site)
        self._start_task("_site_check_task", task, done=lambda ok, msg, t=task: self._on_site_checked(ok, msg, t))

    def _on_site_checked(self, ok: bool, msg: str, task=None) -> None:
        if task is not None and task is not self._site_check_task:
            return                                          # an older test finished after a newer one started
        self._site_check_task = None
        self.lbl_site_test.setText(msg)
        self._notice(msg)

    def _open_station(self, url: str, name: str = "") -> None:
        """Connect in the current terminal tab when it is idle, otherwise in a new one."""
        if self.session.client.state is State.DISCONNECTED:
            self.url_box.setEditText(url)
            if getattr(self, "_active_pane", None) is not None:
                self._active_pane.station_name = name
                self._active_pane.station_url = url
                self._update_tab_title(self._active_pane)
            self._connect_bbs(url)
        else:
            pane = self.add_connection_tab(url=url, name=name)
            if pane is not None:
                self._connect_pane(pane)
        self.tabs.setCurrentIndex(0)

    def connect_site(self) -> None:
        site = self._site_from_form()
        err = sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"])
        if err:
            self._site_error(err)
            return
        if site["protocol"] not in ("wss", "telnet", "ssh"):
            self._site_error("此站台協定不受支援。")
            return
        if site["protocol"] == "telnet":
            if QMessageBox.warning(
                    self, "Telnet 明文傳輸警告",
                    f"「{site['name']}」使用 Telnet，帳號、密碼與文章內容都會以明文在網路上傳輸，"
                    "可能被同一網路上的他人攔截。\n\n建議改用 WSS（加密）站台；若仍要連線，"
                    "請避免在公用網路輸入重要密碼。\n\n確定要以 Telnet 連線嗎？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                self._notice("已取消 Telnet 連線。")
                self.lbl_site_test.setText("已取消：Telnet 為明文傳輸。")
                return
        url = sites.site_address(site)
        self._open_station(url, site["name"])
        if site["protocol"] == "telnet":
            self._notice(f"正在以 Telnet（明文）連線 {site['name']}：{url}；請勿在公用網路輸入重要密碼。")
        elif site["protocol"] == "ssh":
            self._notice(f"正在以 SSH（加密）連線 {site['name']}：{url}")
        else:
            self._notice(f"正在連線 {site['name']}：{url}")
