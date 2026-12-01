"""R8 (results/rebalance_r8_prereg.md) on fake prices: hold never trades, a band triggers only at its width, the
cost is the rate times the traded notional, monthly on the first day, a leg under 10 USD at 54 USD is counted, the
drawdown and CAGR. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_rebalance_r8.py
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from lab.experiments import rebalance_r8 as r


def test_hold_never_trades():
    rel = np.array([[2.0, 1.0, 1.0]] * 3)
    s = r.sim(rel, "hold")
    assert s["rebalances"] == 0 and s["v"][-1] == pytest.approx((8 + 1 + 1) / 3)


def test_band_width_and_cost():
    rel = np.array([[1.2, 1.0, 1.0]])       # BTC weight 0.4/1.0667 = 0.375: 4.2 points over 1/3
    assert r.sim(rel, "band", 0.05, 0.001)["rebalances"] == 0
    s = r.sim(np.array([[1.4, 1.0, 1.0]]), "band", 0.05, 0.001)   # 0.4667/1.1333 = 0.4118: 7.8 points
    val = 1.4 / 3 + 2 / 3
    traded = np.abs(val / 3 - np.array([1.4 / 3, 1 / 3, 1 / 3])).sum()
    assert s["rebalances"] == 1 and s["v"][-1] == pytest.approx(val - 0.001 * traded)
    assert s["turnover"] == pytest.approx(traded)


def test_rebalancing_harvests_a_round_trip():
    rel = np.array([[2.0, 1.0, 1.0], [0.5, 1.0, 1.0]] * 3)     # BTC doubles and halves, ends where it started
    hold = r.sim(rel, "hold")["v"][-1]
    band = r.sim(rel, "band", 0.10, 0.0)["v"][-1]
    assert hold == pytest.approx(1.0) and band > 1.0


def test_monthly_and_small_legs():
    rel = np.array([[1.1, 1.0, 1.0]] * 3)
    s = r.sim(rel, "monthly", firsts=np.array([False, True, False]))
    assert s["rebalances"] == 1 and s["legs"] == 3 and s["small_legs"] == 3   # legs of a few USD at 54 USD


def test_metrics():
    v = np.array([1.1, 0.88, 1.21])
    m = r.metrics(v, 365)
    assert m["cagr"] == pytest.approx(0.21) and m["max_dd"] == pytest.approx(0.2)


def test_span_and_yearly_shapes():
    d0 = date(2021, 10, 1)
    days = [d0 + timedelta(days=i) for i in range(5 * 366 + 60)]
    px = np.cumprod(np.full((len(days), 3), 1.0001), axis=0)
    d, rel = r.span(days, px, *r.VALID)
    assert d[0] == date(2021, 11, 1) and rel.shape == (len(d), 3) and np.allclose(rel, 1.0001)
    ys = r.yearly(d, r.books(d, rel, 0.001))
    assert len(ys) == 5 and all(abs(y["diff"]) < 1e-9 for y in ys)
