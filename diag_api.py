"""Diagnosztika: a kit/v1 sportazonosítók (PinnOdds próbakulccsal) + tenisz/hoki minta."""
import json, os, requests
k = os.getenv("PINNODDS_API_KEY")
H = {"x-portal-apikey": k}
for sid in range(1, 16):
    r = requests.get("https://pinnodds.com/kit/v1/markets", headers=H, params={"sport_id": sid, "event_type": "prematch"}, timeout=60)
    try:
        j = r.json()
    except Exception:
        print("SPORT", sid, r.status_code, r.text[:100]); continue
    evs = j.get("events") or []
    print("SPORT", sid, r.status_code, j.get("sport_name"), len(evs))
    if sid in (2, 4) and evs:
        for e in evs[:40]:
            if sid == 2 and "(Games)" not in e["home"] and not e.get("parent_id"):
                continue
            p0 = (e.get("periods") or {}).get("num_0") or {}
            print("  MINTA", sid, e["home"], "|", e["away"], "parent", e.get("parent_id"), "periods", list((e.get("periods") or {}).keys()),
                  "ml", p0.get("money_line"), "tot", list((p0.get("totals") or {}).items())[:2], "desc", p0.get("description"))
            break
        for e in evs[:3]:
            p = e.get("periods") or {}
            print("  PERIÓDUSOK", sid, e["home"], {k2: (v.get("description"), v.get("money_line")) for k2, v in p.items()})
