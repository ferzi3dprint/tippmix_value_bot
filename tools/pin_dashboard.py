"""A dashboard linkjének kitűzése a bot beszélgetésének tetejére.
Környezet: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (ha üres: a legutóbbi beszélgetésből), DASH_URL, DASH_TITLE."""
import json
import os
import urllib.request

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()


def call(method, payload):
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    if not data.get("ok"):
        raise SystemExit(f"{method} hiba: {data}")
    return data["result"]


chat = ""
cf = os.environ.get("CHAT_FILE")
if cf and os.path.exists(cf):  # a bot által elmentett (bizonyítottan jó) chat ID
    chat = json.load(open(cf, encoding="utf-8")).get("chat_id") or ""
chat = chat or os.environ.get("TELEGRAM_CHAT_ID", "").strip()
if not chat:  # nyugtázás nélküli lekérdezés – nem veszi el a frissítéseket a bot elől
    for u in reversed(call("getUpdates", {"timeout": 0})):
        m = u.get("message") or (u.get("callback_query") or {}).get("message")
        if m:
            chat = m["chat"]["id"]
            break
if not chat:
    raise SystemExit("Nincs chat ID: írj egy üzenetet a botnak, és futtasd újra.")
msg = call("sendMessage", {
    "chat_id": chat, "parse_mode": "HTML", "disable_web_page_preview": True,
    "text": f"📊 <b>{os.environ['DASH_TITLE']}</b>",
    "reply_markup": {"inline_keyboard": [[{"text": "📊 Dashboard megnyitása", "url": os.environ["DASH_URL"]}]]},
})
call("pinChatMessage", {"chat_id": chat, "message_id": msg["message_id"], "disable_notification": True})
print("kitűzve")
