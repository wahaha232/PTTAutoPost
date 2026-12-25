"""Polite, bounded page fetching. Never logs in, never uses cookies, never works around walls."""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import requests
from urllib3.connection import HTTPConnection as _Urllib3HTTPConnection
from urllib3.connection import HTTPSConnection as _Urllib3HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError
from urllib3.poolmanager import PoolManager

from ..errors import FetchError, InputError
from ..logging_setup import get_logger
from ..version import __version__

log = get_logger("fetch")
USER_AGENT = f"PTTAutoPost/{__version__} (personal desktop tool; single GET per article; honest UA)"
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 15
MAX_REDIRECTS = 5
MAX_ROBOTS_BYTES = 512 * 1024
ROBOTS_OK_TTL = 3600                   # seconds a successful robots.txt decision stays cached
ROBOTS_FAIL_TTL = 60                   # a transient failure must not pin the host until restart
MAX_ROBOTS_CACHE = 128
ALLOW_PRIVATE_HOSTS = False            # tests / explicit override only: refuse loopback, LAN and metadata addresses
# IANA special-purpose ranges that older `ipaddress` versions still report as global
# (notably 192.0.0.0/24 before Python 3.13).  They must never be fetched.
_SPECIAL_USE = tuple(ipaddress.ip_network(n) for n in (
    "100.64.0.0/10", "192.0.0.0/24", "192.0.2.0/24", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32",
))
_RESTRICTED = {401: "需要登入", 402: "需要付費", 403: "存取被拒（可能是登入牆、付費牆或反爬機制）", 451: "因法律原因無法存取"}
# base URL -> (cached_at mono, parser | None, note)
_robots_cache: dict[str, tuple[float, urllib.robotparser.RobotFileParser | None, str]] = {}
_last_hit: dict[str, float] = {}
_lock = threading.Lock()                # FetchTask runs on pool threads: guard the shared caches

# --- DNS pinning -----------------------------------------------------------------
# The public-host check resolves a name before the request and requests would resolve
# it again.  A rebinding DNS server could answer "public" the first time and
# "127.0.0.1" the second.  Instead of patching the process-wide socket module, the
# fetch Session gets its own urllib3 transport whose connection class dials the
# validated IP while keeping the original host name for the Host header and TLS SNI.
class _PinnedConnectionMixin:
    _pinned_ip: tuple[str, ...] = ()

    def _new_conn(self):
        if not self._pinned_ip or getattr(self, "proxy", None):
            return super()._new_conn()
        original = self._dns_host
        last: Exception | None = None
        # Try every validated address in the system's order (e.g. IPv6 first, then IPv4), as an
        # unpinned connection would; only addresses that passed _resolve_public are ever dialled.
        for ip in self._pinned_ip:
            self._dns_host = ip                      # connect to the validated address
            try:
                return super()._new_conn()           # Host header / SNI still use self.host
            except (NewConnectionError, ConnectTimeoutError) as e:
                last = e
            finally:
                self._dns_host = original
        raise last  # type: ignore[misc]


class _PinnedHTTPConnection(_PinnedConnectionMixin, _Urllib3HTTPConnection):
    def __init__(self, *args, pinned_ip: tuple[str, ...] = (), **kwargs):
        self._pinned_ip = tuple(pinned_ip or ())
        super().__init__(*args, **kwargs)


class _PinnedHTTPSConnection(_PinnedConnectionMixin, _Urllib3HTTPSConnection):
    def __init__(self, *args, pinned_ip: tuple[str, ...] = (), **kwargs):
        self._pinned_ip = tuple(pinned_ip or ())
        super().__init__(*args, **kwargs)


class _PinnedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class _PinnedPoolManager(PoolManager):
    def __init__(self, *args, **kwargs):
        self.pinned: dict[str, tuple[str, ...]] = {}
        super().__init__(*args, **kwargs)
        # PoolManager assigns this instance attribute in __init__, so set it after.
        self.pool_classes_by_scheme = {"http": _PinnedHTTPPool, "https": _PinnedHTTPSPool}

    def _new_pool(self, scheme, host, port, request_context=None):
        ctx = dict(request_context or self.connection_pool_kw)
        ip = self.pinned.get((host or "").lower())
        if ip:
            ctx["pinned_ip"] = ip
        return super()._new_pool(scheme, host, port, ctx)


class _PinnedAdapter(requests.adapters.HTTPAdapter):
    """requests adapter whose pool can be told to connect to a specific IP."""

    def init_poolmanager(self, *args, **kwargs):
        self.poolmanager = _PinnedPoolManager(*args, **kwargs)

    def pin(self, host: str, ips: str | tuple[str, ...] | list[str]) -> None:
        if not isinstance(self.poolmanager, _PinnedPoolManager):
            return
        self.poolmanager.pinned[host.lower()] = (ips,) if isinstance(ips, str) else tuple(ips)
        self.poolmanager.clear()                     # never reuse a connection created before this pin


def _mount_pinning(sess: requests.Session) -> None:
    sess.trust_env = False                           # HTTP(S)_PROXY / .netrc must not bypass the pinned address
    adapter = _PinnedAdapter()
    sess.mount("http://", adapter)
    sess.mount("https://", adapter)


def _pin_session(sess: requests.Session, url: str) -> None:
    """Resolve once, refuse private targets, and pin the validated address on this session."""
    pinned = _resolve_public(url)
    if pinned is None:
        return
    host, addresses = pinned
    # Keep the system's RFC 6724 address order (IPv4 or IPv6) and pin every validated address,
    # so a dual-stack name still works when its first (often IPv6) address has no route.
    adapter = sess.get_adapter(url)
    if isinstance(adapter, _PinnedAdapter):
        adapter.pin(host, tuple(ip for _family, ip in addresses))


@dataclass
class Fetched:
    url: str
    final_url: str
    status: int
    content_type: str
    charset: str
    html: str
    size: int
    warnings: list[str] = field(default_factory=list)


def validate_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise InputError("請輸入網址。")
    if any(c in url for c in " \r\n\t"):
        raise InputError("網址不可含空白或換行。")
    try:
        p = urlparse(url)
        host = p.hostname
        _ = p.port                                   # raises ValueError for ":99999" / ":abc"
    except ValueError as e:
        raise InputError("網址格式錯誤。", str(e)) from e
    if p.scheme not in ("http", "https"):
        raise InputError(f"不支援的網址類型「{p.scheme or '無'}」，僅支援 http／https。")
    if not host:
        raise InputError("網址缺少主機名稱。")
    if p.username or p.password:
        raise InputError("網址不可包含帳號或密碼（user:password@ 形式）；請移除後再試。")
    return url


def _resolve_public(url: str) -> tuple[str, list[tuple[int, str]]] | None:
    """Resolve once and refuse loopback / private / link-local / reserved addresses.
    Returns (host, [(family, ip), ...]) for DNS pinning, or None when resolution is left
    to the HTTP layer (unresolvable name, or the explicit test override)."""
    if ALLOW_PRIVATE_HOSTS:
        return None
    host = urlparse(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        # Fail closed: returning without a pin would let requests resolve the name a
        # second time, which is exactly the rebinding window this check exists to close.
        raise FetchError("無法解析網址的主機名稱（DNS 查詢失敗），已停止。", str(e)) from e
    addresses: list[tuple[int, str]] = []
    for info in infos:
        try:
            addr = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            continue
        if addr.version == 6 and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped                  # ::ffff:127.0.0.1 is loopback
        if not addr.is_global or addr.is_multicast or any(addr in net for net in _SPECIAL_USE):
            raise FetchError("網址指向本機或內網位址，為避免誤觸內部服務，已拒絕。", f"{host} -> {addr}")
        if info[0] in (socket.AF_INET, socket.AF_INET6) and (info[0], str(addr)) not in addresses:
            addresses.append((info[0], str(addr)))
    if not addresses:
        raise FetchError("網址的主機名稱沒有可用的 IP 位址，已停止。", host)
    return host, addresses


def _robots_put(base: str, rp: urllib.robotparser.RobotFileParser | None, note: str) -> None:
    """Store a result with a timestamp, evicting expired then oldest entries at the cap."""
    now_mono = time.monotonic()
    with _lock:
        _robots_cache[base] = (now_mono, rp, note)
        if len(_robots_cache) > MAX_ROBOTS_CACHE:
            for key, (ts, cached_rp, _note) in list(_robots_cache.items()):
                ttl = ROBOTS_OK_TTL if cached_rp is not None else ROBOTS_FAIL_TTL
                if now_mono - ts >= ttl:
                    _robots_cache.pop(key, None)
            while len(_robots_cache) > MAX_ROBOTS_CACHE:
                oldest = min(_robots_cache, key=lambda k: _robots_cache[k][0])
                _robots_cache.pop(oldest, None)


def _robots(url: str, timeout: float) -> tuple[bool | None, str, float | None]:
    p = urlparse(url)
    base = f"{p.scheme}://{p.hostname}" + (f":{p.port}" if p.port else "")          # never userinfo
    now_mono = time.monotonic()
    with _lock:
        entry = _robots_cache.get(base)
        if entry is not None:
            cached_at, cached_rp, cached_note = entry
            ttl = ROBOTS_OK_TTL if cached_rp is not None else ROBOTS_FAIL_TTL
            if now_mono - cached_at >= ttl:
                entry = None
    if entry is None:
        rp, note = None, ""
        try:
            with requests.Session() as sess:                      # closes the urllib3 pool, not just the response
                _mount_pinning(sess)
                cur, hops = base + "/robots.txt", 0
                while True:                                       # same per-hop SSRF checks as the article itself
                    validate_url(cur)
                    _pin_session(sess, cur)
                    r = sess.get(cur, headers={"User-Agent": USER_AGENT}, timeout=min(timeout, 6),
                                 stream=True, allow_redirects=False)
                    loc = r.headers.get("Location") if r.status_code in (301, 302, 303, 307, 308) else None
                    if not loc:
                        break
                    r.close()
                    hops += 1
                    if hops > 3:
                        raise ValueError("too many robots.txt redirects")
                    cur = urljoin(cur, loc)
                    validate_url(cur)
                try:
                    if r.status_code == 200:
                        data, total = [], 0
                        for c in r.iter_content(16384):
                            total += len(c)
                            if total > MAX_ROBOTS_BYTES:
                                raise ValueError("robots.txt too large")
                            data.append(c)
                        rp = urllib.robotparser.RobotFileParser()
                        rp.parse(b"".join(data).decode("utf-8-sig", "replace").splitlines())
                    elif r.status_code >= 500:
                        note = f"無法確認 robots.txt（HTTP {r.status_code}）"
                finally:
                    r.close()
        except (requests.RequestException, ValueError, FetchError, InputError):
            note = "無法讀取 robots.txt"
        _robots_put(base, rp, note)
    else:
        _cached_at, rp, note = entry
    if rp is None:
        return None, note, None
    return rp.can_fetch(USER_AGENT, url), note, rp.crawl_delay(USER_AGENT)


def _wait(seconds: float, cancel: threading.Event | None) -> None:
    if seconds <= 0:
        return
    if cancel is None:
        time.sleep(seconds)
        return
    if cancel.wait(seconds):
        raise FetchError("已取消擷取。", "cancelled")


def _reserve_slot(host: str, interval: float) -> float:
    """Reserve the next request slot for `host` and return how long to wait.

    `_last_hit[host]` holds the next allowed monotonic time, not the previous request time.
    Holding the lock while reserving makes concurrent fetches queue in order (0, interval,
    2*interval, ...) instead of all sleeping for the same remaining delay.
    """
    with _lock:
        now = time.monotonic()
        next_at = max(now, _last_hit.get(host, 0.0))
        _last_hit[host] = next_at + interval
        return next_at - now


def _polite(url: str, timeout: float, ignore_robots: bool, min_interval: float, warnings: list[str], first: bool,
            cancel: threading.Event | None = None) -> None:
    """robots.txt + per-host request spacing for one hop (every hop, so redirects to another host obey them too)."""
    delay = None
    if not ignore_robots:
        allowed, note, delay = _robots(url, timeout)
        if note and note not in warnings:
            warnings.append(note)
        if allowed is False:
            where = "該網站" if first else "重新導向後的網站"
            raise FetchError(f"{where}的 robots.txt 不允許擷取此路徑（可勾選「忽略 robots」由您自行承擔後再試）。", "robots")
    pu = urlparse(url)
    host = (pu.hostname or "") + (f":{pu.port}" if pu.port else "")
    wait = _reserve_slot(host, max(min_interval, delay or 0))
    _wait(wait, cancel)                                    # obey the full Crawl-delay; never truncate it
    if cancel is not None and cancel.is_set():
        raise FetchError("已取消擷取。", "cancelled")


_CODEC_ALIASES = {"big5": "cp950", "big-5": "cp950", "x-big5": "cp950", "cn-big5": "cp950", "csbig5": "cp950"}
_UTF8_LABELS = {"utf-8", "utf8"}


def _charset_label(raw: str | None) -> str:
    return (raw or "").strip().strip("\"'").strip().lower()


def _decode(raw: bytes, header_charset: str | None, warnings: list[str]) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace"), "utf-8"
    cands = []
    if _charset_label(header_charset):
        cands.append(_charset_label(header_charset))
    m = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9_\-]+)", raw[:8192], re.I)
    if m:
        cands.append(_charset_label(m.group(1).decode("ascii", "ignore")))
    for cs in cands:
        codec = _CODEC_ALIASES.get(cs, cs)               # Big5 pages really use the cp950 superset
        try:
            return raw.decode(codec), cs
        except LookupError:
            continue
        except UnicodeDecodeError:
            if cs in _UTF8_LABELS:
                text = raw.decode("utf-8", "replace")
                if text.count("\ufffd") <= max(8, len(raw) // 2000):   # a few broken bytes: trust the declaration
                    warnings.append("網頁含有少數無效的 UTF-8 位元組，已以替代字元顯示。")
                    return text, cs
            continue
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(raw).best()
        if best is not None:
            warnings.append(f"網頁未宣告編碼，已自動偵測為 {best.encoding}（請確認文字無亂碼）。")
            return str(best), best.encoding
    except Exception:  # noqa: BLE001
        log.debug("charset detection failed", exc_info=True)
    warnings.append("編碼無法判定，以 UTF-8 解碼（可能有亂碼）。")
    return raw.decode("utf-8", "replace"), "utf-8?"


def _host_of(url: str) -> str:
    pu = urlparse(url)
    return (pu.hostname or "") + (f":{pu.port}" if pu.port else "")


def fetch(raw_url: str, timeout: float = TIMEOUT, max_bytes: int = MAX_BYTES,
          ignore_robots: bool = False, min_interval: float = 2.0,
          cancel: threading.Event | None = None, feed: bool = False) -> Fetched:
    url = validate_url(raw_url)
    warnings: list[str] = []
    host = _host_of(url)
    cur, hops = url, 0
    with requests.Session() as sess:                          # releases the urllib3 pool even on errors
        _mount_pinning(sess)
        sess.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                             "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.5"})
        while True:
            _pin_session(sess, cur)                            # validate + pin every hop before robots or the request
            _polite(cur, timeout, ignore_robots, min_interval, warnings, first=(hops == 0), cancel=cancel)
            if cancel is not None and cancel.is_set():
                raise FetchError("已取消擷取。", "cancelled")
            try:
                r = sess.get(cur, timeout=timeout, stream=True, allow_redirects=False)
            except requests.exceptions.Timeout as e:
                raise FetchError(f"連線逾時（{int(timeout)} 秒）。", str(e)) from e
            except requests.exceptions.SSLError as e:
                raise FetchError("SSL 憑證驗證失敗。", str(e)) from e
            except requests.RequestException as e:
                raise FetchError("無法連線到網站。", str(e)) from e
            loc = r.headers.get("Location") if r.status_code in (301, 302, 303, 307, 308) else None
            if not loc:
                break
            r.close()
            hops += 1
            if hops > MAX_REDIRECTS:
                raise FetchError("重新導向次數過多。", url)
            try:
                nxt = urljoin(cur, loc)
                validate_url(nxt)                             # scheme / userinfo / port / whitespace checks on every hop
            except InputError as e:
                raise FetchError("網站導向到不支援或不安全的網址。", e.message) from e
            except ValueError as e:                           # malformed Location, e.g. "http://[bad/"
                raise FetchError("網站導向到不支援或不安全的網址。", str(e)) from e
            if _host_of(nxt) != _host_of(cur):
                warnings.append(f"已重新導向到另一個網站：{_host_of(nxt)}")
            cur = nxt
        try:
            final = cur
            if urlparse(final).scheme not in ("http", "https"):
                raise FetchError("網站導向到不支援的網址類型。", final)
            if r.status_code in _RESTRICTED:
                raise FetchError(f"HTTP {r.status_code}：{_RESTRICTED[r.status_code]}。程式不會嘗試繞過限制。", "restricted")
            if r.status_code >= 400:
                raise FetchError(f"網站回應錯誤 HTTP {r.status_code}。", "http")
            ctype = r.headers.get("Content-Type", "")
            allowed = r"text/html|[/+]xml" if feed else r"text/html|application/xhtml\+xml"     # articles: not SVG / feeds / arbitrary XML
            if not re.search(allowed, ctype, re.I):
                raise FetchError(f"內容類型不是網頁（{ctype or '未知'}）。", "type")
            chunks, total = [], 0
            try:
                for c in r.iter_content(65536):
                    if cancel is not None and cancel.is_set():
                        raise FetchError("已取消擷取。", "cancelled")
                    total += len(c)
                    if total > max_bytes:
                        raise FetchError(f"網頁超過大小上限（{max_bytes // 1024 // 1024} MB）。", "size")
                    chunks.append(c)
            except requests.RequestException as e:             # connection dropped / bad chunked or compressed body mid-download
                raise FetchError("讀取網頁內容時連線中斷或內容無法解碼。", f"{type(e).__name__}: {e}") from e
            raw = b"".join(chunks)
            hc = re.search(r"charset\s*=\s*[\"']?([\w\-]+)", ctype, re.I)
            text, cs = _decode(raw, hc.group(1) if hc else None, warnings)
            log.info("fetched %s status=%s bytes=%d charset=%s", host, r.status_code, total, cs)
            return Fetched(url, final, r.status_code, ctype, cs, text, total, warnings)
        finally:
            r.close()
