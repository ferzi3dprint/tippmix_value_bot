"""Diagnosztika: lejátszott meccsre lekérhető-e a Pinnacle-előzmény, és számít-e a keretbe."""
import json
from common import load_config
from oddsapi import OddsPapi

cfg = load_config()
c = OddsPapi(cfg)
print("fiók előtte:", json.dumps(c.account())[:300])
bets = json.load(open("data/bets.json"))
fid = next(b["fixture_id"] for b in reversed(bets) if b["status"] == "settled")
print("lejátszott meccs:", fid)
try:
    r = c._get("/v4/historical-odds", fixtureId=fid, bookmakers="pinnacle")
    bk = (r.get("bookmakers") or {}).get("pinnacle") or {}
    mk = bk.get("markets") or {}
    print("OK, piacok:", len(mk), "minta:", json.dumps(r)[:400])
except Exception as e:
    print("HIBA:", str(e)[:300])
print("fiók utána:", json.dumps(c.account())[:300])
