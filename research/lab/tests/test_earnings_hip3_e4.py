"""E4 (results/earnings_hip3_e4_prereg.md) on fake data: the HIP-3 fee (growth cut, scale), the listing and ticker
map, one event's window and returns, the volume filter against the day's median, costs on both legs and funding by
calendar days, the rules. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_earnings_hip3_e4.py
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from lab.experiments import earnings_hip3_e4 as e4


def test_fee_and_listing():
    assert e4.fee_bps({"growthMode": "enabled", "deployerFeeScale": "1.0"}) == pytest.approx(0.9)
    assert e4.fee_bps({"deployerFeeScale": "0.5"}) == pytest.approx(4.5)

    def poster(body):
        if body["type"] == "perpDexs":
            return [None, {"name": "xyz"}, {"name": "io"}]
        if body["dex"] == "xyz":
            return {"universe": [{"name": "xyz:NVDA", "growthMode": "enabled"}, {"name": "xyz:OLD", "isDelisted": True}]}
        return {"universe": [{"name": "io:NVDA"}, {"name": "io:AAPL"}]}

    lst = e4.listing(poster, pause=0)
    assert set(lst) == {"xyz:NVDA", "io:NVDA", "io:AAPL"}
    assert e4.ticker_fees(lst) == {"NVDA": pytest.approx(0.9), "AAPL": pytest.approx(9.0)}


class Panel:
    def __init__(self, R, dates, names):
        self._R, self.dates, self.names, self.T = R, dates, names, len(dates)

    def r_oo(self):
        return self._R


def ctx_of(T=30, N=2):
    dates = np.arange(np.datetime64("2017-01-02"), np.datetime64("2017-01-02") + T, dtype="datetime64[D]")
    R = np.zeros((T, N))
    R[10:16, 0] = 0.01                          # name 0 up 1 % a session around its event
    spy = np.zeros(T)
    spy[10:16] = 0.002
    return SimpleNamespace(S=Panel(R, dates, ["NVDA", "AAPL"]), spy=spy, ok=np.ones((T, N), bool))


def test_event_window_and_net():
    ctx = ctx_of()
    cands = {5: [(0, 15, 9)]}                   # E at session 15, entry at the open of 10, exit at the open of 16
    ev = e4.events(ctx, (5, 1, False), None, None, cands)
    assert len(ev) == 1 and ev[0]["a"] == 10 and ev[0]["days"] == 6
    assert ev[0]["name"] == pytest.approx(1.01 ** 6 - 1) and ev[0]["spy"] == pytest.approx(1.002 ** 6 - 1)
    x = e4.net(ev, ctx.S.names, {"NVDA": 0.9}, 0.9, 9.0)
    trade = 2 * ((0.9 + 3) + (0.9 + 3)) / 1e4
    assert x[0] == pytest.approx(1.01 ** 6 - 1.002 ** 6 - trade - 0.10 * 6 / 365)
    y = e4.net(ev, ctx.S.names, {}, 0.9, 9.0, cost_mult=2.0)    # not listed: the full fee, doubled
    assert y[0] == pytest.approx(1.01 ** 6 - 1.002 ** 6 - 2 * 2 * ((9 + 3) + (0.9 + 3)) / 1e4 - 0.10 * 6 / 365)


def test_volume_filter_uses_the_days_median():
    ctx = ctx_of()
    vs = np.full((30, 2), np.nan)
    vs[9] = [1.0, 2.0]                          # name 0 below the median of the day: filtered out
    cands = {5: [(0, 15, 9), (1, 15, 9)]}
    ev = e4.events(ctx, (5, 1, True), None, vs, cands)
    assert [r["j"] for r in ev] == [1]


def test_rules_on_a_steady_premium():
    rng = np.random.default_rng(1)
    days = np.arange(np.datetime64("2016-01-04"), np.datetime64("2026-11-01"), 3, dtype="datetime64[D]")
    ev = [{"j": 0, "a": 0, "day": d, "name": 0.012 + rng.normal(0, 0.01), "spy": 0.0, "days": 8} for d in days]
    j = e4.judge_variant(ev, ["NVDA"], {"NVDA": 0.9}, 0.9, 9.0, np.datetime64("2026-11-30"))
    assert j["pass"] and j["oos"]["net_bps"] > 20 and j["years"][2016]["events"] > 0
    ev0 = [dict(r, name=r["name"] - 0.012) for r in ev]
    assert not e4.judge_variant(ev0, ["NVDA"], {"NVDA": 0.9}, 0.9, 9.0, np.datetime64("2026-11-30"))["pass"]


def test_trials_and_main():
    assert len(e4.TRIALS) == 7 and e4.MAIN in e4.VARIANTS and e4.vname(e4.MAIN) == "e5_x1_vol"
