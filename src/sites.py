"""BBS site bookmarks: defaults verified on 2026-10-23, validation and a read-only TCP check.

The client connects over WSS, Telnet and SSH (the system OpenSSH client).  A failed initial
WSS connection to PTT/PTT2 switches to the matching SSH endpoint automatically.
"""
from __future__ import annotations

import re
import socket
import enum
from dataclasses import dataclass
from urllib.parse import urlparse

PROTOCOLS = ("wss", "telnet", "ssh")
PROTOCOL_LABELS = {"wss": "WSS（加密）", "telnet": "Telnet（明文）", "ssh": "SSH（加密）"}
VERIFIED = "2026-10-23"


class SiteStage(str, enum.Enum):
    UNTESTED = "未測試"
    TCP_OK = "TCP 可連線"
    HANDSHAKE_OK = "協定握手成功"
    BBS_SCREEN_OK = "BBS 畫面正常"
    LOGGED_IN = "已完成實際登入"


@dataclass(frozen=True)
class SiteCheck:
    stage: SiteStage
    ok: bool
    message: str
    detail: str = ""

DEFAULT_SITES = (
    {"name": "臺大批踢踢實業坊（PTT）", "protocol": "wss", "host": "ws.ptt.cc", "port": 443,
     "path": "/bbs", "note": f"{VERIFIED} TCP/TLS 有回應；實際登入未驗證"},
    {"name": "臺大批踢踢兔（PTT2）", "protocol": "wss", "host": "ws.ptt2.cc", "port": 443,
     "path": "/bbs", "note": f"{VERIFIED} TCP/TLS 有回應；以 Origin term.ptt2.cc 握手可收到登入畫面；實際登入未驗證"},
    {"name": "成大夢之大地", "protocol": "telnet", "host": "bbs.ccns.ncku.edu.tw", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "清華資工楓橋驛站", "protocol": "telnet", "host": "bbs.cs.nthu.edu.tw", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "臺灣電玩站 巴哈姆特", "protocol": "telnet", "host": "bbs.gamer.com.tw", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "紫丁香社區", "protocol": "telnet", "host": "lilacbbs.com", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "新水木清華", "protocol": "telnet", "host": "newsmth.net", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "臺大未來最舊小棧", "protocol": "telnet", "host": "ofo.tw", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連"},
    {"name": "華年小集", "protocol": "telnet", "host": "138.197.204.42", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連（pttbbs 測試／新站）"},
    {"name": "網際新世界", "protocol": "telnet", "host": "209.141.35.127", "port": 23,
     "path": "", "note": f"{VERIFIED} TCP 可連；3 秒內無 banner"},
    {"name": "交大淒美燈塔", "protocol": "ssh", "host": "43.224.33.158", "port": 22,
     "path": "", "user": "bbs", "note": f"{VERIFIED} SSH 可連；BBS 入口待確認"},
    {"name": "中山七月七日晴", "protocol": "ssh", "host": "77bbs.com", "port": 22,
     "path": "", "user": "bbs", "note": f"{VERIFIED} SSH 可連；BBS 入口待確認"},
    {"name": "臺大資管鳴蟬", "protocol": "ssh", "host": "bbs.im.ntu.edu.tw", "port": 22,
     "path": "", "user": "bbs", "note": f"{VERIFIED} SSH 可連；BBS 入口待確認"},
)

_HOST_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|[0-9A-Fa-f:]+")
_USER_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def site_address(site: dict) -> str:
    host, port = site.get("host", ""), int(site.get("port") or 0)
    if ":" in host and not host.startswith("["):         # bare IPv6 literal
        host = f"[{host}]"
    proto = site.get("protocol", "")
    if proto == "wss":
        path = site.get("path") or "/bbs"
        return f"wss://{host}:{port}{path}" if port != 443 else f"wss://{host}{path}"
    if proto == "ssh":
        user = str(site.get("user") or "").strip()
        auth = f"{user}@" if user else ""
        return f"ssh://{auth}{host}:{port}"
    return f"{proto}://{host}:{port}"


def validate_site(name: str, protocol: str, host: str, port: int, path: str = "", note: str = "",
                  user: str = "") -> str | None:
    if not name.strip() or len(name.strip()) > 60:
        return "名稱需為 1～60 個字元。"
    if protocol not in PROTOCOLS:
        return "協定必須是 WSS、Telnet 或 SSH。"
    h = host.strip()
    if not h or h != host or not _HOST_RE.fullmatch(h):
        return "主機名稱不正確（不可含空白、帳密或斜線）。"
    try:
        port_ok = 1 <= int(port) <= 65535
    except (TypeError, ValueError):
        port_ok = False
    if not port_ok:
        return "連接埠需在 1～65535。"
    p = path.strip()
    if protocol == "wss":
        if p and not p.startswith("/"):
            return "WSS 路徑需以 / 開頭。"
        if any(c.isspace() for c in p):
            return "WSS 路徑不可含空白。"
    elif p:
        return "Telnet／SSH 不使用路徑。"
    u = str(user or "").strip()
    if protocol == "ssh" and u and not _USER_RE.fullmatch(u):
        return "SSH 帳號只能使用英文字母、數字、句點、底線與連字號（最多 64 字元）。"
    if protocol != "ssh" and u:
        return "只有 SSH 站台可以設定帳號。"
    if len(note) > 200:
        return "備註最多 200 個字元。"
    return None


def _port(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0                                          # validate_site() then rejects it


def normalize_site(site: dict) -> dict:
    return {"name": str(site.get("name", "")).strip(), "protocol": str(site.get("protocol", "")),
            "host": str(site.get("host", "")).strip(), "port": _port(site.get("port")),
            "path": str(site.get("path", "")).strip(), "note": str(site.get("note", "")).strip(),
            "user": str(site.get("user", "")).strip()}


def site_from_url(url: str, name: str) -> dict:
    """Bookmark for a connected endpoint; validate_site() decides whether it is acceptable."""
    p = urlparse(url)
    default_port = {"wss": 443, "telnet": 23, "ssh": 22}.get(p.scheme, 0)
    return normalize_site({"name": name[:60], "protocol": p.scheme, "host": p.hostname or "",
                           "port": p.port or default_port, "path": p.path if p.scheme == "wss" else "",
                           "user": p.username or ""})


def check_site_detailed(site: dict, timeout: float = 5) -> SiteCheck:
    """Read-only reachability check; only the TCP stage is ever claimed.

    A successful TCP connect says nothing about the BBS protocol handshake, the terminal
    screen or a real login, so those later stages are explicitly left untested here.
    """
    host, port = site.get("host", ""), _port(site.get("port"))
    protocol = str(site.get("protocol") or "BBS").upper()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return SiteCheck(
                SiteStage.TCP_OK, True,
                f"{SiteStage.TCP_OK.value}：TCP {host}:{port} 可連線；"
                f"尚未驗證 {protocol} 握手、BBS 畫面或實際登入（未送出任何登入資料）。",
            )
    except (OSError, UnicodeError, ValueError, OverflowError) as e:   # bad IDNA name / port also land here
        return SiteCheck(
            SiteStage.UNTESTED, False,
            f"{SiteStage.UNTESTED.value}：無法連線 {host}:{port}：{type(e).__name__}: {e}",
            f"{type(e).__name__}: {e}",
        )


def check_site(site: dict, timeout: float = 5) -> tuple[bool, str]:
    """Backward-compatible (ok, message) wrapper around check_site_detailed()."""
    result = check_site_detailed(site, timeout)
    return result.ok, result.message
