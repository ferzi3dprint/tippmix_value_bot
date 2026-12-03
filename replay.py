"""Utólagos szimuláció („késleltetett mód”).

Az OddsPapi ingyenes csomagjában a Pinnacle-előzmény csak LEJÁTSZOTT meccsekre kérhető le (és nem számít a keretbe).
Ezért:
  1. menet közben a bot csak a Tippmix-oddsokat jegyzi fel (Tippmixpro + klasszikus) – kérés nélkül, időbélyeggel;
  2. a meccs után lekéri a Pinnacle teljes előzményét, és visszajátssza: minden feljegyzett időpontban ugyanazzal
     a logikával (EV-küszöb, Kelly, steam, 3 perces végrehajthatóság, CLV) eldönti, tett volna-e fogadást.

A fogadások ugyanabba a naplóba kerülnek („delayed”: true jelöléssel), így a dashboard és a statisztika változatlan.
"""
import datetime as dt
import gzip
import json
import os

from common import parse_time

def path():
    """Éles futásnál a repó snaps/ mappája (nem kerül commitba, a GitHub Actions cache őrzi); teszt/demó: a DATA_DIR-ben."""
    if os.getenv("SNAPS_FILE"):
        return os.getenv("SNAPS_FILE")
    if os.getenv("DATA_DIR"):
        return os.path.join(os.getenv("DATA_DIR"), "tippmix_snaps.json.gz")
    return os.path.join("snaps", "tippmix_snaps.json.gz")


def load():
    try:
        with gzip.open(path(), "rt", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, OSError, ValueError):
        return {}


def save(snaps):
    p = path()
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    tmp = p + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(snaps, f, separators=(",", ":"))
    os.replace(tmp, p)


def _flat(book):
    """{"mid:oid": ár}, {"mid:oid": Tippmix-tippnév}."""
    prices, names = {}, {}
    for mid, m in ((book or {}).get("markets") or {}).items():
        for oid, o in (m.get("outcomes") or {}).items():
            p = (((o.get("players") or {}).get("0")) or {}).get("price")
            if p:
                prices[f"{mid}:{oid}"] = float(p)
                if o.get("tm"):
                    names[f"{mid}:{oid}"] = o["tm"]
    return prices, names


def record(snaps, fx, so, cb, now):
    """Egy meccs Tippmix-oddsainak feljegyzése (csak a változások). fx: a bot meccs-szótára (könyvek nélkül)."""
    fid = fx["fixtureId"]
    s = snaps.setdefault(fid, {"fx": {k: v for k, v in fx.items() if k not in ("cl_book",)}, "pro": {}, "cl": {}, "names": {}})
    s["fx"].update({k: v for k, v in fx.items() if k not in ("cl_book",)})
    t = now.isoformat(timespec="seconds")
    for ch, book in (("pro", so), ("cl", cb)):
        if not book:
            continue
        prices, names = _flat(book)
        s["names"].setdefault(ch, {}).update(names)
        seen = s[ch]
        for k, p in prices.items():
            rows = seen.setdefault(k, [])
            if not rows or rows[-1][1] != p:
                rows.append([t, p])
        for k, rows in seen.items():                 # eltűnt kimenetel: lezárt / levett piac
            if k not in prices and rows and rows[-1][1] is not None:
                rows.append([t, None])
    seen = s.setdefault("seen", [])
    if not seen or seen[-1] != t:
        seen.append(t)


def book_at(s, ch, at):
    """A Tippmix-könyv állapota egy időpontban, a bot által használt szerkezetben."""
    markets = {}
    names = (s.get("names") or {}).get(ch) or {}
    for k, rows in (s.get(ch) or {}).items():
        p = None
        for t, v in rows:
            if parse_time(t) <= at:
                p = v
            else:
                break
        if p:
            mid, oid = k.split(":")
            markets.setdefault(mid, {"marketActive": True, "outcomes": {}})["outcomes"][oid] = {
                "players": {"0": {"price": p, "active": True}}, "tm": names.get(k)}
    return {"bookmakerIsActive": True, "suspended": False, "markets": markets}


def times(s, until):
    """A feljegyzési időpontok a kezdés előtti határig."""
    return [parse_time(t) for t in (s.get("seen") or []) if parse_time(t) <= until]


def price_after(s, ch, key, at, within_minutes=30):
    """Az ár az első feljegyzésnél, amely legalább `at` időpontú (legfeljebb within_minutes-on belül)."""
    rows = (s.get(ch) or {}).get(key) or []
    for t, v in rows:
        if parse_time(t) > at:
            break
    seen = [parse_time(t) for t in (s.get("seen") or []) if parse_time(t) >= at]
    if not seen or seen[0] - at > dt.timedelta(minutes=within_minutes):
        return "unknown"
    p = None
    for t, v in rows:
        if parse_time(t) <= seen[0]:
            p = v
    return p


def prune(snaps, now, keep_hours=36):
    """Már visszajátszott vagy túl régi meccsek törlése."""
    for fid in list(snaps):
        st = parse_time(snaps[fid]["fx"]["startTime"])
        if snaps[fid].get("done") or now - st > dt.timedelta(hours=keep_hours):
            del snaps[fid]
