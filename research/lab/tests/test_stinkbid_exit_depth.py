"""stinkbid_exit_depth (results/stinkbid_exit_depth_prereg.md) on hand built books and minutes: the walk over several
levels, an order larger than the book, crossed and empty books, kPEPE's scale, the stressed set, the limit per coin, the
fills' limits with and without it, the stored numbers' check, the reading. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_exit_depth.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import polars as pl
import pytest

from lab.experiments import event_books_capital as eb
from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_exit_depth as x
from lab.experiments import stinkbid_s1 as s1
from lab.ops import trial_audit

M, H = s1.MIN_US, s1.HOUR_US


def test_numbers_are_the_preregistered():
    assert x.SIZES == (50, 100, 250, 500, 1000, 2000) and x.SLOTS == 9216
    assert (x.MIN_COVER, x.MIN_STRESSED, x.MAX_TRIP, x.DIP, x.LOOK_US) == (0.90, 30, 20.0, 0.04, 6 * H)
    assert (x.MAKER, x.TAKER, x.PROXY, x.REAL, x.LEVERAGE, x.COST) == (1.5, 4.5, 250.0, 150.0, (1, 2), "20")
    rows = [d for d in trial_audit.DECLARED if d[0] == x.NAME]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])


def test_walk_over_several_levels():
    # mid 100, 250 USD is 2.5 coins: 1 at 99, 1 at 98, 0.5 at 96 = 245
    assert x.walk([99.0, 98.0, 96.0], [1.0, 1.0, 5.0], 250, 100.0) == pytest.approx((1 - 245 / 250) * 1e4)
    assert x.walk([99.0, 98.0], [1.0, 1.0], 100, 100.0) == pytest.approx(100)         # exactly the first level
    assert x.walk([99.0], [9.0], 50, 100.0) == pytest.approx(100)                     # the half spread, whatever the size


def test_an_order_larger_than_the_book_is_unfilled():
    assert x.walk([99.0, 98.0], [1.0, 1.0], 201, 100.0) == math.inf
    v = x.exits([99.0, 98.0], [1.0, 1.0], [101.0])
    assert v[:2] == pytest.approx([100, 100]) and v[2:] == [math.inf] * 4


def test_crossed_and_empty_books():
    assert x.exits([100.0], [9.0], [100.0]) is None and x.exits([101.0], [9.0], [100.0]) is None
    assert x.exits([100.0], [9.0], []) is None and x.exits([], [], []) is None         # no mid
    assert x.exits([], [], [100.0]) == [math.inf] * 6                                 # nobody bids
    df = pl.DataFrame({"slot_us": [0, 1, 2, 3], "ts_us": [0, 1, 2, 3], "bid_px": [[99.0], [101.0], [], None],
                       "bid_sz": [[1e3], [1.0], [], None], "ask_px": [[101.0], [100.0], [101.0], None]},
                      schema_overrides={"bid_px": pl.List(pl.Float64), "bid_sz": pl.List(pl.Float64), "ask_px": pl.List(pl.Float64)})
    b = x.measured(df)
    assert b["broken"] == 2 and list(b["ts"]) == [0, 2] and b["cover"] == pytest.approx(2 / x.SLOTS)
    assert np.isfinite(b["cost"][0]).all() and np.isinf(b["cost"][1]).all() and math.isnan(b["mid"][1])


def test_kpepe_costs_the_same_as_the_coin_it_holds_a_thousand_of():
    px, sz, ask = [0.003662, 0.003661, 0.003660], [10_000.0, 20_000.0, 1e6], 0.003663
    kilo = x.exits(px, sz, [ask])
    one = x.exits([p / 1000 for p in px], [s * 1000 for s in sz], [ask / 1000])
    assert kilo == pytest.approx(one) and x.hl("PEPE") == "kPEPE" and x.hl("BTC") == "BTC"
    mid = (px[0] + ask) / 2
    q = 100 / mid                                                                      # 27,303 kPEPE: two levels
    assert kilo[1] == pytest.approx((1 - (10_000 * px[0] + (q - 10_000) * px[1]) / 100) * 1e4)
    b = {"ts": np.array([M, 2 * M]), "mid": np.array([mid, math.nan])}
    assert x.scale(b, {"t": np.array([0]), "c": np.array([mid])}) == 1
    assert x.scale(b, {"t": np.array([0]), "c": np.array([mid / 1000])}) == pytest.approx(1000)      # the run stops there


def test_quantiles_rank_an_unfilled_book_as_the_dearest():
    v = np.array([3.0, math.inf, 1.0, 2.0, 4.0])
    assert x.quantile(v, 0.5) == 3 and x.quantile(v, 0.75) == 4 and x.quantile(v, 0.9) is None and x.quantile(v, 1.0) is None
    w = np.arange(11.0)
    assert [x.quantile(w, p) for p in (0.5, 0.9, 0.99)] == pytest.approx(list(np.quantile(w, [0.5, 0.9, 0.99])))
    t = x.table(np.array([0, x.DAY_US, x.DAY_US + 1, 5, 6]), np.repeat(v[:, None], 6, axis=1))
    assert t["books"] == 5 and len(t["days"]) == 2 and t["sizes"][0]["unfilled"] == 1 and t["sizes"][0]["mean"] == 2.5
    assert x.table(np.array([], dtype=np.int64), np.zeros((0, 6))) == {"books": 0, "days": [], "sizes": []}


def minutes(lows: dict[int, float], n: int = 600, start: int = 0) -> dict:
    lo = np.full(n, 100.0)
    for i, v in lows.items():
        lo[i] = v
    return {"t": start + np.arange(n, dtype=np.int64) * M, "l": lo, "h": np.full(n, 100.0), "c": np.full(n, 100.0)}


def test_the_stressed_set_is_six_hours_after_a_finished_touch():
    end = x.touches(minutes({10: 50.0, 70: 96.0, 200: 96.1}))         # minute 10 has no hour before it, 200 is not deep enough
    assert list(end) == [71 * M]
    ts = np.array([71 * M - 1, 71 * M, 71 * M + 6 * H, 71 * M + 6 * H + 1])
    assert list(x.stressed(ts, end)) == [False, True, True, False]
    assert not x.stressed(ts, end[:0]).any()


def test_binance_fills_only_the_time_before_hyperliquids_first_full_hour():
    own = minutes({100: 90.0}, start=130 * M)                          # from minute 130 on: first full hour at 180
    spot = minutes({70: 90.0, 150: 90.0, 200: 90.0})
    wide, mine, first = x.both_venues(own, spot)
    assert first == 180 * M and list(mine) == [231 * M] and list(wide) == [71 * M, 151 * M, 231 * M]


def tab(costs, unfilled=(0,) * 6, books=30):
    return {"books": books, "sizes": [{"usd": u, "mean": c, "unfilled": n} for u, c, n in zip(x.SIZES, costs, unfilled)]}


def test_the_limit_is_the_largest_size_at_20_bps_with_every_book_filled():
    assert x.limit(tab([1, 2, 5, 13.9, 14.1, 30])) == 500 and x.limit(tab([1, 1, 1, 1, 1, 14.0])) == 2000
    assert x.limit(tab([15] * 6)) == 0 and x.limit(tab([1] * 6, books=29)) is None
    assert x.limit(tab([1] * 6, unfilled=(0, 0, 0, 1, 1, 1))) == 250


def test_the_reading_and_its_edges():
    r = x.reading({"A": 2000.0, "B": 250.0, "C": 100.0, "D": None, "E": None}, 103.0)
    assert r == {"coins": 3, "median": 250.0, "median_all": 103.0, "text": "the limit was the proxy"}
    assert [x.name(v) for v in (249.9, 150.0, 149.9)] == ["in between", "in between", "the limit is real"]
    assert x.reading({"A": None}, 103.0)["text"] == "not measured"


def test_only_the_exits_part_of_a_fills_limit_changes():
    def f(coin, how, i, o, t=0):
        return {"coin": coin, "how": how, "lim_in": i, "lim_out": o, "exit_t": t}
    fs = [f("A", "time", 1000.0, 10.0), f("A", "tp", 700.0, None), f("B", "time", 1000.0, 10.0),
          f("A", "time", 1000.0, 10.0, 5), f("A", "time", 150.0, 10.0, 5)]
    r = {"A": {"ratio": 2.0}, "B": {"ratio": 0.5}}
    assert list(x.per_fill(fs, r, {})) == [k.tightest(f) * r[f["coin"]]["ratio"] for f in fs] == [20, 1400, 5, 20, 20]
    # A's 1,000 USD: whole for the one exit, half for each of the two in one minute; B keeps the old one
    assert list(x.per_fill(fs, r, {"A": 1000.0, "B": None})) == [1000, 1400, 5, 500, 300]


def test_room_and_the_first_limit_that_binds():
    r = x.room(100.0, 1 / 60, 1.2, 0.12, 0.06)
    assert r == pytest.approx({"eur": 5000, "mean": 50, "lower": 25})
    c = {"net_year": 0.12, "weeks": [[7, 0.01], [7, 0.01]], "liquidations": 0, "bid_share": 1 / 60, "fade_share": 0.1}
    before = {"cells": [{**c, "leverage": lev, "cost": "20", "order_share": lev / 60} for lev in (1, 2, 3)], "eurusd": 1.0}
    pair = {"cells": [{"leverage": 1, "bids": {**c, "fade_share": 0.0}, "pair": c}], "eurusd": 1.0, "limit": {"fade": 1000.0}}
    rows = x.accounts(before, pair, [{"leverage": 1, "bids": {**c, "fade_share": 0.0}, "pair": c}], {"old": 100.0, "new": 400.0})
    assert [(r["book"], r["leverage"], r["cost"]) for r in rows] == [
        ("bids", 1, "20"), ("bids", 2, "20"), ("bids", 1, "9"), ("bids", 1, "20"), ("pair", 1, "9"), ("pair", 1, "20")]
    p = rows[-1]
    assert p["old"]["first"] == "bids" and p["old"]["bids"]["eur"] == pytest.approx(6000)
    assert p["new"]["first"] == "fade" and p["new"]["fade"]["eur"] == pytest.approx(10_000) and "fade" not in rows[3]["new"]


def test_the_stored_numbers_must_come_back():
    a = {"x": [1.0, None, "s"], "y": {"z": 3}}
    assert x.apart(a, {"x": [1.0, None, "s"], "y": {"z": 3}}) == 0
    assert 0 < x.apart({"x": 0.1 + 0.2}, {"x": 0.3}) < x.SAME
    for b in ({"x": [1.0 + 1e-9, None, "s"], "y": {"z": 3}}, {"x": [1.0, None], "y": {"z": 3}}, {"x": [1.0, 0, "s"], "y": {"z": 3}},
              {"x": [1.0, None, "s"]}):
        with pytest.raises(SystemExit):
            x.apart(a, b)
    assert x.plain({"a": np.float64(1), "_w": np.zeros(3), 1: {"_x": 1, "y": (1, 2)}}) == {"a": 1.0, "1": {"y": [1, 2]}}


def test_paper_exits_are_hyperliquids_closed_exits_by_time(tmp_path):
    t = x.LO + H
    head = "coin,level,fill_t,entry,exit_t,exit,how,net,open\n"
    for d, text in (("stinkbid", "venue," + head + f"hyperliquid,BTC,0.04,0,1,{t},1,time,0,False\nbinance_twin,BTC,0.04,0,1,{t},1,time,0,False\n"
                     f"hyperliquid,ETH,0.04,0,1,{t},1,tp,0,False\nhyperliquid,SOL,0.04,0,1,{x.HI},1,time,0,False\n"),
                    ("stinkbid_f2", head + f"kPEPE,0.07,0,1,{t},1,time,0,False\nFIL,0.04,0,1,{t},1,end,0,True\n")):
        (tmp_path / "paper" / d).mkdir(parents=True)
        (tmp_path / "paper" / d / "fills.csv").write_text(text, encoding="utf-8")
    assert x.paper_exits(tmp_path) == [{"book": "F1", "coin": "BTC", "level": 0.04, "at": t + M},
                                       {"book": "F2", "coin": "kPEPE", "level": 0.07, "at": t + M}]


def test_the_accounts_cost_is_back_at_9_after_the_20(monkeypatch):
    # pair_again charges the bids 20 bps only inside its block
    c = {"leverage": 1, "pair": {"fade_share": 0.1}, "fade": {"fade_share": 0.2}, "bids": {}, "weekly": {}}
    seen = []
    monkeypatch.setattr(eb, "fades_of", lambda *a: ([], {}))
    monkeypatch.setattr(eb, "rebuilt", lambda *a: [])
    monkeypatch.setattr(eb, "account", lambda *a: seen.append(eb.COST["bids"]) or {"_w": 1})
    monkeypatch.setattr(eb, "needs", lambda *a: {})
    monkeypatch.setattr(eb, "weekly", lambda *a: {})
    monkeypatch.setattr(eb, "check_bids", lambda f, b, lev: seen.append(k.JUDGED))
    monkeypatch.setattr(x, "apart", lambda *a: 0.0)
    out, worst = x.pair_again(None, None, {"cells": [c], "limit": {}, "eurusd": 1.0}, {})
    assert seen == [s1.COST] * 3 + ["20"] + [k.COSTS["20"]] * 2 and out == [{"leverage": 1, "bids": {}, "pair": {}}]
    assert eb.COST["bids"] == s1.COST and k.JUDGED == "9"


def test_the_stored_result_is_the_registered_one_and_makes_its_report():
    o = json.loads((x.RESULTS / f"{x.NAME}.json").read_text(encoding="utf-8"))
    md = (x.RESULTS / f"{x.NAME}.md").read_text(encoding="utf-8")
    assert x.markdown(o) == md and "proposes no real money and no larger size" in md and "nothing like 2025-10-10" in md
    assert max(o["check"].values()) <= x.SAME and o["trials"] == 0 and o["reading"]["text"] == x.name(o["reading"]["median"])
    assert all(v["limit"] == x.limit(v["stressed"]) for v in o["coins"].values() if not v["left_out"])
    old = next(r for r in o["accounts"] if (r["study"], r["book"], r["leverage"], r["cost"]) == (eb.NAME, "pair", 2, "9"))["old"]["bids"]
    assert (round(old["eur"]), round(old["mean"])) == (2877, 89)              # as results/event_books_capital.md says
