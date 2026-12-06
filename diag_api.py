"""Diagnosztika: egy teljes bot-kör futtatása időméréssel és elakadás-figyeléssel (Telegram és mentés nélkül)."""
import faulthandler, sys, time, datetime as dt
faulthandler.dump_traceback_later(150, repeat=True, file=sys.stdout)
import bot, common
cfg = common.load_config()
cfg["notify"]["each_run_new_bets"] = False
t = time.time()
st = bot.run(cfg)
print("KÉSZ", round(time.time() - t), "mp", {k: st.get(k) for k in ("live_ref", "fixtures_checked", "candidates", "classic_candidates", "placed", "replayed", "error", "snapshots")}, flush=True)
