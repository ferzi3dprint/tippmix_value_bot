"""Felderítés: a klasszikus Tippmix eredmény-végpontja (POST /v2/tippmix/results)."""
import json, os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import classicfeed as cf
H = cf.H
r = requests.post(cf.API + "/v2/tippmix/results?compatibility=v1", headers=H, json={}, timeout=30).json()
print("KULCSOK", list(r.keys()), {k: v for k, v in r.items() if k != "events"})
print("ESEMÉNY", json.dumps(r["events"][0], ensure_ascii=False)[:2500])
f = requests.get(cf.API + "/v2/tippmix/results/filter?compatibility=v1", headers=H, timeout=30)
print("FILTER", f.status_code, f.text[:1500])
for body in [{"date": "2026-11-13"}, {"search": "Szlovénia"}, {"minDate": "2026-11-13T00:00:00+01:00", "maxDate": "2026-11-14T00:00:00+01:00"},
             {"eventId": 5553592}, {"page": 2, "pageSize": 50}]:
    x = requests.post(cf.API + "/v2/tippmix/results?compatibility=v1", headers=H, json=body, timeout=30)
    try:
        j = x.json(); ev = j.get("events") or []
        print("BODY", body, x.status_code, len(ev), [e.get("name") + " " + e.get("date", "") for e in ev[:3]], {k: v for k, v in j.items() if k != "events"})
    except Exception:
        print("BODY", body, x.status_code, x.text[:200])
