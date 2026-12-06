"""Diagnosztika: ugyanaz a meccs a pinnapi és a PinnOdds forrásból (adatminőség)."""
import json, os, requests
for name, base, env in (("pinnapi", "https://pinnapi.com", "PINNAPI_API_KEY"), ("pinnodds", "https://pinnodds.com", "PINNODDS_API_KEY")):
    r = requests.get(base + "/kit/v1/markets", headers={"x-portal-apikey": os.getenv(env)}, params={"sport_id": 1, "event_type": "prematch"}, timeout=60)
    j = r.json()
    print("=====", name, j.get("last"), j.get("stale"), j.get("last_change"), len(j.get("events") or []))
    for ev in j.get("events") or []:
        if ev["home"] in ("Ham-Kam", "Getafe", "O'Higgins") and not ev.get("parent_id"):
            p0 = ev["periods"].get("num_0") or {}
            print(" ", ev["event_id"], ev["home"], ev["away"], ev.get("last"), "ML", p0.get("money_line"))
            print("    AH", {k: (v["home"], v["away"]) for k, v in sorted((p0.get("spreads") or {}).items(), key=lambda a: float(a[0]))})
            print("    meta", p0.get("meta"), "status", p0.get("status"))
