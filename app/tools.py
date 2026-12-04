"""Tools the LLM can call. Each takes the user id first, returns a JSON-able dict."""
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config
from .db import conn


def _now():
    return datetime.now(ZoneInfo(config.TZ()))


def remember(user, key, value):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO facts VALUES(?,?,?)", (user, key, value))
    return {"ok": True}


def forget(user, key):
    with conn() as c:
        c.execute("DELETE FROM facts WHERE user=? AND key=?", (user, key))
    return {"ok": True}


def all_facts(user):
    with conn() as c:
        return {r["key"]: r["value"] for r in
                c.execute("SELECT key,value FROM facts WHERE user=?", (user,))}


def set_balance(user, program, balance, unit="points"):
    with conn() as c:
        old = c.execute("SELECT balance FROM balances WHERE user=? AND program=?",
                        (user, program)).fetchone()
        c.execute("INSERT OR REPLACE INTO balances VALUES(?,?,?,?,?)",
                  (user, program, balance, unit, time.time()))
        c.execute("INSERT INTO ledger(user,program,delta,note,ts) VALUES(?,?,?,?,?)",
                  (user, program, balance - (old["balance"] if old else 0),
                   "set balance", time.time()))
    return {"program": program, "balance": balance, "unit": unit}


def add_points(user, program, delta, note=""):
    with conn() as c:
        row = c.execute("SELECT balance,unit FROM balances WHERE user=? AND program=?",
                        (user, program)).fetchone()
        new = (row["balance"] if row else 0) + delta
        unit = row["unit"] if row else "points"
        c.execute("INSERT OR REPLACE INTO balances VALUES(?,?,?,?,?)",
                  (user, program, new, unit, time.time()))
        c.execute("INSERT INTO ledger(user,program,delta,note,ts) VALUES(?,?,?,?,?)",
                  (user, program, delta, note, time.time()))
    return {"program": program, "balance": new, "unit": unit}


def list_balances(user):
    with conn() as c:
        rows = c.execute("SELECT program,balance,unit,updated FROM balances WHERE user=? "
                         "ORDER BY program", (user,)).fetchall()
    return {"balances": [
        {"program": r["program"], "balance": r["balance"], "unit": r["unit"],
         "updated": datetime.fromtimestamp(r["updated"], ZoneInfo(config.TZ())).strftime("%Y-%m-%d")}
        for r in rows]}


def recent_ledger(user, program=None, limit=10):
    q = "SELECT program,delta,note,ts FROM ledger WHERE user=?"
    a = [user]
    if program:
        q += " AND program=?"
        a.append(program)
    q += " ORDER BY id DESC LIMIT ?"
    a.append(limit)
    with conn() as c:
        rows = c.execute(q, a).fetchall()
    return {"entries": [{"program": r["program"], "delta": r["delta"], "note": r["note"],
                         "date": datetime.fromtimestamp(r["ts"], ZoneInfo(config.TZ())).strftime("%Y-%m-%d")}
                        for r in rows]}


def add_reminder(user, text, when):
    """`when` is ISO 8601 local time (YYYY-MM-DDTHH:MM) in DEFAULT_TIMEZONE, or with offset."""
    dt = datetime.fromisoformat(when)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(config.TZ()))
    if dt.timestamp() <= time.time():
        return {"error": "that time is in the past"}
    with conn() as c:
        cur = c.execute("INSERT INTO reminders(user,text,due) VALUES(?,?,?)",
                        (user, text, dt.timestamp()))
    return {"id": cur.lastrowid, "text": text, "due": dt.isoformat()}


def list_reminders(user):
    with conn() as c:
        rows = c.execute("SELECT id,text,due FROM reminders WHERE user=? AND done=0 "
                         "ORDER BY due", (user,)).fetchall()
    return {"reminders": [{"id": r["id"], "text": r["text"],
                           "due": datetime.fromtimestamp(r["due"], ZoneInfo(config.TZ())).isoformat(timespec="minutes")}
                          for r in rows]}


def cancel_reminder(user, id):
    with conn() as c:
        c.execute("UPDATE reminders SET done=1 WHERE user=? AND id=?", (user, id))
    return {"ok": True}


def due_reminders(now=None):
    now = now or time.time()
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,user,text FROM reminders WHERE done=0 AND due<=?", (now,))]


def mark_done(rid):
    with conn() as c:
        c.execute("UPDATE reminders SET done=1 WHERE id=?", (rid,))


def _fn(name, desc, props, required):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props, "required": required}}}


S, N = {"type": "string"}, {"type": "number"}
SCHEMAS = [
    _fn("remember", "Save a durable fact about the user (preferences, names, cards).",
        {"key": S, "value": S}, ["key", "value"]),
    _fn("forget", "Delete a saved fact.", {"key": S}, ["key"]),
    _fn("set_balance", "Set the absolute balance of a miles/points program.",
        {"program": S, "balance": N, "unit": {"type": "string", "description": "miles, points, etc."}},
        ["program", "balance"]),
    _fn("add_points", "Add (positive) or subtract (negative) points from a program.",
        {"program": S, "delta": N, "note": S}, ["program", "delta"]),
    _fn("list_balances", "Show all tracked miles/points balances.", {}, []),
    _fn("recent_ledger", "Show recent earn/burn entries.",
        {"program": S, "limit": {"type": "integer"}}, []),
    _fn("add_reminder", "Create a reminder. `when` is ISO 8601 local time, e.g. 2026-12-08T09:00.",
        {"text": S, "when": S}, ["text", "when"]),
    _fn("list_reminders", "List pending reminders.", {}, []),
    _fn("cancel_reminder", "Cancel a reminder by id.", {"id": {"type": "integer"}}, ["id"]),
]
REGISTRY = {f.__name__: f for f in [
    remember, forget, set_balance, add_points, list_balances, recent_ledger,
    add_reminder, list_reminders, cancel_reminder]}


def call(user, name, args):
    fn = REGISTRY.get(name)
    if not fn:
        return {"error": f"unknown tool {name}"}
    try:
        return fn(user, **args)
    except Exception as e:  # report to the model so it can correct itself
        return {"error": str(e)}
