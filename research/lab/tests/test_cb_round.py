"""The Coinbase round (lab.paper.cb_round, cb_rules, cb_market; results/cb_round20_prereg.md): fills and fees by hand, one
decision a due day and never a late one, resting orders only on minutes after their placing, the loss stop, a second run
that books nothing, and the rules on made-up prices.

Run from research/lab:  python -m pytest tests/test_cb_round.py
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timezone

import pytest

from lab.paper import cb_market as K
from lab.paper import cb_round as R
from lab.paper import cb_rules as S
from lab.paper.cb_rules import Postpone


def ms(y, m, d, h=0, mi=0):
    return int(datetime(y, m, d, h, mi, tzinfo=timezone.utc).timestamp() * 1000)


TUE = ms(2026, 12, 15, 10, 12)              # a Tuesday


class Fake:
    """Every coin at 100 with a book of 0.1 % half spread; signals set by the test."""

    def __init__(self, now=TUE):
        self.px, self.down, self.closed, self.off = {}, set(), set(), set()
        self.size, self.mins, self.days, self.sig = 1e9, {}, {}, {}
        self.go(now)

    def go(self, now):
        self.now, self.today = now, R.ordinal(now)
        return self

    def load_products(self, coins):
        pass

    def product(self, c):
        if c in self.off:
            return None
        return {"open": c not in self.closed, "gone": False, "base_increment": "0.0001", "price_increment": "0.01",
                "base_min": 0.0001, "quote_min": 1.0}

    def gone(self, c):
        return c in self.off

    def price(self, c):
        return self.px.get(c, 100.0)

    def depth(self, c):
        if c in self.down:
            raise Postpone(f"{c}: no book")
        p = self.price(c)
        return [(p * 0.999, self.size), (p * 0.97, 1e9)], [(p * 1.001, self.size), (p * 1.03, 1e9)]

    def minutes(self, c, lo, hi):
        return [x for x in self.mins.get(c, []) if lo <= x[0] < hi]

    def bars(self, c, stale=False):
        x = self.days.get(c) or [100.0] * 350
        n = len(x)
        return [(self.today - n + i, *(v if isinstance(v, tuple) else (v, v, v, 1000.0))) for i, v in enumerate(x)]

    def get(self, k):
        if k not in self.sig:
            raise Postpone(f"no {k}")
        return self.sig[k]

    def fear_greed(self):
        return self.get("fng")

    def chain(self, metric, asset, n):
        return self.get((metric, asset))[-n:]

    def macro(self, name, n):
        return self.get(name)[-n:]

    def fees(self, c):
        return self.get("fees").get(c, [])

    def revenue(self, c):
        return self.get("revenue").get(c, [])

    def market_caps(self):
        return self.get("caps")

    def net_liquidity(self):
        return self.get("netliq")

    def listings(self):
        return self.get("listings")


def book(name, M):
    return R.step(R.fresh(name, M.now), M, name)


# ---------------------------------------------------------------- money

def test_a_buy_walks_the_book_and_pays_the_taker_fee():
    M = Fake()
    b = book("hold_btc", M)
    t = b["trades"][0]
    assert t["px"] == pytest.approx(100.1) and t["qty"] == pytest.approx(0.994, abs=1e-9)   # 100 / 1.005 / 100.1 cut to 4 places
    assert b["cash"] == pytest.approx(100 - 0.994 * 100.1 * 1.005)
    assert b["equity"] == pytest.approx(b["cash"] + 0.994 * 100) and b["fees"] == pytest.approx(0.994 * 100.1 * 0.005)
    assert b["day"]["paper_cost_bps"] == pytest.approx(0.994 * 100.1 / 100 * 60, rel=1e-6), "50 bps and 10 of spread"


def test_a_deeper_level_costs_more_and_over_one_percent_is_refused():
    M = Fake()
    M.size = 0.9                            # 0.9 coins on the best level, the rest 3 % away
    b = book("hold_btc", M)
    assert b["trades"][0]["px"] > 100.2
    M = Fake()
    M.size = 0.1
    b = book("hold_btc", M)
    assert not b["trades"] and b["refused"] == 1 and b["cash"] == 100 and "1 %" in b["notes"][0]["text"]


def test_half_and_half_spends_everything_once():
    b = book("hold_5050", Fake())
    assert sorted(b["pos"]) == ["BTC", "ETH"] and 0 <= b["cash"] < 0.2 and len(b["trades"]) == 2
    c = R.step(b, Fake(TUE + 30 * R.DAY_MS), "hold_5050")
    assert len(c["trades"]) == 2, "never touched again"


def test_steps_and_smallest_order():
    assert R.cut(1.23456789, "0.0001") == 1.2345 and R.cut(0.3, "0.1") == 0.3 and R.cut(7.9, "1") == 7
    b = R.step(R.fresh("value_avg", TUE), Fake(), "value_avg")
    assert len(b["trades"]) == 1 and 1.9 < b["trades"][0]["qty"] * b["trades"][0]["px"] <= 2, "2 USDC is above the minimum"
    w = R.fresh("value_avg", TUE)
    w["day"] = {"turnover": 0, "paper_cost_bps": 0, "model_cost_bps": 0, "trades": 0}
    assert not R.take(w, Fake(), "BTC", "buy", usd=0.9) and w["cash"] == 100, "under 1 USDC no order"


# ---------------------------------------------------------------- when

def test_due_days():
    d = date(2026, 12, 16).toordinal()      # a Wednesday
    assert date.fromordinal(R.due_day("week", d)) == date(2026, 12, 14)
    assert date.fromordinal(R.due_day("saturday", d)) == date(2026, 12, 12)
    assert date.fromordinal(R.due_day("month", d)) == date(2026, 12, 1) and R.due_day("day", d) == d
    assert R.due_day("week", date(2026, 12, 14).toordinal()) == date(2026, 12, 14).toordinal()
    assert R.dues_between("day", d - 3, d) == 2 and R.dues_between("day", d - 1, d) == 0
    assert R.dues_between("month", date(2026, 10, 1).toordinal(), date(2027, 1, 1).toordinal()) == 2


def test_one_decision_at_the_start_then_only_in_the_hours_of_a_due_day():
    M = Fake()
    M.sig["fng"] = 10
    b = book("fear_greed", M)
    assert list(b["pos"]) == ["BTC"] and b["decided"] == 1
    M.sig["fng"] = 90                       # greed on the same day: nothing is due any more
    b = R.step(b, M.go(TUE + R.HOUR_MS), "fear_greed")
    assert list(b["pos"]) == ["BTC"] and b["decided"] == 1
    b = R.step(b, M.go(ms(2026, 12, 16, 0, 12)), "fear_greed")
    assert not b["pos"] and b["decided"] == 2
    b = R.step(b, M.go(ms(2026, 12, 16, 1, 12)), "fear_greed")
    assert b["decided"] == 2 and len(b["trades"]) == 2


def test_a_missed_day_is_counted_and_never_made_up():
    M = Fake()
    M.sig["fng"] = 50
    b = book("fear_greed", M)
    M.sig["fng"] = 5
    b = R.step(b, M.go(ms(2026, 12, 18, 7, 12)), "fear_greed")      # Wednesday, Thursday and Friday's hours passed
    assert not b["trades"] and b["missed"] == 3 and b["decided"] == 1
    b = R.step(b, M.go(ms(2026, 12, 19, 5, 12)), "fear_greed")
    assert len(b["trades"]) == 1 and b["missed"] == 3, "the next day's own decision, at its own price"


def test_a_month_without_a_run_in_its_hours_is_missed_once():
    M = Fake()
    b = book("mom12", M)
    b = R.step(b, M.go(ms(2027, 1, 1, 9)), "mom12")
    b = R.step(b, M.go(ms(2027, 1, 2, 0, 12)), "mom12")
    assert b["missed"] == 1 and b["decided"] == 1


def test_no_order_book_no_trade_and_the_whole_decision_waits():
    M = Fake()
    M.sig["fng"], M.down = 10, {"ETH"}
    b = book("hold_5050", M)
    assert not b["trades"] and b["cash"] == 100 and "ETH" in b["waiting"], "BTC is not bought alone"
    M.down = set()
    b = R.step(b, M.go(TUE + 9 * R.HOUR_MS), "hold_5050")
    assert len(b["trades"]) == 2 and b["waiting"] is None, "a held book tries until it works"
    M.closed = {"BTC"}
    f = book("fear_greed", M)
    assert not f["trades"] and "does not trade" in f["waiting"]
    f = R.step(f, M.go(M.now + 6 * R.HOUR_MS), "fear_greed")
    assert f["missed"] == 1 and "start missed" in f["notes"][-1]["text"] and f["last"] is not None


def test_a_broken_answer_stops_only_its_own_book():
    M = Fake()
    M.sig["fng"] = None                     # a TypeError inside the rule
    b = book("fear_greed", M)
    assert b["waiting"].startswith("TypeError") and b["cash"] == 100


# ---------------------------------------------------------------- resting orders

def grid(M):
    return book("btc_grid", M)


def test_the_grid_fills_only_through_its_price_and_after_the_placing():
    M = Fake()
    b = grid(M)
    bid, offer = (next(o for o in b["orders"] if o["side"] == s) for s in ("buy", "sell"))
    assert bid["px"] == pytest.approx(100.1 * 0.95, abs=0.01) and offer["px"] == pytest.approx(100.1 * 1.05, abs=0.01)
    t0 = TUE // R.MIN_MS * R.MIN_MS
    M.mins["BTC"] = [(t0 - R.MIN_MS, 50.0, 100.0), (t0 + 5 * R.MIN_MS, bid["px"] * 0.999, 100.0)]
    b = R.step(b, M.go(TUE + R.HOUR_MS), "btc_grid")
    assert len(b["trades"]) == 1, "before the placing, and 0.1 % through, are no fills"
    cash = b["cash"]
    M.mins["BTC"] = [(t0 + 70 * R.MIN_MS, bid["px"] * 0.9979, 100.0)]
    M.px["BTC"] = 95.0
    b = R.step(b, M.go(TUE + 2 * R.HOUR_MS), "btc_grid")
    f = b["trades"][-1]
    assert f["kind"] == "maker" and f["px"] == bid["px"] and b["cash"] == pytest.approx(cash - f["qty"] * f["px"] * 1.0025)
    new = {o["side"]: o for o in b["orders"]}
    assert new["buy"]["px"] == pytest.approx(bid["px"] * 0.95, abs=0.01) and new["sell"]["ms"] == M.now, "both sides moved"
    n = len(b["trades"])
    assert len(R.step(b, M.go(M.now + 1000), "btc_grid")["trades"]) == n, "the same minutes are not read twice"


def test_after_a_gap_nothing_fills_backwards():
    M = Fake()
    b = grid(M)
    M.mins["BTC"] = [(TUE // R.MIN_MS * R.MIN_MS + k * R.MIN_MS, 50.0, 200.0) for k in range(1, 200)]
    b = R.step(b, M.go(TUE + 3 * R.HOUR_MS), "btc_grid")
    assert len(b["trades"]) == 1 and all(o["ms"] == M.now for o in b["orders"]) and "do not count" in b["notes"][-1]["text"]


def test_a_grid_level_the_market_has_passed_moves_on():
    M = Fake()
    b = grid(M)
    b["orders"] = []
    M.px["BTC"] = 112.0
    R.place_resting(b, M)
    assert {o["side"]: o["px"] for o in b["orders"]}["sell"] == pytest.approx(100.1 * 1.05 ** 3, abs=0.01)


def test_the_ladder_buys_deep_and_sells_ten_percent_higher():
    M = Fake()
    b = book("dip_ladder", M)
    assert len(b["orders"]) == 8 and not b["trades"]
    assert sorted(o["px"] for o in b["orders"] if o["coin"] == "BTC") == [70.0, 76.0, 82.0, 88.0]
    assert sum(o["qty"] * o["px"] * 1.0025 for o in b["orders"]) <= 100
    t = TUE // R.MIN_MS * R.MIN_MS
    M.mins["BTC"] = [(t + 10 * R.MIN_MS, 81.5, 90.0)]
    M.px["BTC"] = 85.0
    b = R.step(b, M.go(TUE + R.HOUR_MS), "dip_ladder")
    assert [x["px"] for x in b["trades"]] == [88.0, 82.0]
    sells = sorted(o["px"] for o in b["orders"] if o["side"] == "sell")
    assert sells == [pytest.approx(90.2), pytest.approx(96.8)]
    b = R.step(b, M.go(ms(2026, 12, 16, 0, 12)), "dip_ladder")          # a gap: placed again; then the new day's ladder
    assert len([o for o in b["orders"] if o["coin"] == "BTC" and o["side"] == "buy"]) == 2, "the filled rungs stay taken"
    M.mins["BTC"] = [(M.now // R.MIN_MS * R.MIN_MS + 5 * R.MIN_MS, 85.0, 91.0)]
    b = R.step(b, M.go(M.now + R.HOUR_MS), "dip_ladder")
    assert b["trades"][-1]["side"] == "sell" and b["trades"][-1]["px"] == pytest.approx(90.2)
    assert list(b["mem"]["rungs"]) == ["BTC 0.12"] and b["cash"] > 85


# ---------------------------------------------------------------- the stop

def test_at_thirty_percent_lost_it_buys_nothing_more_but_may_sell():
    M = Fake()
    M.sig["fng"] = 10
    b = book("fear_greed", M)
    M.px["BTC"] = 69.0
    b = R.step(b, M.go(TUE + R.HOUR_MS), "fear_greed")
    assert b["stopped"] == "2026-12-15" and b["pos"]
    M.sig["fng"] = 80
    b = R.step(b, M.go(ms(2026, 12, 16, 0, 12)), "fear_greed")
    assert not b["pos"] and b["cash"] > 60
    M.sig["fng"] = 5
    b = R.step(b, M.go(ms(2026, 12, 17, 0, 12)), "fear_greed")
    assert not b["pos"] and len(b["trades"]) == 2
    g = grid(Fake())
    M.px["BTC"] = 35.0
    g = R.step(g, M.go(TUE + R.HOUR_MS), "btc_grid")
    assert g["stopped"] and all(o["side"] == "sell" for o in g["orders"])
    h = book("hold_btc", Fake())
    assert R.step(h, M, "hold_btc")["stopped"] is None, "the comparison has no stop"


def test_a_coin_gone_from_coinbase_keeps_its_last_price_and_blocks_nothing():
    M = Fake()
    b = book("hold_5050", M)
    v = b["equity"]
    M.off = {"ETH"}
    b = R.step(b, M.go(TUE + R.HOUR_MS), "hold_5050")
    assert b["equity"] == pytest.approx(v)


# ---------------------------------------------------------------- the files

def test_a_second_run_books_nothing_and_the_day_has_one_row(tmp_path):
    M = Fake()
    M.sig["fng"] = 10
    one = R.run(tmp_path, M)
    two = R.run(tmp_path, M.go(TUE + 20 * 60_000))
    assert len(one) == 23 and len({b["start_ms"] for b in two.values()}) == 1
    for n in one:
        assert len(two[n]["trades"]) == len(one[n]["trades"]) and two[n]["cash"] == one[n]["cash"], n
    d = tmp_path / "paper" / "cbr_fear_greed"
    rows = list(csv.DictReader((d / "journal.csv").open(encoding="utf-8")))
    assert [r["date"] for r in rows] == ["2026-12-15"] and float(rows[0]["turnover"]) > 0.9
    R.run(tmp_path, M.go(ms(2026, 12, 16, 0, 12)))
    rows = list(csv.DictReader((d / "journal.csv").open(encoding="utf-8")))
    assert [r["date"] for r in rows] == ["2026-12-15", "2026-12-16"] and float(rows[1]["turnover"]) == 0
    assert json.loads((d / "state.json").read_text(encoding="utf-8"))["prereg"] == R.PREREG


def test_an_unreadable_record_stops_the_run(tmp_path):
    p = tmp_path / "paper" / "cbr_mvrv" / "state.json"
    p.parent.mkdir(parents=True)
    p.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        R.run(tmp_path, Fake())
    assert not (tmp_path / "paper" / "cbr_hold_btc").exists()


def test_no_prices_no_run_and_nothing_written(tmp_path):
    M = Fake()

    def down(coins):
        raise Postpone("api.coinbase.com: down")
    M.load_products = down
    with pytest.raises(RuntimeError):
        R.run(tmp_path, M)
    assert not (tmp_path / "paper").exists()


# ---------------------------------------------------------------- the rules

def test_twenty_books_as_registered_and_three_held():
    assert len(S.RULES) == 20 and len(S.HELD) == 3 and {r[2] for r in S.RULES.values()} == {"hold_btc", "hold_5050"}
    text = (R.Path(__file__).resolve().parents[1] / "results" / "cb_round20_prereg.md").read_text(encoding="utf-8")
    names = re.findall(r"^\d+\. `(\w+)`", text, re.M)
    assert names == list(S.RULES), "the registration's order and names"


def test_ethbtc_trend_holds_its_side_inside_the_band():
    M, m = Fake(), {}
    M.days["ETH"] = [100.0] * 199 + [103.0]
    assert S.ethbtc_trend(m, [], M)[1] == ["ETH"]
    M.days["ETH"] = [100.0] * 199 + [99.0]
    assert S.ethbtc_trend(m, [], M)[1] == ["ETH"], "1 % below: no change"
    M.days["ETH"] = [100.0] * 199 + [97.0]
    assert S.ethbtc_trend(m, [], M)[1] == ["BTC"]
    assert S.ethbtc_trend({}, [], M)[1] == ["BTC"]


def test_btc_gold_mom12_high52():
    M = Fake()
    M.days["PAXG"] = [100.0] * 349 + [110.0]
    assert S.btc_gold({}, [], M)[1] == ["PAXG"]
    M.days["BTC"] = [100.0] * 349 + [120.0]
    assert S.btc_gold({}, [], M)[1] == ["BTC"]
    M.days["ETH"] = [100.0] * 349 + [90.0]
    assert S.mom12({}, [], M) == ("hold", ["BTC"], 2)
    M.days = {c: [100.0] * 349 + [70.0] for c in S.LARGE} | {"ZEC": [100.0] * 349 + [99.0], "UNI": [100.0] * 349 + [81.0]}
    assert S.high52({}, [], M) == ("hold", ["ZEC", "UNI"], 5)


def test_alt_rotation_picks_its_five_at_the_switch_only():
    M, m = Fake(), {}
    M.days = {c: [100.0] * 349 + [130.0] for c in S.ALTS}
    for i, c in enumerate(("SUI", "SOL", "XRP", "ZEC", "NEAR")):
        M.days[c] = [(100.0, 100.0, 100.0, 9000.0 - i)] * 349 + [(130.0, 130.0, 130.0, 9000.0)]
    a = S.alt_rotation(m, [], M)
    assert a == ("hold", ["SUI", "SOL", "XRP", "ZEC", "NEAR"], 5)
    assert S.alt_rotation(m, a[1], M) is None
    M.days = {c: [100.0] * 349 + [70.0] for c in S.ALTS}
    assert S.alt_rotation(m, a[1], M) == ("hold", ["BTC"], 1)


def test_sentiment_value_and_network():
    M = Fake()
    for v, want in ((24, ["BTC"]), (75, [])):
        M.sig["fng"] = v
        assert S.fear_greed({}, [], M)[1] == want
    M.sig["fng"] = 25
    assert S.fear_greed({}, [], M) is None
    for v, w in ((0.9, 1.0), (2.0, 0.5), (3.5, 0.0)):
        M.sig["CapMVRVCur", "btc"] = [v]
        assert S.mvrv({}, [], M) == ("share", "BTC", w)
    M.sig["HashRate", "btc"] = [2.0] * 30 + [1.0] * 30
    assert S.hash_ribbons({}, [], M)[1] == []
    M.sig["HashRate", "btc"] = [1.0] * 30 + [2.0] * 30
    assert S.hash_ribbons({}, [], M) is None, "the price does not confirm"
    M.days["BTC"] = [100.0] * 340 + [105.0] * 10
    assert S.hash_ribbons({}, [], M)[1] == ["BTC"]
    m = {}
    M.sig["AdrActCnt", "btc"] = [100.0] * 335 + [110.0] * 30
    M.sig["AdrActCnt", "eth"] = [100.0] * 335 + [99.0] * 30
    assert S.active_users(m, [], M) == ("hold", ["BTC"], 2)
    M.sig["AdrActCnt", "btc"] = [100.0] * 335 + [99.0] * 30
    assert S.active_users(m, [], M)[1] == ["BTC"], "in between it stays"


def test_mvrv_trades_only_ten_points():
    M = Fake()
    M.sig["CapMVRVCur", "btc"] = [2.0]
    b = book("mvrv", M)
    n = len(b["trades"])
    assert b["pos"]["BTC"]["qty"] * 100 == pytest.approx(50, abs=0.6)
    M.sig["CapMVRVCur", "btc"] = [2.15]
    b = R.step(b, M.go(ms(2026, 12, 21, 0, 12)), "mvrv")
    assert len(b["trades"]) == n and b["decided"] == 2
    M.sig["CapMVRVCur", "btc"] = [2.6]
    b = R.step(b, M.go(ms(2026, 12, 28, 0, 12)), "mvrv")
    assert b["trades"][-1]["side"] == "sell" and b["pos"]["BTC"]["qty"] * 100 == pytest.approx(20, abs=0.6)


def test_fundamentals():
    M = Fake()
    up = lambda r: [1000.0 * 2] * 90 + [2000.0 * r] * 90  # noqa: E731
    M.sig["fees"] = {"ETH": up(1.5), "SOL": up(3), "SUI": up(1.1), "ADA": up(2), "NEAR": up(0.5), "SEI": [1.0] * 90 + [9.0] * 90}
    assert S.fee_growth({}, [], M) == ("hold", ["SOL", "ADA", "ETH"], 3), "SEI's fees are too small"
    M.sig["revenue"] = {c: [1e4] * 90 for c in S.TOKENS} | {"ENA": [1.0] * 90}
    M.sig["caps"] = {c: 1e6 * (i + 1) for i, c in enumerate(S.TOKENS)}
    order = list(S.TOKENS)
    assert S.price_fees({}, [], M)[1] == order[:4]
    assert S.price_fees({}, [order[5], order[8]], M)[1] == [order[5], *order[:3]], "sixth stays, ninth goes"
    M.sig["caps"]["AAVE"] = 0
    with pytest.raises(Postpone):
        S.price_fees({}, [], M)


def test_macro_and_stress():
    M = Fake()
    M.sig["nasdaq"] = M.sig["dollar"] = [100.0] * 199 + [101.0]
    assert S.nasdaq({}, [], M)[1] == ["BTC"] and S.dollar({}, [], M)[1] == []
    M.sig["netliq"] = (5.0, 4.0)
    assert S.net_liquidity({}, [], M)[1] == ["BTC"]
    m = {}
    M.sig["vix"] = [20.0] * 15 + [35.0, 30.0, 29.0, 28.5, 28.1]
    assert S.vix_calm(m, [], M)[1] == []
    M.sig["vix"] = [20.0] * 15 + [35.0, 30.0, 29.0, 28.5, 28.0]
    assert S.vix_calm(m, [], M)[1] == ["BTC"] and m["until"] == M.today + 30
    wave = [(x, x, x, 1000.0) for x in [100.0, 101.0] * 175]
    M.days["BTC"] = wave[:-1] + [(90.0, 90.0, 90.0, 1500.0)]
    assert S.panic_day({}, [], M)[1] == [], "the volume is missing"
    M.days["BTC"] = wave[:-1] + [(90.0, 90.0, 90.0, 2500.0)]
    m = {}
    assert S.panic_day(m, [], M)[1] == ["BTC"]
    M.days["BTC"] = wave
    M.today += 9
    assert S.panic_day(m, ["BTC"], M)[1] == ["BTC"]
    M.today += 1
    assert S.panic_day(m, ["BTC"], M)[1] == []


def test_value_avg_grows_by_two_a_week():
    M, m = Fake(), {}
    assert S.value_avg(m, [], M) == ("value", "BTC", 2.0)
    M.today += 7
    assert S.value_avg(m, [], M)[2] == 4.0
    M.today += 77
    assert S.value_avg(m, [], M)[2] == 26.0


def test_listing_breakout_takes_new_highs_after_day_thirty():
    M, m = Fake(), {}
    flat, high = [(10.0, 10.0, 10.0, 1e5)] * 44, (11.0, 11.0, 11.0, 5e4)
    M.days = {"NEW": flat + [high], "OLD": flat + [high], "LOW": flat + [(9.0, 9.0, 9.0, 1e6)], "THIN": flat + [(11.0, 11.0, 11.0, 10.0)]}
    M.sig["listings"] = [("NEW", M.today - 45), ("OLD", M.today - 130), ("LOW", M.today - 45), ("THIN", M.today - 45), ("X", M.today - 20)]
    assert S.listing_breakout(m, [], M) == ("hold", ["NEW"], 5)
    M.sig["listings"] = []
    M.days["NEW"] = flat + [high, (20.0, 20.0, 20.0, 1.0), (16.5, 16.5, 16.5, 1.0)]
    M.today += 2
    assert S.listing_breakout(m, ["NEW"], M)[1] == ["NEW"]
    M.days["NEW"] = flat + [high, (20.0, 20.0, 20.0, 1.0), (16.5, 16.5, 16.5, 1.0), (15.9, 15.9, 15.9, 1.0)]
    M.today += 1
    assert S.listing_breakout(m, ["NEW"], M)[1] == []


# ---------------------------------------------------------------- the live reader

def test_the_reader_asks_once_and_refuses_the_old(monkeypatch):
    asked = []

    def ask(url, tries=3):
        asked.append(url)
        if "alternative.me" in url:
            return {"data": [{"value": "9", "timestamp": str((TUE - 5 * R.DAY_MS) // 1000)}]}
        t = datetime.fromtimestamp((TUE - 120_000) / 1000, timezone.utc).isoformat()[:19] + ".5Z"
        return {"pricebook": {"time": t, "bids": [{"price": "1", "size": "1"}], "asks": [{"price": "2", "size": "1"}]}}
    monkeypatch.setattr(K, "ask", ask)
    monkeypatch.setattr(K.notify, "clock_ms", lambda: TUE)
    M = K.Live()
    for _ in range(2):
        with pytest.raises(Postpone, match="5 days old"):
            M.fear_greed()
    assert len(asked) == 1, "a failure is kept"
    with pytest.raises(Postpone, match="120 seconds old"):
        M.depth("BTC")


def test_a_half_open_market_is_closed():
    p = {"price": "5", "status": "online", "base_increment": "0.1", "price_increment": "0.01", "base_min_size": "0.1",
         "quote_min_size": "1"}
    assert K.slim(p)["open"] and not K.slim(p)["gone"]
    assert not K.slim({**p, "limit_only": True})["open"] and not K.slim({**p, "limit_only": True})["gone"]
    assert K.slim({**p, "is_disabled": True})["gone"] and K.slim({**p, "status": "delisted"})["gone"]


def test_the_net_liquidity_sum(monkeypatch):
    monkeypatch.setattr(K.notify, "clock_ms", lambda: ms(2026, 12, 5, 0, 12))

    def ask(url, tries=3):
        if "soma" in url:
            return {"soma": {"summary": [{"asOfDate": "2026-09-02", "total": "90"}, {"asOfDate": "2026-12-02", "total": "100e6"}]}}
        if "fiscaldata" in url:
            d = url.split("record_date:lte:")[1][:10]
            return {"data": [{"record_date": d, "account_type": K.TGA, "open_today_bal": "7"}]}
        return {"repo": {"operations": [{"operationDate": url[-10:], "totalAmtAccepted": 3e6}]}}
    monkeypatch.setattr(K, "ask", ask)
    assert K.Live().net_liquidity() == (100e6 - 7e6 - 3e6, 90 - 7e6 - 3e6)
