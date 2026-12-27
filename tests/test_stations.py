"""Reopening stations, bookmarking / history on the terminal page, background host-key scan and row repaint."""
import threading
import time

import pytest
from conftest import wait_until
from fake_bbs import FakeBBS
from PySide6.QtCore import QRect
from PySide6.QtGui import QRegion

import src.net.transport as T
import src.ui.main_window as mw
from src import conn_history, sites
from src.net.client import State
from src.net.hostkeys import HostKey, HostKeyError
from src.net.session import PttSession
from src.storage.db import Database


@pytest.fixture
def make(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(mw, "data_dir", lambda: tmp_path)
    wins = []

    def build():
        w = mw.MainWindow(Database(tmp_path / "s.db"), PttSession())
        wins.append(w)
        return w
    yield build
    for w in wins:
        if not w._quitting:
            quit_(w)


def quit_(w):
    w._quitting, w._dirty = True, False
    w.close()


def test_open_stations_are_reconnected_on_the_next_start(make):
    bbs = FakeBBS()
    try:
        w = make()
        w._open_station(bbs.url, "甲站")
        assert wait_until(lambda: w.session.client.state is State.CONNECTED, 5000)
        w._open_station(bbs.url, "乙站")
        assert wait_until(lambda: w.session.client.state is State.CONNECTED, 5000)
        quit_(w)

        w = make()
        panes = w._connection_panes
        assert [p.station_name for p in panes] == ["甲站", "乙站"]
        assert wait_until(lambda: all(p.session.client.state is State.CONNECTED for p in panes), 5000)
        assert not any(p.session.client.bytes_sent for p in panes)          # connected only: no login, no keys
        for p in panes:
            p.session.disconnect_()
        quit_(w)

        w = make()                                                          # nothing was open: start normally
        assert len(w._connection_panes) == 1 and w.session.client.state is State.DISCONNECTED
    finally:
        bbs.srv.close()


def test_saved_stations_drop_malformed_and_refused_entries():
    assert conn_history.parse_open("not json") == [] and conn_history.parse_open('{"a":1}') == []
    raw = '[1, {"url": 5}, {"url": "http://x.test"}, {"url": "wss://ws.ptt.cc/bbs"}, {"url": "wss://ws.ptt.cc/bbs", "name": "B"}]'
    assert [i["name"] for i in conn_history.parse_open(raw)] == ["", "B"]


@pytest.mark.parametrize("url", ["wss://ws.ptt.cc/bbs", "ssh://bbs@ptt.cc:22", "telnet://bbs.gamer.com.tw:23"])
def test_site_from_url_keeps_the_address(url):
    site = sites.site_from_url(url, "站")
    assert sites.site_address(site) == url
    assert sites.validate_site(site["name"], site["protocol"], site["host"], site["port"], site["path"], "", site["user"]) is None


def test_bookmark_button_adds_once_and_refuses_bad_endpoints(make):
    w = make()
    pane, before = w._active_pane, len(w.db.site_bookmarks())
    pane.url_box.setEditText("ssh://bbs@example.test:2222")
    pane.btn_bookmark.click()
    pane.btn_bookmark.click()
    items = w.db.site_bookmarks()
    assert len(items) == before + 1 and items[-1]["host"] == "example.test" and items[-1]["port"] == 2222
    for bad in ("", "http://x.test", "telnet://x.test:abc"):
        pane.url_box.setEditText(bad)
        pane.btn_bookmark.click()
    assert len(w.db.site_bookmarks()) == before + 1


def test_history_menu_connects_and_clears(make, monkeypatch):
    w = make()
    opened = []
    monkeypatch.setattr(w, "_open_station", lambda url: opened.append(url))
    menu = w._active_pane.btn_history.menu()
    w._fill_history_menu(menu)
    assert not menu.actions()[0].isEnabled()
    w._record_connection("ssh://bbs@ptt.cc:22")
    w._fill_history_menu(menu)
    menu.actions()[0].trigger()
    assert opened == ["ssh://bbs@ptt.cc:22"]
    menu.actions()[-1].trigger()
    assert w._conn_history == []


def test_hourly_switch_on_the_drafts_page(make):
    w = make()
    w.feeds_minutes.setValue(15)
    w.chk_draft_feeds.setChecked(True)
    assert w.chk_feeds.isChecked() and w.feeds_minutes.value() == 60 and w._feed_timer.isActive()
    assert w.db.get_setting("feeds.enabled") == "1" and w.db.get_setting("feeds.minutes") == "60"
    w.feeds_minutes.setValue(30)
    assert "30 分鐘" in w.chk_draft_feeds.text()
    w.chk_feeds.setChecked(False)
    assert not w.chk_draft_feeds.isChecked() and not w._feed_timer.isActive()


def _ssh(monkeypatch, scan, check):
    monkeypatch.setattr(T, "scan_host_key", scan)
    monkeypatch.setattr(T.shutil, "which", lambda _name: "ssh.exe")
    t = T.SshTransport(None, "x.test", "bbs", 22, 1000, host_key_check=check)
    started = []
    monkeypatch.setattr(t, "_start_ssh", lambda: started.append(threading.current_thread()))
    return t, started


def test_host_key_scan_runs_in_the_background(qapp, monkeypatch):
    release, key, seen = threading.Event(), HostKey("x.test", 22, "ssh-ed25519", "SHA256:x", "l"), []

    def scan(_h, _p):
        release.wait(5)
        return key

    def check(_h, _p, scanned):
        seen.append((scanned, threading.current_thread()))
        return True, ""
    t, started = _ssh(monkeypatch, scan, check)
    begin = time.monotonic()
    t.open()
    assert time.monotonic() - begin < 1 and not seen                        # open() returns while the scan is running
    release.set()
    assert wait_until(lambda: bool(started), 3000)
    main = threading.main_thread()
    assert seen == [(key, main)] and started == [main]                      # question and ssh start on the GUI thread


def test_closed_or_refused_host_key_never_starts_ssh(qapp, monkeypatch):
    release, checks, errors = threading.Event(), [], []

    def scan(_h, _p):
        release.wait(5)
        raise HostKeyError("壞了")

    def check(_h, _p, scanned):
        checks.append(scanned)
        return False, str(scanned)
    closed, started1 = _ssh(monkeypatch, scan, check)
    closed.open()
    closed.close()
    refused, started2 = _ssh(monkeypatch, scan, check)
    refused.errorOccurred.connect(errors.append)
    refused.open()
    release.set()
    assert wait_until(lambda: bool(errors), 3000)
    assert "壞了" in errors[0] and len(checks) == 1 and not started1 and not started2


def test_only_changed_rows_are_repainted(make, monkeypatch):
    w = make()
    w.session._on_data(b"\x1b[5;1Hhello")
    calls = []
    monkeypatch.setattr(w.term, "update", lambda *a: calls.append(a))
    w.session._on_data(b"\x1b[5;1HHELLO")
    assert calls == [(w.term._row_rect(4),)] and isinstance(calls[0][0], QRect)
    calls.clear()
    w.session._on_data(b"\x1b[9;1H")                                        # cursor only: old row and new row
    assert calls == [(w.term._row_rect(4),), (w.term._row_rect(8),)]


def test_partial_repaint_looks_like_a_full_repaint(make, monkeypatch):
    w = make()
    term = w.term
    w.resize(1300, 850)
    w.show()
    wait_until(lambda: False, 300)                                          # let the layout settle
    w.session._on_data("".join(f"\x1b[{i};1H\x1b[1;3{i % 8};4{i % 7}m第{i}行 sample {i}" for i in range(1, 25)).encode("big5"))
    shown = term.grab()
    before, dirty = shown.toImage(), []
    monkeypatch.setattr(term, "update", lambda rect: dirty.append(rect))
    w.session._on_data("\x1b[7;3H\x1b[0;31m改變 changed\x1b[12;1H\x1b[K".encode("big5"))
    assert 0 < len(dirty) < 5
    for rect in dirty:
        term.render(shown, rect.topLeft(), QRegion(rect))
    assert shown.toImage() == term.grab().toImage() != before
