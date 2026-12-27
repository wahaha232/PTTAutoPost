"""News sources (RSS / Atom, news sitemap, list page): parsing, keyword match and draft data. No network, no Qt, nothing PTT-related."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

from lxml import etree

from .errors import FetchError
from .parsers.extract import INFERRED, ParseResult

# Taiwanese media, football only. General sports feeds need keywords; words that also occur inside ordinary
# phrases (中超 in 比賽中超過, 足協 in 不足協助) are left out on purpose.
FOOTBALL = "足球,足總盃,世足,男足,女足,英超,西甲,德甲,義甲,法甲,歐冠,歐霸,歐國盃,梅西,C羅,-美式足球"
DEFAULT_SOURCES = [
    {"url": "https://www.sportsv.net/football/feed", "keywords": "", "board": ""},        # football category
    {"url": "https://news.ltn.com.tw/rss/sports.xml", "keywords": FOOTBALL, "board": ""},
    {"url": "https://feeds.feedburner.com/rsscna/sport", "keywords": FOOTBALL, "board": ""},
    {"url": "https://feeds.feedburner.com/ettoday/sport", "keywords": FOOTBALL, "board": ""},
    {"url": "https://www.ltsports.com.tw/rss-yahoo", "keywords": FOOTBALL, "board": ""},
    {"url": "https://tsna.com/tsna_xml/sitemaps/sitemap_news.xml", "keywords": FOOTBALL, "board": ""},
    {"url": "https://www.nownews.com/newsSitemap-daily.xml", "keywords": FOOTBALL, "board": ""},
    {"url": "https://www.chinatimes.com/sports/soccer/", "keywords": FOOTBALL, "board": ""},   # list page: no RSS
]
DAYS_BACK = 2             # today and the two calendar days before it
LEAD_CHARS = 200          # some feeds put the whole article in the summary, ending in unrelated section names
_TRACKING = re.compile(r"^(?:utm_\w+|at_medium|at_campaign)=", re.I)


@dataclass(frozen=True)
class Item:
    title: str
    link: str
    summary: str
    day: date | None = None           # local publication date


def _day(text: str) -> date | None:
    """Local calendar date of an ISO or RSS (RFC 822) time; None when missing or unreadable."""
    for parse in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            when = parse(text.strip())
            return (when.astimezone() if when.tzinfo else when).date()
        except (ValueError, TypeError, OverflowError, OSError):
            continue
    return None


def recent(item: Item, today: date) -> bool:
    """shortcut: undated news counts as recent, check the article's own date if a source without dates is added."""
    return item.day is None or item.day >= today - timedelta(days=DAYS_BACK)


def clean_link(url: str) -> str:
    """Drop the tracking parameters feeds append, so the posted URL equals the one a reader would copy."""
    p = urlsplit(url.strip())
    query = "&".join(q for q in p.query.split("&") if q and not _TRACKING.match(q))
    return urlunsplit((p.scheme, p.netloc, p.path, query, p.fragment))


def _local(el) -> str:
    return etree.QName(el).localname.lower() if isinstance(el.tag, str) else ""


def _list_page(root, base: str) -> list[Item]:
    """Headlines of a news list page: links inside h2-h4."""
    links = {}
    for a in root.xpath("//h2//a[@href] | //h3//a[@href] | //h4//a[@href]"):
        title = " ".join("".join(a.itertext()).split())
        try:
            link = clean_link(urljoin(base, a.get("href")))
        except ValueError:
            continue
        if title and link.startswith(("http://", "https://")):
            when = a.xpath("ancestor::*[self::h2 or self::h3 or self::h4][1]/following-sibling::*/descendant-or-self::time/@datetime")
            links.setdefault(link, Item(title, link, "", _day(when[0]) if when else None))
    return list(links.values())


def parse_feed(text: str, base: str = "") -> list[Item]:
    """Items in source order (newest first by convention); entries without an http(s) link are skipped."""
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text.lstrip("\ufeff"))      # already decoded: the declared encoding is stale
    # feeds are untrusted: no entity expansion, no DTD / network access
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(text.encode("utf-8", "replace"), parser)
    except etree.XMLSyntaxError:
        root = None
    if root is None or _local(root) not in ("rss", "feed", "rdf", "urlset"):
        page = etree.fromstring(text.encode("utf-8", "replace"), etree.HTMLParser(encoding="utf-8")) if text.strip() else None
        items = _list_page(page, base) if page is not None else []
        if not items:
            raise FetchError("這個網址不是 RSS／Atom 來源，也找不到新聞清單。", "feed")
        return items
    items = []
    for el in root.iter():
        kind = _local(el)
        if kind not in ("item", "entry", "url"):
            continue
        title = link = summary = published = updated = ""
        for c in el.iter() if kind == "url" else el:       # sitemap: the title sits inside <news:news>
            name, value = _local(c), "".join(c.itertext()).strip() if isinstance(c.tag, str) else ""
            if name == "title" and not title:
                title = value
            elif name in ("link", "loc") and not link and c.get("rel", "alternate") == "alternate":
                link = value or c.get("href", "").strip()
            elif name in ("description", "summary") and not summary:
                summary = re.sub(r"<[^>]+>", " ", value)
            elif name in ("pubdate", "published", "publication_date", "date") and not published:
                published = value
            elif name in ("updated", "lastmod") and not updated:
                updated = value
        try:
            link = clean_link(link)
        except ValueError:                                # malformed URL such as "http://[bad"
            continue
        if link.startswith(("http://", "https://")):
            items.append(Item(title, link, summary, _day(published or updated)))
    return items


def matches(item: Item, keywords: str) -> bool:
    """Any keyword (separated by commas or 、) in the title or summary, and no "-excluded" one; no keywords = everything."""
    words = [w.strip().casefold() for w in re.split(r"[,，、;；]", keywords) if w.strip()]
    text = f"{item.title}\n{' '.join(item.summary.split())[:LEAD_CHARS]}".casefold()
    wanted = [w for w in words if not w.startswith("-")]
    if any(w[1:] in text for w in words if len(w) > 1 and w.startswith("-")):
        return False
    return not wanted or any(w in text for w in wanted)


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
