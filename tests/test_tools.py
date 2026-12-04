import os
import time

os.environ["DB_PATH"] = ":memory:"  # replaced per test below
import pytest

from app import config, db, tools, whatsapp


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))


def test_balances():
    tools.set_balance("u", "Miles&More", 1000, "miles")
    tools.add_points("u", "Miles&More", 250, "flight")
    assert tools.list_balances("u")["balances"][0]["balance"] == 1250
    assert len(tools.recent_ledger("u")["entries"]) == 2


def test_reminders():
    assert "error" in tools.add_reminder("u", "x", "2000-01-01T09:00")
    r = tools.add_reminder("u", "pay card", "2099-01-01T09:00")
    assert tools.list_reminders("u")["reminders"][0]["id"] == r["id"]
    assert tools.due_reminders(now=time.time()) == []
    assert tools.due_reminders(now=4102444800 + 86400 * 365)[0]["text"] == "pay card"
    tools.cancel_reminder("u", r["id"])
    assert tools.list_reminders("u")["reminders"] == []


def test_dedup_and_signature(monkeypatch):
    assert db.first_time("w1") and not db.first_time("w1")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s")
    import hashlib, hmac
    sig = "sha256=" + hmac.new(b"s", b"body", hashlib.sha256).hexdigest()
    assert whatsapp.verify_signature(b"body", sig)
    assert not whatsapp.verify_signature(b"body2", sig)
