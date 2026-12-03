"""Felderítés: eredmény-végpont – lejátszott focimeccs teljes szerkezete, lapozás dátum szerint."""
import json, os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import classicfeed as cf
H = cf.H
j = requests.post(cf.API + "/v2/tippmix/results?compatibility=v1", headers=H, json={"search": "Szlovénia", "pageSize": 50}, timeout=30).json()
for e in j["events"]:
    if e["name"].startswith("Szlovénia - Svájc") or e["id"] == 5553592:
        print("FOCI", json.dumps(e, ensure_ascii=False)[:6000])
        break
j = requests.post(cf.API + "/v2/tippmix/results?compatibility=v1", headers=H, json={"search": "Hollandia - Görögország", "pageSize": 5}, timeout=30).json()
print("HG", [(e["id"], e["name"], e["date"], e.get("fulltimeScore"), e.get("overtimeScore")) for e in j["events"]])
j = requests.post(cf.API + "/v2/tippmix/results?compatibility=v1", headers=H, json={"search": "", "pageSize": 100, "page": 1, "sportId": None}, timeout=30).json()
import collections
print("EREDMÉNY-ÉRTÉKEK", collections.Counter(o.get("result") for e in j["events"] for m in e["markets"] for o in m["outcomes"]))
print("PONTSZÁM-MINTÁK", [(e["sport"]["name"], e.get("fulltimeScore"), e.get("overtimeScore")) for e in j["events"][:15]])
