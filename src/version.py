"""Single source of truth for the application version (bump it on every delivered change)."""
__version__ = "0.8.39"
BUILD_DATE = "2026/12/07"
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
CHANGELOG = [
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
    ("0.8.29", "2026/11/07", [
        "Window restore: clicking the tray icon or restoring the window from the taskbar now maximizes "
        "it to fill the screen instead of returning to the previous size. F11 still switches to true "
        "full screen, and unmaximizing keeps the normal window controls available.",
    ]),
    ("0.8.28", "2026/11/07", [
        "PTT inline images: while reading a PTT screen, https image links (including URLs split by "
        "terminal wrapping) are downloaded in the background and shown in a strip under the terminal. "
        "Modes are off / compact / normal / full (default normal); click a thumbnail to open the in-app "
        "viewer. Article, push and signature images visible on the current screen are included. No new "
        "dependency or embedded browser was added.",
        "Disguise mode keeps images blocked: entering it cancels pending thumbnail downloads and hides "
        "the PTT image strip, and screen changes never start new image downloads while disguised.",
    ]),
    ("0.8.27", "2026/11/06", [
        "Disguise mode is now interactive like PTT Star: the real PTT screen is shown as plain black text "
        "on white (no ANSI colours, Notepad title/menu, bar caret) while the terminal keeps keyboard focus. "
        "Browsing and posting with PTT's own keys (arrows, Ctrl+P, typing, Ctrl+X) still work.",
        "In disguise mode mouse links, link underlines and hover previews are disabled, and image/auto-open "
        "paths stay blocked. If PTT is not connected, an already loaded article (title, body, notes) or a "
        "plain-text notice is shown instead of a blank page; it switches to the live screen when connected.",
    ]),
    ("0.8.26", "2026/11/06", [
        "Disguise mode: when an article is open in the article panel, the Notepad-style view now shows the "
        "article (post title, body and personal notes) instead of staying blank while the terminal has no "
        "text. The terminal screen is still used when the user was last reading it, and a plain-text notice "
        "is shown when both sources are empty.",
        "Disguise mode follows the last focused pane, so toggling it while reading the article keeps the "
        "article visible; editing the title, body or notes refreshes the cover immediately.",
    ]),
    ("0.8.25", "2026/11/06", [
        "New disguise mode: the window can masquerade as Windows Notepad showing a read-only text file. "
        "It mirrors the current PTT screen as plain text, hides the normal app UI, and refuses to open "
        "images or links (manual clicks, hover previews, automatic image opening, article images).",
        "Disguise mode can be toggled from the View menu, the settings tab, or Ctrl+Shift+D; "
        "'File > Exit' or Ctrl+Shift+D returns to the normal window. The choice is remembered. "
        "The cover title shows a generic .txt filename rather than the app name.",
    ]),
    ("0.8.24", "2026/11/06", [
        "Keyboard focus: after automatic title/body typing finishes, and after saving or choosing a "
        "signature, focus returns to the terminal. Ctrl-X to save in PTT and typing the next screen "
        "no longer need a manual click on the terminal first; F6 focuses the terminal at any time.",
    ]),
    ("0.8.23", "2026/11/05", [
        "SSH: BBS sites can now be opened in the built-in terminal over the system OpenSSH client "
        "(ssh.exe). SSH bookmarks have an optional account field (default 'bbs'); the first host key "
        "is accepted automatically and later changes are refused. No Python SSH dependency was added.",
        "Automatic protocol switch: when the first connection to the official PTT/PTT2 WSS endpoint "
        "fails (error or timeout), the client tries the matching SSH endpoint (ssh bbs@ptt.cc or "
        "ssh bbs@ptt2.cc) once; an SSH bookmark for those sites falls back to WSS the same way. An "
        "already established session is still never reconnected or resent.",
    ]),
    ("0.8.22", "2026/11/03", [
        "Typing / copy: when error-level checks refuse '輸入標題', '輸入內文' or a copy, a dialog and the status "
        "bar now list the actual items (before, only 'there are error-level items' was shown, with no detail).",
        "Typing / copy: only errors that concern the target block it, so a title problem no longer blocks "
        "typing or copying the body, and a body problem no longer blocks the title.",
        "Title length: a title over 64 bytes (pttbbs TTLEN, including the [category] prefix) is now a warning "
        "instead of an error, by user request; the warning says PTT may cut the extra part and asks to check "
        "the terminal after typing.",
        "Theme: check boxes and radio buttons are drawn with the theme colours (muted border, accent fill "
        "when checked, dimmed when disabled) in both light and dark themes, so their outline stays visible.",
        "Fetch: social posts embedded in the article (X/Twitter, Instagram, Facebook, Threads, TikTok, Bluesky, "
        "Reddit, Imgur, Plurk embed code, or a blockquote linking to such a post) are removed before the body "
        "is chosen, so only the news text is kept; a fetch warning says how many were removed. Ordinary "
        "quotation blockquotes are kept.",
    ]),
    ("0.8.21", "2026/11/02", [
        "Article images: fetching an article without images now removes the previous article's thumbnails "
        "(they used to stay under the new article and open the old images).",
        "Article images: a fetch no longer turns '文章內有圖片連結時直接顯示' on by itself. The setting now "
        "defaults to on for users who never changed it; a user who turned it off gets a notice instead of "
        "downloads from the image hosts. The settings note mentions that image hosts see your IP.",
        "Thumbnails are decoded straight to thumbnail size in the background (no full-size photo reaches the "
        "GUI thread) and download two at a time in their own pool, so they cannot starve article fetches or "
        "update checks; cancelled queued downloads never connect.",
        "A thumbnail opens only when the left button is released inside it (drag-off and right click do "
        "nothing), and the in-app viewer opens the whole article gallery at that image with previous/next.",
        "Input: invisible emoji glue (zero-width joiners, variation selectors, skin-tone modifiers) is dropped "
        "before Big5 encoding, so one emoji becomes one '?'. The format-check warning now says copying to the "
        "clipboard keeps the original characters. Module docs no longer claim only cp950-encodable text is sent.",
        "Repository: *.key is ignored so signing keys cannot be committed by accident.",
    ]),
    ("0.8.20", "2026/10/31", [
        "Input: characters that cannot be encoded as Big5 are no longer refused. They are replaced with '?' "
        "and posting, clipboard paste and IME input continue; a warning names the affected characters. "
        "Control characters (Ctrl-X, ESC, etc.) are still refused.",
        "Article images: after a fetch, images are shown inline below the article body in the article tab "
        "(click a thumbnail for the in-app viewer) instead of opening a separate gallery window/browser.",
        "Tests: cover the replaced-character path for posting, clipboard paste, IME input and the format-check "
        "warning; article image tests now assert the inline strip.",
        "Update signing key rotated on 2026-10-31 because the old private key was lost. 0.8.19 cannot verify "
        "the new key, so 0.8.20 must be downloaded and installed manually once; 0.8.21 and later can "
        "auto-update with the new key. Keep the new private key outside the repository and back it up.",
    ]),
    ("0.8.19", "2026/10/27", [
        "Update signatures: every update asset must come with an Ed25519 <asset>.sig made by the release key "
        "(src/signing.py, pure Python RFC 8032; tools/sign_release.py signs offline). Missing or wrong "
        "signatures, and asset names whose version differs from the release (downgrades), are refused.",
        "Update apply: a failed copy now rolls back from the backup (restores overwritten files, removes new "
        "ones) instead of starting a mix of old and new files; the next start reports the failure. The "
        "manifest version must be a plain x.y.z matching the release, and a delta may never delete "
        "config/data/logs/updates.",
        "Update apply waits for automatic typing or pasting to finish, then asks; unzipping and verification "
        "moved off the UI thread. Private repositories download through the API asset URL with the token.",
        "PTT2: the WebSocket Origin now follows the site (ws.X -> https://term.X), so ws.ptt2.cc no longer "
        "gets HTTP 403. A WebSocket send that Qt refuses is reported as a failure.",
        "Drafts: a fetch that finishes after the fields were edited asks before overwriting; drafts cannot be "
        "switched while fetching; deleting the open draft resets to a clean new draft; shortened URLs and "
        "uploaded image URLs are never written into a different draft (reply mode inserts into the reply "
        "text); opening a draft forgets the previous article's images.",
        "Article parsing: wrong-typed JSON-LD fields, malformed links and extreme time zones no longer break "
        "a fetch; canonical/og:url must be http(s) on the same site; CGNAT and other non-global addresses, "
        "bad ports and proxy environment variables are refused; Big5 pages decode as cp950; quoted charsets "
        "work; a few invalid UTF-8 bytes no longer trigger auto-detection.",
        "Title limit follows pttbbs TTLEN (64 bytes including the [category] prefix), with a warning above 46.",
        "Images: animated GIF/WebP/APNG keep all frames and timings when metadata is stripped (with a size "
        "cap); Referer is sent per request and never to a redirected third-party host; upload and shortener "
        "responses are streamed with a byte cap.",
        "Terminal: deleting/inserting/erasing through half of a wide character clears the other half; URLs "
        "keep balanced trailing parentheses.",
        "Smaller fixes: the tray icon no longer appears when both tray options are off; the login helper is "
        "only started from an absolute path; stale site-test results are ignored; draft search is debounced; "
        "deleting a signature keeps the selected one; the event trail is trimmed to the newest 5000 rows.",
    ]),
    ("0.8.18", "2026/10/27", [
        "Signatures: the '刪除' button now always asks before deleting. Qt's clicked(bool) argument used to "
        "arrive as confirm=False, so one click deleted the signature permanently without a confirmation.",
        "Paste safety: Chinese input-method (IME) commits are now paused while a clipboard paste is being "
        "sent, like normal keys and the wheel already were, so typed characters can no longer be inserted "
        "between paste chunks.",
        "Paste sender: text that cannot be encoded as Big5 is refused before the paste lock is taken; it used "
        "to raise after taking the lock and block both pasting and automatic typing until restart.",
        "Article check: a URL typed on the same line as '5.完整新聞連結 (或短網址):' counts as filled; it used to "
        "raise an error that silently broke the check and copy actions.",
        "Tests: every top-level window is deleted after each test. Leaked windows made each theme change "
        "re-polish all of them, so the full suite appeared to hang; it now finishes in about 2 minutes.",
        "docs/CODE_REVIEW_2026-10-27.md records the full review; the remaining items are planned for later versions.",
    ]),
    ("0.8.17", "2026/10/25", [
        "Connection proxy (jump host / VPN-like): Settings now has an optional SOCKS5 or HTTP proxy for "
        "BBS connections only. The configured endpoint is applied to both the WSS and Telnet socket before "
        "the connection starts, so PTT sees the proxy's public IP. Article fetches, update checks, image "
        "downloads and uploads remain direct connections and never use this proxy.",
        "The proxy host and port are validated before any connection is attempted; an incomplete or unsafe "
        "setting refuses to connect (no silent fallback to a direct connection). The proxy password is kept "
        "in memory only and is never written to the database or logs; the status bar shows the proxy endpoint, "
        "never the username or password.",
        "The Settings note states that a proxy can see connection targets and timing, that using a jump host "
        "may violate PTT rules or trigger PTT's security checks, and that the account risk is the user's. "
        "Verified end to end through local SOCKS5 and HTTP CONNECT proxies (WSS handshake, login screen, "
        "Origin header).",
        "Sponsorship: the Settings block and Help menu now open a thank-you dialog first, using the provided "
        "yellow Buy Me a Coffee button image (assets/buymeacoffee.png, bundled in the portable build). The sponsor "
        "page is opened only when the user clicks that image button; the web widget script itself is still not "
        "embedded because the desktop app has no browser surface.",
    ]),
    ("0.8.16", "2026/10/25", [
        "Sponsorship: the Settings '贊助作者' block and Help → '贊助 PTT AutoPost' now open the Buy Me a Coffee "
        "page (https://www.buymeacoffee.com/wahaha232z) in the default browser. The web button script itself is "
        "not embedded: this is a desktop Qt app with no browser surface, so only the validated https URL is opened, "
        "and only when the user clicks.",
    ]),
    ("0.8.15", "2026/10/24", [
        "Preview & input now has a '開始發文（Ctrl+P）' button. It only sends Ctrl+P from a non-menu, "
        "non-editor, logged-in board screen after confirmation, to open PTT's title prompt. It still never "
        "presses Enter, Ctrl-X, saves or sends; title/body typing and the final save remain separate, explicit "
        "user actions. The button is disabled in reply mode and while typing or pasting.",
        "Money-paced typing now shows a live 'P 幣計數' beside the P-coin estimate; when the run ends it shows "
        "'此文章預估賺取 X P' with the sent/total valid characters. This is an estimate from PTT's published "
        "rate, not a server-confirmed award.",
        "Article URL field now has an explicit '縮短網址' action with a user-selected service (TinyURL, is.gd, "
        "v.gd, CleanURI). It asks before sending the URL to a third party, uses fixed HTTPS endpoints with the "
        "same DNS pinning as fetches, validates that the response is an HTTPS URL on that service's host, and "
        "never logs the long URL. is.gd/v.gd/TinyURL/CleanURI can log URLs and IPs, so shortening is never auto.",
        "Terminal display settings can now choose the cursor style: outline (default), translucent block, "
        "underline or vertical bar; the choice applies immediately and is stored in ui.cursor_style.",
        "P-coin estimates now use the confirmed [新聞] cap of 5 P (was 25 P); normal articles remain capped at "
        "1000 P. The live counter and final estimate follow the same cap.",
    ]),
    ("0.8.14", "2026/10/24", [
        "Update security: download_asset now refuses an update asset without a GitHub-provided SHA-256 before "
        "making any network request. Digest mismatch, size mismatch, unknown redirects and oversized responses "
        "still delete the temporary .part file; stage_delta and stage_full_zip continue to reject unverified "
        "downloads, so an update is never applied on trust alone.",
        "Image upload now uses the same DNS-pinned, public-host-validated session as article/image fetches, "
        "instead of a bare requests.post to the fixed endpoint. Large multipart uploads can be cancelled between "
        "read chunks, so cancelling no longer waits for the current file to finish.",
        "DNS pinning now preserves the system's RFC 6724 address order instead of forcing IPv4, so IPv6-only or "
        "dual-stack environments can connect while still dialling only a validated public address.",
        "The Telnet IAC filter keeps one state machine: feed() delegates to feed_with_replies(), removing the "
        "duplicated parser.",
        "Typing/paste aborts now say that no automatic retry was attempted and ask the user to verify the terminal "
        "first; a timeout test covers the idle cap and SendLock release. Closing the window cancels an in-flight "
        "update download and clipboard paste (releasing SendLock) before disconnecting.",
        "Image upload can strip EXIF/GPS/text metadata before upload (Pillow; enabled by default, animated GIF "
        "frames preserved). Files that cannot be sanitised are skipped rather than uploaded with metadata; the "
        "confirmation explains the public-host and metadata risks.",
        "Main-window background work moved to src/ui/tasks.py (fetch, update check/download, site check, image "
        "ZIP, image upload), leaving the window as event wiring. Database tests now cover an unwritable backup "
        "target and an upgrade-backup failure that leaves the original database intact.",
    ]),
    ("0.8.13", "2026/10/24", [
        "Reply mode in Preview & input: a new '回覆文章模式' checkbox composes only the reply content (personal "
        "notes + signature) and the derived 'Re: ...' title, without the news-repost header. The user presses r "
        "and Enter in PTT; the app can then type the reply body above PTT's quoted original. It never types the "
        "title, presses Enter, saves or sends.",
        "Reply typing safety: a non-empty reply editor is accepted only when the cursor is at the top-left and the "
        "screen shows PTT quote markers ('※ 引述' or ':' lines); otherwise 0 bytes are sent unless the existing "
        "advanced non-empty allowance is checked. Reply drafts keep the mode (database schema v3), with automatic "
        "migration from v1/v2.",
    ]),
    ("0.8.12", "2026/10/24", [
        "Preview & input: '重新產生預覽' now applies a non-empty signature at the very bottom of the post even "
        "when the per-draft checkbox was off; saving or picking a signature also applies it automatically. An "
        "empty signature adds nothing (no '--' separator, the bottom stays blank).",
        "Article images: image URLs pasted as plain text inside a post body (common on PTT and news pages) are now "
        "extracted as article images. When a fetch finds images, '文章內有圖片連結時直接顯示' is checked "
        "automatically and the in-app gallery opens, instead of requiring the setting to be enabled beforehand.",
    ]),
    ("0.8.11", "2026/10/24", [
        "Critical update fix: the PowerShell helper was started with DETACHED_PROCESS, which makes powershell.exe "
        "exit immediately without running the script. Updates were downloaded into updates/ but never copied over "
        "the old version, and the app did not restart. The helper now uses CREATE_NO_WINDOW; verified end to end "
        "(waits for exit, copies, removes staging, restarts).",
        "Updates now apply automatically after download and verification (no second 'apply?' prompt): the app backs "
        "up the replaced files, closes, copies, and restarts. A full portable ZIP is staged and applied the same way "
        "(top folder stripped; config/data/logs/updates are never replaced), not only delta files. The app calls "
        "quit() after closing so a tray/hidden window cannot keep the old process alive and block the copy.",
        "If a copy fails, the helper writes updates/apply-error.log and still restarts the app so the failure is "
        "visible. Versions 0.8.10 and older have the broken helper, so they must be replaced with 0.8.11 manually "
        "once; from 0.8.11 onward automatic apply/restart works.",
        "Device-adaptive layout and font: the interface size now defaults to automatic (system point size, already "
        "DPI-scaled by Qt) and can still be overridden manually. The settings tab scrolls, long CJK notes wrap "
        "instead of forcing a 3000 px wide window, and the window is clamped to the current screen and its content "
        "minimum so controls no longer overlap on high-DPI or small displays.",
    ]),
    ("0.8.10", "2026/10/24", [
        "Freeze fix: article images used to be extracted a second time with BeautifulSoup on the GUI thread after "
        "every fetch (and the HTML fallback parsed again), which could stall the window and the mouse on large "
        "pages. Extraction now happens only inside the fetch worker; the result is used as-is.",
        "Image viewer/hover: decoding moved off the GUI thread (QImage in the worker, QPixmap only on the GUI), so a "
        "large photo cannot freeze the window. Terminal font fitting uses a binary search instead of building ~90 "
        "fonts per resize.",
        "One-click image ZIP: the save-path dialog is shown before any download, a confirmation shows the chosen "
        "path, and the file is always saved as .zip (a .7z/.rar name is changed to .zip). Button renamed "
        "'打包下載圖片（ZIP）'.",
    ]),
    ("0.8.9", "2026/10/24", [
        "Interface font: changing the interface font/size now updates every existing widget too (menu bar, tabs, "
        "buttons, labels, line edits, article body and preview), not only widgets created after the change; the "
        "terminal still uses its own separate font setting.",
        "PTT article reload: the terminal has a '重新載入文章' button that sends Ctrl+L so PTT redraws the current "
        "article/screen (it does not leave the article), and image links are re-parsed. The article panel's web "
        "reload is renamed '重新載入網頁' to avoid confusion.",
        "Preview & input: personal notes and the signature editor (direct input + apply checkbox) moved to this "
        "tab; the whole tab scrolls on small windows.",
        "Two posting modes with P-coin estimates: '快速貼上' (the normal chunked typer) and '賺 P 幣（逐字配速）' "
        "(one character per ~0.5 s, the 1 P / 2 s rate). The estimate shows both modes, the article cap (1000 P, or "
        "25 P for [新聞]) and the expected duration; the app still never presses save/send.",
        "Image upload: pick images and upload them to an anonymous public host (Catbox permanent, Litterbox 72 h, "
        "uguu 3 h) without registering; the returned URLs are inserted at the body cursor. The original file bytes "
        "are uploaded unchanged, redirects to other hosts are refused, and the user confirms the public upload first.",
        "Right-click menus: Qt's built-in text menus and standard buttons are now Traditional Chinese "
        "(qtbase_zh_TW.qm is shipped with the portable build).",
    ]),
    ("0.8.7", "2026/10/24", [
        "Incremental updates for portable builds: a release can ship a small "
        "PTTAutoPost-<version>-delta-<base>.zip containing only changed files. The app picks the delta matching its "
        "current version, verifies update.json and every file's SHA-256, backs up replaced files under "
        "updates/backup-<version>/, and applies the update with a detached PowerShell helper that waits for exit, "
        "copies, and restarts. Wrong bases, unsafe paths, hash failures and older clients fall back to the full "
        "portable ZIP.",
        "A restart is still required because Windows locks the running exe, so files cannot be hot-swapped "
        "reliably; the app now restarts itself automatically after applying. config/logs/data are never part of a "
        "delta.",
        "Added tools/make_update_bundle.py to build deltas between two portable folders; unknown asset hosts are "
        "still refused.",
    ]),
    ("0.8.6", "2026/10/24", [
        "Article images: extraction is now scoped to the article's own content (nav / related / ad blocks are "
        "excluded), follows lazy data-src and the largest srcset, prefers a linked original, upgrades known "
        "thumbnail URLs (Wikimedia thumbs and CNA WebPhotos 400/800), and sends the article URL as Referer so "
        "hot-link-protected image CDNs work. This is why article auto-open looked broken: the old list mostly held "
        "page chrome and thumbnails.",
        "Article panel: new '重新載入文章' button re-fetches the article's own URL; new '打包下載圖片' downloads every "
        "article image at its original URL into one ZIP (no resizing, duplicate-safe names, per-image failures are "
        "skipped and reported).",
        "Settings: new interface font family and size (menus, buttons, article panel) applied live and saved; the "
        "terminal keeps its own font settings.",
    ]),
    ("0.8.5", "2026/10/24", [
        "Updates: release asset downloads now accept GitHub's current asset CDN host "
        "(release-assets.githubusercontent.com). GitHub redirects browser_download_url there, and the previous "
        "allow-list refused that redirect, so every update download stopped with '下載被重新導向到不允許的網址'. "
        "Verified end to end against the v0.8.4 portable ZIP (size and SHA-256 match); unknown redirect hosts are "
        "still refused.",
    ]),
    ("0.8.4", "2026/10/24", [
        "Image auto-open: a terminal image link now opens as soon as it appears — the app no longer waits for its own "
        "login detection or for automatic typing to finish (the viewer never takes keyboard focus). Auto-open accepts "
        "any public https image URL, either on a known image host or with an image extension "
        "(.jpg/.jpeg/.png/.gif/.webp/.bmp/.avif), and still rejects http, SVG, localhost and private addresses.",
        "New setting: hovering a terminal image link for about half a second shows a small preview next to the "
        "pointer (off by default); moving away hides it. Images are cached in memory, so the same URL is downloaded "
        "once.",
        "New setting: after an article is fetched, its <img> sources and image links open in the in-app gallery (off "
        "by default) with previous/next buttons. Article images may come from any public https host, but are still "
        "fetched with the per-hop SSRF/DNS-pinning checks and image content-type checks.",
    ]),
    ("0.8.3", "2026/10/24", [
        "Image auto-open: links now open in a viewer inside the program instead of an external browser. The image is "
        "downloaded over https from the same known image hosts, with the per-hop SSRF/DNS-pinning checks, no SVG, a "
        "20 MB limit and a pixel cap; the view scales with the window and the viewer never takes keyboard focus from "
        "the terminal.",
        "Packaging: the portable build keeps the JPEG, GIF and WebP image plugins (PNG/BMP are built into Qt), so "
        "auto-opened images actually render in the packaged app.",
    ]),
    ("0.8.2", "2026/10/23", [
        "Security: article fetching now fails closed when DNS resolution fails and pins the validated addresses for "
        "every redirect hop through a Session-scoped urllib3 transport (no process-wide socket patch), closing the "
        "DNS-rebinding window; robots.txt decisions expire (1 hour on success, 60 seconds on failure) and the cache "
        "is bounded.",
        "Reliability: disconnect is immediate and a quick reconnect is always possible; automatic typing and clipboard "
        "paste share one send lock; closing the window cancels the fetch task and cuts its signals; SQLite runs in WAL "
        "mode, pre-migration backups are WAL-consistent, and Settings can write a consistent online database backup.",
        "Safety/UX: Telnet connections require an explicit plaintext warning and the site list labels encrypted vs "
        "plaintext; download messages distinguish a matching SHA-256 from publisher identity; build versions are "
        "recorded in constraints-build.txt.",
        "Extraction: one DOM copy per page instead of re-parsing up to 18 candidate subtrees; candidate containers "
        "inside page-wide forms/navs are preserved; cp950 checks use a single-pass fast path; RIS keeps byte/bell "
        "statistics. Removed the stale 0.6.2 source dump and a leaked local path.",
    ]),
    ("0.8.1", "2026/10/23", [
        "Updates: optional automatic check on startup (packaged builds; silent when there is no update or the check "
        "fails), a progress bar for downloads, a '強制更新' path that re-downloads the current/latest release, and a "
        "'手動下載' action that opens the GitHub Releases page.",
        "Help: added an About dialog (version, build date, license summary, GitHub link) and a Sponsor action in the "
        "menu; the sponsor block still hides itself until SPONSOR_URL is configured.",
    ]),
    ("0.8.0", "2026/10/23", [
        "Updates: Settings and the Help menu can check GitHub Releases, compare versions and download the right "
        "asset (portable ZIP for a folder copy, setup.exe for an installed copy). Downloads use HTTPS, verify "
        "SHA-256 when GitHub provides a digest, and are never executed automatically; a token env var supports "
        "private repositories.",
        "Sites: a new '站台' tab with 13 bookmarks verified on 2026-10-23 (add/edit/delete, copy address, read-only "
        "TCP check). WSS and Telnet sites can be opened in the built-in terminal; SSH entries remain bookmarks.",
        "Telnet: the transport now supports telnet:// URLs through QTcpSocket, with IAC negotiation replies, the same "
        "Big5 screen and a plaintext warning. The assisted login still only sends credentials to ws.ptt.cc.",
        "Packaging: --archive now also writes a portable ZIP (the update asset) alongside the LZMA2 7z.",
    ]),
    ("0.7.2", "2026/10/23", [
        "Article fetch: every successful fetch starts a fresh article context. It detaches the previous draft, clears "
        "personal notes, the opened-draft signature snapshot, preview/manual state and the confirmation/typing "
        "checkboxes, so a second pasted URL no longer carries data from the first article.",
        "Article tab: new '清除全部欄位' button clears all fields, the preview and transient state after confirmation; "
        "saved drafts are kept.",
        "Signatures: choosing an entry from the drop-down now clears the opened draft's signature snapshot and applies "
        "the new choice immediately; previously the snapshot silently kept the old signature.",
        "Settings: new '套用' button re-applies and saves all current settings and shows a success dialog.",
        "Links: every detected hyperlink is underlined, not only the hovered one; hover still thickens it.",
        "Image auto-open: enabling the option processes images already on screen; images seen during typing or assisted "
        "login are no longer marked as handled forever — they are evaluated again when the run/login finishes.",
    ]),
    ("0.7.1", "2026/10/23", [
        "Paste: while a chunked paste is running, the article title/body input buttons, login and 'go to board' are "
        "disabled; their direct handlers and preflight refuse with a status-bar reason. Everything is restored when "
        "the paste ends (login still follows the connection state).",
        "Packaging: make_portable --onefile adds a diagnostic single-file build (onedir remains the default). "
        "PyInstaller filters keep plugins/platforms/qwindows.dll and plugins/tls while keeping only one copy of each "
        "OpenSSL DLL; --verify checks the platform and TLS files, and --archive falls back to ZIP when 7-Zip is absent.",
        "Packaging: the Inno Setup script deletes the old _internal folder on upgrade. LICENSE now explicitly allows "
        "modifying/reverse-engineering LGPL Qt components and states that the document is not legal advice.",
    ]),
    ("0.7.0", "2026/10/23", [
        "Release: the portable package is now an onedir folder instead of a onefile EXE; Qt/PySide6 DLLs stay as "
        "separate replaceable files. Unused Qt components (Quick/QML/Pdf/OpenGL/Svg, translations and image-format "
        "plugins) are removed from the collected files; the unpacked package is about 77 MB and the LZMA2 7z about 22 MB.",
        "Release: added an Inno Setup 6 script (LZMA2, per-user install, user config/logs/data preserved), plus "
        "make_portable --archive and --installer steps; the package now ships LICENSE, THIRD_PARTY_NOTICES.md, "
        "licenses/ and a user-facing README.txt.",
        "Licensing: proprietary LICENSE and third-party notices covering Qt/PySide6 (LGPL-3.0), requests, beautifulsoup4, "
        "lxml, charset-normalizer, Python and PyInstaller; the folder layout keeps Qt replaceable.",
        "Settings: optional sponsorship block, hidden unless SPONSOR_URL in src/version.py is a valid http/https URL; "
        "the default browser is opened only when the user clicks the button.",
    ]),
    ("0.6.7", "2026/10/23", [
        "Terminal: mouse selection by cell (drag, double-click word, triple-click line, optional Alt rectangle), with "
        "double-width characters never split; selected text is drawn with inverted colours. A single click, a screen "
        "update or a key sent to the BBS clears the selection; dragging from a link selects instead of opening it.",
        "Terminal copy: Ctrl+Shift+C or the right-click menu copies the selection (trailing spaces removed per line, "
        "lines joined with newlines), with 'select whole screen' and 'copy whole screen' in the same menu. Copy never "
        "sends bytes, and Ctrl+C without Shift still sends 0x03.",
        "Terminal paste: Ctrl+Shift+V or the right-click menu; blocked with a status-bar reason when offline or while "
        "automatic typing / assisted login holds the terminal. Only strict cp950 text is accepted (no partial paste); "
        "controls are removed, tabs become four spaces and line breaks become CR. More than one line or 200 characters "
        "shows a preview; more than 5000 characters is refused. Text is sent in 100-byte chunks on the article typer's "
        "rhythm, and a disconnect or a lock stops it without retry, reporting how much was sent. Ctrl+V still sends 0x16.",
    ]),
    ("0.6.6", "2026/10/23", [
        "Links/security: image auto-open now requires https and a known image host (exact host or subdomain); "
        "extension-only URLs are never auto-opened. .svg is excluded, and IP, localhost and private/loopback hosts are "
        "rejected without DNS lookups. Manual link clicks are unchanged.",
        "Links: when the per-screen or per-minute auto-open limit skips images, the status bar shows one notice per "
        "screen with the number skipped; the notice is not repeated for the same screen.",
    ]),
    ("0.6.5", "2026/10/23", [
        "Links: detect single-row http/https URLs on the terminal grid (correct cell positions for Chinese "
        "double-width text); wrapped URLs are deliberately not guessed. Other schemes and URLs with userinfo are rejected.",
        "Links: hovering underlines the URL and shows a hand cursor; a click opens the browser only when the pointer is "
        "released without dragging. Link clicks never send bytes to the BBS. Browser selection supports system, Chrome, "
        "Edge, Firefox or a custom executable, always passed the URL as one argument without a shell.",
        "Links: optional image-link auto-open (default off) with an IP warning; once per URL per connection, at most one "
        "per screen update and three per rolling minute; disabled while automatic typing or assisted login is active "
        "(manual clicks still work). Invalid settings fall back to safe defaults.",
    ]),
    ("0.6.4", "2026/10/23", [
        "UI: terminal palette is now a separate option (always dark / follow theme; default always dark), applied live "
        "and persisted as ui.terminal_palette; missing or invalid values fall back to dark",
        "UI: dragging the article splitter updates only the in-memory width and writes the setting once about 500 ms after "
        "dragging stops (and on close), instead of writing on every splitterMoved event",
        "UI: the article-panel shortcut is F12, so Ctrl+Shift+A is no longer intercepted and reaches the terminal as 0x01",
    ]),
    ("0.6.3", "2026/10/23", [
        "UI: the terminal and the article panel now share one page in a draggable splitter; the article panel has "
        "'擷取與欄位' / '預覽與輸入' sub-tabs, a collapse button and Ctrl+Shift+A, remembers its width and collapsed state, "
        "and is collapsed by default on screens up to 800 px high",
        "UI: removed the message log and hint below the terminal; notices go to the status bar and critical save/typing-state "
        "errors also use a dialog; F11 toggles full screen from the View menu (Esc is still sent to the terminal)",
        "Themes: light / dark / follow-system (default), applied live and persisted; a separate light ANSI palette keeps the "
        "terminal readable; status and field colours follow the theme",
        "UI: opening a draft switches to the merged page, expands the panel and selects the preview sub-tab; the signature "
        "snapshot notice is visible above the sub-tabs; the article panel uses session/typer accessors ready for stage 2",
    ]),
    ("0.6.2", "2026/10/16", [
        "Security: robots.txt redirects get the same per-hop SSRF checks; endpoints must be wss:// (ws:// only for loopback testing), the "
        "assisted login only sends credentials to ws.ptt.cc; WebSocket frame/message size limits; CSI sequence length and repeat-count limits",
        "Typing: 'started' must be durably saved before the first byte is sent; every title chunk re-checks the title prompt; partial/"
        "incomplete bodies need a confirmation; failures to save the final state are reported",
        "Robustness: absurdly nested JSON-LD, corrupt font-size setting, IME control characters, folder-creation failure at startup, "
        "database backup before an upgrade, WebSocket socket cleanup in one place",
        "Fetch: only text/html and application/xhtml+xml are accepted (no SVG / feeds); User-Agent carries the real version; "
        "profile lookup uses the longest domain suffix",
    ]),
    ("0.6.1", "2026/10/16", [
        "Fetch: redirects are followed by the program hop by hop; every hop is checked for scheme, user:password@ and for loopback / LAN / "
        "metadata addresses (SSRF guard), robots.txt and request spacing are re-applied when the host changes; ignoring robots no longer "
        "requests robots.txt; robots.txt size is limited",
        "Title: an article title that already starts with a [category] is not prefixed with [新聞] again",
        "Login input: control characters and over-long values are refused (nothing is sent); screen de-duplication uses SHA-256",
        "Database: busy timeout for a second instance, literal % and _ in draft search; connection: PTT proxy status line split across frames, "
        "text frames ignored (PTT sends binary only); terminal: 256/true-colour SGR skipped, cursor repaint on focus change, IME send check",
        "Cleanup: fetch failure detail is logged, lint warnings fixed",
    ]),
    ("0.6.0", "2026/10/16", [
        "Drafts keep a snapshot of the signature text they were saved with (database schema v2, migrated automatically); opening a draft "
        "shows it with a 'use current signature' button",
        "Terminal keyboard / wheel / key bar are paused while automatic typing or the assisted login runs",
        "Connection: cancelling while connecting can no longer be undone by a late 'connected' signal; signals of replaced sockets are ignored",
        "Fetch: URLs with user:password@ are refused; a connection drop while downloading is reported as a fetch error; hostname only in logs",
        "Parser: no module-level / function-attribute state (time-zone note and truncation flag are per parse)",
        "Settings JSON that is corrupt or has an unexpected shape no longer crashes startup; database init errors are StorageError and the "
        "connection is always closed; startup errors show a dialog and unhandled exceptions are logged",
        "Typing finished message now says the data was sent, not that the server confirmed it; key bar checkbox and draft recovery order fixed",
        "requirements.txt added; README updated",
    ]),
    ("0.5.4", "2026/10/16", [
        "Fix: check() no longer crashes on a ' -- ' line when a signature is used",
        "Fix: copy / check / typing always use a freshly rebuilt preview (no stale text within the 350 ms refresh delay)",
        "New: unsaved-changes prompt (save / discard / cancel) before new draft, opening a draft, fetching and closing",
        "Fix: typing session stays bound to its own draft; draft switching is blocked while typing; 'allow non-empty' resets after each run",
        "Fix: typing a missing draft shows an error instead of raising",
        "Cleanup: ESC bytes written as escapes, 'go to board' sent as one frame, no hard-coded developer path for the login helper, "
        "broader log redaction (quoted dict/list forms), fetch caches guarded by a lock, one HTML parse less",
    ]),
    ("0.5.3", "2026/10/16", [
        "Terminal: new 'stretch to fill' option (terminal bar and settings) that stretches the characters so the screen fills the whole "
        "area with no black margin; off by default (aspect-preserving, centred)",
    ]),
    ("0.5.2", "2026/10/16", [
        "Desktop / laptop adaptation: on-screen key bar (Esc, arrows, PgUp/PgDn, Home/End; shown by default on laptops, switchable in "
        "settings), touchpad/mouse-wheel scrolling in the terminal, compact layout on screens up to 800 px high, fractional DPI "
        "scaling (125% / 150%) rendered crisp",
    ]),
    ("0.5.1", "2026/10/16", [
        "PTT login helper (separate program) can be started from the settings tab and the tray menu; path is configurable; nothing is shared",
    ]),
    ("0.5.0", "2026/10/16", [
        "System tray: settings to minimize / close to the tray icon (right-click menu: show, exit); new tray icon that turns green "
        "when connected and grey when not",
        "New application icon (EXE and window)",
        "Adapts to the device: window size is limited to the screen, last size/position is restored (clamped if the screen "
        "changed), terminal re-fits when moved to another monitor or DPI",
    ]),
    ("0.4.1", "2026/10/16", [
        "Terminal: characters no longer spread out on wide windows (glyph aspect kept, at most 1.25x wide, rest is an even black margin); "
        "block / shade / triangle / box-drawing characters are drawn geometrically so ASCII art fills its cells exactly",
    ]),
    ("0.4.0", "2026/10/16", [
        "Boards: choose the target board (preset popular boards or any typed board id), save boards as favorites (starred, listed first), "
        "board is stored in the draft; optional 'go to board' button sends s + board id + Enter from the main menu (never posts)",
    ]),
    ("0.3.2", "2026/10/16", [
        "App icon: new icon applied to the EXE file and the window (assets/icon.ico, regenerate with tools/make_icon.py)",
    ]),
    ("0.3.1", "2026/10/16", [
        "Fonts: one-click button to select the installed Hua-Kang Yuan Medium font (DFYuanMedium-B5) in the terminal bar and the settings tab",
    ]),
    ("0.3.0", "2026/10/16", [
        "Signatures: up to 10 saved signatures, picked from a drop-down, each with a name; edit, save, add and delete in the app; "
        "the old single signature becomes entry 1 automatically",
    ]),
    ("0.2.1", "2026/10/16", [
        "Fix: media source and reporter were often empty -- media source now falls back to meta publisher, a known-host table, the title "
        "suffix and finally the domain (marked as inferred); reporter now also comes from author elements in the page and from more "
        "byline layouts (label/name/bar, name|role, place + date wire line, photo credit); labels such as the editor/translator prefix "
        "and trailing section words are removed from author names; organisation names are still never used as a reporter",
        "Fix: article bodies were lost on pages whose container class merely contains a word like 'promoted', and on pages without "
        "<article>/<p> tags (CSS-in-JS class names) -- noise filtering is token based and never removes the main content; "
        "paragraph-dense blocks are now body candidates",
    ]),
    ("0.2.0", "2026/10/16", [
        "Fix: Big5 characters split by a colour escape (lead byte, ESC[..m, trail byte) are decoded as one character -- "
        "the PTT login art and any coloured block graphics no longer show stray letters and question marks",
        "Terminal: font family / size settings (settings tab and a bar under the terminal), live apply, saved locally",
        "Terminal: fit mode -- the 80x24 grid fills the window and the font size follows the window size (default on)",
        "Terminal: cell width derived from the Chinese glyph; ASCII glyphs wider than a cell are squeezed, not overlapped",
        "Main window: freely resizable (minimum 760x560)",
        "Packaging: versioned output folders (dist/PTTAutoPost-<version>-portable) so a running copy never blocks a build",
    ]),
    ("0.1.0", "2026/10/15", [
        "First usable version: WSS terminal, article extraction, drafts + global signature, typing into PTT (never submits), portable EXE",
    ]),
]
