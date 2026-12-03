"""Felderítés: ingyenes eredmény-forrás a klasszikus Tippmix API-ban."""
import json, re, requests
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import classicfeed as cf
H = cf.H
for path in ["/v2/tippmix/event/5553592?compatibility=v1", "/v2/tippmix/results?compatibility=v1", "/v2/tippmix/event-results/5553592",
             "/v2/tippmix/results/5553592", "/tippmix/results", "/v2/tippmix/eventresults?compatibility=v1"]:
    for m in ("GET", "POST"):
        try:
            r = requests.request(m, cf.API + path, headers=H, json={} if m == "POST" else None, timeout=20)
            print(m, path, r.status_code, len(r.text), r.text[:300].replace("\n", " "))
        except Exception as e:
            print(m, path, "ERR", e)
h = requests.get("https://www.tippmix.hu/", headers=H, timeout=30).text
js = set(re.findall(r'src="([^"]+\.js[^"]*)"', h))
found = set()
for s in js:
    u = s if s.startswith("http") else "https://www.tippmix.hu" + s
    try:
        t = requests.get(u, headers=H, timeout=30).text
    except Exception:
        continue
    found |= set(re.findall(r'["\'`](/(?:v\d/)?tippmix/[a-zA-Z0-9_\-/${}.?=]+)', t))
    found |= set(re.findall(r'["\'`]([^"\'`]{0,60}[Rr]esult[^"\'`]{0,60})["\'`]', t))
print("VÉGPONTOK:")
for f in sorted(found)[:300]:
    print("  ", f)
