"""Diagnosztika: a havi keret állása."""
import json
from common import load_config
from oddsapi import OddsPapi
c = OddsPapi(load_config())
a = c.account()
print("KERET:", json.dumps({k: v for k, v in a.items() if k not in ("api_key", "email")})[:1500])
