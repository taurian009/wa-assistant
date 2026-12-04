import hashlib
import hmac

import httpx

from . import config


def verify_signature(raw: bytes, header: str) -> bool:
    secret = config.APP_SECRET()
    if not secret or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, header[7:])


def _post(payload: dict):
    url = f"https://graph.facebook.com/{config.GRAPH_VERSION()}/{config.PHONE_NUMBER_ID()}/messages"
    r = httpx.post(url, json={"messaging_product": "whatsapp", **payload}, timeout=30,
                   headers={"Authorization": f"Bearer {config.WHATSAPP_TOKEN()}"})
    r.raise_for_status()


def send_text(to: str, body: str):
    _post({"to": to, "type": "text", "text": {"body": body[:4000]}})


def send_template(to: str, name: str, lang: str, var: str):
    _post({"to": to, "type": "template", "template": {
        "name": name, "language": {"code": lang},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": var[:500]}]}]}})
