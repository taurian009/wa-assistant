# wa-assistant

A small, self-hosted AI assistant that lives in WhatsApp. You text it, an LLM answers, and it can use a few tools:

- **Miles and points tracker**: set or adjust balances per program (Miles&More, airline, bank points), see them all at once, view recent earn/burn entries.
- **Reminders**: "remind me to transfer points on Dec 8 at 9am". Delivered on WhatsApp when due.
- **Memory**: the last 20 messages plus durable facts it saves about you ("my Axis card is Magnus"). Everything is in one SQLite file.

Written from scratch in about 400 lines of Python (FastAPI + httpx). MIT licensed.

```
WhatsApp user -> Meta Cloud API -> POST /webhook -> LLM (tool calls) -> SQLite
                                         ^                |
                                         +---- reply -----+      reminder loop (every 30s)
```

## What is in the box

| File | Job |
| --- | --- |
| `app/main.py` | Webhook (verify + receive), signature check, dedupe, reminder loop |
| `app/llm.py` | Tool-calling loop over any OpenAI-compatible `/chat/completions` API |
| `app/tools.py` | The tools: balances, ledger, reminders, facts |
| `app/whatsapp.py` | Send text/template messages, verify `X-Hub-Signature-256` |
| `app/db.py` | SQLite schema and helpers |

Safety defaults: requests without a valid Meta signature are rejected, and only numbers listed in `ALLOWED_NUMBERS` get answered (an empty list answers nobody).

## Setup

### 1. Meta (WhatsApp Cloud API)

Official docs: https://developers.facebook.com/documentation/business-messaging/whatsapp/

1. Create a Meta developer account and an app, then add the WhatsApp product (Business use case). Details: https://developers.facebook.com/documentation/development/create-an-app/whatsapp-use-case
2. In **WhatsApp > API Setup** you get a test sender number and a **Phone number ID**. Add your own number as a recipient so you can message it.
3. Create a **System User** token with the `whatsapp_business_messaging` permission for a permanent token (the temporary one on API Setup expires): https://developers.facebook.com/documentation/business-messaging/whatsapp/access-tokens
4. Copy the **App secret** from App settings > Basic.
5. To go beyond testing, add and verify your own business phone number and a payment method in Business Manager.

### 2. LLM

Any provider with an OpenAI-compatible chat completions endpoint and tool calling works. Set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`. Pick a small, cheap model, since this workload is short chat plus tool calls.

### 3. Run it

```bash
git clone https://github.com/taurian009/wa-assistant && cd wa-assistant
cp .env.example .env        # fill it in
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
set -a && . ./.env && set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Or with Docker:

```bash
docker build -t wa-assistant .
docker run -d --restart=always --env-file .env -v wa-data:/data -p 8000:8000 wa-assistant
```

### 4. Connect the webhook

Meta needs a public HTTPS URL. For a quick test use a tunnel (`cloudflared tunnel --url http://localhost:8000` or ngrok). Then in **WhatsApp > Configuration > Webhook**:

- Callback URL: `https://YOUR-HOST/webhook`
- Verify token: the value of `WHATSAPP_VERIFY_TOKEN`
- Subscribe to the **messages** field.

Text your test number. Try:

- "I have 42,000 Miles&More miles and 18,500 Axis points"
- "I earned 3,200 miles from the Bengaluru flight"
- "what are my balances?"
- "remind me tomorrow 9am to check the transfer bonus"

### 5. Tests

```bash
pytest -q
```

## Hosting

The reminder loop runs inside the process, so the app must stay awake. Free tiers that spin down on idle will miss reminders. For example, Render free web services spin down after 15 minutes without traffic (https://render.com/docs/faq). Use an always-on instance: a small VPS, or any paid always-on container plan. One tiny instance is plenty. Check your provider's current price.

Keep the SQLite file on a persistent volume (`/data` in the Docker image).

## Costs (checked December 2026, confirm before relying on them)

**WhatsApp (Meta).** Meta charges per delivered message from you to the user, by category and by the user's country. Messages from the user to you are free. Source: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing

- Replies to the user inside the 24-hour customer service window are "service" messages. Since 1 October 2026 each business phone number gets **1,000 free service messages per month**, then they are charged per message.
- Reminders that fire after the 24-hour window has closed must be sent as an approved **template** message (utility category), which is charged per message. Set `REMINDER_TEMPLATE_NAME` for that. Without it, the reminder waits and is delivered the next time you message the bot.
- India rates (secondary sources, not Meta's own table: https://botlistener.com/whatsapp-pricing and https://www.livemint.com/technology/whatsapp-business-platform-gets-costlier-from-today-what-indian-businesses-need-to-know-about-new-messaging-charges-11790836512655.html): about INR 0.115 per service or utility message and INR 0.8631 per marketing message. Check Meta's rate card for your own market.
- Do not enable Meta's separate Business Agent product if you want to avoid per-token Meta fees. This repo does not use it.

**LLM.** Per 1M tokens (input / output), from provider pricing pages:

| Model | Input | Output | Source |
| --- | --- | --- | --- |
| OpenAI gpt-5.4-nano | $0.20 | $1.25 | https://developers.openai.com/api/docs/pricing |
| OpenAI gpt-5-mini | $0.25 | $2.00 | same |
| Anthropic Claude Haiku 5.5 (prompts up to 100k tokens) | $0.10 | $0.50 | https://platform.claude.com/docs/en/about-claude/pricing |

Rough estimate: a turn here is around 1,500 input tokens (system prompt, history, tool definitions) and 150 output tokens. That is about $0.0005 per message on gpt-5.4-nano, or about $0.50 for 1,000 messages. Tool-call round trips multiply this by 1 to 3. This is an estimate from the code, not a measurement.

**Hosting.** The software is free. An always-on small server is the only fixed cost.

For one person sending a few dozen messages a day: WhatsApp inside the free tier, LLM well under a dollar a month, plus whatever the server costs.

## Limits and ideas

- Text only. Voice notes and images get a polite "text only" reply.
- Meta is introducing usernames and business-scoped user IDs, after which `from` may not carry a phone number: https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview . This code matches on phone number and would need a small change then.
- Balances are what you tell it. It does not log in to loyalty programs.
- One process, one SQLite file. Fine for personal use, not for many users.
- Ideas: expiry dates for points, recurring reminders, a weekly summary, voice-note transcription.
