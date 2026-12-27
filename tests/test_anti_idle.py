"""Anti-idle: a harmless redraw request, only when the connection is really idle."""
import pytest
from conftest import pump, wait_until
from test_stations import make, quit_  # noqa: F401  (fixture)

from src.net.client import State
from src.net.sendlock import TYPING
from src.net.session import ANTI_IDLE_KEYS, PttSession


@pytest.fixture
def online(bbs_factory, monkeypatch):
    monkeypatch.setattr(PttSession, "anti_idle", True)
    bbs, s = bbs_factory(), PttSession()
    s._idle.setInterval(60)
    s.connect_to(bbs.url)
    assert wait_until(lambda: s.client.state is State.CONNECTED and s.client.bytes_received)
    yield bbs, s
    s.disconnect_()


def test_nothing_is_sent_before_the_users_first_key(online):
    bbs, _s = online
    pump(300)
    assert bytes(bbs.received) == b""


def test_idle_connection_gets_only_redraw_requests_until_disconnected(online):
    bbs, s = online
    s.send_user_bytes(b"x")
    assert wait_until(lambda: bytes(bbs.received).count(ANTI_IDLE_KEYS) >= 2)
    assert bytes(bbs.received).replace(b"\x0c", b"") == b"x"
    s.disconnect_()
    assert not s._idle.isActive()


def test_not_sent_while_switched_off_or_while_text_is_being_sent(online, monkeypatch):
    bbs, s = online
    s.send_lock.acquire(TYPING)
    s.send_user_bytes(b"x")
    pump(300)
    assert bytes(bbs.received) == b"x"
    monkeypatch.setattr(PttSession, "anti_idle", False)
    s.send_lock.release(TYPING)
    pump(300)
    assert bytes(bbs.received) == b"x"


def test_active_user_is_left_alone(online):
    _bbs, s = online
    for _ in range(3):
        s.send_user_bytes(b"x")
        s._keep_active()                       # something was sent since the previous check
        assert s.client.bytes_sent == s._idle_sent
    assert s.client.bytes_sent == 3


def test_setting_is_on_by_default_and_remembered(make, monkeypatch):  # noqa: F811
    monkeypatch.setattr(PttSession, "anti_idle", True)
    w = make()
    assert w.chk_anti_idle.isChecked()
    w.chk_anti_idle.setChecked(False)
    assert not w.session.anti_idle
    quit_(w)
    assert not make().chk_anti_idle.isChecked()
