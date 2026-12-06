"""Diagnosztika: melyik Pinnacle-forrás kulcsa van beállítva (a kulcsot nem írja ki)."""
import os
for k in ("PINNFEED_API_KEY", "PINNAPI_API_KEY", "PINNWIRE_API_KEY"):
    v = os.getenv(k) or ""
    print("KULCS", k, "beállítva" if v else "NINCS", (v[:8] + "…") if v else "")
