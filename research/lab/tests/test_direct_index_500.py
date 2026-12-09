"""direct_index_500 (results/direct_index_500_prereg.md) on a fake panel: a leg under k % of the book is not traded,
an exit is sold in full, buys never borrow, the cash share and order counts, the pick by tracking error. Nothing
downloaded.

Run from research/lab:  python -m pytest tests/test_direct_index_500.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import direct_index as di
from lab.experiments import direct_index_500 as d5
from tests.test_direct_index import panel


@pytest.fixture(autouse=True)
def dv_targets(monkeypatch):
    """On the fake panel every name moves alike, so the tracking weights are not unique; the dollar volume weights
    (4:3:2:1) stand in for them to make the legs known."""
    orig = di.target
    monkeypatch.setattr(di, "target", lambda P, t, rule, n: orig(P, t, "dv", n))


def test_flat_prices_buy_once_and_then_nothing():
    P = panel(growth=0.0)
    b = d5.run(P, 0.005, np.datetime64("2008-01-01"))
    assert b["orders_first"] > 0 and b["orders_max"] == b["orders_first"]
    assert b["cash_mean"] >= -1e-12 and b["cash_max"] < 0.001                # only the first buy's cost is missing
    assert np.allclose(b["v"], 1.0)


def test_a_small_leg_is_left_and_its_money_stays_in_cash():
    P = panel(growth=0.0)
    big = d5.run(P, 0.50, np.datetime64("2008-01-01"))                   # every target (under 50 %) is too small
    assert big["orders_max"] == 0 and big["cash_mean"] == pytest.approx(1.0)


def test_an_exit_is_sold_in_full_and_buys_never_borrow():
    P = panel(T=500, growth=0.0, N=4)   # to 2008-05-14: exits at the February decision
    t = int(np.searchsorted(P.dates, np.datetime64("2008-02-28")))
    P.member[t:, 0] = False                                              # name 0 leaves the index in February
    b = d5.run(P, 0.005, np.datetime64("2008-01-01"))
    assert b["cash_max"] < 0.01 and min(b["v"]) > 0
    for k in (0.005, 0.01):
        s = d5.run(P, k, np.datetime64("2008-01-01"))
        assert s["cash_mean"] >= -1e-12


def test_tiny_exits_are_counted_at_the_start_size():
    P = panel(T=500, growth=0.0, N=4)   # to 2008-05-14: exits at the February decision
    t = int(np.searchsorted(P.dates, np.datetime64("2008-02-28")))
    P.member[t:, 3] = False
    small = d5.run(P, 0.005, np.datetime64("2008-01-01"), start_usd=2.0)
    large = d5.run(P, 0.005, np.datetime64("2008-01-01"), start_usd=1000.0)
    assert small["tiny_exits"] >= 1 and large["tiny_exits"] == 0


def test_stats_and_trials():
    P = panel(seed=4)
    s = d5.stats(d5.run(P, 0.01, np.datetime64("2008-01-01")))
    assert s["te"] < 0.01 and {"orders_mean", "cash_mean", "tiny_orders"} <= set(s)
    assert [t["id"] for t in d5.TRIALS] == ["hand:direct_index_500:k050", "hand:direct_index_500:k100"]
    assert d5.RULE == "te" and d5.N == 100 and di.COST == 0.0005
