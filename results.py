"""Ingyenes elszámolás a klasszikus Tippmix eredmény-végpontjából (POST api.tippmix.hu/v2/tippmix/results).

- klasszikus fogadás: a szelvény esemény-kódja + tippje alapján a Tippmix saját eredménye (winner / loser / void);
- Tippmixpro-fogadás focin: a rendes játékidő végeredményéből számolva (1X2, gólszám, ázsiai hendikep, mindkét csapat gól).
Ami így nem dönthető el, az marad az OddsPapi fizetős elszámolására.
"""
import datetime as dt
import re

import classicfeed as cf
from common import parse_time

MAP = {"winner": "WIN", "loser": "LOSE", "void": "PUSH"}


def find_event(event_id, start, name=None, pages=4):
    """Az esemény eredménye: névkeresés (gyors), különben a kezdés napjának találatai között."""
    tries = []
    for n in dict.fromkeys([name, (name or "").split(" ")[0]]):
        if n and len(n) >= 3:
            tries.append({"search": n, "pageSize": 50})
    loc = start.astimezone(dt.timezone(dt.timedelta(hours=1)))
    tries.append({"minDate": loc.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
                  "maxDate": (loc + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
                  "pageSize": 100})
    for body in tries:
        for page in range(1, pages + 1):
            j = cf._post("/v2/tippmix/results?compatibility=v1", {**body, "page": page})
            for e in j.get("events") or []:
                if e.get("id") == event_id:
                    return e
            if page >= ((j.get("_meta") or {}).get("pageCount") or 1):
                break
    return None


def find_by_name(home, away, start):
    """Esemény-azonosító nélkül (régi Tippmixpro-fogadások): névkeresés + azonos kezdési idő."""
    import matcher
    j = cf._post("/v2/tippmix/results?compatibility=v1", {"search": home, "pageSize": 50, "page": 1})
    best, score = None, 0.0
    for e in j.get("events") or []:
        if abs(parse_time(e["date"]) - start) > dt.timedelta(minutes=10):
            continue
        parts = [p.get("name") for p in e.get("participants") or []]
        if len(parts) != 2:
            continue
        s = min(matcher.team_sim(home, parts[0]), matcher.team_sim(away, parts[1]))
        if s > score:
            best, score = e, s
    return best if score >= 0.6 else None


def _half(x):
    return "WIN" if x > 1e-9 else "LOSE" if x < -1e-9 else "PUSH"


def _asian(x, line):
    """Ázsiai elszámolás: x = (eredmény-különbség a vonallal együtt); negyedes vonalnál két fél-tét."""
    if abs(line * 4 - round(line * 4)) < 1e-9 and round(line * 4) % 2:      # x.25 / x.75
        a, b = _half(x - 0.25), _half(x + 0.25)
        pair = {a, b}
        if pair == {"WIN"}:
            return "WIN"
        if pair == {"LOSE"}:
            return "LOSE"
        return "HALFWIN" if "WIN" in pair else "HALFLOSS"
    return _half(x)


def regular_time(b):
    """A végeredményből számolható-e: foci, kifejezetten rendes játékidős piac, vagy győztes (moneyline)."""
    return b.get("sport") == "Soccer" or "rendes játékidő" in (b.get("label") or "") or b.get("mtype") == "moneyline"


def by_winner(b, e):
    """Győztes-piac (hosszabbítással): a végeredmény + hosszabbítás alapján; döntetlen/büntetők esetén nem dönt."""
    sc, ot = e.get("fulltimeScore") or {}, e.get("overtimeScore") or {}
    if sc.get("participant1Score") is None:
        return None
    h = float(sc["participant1Score"]) + float(ot.get("participant1Score") or 0)
    a = float(sc["participant2Score"]) + float(ot.get("participant2Score") or 0)
    if h == a:
        return None
    o = str(b.get("outcome"))
    return {"1": "WIN" if h > a else "LOSE", "2": "WIN" if a > h else "LOSE"}.get(o)


def by_score(b, h, a):
    """Foci, rendes játékidő: a fogadás eredménye a végeredményből (vagy None)."""
    mt, o, line = b.get("mtype"), str(b.get("outcome")), float(b.get("line") or 0)
    if mt == "1x2":
        win = {"1": h > a, "X": h == a, "2": h < a}.get(o)
        return None if win is None else ("WIN" if win else "LOSE")
    if mt == "bothteamsscore":
        yes = h > 0 and a > 0
        return {"Yes": "WIN" if yes else "LOSE", "No": "LOSE" if yes else "WIN"}.get(o)
    if mt == "totals":
        g = h + a
        if o == "Over":
            return _asian(g - line, line)
        if o == "Under":
            return _asian(line - g, line)
    if mt == "spreads":
        if o == "1":
            return _asian(h - a + line, line)
        if o == "2":
            return _asian(a - h - line, line)
    return None


def by_code(b, e):
    """Klasszikus fogadás: esemény-kód + tipp a szelvényről."""
    m = re.search(r"esemény-kód (\d+), tipp (\d+)", b.get("tm_tip") or "")
    if not m:
        return None
    code, tip = m.group(1).lstrip("0"), int(m.group(2))
    for mk in e.get("markets") or []:
        if str(mk.get("realNo") or "").lstrip("0") == code:
            for o in mk.get("outcomes") or []:
                if o.get("no") == tip:
                    return MAP.get(str(o.get("result") or "").lower())
    return None


def settle_free(bets, cfg, now, settle_fn, after_hours=3):
    """Az esedékes nyitott fogadások ingyenes elszámolása. settle_fn(b, eredmény, idő). Visszaad: lezárt fogadások."""
    done, cache = [], {}
    for b in bets:
        if b["status"] != "open" or now < parse_time(b["start"]) + dt.timedelta(hours=after_hours):
            continue
        eid = b.get("tm_id") if b.get("channel") == "classic" else b.get("cl_id")
        if not eid:
            if not regular_time(b):
                continue                   # név alapján csak a végeredményből számolható piacokat
            eid = f"név:{b['home']}|{b['away']}|{b['start']}"
        if eid not in cache:
            try:
                cache[eid] = (find_by_name(b["home"], b["away"], parse_time(b["start"])) if str(eid).startswith("név:")
                              else find_event(eid, parse_time(b["start"]), b.get("home")))
            except Exception as ex:
                print(f"[eredmény] {eid}: {ex.__class__.__name__}: {str(ex)[:120]}")
                cache[eid] = None
        e = cache[eid]
        if not e:
            continue
        res = by_code(b, e) if b.get("channel") == "classic" else None
        sc = e.get("fulltimeScore") or {}
        if res is None and b.get("mtype") == "moneyline":
            res = by_winner(b, e)
        if res is None and regular_time(b) and b.get("mtype") != "moneyline" and sc.get("participant1Score") is not None:
            res = by_score(b, int(sc["participant1Score"]), int(sc["participant2Score"]))
        if res:
            settle_fn(b, res, now)
            b["settled_by"] = "tippmix"
            done.append(b)
    return done
