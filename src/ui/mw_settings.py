"""Categorized Settings Center tab with live keyword filter and SectionCard panels.

Mixed into MainWindow; preserves every existing widget attribute name for compatibility.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..links import validate_http_url
from ..net.proxy import KINDS
from ..net.session import PttSession
from ..version import SPONSOR_TEXT, SPONSOR_URL, __version__
from . import icons, mouse_map, theme
from .widgets import SectionCard, note_label, set_combo_data


class SettingsMixin:
    """Builds and manages the two-column categorized Settings Center."""

    def _build_settings_tab(self) -> QWidget:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        # ---- Top header card with live settings filter ----
        self._settings_header_card = SectionCard(
            "偏好設定",
            "調整外觀主題、終端機顯示與滑鼠行為、連結圖片、代理、更新與資料位置；所有變更會自動儲存在本機。",
            icons.NAV_SETTINGS,
            root,
        )
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.settings_search = QLineEdit()
        self.settings_search.setPlaceholderText("搜尋設定項目（例如：主題、字型、滑鼠、代理、系統匣、偽裝、更新…）")
        self.settings_search.setClearButtonEnabled(True)
        self.btn_apply_settings = QPushButton("套用")
        self.btn_apply_settings.setProperty("variant", "primary")
        self.btn_apply_settings.setToolTip("套用目前所有設定、儲存到本機，並顯示成功訊息。")
        filter_row.addWidget(self.settings_search, 1)
        filter_row.addWidget(self.btn_apply_settings)
        self._settings_header_card.body_layout.addLayout(filter_row)
        outer.addWidget(self._settings_header_card)

        # ---- Two-column body: category list (left) + scrollable card stack (right) ----
        body = QHBoxLayout()
        body.setSpacing(12)

        self.settings_nav = QListWidget(root)
        self.settings_nav.setObjectName("settingsNav")
        self.settings_nav.setFixedWidth(164)
        self.settings_nav.setSpacing(2)

        self.settings_stack = QStackedWidget(root)
        self._settings_cards: list[tuple[SectionCard, int, str]] = []
        self._settings_nav_icons: list[str] = []

        def make_category(title: str, icon_name: str, cards: list[tuple[SectionCard, str]]) -> int:
            idx = self.settings_stack.count()
            item = QListWidgetItem(title)
            self.settings_nav.addItem(item)
            self._settings_nav_icons.append(icon_name)

            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 0, 6, 0)
            pl.setSpacing(10)
            for card, keywords in cards:
                pl.addWidget(card)
                self._settings_cards.append((card, idx, keywords))
            pl.addStretch(1)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setWidget(page)
            self.settings_stack.addWidget(scroll)
            return idx

        # ---- Category 0: 外觀與主題 ----
        card_appearance = SectionCard("外觀與主題", "即時切換開源配色主題、介面字型字級與記事本偽裝模式。", icons.PALETTE)
        af = QFormLayout()
        af.setSpacing(8)
        self.theme_combo = QComboBox()
        for key, label in theme.CHOICES:
            self.theme_combo.addItem(label, key)
        set_combo_data(self.theme_combo, self._theme_choice)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo)
        af.addRow("主題", self.theme_combo)
        af.addRow(note_label("「跟隨系統」會依 Windows 淺色／深色即時切換；內建 GitHub、Catppuccin、Nord、Dracula、One Dark 等開源配色（qt-themes）。"))

        self.ui_font = QFontComboBox()
        stored_family = self.db.get_setting("ui.font_family", "")
        self.ui_font.setCurrentFont(QFont(stored_family) if stored_family else QApplication.font())
        stored_size = self._read_int_setting(self.db.get_setting("ui.font_size", ""), 0, 0, 24) or self._default_ui_font_size()
        self.ui_font_size = QSpinBox()
        self.ui_font_size.setRange(8, 24)
        self.ui_font_size.setSuffix(" pt")
        self.ui_font_size.setValue(max(8, min(24, stored_size)))
        self.chk_ui_font_auto = QCheckBox("隨裝置自動調整（建議）")
        auto = self.db.get_setting("ui.font_auto", "1") == "1"
        self.chk_ui_font_auto.setChecked(auto)
        self.chk_ui_font_auto.setToolTip("使用系統預設字級，並隨 Windows 縮放／不同裝置自動調整；取消後才使用右側自訂字級。")
        self.ui_font_size.setEnabled(not auto)
        if auto:
            self.ui_font_size.blockSignals(True)
            self.ui_font_size.setValue(self._default_ui_font_size())
            self.ui_font_size.blockSignals(False)
        self.ui_font.currentFontChanged.connect(lambda _f: self._apply_ui_font(save=True))
        self.ui_font_size.valueChanged.connect(lambda _n: self._apply_ui_font(save=True))
        self.chk_ui_font_auto.toggled.connect(self._ui_font_auto_changed)
        size_row = QHBoxLayout()
        size_row.addWidget(self.chk_ui_font_auto)
        size_row.addWidget(self.ui_font_size)
        size_row.addStretch(1)
        af.addRow("介面字型", self.ui_font)
        af.addRow("介面字級", size_row)
        af.addRow(note_label("只影響程式介面（選單、按鈕、文章與設定）；終端機字型由「終端機與滑鼠」控制。"))

        self.terminal_palette_combo = QComboBox()
        for key, label in theme.TERMINAL_PALETTE_CHOICES:
            self.terminal_palette_combo.addItem(label, key)
        set_combo_data(self.terminal_palette_combo, self._terminal_palette_choice)
        self.terminal_palette_combo.currentIndexChanged.connect(self._on_terminal_palette_combo)
        af.addRow("終端機配色", self.terminal_palette_combo)
        af.addRow(note_label("「永遠深色」固定黑底，「跟隨主題」在淺色主題使用淺色配色。"))

        self.chk_disguise = QCheckBox("偽裝模式（記事本外觀；照常用鍵盤瀏覽 PTT，停用圖片與連結）")
        self.chk_disguise.setChecked(self.db.get_setting("ui.disguise", "0") == "1")
        self.chk_disguise.toggled.connect(self._disguise_toggled)
        af.addRow("", self.chk_disguise)
        af.addRow(note_label(
            "開啟後視窗變為 Windows 記事本樣式，可直接用鍵盤瀏覽與發文；未連線時按 Ctrl+O（檔案 > 開啟）連線。"
            "按 Ctrl+Shift+D 或「檔案 > 結束」可回到正常模式。"))
        card_appearance.body_layout.addLayout(af)
        make_category("外觀與主題", icons.PALETTE, [
            (card_appearance, "外觀 主題 theme 深色 淺色 字型 字級 配色 偽裝 記事本 disguise"),
        ])

        # ---- Category 1: 終端機與滑鼠 ----
        card_term = SectionCard("終端機顯示", "80×24 等寬格線（中文字佔 2 格），建議使用 MingLiU、NSimSun 等等寬中文字型。", icons.NAV_TERMINAL)
        tf = QFormLayout()
        tf.setSpacing(8)
        self.set_font = QFontComboBox()
        self.set_font.setCurrentFont(QFont(self.term.font_.family()))
        self.set_size = QSpinBox()
        self.set_size.setRange(8, 64)
        self.set_size.setSuffix(" px")
        self.set_size.setValue(self.term.font_.pixelSize())
        self.set_fill = QCheckBox("自動符合視窗大小（填滿可視畫面；字型大小隨視窗自動調整）")
        self.set_fill.setChecked(self.term.fill)
        self.set_stretch = QCheckBox("拉伸填滿（字元拉寬／拉高到完全沒有黑邊，字形會變形）")
        self.set_stretch.setChecked(self.term.stretch)
        self.btn_font_default = QPushButton("還原預設")
        self.set_dfyuan = QPushButton("華康中圓體")
        row_f = QHBoxLayout()
        row_f.addWidget(self.set_font, 1)
        row_f.addWidget(self.set_dfyuan)
        row_f.addWidget(self.btn_font_default)
        tf.addRow("字型", row_f)
        tf.addRow("字型大小", self.set_size)
        tf.addRow("", self.set_fill)
        tf.addRow("", self.set_stretch)

        self.set_cursor_style = QComboBox()
        for key, label in self._CURSOR_STYLES_REF:
            self.set_cursor_style.addItem(label, key)
        saved_style = self.db.get_setting("ui.cursor_style", "outline")
        set_combo_data(self.set_cursor_style, saved_style)
        self.set_cursor_style.currentIndexChanged.connect(self._cursor_style_changed)
        tf.addRow("游標樣式", self.set_cursor_style)
        self.chk_push_merge = QCheckBox("推文合併相同 ID（同一人連續多行推文只顯示一次 ID）")
        self.chk_push_merge.setChecked(self.term.push_merge)
        self.chk_push_merge.setToolTip("只改變顯示方式；複製文字時仍是完整的原始推文。")
        self.chk_push_merge.toggled.connect(self._push_merge_toggled)
        tf.addRow("", self.chk_push_merge)
        tf.addRow(note_label("游標與字型變更會立即套用到終端機。"))
        card_term.body_layout.addLayout(tf)

        card_mouse = SectionCard("滑鼠瀏覽（參考 PTT Star）", "以滑鼠滾輪、側鍵與點擊快速瀏覽看板與文章。", icons.MOUSE)
        mform = QFormLayout()
        mform.setSpacing(8)
        self.mouse_combos: dict[str, QComboBox] = {}
        for key, label in (("mouse.wheel", "滾輪"), ("mouse.right_wheel", "按住右鍵＋滾輪"),
                           ("mouse.side", "滑鼠側鍵"), ("mouse.middle", "滑鼠中鍵"),
                           ("mouse.left_click", "左鍵點列表")):
            combo = QComboBox()
            for value, text in mouse_map.SETTINGS[key][1]:
                combo.addItem(text, value)
            set_combo_data(combo, self.term.mouse[key])
            combo.currentIndexChanged.connect(lambda _i, k=key, c=combo: self._mouse_option_changed(k, c.currentData()))
            self.mouse_combos[key] = combo
            mform.addRow(label, combo)
        mform.addRow(note_label(
            "只會送出方向鍵、PageUp／PageDown、Home／End 或 Enter，不會代按存檔或送出；"
            "自動輸入、登入輔助與貼上進行中會暫停。"))
        card_mouse.body_layout.addLayout(mform)
        make_category("終端機與滑鼠", icons.NAV_TERMINAL, [
            (card_term, "終端機 字型 大小 華康中圓體 填滿 拉伸 游標 推文合併 cursor font"),
            (card_mouse, "滑鼠 滾輪 側鍵 中鍵 左鍵 mouse"),
        ])

        # ---- Category 2: 連結與圖片 ----
        card_links = SectionCard("連結、瀏覽器與開圖", "控制外開瀏覽器以及終端機／文章內的圖片預覽模式。", icons.BROWSER)
        bf = QFormLayout()
        bf.setSpacing(8)
        self.browser_combo = QComboBox()
        self.browser_path = QLineEdit(self._browser_path_value)
        self.browser_path.setPlaceholderText("自訂瀏覽器執行檔路徑（僅在「自訂執行檔」時使用）")
        self.btn_browser_browse = QPushButton("瀏覽…")
        self.btn_browser_detect = QPushButton("重新偵測")
        row_b = QHBoxLayout()
        row_b.addWidget(self.browser_path, 1)
        row_b.addWidget(self.btn_browser_browse)
        row_b.addWidget(self.btn_browser_detect)
        self.chk_auto_image = QCheckBox("自動開啟圖片連結（終端機畫面）")
        self.chk_auto_image.setChecked(self.db.get_setting("links.image_auto_open", "0") == "1")
        self.lbl_auto_image_note = note_label("預設關閉。自動在程式內開啟 https 圖片（imgur 等圖床或 .jpg／.png），圖床會看到您的 IP。")
        self.chk_hover_image = QCheckBox("滑鼠移到圖片連結時預覽")
        self.chk_hover_image.setChecked(self.db.get_setting("links.image_hover_preview", "0") == "1")
        self.lbl_hover_image_note = note_label("預設關閉。停在終端機圖片連結約 0.5 秒後於游標旁預覽，同一張圖只下載一次。")
        self.chk_article_image = QCheckBox("文章內有圖片連結時直接顯示")
        self.chk_article_image.setChecked(self.db.get_setting("links.article_images_open", "1") == "1")
        self.lbl_article_image_note = note_label("預設開啟。擷取文章後將內文圖片顯示在下方，點縮圖可看大圖或打包 ZIP。")
        bf.addRow("瀏覽器", self.browser_combo)
        bf.addRow("自訂路徑", row_b)
        bf.addRow("", self.chk_auto_image)
        bf.addRow("", self.lbl_auto_image_note)
        bf.addRow("", self.chk_hover_image)
        bf.addRow("", self.lbl_hover_image_note)
        bf.addRow("", self.chk_article_image)
        bf.addRow("", self.lbl_article_image_note)

        self.term_image_mode = QComboBox()
        for key, label in self._TERMINAL_IMAGE_MODES_REF:
            self.term_image_mode.addItem(label, key)
        set_combo_data(self.term_image_mode, self._term_image_mode)
        self.term_image_note = note_label("自動抓取 PTT 畫面中的 https 圖片連結顯示於終端機下方；不想自動載入請選「關閉」。")
        bf.addRow("PTT 文章開圖", self.term_image_mode)
        bf.addRow("", self.term_image_note)
        card_links.body_layout.addLayout(bf)
        make_category("連結與圖片", icons.BROWSER, [
            (card_links, "連結 瀏覽器 圖片 開圖 縮圖 預覽 browser image"),
        ])

        # ---- Category 3: 連線與代理 ----
        card_proxy = SectionCard("連線代理（跳板／VPN）", "僅套用於 BBS 連線（WSS／Telnet）；代理密碼不寫入資料庫。", icons.NETWORK)
        pf = QFormLayout()
        pf.setSpacing(8)
        self.proxy_kind = QComboBox()
        for key, label in KINDS:
            self.proxy_kind.addItem(label, key)
        set_combo_data(self.proxy_kind, self.db.get_setting("proxy.kind", "none"))
        self.proxy_host = QLineEdit(self.db.get_setting("proxy.host", ""))
        self.proxy_host.setPlaceholderText("127.0.0.1 或 proxy.example.com")
        self.proxy_port = QSpinBox()
        self.proxy_port.setRange(1, 65535)
        self.proxy_port.setValue(self._read_int_setting(self.db.get_setting("proxy.port", ""), 1080, 1, 65535))
        self.proxy_user = QLineEdit(self.db.get_setting("proxy.user", ""))
        self.proxy_user.setPlaceholderText("選填")
        self.proxy_password = QLineEdit()
        self.proxy_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.proxy_password.setPlaceholderText("只保留在記憶體，不寫入資料庫")
        proxy_row = QHBoxLayout()
        proxy_row.addWidget(self.proxy_host, 1)
        proxy_row.addWidget(QLabel("埠"))
        proxy_row.addWidget(self.proxy_port)
        pf.addRow("類型", self.proxy_kind)
        pf.addRow("主機", proxy_row)
        pf.addRow("帳號", self.proxy_user)
        pf.addRow("密碼", self.proxy_password)
        pf.addRow("", note_label("文章擷取、更新、圖片下載與上傳仍直連；變更於下次連線生效。"))
        card_proxy.body_layout.addLayout(pf)

        card_idle = SectionCard("防閒置", "避免太久沒操作被站台踢出。", icons.LINK)
        self.chk_anti_idle = QCheckBox("連線閒置約 3 分鐘時，自動送出「重畫畫面」（Ctrl-L）")
        self.chk_anti_idle.setChecked(self.db.get_setting("connect.anti_idle", "1") == "1")
        PttSession.anti_idle = self.chk_anti_idle.isChecked()
        self.chk_anti_idle.toggled.connect(self._anti_idle_toggled)
        card_idle.body_layout.addWidget(self.chk_anti_idle)
        card_idle.body_layout.addWidget(note_label(
            "只重畫目前畫面，不會移動游標、輸入文字或送出文章。連線後還沒按過任何鍵、或正在自動輸入／貼上時不會送。"))

        card_history = SectionCard("連線紀錄", "只記錄連線成功過的端點位址，不記錄帳號密碼。", icons.LINK)
        hl = QHBoxLayout()
        self.lbl_history = note_label("")
        self.btn_clear_history = QPushButton("清除連線紀錄")
        self.btn_clear_history.setProperty("variant", "danger")
        self.btn_clear_history.clicked.connect(self._clear_conn_history)
        hl.addWidget(self.lbl_history, 1)
        hl.addWidget(self.btn_clear_history)
        card_history.body_layout.addLayout(hl)
        make_category("連線與代理", icons.NETWORK, [
            (card_proxy, "連線 代理 跳板 vpn socks proxy"),
            (card_idle, "防閒置 閒置 踢出 斷線 保持連線 idle"),
            (card_history, "連線紀錄 歷史 端點 history"),
        ])

        # ---- Category 4: 視窗與工具 ----
        card_window = SectionCard("視窗、系統匣與按鍵列", "控制最小化／關閉行為與筆電用虛擬按鍵列。", icons.WINDOW)
        self.chk_keybar = QCheckBox("終端機下方顯示按鍵列（Esc、方向鍵、PgUp／PgDn、Home／End）")
        self.chk_keybar.setChecked(not self.keybar.isHidden())
        self.chk_keybar.toggled.connect(self._keybar_toggled)
        self.chk_tray_min = QCheckBox("最小化時縮到系統匣（工作列不顯示，從系統匣圖示還原）")
        self.chk_tray_close = QCheckBox("按視窗關閉鈕（X）時縮到系統匣（右鍵系統匣選「離開」結束）")
        self.lbl_tray_note = note_label("")
        for w_ in (self.chk_keybar, self.chk_tray_min, self.chk_tray_close, self.lbl_tray_note):
            card_window.body_layout.addWidget(w_)

        card_helper = SectionCard("PTT 登入小幫手（外部獨立程式）", "以獨立程式啟動，帳密與排程由登入小幫手自行管理。", icons.KEYBOARD)
        lrow = QHBoxLayout()
        self.pttlogin_path = QLineEdit(self.db.get_setting("pttlogin.path", "") or self._find_pttlogin())
        self.pttlogin_path.setPlaceholderText("PttAutoLogin.exe 的完整路徑")
        self.btn_pttlogin_browse = QPushButton("瀏覽…")
        self.btn_pttlogin_open = QPushButton("開啟登入小幫手")
        lrow.addWidget(self.pttlogin_path, 1)
        lrow.addWidget(self.btn_pttlogin_browse)
        lrow.addWidget(self.btn_pttlogin_open)
        card_helper.body_layout.addLayout(lrow)
        card_helper.body_layout.addWidget(note_label("本程式不讀取、不保存登入小幫手的帳號密碼。"))
        make_category("視窗與工具", icons.WINDOW, [
            (card_window, "視窗 系統匣 最小化 關閉 按鍵列 tray keybar"),
            (card_helper, "登入小幫手 pttlogin 外部程式"),
        ])

        # ---- Category 5: 更新與資料 ----
        card_update = SectionCard("版本更新", f"目前版本 v{__version__}；支援 SHA-256 與 Ed25519 簽章驗證。", icons.UPDATE)
        self.lbl_update_status = note_label(
            f"目前版本 {__version__}。從 GitHub Releases 檢查更新；攜帶版優先下載增量更新檔，安裝版下載 setup.exe。")
        urow = QHBoxLayout()
        self.btn_update_check = QPushButton("檢查更新")
        self.btn_update_check.setProperty("variant", "primary")
        self.btn_update_force = QPushButton("強制更新")
        self.btn_update_manual = QPushButton("手動下載")
        self.btn_update_folder = QPushButton("開啟更新資料夾")
        for b in (self.btn_update_check, self.btn_update_force, self.btn_update_manual, self.btn_update_folder):
            urow.addWidget(b)
        urow.addStretch(1)
        self.chk_auto_update = QCheckBox("啟動時自動檢查更新（只在背景查詢 GitHub，不下載、不執行）")
        self.chk_auto_update.setChecked(self.db.get_setting("update.auto_check", "1") == "1")
        self.update_progress = QProgressBar()
        self.update_progress.setRange(0, 100)
        self.update_progress.setValue(0)
        self.update_progress.setVisible(False)
        card_update.body_layout.addWidget(self.lbl_update_status)
        card_update.body_layout.addLayout(urow)
        card_update.body_layout.addWidget(self.chk_auto_update)
        card_update.body_layout.addWidget(self.update_progress)

        card_data = SectionCard("資料位置與備份", "使用 SQLite 線上備份（含 WAL 已提交資料）。", icons.DATABASE)
        self.lbl_data_path = note_label(f"草稿與設定資料庫：{self.db.path}")
        self.lbl_data_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        drow = QHBoxLayout()
        self.btn_data_folder = QPushButton("開啟資料資料夾")
        self.btn_data_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.db.path.parent))))
        self.btn_data_backup = QPushButton("備份資料…")
        self.btn_data_backup.clicked.connect(self.backup_data)
        drow.addWidget(self.btn_data_folder)
        drow.addWidget(self.btn_data_backup)
        drow.addStretch(1)
        card_data.body_layout.addWidget(self.lbl_data_path)
        card_data.body_layout.addLayout(drow)
        card_data.body_layout.addWidget(note_label(
            "可攜版資料位於程式資料夾 data/；若不可寫入改用 %LOCALAPPDATA%\\PTTAutoPost\\data。"))

        sponsor_url, sponsor_text = self._sponsor_config()
        card_sponsor = SectionCard("贊助作者", "自願支持開發維護，不影響任何功能。", icons.HEART)
        card_sponsor.body_layout.addWidget(note_label("程式不會追蹤或上傳資料，只會在您按下按鈕時用預設瀏覽器開啟贊助頁。"))
        self.btn_sponsor = QPushButton(sponsor_text.strip() or "贊助作者")
        self.btn_sponsor.clicked.connect(self._open_sponsor)
        card_sponsor.body_layout.addWidget(self.btn_sponsor)
        self.sponsor_box = card_sponsor
        card_sponsor.setVisible(bool(sponsor_url.strip() and validate_http_url(sponsor_url.strip())))
        make_category("更新與資料", icons.UPDATE, [
            (card_update, "更新 版本 release update"),
            (card_data, "資料 資料庫 備份 data backup"),
            (card_sponsor, "贊助 sponsor"),
        ])

        # ---- Category 6: 新聞抓取 ----
        make_category("新聞抓取", icons.BROWSER, [(self._build_feeds_card(), "新聞 抓取 rss 關鍵字 定時 草稿 feed news")])

        body.addWidget(self.settings_nav)
        body.addWidget(self.settings_stack, 1)
        outer.addLayout(body, 1)

        # ---- Wire signals ----
        self.settings_nav.currentRowChanged.connect(self._on_settings_category_changed)
        self.settings_nav.setCurrentRow(0)
        self.settings_search.textChanged.connect(self._filter_settings)

        self._browser_paths: dict[str, str] = {}
        self._reload_browser_combo(self._browser_mode)
        self.browser_combo.currentIndexChanged.connect(self._browser_mode_changed)
        self.browser_path.editingFinished.connect(self._save_browser_path)
        self.btn_browser_browse.clicked.connect(self._browse_browser)
        self.btn_browser_detect.clicked.connect(self._detect_browsers)
        self.chk_auto_image.toggled.connect(self._auto_image_toggled)
        self.chk_hover_image.toggled.connect(self._hover_image_toggled)
        self.chk_article_image.toggled.connect(self._article_images_toggled)
        self.term_image_mode.currentIndexChanged.connect(lambda _i: self._terminal_image_mode_changed())
        self._sync_browser_ui()

        self.proxy_kind.currentIndexChanged.connect(self._proxy_kind_changed)
        self.proxy_host.editingFinished.connect(self._save_proxy_settings)
        self.proxy_port.valueChanged.connect(lambda _v: self._save_proxy_settings())
        self.proxy_user.editingFinished.connect(self._save_proxy_settings)
        self._sync_proxy_ui()
        self._sync_history_ui()

        self.chk_tray_min.setChecked(self.db.get_setting("tray.minimize", "0") == "1")
        self.chk_tray_close.setChecked(self.db.get_setting("tray.close", "0") == "1")
        self.chk_tray_min.toggled.connect(lambda _c: self._tray_settings_changed())
        self.chk_tray_close.toggled.connect(lambda _c: self._tray_settings_changed())

        self.btn_pttlogin_browse.clicked.connect(self._browse_pttlogin)
        self.btn_pttlogin_open.clicked.connect(self.launch_pttlogin)
        self.pttlogin_path.editingFinished.connect(lambda: self.db.set_setting("pttlogin.path", self.pttlogin_path.text().strip()))

        self.btn_update_check.clicked.connect(lambda: self.check_updates())
        self.btn_update_force.clicked.connect(lambda: self.check_updates(force=True))
        self.btn_update_manual.clicked.connect(self.open_manual_download)
        self.btn_update_folder.clicked.connect(self.open_update_folder)
        self.chk_auto_update.toggled.connect(lambda on: self.db.set_setting("update.auto_check", "1" if on else "0"))

        self.btn_apply_settings.clicked.connect(self.apply_settings)
        self.set_font.currentFontChanged.connect(lambda _f: self._apply_terminal_settings())
        self.set_size.valueChanged.connect(lambda _v: self._apply_terminal_settings())
        self.set_fill.toggled.connect(lambda _c: self._apply_terminal_settings())
        self.set_stretch.toggled.connect(lambda _c: self._apply_terminal_settings())
        self.btn_font_default.clicked.connect(self._reset_terminal_settings)
        self.set_dfyuan.clicked.connect(self.use_dfyuan)

        self.settings_content = root
        outer_scroll = QScrollArea()
        outer_scroll.setWidgetResizable(True)
        outer_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer_scroll.setWidget(root)
        return outer_scroll

    def _sponsor_config(self) -> tuple[str, str]:
        mod = sys.modules.get(self.__class__.__module__)
        url = getattr(mod, "SPONSOR_URL", SPONSOR_URL) if mod is not None else SPONSOR_URL
        text = getattr(mod, "SPONSOR_TEXT", SPONSOR_TEXT) if mod is not None else SPONSOR_TEXT
        return str(url or ""), str(text or "")

    def _on_settings_category_changed(self, row: int) -> None:
        if 0 <= row < self.settings_stack.count():
            self.settings_stack.setCurrentIndex(row)

    def _filter_settings(self, text: str) -> None:
        query = (text or "").strip().lower()
        first_match_cat: int | None = None
        sponsor_url, _sponsor_text = self._sponsor_config()
        sponsor_allowed = bool(sponsor_url.strip() and validate_http_url(sponsor_url.strip()))
        for card, cat_idx, keywords in self._settings_cards:
            if card is self.sponsor_box and not sponsor_allowed:
                card.setVisible(False)
                continue
            matched = not query or query in keywords.lower()
            card.setVisible(matched)
            if matched and first_match_cat is None:
                first_match_cat = cat_idx
        if query and first_match_cat is not None:
            self.settings_nav.setCurrentRow(first_match_cat)

    def _refresh_settings_icons(self, t: theme.Theme) -> None:
        if hasattr(self, "_settings_header_card"):
            self._settings_header_card.refresh_icon(t.info)
        for card, _idx, _kw in getattr(self, "_settings_cards", ()):
            card.refresh_icon(t.info)
        nav = getattr(self, "settings_nav", None)
        if nav is not None:
            for idx, icon_name in enumerate(getattr(self, "_settings_nav_icons", ())):
                item = nav.item(idx)
                if item is not None:
                    item.setIcon(icons.icon(icon_name, color=t.muted, color_active=t.info))
