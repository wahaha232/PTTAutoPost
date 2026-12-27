"""Local SQLite storage: drafts, global signature, settings, event log. No credentials, ever."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..errors import StorageError
from ..sites import DEFAULT_SITES, normalize_site, validate_site
from ..logging_setup import get_logger
from ..paths import data_dir

log = get_logger("db")
SCHEMA_VERSION = 3
MAX_SIGNATURES = 10
MAX_EVENTS = 5000                  # debug trail rows kept (older ones are trimmed)

DRAFT_FIELDS = ("title", "post_title", "site", "author", "published", "url", "body", "notes", "board",
                "use_signature", "signature_text", "preview_override", "parse_status", "body_status", "field_states",
                "input_state", "reply_mode")
INPUT_STATES = ("none", "started", "done", "aborted")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    """SQLite access bound to the thread that creates it (the UI thread).

    Do not hand this connection to a QRunnable; open a separate connection there if
    background DB work becomes necessary.
    """

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else data_dir() / "pttpost.db"
        try:
            self.conn = sqlite3.connect(str(self.path))
        except sqlite3.Error as e:
            raise StorageError("無法開啟資料庫。", str(e)) from e
        try:
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute("PRAGMA busy_timeout=5000")           # a second instance waits instead of failing at once
            self.conn.execute("PRAGMA journal_mode=WAL")            # readers and writers no longer block each other
            self.conn.execute("PRAGMA synchronous=NORMAL")          # WAL + NORMAL: durable enough, far fewer fsync stalls
            self._migrate()
        except sqlite3.Error as e:                          # corrupt / read-only / disk full / bad schema
            self.conn.close()
            raise StorageError("資料庫無法初始化（檔案可能損毀、唯讀或磁碟空間不足）。", str(e)) from e
        except StorageError:
            self.conn.close()
            raise

    def close(self) -> None:
        self.conn.close()

    def backup_to(self, path: str | Path) -> Path:
        """Write a consistent online backup (including WAL data) to `path`."""
        target = Path(path)
        try:
            if target.resolve() == self.path.resolve():
                raise StorageError("備份路徑不可與目前資料庫相同。")
            target.parent.mkdir(parents=True, exist_ok=True)
            dest = sqlite3.connect(str(target))
            try:
                self.conn.backup(dest)
            finally:
                dest.close()
            return target
        except StorageError:
            raise
        except (sqlite3.Error, OSError) as e:
            raise StorageError("備份資料庫失敗（請確認目標資料夾可寫入）。", str(e)) from e

    def _migrate(self) -> None:
        v = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if v > SCHEMA_VERSION:
            raise StorageError("資料庫版本比程式新，請使用較新的程式版本。", f"db={v} app={SCHEMA_VERSION}")
        if 0 < v < SCHEMA_VERSION and self.path.is_file():       # keep a copy before touching an existing schema
            backup = self.path.with_name(f"{self.path.name}.bak-v{v}")
            try:
                # Connection.backup() takes a consistent snapshot including everything
                # still sitting in the -wal file; copying only the main file after
                # enabling WAL could silently miss recently committed drafts.
                dest = sqlite3.connect(str(backup))
                try:
                    self.conn.backup(dest)
                finally:
                    dest.close()
            except (sqlite3.Error, OSError) as e:
                raise StorageError("無法在升級資料庫前建立備份，已停止升級。", str(e)) from e
        if v < 1:
            with self.conn:
                self.conn.executescript("""
                CREATE TABLE drafts(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  title TEXT NOT NULL DEFAULT '', post_title TEXT NOT NULL DEFAULT '',
                  site TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '', published TEXT NOT NULL DEFAULT '',
                  url TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
                  board TEXT NOT NULL DEFAULT '', use_signature INTEGER NOT NULL DEFAULT 0,
                  preview_override TEXT, parse_status TEXT NOT NULL DEFAULT '', body_status TEXT NOT NULL DEFAULT '',
                  field_states TEXT NOT NULL DEFAULT '',
                  input_state TEXT NOT NULL DEFAULT 'none' CHECK(input_state IN ('none','started','done','aborted')),
                  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL,
                                    draft_id INTEGER, detail TEXT NOT NULL DEFAULT '');
                CREATE INDEX idx_drafts_updated ON drafts(updated_at DESC);
                PRAGMA user_version=1;""")
        if v < 2:                                    # draft keeps a snapshot of the signature text it was saved with
            with self.conn:
                self.conn.executescript("""
                ALTER TABLE drafts ADD COLUMN signature_text TEXT NOT NULL DEFAULT '';
                PRAGMA user_version=2;""")
        if v < 3:                                    # remember whether the draft was composed in reply mode
            with self.conn:
                self.conn.executescript("""
                ALTER TABLE drafts ADD COLUMN reply_mode INTEGER NOT NULL DEFAULT 0;
                PRAGMA user_version=3;""")
        # Additive table, so no version bump: an older program (e.g. after a rolled-back update) can still open the file.
        with self.conn:
            self.conn.execute("CREATE TABLE IF NOT EXISTS feed_items("
                              "url TEXT PRIMARY KEY, draft_id INTEGER NOT NULL, seen_at TEXT NOT NULL)")

    # ---------------------------------------------------------------- drafts
    def save_draft(self, data: dict, draft_id: int | None = None) -> int:
        vals = {k: data.get(k, "") for k in DRAFT_FIELDS
                if k not in ("use_signature", "reply_mode", "input_state", "preview_override")}
        vals["use_signature"] = 1 if data.get("use_signature") else 0
        vals["reply_mode"] = 1 if data.get("reply_mode") else 0
        vals["preview_override"] = data.get("preview_override") or None
        ts = now()
        try:
            with self.conn:
                if draft_id is None:
                    cols = list(vals) + ["created_at", "updated_at"]
                    cur = self.conn.execute(f"INSERT INTO drafts({','.join(cols)}) VALUES({','.join('?' * len(cols))})",  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query -- 欄位名來自固定的 DRAFT_FIELDS，值以 ? 參數化
                                            [*vals.values(), ts, ts])
                    return int(cur.lastrowid)
                sets = ",".join(f"{k}=?" for k in vals) + ",updated_at=?"
                cur = self.conn.execute(f"UPDATE drafts SET {sets} WHERE id=?", [*vals.values(), ts, draft_id])  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query -- 欄位名來自固定的 DRAFT_FIELDS，值以 ? 參數化
                if cur.rowcount == 0:
                    raise StorageError("找不到要更新的草稿。")
                return draft_id
        except sqlite3.Error as e:
            raise StorageError("儲存草稿失敗。", str(e)) from e

    def get_draft(self, draft_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
        return dict(r) if r else None

    def list_drafts(self, query: str = "") -> list[dict]:
        if query.strip():
            q = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")      # literal % and _
            like = f"%{q}%"
            rows = self.conn.execute(
                "SELECT * FROM drafts WHERE title LIKE ? ESCAPE '\\' OR post_title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\' "
                "OR notes LIKE ? ESCAPE '\\' OR site LIKE ? ESCAPE '\\' "
                "ORDER BY updated_at DESC, id DESC", (like,) * 5).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM drafts ORDER BY updated_at DESC, id DESC").fetchall()
        return [dict(r) for r in rows]

    def delete_draft(self, draft_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute("DELETE FROM drafts WHERE id=?", (draft_id,))
        return cur.rowcount > 0

    # ---------------------------------------------------------------- news feeds
    def save_feed_draft(self, link: str, data: dict) -> int:
        """Store a fetched article and remember its link, which outlives the draft (deleted news stays deleted)."""
        did = self.save_draft(data)
        try:
            with self.conn:
                self.conn.execute("INSERT OR REPLACE INTO feed_items(url,draft_id,seen_at) VALUES(?,?,?)", (link, did, now()))
        except sqlite3.Error as e:
            raise StorageError("記錄已抓取的新聞失敗。", str(e)) from e
        return did

    def known_article_urls(self) -> set[str]:
        """Links already fetched from a feed plus the URLs of all current drafts."""
        return {r[0] for r in self.conn.execute("SELECT url FROM feed_items UNION SELECT url FROM drafts WHERE url<>''")}

    def feed_draft_ids(self) -> set[int]:
        return {r[0] for r in self.conn.execute("SELECT draft_id FROM feed_items")}

    def delete_feed_drafts(self) -> int:
        """Delete every automatically fetched draft; their links stay known, so the same news is not fetched again."""
        with self.conn:
            return self.conn.execute("DELETE FROM drafts WHERE id IN (SELECT draft_id FROM feed_items)").rowcount

    def set_input_state(self, draft_id: int, state: str) -> None:
        if state not in INPUT_STATES:
            raise StorageError(f"未知的輸入狀態 {state}")
        with self.conn:
            self.conn.execute("UPDATE drafts SET input_state=?, updated_at=? WHERE id=?", (state, now(), draft_id))
        self.event("input_state", draft_id, state)

    def recover_interrupted_inputs(self) -> int:
        """A 'started' marker left over from a crash means the editor content is uncertain -> 'aborted'."""
        with self.conn:
            cur = self.conn.execute("UPDATE drafts SET input_state='aborted' WHERE input_state='started'")
        if cur.rowcount:
            self.event("recovery", None, f"{cur.rowcount} interrupted typing session(s) marked aborted")
        return cur.rowcount

    # ---------------------------------------------------------------- settings / signature
    def get_setting(self, key: str, default: str = "") -> str:
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                              (key, value))

    def _json_setting(self, key: str):
        """Parsed JSON of a setting, or None when missing / corrupt (logged, never raised)."""
        raw = self.get_setting(key, "")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            log.warning("setting %s is not valid JSON; ignored", key)
            return None

    def signatures(self) -> list[dict]:
        """Saved signatures [{name, text}], at most MAX_SIGNATURES. A pre-0.3 single signature becomes entry 1."""
        if self.get_setting("signature.list", ""):
            items = self._json_setting("signature.list")
            if not isinstance(items, list):
                log.warning("signature.list has an unexpected shape; ignored")
                return []
            out = [{"name": str(i.get("name", "")), "text": str(i.get("text", ""))} for i in items if isinstance(i, dict)]
            return out[:MAX_SIGNATURES]
        old = self.get_setting("signature.text", "")
        return [{"name": "簽名檔1", "text": old}] if old.strip() else []

    def _store_signatures(self, items: list[dict]) -> None:
        self.set_setting("signature.list", json.dumps(items, ensure_ascii=False))

    @property
    def active_signature_index(self) -> int:
        n = len(self.signatures())
        try:
            i = int(self.get_setting("signature.active", "0"))
        except ValueError:
            i = 0
        return i if 0 <= i < n else (0 if n else -1)

    def set_active_signature(self, index: int) -> None:
        self.set_setting("signature.active", str(index))

    def save_signature_entry(self, index: int, name: str, text: str) -> int:
        """Update entry `index`, or append when index < 0. Returns the entry index; ValueError when the 10 slots are full."""
        items = self.signatures()
        entry = {"name": name.strip() or f"簽名檔{(index if index >= 0 else len(items)) + 1}", "text": text}
        if 0 <= index < len(items):
            items[index] = entry
        else:
            if len(items) >= MAX_SIGNATURES:
                raise ValueError(f"簽名檔最多 {MAX_SIGNATURES} 則")
            items.append(entry)
            index = len(items) - 1
        self._store_signatures(items)
        self.set_active_signature(index)
        return index

    def delete_signature_entry(self, index: int) -> None:
        items = self.signatures()
        if 0 <= index < len(items):
            active = self.active_signature_index
            del items[index]
            self._store_signatures(items)
            # keep the user's choice: entries after the deleted one shift down by one
            if active > index:
                active -= 1
            elif active == index:
                active = min(index, len(items) - 1)
            self.set_active_signature(max(active, 0))

    def favorite_boards(self) -> list[str]:
        items = self._json_setting("boards.favorites")
        if not isinstance(items, list):
            return []
        out: list[str] = []
        for b in items:
            if isinstance(b, str) and 0 < len(b) <= 12 and b.lower() not in {o.lower() for o in out}:
                out.append(b)
        return out

    def set_board_favorite(self, board: str, on: bool) -> None:
        favs = [b for b in self.favorite_boards() if b.lower() != board.lower()]
        if on:
            favs.append(board)
        self.set_setting("boards.favorites", json.dumps(favs, ensure_ascii=False))

    def site_bookmarks(self) -> list[dict]:
        """Saved BBS sites; verified defaults are returned until the user edits the list."""
        raw = self.get_setting("sites.bookmarks", "")
        if not raw:
            return [dict(s) for s in DEFAULT_SITES]
        items = self._json_setting("sites.bookmarks")
        if not isinstance(items, list):
            log.warning("sites.bookmarks has an unexpected shape; using defaults")
            return [dict(s) for s in DEFAULT_SITES]
        out = []
        for item in items:
            if not isinstance(item, dict):
                continue
            site = normalize_site(item)
            if validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"]) is None:
                out.append(site)
        return out

    def save_site_bookmarks(self, items: list[dict]) -> None:
        clean = []
        for item in items:
            site = normalize_site(item)
            if validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], site["note"], site["user"]) is None:
                clean.append(site)
        self.set_setting("sites.bookmarks", json.dumps(clean, ensure_ascii=False))

    @property
    def signature(self) -> str:
        """Text of the active signature ('' when none saved)."""
        items, i = self.signatures(), self.active_signature_index
        return items[i]["text"] if i >= 0 else ""

    def set_signature(self, text: str) -> None:
        i = self.active_signature_index
        self.save_signature_entry(i, self.signatures()[i]["name"] if i >= 0 else "", text)

    # ---------------------------------------------------------------- events (debug trail; never secrets)
    def event(self, kind: str, draft_id: int | None, detail: str = "") -> None:
        try:
            with self.conn:
                cur = self.conn.execute("INSERT INTO events(ts,kind,draft_id,detail) VALUES(?,?,?,?)",
                                        (now(), kind, draft_id, detail[:500]))
                if cur.lastrowid and cur.lastrowid % 100 == 0:   # cheap periodic trim: keep the newest rows only
                    self.conn.execute("DELETE FROM events WHERE id <= ?", (cur.lastrowid - MAX_EVENTS,))
        except sqlite3.Error:  # pragma: no cover - the trail must never break the app
            log.warning("could not write event %s", kind)

    def events(self, limit: int = 100) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))]
