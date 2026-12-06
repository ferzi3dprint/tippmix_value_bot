"""Diagnosztika: PinnFeed – fiók, sportágak és egy minta-válasz szerkezete (a kulcsot nem írja ki)."""
import json, os, requests
K = os.getenv("PINNFEED_API_KEY") or ""
print("KULCS", "beállítva" if K else "NINCS", len(K))
H = {"x-api-key": K}
B = "https://pinnfeed.io/v1"
def get(path, **p):
    r = requests.get(B + path, headers=H, params=p, timeout=20)
    print("HTTP", path, p, r.status_code, r.headers.get("x-ratelimit-remaining"), r.headers.get("x-quota-remaining"))
    try:
        return r.json()
    except Exception:
        print(r.text[:300]); return {}
a = get("/account"); print("FIÓK", json.dumps(a)[:800])
s = get("/sports"); print("SPORTOK", json.dumps([x for x in s.get("sports", []) if x.get("inPlan")] or s)[:1500])
for sp in [x["slug"] for x in s.get("sports", []) if x.get("inPlan")][:2] or ["soccer"]:
    o = get("/odds", sport=sp, live="prematch", main="true", limit=3)
    print("ODDS", sp, {k: v for k, v in o.items() if k != "events"})
    for ev in (o.get("events") or [])[:1]:
        print("ESEMÉNY", json.dumps(ev, ensure_ascii=False)[:4000])
    o = get("/odds", sport=sp, live="prematch", limit=500)
    evs = o.get("events") or []
    print("DARAB", sp, len(evs), {k: v for k, v in o.items() if k != "events"})
