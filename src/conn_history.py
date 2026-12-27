"""Recently connected BBS endpoints (addresses only, never accounts or passwords)."""
from __future__ import annotations

import json

from .net.client import endpoint_problem

SETTING_KEY = "connect.history"
MAX_ENTRIES = 10
OPEN_KEY = "connect.open_stations"      # stations open when the program was closed
MAX_OPEN = 9


def _clean(urls) -> list[str]:
    out: list[str] = []
    for u in urls if isinstance(urls, list) else []:
        if isinstance(u, str) and u.strip() and endpoint_problem(u.strip()) is None and u.strip() not in out:
            out.append(u.strip())
    return out[:MAX_ENTRIES]


def parse(raw: str) -> list[str]:
    """Stored JSON -> list; anything malformed or no longer allowed is dropped instead of raising."""
    try:
        return _clean(json.loads(raw or "[]"))
    except (ValueError, TypeError):
        return []


def dump(urls: list[str]) -> str:
    return json.dumps(_clean(urls), ensure_ascii=False)


def parse_open(raw: str) -> list[dict]:
    """Stations to reopen: [{url, name}] in tab order (the same station may appear twice); bad entries are dropped."""
    try:
        items = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    return [{"url": i["url"], "name": str(i.get("name") or "")} for i in (items if isinstance(items, list) else [])
            if isinstance(i, dict) and isinstance(i.get("url"), str) and endpoint_problem(i["url"]) is None][:MAX_OPEN]


def add(urls: list[str], url: str) -> list[str]:
    """Move url to the front (most recent first), keep at most MAX_ENTRIES; refused endpoints are not recorded."""
    url = (url or "").strip()
    if not url or endpoint_problem(url) is not None:
        return _clean(urls)
    return _clean([url] + [u for u in urls if u != url])
