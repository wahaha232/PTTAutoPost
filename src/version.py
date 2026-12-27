"""Single source of truth for the application version (bump it on every delivered change)."""
__version__ = "0.8.49"
BUILD_DATE = "2026/12/27"
APP_NAME = "PTT AutoPost"

# Sponsorship: leave SPONSOR_URL empty to hide the whole block. Must be an http/https URL.
SPONSOR_URL = "https://www.buymeacoffee.com/wahaha232z"
SPONSOR_TEXT = "☕ Buy me a coffee"
SPONSOR_MESSAGE = (
    "謝謝你請我喝咖啡！☕💛\n\n"
    "非常感謝你的慷慨贊助。每一杯透過 Buy Me a Coffee 送來的咖啡，都是支持這個專案長久維護下去的重要力量。\n\n"
    "接下來我也會用心改進各項功能與體驗，提供更順暢、穩定的環境，希望這款軟體能持續在日常中為你帶來幫助！"
)

# newest first; tests/test_version.py enforces: CHANGELOG[0] == (__version__, BUILD_DATE)
# Only recent versions are kept here; older history: git log / GitHub Releases.
CHANGELOG = [
    ("0.8.49", "2026/12/27", [
        "News sources only fetch news published today or in the two days before.",
        "Drafts page: \"全部清除來源\" deletes all automatically fetched drafts after a confirmation; your own drafts stay.",
    ]),
    ("0.8.48", "2026/12/27", [
        "Anti-idle (Settings > 連線與代理, on by default): after about 3 minutes without input the program asks the "
        "station to redraw the screen (Ctrl-L) so an idle connection is not dropped. It never moves the cursor, "
        "types text, or runs before your first key or during automatic typing.",
        "Built-in news sources are now football only, from eight Taiwanese media. Sources you edited yourself are kept.",
        "News sources can also be a news sitemap or a headline list page, and a keyword starting with \"-\" excludes news.",
    ]),
    ("0.8.47", "2026/12/27", [
        "Connecting no longer freezes the window: the SSH host-key scan runs in the background, and the terminal "
        "repaints only the rows that changed. Also fixes a crash when a failed WSS connection switched to SSH "
        "and the host-key question appeared.",
        "Drafts page: \"每小時自動更新來源\" switch and \"立即更新來源\" button for the news sources.",
        "Terminal page: \"加入書籤\" saves the current station to the bookmarks, and \"端點歷史記錄\" lists the "
        "recently connected endpoints for one-click connection.",
        "Stations that are open when the program closes are reopened and reconnected on the next start "
        "(login stays manual; accounts and passwords are never stored).",
    ]),
    ("0.8.46", "2026/12/27", [
        "New Settings page \"新聞抓取\": reads RSS/Atom sources on a schedule (off by default) or on demand and "
        "saves news matching your keywords as drafts, with a per-source default board. Fetched news is never "
        "fetched twice, even after its draft is deleted.",
        "Drafts created this way are marked 自動抓取 (plus 需檢查 when the article text may be incomplete). "
        "Posting stays manual and the post format is unchanged.",
    ]),
    ("0.8.45", "2026/12/18", [
        "PTT inline images now follow PTT Star-style layout: previews scale to the terminal article "
        "width (compact/normal/full = 35%/65%/100%) while keeping the original aspect ratio, and are "
        "inserted directly below their link.",
        "Opening inline images no longer compresses the terminal grid or font. Inline content extends "
        "below the 24-row screen and scrolls vertically as one page with the mouse wheel or scrollbar; "
        "hit-testing, selection, link hover and image clicks follow the scrolled position.",
        "Image decoding is sized to the responsive display width, previews reflow when loading finishes "
        "or the terminal resizes, and the scrollbar appears only when inline images overflow.",
    ]),
    ("0.8.44", "2026/12/18", [
        "Fixed assisted login on PTT2 in new terminal tabs: the official ws.ptt2.cc WebSocket and "
        "ssh bbs@ptt2.cc endpoints are now trusted alongside PTT, while lookalike hosts and other "
        "ports/paths remain refused. The login notice lists PTT/PTT2 official endpoints.",
        "Connection tabs now show the station name (PTT, PTT2, Bahamut or a site bookmark name) and "
        "refresh immediately when the endpoint changes. Added Alt+1..Alt+9 shortcuts (and View menu "
        "actions) to switch to the corresponding terminal tab and focus its terminal.",
        "The status bar now shows the active tab's connection time (HH:MM:SS), updated every second "
        "and reset on disconnect or when switching to a disconnected tab.",
        "Code cleanup: removed unused imports, consolidated thumbnail fetch/cancel logic into a "
        "shared helper, and simplified pane signal forwarding with no behavior change.",
    ]),
    ("0.8.43", "2026/12/18", [
        "Terminal images: PTT screen image previews are now drawn inline directly under each image link "
        "instead of in a strip at the bottom; wrapped URLs attach under their last row, the terminal grid "
        "makes room for each preview, and clicking a preview opens the in-app viewer. The bottom toolbar "
        "keeps select-all and ZIP download controls.",
        "Terminal tabs: new tabbed terminal connections (＋ 新增分頁 button, View > 新增終端機分頁 / Ctrl+T) "
        "so several BBS sessions can stay logged in at once, including PTT, PTT2 and other WSS/Telnet/SSH "
        "sites. Each tab has its own endpoint, account/password, connection/login state, terminal and image "
        "bar; the tab title shows the station and connection state, closing a tab disconnects it while busy "
        "or last tabs are protected, and site bookmark '連線此站台' opens a new tab when the active tab is "
        "already connected.",
    ]),
    ("0.8.42", "2026/12/11", [
        "UI v2 redesign (MIT open-source stack): collapsible left navigation rail (56px icon rail "
        "↔ 152px expanded, persisted), Windows 10/11 native dark title bar sync via DWM (auto-reverts "
        "in disguise mode), two-column categorized Settings Center with live keyword search, "
        "Master-Detail Drafts tab with local-time display and live preview card, modernized Site "
        "Bookmarks cards, visual dividers in the terminal command bar, and auto-hiding empty "
        "parse-warning / check-issue boxes.",
        "Code review fixes & cleanup: fixed AttributeError on the sidebar Disguise button and "
        "suppressed ToastOverlay notifications while in disguise mode; added stream=True to "
        "GitHub release checks so MAX_RELEASE_BYTES is enforced during download; extracted "
        "SettingsMixin and DraftsMixin (~590 lines removed from main_window.py); unified relative "
        "imports, deduplicated badge QSS, and bundled qtawesome/QtPy license notices.",
    ]),
    ("0.8.41", "2026/12/08", [
        "Redesigned the desktop UI with a left navigation rail (NavTabWidget), open-source "
        "RemixIcon vector icons via qtawesome (MIT, ~0.46 MB bundled), dynamic connection/login "
        "status badges, card-style headers for Settings and Drafts, quick theme toggle, and a "
        "non-intrusive floating ToastOverlay that stays hidden in disguise mode.",
        "Fixed auto-update file-lock failures and infinite restart loops: the update helper now "
        "waits for sibling instances in the same folder and file-lock release, retries copies, "
        "only rolls back files actually overwritten, avoids launching duplicate instances, and "
        "pauses startup auto-update checks after a rolled-back update.",
    ]),
    ("0.8.40", "2026/12/07", [
        "Security dependency updates: upgraded Pillow to 13.0.0 and pinned certifi >= 2026.10.18 "
        "and idna >= 3.15 so GitHub Actions Security Scan passes with zero high-risk findings.",
        "Added GitHub Actions cloud build, signing, and release workflow (.github/workflows/release.yml) "
        "gated by Security Scan.",
    ]),
    ("0.8.39", "2026/12/07", [
        "Disguise (Notepad) mode: File > Open (Ctrl+O) connects to the selected endpoint while offline, "
        "so the board / article lists can be browsed with the arrow keys as usual (the connect bar was "
        "hidden in disguise mode). Ctrl+O still reaches PTT once connected.",
        "Background-task Qt objects are now released on the GUI thread, fixing a random access "
        "violation when tasks finished during shutdown / test teardown.",
    ]),
    ("0.8.38", "2026/11/28", [
        "Redesigned the UI using the open-source qt-themes (MIT) palettes with Qt Fusion style, "
        "modern rounded controls, primary action emphasis, and 10 theme choices (including GitHub "
        "Light/Dark, Catppuccin Latte/Mocha, Nord, Dracula and One Dark) with WCAG contrast checks.",
        "Hardened delta updates (stage_delta now blocks overwriting user data directories and checks "
        "ZipInfo sizes before extraction) and safely parses malformed Content-Length headers.",
        "Isolated SSH further (-F none, GlobalKnownHostsFile=none), hid the ssh-keyscan console "
        "window on Windows, fixed image ZIP cancellation handling, removed duplicate hop-0 DNS "
        "pinning, validated WSS/WS port ranges, and eliminated a robots.txt cache race.",
        "Added GitHub Actions CI (.github/workflows/ci.yml), updated .gitignore/README/constraints, "
        "and waited for QThreadPool completion during test teardown.",
    ]),
    ("0.8.37", "2026/11/21", [
        "Fixed SSH when the portable folder path contains spaces: the project-owned "
        "UserKnownHostsFile value is now quoted, so OpenSSH no longer splits the path into "
        "several nonexistent files and rejects the host key.",
        "The connect timeout now starts after the SSH host-key confirmation dialog returns, and "
        "the transport re-checks its socket before starting ssh; a timeout during the dialog can "
        "no longer close the transport and then call start() on a missing process.",
    ]),
    ("0.8.36", "2026/11/21", [
        "robots.txt Crawl-delay is now obeyed in full (no 12-second cap), uses a monotonic per-host "
        "reservation so concurrent fetches queue in order, and cancellation during the wait never "
        "continues to an HTTP request.",
        "Telnet and SSH writes now keep partial-write remainders in an ordered transport queue and drain "
        "them on bytesWritten; a dropped link clears the queue and is reported without ever resending "
        "data that may already have reached the server. WSS keeps whole-message semantics.",
        "PTT web pages are recognised only for ptt.cc or its real subdomains; evilptt.cc and similar "
        "suffix lookalikes no longer enter the PTT parser.",
        "SSH connections in the app use a project-owned TOFU known_hosts: the first connection shows the "
        "host, port, key type and SHA256 fingerprint for explicit acceptance, later changes require a new "
        "confirmation, and the user's ~/.ssh is never modified.",
        "Ed25519 verification rejects small-order and non-canonical points; added RFC 8032 vectors and "
        "invalid-key/R/S/asset tests. No signing standard was relaxed.",
        "Site checks now report an explicit stage (currently TCP reachable) and state that protocol "
        "handshake, BBS screen and real login were not tested, so a TCP success is never shown as login.",
        "Update and site-check background tasks can be cancelled; late results are suppressed on shutdown.",
        "Shared HTTP capped-reader and host/origin helpers reduce duplicate wrappers; image-URL and noise "
        "rules are consolidated; unused PyInstaller excludes were removed and Cython/pygments excluded.",
    ]),
    ("0.8.35", "2026/11/21", [
        "Automatic typing and clipboard paste now share one chunked send engine, so quiet-window pacing, the "
        "hard timeout, the send lock, connection-loss aborts and cancellation messages behave identically. "
        "Every chunk is still screen-checked and nothing is ever retried or resent.",
        "WSS, Telnet and SSH now use separate lightweight transports with one common open/send/close signal "
        "contract; the client keeps only endpoint validation, proxy selection, the connect timeout and the "
        "single wss/ssh fallback.",
        "Image-link, shortener and upload checks share one public-https/host/SVG rule and one DNS-pinned "
        "session builder; unused exception classes were removed.",
        "The portable package drops unused Qt plugins (TUIO, network-information, virtual keyboard, "
        "certificate-only TLS, qminimal/qdirect2d) and debug symbols while Qt/PySide6 DLLs stay replaceable.",
        "Unused special-purpose IP ranges (including 192.0.0.0/24) are refused consistently even on older "
        "Python versions.",
    ]),
    ("0.8.34", "2026/11/15", [
        "Click an item in a PTT article list or board list to open it: the program moves PTT's cursor to that "
        "row with the arrow keys and presses →. Dragging still selects text and links still open; nothing "
        "happens while reading an article, in disguise mode or while typing / pasting. Turn it off in "
        "Settings > 滑鼠瀏覽 > 左鍵點列表.",
    ]),
    ("0.8.33", "2026/11/15", [
        "While reading a PTT article the mouse wheel stays inside it: it scrolls with j/k (which never leave "
        "the article) and stops at the first line and at 100%, instead of jumping to the previous / next post.",
        "Hover the left edge of the terminal while reading to show a back arrow; click it to return to the "
        "article list.",
        "Consecutive pushes by the same id are shown as one block (the repeated id is hidden); copied text is "
        "unchanged. Turn it off in Settings > 終端機顯示 > 推文合併相同 ID.",
    ]),
    ("0.8.32", "2026/11/14", [
        "The image viewer now plays animated GIF and WebP images (looping, scaled to the window); click the "
        "image to pause or resume. Single-frame images and very large animations stay a still image, and "
        "saving keeps the original file. Thumbnails and hover previews stay static.",
    ]),
    ("0.8.31", "2026/11/14", [
        "PTT screen images under the terminal now have check boxes (all ticked) and a select-all box; the new "
        "ZIP button asks where to save and downloads only the ticked images.",
        "The image viewer has a 下載圖片 button and a right-click 另存圖片 that save the original file, plus "
        "copy image URL.",
        "Right-click copy in the terminal works again: a selection is kept while PTT redraws other parts of the "
        "screen (clock / status line). Right-clicking a link offers 複製連結.",
        "Mouse browsing options modelled on PTT Star: wheel (arrows or PageUp/PageDown), right button + wheel "
        "(Home/End or PageUp/PageDown), side buttons (leave / enter) and middle button (Enter). Defaults keep the "
        "old behaviour; only navigation keys are sent.",
        "Web fetches, image downloads and uploads try every validated address in order, so a dual-stack site "
        "still works when its IPv6 address has no route.",
        "Preview, typing and paste share one invisible-character rule (emoji skin-tone modifiers, zero-width "
        "characters), so preview widths match what is sent and paste no longer sends them as '?'.",
        "After an update starts cleanly, old update backups and leftovers are deleted; only the current "
        "version's backup is kept.",
    ]),
    ("0.8.30", "2026/11/12", [
        "Assisted login now works on Bahamut BBS (telnet://bbs.gamer.com.tw:23): the login and password "
        "prompts are recognised even with a word between 請輸入 and 代號/密碼 (Bahamut shows 請輸入勇者代號：), "
        "and that exact endpoint is trusted for assisted login. The site has no encrypted entrance, so the "
        "password is sent in plaintext either way, just as when typed by hand.",
        "The endpoint drop-down remembers up to 10 endpoints that connected successfully, most recent first; "
        "only addresses are stored, never accounts or passwords. Settings has a new 連線紀錄 group to clear them.",
    ]),
]
