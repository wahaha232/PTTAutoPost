"""Detect http/https URLs on an emulated PTT screen.

Only a single screen row is considered: a URL wrapped by the terminal is not joined or guessed.  Cell ranges are
kept in screen columns so the UI can underline/hit-test Chinese double-width text correctly.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import urlparse

from .terminal.screen import WIDE2

_URL_RE = re.compile(r"(?i)(?<![A-Za-z0-9])https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_TRAILING = ".,;:!?，。；：！？、\"'」』】》〉)]}"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}
_IMAGE_EXTENSIONS = IMAGE_EXTENSIONS          # kept for internal callers
_IMAGE_HOSTS = (
    "imgur.com", "i.imgur.com", "m.imgur.com", "imgbox.com", "i.ibb.co", "ibb.co",
    "gyazo.com", "puu.sh", "flic.kr", "postimg.cc", "i.postimg.cc", "imageshack.us",
)


@dataclass(frozen=True)
class Link:
    url: str
    row: int
    start_col: int
    end_col: int                 # exclusive

    def contains(self, row: int, col: int) -> bool:
        return row == self.row and self.start_col <= col < self.end_col


def validate_http_url(url: str) -> bool:
    """Only plain http/https URLs with a host and no credentials are allowed."""
    if not url or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in url):
        return False
    try:
        p = urlparse(url)
        host = p.hostname
    except ValueError:
        return False
    if p.scheme.lower() not in ("http", "https") or not host:
        return False
    if p.username or p.password:
        return False
    return True


def _trim(url: str) -> str:
    """Drop trailing punctuation; a ")" only when it has no matching "(" in the URL (keeps Foo_(bar))."""
    while url and url[-1] in _TRAILING:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        url = url[:-1]
    return url


def _known_image_host(host: str) -> bool:
    return host_matches(host, _IMAGE_HOSTS)


def _private_host(host: str) -> bool:
    """String-only check; never performs DNS resolution."""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not ip.is_global


def host_matches(host: str, domains: tuple[str, ...] | list[str]) -> bool:
    """Exact host or a subdomain; never a suffix such as imgur.com.evil.example."""
    h = (host or "").lower().rstrip(".")
    return bool(h) and any(h == d or h.endswith("." + d) for d in domains)


def hostname_of(url: str) -> str:
    """Lower-case host without a trailing dot, or "" when the URL cannot be parsed."""
    try:
        return (urlparse(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def origin_of(url: str) -> str:
    """Scheme + host origin (no userinfo), or "" when the URL cannot be parsed."""
    try:
        p = urlparse(url)
    except ValueError:
        return ""
    return f"{p.scheme}://{p.netloc.rpartition('@')[2]}/"


def image_suffix(url: str) -> str:
    """Lower-case path suffix (including the dot), or "" when the URL cannot be parsed."""
    try:
        return PurePosixPath(urlparse(url).path).suffix.lower()
    except ValueError:
        return ""


def is_svg_url(url: str) -> bool:
    return image_suffix(url) == ".svg"


def public_https_host(url: str) -> str | None:
    """The lower-case host when `url` is a public https URL, else None.

    This is the one place that combines validate_http_url(), the https-only rule and the
    string-only private/loopback rejection used by image links, shorteners and uploads.
    """
    if not validate_http_url(url):
        return None
    try:
        p = urlparse(url)
    except ValueError:
        return None
    if p.scheme.lower() != "https":
        return None
    host = (p.hostname or "").lower().rstrip(".")
    if not host or _private_host(host):
        return None
    return host


def make_pinned_session(url: str, *, session_factory=None, mount=None, pin=None):
    """A requests Session with DNS pinning applied to `url`.

    Callers that test or specialise the HTTP layer can inject `session_factory`, `mount` and
    `pin`; by default the shared parsers.fetch pinning implementation is used.
    """
    import requests

    if session_factory is None:
        session_factory = requests.Session
    if mount is None or pin is None:
        from .parsers.fetch import _mount_pinning, _pin_session
        mount = mount or _mount_pinning
        pin = pin or _pin_session
    sess = session_factory()
    try:
        mount(sess)
        pin(sess, url)
    except Exception:
        sess.close()
        raise
    return sess


def is_image_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    host = (p.hostname or "").lower().rstrip(".")
    if not host:
        return False
    if _known_image_host(host):
        return True
    return image_suffix(url) in _IMAGE_EXTENSIONS


def is_auto_open_image_url(url: str) -> bool:
    """Auto-open https image links on a known image host or with a known image extension."""
    host = public_https_host(url)
    if host is None or is_svg_url(url):
        return False
    return _known_image_host(host) or image_suffix(url) in _IMAGE_EXTENSIONS


def is_article_image_url(url: str) -> bool:
    """An https image URL taken from the article itself (any public host, still no SVG)."""
    host = public_https_host(url)
    return host is not None and not is_svg_url(url)



def _row_cells(screen, y: int) -> tuple[str, list[tuple[int, int]]]:
    """(text, [(start_col, width), ...]) with one entry per visible character."""
    chars: list[str] = []
    spans: list[tuple[int, int]] = []
    row = screen.grid[y]
    for x, cell in enumerate(row):
        if cell[3] & WIDE2:       # trailing half of a double-width character
            continue
        width = 2 if x + 1 < len(row) and row[x + 1][3] & WIDE2 else 1
        chars.append(cell[0])
        spans.append((x, width))
    return "".join(chars), spans


def find_links(screen) -> list[Link]:
    """Return links visible on single rows; wrapped URLs are deliberately not joined."""
    found: list[Link] = []
    for y in range(screen.rows):
        text, spans = _row_cells(screen, y)
        for m in _URL_RE.finditer(text):
            url = _trim(m.group(0))
            if not validate_http_url(url):
                continue
            start = spans[m.start()][0]
            end_x, end_w = spans[m.start() + len(url) - 1]
            found.append(Link(url=url, row=y, start_col=start, end_col=end_x + end_w))
    return found


_URL_RUN = re.compile(r"(?i)[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")


def find_image_links(screen, limit: int = 16) -> list[Link]:
    """Image URLs visible on a PTT screen with the terminal position of their last segment.

    Only https image links (known image hosts or an image suffix) are returned. A URL
    wrapped by the terminal is joined; the returned Link points at the last row segment
    so the UI can draw the preview directly under that link.
    """
    rows = [_row_cells(screen, y) for y in range(screen.rows)]
    texts = [text.rstrip() for text, _spans in rows]
    found: list[Link] = []

    def has_extension(url: str) -> bool:
        return image_suffix(url) in _IMAGE_EXTENSIONS

    def add(url: str, row: int, start: int, end: int) -> None:
        url = _trim(url)
        if (url and len(found) < limit and is_auto_open_image_url(url)
                and all(link.url != url for link in found)):
            found.append(Link(url=url, row=row, start_col=start, end_col=end))

    def span_for(spans: list[tuple[int, int]], start: int, end: int) -> tuple[int, int]:
        return spans[start][0], spans[end - 1][0] + spans[end - 1][1]

    for y, text in enumerate(texts):
        if not text:
            continue
        spans = rows[y][1]
        for m in _URL_RE.finditer(text):
            base = _trim(m.group(0))
            start_col, end_col = span_for(spans, m.start(), m.end())
            # Only a URL that fills the whole 80-column row can have been split by wrapping;
            # a URL ending a shorter line is complete.
            if m.end() != len(text) or len(text) < screen.cols:
                add(base, y, start_col, end_col)
                continue
            if has_extension(base) and is_auto_open_image_url(base):
                add(base, y, start_col, end_col)          # a complete image URL that happens to end at the edge
                continue
            parts = [m.group(0)]
            best: tuple[str, int, int, int] | None = None
            continued = False
            for yy in range(y + 1, min(y + 4, len(texts))):
                nxt = texts[yy]
                run = _URL_RUN.match(nxt) if nxt and not nxt[0].isspace() else None
                if run is None:
                    break
                continued = True
                parts.append(run.group(0))
                joined = _trim("".join(parts))
                if has_extension(joined) and is_auto_open_image_url(joined):
                    rstart, rend = span_for(rows[yy][1], run.start(), run.end())
                    best = (joined, yy, rstart, rend)
                    break
                # Only keep joining when this row is itself full: a short row means the URL
                # ended there and the next line is unrelated text.
                if run.end() < len(nxt) or len(nxt) < screen.cols:
                    break
            if best is not None:
                add(*best)
            elif not continued:
                add(base, y, start_col, end_col)
    return found


def find_image_urls(screen, limit: int = 16) -> list[str]:
    """Image URLs visible on a PTT screen, joining a URL that terminal wrapping split across rows."""
    return [link.url for link in find_image_links(screen, limit)]
