"""Ellenőrzés: a nyitva maradt régi fogadások ingyenes elszámolása (szárazon, mentés nélkül)."""
import json, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import results
bets = json.load(open("data/bets.json"))
openb = [b for b in bets if b["status"] == "open"]
out = []
results.settle_free(openb, {}, dt.datetime.now(dt.timezone.utc), lambda b, r, w: out.append((b["home"], b["away"], b["label"], r)), 3)
print("ELSZÁMOLHATÓ", len(out), "/", len(openb))
for x in out: print("  ", x)
for b in openb:
    if not any(x[0] == b["home"] and x[2] == b["label"] for x in out):
        print("  NEM:", b["sport"], b["home"], b["away"], b["label"], b.get("channel"), b.get("tm_tip"))
