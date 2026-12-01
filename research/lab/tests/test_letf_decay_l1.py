"""L1 (results/letf_decay_l1_prereg.md) on made-up closes: the double short earns the drag in a choppy market and
loses in a trend, costs and funding come off, the monthly rebalance resets the legs, the split check catches an
unadjusted reverse split. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_letf_decay_l1.py
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from lab.experiments import letf_decay_l1 as l1


def days(n, start=date(2021, 1, 4)):
    return np.array([(start + timedelta(days=i)).isoformat() for i in range(n)])


def letf(index_ret, lev):
    return np.cumprod(np.r_[1.0, 1 + lev * np.asarray(index_ret)]) * 100


def test_choppy_market_pays_the_drag():
    r = np.tile([0.03, -0.03], 30)                       # up and down: the index ends a little lower
    d = days(len(r) + 1)
    px = {"SOXL": letf(r, 3), "SOXS": letf(r, -3)}
    eq = l1.simulate(d, px, {"SOXL": -0.5, "SOXS": -0.5}, 0.0)
    assert eq[-1] > 1.0 - 2 * l1.COST                     # both legs lost value: the shorts earned


def test_trend_hurts():
    r = np.full(21, 0.0125)                               # about +30 % in a straight month
    d = days(22)
    px = {"SOXL": letf(r, 3), "SOXS": letf(r, -3)}
    eq = l1.simulate(d, px, {"SOXL": -0.5, "SOXS": -0.5}, 0.0)
    assert eq[-1] < 0.85
    assert eq[-1] - 1 == pytest.approx(l1.straight_month({"SOXL": -0.5, "SOXS": -0.5}, (1.0125 ** 21) - 1)
                                       - l1.COST, abs=1e-3)


def test_costs_and_funding():
    d = days(366)
    flat = {"SOXL": np.full(366, 100.0), "SOXS": np.full(366, 50.0)}
    e0 = l1.simulate(d, flat, {"SOXL": -0.5, "SOXS": -0.5}, 0.0)
    e5 = l1.simulate(d, flat, {"SOXL": -0.5, "SOXS": -0.5}, 0.05)
    assert e0[0] == pytest.approx(1 - l1.COST)            # the start trades 1x gross
    assert e0[-1] == pytest.approx(e0[0])                 # flat prices: rebalances trade nothing
    assert e0[-1] - e5[-1] == pytest.approx(0.05, rel=0.03)


def test_monthly_rebalance_resets_the_legs():
    d = np.array(["2021-01-29", "2021-02-01", "2021-02-02"])
    px = {"TQQQ": np.array([100.0, 110.0, 110.0]), "QQQ": np.array([100.0, 100.0, 100.0])}
    eq = l1.simulate(d, px, {"TQQQ": -0.25, "QQQ": 0.75}, 0.0)
    e1 = (1 - l1.COST) - 0.25 * 0.10                      # the short lost 10 % of its quarter
    trade = abs(-0.25 * e1 - (-0.25 * 1.10)) + abs(0.75 * e1 - 0.75)
    assert eq[1] == pytest.approx(e1 - l1.COST * trade)
    assert eq[2] == pytest.approx(eq[1])


def test_split_check_catches_an_unadjusted_split():
    d = days(5)
    idx = np.array([100.0, 101.0, 102.0, 101.0, 100.0])
    raw = {"series": {s: {"splits": []} for s in l1.SYMS}}
    raw["series"]["SOXS"]["splits"] = [d[2]]
    px = {s: idx.copy() for s in l1.SYMS}
    px["SOXL"] = letf(np.diff(idx) / idx[:-1], 3)
    px["TQQQ"] = px["SOXL"].copy()
    good = letf(np.diff(idx) / idx[:-1], -3)
    px["SOXS"] = good.copy()
    assert l1.split_check(raw, d, px) == []
    px["SOXS"][2:] *= 10                                  # a 1:10 reverse split left in the closes
    assert l1.split_check(raw, d, px)
