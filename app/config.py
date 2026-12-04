import os


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


WHATSAPP_TOKEN = lambda: env("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = lambda: env("WHATSAPP_PHONE_NUMBER_ID")
VERIFY_TOKEN = lambda: env("WHATSAPP_VERIFY_TOKEN")
APP_SECRET = lambda: env("WHATSAPP_APP_SECRET")
GRAPH_VERSION = lambda: env("GRAPH_API_VERSION", "v21.0")
ALLOWED = lambda: {n for n in env("ALLOWED_NUMBERS").replace(" ", "").split(",") if n}
LLM_KEY = lambda: env("LLM_API_KEY")
LLM_URL = lambda: env("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_MODEL = lambda: env("LLM_MODEL", "gpt-5.4-nano")
DB_PATH = lambda: env("DB_PATH", "assistant.db")
TZ = lambda: env("DEFAULT_TIMEZONE", "Asia/Kolkata")
TEMPLATE = lambda: env("REMINDER_TEMPLATE_NAME")
TEMPLATE_LANG = lambda: env("REMINDER_TEMPLATE_LANG", "en")
