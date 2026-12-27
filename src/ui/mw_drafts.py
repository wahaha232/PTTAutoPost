"""Master-Detail Drafts tab: search, local-time list, live preview pane, and draft lifecycle.

Mixed into MainWindow; keeps every existing attribute and method signature compatible.
"""
from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import compose
from ..errors import ToolError
from . import icons
from .widgets import SectionCard, note_label, set_checked_silent

_STATE_LABELS = {
    "none": ("草稿", "muted"),
    "started": ("輸入中", "warn"),
    "done": ("已完成", "ok"),
    "aborted": ("已中斷", "err"),
}


def _format_local_time(iso_utc: str) -> str:
    """Convert stored UTC ISO timestamp to local YYYY-MM-DD HH:MM for readability."""
    raw = (iso_utc or "").strip()
    if not raw:
        return ""
    try:
        dt = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return raw.replace("T", " ").rstrip("Z")


class DraftsMixin:
    """Builds and manages the Master-Detail Drafts tab."""

    def _build_drafts_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        self._drafts_header_card = SectionCard(
            "草稿箱",
            "管理已儲存的發文與回覆草稿，支援即時關鍵字搜尋、右側預覽與雙擊快速開啟。",
            icons.NAV_DRAFTS,
            w,
        )
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜尋標題、內文、心得、來源…")
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.search, 1)
        self.btn_open = QPushButton("開啟")
        self.btn_open.setProperty("variant", "primary")
        self.btn_delete = QPushButton("刪除")
        self.btn_delete.setProperty("variant", "danger")
        row.addWidget(self.btn_open)
        row.addWidget(self.btn_delete)
        self._drafts_header_card.body_layout.addLayout(row)
        feed_row = QHBoxLayout()
        feed_row.setSpacing(8)
        self.chk_draft_feeds = QCheckBox("每小時自動更新來源")
        self.chk_draft_feeds.setToolTip("程式開著或縮到系統匣時，每小時抓一次新聞存成草稿；來源與關鍵字在「設定 → 新聞抓取」。")
        self.btn_draft_feeds = QPushButton("立即更新來源")
        self.btn_clear_feeds = QPushButton("全部清除來源")
        self.btn_clear_feeds.setProperty("variant", "danger")
        self.btn_clear_feeds.setToolTip("刪除所有標示「自動抓取」的草稿；自己建立的草稿不受影響。")
        self.lbl_draft_feeds = note_label("")
        feed_row.addWidget(self.chk_draft_feeds)
        feed_row.addWidget(self.btn_draft_feeds)
        feed_row.addWidget(self.btn_clear_feeds)
        feed_row.addWidget(self.lbl_draft_feeds, 1)
        self._drafts_header_card.body_layout.addLayout(feed_row)
        lay.addWidget(self._drafts_header_card)

        splitter = QSplitter(Qt.Orientation.Horizontal, w)
        splitter.setChildrenCollapsible(False)

        self.draft_list = QListWidget(splitter)
        self.draft_list.setAlternatingRowColors(True)
        self.draft_list.setMinimumWidth(280)
        splitter.addWidget(self.draft_list)

        self.draft_preview_card = SectionCard("草稿預覽", "選取左側草稿即可檢視摘要與內文。", icons.NAV_DRAFTS, splitter)
        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self.draft_preview_badge = QLabel("未選取")
        self.draft_preview_badge.setProperty("badge", "muted")
        self.draft_preview_meta = QLabel("")
        self.draft_preview_meta.setObjectName("draftPreviewMeta")
        self.draft_preview_meta.setWordWrap(True)
        meta_row.addWidget(self.draft_preview_badge)
        meta_row.addWidget(self.draft_preview_meta, 1)
        self.draft_preview_title = QLabel("尚未選取草稿")
        self.draft_preview_title.setObjectName("draftPreviewTitle")
        self.draft_preview_title.setWordWrap(True)
        self.draft_preview_body = QPlainTextEdit()
        self.draft_preview_body.setReadOnly(True)
        self.draft_preview_body.setPlaceholderText("選取草稿後會在此顯示內文或手動預覽內容…")
        self.draft_preview_card.body_layout.addWidget(self.draft_preview_title)
        self.draft_preview_card.body_layout.addLayout(meta_row)
        self.draft_preview_card.body_layout.addWidget(self.draft_preview_body, 1)
        splitter.addWidget(self.draft_preview_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        lay.addWidget(splitter, 1)

        self._search_timer = QTimer(self)                  # one LIKE query after typing pauses, not one per key
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self.reload_drafts)
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        self.search.returnPressed.connect(self.reload_drafts)
        self.btn_open.clicked.connect(self.open_selected)
        self.btn_clear_feeds.clicked.connect(self.clear_feed_drafts)
        self.draft_list.itemDoubleClicked.connect(lambda _i: self.open_selected())
        self.draft_list.currentItemChanged.connect(lambda cur, _prev: self._update_draft_preview(cur))
        self.btn_delete.clicked.connect(self.delete_selected)
        return w

    def _update_draft_preview(self, item: QListWidgetItem | None) -> None:
        if not hasattr(self, "draft_preview_title"):
            return
        if item is None:
            self.draft_preview_title.setText("尚未選取草稿")
            self.draft_preview_meta.setText("")
            self.draft_preview_badge.setText("未選取")
            self._set_badge(self.draft_preview_badge, "muted")
            self.draft_preview_body.setPlainText("")
            return
        did = item.data(Qt.ItemDataRole.UserRole)
        d = self.db.get_draft(did) if did is not None else None
        if d is None:
            return
        title = d["post_title"] or d["title"] or "(無標題)"
        label, badge_kind = _STATE_LABELS.get(d["input_state"], (d["input_state"], "muted"))
        self.draft_preview_title.setText(f"#{d['id']}  {title}")
        self.draft_preview_badge.setText(label)
        self._set_badge(self.draft_preview_badge, badge_kind)
        parts = []
        if d.get("board"):
            parts.append(f"看板：{d['board']}")
        if d.get("site"):
            parts.append(f"來源：{d['site']}")
        if d.get("reply_mode"):
            parts.append("回覆模式")
        ts = _format_local_time(d.get("updated_at", ""))
        if ts:
            parts.append(f"更新：{ts}")
        self.draft_preview_meta.setText("  ·  ".join(parts))
        preview_text = d.get("preview_override") or d.get("body") or d.get("notes") or ""
        self.draft_preview_body.setPlainText(preview_text)

    def reload_drafts(self):
        self.draft_list.clear()
        from_feed = self.db.feed_draft_ids()
        for d in self.db.list_drafts(self.search.text()):
            ts = _format_local_time(d["updated_at"])
            state_lbl = _STATE_LABELS.get(d["input_state"], (d["input_state"], "muted"))[0]
            board_part = f"[{d['board']}] " if d.get("board") else ""
            title = d["post_title"] or d["title"] or "(無標題)"
            if d["id"] in from_feed:
                state_lbl += " · 自動抓取" + ("" if d["body_status"] == "likely_complete" else "（需檢查）")
            it = QListWidgetItem(f"#{d['id']}  {board_part}{title}\n{state_lbl} · {ts}")
            it.setData(Qt.ItemDataRole.UserRole, d["id"])
            self.draft_list.addItem(it)
        if self.draft_list.count() > 0:
            self.draft_list.setCurrentRow(0)
        else:
            self._update_draft_preview(None)

    def new_draft(self):
        if self._article_typer().running:
            self._notice("輸入進行中，請先取消輸入再切換草稿。")
            return
        if self._busy:
            self._notice("擷取進行中，請等擷取結束再切換草稿。")
            return
        if not self._confirm_unsaved("新增草稿"):
            return
        self._reset_article_fields()

    def clear_all_fields(self):
        if self._article_typer().running:
            self._notice("輸入進行中，請先取消輸入再清除欄位。")
            return
        if self._busy:
            self._notice("擷取進行中，請等擷取結束再清除欄位。")
            return
        if QMessageBox.question(self, "清除全部欄位",
                                "確定要清除所有欄位、預覽與程式暫存狀態嗎？\n已儲存的草稿不會被刪除。",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._reset_article_fields()
        self._notice("已清除所有欄位與預覽暫存；已儲存的草稿未刪除。")

    def _reset_article_fields(self):
        self._refresh_timer.stop()
        self.draft_id = None
        self._typing_target = None
        self._typing_draft_id = None
        self._article_image_urls = []
        self._clear_article_images()
        self._article_referer = ""
        if hasattr(self, "btn_zip"):
            self.btn_zip.setEnabled(False)
        self.chk_nonempty.setChecked(False)
        self._loading = True
        try:
            for f in self._FIELDS_REF:
                self.w[f].setText("")
                self.states[f] = "missing"
            self.body.setPlainText("")
            self.notes.setPlainText("")
            self.url_in.setText("")
            self.chk_sig.setChecked(bool(self.db.signature.strip()))
            self.chk_reply.setChecked(False)
        finally:
            self._loading = False
        self._draft_sig = None
        self._sync_sig_snapshot_ui()
        self._last_result = None
        self._preview_manual = False
        self._update_reply_mode_ui()
        self._update_money_estimate()
        for f in self._FIELDS_REF:
            self._paint_state(f)
        self.parse_status.setText("尚未擷取")
        self._parse_kind = None
        self._paint_parse_status()
        self._set_parse_warn("")
        self.chk_confirm.setChecked(False)
        self.chk_retype.setChecked(False)
        self.type_status.setText(self._TYPE_HELP_REF)
        self.lbl_draft.setText("未儲存")
        self.render_preview(force=True)
        self._dirty = False
        self._update_type_buttons()

    def save_draft(self) -> int | None:
        self.current_texts()
        data = {f: self.w[f].text() for f in self._FIELDS_REF}
        data.update(
            board=self.current_board(),
            body=self.body.toPlainText(),
            notes=self.notes.toPlainText(),
            use_signature=self.chk_sig.isChecked(),
            signature_text=self._sig_text() if self.chk_sig.isChecked() else "",
            reply_mode=self._reply_mode(),
            preview_override=self.preview.toPlainText() if self._preview_manual else None,
            parse_status=self._last_result.status if self._last_result else "",
            body_status=self._last_result.body_status if self._last_result else "",
            field_states=",".join(f"{k}={v}" for k, v in self.states.items()),
        )
        try:
            self.draft_id = self.db.save_draft(data, self.draft_id)
        except ToolError as e:
            self._error(f"儲存失敗：{e.message}")
            return None
        self._dirty = False
        self.lbl_draft.setText(f"草稿 #{self.draft_id} 已儲存")
        self.reload_drafts()
        self._notice(f"草稿 #{self.draft_id} 已儲存。", level="success")
        return self.draft_id

    def open_selected(self):
        it = self.draft_list.currentItem()
        if it is None:
            return
        if self._article_typer().running:
            self._notice("輸入進行中，請先取消輸入再切換草稿。")
            return
        if self._busy:
            self._notice("擷取進行中，請等擷取結束再切換草稿。")
            return
        if not self._confirm_unsaved("開啟其他草稿"):
            return
        self.chk_nonempty.setChecked(False)
        d = self.db.get_draft(it.data(Qt.ItemDataRole.UserRole))
        if d is None:
            self._notice("找不到該草稿。")
            return
        self.draft_id = d["id"]
        self._article_image_urls = []                      # images belong to the previously fetched article
        self._clear_article_images()
        self._article_referer = ""
        self.btn_zip.setEnabled(False)
        self._loading = True
        try:
            set_checked_silent(self.chk_reply, bool(d.get("reply_mode", 0)))
            for f in self._FIELDS_REF:
                self.w[f].setText(d[f])
            self.body.setPlainText(d["body"])
            self.notes.setPlainText(d["notes"])
            self.url_in.setText(d["url"])
            self.chk_sig.setChecked(bool(d["use_signature"]))
            snap = d.get("signature_text", "")
            cur = compose.normalize(self.sig_edit.toPlainText())[0]
            self._draft_sig = snap if (d["use_signature"] and snap.strip() and snap != cur) else None
            self._sync_sig_snapshot_ui()
            if d["board"]:
                self._reload_boards(d["board"])
            states = dict(kv.split("=", 1) for kv in d["field_states"].split(",") if "=" in kv)
            for f in self._FIELDS_REF:
                self.states[f] = states.get(f, "edited" if d[f] else "missing")
        finally:
            self.chk_reply.blockSignals(False)
            self._loading = False
        self._update_reply_mode_ui()
        self._last_result = None
        for f in self._FIELDS_REF:
            self._paint_state(f)
        self._update_money_estimate()
        self.parse_status.setText(f"已載入草稿（原擷取狀態：{d['parse_status'] or '無'}／{d['body_status'] or '無'}）")
        self._parse_kind = None
        self._paint_parse_status()
        self._preview_manual = False
        if d["preview_override"]:
            self._setting_preview = True
            self.preview.setPlainText(d["preview_override"])
            self._setting_preview = False
            self._preview_manual = True
            self.lbl_preview.setText("此草稿的預覽曾被手動修改，已還原。")
        else:
            self.render_preview(force=True)
        self.chk_confirm.setChecked(False)
        self.chk_retype.setChecked(False)
        self.lbl_draft.setText(f"草稿 #{self.draft_id}（輸入狀態：{d['input_state']}）")
        self.tabs.setCurrentIndex(0)
        self._set_article_panel_visible(True)
        self.article_tabs.setCurrentIndex(1)
        self._update_type_buttons()

    def clear_feed_drafts(self):
        if self._article_typer().running or self._feed_task is not None:
            self._notice("輸入或抓取進行中，請稍後再清除。")
            return
        from_feed = self.db.feed_draft_ids()
        count = sum(d["id"] in from_feed for d in self.db.list_drafts())
        if not count:
            self._notice("目前沒有自動抓取的草稿。")
            return
        if QMessageBox.question(
                self, "全部清除來源",
                f"確定刪除全部 {count} 篇自動抓取的草稿？包含您修改過的，此動作無法復原。\n\n"
                "自己建立的草稿會保留；刪掉的新聞不會再抓回來。") != QMessageBox.StandardButton.Yes:
            return
        if self.draft_id in from_feed:                     # the open draft goes too
            self._dirty = False
            self._reset_article_fields()
        self.db.delete_feed_drafts()
        self.reload_drafts()
        self._notice(f"已清除 {count} 篇自動抓取的草稿。", level="success")

    def delete_selected(self):
        it = self.draft_list.currentItem()
        if it is None:
            return
        did = it.data(Qt.ItemDataRole.UserRole)
        if self._article_typer().running:
            self._notice("輸入進行中，無法刪除草稿。")
            return
        if QMessageBox.question(self, "刪除草稿", f"確定刪除草稿 #{did}？此動作無法復原。") != QMessageBox.StandardButton.Yes:
            return
        self.db.delete_draft(did)
        if self.draft_id == did:
            self.draft_id = None
            self._dirty = False
            self._reset_article_fields()
        self.reload_drafts()
