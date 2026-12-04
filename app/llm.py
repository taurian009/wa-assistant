"""Tiny tool-calling loop over an OpenAI-compatible /chat/completions endpoint."""
import json

import httpx

from . import config, db, tools

SYSTEM = """You are a personal assistant living in WhatsApp. Keep replies short and plain: \
this is a chat, not an email. You track the user's miles and points balances and set \
reminders using your tools. Never guess a balance: call list_balances. When the user \
gives a reminder time, convert it to ISO 8601 local time using the current time below. \
If a request is ambiguous (which program? what time?), ask one short question. \
Current time: {now} ({tz}). Known facts about the user: {facts}"""


def reply(user: str, text: str, max_steps: int = 5) -> str:
    db.add_message(user, "user", text)
    now = tools._now().strftime("%A %Y-%m-%d %H:%M")
    sys = SYSTEM.format(now=now, tz=config.TZ(), facts=json.dumps(tools.all_facts(user)))
    msgs = [{"role": "system", "content": sys}] + db.history(user)
    for _ in range(max_steps):
        r = httpx.post(f"{config.LLM_URL()}/chat/completions", timeout=60,
                       headers={"Authorization": f"Bearer {config.LLM_KEY()}"},
                       json={"model": config.LLM_MODEL(), "messages": msgs,
                             "tools": tools.SCHEMAS})
        r.raise_for_status()
        m = r.json()["choices"][0]["message"]
        calls = m.get("tool_calls")
        if not calls:
            out = (m.get("content") or "").strip() or "Done."
            db.add_message(user, "assistant", out)
            return out
        msgs.append({"role": "assistant", "content": m.get("content"), "tool_calls": calls})
        for c in calls:
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            res = tools.call(user, c["function"]["name"], args)
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(res)})
    out = "Sorry, I got stuck on that. Try rephrasing?"
    db.add_message(user, "assistant", out)
    return out
