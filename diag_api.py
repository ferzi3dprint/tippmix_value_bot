"""Diagnosztika: a havi keret állása."""
import json
from common import load_config
from oddsapi import OddsPapi
c = OddsPapi(load_config())
a = c.account()
def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("bookmakers", "api_key", "email", "sports")}
    if isinstance(o, list):
        return [strip(x) for x in o]
    return o
a = strip(a)
print("KERET:", json.dumps({k: v for k, v in a.items() if k not in ("api_key", "email")})[:3000])
