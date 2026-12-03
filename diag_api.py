"""Diagnosztika: számít-e a keretbe a lejátszott meccs historikus lekérése."""
import json, time
from common import load_config
from oddsapi import OddsPapi
c = OddsPapi(load_config())
cnt = lambda: c.account()["subscriptions"][0]["request_count"]
a = cnt()
bets = json.load(open("data/bets.json"))
fids = list(dict.fromkeys(b["fixture_id"] for b in bets if b["status"] == "settled"))[:3]
for f in fids:
    r = c._get("/v4/historical-odds", fixtureId=f, bookmakers="pinnacle,sbobet,marathonbet")
    print("OK", f, list((r.get("bookmakers") or {}).keys()))
time.sleep(2)
print("KERET előtte", a, "utána", cnt())
