"""Élő Pinnacle-árak a PinnFeed REST API-ból (https://pinnfeed.io/v1, x-api-key).

Ingyenes csomag: napi 1 000 kérés, 1 kérés/mp, 30 mp késés, 2 sportág (a fiókban kiválasztva), csak fő vonalak.
A bot körönként egyszer lekéri a választott sportágak meccs előtti kínálatát, és a meglévő párokhoz illeszti
(kezdési idő + csapatnevek). Az így kapott könyv ugyanolyan szerkezetű, mint az OddsPapi Pinnacle-könyve.
"""
import datetime as dt
import os
import time

import requests

import tippmixfeed
from common import parse_time
from matcher import match_fixtures

API = "https://pinnfeed.io/v1"
SPORT_EN = {"soccer": "Soccer", "tennis": "Tennis", "basketball": "Basketball", "hockey": "Ice Hockey",
            "handball": "Handball", "volleyball": "Volleyball", "baseball": "Baseball", "football": "American Football",
            "mma": "MMA", "boxing": "Boxing", "rugby": "Rugby", "esports": None, "cricket": "Cricket", "golf": None}
_last = [0.0]
DISABLED = []
STARTED = dt.datetime.now(dt.timezone.utc)   # a futás kezdete (GitHub Actions: futásonként új IP-cím)      # az ingyenes csomag napi 2 IP-címet enged: ha betelt, ebben a futásban nem próbálkozunk


def key():
    return os.getenv("PINNFEED_API_KEY") or ""


def _get(path, **params):
    wait = 1.05 - (time.time() - _last[0])          # 1 kérés / mp
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    r = requests.get(API + path, headers={"x-api-key": key()}, params=params, timeout=20)
    if r.status_code == 429:
        if "ip_limit" in r.text:
            DISABLED.append(1)
        raise RuntimeError(f"PinnFeed 429 (napi keret vagy sebesség): {r.text[:150]}")
    r.raise_for_status()
    return r.json()


def sports():
    return [s for s in (_get("/sports").get("sports") or []) if s.get("inPlan")]


def prematch(sport, page=500):
    out, off = [], 0
    while True:
        j = _get("/odds", sport=sport, live="prematch", main="true", limit=page, offset=off)
        out += j.get("events") or []
        off += page
        if off >= (j.get("count") or 0) or not j.get("events"):
            return out


def _clean(name):
    return str(name or "").replace(" (Games)", "").replace(" (Sets)", "").strip()


def _markets(evs):
    """Egy meccs (és a tenisz „(Games)” al-eseménye) fő piacai a Tippmix-fajták szerint: {(fajta, vonal): árak}."""
    out = {}
    for ev in evs:
        games = ev.get("units") == "Games"
        for m in ev.get("markets") or []:
            if m.get("period") != 0 or m.get("live") or m.get("alternate"):
                continue
            o = {x["name"]: float(x["decimal"]) for x in m.get("outcomes") or [] if x.get("decimal")}
            t = m.get("type")
            if t == "moneyline" and not games:
                out[("main", 0.0)] = o
            elif t == "total" and m.get("line") is not None and (games or ev.get("sport") != "tennis"):
                out[("ou", float(m["line"]))] = {"over": o.get("over"), "under": o.get("under")}
            elif t == "spread" and m.get("line") is not None and ev.get("sport") != "tennis":
                out[("ah", float(m["line"]))] = {"home": o.get("home"), "away": o.get("away")}
    return {k: {a: b for a, b in v.items() if b} for k, v in out.items() if v}


def live_books(pairs, meta, now, cfg):
    """{fixtureId: {(fajta, vonal): árak}} a PinnFeed élő áraiból, a párokhoz illesztve. Hiba esetén üres."""
    if not key() or DISABLED:
        return {}, ({"disabled": "ip_limit"} if DISABLED else {})
    # az ingyenes csomag napi 2 IP-címet enged: a délutáni/esti futásokra tartogatjuk
    if STARTED.hour < (cfg.get("pinnfeed") or {}).get("from_hour_utc", 10):
        return {}, {"disabled": f"csak {(cfg.get('pinnfeed') or {}).get('from_hour_utc', 10)}:00 UTC után induló futásban"}
    stats = {}
    try:
        groups = {}
        for s in sports():
            en = SPORT_EN.get(s["slug"])
            if not en:
                continue
            evs = prematch(s["slug"])
            by = {}
            for ev in evs:      # tenisz: a „(Games)” al-esemény a szülőhöz tartozik; szöglet/lap al-esemény nem
                if ev.get("units") not in ("Regular", "Games") or ev.get("special"):
                    continue
                by.setdefault(ev.get("parentId") or ev["id"], []).append(ev)
            groups[en] = by
            stats[s["slug"]] = len(evs)
    except Exception as e:
        print(f"[pinnfeed] {e.__class__.__name__}: {str(e)[:150]}")
        return {}, {"error": str(e)[:120]}
    books, n = {}, 0
    for en, by in groups.items():
        fx = [p["fx"] for p in pairs.values() if p["fx"].get("sportName") == en and not str(p["fx"]["fixtureId"]).startswith("pin:")]
        tms = []
        for gid, evs in by.items():
            main = next((e for e in evs if e.get("units") != "Games"), evs[0])
            st = parse_time(main["startTime"])
            if st <= now:
                continue
            tms.append({"id": gid, "home": _clean(main["home"]), "away": _clean(main["away"]), "start": st})
        for gid, (f, score) in match_fixtures(tms, fx, threshold=cfg["hu"]["match_threshold"]).items():
            mk = _markets(by[gid])
            if mk:
                books[f["fixtureId"]] = mk
                n += 1
        for gid, evs in by.items():       # a kit-forrásokból épített meccslista Pinnacle-azonosítóval
            mk = _markets(evs)
            if mk and f"pin:{gid}" in pairs:
                books[f"pin:{gid}"] = mk
    stats["paired"] = n
    return books, stats
