"""stinkbid_capital (results/stinkbid_capital_prereg.md) on made-up minutes: the paths and the stored-fill check, how
many positions stand open, the margin account by hand (marks at the low, orders shrunk alike, income out, a
liquidation, costs), the weekly bootstrap, the order size limits and the reading. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_capital.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_s1 as s1

LO = s1.VALID[0]
DAY = 1440


def fill(a, b, lows, end, coin="BTC", level=0.04, how="time", closes=None):
    """A fill open from minute a to b; lows a number or one per minute; end the exit over the entry."""
    n = b - a + 1
    lows = np.full(n, float(lows)) if np.isscalar(lows) else np.array(lows, dtype=float)
    return {"coin": coin, "level": level, "fill_t": LO + a * s1.MIN_US, "exit_t": LO + b * s1.MIN_US, "entry": 1.0,
            "exit": end, "how": how, "gross": end - 1, "net": end - 1 - s1.COST, "a": a, "b": b, "lows": lows,
            "closes": np.full(n, 1.0) if closes is None else np.array(closes, dtype=float)}


def test_numbers_are_the_preregistered():
    assert len(k.COINS) == 20 == len(set(k.COINS)) and k.SLOTS == 60
    assert (k.LEVERAGE, k.MAINT, k.PART, k.GOAL_EUR, k.MAX_EUR) == ((1, 2, 3), 0.05, 0.05, 180.0, 10_000.0)
    assert k.EXPECT == {"stinkbid_s1": 346, "stinkbid_x17": 4261} and (k.DRAWS, k.SEED) == (10_000, 0)
    assert k.COSTS == {"9": pytest.approx(0.0009), "20": pytest.approx(0.002)}
    assert len({t["id"] for t in k.TRIALS}) == 6 and all(t["sharpe"] is None and t["n"] == 1 for t in k.TRIALS)


def test_paths_mark_the_low_and_carry_a_missing_minute():
    t = LO + np.array([0, 1, 3, 4], dtype=np.int64) * s1.MIN_US            # minute 2 is missing
    m = {"t": t, "l": np.array([9.0, 8.0, 7.0, 6.0]), "c": np.array([10.0, 9.5, 9.0, 8.5])}
    f = {"fill_t": int(t[0]), "exit_t": int(t[3]), "entry": 10.0}
    k.paths(m, [f], LO)
    assert (f["a"], f["b"]) == (0, 4)
    assert f["lows"] == pytest.approx([0.9, 0.8, 0.95, 0.7, 0.6])          # the gap: the last close, not a low
    assert f["closes"] == pytest.approx([1.0, 0.95, 0.95, 0.9, 0.85])


def test_same_as_stored_sees_one_changed_price(tmp_path):
    f = {"coin": "BTC", "level": 0.04, "fill_t": LO, "entry": 0.1 + 0.2, "net": 0.01}
    old, other = {**f, "fill_t": LO - 1}, {**f, "coin": "ADA"}
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"fills": [old, {**f, "vol": 0.5}, other]}), encoding="utf-8")
    assert k.same_as_stored([dict(f)], p, ("BTC",)) == {"fills": 1, "stored": 1, "equal": True}
    assert not k.same_as_stored([{**f, "entry": 0.3}], p, ("BTC",))["equal"]
    assert not k.same_as_stored([], p, ("BTC",))["equal"]


def test_concurrency_counts_minutes_cascades_and_days():
    fs = [fill(10, 19, 0.9, 1.03), fill(15, 24, 0.8, 0.95, "ETH"), fill(25, 29, 1.0, 1.0, "SOL"),
          fill(DAY + 5, DAY + 5, 0.5, 1.0)]
    c = k.concurrency(fs, 2 * DAY, cost=0.0)
    assert c["most"] == 2 and c["most_usd"] == 20 and c["cascades"] == 2     # 24 to 25 without a free minute: one run
    assert c["share"]["0"] == pytest.approx(1 - 21 / (2 * DAY)) and sum(c["share"].values()) == pytest.approx(1)
    w = {x["fills"]: x for x in c["worst"]}
    assert w[3]["minutes"] == 20 and w[3]["coins"] == 3 and w[3]["depth_usd"] == pytest.approx(-3.0)
    assert w[3]["net_usd"] == pytest.approx(10 * (0.03 - 0.05))
    assert c["worst"][0]["fills"] == 1 and w[1]["depth_usd"] == pytest.approx(-5.0)
    assert [b["fills"] for b in c["busy"]] == [3, 1] and c["busy_fills"] == 1


def test_account_pays_cost_marks_the_low_and_books_the_exit():
    r = k.account([fill(70, 130, 0.5, 1.03)], 1, 0.001, 2 * DAY, slots=2)      # an order of 50 on 100, over a full hour
    assert r["order_share"] == pytest.approx(0.5) and r["liquidations"] == 0
    assert r["lowest_ratio"] == pytest.approx((100 - 0.05 - 25) / 25)
    assert r["dd_low"] == pytest.approx(0.2505) and r["dd_close"] == pytest.approx(0.0005)
    assert r["net_year"] == pytest.approx((1.5 - 0.05) / 100 / (2 / 365.25))
    assert sum(w[1] for w in r["weeks"]) == pytest.approx(0.0145)


def test_leverage_scales_the_order_until_the_account_breaks():
    one, three = (k.account([fill(70, 100, 0.72, 1.03)], lev, 0.0, DAY, slots=1) for lev in (1, 3))
    assert three["net_year"] == pytest.approx(3 * one["net_year"]) and three["liquidations"] == 0
    assert one["lowest_ratio"] == pytest.approx(1.0) and three["lowest_ratio"] == pytest.approx(16 / 216)
    # at 0.68 the 3x account holds 4 on 204, 2 %: under the 5 %
    assert k.account([fill(70, 100, 0.68, 1.03)], 3, 0.0, DAY, slots=1)["liquidations"] == 1


def test_liquidation_costs_the_account_and_pays_in_again():
    lows = np.full(31, 0.9)
    lows[10] = 0.68                                                       # 4 left on 204: 2 %, under 5 %
    r = k.account([fill(70, 100, lows, 1.03), fill(90, 95, 1.0, 1.03, "ETH", level=0.07),
                   fill(130, 140, 1.0, 1.03, "SOL")], 3, 0.0, DAY, slots=1)
    e = r["events"][0]
    assert r["liquidations"] == 1 and e["at"].endswith("01:20") and e["positions"] == 1
    assert e["ratio"] == pytest.approx(4 / 204) and e["ratio_closes"] == pytest.approx(1 / 3)
    assert e["worst"] == [["BTC", pytest.approx(-96)]]
    # all of E0 gone, the hour's later bid with it, then E0 again and +3 % of 300 on the next hour's fill
    assert r["net_year"] * DAY / 1440 / 365.25 == pytest.approx((-100 + 9) / 100)
    assert r["dd_low"] == pytest.approx(1.0)


def test_short_equity_shrinks_every_bid_alike():
    # the first loses 20 % of the account (order 50, exit 0.6): 80 left cover two bids of 50 at a factor 0.8
    fs = [fill(5, 10, 0.6, 0.6), fill(70, 80, 1.0, 1.1), fill(75, 85, 1.0, 1.1, "ETH", level=0.10)]
    r = k.account(fs, 1, 0.0, DAY, slots=2)
    assert r["least_factor"] == pytest.approx(0.8) and r["smaller"] == pytest.approx(2 / 3)
    assert r["net_year"] / 365.25 == pytest.approx((-20 + 2 * 40 * 0.1) / 100)


def test_margin_of_an_open_position_is_not_free():
    # one of two slots open and at 0.8 at the full hour: 90 of equity less 40 of margin just cover the other bid's 50
    open_, bid = fill(50, 79, 0.8, 1.0, closes=np.full(30, 0.8)), fill(65, 70, 1.0, 1.0, "ETH")
    assert k.account([open_, bid], 1, 0.0, DAY, slots=2)["least_factor"] == pytest.approx(1.0)
    before = fill(5, 8, 0.8, 0.8, "SOL")                                    # 10 lost earlier in the hour: 40 for 50
    assert k.account([before, open_, bid], 1, 0.0, DAY, slots=2)["least_factor"] == pytest.approx(0.8)


def test_income_leaves_on_the_first_so_it_covers_no_later_loss():
    n = 40 * DAY                                                            # December 2022 into January 2023
    win, loss = fill(100, 110, 1.0, 1.4), fill(35 * DAY + 5, 35 * DAY + 10, 0.8, 0.8)
    later = fill(35 * DAY + 65, 35 * DAY + 70, 1.0, 1.0)
    r = k.account([win, loss, later], 1, 0.0, n, slots=1)
    assert r["least_factor"] == pytest.approx(0.8)                          # the 40 earned are out
    r = k.account([{**win, "a": 32 * DAY, "b": 32 * DAY + 10}, loss, later], 1, 0.0, n, slots=1)
    assert r["least_factor"] == pytest.approx(1.0)                          # earned after the first: still there
    assert k.month_hours(LO, 40 * 24) == {0, 31 * 24}


def test_weeks_and_the_lower_end():
    w = np.arange(0, 24 * 17 + 1, dtype=float)
    b = k.weeks(w)
    assert [x[0] for x in b] == [7, 7, 3] and b[2][1] == pytest.approx(0.72)
    assert k.lower_year([[7, 0.01]] * 5) == pytest.approx(0.01 / 7 * 365.25)
    mixed = [[7, 0.05], [7, -0.04], [7, 0.02], [7, -0.01]]
    assert k.lower_year(mixed) < 0.005 * 365.25 / 7 and k.lower_year(mixed) == k.lower_year(mixed)


def test_ratio_uses_common_minutes_and_full_days():
    t = LO + np.arange(2 * DAY + 100, dtype=np.int64) * s1.MIN_US
    bn = (t, np.full(len(t), 100.0))
    hl = (t[50:], np.r_[np.full(DAY - 50, 10.0), np.full(DAY, 30.0), np.full(100, 10.0)])
    r = k.ratio(hl, bn)
    assert r["minutes"] == 2 * DAY + 50 and r["days"] == 1                # the first day misses 50 minutes
    assert r["p50"] == pytest.approx(0.3) and 0.1 < r["ratio"] < 0.3


def test_limits_share_a_minute_and_look_at_time_exits_only():
    fs = [fill(5, 9, 1, 1, level=0.04), fill(5, 20, 1, 1.03, level=0.07, how="tp"), fill(9, 12, 1, 1, level=0.10)]
    t = LO + np.arange(12, dtype=np.int64) * s1.MIN_US                    # minute 12 is not stored
    k.limits(fs, {"BTC": (t, np.arange(12) * 1000.0)})
    assert fs[0]["lim_in"] == pytest.approx(125) == fs[1]["lim_in"]         # 5 % of 5,000 for two orders
    assert fs[0]["lim_out"] == pytest.approx(225) == fs[2]["lim_in"]        # an exit and a fill in minute 9
    assert fs[1]["lim_out"] is None and fs[2]["lim_out"] == 0
    assert k.tightest(fs[0]) == pytest.approx(125) and k.tightest(fs[2]) == 0
    z = k.size(fs, {"BTC": {"ratio": 0.1, "p10": 0.05, "p90": 0.2}})
    assert z["limit"]["p50"] == pytest.approx(12.5) and z["limit_high"]["p50"] == pytest.approx(25)
    assert [c["fill"]["n"] for c in z["cells"]] == [1, 1, 1] and z["cells"][1]["time_exit"] == {"n": 0}


def cell(lev=1, liq=0, net=0.3, week=0.006, cost="9"):
    return {"cost": cost, "leverage": lev, "liquidations": liq, "net_year": net, "order_share": lev / 60,
            "weeks": [[7, week]] * 4}


def test_needs_and_reading():
    z = {"limit": {"p10": 500.0}, "_all": np.array([100.0, 1000.0]), "cells": [{"both": {"n": 2, "p50": 300.0}}]}
    a = cell()
    a["needs"] = k.needs(a, z, 1.1)
    assert a["needs"]["mean"]["equity_eur"] == pytest.approx(7200)
    assert a["needs"]["mean"]["order_usd"] == pytest.approx(7200 * 1.1 / 60) and not a["needs"]["mean"]["binds"]
    assert a["needs"]["mean"]["too_big"] == 0.5 and a["needs"]["lower"]["equity_eur"] == pytest.approx(2160 / (0.006 / 7 * 365.25))
    assert k.reading([a])["text"] == "could carry the goal"
    for x in (cell(liq=1), cell(week=0.003), cell(week=-0.001), cell(cost="20")):
        x["needs"] = k.needs(x, z, 1.1)
        assert k.reading([x])["text"].startswith("too small for the goal")
    a["needs"] = k.needs(a, {**z, "limit": {"p10": 50.0}}, 1.1)             # the size limit binds
    assert not k.reading([a])["carries"]


def test_words_name_the_cell_the_liquidation_and_the_exit():
    z = {"limit": {"p10": 50.0}, "_all": np.array([100.0]), "cells": [
        {"coin": "XLM", "level": 0.04, "fill": {"n": 2, "p10": 574.0}, "both": {"n": 2, "p50": 300.0}},
        {"coin": "BTC", "level": 0.10, "fill": {"n": 0}, "both": {"n": 0}}]}
    a = cell() | {"events": [], "lowest_at": "2025-10-10 21:20", "lowest_ratio": 0.183, "dd_low": 0.866, "dd_close": 0.188}
    b = cell(lev=3, liq=1) | {"events": [{"at": "2025-10-10 21:19", "positions": 47, "ratio_closes": 0.012}]}
    for c in (a, b):
        c["needs"] = k.needs(c, z, 1.1)
    t = "\n".join(k.words({"cells": [a, b], "size": z}))
    assert "without a liquidation is 1x: 7,200 EUR" in t and "The size limit binds there." in t
    assert "3x is liquidated at 2025-10-10 21:19 UTC with 47 positions" in t and "so not the lows alone" in t
    assert "XLM 4%) still takes 574 USD" in t


def test_forward_reads_the_last_row(tmp_path):
    d = tmp_path / "paper" / "stinkbid"
    d.mkdir(parents=True)
    (d / "journal.csv").write_text("day,equity_usd,dd,closed,net_bps\n2026-12-02,90,0,0,\n2026-12-03,90.5,0.01,2,25.0\n",
                                   encoding="utf-8")
    assert k.forward(tmp_path) == [{"book": "F1", "from": "2026-12-02", "to": "2026-12-03", "closed": 2, "net_bps": 25.0,
                                    "dd": 0.01, "equity_usd": 90.5}]


def test_a_changed_fill_stops_before_the_registry(tmp_path, monkeypatch):
    """The run stops, and registers nothing, unless both studies' stored fills come out."""
    hist = tmp_path / "hist"
    t = LO + np.arange(-120, 600, dtype=np.int64) * s1.MIN_US
    px = np.full(len(t), 100.0)
    for c in ("BTC", "ADA"):
        (hist / f"symbol={c}USDT").mkdir(parents=True)
        pl.DataFrame({"open_time_us": t, "high": px, "low": px, "close": px}).write_parquet(
            hist / f"symbol={c}USDT" / "2022-12.parquet")
    for n in k.EXPECT:
        (tmp_path / f"{n}.json").write_text('{"fills": []}', encoding="utf-8")
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    monkeypatch.setattr(k, "RESULTS", tmp_path)
    monkeypatch.setattr(k, "COINS", ("BTC", "ADA"))
    with pytest.raises(SystemExit, match="not the stored ones"):
        k.run(tmp_path, hist)
    assert not reg.exists()
