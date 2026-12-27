"""Scheduled news fetching: feed parsing, dedupe, and drafts identical to a manual fetch."""
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from conftest import wait_until
from src import feeds
from src.errors import FetchError
from src.storage.db import Database
from test_ui import win  # noqa: F401  (fixture)

ARTICLE = ("<html><head><title>{t}</title><meta property='og:title' content='{t}'><meta property='og:site_name' content='某報'>"
           "<meta name='author' content='王小明'></head><body><article><h1>{t}</h1>" + "<p>這是一段足夠長的新聞內文，用來確認擷取結果。</p>" * 12
           + "</article></body></html>")


class FeedHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_address[1]}"
        ctype, status = "text/html; charset=utf-8", 200
        if self.path == "/rss":
            ctype = "text/xml; charset=utf-8"
            body = ("<?xml version='1.0' encoding='big5'?><rss><channel><link>http://x.test/</link>"
                    f"<item><title>切爾西贏球</title><link>{base}/a1?at_medium=RSS&amp;at_campaign=rss</link></item>"
                    f"<item><title>壞掉的切爾西</title><link>{base}/missing</link></item>"
                    f"<item><title>過期的切爾西</title><link>{base}/a3</link><pubDate>Mon,02 Nov 2026 10:00:00  +0800</pubDate></item>"
                    f"<item><title>無關新聞</title><link>{base}/a2</link></item></channel></rss>")
        elif self.path.startswith("/a"):
            body = ARTICLE.format(t="切爾西贏球")
        else:
            body, status = "not found", 404
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, *_a):
        pass


@pytest.fixture
def server(monkeypatch):
    import src.parsers.fetch as fm
    monkeypatch.setattr(fm, "_reserve_slot", lambda *_a: 0)          # no politeness delay against ourselves
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FeedHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def run_feed(w):
    w.fetch_feeds()
    assert wait_until(lambda: w._feed_task is None, 15000)


def set_source(w, url, keywords="", board=""):
    w.feeds_table.setRowCount(0)
    w._add_feed_row(url, keywords, board)


def test_parse_rss_and_atom_and_skip_items_without_a_link():
    rss = feeds.parse_feed("<?xml version='1.0' encoding='big5'?><rss><channel><item><title><![CDATA[甲 & 乙]]></title>"
                           "<link><![CDATA[https://a.test/1?id=5&utm_source=rss]]></link><description>&lt;b&gt;摘要&lt;/b&gt;</description></item>"
                           "<item><title>沒有連結</title></item></channel></rss>")
    assert [(i.title, i.link, i.summary.strip()) for i in rss] == [("甲 & 乙", "https://a.test/1?id=5", "摘要")]
    atom = feeds.parse_feed("<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>T</title>"
                            "<link rel='self' href='https://a.test/self'/><link href='https://a.test/2'/></entry></feed>")
    assert [i.link for i in atom] == ["https://a.test/2"]


def test_news_sitemap_uses_the_article_link_and_news_title():
    ns = "xmlns='http://www.sitemaps.org/schemas/sitemap/0.9' xmlns:news='urn:n' xmlns:image='urn:i'"
    items = feeds.parse_feed(f"<?xml version='1.0'?><urlset {ns}><url><loc>https://a.test/9</loc><news:news><news:publication><news:name>報</news:name>"
                             "</news:publication><news:title>足球》甲</news:title></news:news><image:image><image:loc>https://a.test/x.png</image:loc>"
                             "<image:title>圖說</image:title></image:image></url></urlset>")
    assert [(i.title, i.link) for i in items] == [("足球》甲", "https://a.test/9")]


def test_list_page_headlines_become_items():
    page = ("<!DOCTYPE html><html><body><a href='/nav'>選單</a><h3><a href='/n/1?utm_source=x'>足球》<b>甲</b></a></h3>"
            "<h3><a href='//b.test/2'>乙</a></h3><h4><a href='/n/1'>重複</a></h4><h3><a href='javascript:;'>無</a></h3></body></html>")
    assert [(i.title, i.link) for i in feeds.parse_feed(page, "https://a.test/sports/")] == [
        ("足球》甲", "https://a.test/n/1"), ("乙", "https://b.test/2")]


@pytest.mark.parametrize("text", ["2026-12-26 12:10", "2026-12-26T12:12:00+08:00", "Sat, 26 Dec 2026 12:05:40 +0800",
                                  "Sat,26 Dec 2026 12:52:00  +0800"])
def test_publication_date_formats_of_the_sources(text):
    local = datetime.fromisoformat("2026-12-26T12:30:00+08:00").astimezone().date() if "+08" in text else date(2026, 12, 26)
    item = feeds.parse_feed(f"<rss><channel><item><title>T</title><link>https://a.test/1</link><pubDate>{text}</pubDate></item></channel></rss>")[0]
    assert item.day == local


def test_only_today_and_the_two_days_before_are_recent():
    today = date(2026, 12, 27)
    days = {n: feeds.recent(feeds.Item("T", "https://a.test/1", "", today - timedelta(days=n)), today) for n in range(4)}
    assert days == {0: True, 1: True, 2: True, 3: False}
    assert feeds.recent(feeds.Item("T", "https://a.test/1", ""), today)          # undated


def test_dates_in_a_sitemap_and_on_a_list_page():
    sm = feeds.parse_feed("<urlset xmlns:n='urn:n'><url><loc>https://a.test/1</loc><lastmod>2026-12-27</lastmod>"
                          "<n:news><n:publication_date>2026-12-20</n:publication_date><n:title>T</n:title></n:news></url></urlset>")
    assert sm[0].day == date(2026, 12, 20)
    page = feeds.parse_feed("<html><body><div><h3><a href='/1'>甲</a></h3></div><div><h3><a href='/2'>乙</a></h3>"
                            "<div><time datetime='2026-12-26 04:10'>x</time></div></div></body></html>", "https://a.test/")
    assert [i.day for i in page] == [None, date(2026, 12, 26)]


def test_clear_all_removes_only_fetched_drafts(win, server, monkeypatch):  # noqa: F811
    mine = win.db.save_draft({"post_title": "我的草稿", "body": "x"})
    set_source(win, server + "/rss", "切爾西")
    run_feed(win)
    win.reload_drafts()
    win.draft_list.setCurrentRow(next(i for i in range(2) if win.draft_list.item(i).data(Qt.ItemDataRole.UserRole) != mine))
    win.open_selected()
    monkeypatch.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.No)
    win.clear_feed_drafts()
    assert len(win.db.list_drafts()) == 2
    monkeypatch.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.Yes)
    win.clear_feed_drafts()
    assert [d["id"] for d in win.db.list_drafts()] == [mine] and win.draft_id is None
    run_feed(win)
    assert len(win.db.list_drafts()) == 1                    # cleared news is not fetched again


def test_keywords_ignore_the_tail_of_a_full_text_summary():
    assert not feeds.matches(feeds.Item("NBA》甲", "https://a.test/1", "籃球" * 200 + "足球"), "足球")
    assert feeds.matches(feeds.Item("甲", "https://a.test/1", " \n" * 300 + "足球"), "足球")


@pytest.mark.parametrize("text", ["", "<html><body>hi</body></html>", "not xml"])
def test_non_feed_is_reported(text):
    with pytest.raises(FetchError):
        feeds.parse_feed(text)


def test_external_entities_are_not_read(tmp_path):
    secret = tmp_path / "s.txt"
    secret.write_text("SECRET", encoding="utf-8")
    items = feeds.parse_feed(f"<!DOCTYPE rss [<!ENTITY x SYSTEM '{secret.as_uri()}'>]><rss><channel><item><title>&x;t</title>"
                             "<link>https://a.test/1</link></item></channel></rss>")
    assert all("SECRET" not in i.title for i in items)


def test_keyword_match_is_any_word_case_insensitive_and_empty_means_all():
    item = feeds.Item("Chelsea win again", "https://a.test/1", "Cole Palmer 進球")
    assert feeds.matches(item, "") and feeds.matches(item, "兵工廠, CHELSEA") and feeds.matches(item, "cole palmer")
    assert not feeds.matches(item, "兵工廠、利物浦")
    assert not feeds.matches(item, "chelsea,-進球") and not feeds.matches(item, "-進球") and feeds.matches(item, "-籃球")


@pytest.mark.parametrize("title, wanted", [("英超》曼城客場贏球", True), ("中華女足晉級", True), ("NFL美式足球季後賽", False),
                                           ("比賽中超過三萬人進場", False), ("人手不足協助有限", False), ("中職總冠軍賽", False)])
def test_default_keywords_keep_only_football(title, wanted):
    assert feeds.matches(feeds.Item(title, "https://a.test/1", ""), feeds.FOOTBALL) is wanted


def test_fetch_saves_matching_news_once_even_after_the_draft_is_deleted(win, server):  # noqa: F811
    set_source(win, server + "/rss", "切爾西", "FAPL")
    run_feed(win)
    drafts = win.db.list_drafts()
    assert [(d["post_title"], d["board"], d["url"]) for d in drafts] == [("[新聞] 切爾西贏球", "FAPL", server + "/a1")]
    assert "自動抓取" in win.draft_list.item(0).text()
    assert "1 篇抓取失敗" in win.lbl_feeds.text()
    win.db.delete_draft(drafts[0]["id"])
    run_feed(win)
    assert win.db.list_drafts() == []


def test_auto_draft_gives_exactly_the_same_post_as_a_manual_fetch(win, server):  # noqa: F811
    win.db.save_signature_entry(-1, "sig", "我的簽名")
    win._reset_article_fields()
    win.url_in.setText(server + "/a1")
    win.start_fetch()
    assert wait_until(lambda: not win._busy, 8000)
    manual = win.preview.toPlainText(), win.w["post_title"].text()
    assert "切爾西贏球" in manual[0]
    win._dirty = False
    win._reset_article_fields()

    set_source(win, server + "/rss", "切爾西")
    run_feed(win)
    win.draft_list.setCurrentRow(0)
    win.open_selected()
    assert (win.preview.toPlainText(), win.w["post_title"].text()) == manual


def test_background_fetch_leaves_the_open_draft_and_selection_alone(win, server):  # noqa: F811
    did = win.db.save_draft({"post_title": "我的草稿", "body": "x"})
    win.reload_drafts()
    win.w["post_title"].setText("編輯中")
    set_source(win, server + "/rss", "切爾西")
    run_feed(win)
    assert win.w["post_title"].text() == "編輯中" and win.draft_id is None
    assert win.draft_list.currentItem().data(Qt.ItemDataRole.UserRole) == did


def test_bad_source_is_reported_and_does_not_stop_the_others(win, server):  # noqa: F811
    set_source(win, server + "/a1")
    win._add_feed_row(server + "/rss", "切爾西")
    run_feed(win)
    assert "不是 RSS" in win.lbl_feeds.text() and len(win.db.list_drafts()) == 1


def test_off_by_default_and_sources_and_schedule_persist(win):  # noqa: F811
    assert not win.chk_feeds.isChecked() and not win._feed_timer.isActive()
    set_source(win, "https://a.test/rss", "甲,乙", "News")
    win._save_feed_sources()
    assert win.db._json_setting("feeds.sources") == [{"url": "https://a.test/rss", "keywords": "甲,乙", "board": "News"}]
    win.chk_feeds.setChecked(True)
    assert win._feed_timer.isActive() and win.db.get_setting("feeds.enabled") == "1"
    win._cancel_background_tasks()
    assert not win._feed_timer.isActive()


def test_existing_database_gains_the_table_without_a_version_bump(tmp_path):
    db = Database(tmp_path / "old.db")
    db.conn.execute("DROP TABLE feed_items")
    db.close()
    db = Database(tmp_path / "old.db")
    assert db.known_article_urls() == set() and db.conn.execute("PRAGMA user_version").fetchone()[0] == 3
    db.close()
