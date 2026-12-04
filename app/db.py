"""SQLite storage: chat history, facts, loyalty balances, reminders."""
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, user TEXT, role TEXT, content TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS seen(wamid TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS facts(
  user TEXT, key TEXT, value TEXT, PRIMARY KEY(user, key));
CREATE TABLE IF NOT EXISTS balances(
  user TEXT, program TEXT, balance REAL, unit TEXT, updated REAL,
  PRIMARY KEY(user, program));
CREATE TABLE IF NOT EXISTS ledger(
  id INTEGER PRIMARY KEY, user TEXT, program TEXT, delta REAL, note TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS reminders(
  id INTEGER PRIMARY KEY, user TEXT, text TEXT, due REAL, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS last_inbound(user TEXT PRIMARY KEY, ts REAL);
"""


@contextmanager
def conn():
    with _lock:
        c = sqlite3.connect(config.DB_PATH())
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA)
        try:
            yield c
            c.commit()
        finally:
            c.close()


def first_time(wamid: str) -> bool:
    """True if this WhatsApp message id has not been processed (Meta retries webhooks)."""
    with conn() as c:
        try:
            c.execute("INSERT INTO seen VALUES(?,?)", (wamid, time.time()))
            return True
        except sqlite3.IntegrityError:
            return False


def add_message(user, role, content):
    with conn() as c:
        c.execute("INSERT INTO messages(user,role,content,ts) VALUES(?,?,?,?)",
                  (user, role, content, time.time()))


def history(user, limit=20):
    with conn() as c:
        rows = c.execute("SELECT role,content FROM messages WHERE user=? "
                         "ORDER BY id DESC LIMIT ?", (user, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


def touch_inbound(user):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO last_inbound VALUES(?,?)", (user, time.time()))


def in_service_window(user) -> bool:
    with conn() as c:
        r = c.execute("SELECT ts FROM last_inbound WHERE user=?", (user,)).fetchone()
    return bool(r) and time.time() - r["ts"] < 23.5 * 3600
