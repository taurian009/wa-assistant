import json
import logging
import threading
import time

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response

from . import config, db, llm, tools, whatsapp

log = logging.getLogger("assistant")
app = FastAPI(title="WhatsApp AI assistant")


def handle(user: str, text: str):
    try:
        out = llm.reply(user, text)
    except Exception:
        log.exception("llm failed")
        out = "Something went wrong on my side. Try again in a minute."
    whatsapp.send_text(user, out)


@app.get("/webhook")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == config.VERIFY_TOKEN() \
            and config.VERIFY_TOKEN():
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@app.post("/webhook")
async def incoming(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    if not whatsapp.verify_signature(raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(403, "bad signature")
    data = json.loads(raw)
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            for m in change.get("value", {}).get("messages", []):
                user = m.get("from", "")
                if user not in config.ALLOWED() or not db.first_time(m["id"]):
                    continue
                db.touch_inbound(user)
                if m.get("type") != "text":
                    bg.add_task(whatsapp.send_text, user, "I only read text messages for now.")
                    continue
                bg.add_task(handle, user, m["text"]["body"])
    return {"ok": True}  # always 200 quickly so Meta does not retry


@app.get("/health")
def health():
    return {"ok": True}


def deliver_due():
    for r in tools.due_reminders():
        try:
            if db.in_service_window(r["user"]):
                whatsapp.send_text(r["user"], f"Reminder: {r['text']}")
            elif config.TEMPLATE():
                whatsapp.send_template(r["user"], config.TEMPLATE(), config.TEMPLATE_LANG(), r["text"])
            else:
                log.warning("reminder %s due outside the 24h window and no template set", r["id"])
                continue  # retried every cycle; send it when the user next writes
            tools.mark_done(r["id"])
        except Exception:
            log.exception("reminder %s failed", r["id"])


def _loop():
    while True:
        try:
            deliver_due()
        except Exception:
            log.exception("scheduler")
        time.sleep(30)


@app.on_event("startup")
def start():
    threading.Thread(target=_loop, daemon=True).start()
