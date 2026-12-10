"""Élő Pinnacle-árak a „kit/v1” szerkezetű szolgáltatásokból (pinnapi, PinnOdds).

Egy kérés = egy sportág ÖSSZES meccs előtti eseménye, minden vonallal (alternatív gólszám/hendikep is).
Az ingyenes keret szűkös (pinnapi: napi 100 kérés), ezért a bot sportáganként forgatja a lekéréseket:
mindig azt a sportágat kéri, amelyikben a legrégebben frissült az ár, és van hamarosan kezdődő párosított meccs.
A lekért árak legfeljebb `max_age_minutes` percig használhatók (utána elavultnak számítanak).
"""
import datetime as dt
import os

import requests

import tippmixfeed
from common import parse_time
from matcher import match_fixtures

SOURCES = [  # név, alap-URL, kulcs környezeti változója
    ("pinnapi", "https://pinnapi.com", "PINNAPI_API_KEY"),
    ("pinnodds", "https://pinnodds.com", "PINNODDS_API_KEY"),
]
SPORTS = {1: "Soccer", 2: "Tennis", 3: "Basketball", 4: "Ice Hockey", 5: "American Football", 7: "Rugby",
          9: "Boxing", 13: "Cricket", 14: "Volleyball", 15: "Handball"}
LINES = {"Soccer", "Basketball", "Ice Hockey", "Handball", "Rugby", "American Football"}


def available():
    return [(n, b, os.getenv(e)) for n, b, e in SOURCES if os.getenv(e)]


def fetch(base, key, sport_id):
    r = requests.get(base + "/kit/v1/markets", headers={"x-portal-apikey": key},
                     params={"sport_id": sport_id, "event_type": "prematch"}, timeout=60)
    if r.status_code in (401, 402, 403, 429):
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
    r.raise_for_status()
    return r.json().get("events") or []


def _f(x):
    try:
        return float(x) if x and float(x) > 1 else None
    except (TypeError, ValueError):
        return None


def markets(evs, sport):
    """Egy meccs (+ tenisz „(Games)” al-esemény) piacai: {(fajta, vonal): {kimenetel: odds}}."""
    out = {}
    for ev in evs:
        games = "(Games)" in str(ev.get("home"))
        per = ev.get("periods") or {}
        p0 = per.get("num_0") or {}
        ml = p0.get("money_line") or {}
        if not games and ml.get("home") and ml.get("away"):
            if ml.get("draw"):
                out[("main" if sport == "Soccer" else "1x2reg", 0.0)] = {"home": _f(ml["home"]), "draw": _f(ml["draw"]),
                                                                          "away": _f(ml["away"])}
            else:
                out[("main", 0.0)] = {"home": _f(ml["home"]), "away": _f(ml["away"])}
        if sport == "Ice Hockey":          # rendes játékidő = 6. „periódus” (1X2, gólszám, hendikep)
            p6 = per.get("num_6") or {}
            m6 = p6.get("money_line") or {}
            if m6.get("draw"):
                out[("1x2reg", 0.0)] = {"home": _f(m6.get("home")), "draw": _f(m6["draw"]), "away": _f(m6.get("away"))}
            lp = p6
        else:
            lp = p0
        if sport == "Tennis":
            if games:
                for t in (p0.get("totals") or {}).values():
                    out[("ou", float(t["points"]))] = {"over": _f(t.get("over")), "under": _f(t.get("under"))}
            continue
        if sport not in LINES:
            continue
        for t in (lp.get("totals") or {}).values():
            out[("ou", float(t["points"]))] = {"over": _f(t.get("over")), "under": _f(t.get("under"))}
        for s in (lp.get("spreads") or {}).values():
            out[("ah", float(s["hdp"]))] = {"home": _f(s.get("home")), "away": _f(s.get("away"))}
    return {k: {a: b for a, b in v.items() if b} for k, v in out.items() if v and all(v.values())}


def _usable(ev):
    """Csak a fő esemény és a tenisz „(Games)” al-eseménye; a szöglet/lap/egyéb al-események (pl. „(Corners)”) nem."""
    h = str(ev.get("home") or "")
    if "(Games)" in h:
        return True
    return not ev.get("parent_id") and "(" not in h


def _clean(n):
    return str(n or "").replace(" (Games)", "").strip()


def events_and_books(evs, sport, now):
    """A lekért események meccslistaként (fixtureId = "pin:<Pinnacle-azonosító>") és a piacaik."""
    by = {}
    for ev in evs:
        if _usable(ev):
            by.setdefault(ev.get("parent_id") or ev["event_id"], []).append(ev)
    fixtures, books = [], {}
    for gid, group in by.items():
        main = next((e for e in group if "(Games)" not in str(e.get("home"))), None)
        if not main or parse_time(main["starts"]) <= now:
            continue
        fid = f"pin:{gid}"
        fixtures.append({"fixtureId": fid, "startTime": main["starts"], "participant1Name": _clean(main["home"]),
                         "participant2Name": _clean(main["away"]), "tournamentName": main.get("league_name"),
                         "tournamentId": main.get("league_id"), "sportName": sport})
        mk = markets(group, sport)
        if mk:
            books[fid] = mk
    return fixtures, books


def pair(evs, sport, pairs, now, cfg):
    """{fixtureId: piacok} – a lekért események illesztése a meglévő párokhoz."""
    by = {}
    for ev in evs:
        if _usable(ev):
            by.setdefault(ev.get("parent_id") or ev["event_id"], []).append(ev)
    tms = []
    for gid, group in by.items():
        main = next((e for e in group if "(Games)" not in str(e.get("home"))), group[0])
        st = parse_time(main["starts"])
        if st > now:
            tms.append({"id": gid, "home": _clean(main["home"]), "away": _clean(main["away"]), "start": st})
    fx = [p["fx"] for p in pairs.values() if p["fx"].get("sportName") == sport and not str(p["fx"]["fixtureId"]).startswith("pin:")]
    out = {}
    for gid, (f, score) in match_fixtures(tms, fx, threshold=cfg["hu"]["match_threshold"]).items():
        mk = markets(by[gid], sport)
        if mk:
            out[f["fixtureId"]] = mk
    return out


def refresh(state, pairs, now, cfg):
    """Körönként legfeljebb `per_run` lekérés forrásonként, a napi keretet egyenletesen elosztva.
    state: {"usage": {forrás: {"day": d, "n": n}}, "last": {sport_id: idő}, "books": {fid: {"t", "src", "mk"}}}"""
    kc = cfg.get("kit") or {}
    if state.get("v") != 2:          # régi (szöglet-eseményekkel kevert) könyvek eldobása
        state.pop("books", None)
        state["v"] = 2
    srcs = available()
    if not srcs:
        return {}
    day = now.date().isoformat()
    soon = {}
    for p in pairs.values():
        mins = (parse_time(p["fx"]["startTime"]) - now).total_seconds() / 60
        if 0 < mins <= kc.get("lookahead_hours", 6) * 60:
            soon[p["fx"]["sportName"]] = min(soon.get(p["fx"]["sportName"], 1e9), mins)
    evs_age = {k: v.get("t") for k, v in (state.get("events") or {}).items()}
    urgent = [sid for sid, sp in SPORTS.items()
              if not evs_age.get(sp) or now - parse_time(evs_age[sp]) > dt.timedelta(hours=kc.get("list_refresh_hours", 12))]
    want = list(dict.fromkeys(urgent + [sid for sid, sp in SPORTS.items() if sp in soon]))
    # a legrégebben frissített (és a leghamarabb kezdődő) sportág előre
    nsoon = {}
    for p in pairs.values():
        mins = (parse_time(p["fx"]["startTime"]) - now).total_seconds() / 60
        if 0 < mins <= kc.get("lookahead_hours", 6) * 60:
            nsoon[p["fx"]["sportName"]] = nsoon.get(p["fx"]["sportName"], 0) + 1
    if not pairs:          # párok nélkül (a kör eleji meccslista-frissítésnél) a meccslisták mérete a súly
        for sp, e in (state.get("events") or {}).items():
            nsoon[sp] = sum(1 for f in e.get("data") or [] if 0 < (parse_time(f["startTime"]) - now).total_seconds() / 60
                            <= kc.get("lookahead_hours", 6) * 60)

    def prio(sid):          # a régóta nem frissített ÉS sok közelgő meccset tartalmazó sportág előre
        last = state.setdefault("last", {}).get(str(sid))
        age = (now - parse_time(last)).total_seconds() / 60 if last else 1e6
        return (sid not in urgent, -age * (1 + nsoon.get(SPORTS[sid], 0) / 40))
    want.sort(key=prio)
    stats = {}
    for name, base, key in srcs:
        u = state.setdefault("usage", {}).setdefault(name, {"day": day, "n": 0})
        if u["day"] != day:
            u.update(day=day, n=0)
        budget = (kc.get("daily_budget") or {}).get(name, 95)
        for i in range(kc.get("per_run", 1) + kc.get("bootstrap_per_run", 3)):
            if u["n"] >= budget or not want:
                break
            # egyenletes elosztás: két lekérés között legalább 24 óra / keret (kivéve a még hiányzó meccslistákat)
            # a nap hátralévő részére egyenletesen: ha éjjel nincs közeli meccs, a meg nem használt keret estére marad
            left_min = ((now.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)) - now).total_seconds() / 60
            gap = dt.timedelta(minutes=left_min / max(1, budget - u["n"]))
            if not (want[0] in urgent) and (i >= kc.get("per_run", 1) or (u.get("at") and now - parse_time(u["at"]) < gap)):
                break
            sid = want.pop(0)
            try:
                evs = fetch(base, key, sid)
            except Exception as e:
                print(f"[{name}] {SPORTS[sid]}: {str(e)[:150]}")
                u["n"] += 1
                u["at"] = now.isoformat()
                continue
            u["n"] += 1
            u["at"] = now.isoformat()
            state["last"][str(sid)] = now.isoformat()
            fixtures, own = events_and_books(evs, SPORTS[sid], now)
            state.setdefault("events", {})[SPORTS[sid]] = {"t": now.isoformat(), "data": fixtures}
            got = {**pair(evs, SPORTS[sid], pairs, now, cfg), **own}
            if sid in urgent:
                urgent.remove(sid)
            for fid, mk in got.items():
                state.setdefault("books", {})[fid] = {"t": now.isoformat(), "src": name,
                                                      "mk": [[k[0], k[1], v] for k, v in mk.items()]}
            stats[f"{name}:{SPORTS[sid]}"] = len(got)
    # elavult könyvek törlése
    keep = dt.timedelta(minutes=kc.get("max_age_minutes", 40))
    books = state.get("books") or {}
    for fid in list(books):
        if now - parse_time(books[fid]["t"]) > keep:
            del books[fid]
    return stats


def fixtures(state, now):
    """Meccslista (OddsPapi-szerkezetben) a kit-forrásokból: {fixtureId: meccs} – a még el nem kezdődöttek."""
    out = {}
    for sp, e in (state.get("events") or {}).items():
        for f in e.get("data") or []:
            if parse_time(f["startTime"]) > now:
                out[f["fixtureId"]] = f
    return out


def current(state):
    """{fixtureId: piacok} a még friss lekérésekből."""
    return {fid: {(k, float(l)): v for k, l, v in b["mk"]} for fid, b in (state.get("books") or {}).items()}
