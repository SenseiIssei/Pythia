"""mixed_btc (results/mixed_btc_prereg.md) on fake prices: the band is 20 % of each leg's own target, the cost is
each leg's rate times its traded notional, monthly on the first trading day, the batch simulation matches the single
one, the alignment carries ETF gaps and lags bitcoin, the metrics. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_mixed_btc.py
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from lab.experiments import mixed_btc as m

A5 = m.BOOKS["A5"]


def test_hold_never_trades():
    rel = np.array([[1.1, 1.0, 1.0, 2.0]] * 3)
    s = m.sim(rel, A5, "hold")
    assert s["rebalances"] == 0 and s["v"][-1] == pytest.approx(0.57 * 1.331 + 0.38 + 0.05 * 8)


def test_band_is_relative_to_each_target():
    # BTC +20 %: 0.06 / 1.01 = 5.94 %, inside 4 to 6 %; BTC +30 %: 0.065 / 1.015 = 6.40 %, out
    assert m.sim(np.array([[1.0, 1.0, 1.0, 1.2]]), A5, "band")["rebalances"] == 0
    s = m.sim(np.array([[1.0, 1.0, 1.0, 1.3]]), A5, "band", m.COST_BASE)
    h = np.array([0.57, 0.38, 0.0, 0.065])
    val = h.sum()
    tr = np.abs(val * np.array(A5) - h)
    assert s["rebalances"] == 1 and s["btc_trades"] == 1
    assert s["v"][-1] == pytest.approx(val - (m.COST_BASE * tr).sum())
    # SPY at 60 % needs to leave 48 to 72 %: a 10 % fall in SPY moves it to 57.4 %, no trade
    assert m.sim(np.array([[0.9, 1.0, 1.0, 1.0]]), m.BOOKS["A0"], "band")["rebalances"] == 0


def test_an_empty_leg_never_triggers():
    assert not m.out_of_band(np.array([0.6, 0.4, 0.0, 0.0]), np.array(m.BOOKS["A0"]))


def test_monthly_firsts_and_small_legs():
    d0 = date(2024, 1, 30)
    days = [date(2024, 1, 31), date(2024, 2, 1), date(2024, 2, 2)]
    f = m.firsts_of(days, d0)
    assert f.tolist() == [False, True, False]
    rel = np.array([[1.01, 1.0, 1.0, 1.1]] * 3)
    s = m.sim(rel, A5, "monthly", m.COST_BASE, f, btc_px=np.full(3, 80_000.0))
    assert s["rebalances"] == 1 and s["legs"] == 3
    # at 500 USD: SPY's leg 0.53 USD (under 1), IEF's 4.17 USD (kept), BTC's 4.70 USD (under 0.0001 BTC = 8 USD)
    assert s["small_legs"] == 2


def test_batch_band_matches_single():
    rng = np.random.default_rng(3)
    rels = np.exp(rng.normal(0, [0.01, 0.005, 0.008, 0.04], size=(4, 300, 4)))
    many = m.sim_band_many(rels, A5)
    for k in range(4):
        assert np.allclose(many[k], m.sim(rels[k], A5, "band")["v"])


def test_align_carries_etf_gaps_and_lags_btc():
    d = [date(2021, 12, 1) + timedelta(days=i) for i in range(4)]
    etfs = {"SPY": {x: 100.0 + i for i, x in enumerate(d)},
            "IEF": {d[0]: 50.0, d[2]: 51.0, d[3]: 52.0},
            "GLD": {x: 10.0 for x in d}}
    btc = {d[0] - timedelta(days=1): 1.0, **{x: 2.0 + i for i, x in enumerate(d)}}
    days, px = m.align(etfs, btc)
    assert days == d and px[1, 1] == 50.0 and px[2, 1] == 51.0 and px[0, 3] == 2.0
    days, px = m.align(etfs, btc, lag=1)
    assert px[0, 3] == 1.0 and px[1, 3] == 2.0


def test_metrics_and_span():
    d0 = date(2021, 11, 30)
    days = [d0 + timedelta(days=i) for i in range(1, 366)]
    v = np.linspace(1.0, 1.1, len(days))
    v[100:120] = 0.9
    s = m.metrics(v, days, d0)
    assert s["cagr"] == pytest.approx(1.1 ** (365.25 / 365) - 1, rel=1e-9)
    assert s["under_water_days"] > 0 and s["max_dd"] > 0.1
    px = np.cumprod(np.full((len(days) + 1, 4), 1.0001), axis=0)
    sd, rel, start = m.span([d0] + days, px, date(2021, 12, 1), date(2022, 11, 30))
    assert start == d0 and sd[0] == date(2021, 12, 1) and np.allclose(rel, 1.0001)


def test_trials_are_eight_and_named():
    assert len(m.TRIALS) == 8 and {t["id"] for t in m.TRIALS} >= {"hand:mixed_btc:A5:band", "hand:mixed_btc:B0:monthly"}
