"""Scheduled news fetching: RSS sources -> keyword match -> drafts. Never touches the terminal or PTT.

Mixed into MainWindow.
"""
from __future__ import annotations

import json
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
)

from .. import feeds
from ..errors import StorageError
from ..logging_setup import get_logger
from ..version import APP_NAME
from . import icons
from .tasks import FeedTask
from .widgets import SectionCard, note_label, set_checked_silent

log = get_logger("ui.feeds")
FIRST_CHECK_MS = 10_000            # after start-up / enabling
MAX_FAILURES = 3                   # an article that keeps failing is skipped until the program restarts


class FeedsMixin:
    def _build_feeds_card(self) -> SectionCard:
        card = SectionCard("新聞自動抓取", "定時檢查 RSS，把符合關鍵字的新聞存成草稿；不會連線或發文到 PTT。", icons.BROWSER)
        self.chk_feeds = QCheckBox("定時自動抓取（程式開著或縮到系統匣時才會執行）")
        self.chk_feeds.setChecked(self.db.get_setting("feeds.enabled", "0") == "1")
        self.feeds_minutes = QSpinBox()
        self.feeds_minutes.setRange(10, 1440)
        self.feeds_minutes.setSuffix(" 分鐘")
        self.feeds_minutes.setValue(self._read_int_setting(self.db.get_setting("feeds.minutes", ""), 60, 10, 1440))
        self.feeds_limit = QSpinBox()
        self.feeds_limit.setRange(1, 20)
        self.feeds_limit.setSuffix(" 篇")
        self.feeds_limit.setValue(self._read_int_setting(self.db.get_setting("feeds.limit", ""), 5, 1, 20))

        self.feeds_table = QTableWidget(0, 3)
        self.feeds_table.setHorizontalHeaderLabels(["RSS 或新聞清單網址", "關鍵字（用逗號分隔）", "預設看板"])
        self.feeds_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.feeds_table.setColumnWidth(1, 180)
        self.feeds_table.verticalHeader().setVisible(False)
        self.feeds_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.feeds_table.setMinimumHeight(170)
        stored = self.db._json_setting("feeds.sources")
        for s in stored if isinstance(stored, list) else feeds.DEFAULT_SOURCES:
            if isinstance(s, dict):
                self._add_feed_row(*(str(s.get(k, "")) for k in ("url", "keywords", "board")))

        self.btn_feeds_add = QPushButton("新增來源")
        self.btn_feeds_remove = QPushButton("移除選取")
        self.btn_feeds_now = QPushButton("立即抓取")
        self.btn_feeds_now.setProperty("variant", "primary")
        self.lbl_feeds = note_label("")

        opts = QHBoxLayout()
        for w in (QLabel("每隔"), self.feeds_minutes, QLabel("檢查一次，每個來源每次最多"), self.feeds_limit):
            opts.addWidget(w)
        opts.addStretch(1)
        buttons = QHBoxLayout()
        for w in (self.btn_feeds_add, self.btn_feeds_remove, self.btn_feeds_now):
            buttons.addWidget(w)
        buttons.addStretch(1)
        card.body_layout.addWidget(self.chk_feeds)
        card.body_layout.addLayout(opts)
        card.body_layout.addWidget(self.feeds_table)
        card.body_layout.addLayout(buttons)
        card.body_layout.addWidget(self.lbl_feeds)
        card.body_layout.addWidget(note_label(
            "只抓今天和前兩天的新聞。標題或摘要含任一關鍵字就會抓；關鍵字留空＝全部都抓；前面加「-」＝排除（例如 -美式足球）。抓過的新聞不會重複抓，刪掉草稿也不會再抓回來。"
            "轉貼前請自行確認內容與看板規定。"))

        self._feed_task = None
        self._feed_saved = 0
        self._feed_failures: dict[str, int] = {}
        self._feed_timer = QTimer(self)
        self._feed_timer.timeout.connect(self._feed_tick)
        self.feeds_table.cellChanged.connect(lambda _r, _c: self._save_feed_sources())
        self.btn_feeds_add.clicked.connect(self._new_feed_row)
        self.btn_feeds_remove.clicked.connect(self._remove_feed_rows)
        self.btn_feeds_now.clicked.connect(lambda: self.fetch_feeds())
        self.chk_feeds.toggled.connect(self._feed_schedule_changed)
        self.feeds_minutes.valueChanged.connect(lambda _v: self._feed_schedule_changed())
        self.feeds_limit.valueChanged.connect(lambda v: self.db.set_setting("feeds.limit", str(v)))
        self.btn_draft_feeds.clicked.connect(lambda: self.fetch_feeds())      # the Drafts page offers the same two controls
        self.chk_draft_feeds.toggled.connect(self._hourly_toggled)
        self._sync_draft_feeds()
        if self.chk_feeds.isChecked():
            self._feed_timer.start(FIRST_CHECK_MS)
        return card

    def _hourly_toggled(self, on: bool) -> None:
        if on:
            self.feeds_minutes.setValue(60)
        self.chk_feeds.setChecked(on)

    def _sync_draft_feeds(self) -> None:
        minutes = self.feeds_minutes.value()
        self.chk_draft_feeds.setText("每小時自動更新來源" if minutes == 60 or not self.chk_feeds.isChecked()
                                     else f"每 {minutes} 分鐘自動更新來源")
        set_checked_silent(self.chk_draft_feeds, self.chk_feeds.isChecked())

    def _feed_status(self, text: str, running: bool) -> None:
        for button in (self.btn_feeds_now, self.btn_draft_feeds):
            button.setEnabled(not running)
        for label in (self.lbl_feeds, self.lbl_draft_feeds):
            label.setText(text)

    # ---------------------------------------------------------------- sources
    def _add_feed_row(self, url: str = "", keywords: str = "", board: str = "") -> None:
        r = self.feeds_table.rowCount()
        self.feeds_table.insertRow(r)
        for c, text in enumerate((url, keywords, board)):
            self.feeds_table.setItem(r, c, QTableWidgetItem(text))

    def _new_feed_row(self) -> None:
        self._add_feed_row()
        r = self.feeds_table.rowCount() - 1
        self.feeds_table.setCurrentCell(r, 0)
        self.feeds_table.editItem(self.feeds_table.item(r, 0))

    def _remove_feed_rows(self) -> None:
        for r in sorted({i.row() for i in self.feeds_table.selectedIndexes()}, reverse=True):
            self.feeds_table.removeRow(r)
        self._save_feed_sources()

    def _feed_sources(self) -> list[dict]:
        def cell(r: int, c: int) -> str:
            it = self.feeds_table.item(r, c)
            return it.text().strip() if it is not None else ""
        rows = [{"url": cell(r, 0), "keywords": cell(r, 1), "board": cell(r, 2)} for r in range(self.feeds_table.rowCount())]
        return [s for s in rows if s["url"]]

    def _save_feed_sources(self) -> None:
        self.db.set_setting("feeds.sources", json.dumps(self._feed_sources(), ensure_ascii=False))

    # ---------------------------------------------------------------- schedule
    def _feed_schedule_changed(self, *_args) -> None:
        on = self.chk_feeds.isChecked()
        self.db.set_setting("feeds.enabled", "1" if on else "0")
        self.db.set_setting("feeds.minutes", str(self.feeds_minutes.value()))
        self._sync_draft_feeds()
        if on:
            self._feed_timer.start(FIRST_CHECK_MS)
        else:
            self._feed_timer.stop()

    def _feed_tick(self) -> None:
        self._feed_timer.start(self.feeds_minutes.value() * 60_000)
        self.fetch_feeds(manual=False)

    # ---------------------------------------------------------------- run
    def fetch_feeds(self, manual: bool = True) -> None:
        if self._feed_task is not None:
            return
        sources = self._feed_sources()
        if not sources:
            if manual:
                self._notice("請先新增 RSS 來源。")
            return
        skip = self.db.known_article_urls() | {u for u, n in self._feed_failures.items() if n >= MAX_FAILURES}
        self._feed_saved = 0
        self._feed_status("抓取中…（背景執行，可繼續操作）", running=True)
        self._start_task("_feed_task", FeedTask(sources, skip, self.feeds_limit.value()),
                         progress=self._feed_article, done=lambda errors, failed: self._feeds_done(errors, failed, manual))

    def _feed_article(self, item: feeds.Item, board: str, res) -> None:
        try:
            self.db.save_feed_draft(item.link, feeds.draft_data(res, item, board, bool(self.db.signature.strip())))
            self._feed_saved += 1
        except StorageError as e:
            log.error("feed draft not saved: %s | %s", e.message, e.detail)
            self._error(f"自動抓取的草稿儲存失敗：{e.message}")

    def _feeds_done(self, errors: list[str], failed: list[str], manual: bool) -> None:
        self._feed_task = None
        for link in failed:
            self._feed_failures[link] = self._feed_failures.get(link, 0) + 1
        text = f"新增 {self._feed_saved} 篇新聞草稿" + (f"，{len(failed)} 篇抓取失敗" if failed else "") + "。"
        self._feed_status("\n".join([f"{datetime.now():%H:%M} {text}", *errors]), running=False)
        if self._feed_saved:
            self._reload_drafts_keep_selection()
        if self._feed_saved and not self._disguise and self._tray is not None and self._tray.isVisible() and not self.isActiveWindow():
            self._tray.showMessage(APP_NAME, text, QSystemTrayIcon.MessageIcon.Information, 5000)
        elif manual or self._feed_saved:
            self._notice(text)

    def _reload_drafts_keep_selection(self) -> None:
        cur = self.draft_list.currentItem()
        did = cur.data(Qt.ItemDataRole.UserRole) if cur is not None else None
        self.reload_drafts()
        for i in range(self.draft_list.count()):
            if self.draft_list.item(i).data(Qt.ItemDataRole.UserRole) == did:
                self.draft_list.setCurrentRow(i)
                return
