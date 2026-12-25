"""RSS / Atom news sources: parsing, keyword match and draft data. No network, no Qt, nothing PTT-related."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from lxml import etree

from .errors import FetchError
from .parsers.extract import INFERRED, ParseResult

DEFAULT_SOURCES = [
    {"url": "https://feeds.feedburner.com/rsscna/politics", "keywords": "", "board": ""},
    {"url": "https://news.ltn.com.tw/rss/all.xml", "keywords": "", "board": ""},
    {"url": "https://feeds.bbci.co.uk/sport/football/rss.xml", "keywords": "", "board": ""},
]
_TRACKING = re.compile(r"^(?:utm_\w+|at_medium|at_campaign)=", re.I)


@dataclass(frozen=True)
class Item:
    title: str
    link: str
    summary: str


def clean_link(url: str) -> str:
    """Drop the tracking parameters feeds append, so the posted URL equals the one a reader would copy."""
    p = urlsplit(url.strip())
    query = "&".join(q for q in p.query.split("&") if q and not _TRACKING.match(q))
    return urlunsplit((p.scheme, p.netloc, p.path, query, p.fragment))


def _local(el) -> str:
    return etree.QName(el).localname.lower() if isinstance(el.tag, str) else ""


def parse_feed(text: str) -> list[Item]:
    """Items in feed order (newest first by convention); entries without an http(s) link are skipped."""
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text.lstrip("\ufeff"))      # already decoded: the declared encoding is stale
    # feeds are untrusted: no entity expansion, no DTD / network access
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(text.encode("utf-8", "replace"), parser)
    except etree.XMLSyntaxError:
        root = None
    if root is None or _local(root) not in ("rss", "feed", "rdf"):
        raise FetchError("這個網址不是 RSS／Atom 來源。", "feed")
    items = []
    for el in root.iter():
        if _local(el) not in ("item", "entry"):
            continue
        title = link = summary = ""
        for c in el:
            name, value = _local(c), "".join(c.itertext()).strip() if isinstance(c.tag, str) else ""
            if name == "title" and not title:
                title = value
            elif name == "link" and not link and c.get("rel", "alternate") == "alternate":
                link = value or c.get("href", "").strip()
            elif name in ("description", "summary") and not summary:
                summary = re.sub(r"<[^>]+>", " ", value)
        try:
            link = clean_link(link)
        except ValueError:                                # malformed URL such as "http://[bad"
            continue
        if link.startswith(("http://", "https://")):
            items.append(Item(title, link, summary))
    return items


def matches(item: Item, keywords: str) -> bool:
    """Any keyword (separated by commas or 、) in the title or summary; no keywords = everything."""
    words = [w.strip().casefold() for w in re.split(r"[,，、;；]", keywords) if w.strip()]
    text = f"{item.title}\n{item.summary}".casefold()
    return not words or any(w in text for w in words)


def post_title(title: str) -> str:
    """Post title for a news title; shared with the manual 擷取 button so both give the same post."""
    return "" if not title else title if title.lstrip().startswith("[") else "[新聞] " + title


def draft_data(res: ParseResult, item: Item, board: str, use_signature: bool) -> dict:
    """The same draft a manual 擷取 + 儲存 would produce (the post text itself is composed when it is opened)."""
    if not res.title.value and item.title:
        res.title.set(item.title, INFERRED, "feed")
    data, states = {}, {}
    for name in ("title", "site", "author", "published", "url", "body"):
        f = getattr(res, name)
        data[name] = f.value or ""
        states[name] = f.status if f.value else "missing"
    data["post_title"] = post_title(data["title"])
    states["post_title"] = "edited" if data["title"] else "missing"
    data.update(board=board, use_signature=use_signature, parse_status=res.status, body_status=res.body_status,
                field_states=",".join(f"{k}={v}" for k, v in states.items()))
    return data
