"""Diagnosztika: pinnapi és PinnOdds kulcs – a válasz szerkezete (a kulcsot nem írja ki)."""
import json, os, requests
for name, base, env in (("pinnapi", "https://pinnapi.com", "PINNAPI_API_KEY"), ("pinnodds", "https://pinnodds.com", "PINNODDS_API_KEY")):
    k = os.getenv(env) or ""
    print("=====", name, "KULCS", "beállítva" if k else "NINCS", len(k))
    if not k:
        continue
    H = {"x-portal-apikey": k}
    for path, params in (("/health", {}), ("/kit/v1/sports", {}), ("/kit/v1/markets", {"sport_id": 1, "event_type": "prematch"}),
                         ("/kit/v1/prematch/fixtures", {"sport_id": 1})):
        try:
            r = requests.get(base + path, headers=H, params=params, timeout=30)
        except Exception as e:
            print("HIBA", path, e); continue
        hd = {h: v for h, v in r.headers.items() if "limit" in h.lower() or "quota" in h.lower() or "remaining" in h.lower()}
        print("HTTP", name, path, params, r.status_code, len(r.text), hd)
        try:
            j = r.json()
        except Exception:
            print("   ", r.text[:300]); continue
        if isinstance(j, dict):
            evs = j.get("events")
            print("   KULCSOK", list(j.keys())[:15], "események:", len(evs) if isinstance(evs, list) else None)
            if isinstance(evs, list) and evs:
                print("   MINTA", json.dumps(evs[0], ensure_ascii=False)[:2500])
            elif not evs:
                print("   ", json.dumps(j, ensure_ascii=False)[:800])
        else:
            print("   LISTA", len(j), json.dumps(j[:3], ensure_ascii=False)[:800])
