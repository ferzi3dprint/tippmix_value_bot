"""Ellenőrzés: az ingyenes Tippmix-elszámolás egyezik-e az OddsPapi-elszámolással a már lezárt fogadásokon."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import results
from common import parse_time
bets = json.load(open("data/bets.json"))
ok = bad = none = 0
for b in bets:
    if b["status"] != "settled" or b.get("channel") != "classic":
        continue
    e = results.find_event(b["tm_id"], parse_time(b["start"]), b["home"])
    if not e:
        print("NINCS", b["home"], b["away"]); none += 1; continue
    r1 = results.by_code(b, e)
    sc = e.get("fulltimeScore") or {}
    r2 = results.by_score(b, int(sc["participant1Score"]), int(sc["participant2Score"])) if b["sport"] == "Soccer" and sc.get("participant1Score") is not None else None
    same = (r1 or r2) == b["result"] or ({r1, r2, b["result"]} <= {"PUSH", "VOID", "CANCELLED", None})
    ok += same; bad += not same
    print("OK " if same else "ELTÉR", b["home"], "-", b["away"], b["label"], "| odds:", b["result"], "| kód:", r1, "| pont:", r2, sc)
print("ÖSSZESEN egyezik", ok, "eltér", bad, "nincs", none)
