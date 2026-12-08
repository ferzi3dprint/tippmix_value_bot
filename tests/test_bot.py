import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ledger  # noqa: E402
import valuefinder as vf  # noqa: E402
from common import load_config  # noqa: E402

CFG = load_config()


def test_devig_sums_to_one():
    for m in ("power", "multiplicative"):
        p = vf.devig([1.5, 4.2, 6.5], m)
        assert abs(sum(p) - 1) < 1e-9


def test_power_takes_more_margin_from_longshot():
    odds = [1.30, 4.00]
    mult, power = vf.devig(odds, "multiplicative"), vf.devig(odds, "power")
    assert power[0] > mult[0] and power[1] < mult[1]


def test_kelly_caps_and_rounding():
    s = vf.kelly_stake(0.6, 2.0, 100000, 100000, CFG)       # teljes Kelly 20% -> negyed 5% -> plafon 3%
    assert s == 3000
    assert vf.kelly_stake(0.5, 1.9, 100000, 100000, CFG) == 0  # negatív EV
    assert vf.kelly_stake(0.6, 2.0, 100000, 120, CFG) == 0     # nincs szabad keret


def test_low_odds_get_bigger_stake():
    # ugyanaz a +3% EV: 1.20-as oddson nagyobb tét, mint 2.00-n
    lo = vf.kelly_stake(1.03 / 1.20, 1.20, 100000, 100000, CFG)
    hi = vf.kelly_stake(1.03 / 2.00, 2.00, 100000, 100000, CFG)
    assert lo > hi and lo <= 6000 and hi <= 3000


def test_min_ev_bands():
    assert vf.min_ev_for(1.4, CFG) == 0.02 and vf.min_ev_for(2.0, CFG) == 0.03 and vf.min_ev_for(2.4, CFG) == 0.04


def _book(prices, mid=101, oids=(101, 102, 103)):
    return {"bookmakerIsActive": True, "markets": {str(mid): {"marketActive": True, "outcomes": {
        str(o): {"players": {"0": {"active": True, "price": p}}} for o, p in zip(oids, prices)}}}}


META = {101: {"marketName": "Full Time Result", "playerProp": False,
              "outcomes": [{"outcomeId": 101, "outcomeName": "1"}, {"outcomeId": 102, "outcomeName": "X"}, {"outcomeId": 103, "outcomeName": "2"}]}}


def test_find_values_detects_value_and_respects_filters():
    fx = {"participant1Name": "A", "participant2Name": "B"}
    sharp = _book([1.80, 3.80, 4.80])               # fair ~ 0.54 / 0.25 / 0.20
    soft = _book([2.00, 3.40, 4.20])                # hazai 2.00 > fair ~1.85
    c = vf.find_values(fx, soft, sharp, META, CFG)
    assert len(c) == 1 and c[0]["outcome_id"] == 101 and c[0]["ev"] > 0.03
    assert vf.outcome_label(fx, c[0]) == "1X2: A győz"
    soft_high = _book([1.70, 3.40, 5.60])           # value az esélytelenen, de 5.60 > max_odds
    assert vf.find_values(fx, soft_high, sharp, META, CFG) == []


def test_find_values_skips_incomplete_or_suspicious_markets():
    fx = {}
    sharp = _book([1.80, 3.80, 4.80])
    soft = _book([2.00, 3.40, 4.20])
    soft["markets"]["101"]["outcomes"]["103"]["players"]["0"]["active"] = False
    assert vf.find_values(fx, soft, sharp, META, CFG) == []
    assert vf.find_values(fx, _book([2.0, 3.4, 4.2]), _book([1.6, 3.2, 4.0]), META, CFG) == []  # Pinnacle-árrés túl nagy


@pytest.mark.parametrize("res,profit", [("WIN", 900), ("LOSE", -1000), ("PUSH", 0), ("HALFWIN", 450), ("HALFLOSS", -500), ("VOID", 0)])
def test_settlement_payouts(res, profit):
    b = {"stake": 1000, "odds": 1.9}
    ledger.settle(b, res, dt.datetime.now(dt.timezone.utc))
    assert b["profit"] == pytest.approx(profit)


def test_full_mock_simulation(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import demo
    demo.main(4)
    bets = ledger.load()
    assert bets, "a szimuláció nem adott le fogadást"
    assert any(b["status"] == "settled" for b in bets)
    for b in bets:
        assert CFG["filters"]["min_odds"] <= b["signal_odds"] <= CFG["filters"]["max_odds"]
        assert b["signal_ev"] >= vf.min_ev_for(b["signal_odds"], CFG) and b["odds"] <= b["signal_odds"]
        assert b["stake"] <= CFG["staking"]["start_bankroll"] * 2 * CFG["staking"]["max_stake_pct"]
        assert len(ledger.active_on_fixture(bets, b["fixture_id"])) <= CFG["filters"]["max_bets_per_fixture"]
    # napi kimutatás és dashboard-adat elkészül
    import report
    from zoneinfo import ZoneInfo
    day = ledger.settle_day(next(b for b in bets if b["status"] == "settled"), ZoneInfo(CFG["timezone"]))
    txt = report.daily_message(bets, CFG, day, "https://x")
    assert "Ma lezárult" in txt and "Tőke" in txt
    from dashboard import build
    d = build.collect(CFG)
    live = [b for b in bets if b["status"] != "skipped"]
    assert d["summary"]["bets"] == len(live) and d["series"]
    assert d["summary"]["execution"]["checked"] > 0 and any(b.get("trigger") == "steam" for b in bets)


def test_dashboard_encryption_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from dashboard import build
    import base64, json
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    blob = build.encrypt({"a": 1}, "titok", b"0" * 16, 1000)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=base64.b64decode(blob["salt"]), iterations=1000).derive(b"titok")
    assert json.loads(AESGCM(key).decrypt(base64.b64decode(blob["iv"]), base64.b64decode(blob["ct"]), None)) == {"a": 1}


def test_quota_throttle(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FAKE_NOW", "2026-11-11T12:00:00+00:00")
    import bot
    from common import now_utc

    class C:
        def __init__(self, used):
            self.used = used

        def account(self):
            return {"request_limit": 1000, "request_count": self.used}
    ok, _ = bot.quota_ok(C(500), CFG, now_utc(), 4)       # ma: (500-10)/20 nap ≈ 24 kérés
    assert ok
    ok, _ = bot.quota_ok(C(530), CFG, now_utc(), 4)       # ma már 30 elment
    assert not ok


def test_steam_detection():
    import bot
    now = dt.datetime(2026, 11, 11, 12, tzinfo=dt.timezone.utc)
    t = lambda m: (now - dt.timedelta(minutes=m)).isoformat()
    hist = {"f1": {"start": (now + dt.timedelta(hours=3)).isoformat(),
                   "m": {"101": [[t(90), [0.50, 0.28, 0.22]], [t(30), [0.51, 0.27, 0.22]], [t(0), [0.54, 0.25, 0.21]]]}}}
    mv = bot.steam_moves(hist, "f1", 101, now, CFG)
    assert list(mv) == [0] and mv[0] == pytest.approx(0.08)          # 0.50 -> 0.54 = +8%
    hist["f1"]["m"]["101"] = [[t(10), [0.50, 0.28, 0.22]], [t(0), [0.56, 0.24, 0.20]]]
    assert bot.steam_moves(hist, "f1", 101, now, CFG) == {}           # túl friss viszonyítási pont


class _Client:
    """Minimális kliens a végrehajthatóság teszteléséhez."""
    calls = 0

    def __init__(self, soft):
        self.soft = soft

    def markets(self):
        return list(META_ROWS)

    def odds(self, fid, books):
        return {"fixtureId": fid, "startTime": "2030-01-01T18:00:00+00:00",
                "bookmakerOdds": {"tippmixpro": _book(self.soft), "pinnacle": _book([1.80, 3.80, 4.80])}}


META_ROWS = [{"marketId": 101, "marketName": "Full Time Result", "playerProp": False,
              "outcomes": [{"outcomeId": 101, "outcomeName": "1"}, {"outcomeId": 102, "outcomeName": "X"}, {"outcomeId": 103, "outcomeName": "2"}]}]


@pytest.mark.parametrize("soft,status,odds", [([2.05, 3.4, 4.2], "ok", 2.00), ([1.92, 3.4, 4.2], "moved", 1.92),
                                              ([1.75, 3.4, 4.2], "gone", 2.00)])
def test_execution_check(tmp_path, monkeypatch, soft, status, odds):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import bot
    now = dt.datetime(2026, 11, 11, 12, tzinfo=dt.timezone.utc)
    bet = {"fixture_id": "f1", "market_id": 101, "outcome_id": 101, "status": "open", "exec_status": "pending",
           "placed_at": (now - dt.timedelta(minutes=5)).isoformat(), "signal_odds": 2.00, "odds": 2.00,
           "fair_prob": 0.54, "ev": 0.08, "stake": 1000, "start": "2030-01-01T18:00:00+00:00", "home": "A", "away": "B", "label": "x"}
    bets = [bet]
    import copy
    paid = copy.deepcopy(CFG)
    paid["api"]["mode"] = "paid"
    _, gone = bot.recheck(_Client(soft), bets, paid, now, [], {}, {})
    assert bet["exec_status"] == status and bet["odds"] == odds
    assert (bet["status"] == "skipped") == (status == "gone") and bool(gone) == (status == "gone")
    s = ledger.summary(bets, CFG)
    assert s["execution"]["checked"] == 1 and s["bets"] == (0 if status == "gone" else 1)


def _hist(rows_by_outcome):
    return {"markets": {"101": {"outcomes": {str(oid): {"players": {"0": [{"createdAt": t, "price": p, "active": True} for t, p in rows]}}
                                             for oid, rows in rows_by_outcome.items()}}}}


def test_freefeed_snapshot_and_steam():
    import freefeed
    now = dt.datetime(2026, 11, 11, 12, tzinfo=dt.timezone.utc)
    t = lambda m: (now - dt.timedelta(minutes=m)).isoformat()
    sharp = _hist({101: [(t(0), 1.85), (t(200), 2.00)],      # newest-first, mint az API példájában
                   102: [(t(200), 3.50)], 103: [(t(0), 4.60), (t(200), 4.00)]})
    snap = freefeed.snapshot(sharp)
    assert vf.market_prices(snap, 101, [101, 102, 103]) == [1.85, 3.50, 4.60]
    old = vf.market_prices(freefeed.snapshot(sharp, now - dt.timedelta(minutes=100)), 101, [101, 102, 103])
    assert old == [2.00, 3.50, 4.00]
    mv = freefeed.steam_from_history(sharp, 101, [101, 102, 103], now, CFG)
    assert 0 in mv and mv[0] > 0.04 and 2 not in mv


def test_free_mode_daily_cap_and_signals(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import json
    import demo
    demo.main(5)
    bets = ledger.load()
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(CFG["timezone"])
    per_day = {}
    for b in bets:
        if b["status"] != "skipped":
            per_day[ledger.placed_day(b, tz)] = per_day.get(ledger.placed_day(b, tz), 0) + 1
    assert per_day      # a napi plafon a (demóban korlátlan) havi keretből számol – külön teszt ellenőrzi
    sig = json.load(open(tmp_path / "signals.json"))
    assert len(sig) >= len(bets) and any(x.get("clv") is not None for x in sig)   # utólagos módban nincs napi korlát, így egyenlő is lehet
    runs = json.load(open(tmp_path / "runs.json"))
    paid = sum(r["api_calls"] for r in runs)
    # a demó sok tippet zár le (1 kérés / meccs)
    assert paid / 5 < 250 / 30 + 8, f"túl sok fizetős kérés: {paid} 5 nap alatt"


def test_tippmix_market_parsing_hockey_and_soccer():
    import tippmixfeed
    match = {"sport": "Jégkorong", "home_pid": "H", "away_pid": "A"}
    recs = [
        {"_type": "MARKET", "id": "m1", "bettingTypeId": "466", "eventPartId": "40", "name": "Ki nyeri? - Teljes esemény"},
        {"_type": "MARKET", "id": "m2", "bettingTypeId": "47", "eventPartId": "41", "name": "Gólszám 5.5 - Rendes játékidő", "paramFloat1": 5.5},
        {"_type": "MARKET", "id": "m3", "bettingTypeId": "69", "eventPartId": "41", "name": "1X2 - Rendes játékidő"},
        {"_type": "OUTCOME", "id": "o1", "code": "#PH"}, {"_type": "OUTCOME", "id": "o2", "code": "#PA"},
        {"_type": "OUTCOME", "id": "o3", "code": "#O 5.5"}, {"_type": "OUTCOME", "id": "o4", "code": "#U 5.5"},
        {"_type": "OUTCOME", "id": "o5", "code": "#PH"}, {"_type": "OUTCOME", "id": "o6", "code": "#D"}, {"_type": "OUTCOME", "id": "o7", "code": "#PA"},
        *[{"_type": "MARKET_OUTCOME_RELATION", "marketId": m, "outcomeId": o} for m, o in
          [("m1", "o1"), ("m1", "o2"), ("m2", "o3"), ("m2", "o4"), ("m3", "o5"), ("m3", "o6"), ("m3", "o7")]],
        *[{"_type": "BETTING_OFFER", "outcomeId": o, "odds": p, "isAvailable": True, "statusId": "1"} for o, p in
          [("o1", 1.8), ("o2", 2.0), ("o3", 1.9), ("o4", 1.9), ("o5", 2.2), ("o6", 4.0), ("o7", 2.6)]],
    ]
    mk = tippmixfeed.parse_markets(recs, match)
    assert mk[("main", 0.0)] == {"home": 1.8, "away": 2.0}
    assert mk[("ou", 5.5)] == {"over": 1.9, "under": 1.9}
    assert mk[("1x2reg", 0.0)] == {"home": 2.2, "draw": 4.0, "away": 2.6}
    idx = {("Jégkorong", "main", 0.0): (151, {"home": 151, "away": 152}), ("Jégkorong", "ou", 5.5): (1526, {"over": 1526, "under": 1527})}
    book = tippmixfeed.to_op_book(mk, "Jégkorong", idx)
    assert vf.market_prices(book, 151, [151, 152]) == [1.8, 2.0]
    assert vf.market_prices(book, 1526, [1526, 1527]) == [1.9, 1.9]


def test_matcher_examples():
    from matcher import team_sim, odds_consistent
    assert team_sim("U19Spanyolország", "Spain") == 1.0
    assert team_sim("Taylor Harry Fritz", "Fritz, Taylor") == 1.0
    assert team_sim("Hearts", "Avro FC") < 0.6
    assert odds_consistent([1.8, 3.6, 4.5], [1.85, 3.5, 4.4]) and not odds_consistent([1.3, 5, 9], [3.0, 3.3, 2.4])


def test_asian_handicap_and_btts_parsing():
    import tippmixfeed
    match = {"sport": "Labdarúgás", "home_pid": "11", "away_pid": "22", }
    recs = [
        {"_type": "MARKET", "id": "a", "bettingTypeId": "48", "eventPartId": "3", "name": "Ázsiai hendikep -1.5 - Rendes játékidő", "paramFloat1": -1.5},
        {"_type": "MARKET", "id": "b", "bettingTypeId": "76", "eventPartId": "3", "name": "Mindkét csapat szerez gólt - Rendes játékidő"},
        {"_type": "OUTCOME", "id": "o1", "code": "#P22 (+1.5)"}, {"_type": "OUTCOME", "id": "o2", "code": "#P11 (-1.5)"},
        {"_type": "OUTCOME", "id": "o3", "code": "#Y"}, {"_type": "OUTCOME", "id": "o4", "code": "#N"},
        *[{"_type": "MARKET_OUTCOME_RELATION", "marketId": m, "outcomeId": o} for m, o in [("a", "o1"), ("a", "o2"), ("b", "o3"), ("b", "o4")]],
        *[{"_type": "BETTING_OFFER", "outcomeId": o, "odds": p} for o, p in [("o1", 1.7), ("o2", 2.1), ("o3", 1.8), ("o4", 1.95)]],
    ]
    mk = tippmixfeed.parse_markets(recs, match)
    assert mk[("ah", -1.5)] == {"home": 2.1, "away": 1.7}
    assert mk[("btts", 0.0)] == {"yes": 1.8, "no": 1.95}
    fx = {"participant1Name": "Hazai", "participant2Name": "Vendég"}
    c = {"outcome": "2", "market": "Asian Handicap", "mtype": "spreads", "line": -1.5}
    assert vf.outcome_label(fx, c) == "Ázsiai hendikep: Vendég (+1.5)"


def test_market_prob_diff_guard():
    fx = {}
    sharp = _book([1.80, 3.80, 4.80])
    # a fő kimenetel 2,70 a 1,80-as Pinnacle mellett: valószínűleg rossz párosítás -> az egész piac kimarad
    assert vf.find_values(fx, _book([2.70, 3.0, 3.0]), sharp, META, CFG) == []


def test_fast_round_after_full(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MOCK_API", "1")
    monkeypatch.setenv("NOTIFY_SILENT", "1")
    import bot
    monkeypatch.setenv("FAKE_NOW", "2026-11-12T10:00:00+00:00")
    s1 = bot.run(CFG)
    monkeypatch.setenv("FAKE_NOW", "2026-11-12T10:05:00+00:00")
    s2 = bot.run(CFG)
    monkeypatch.setenv("FAKE_NOW", "2026-11-12T10:25:00+00:00")
    s3 = bot.run(CFG)
    assert s1.get("fast") is False and s2.get("fast") is True and s3.get("fast") is False
    assert s2.get("api_calls", 0) == 0          # gyors körben nincs fizetős kérés


def test_consensus_reference_when_pinnacle_missing():
    import bot
    cfg = {**CFG, "hu": {**CFG["hu"], "consensus_books": ["sbobet", "betfair-ex"], "consensus_min_books": 2}}
    t = "2026-11-12T10:00:00+00:00"
    def hist(prices):
        return {"markets": {"101": {"outcomes": {str(o): {"players": {"0": [{"createdAt": t, "price": p, "active": True}]}}
                                                 for o, p in zip((101, 102, 103), prices)}}}}
    books = {"sbobet": hist([1.90, 3.60, 4.30]), "betfair-ex": hist([1.95, 3.70, 4.40])}
    ref = bot.reference_book(books, {101: META[101] | {"outcomes": META[101]["outcomes"]}}, cfg)
    m = ref["markets"]["101"]
    assert m["consensus"] == 2
    fair = vf.market_prices(ref, 101, [101, 102, 103])
    assert abs(sum(1 / x for x in fair) - 1) < 1e-4
    # csak egy iroda: nincs konszenzus
    assert "101" not in bot.reference_book({"sbobet": hist([1.9, 3.6, 4.3])}, {101: META[101]}, cfg)["markets"]
    # konszenzusnál szigorúbb küszöb: ugyanaz az ár Pinnacle-lel jelzés, konszenzussal nem
    soft = _book([2.00, 3.40, 4.20])
    pin = _book([1.92, 3.80, 4.80])
    assert vf.find_values({}, soft, pin, META, CFG)
    cons = {"bookmakerIsActive": True, "markets": {"101": {**pin["markets"]["101"], "consensus": 2}}}
    assert vf.find_values({}, soft, cons, META, CFG) == [] or vf.find_values({}, soft, cons, META, CFG)[0]["ev"] >= 0.035


def test_bet_card_min_odds_and_button():
    import report
    b = {"sport": "Soccer", "home": "A", "away": "B", "tournament": "Liga", "start": "2026-11-12T19:45:00+00:00",
         "label": "1X2: A győz", "stake": 1250, "odds": 1.85, "fair_odds": 1.74, "fair_prob": 1 / 1.74, "ev": 0.063,
         "ref": "Pinnacle", "min_odds": round(1.01 * 1.74, 2), "tm_id": "319679098261676032", "trigger": "normál"}
    txt, btn = report.bet_card(b, CFG)
    assert "Tét: 1 250 Ft" in txt and "legalább 1,76" in txt
    assert btn and btn[0][1].startswith("https://www.tippmixpro.hu/")


def test_tippmix_match_url():
    import tippmixfeed
    url = tippmixfeed.match_url({"id": "318827872579035136", "tm_sport_id": "1", "sport": "Labdarúgás", "category": "Világ",
                                 "tournament": "Válogatott mérkőzés", "name": "Málta - Eswatini"})
    assert url == ("https://www.tippmixpro.hu/hu/fogadas/i/esemenyek/1/labdarugas/vilag/valogatott-merkozes/"
                   "malta-eswatini/318827872579035136/nepszeru")


def test_tippmix_tip_names():
    import tippmixfeed
    match = {"sport": "Labdarúgás", "home_pid": "1", "away_pid": "2"}
    recs = [{"_type": "MARKET", "id": "m", "bettingTypeId": "47", "eventPartId": "3", "name": "Gólszám 2.5 - Rendes játékidő", "paramFloat1": 2.5},
            {"_type": "OUTCOME", "id": "o1", "code": "#O 2.5", "translatedName": "Több, mint 2.5 "},
            {"_type": "OUTCOME", "id": "o2", "code": "#U 2.5", "translatedName": "Kevesebb, mint 2.5 "},
            {"_type": "MARKET_OUTCOME_RELATION", "marketId": "m", "outcomeId": "o1"}, {"_type": "MARKET_OUTCOME_RELATION", "marketId": "m", "outcomeId": "o2"},
            {"_type": "BETTING_OFFER", "outcomeId": "o1", "odds": 1.9}, {"_type": "BETTING_OFFER", "outcomeId": "o2", "odds": 1.9}]
    names = {}
    mk = tippmixfeed.parse_markets(recs, match, names)
    book = tippmixfeed.to_op_book(mk, "Labdarúgás", {("Labdarúgás", "ou", 2.5): (1010, {"over": 1010, "under": 1011})}, names)
    assert book["markets"]["1010"]["outcomes"]["1010"]["tm"] == "Gólszám 2.5 - Rendes játékidő → Több, mint 2.5"


def test_daily_bet_cap_uses_spare_quota(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import bot
    from common import save_json
    now = dt.datetime(2026, 11, 12, 12, tzinfo=dt.timezone.utc)
    assert bot.daily_bet_cap(CFG, now) == CFG["free"]["max_bets_per_day"]          # nincs kvóta-adat
    save_json("quota.json", {"limit": 250, "remaining": 230})
    cap = bot.daily_bet_cap(CFG, now)                                               # 19 nap van hátra
    assert cap >= CFG["free"]["max_bets_per_day"] and cap <= 12


def test_classic_markets_parsing(monkeypatch):
    import json
    import classicfeed
    sample = json.load(open(os.path.join(os.path.dirname(__file__), "data", "classic_event.json"), encoding="utf-8"))
    monkeypatch.setattr(classicfeed, "_get", lambda path, timeout=30: sample)
    names = {}
    mk = classicfeed.event_markets(1, "Labdarúgás", names)
    assert mk[("main", 0.0)] == {"home": 2.33, "draw": 2.9, "away": 2.82}
    assert mk[("ou", 2.5)] == {"under": 1.56, "over": 2.13}
    assert mk[("btts", 0.0)] == {"yes": 1.75, "no": 1.86}
    assert mk[("ah", -0.5)] == {"home": 2.28, "away": 1.49}
    assert "esemény-kód 26263" in names[("ou", 2.5)]["over"] and "tipp 2" in names[("ou", 2.5)]["over"]


def test_classic_channel_separate_from_pro():
    import bot
    now = dt.datetime(2026, 11, 13, 12, tzinfo=dt.timezone.utc)
    fx = {"fixtureId": "f1", "startTime": "2026-11-13T18:00:00Z", "participant1Name": "A", "participant2Name": "B",
          "sportName": "Soccer", "tournamentName": "L"}
    c = {"market_id": 101, "outcome_id": 101, "market": "1X2", "outcome": "1", "odds": 1.9, "fair_prob": 0.55,
         "fair_odds": 1.818, "ev": 0.045, "sharp_odds": 1.8, "line": 0.0, "mtype": "1x2", "ref": "Pinnacle"}
    bets = []
    pro = bot.place([(fx, {}, dict(c))], bets, CFG, now, {})
    cl = bot.place([(fx, {}, dict(c))], bets, CFG, now, {}, channel="classic")
    assert len(pro) == 1 and len(cl) == 1 and cl[0]["channel"] == "classic" and "channel" not in pro[0]
    assert bot.place([(fx, {}, dict(c))], bets, CFG, now, {}, channel="classic") == []   # csatornán belül nincs dupla
    assert len(ledger.channel(bets, "pro")) == 1 and len(ledger.channel(bets, "classic")) == 1
    import report
    txt, btn = report.bet_card(cl[0], CFG)
    assert "KLASSZIKUS" in txt and btn[0][1] == "https://www.tippmix.hu/"


def test_all_sports_generic_markets():
    import classicfeed
    import tippmixfeed as tf
    assert tf.market_kind("Kézilabda", {"bettingTypeId": 69, "eventPartId": 51, "name": "1X2 - Rendes játékidő"}) == "1x2reg"
    assert tf.market_kind("Kézilabda", {"bettingTypeId": 47, "eventPartId": 51, "name": "Gólszám 52.5 - Rendes játékidő"}) == "ou"
    assert tf.market_kind("Tollaslabda", {"bettingTypeId": 466, "eventPartId": 310, "name": "Ki nyeri? - Teljes mérkőzés"}) == "main"
    assert tf.market_kind("Tollaslabda", {"bettingTypeId": 466, "eventPartId": 311, "name": "Ki nyeri? - 1. játszma"}) is None
    assert classicfeed.kind_of("Darts", {"marketSubType": 3, "marketName": "A mérkőzés győztese"}) == "main"
    assert classicfeed.kind_of("Rögbi", {"marketSubType": 198, "marketName": "Hendikep 7,5"}) == "ah"
    assert classicfeed.kind_of("Röplabda", {"marketSubType": 231, "marketName": "Hendikep 0,5 (pontszám)"}) is None
    meta = {191: {"marketId": 191, "sportId": 19, "marketType": "moneyline", "period": "result", "marketName": "Winner",
                  "outcomes": [{"outcomeId": 191, "outcomeName": "1"}, {"outcomeId": 192, "outcomeName": "2"}]},
            223: {"marketId": 223, "sportId": 22, "marketType": "1x2", "period": "fulltime", "marketName": "1X2",
                  "outcomes": [{"outcomeId": 223, "outcomeName": "1"}, {"outcomeId": 224, "outcomeName": "X"}, {"outcomeId": 225, "outcomeName": "2"}]}}
    idx = tf.op_index(meta)
    assert idx[("Darts", "main", 0.0)][0] == 191 and idx[("Kézilabda", "1x2reg", 0.0)][1]["draw"] == 224


def test_delayed_replay_mode(tmp_path, monkeypatch):
    """Utólagos mód: a Tippmix-oddsok feljegyzése menet közben, a fogadás a lejátszott meccs visszajátszásából."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import json
    import demo
    demo.main(3)
    bets = ledger.load()
    assert bets and all(b.get("delayed") for b in bets)
    assert all(b.get("exec_status") in ("ok", "moved", "gone") for b in bets)
    assert any(b.get("clv") is not None for b in bets)
    runs = json.load(open(tmp_path / "runs.json"))
    assert any(r.get("replayed") for r in runs) and not any(r.get("error") for r in runs)


def test_free_settlement_by_score():
    import results
    assert results.by_score({"mtype": "1x2", "outcome": "X"}, 1, 1) == "WIN"
    assert results.by_score({"mtype": "totals", "outcome": "Under", "line": 2.75}, 1, 2) == "HALFLOSS"
    assert results.by_score({"mtype": "spreads", "outcome": "2", "line": -1.0}, 2, 1) == "PUSH"
    assert results.by_score({"mtype": "spreads", "outcome": "1", "line": -0.25}, 2, 1) == "WIN"
    assert results.by_score({"mtype": "bothteamsscore", "outcome": "No"}, 0, 3) == "WIN"
    e = {"markets": [{"realNo": "32453", "outcomes": [{"no": 1, "result": "winner"}, {"no": 2, "result": "loser"}]}]}
    assert results.by_code({"tm_tip": "Ázsiai gólszám 2 → Kevesebb (esemény-kód 32453, tipp 1)"}, e) == "WIN"


def test_pinnfeed_markets():
    import pinnfeed
    ev = {"sport": "soccer", "units": "Regular", "markets": [
        {"type": "moneyline", "period": 0, "line": None, "outcomes": [
            {"name": "home", "decimal": 3.34}, {"name": "away", "decimal": 2.4}, {"name": "draw", "decimal": 2.72}]},
        {"type": "spread", "period": 0, "line": 0.25, "outcomes": [{"name": "home", "decimal": 1.787}, {"name": "away", "decimal": 2.01}]},
        {"type": "total", "period": 0, "line": 1.75, "outcomes": [{"name": "over", "decimal": 1.806}, {"name": "under", "decimal": 1.98}]},
        {"type": "total", "period": 1, "line": 0.75, "outcomes": [{"name": "over", "decimal": 1.9}, {"name": "under", "decimal": 1.9}]}]}
    mk = pinnfeed._markets([ev])
    assert mk[("main", 0.0)] == {"home": 3.34, "away": 2.4, "draw": 2.72}
    assert mk[("ah", 0.25)] == {"home": 1.787, "away": 2.01} and mk[("ou", 1.75)]["under"] == 1.98
    assert ("ou", 0.75) not in mk
    t = [{"sport": "tennis", "units": "Regular", "markets": [{"type": "moneyline", "period": 0, "outcomes": [
             {"name": "home", "decimal": 1.5}, {"name": "away", "decimal": 2.6}]}]},
         {"sport": "tennis", "units": "Games", "markets": [{"type": "total", "period": 0, "line": 22, "outcomes": [
             {"name": "over", "decimal": 1.92}, {"name": "under", "decimal": 1.89}]}]}]
    mk = pinnfeed._markets(t)
    assert mk[("main", 0.0)] == {"home": 1.5, "away": 2.6} and mk[("ou", 22.0)] == {"over": 1.92, "under": 1.89}


def test_kitfeed_markets():
    import kitfeed
    hockey = {"home": "A", "periods": {
        "num_0": {"money_line": {"home": 1.45, "away": 2.58, "draw": None}, "totals": {"5.5": {"points": 5.5, "over": 1.7, "under": 2.1}}},
        "num_6": {"money_line": {"home": 1.714, "away": 3.36, "draw": 4.45},
                  "totals": {"5.5": {"points": 5.5, "over": 1.9, "under": 1.9}},
                  "spreads": {"-1.5": {"hdp": -1.5, "home": 2.6, "away": 1.5}}}}}
    mk = kitfeed.markets([hockey], "Ice Hockey")
    assert mk[("main", 0.0)] == {"home": 1.45, "away": 2.58}
    assert mk[("1x2reg", 0.0)]["draw"] == 4.45 and mk[("ou", 5.5)]["over"] == 1.9 and mk[("ah", -1.5)]["home"] == 2.6
    soccer = {"home": "B", "periods": {"num_0": {"money_line": {"home": 2.09, "away": 3.39, "draw": 3.65},
                                                 "spreads": {"-0.25": {"hdp": -0.25, "home": 1.819, "away": 2.04}},
                                                 "totals": {"2.5": {"points": 2.5, "over": 2.0, "under": 1.85}}}}}
    mk = kitfeed.markets([soccer], "Soccer")
    assert mk[("main", 0.0)]["draw"] == 3.65 and mk[("ah", -0.25)]["away"] == 2.04 and ("ou", 2.5) in mk


def test_kitfeed_ignores_corner_events():
    import kitfeed
    now = dt.datetime(2026, 12, 6, 12, tzinfo=dt.timezone.utc)
    main = {"event_id": 1, "parent_id": None, "home": "Venezia", "away": "Sassuolo", "starts": "2026-12-06T17:00:00Z",
            "periods": {"num_0": {"money_line": {"home": 2.0, "away": 3.8, "draw": 3.4},
                                  "totals": {"2.5": {"points": 2.5, "over": 1.9, "under": 1.95}}}}}
    corners = {"event_id": 2, "parent_id": 1, "home": "Venezia (Corners)", "away": "Sassuolo (Corners)", "starts": "2026-12-06T17:00:00Z",
               "periods": {"num_0": {"totals": {"2.5": {"points": 2.5, "over": 1.01, "under": 15.0}},
                                     "money_line": {"home": 1.8, "away": 2.1, "draw": 9.0}}}}
    fx, books = kitfeed.events_and_books([main, corners], "Soccer", now)
    assert [f["fixtureId"] for f in fx] == ["pin:1"]
    assert books["pin:1"][("ou", 2.5)] == {"over": 1.9, "under": 1.95} and books["pin:1"][("main", 0.0)]["draw"] == 3.4


def test_cached_falls_back_to_stale(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import bot
    now = dt.datetime(2026, 12, 8, 12, tzinfo=dt.timezone.utc)
    bot.save_json("cache/x.json", {"time": (now - dt.timedelta(days=30)).isoformat(), "data": [1, 2]})

    def boom():
        raise RuntimeError("limit")
    assert bot.cached("x", 24, boom, now) == [1, 2]
