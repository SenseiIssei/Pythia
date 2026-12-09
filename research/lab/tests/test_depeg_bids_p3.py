"""P3 (results/depeg_bids_p3_prereg.md) on fake minutes: a bid only at the peg, the fill 0.1 % through, the sell at
0.997 from the next minute, the 30-day exit, a coin whose data ends (UST), one position per level, events, the rules.
Nothing fetched.

Run from research/lab:  python -m pytest tests/test_depeg_bids_p3.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import depeg_bids_p3 as p3

M = p3.MIN_US
T0 = 1_678_000_000_000_000 // p3.HOUR_US * p3.HOUR_US


def coin(close, lows=None, highs=None, t0=T0):
    c = np.array(close, float)
    return {"t": t0 + np.arange(len(c), dtype=np.int64) * M,
            "h": np.array(highs, float) if highs is not None else c + 0.0001,
            "l": np.array(lows, float) if lows is not None else c - 0.0001, "c": c}


def test_fill_through_and_sell():
    n = 180
    c = [1.0] * 70 + [0.99] * 20 + [1.0] * 90         # lows 0.9899 after the dip: above the fill line
    low = [x - 0.0001 for x in c]
    low[70] = 0.983                                   # 0.985 * 0.999 = 0.984: filled; 0.97 not
    m = coin(c, low)
    f = p3.simulate(m, 0.985)
    assert len(f) == 1 and f[0]["fill_t"] == T0 + 70 * M and f[0]["how"] == "sell" and f[0]["exit"] == p3.SELL
    assert f[0]["net"] == pytest.approx(0.997 / 0.985 - 1 - p3.COST)
    assert p3.simulate(m, 0.97) == []
    low[70] = 0.9842                                  # touched, not 0.1 % through
    assert p3.simulate(coin(c, low), 0.985) == []


def test_no_bid_off_the_peg():
    c = [0.99] * 70 + [0.95] * 10 + [0.99] * 60     # the coin is not at the peg when the hour starts
    assert p3.simulate(coin(c), 0.985) == []


def test_data_end_is_the_ust_case():
    c = [1.0] * 65 + [0.5] * 30 + [0.05] * 30
    m = coin(c)
    f = p3.simulate(m, 0.95)
    assert len(f) == 1 and f[0]["how"] == "data_end" and f[0]["exit"] == pytest.approx(0.05)
    t2 = coin([0.02] * 10, t0=T0 + 300 * p3.DAY_US)           # USTC's archives ten months later
    joined = {k: np.r_[m[k], t2[k]] for k in m}
    assert p3.simulate(joined, 0.95)[0]["exit"] == pytest.approx(0.05)


def test_thirty_day_exit_and_one_position():
    n = 60 + 30 * 24 * 60 + 120
    c = np.full(n, 1.0)
    c[61:] = 0.98                                    # stays below 0.997 for 30 days
    low = c - 0.0001
    low[61] = 0.95
    m = coin(c, low)
    f = p3.simulate(m, 0.985)
    assert len(f) == 1 and f[0]["how"] == "time"
    assert (f[0]["exit_t"] - f[0]["fill_t"]) >= p3.HOLD_US and f[0]["exit"] == pytest.approx(0.98)


def test_events_and_rules():
    fills = [{"coin": "A", "fill_t": T0, "level": 0.985, "usd": 0.1, "usd_low": 0.12, "exit": 0.997, "exit_t": T0 + M},
             {"coin": "A", "fill_t": T0 + 3 * p3.DAY_US, "level": 0.97, "usd": 0.2, "usd_low": 0.22, "exit": 0.997,
              "exit_t": T0 + 3 * p3.DAY_US + M},
             {"coin": "A", "fill_t": T0 + 30 * p3.DAY_US, "level": 0.985, "usd": -1, "usd_low": -1, "exit": 0.9,
              "exit_t": T0 + 31 * p3.DAY_US}]
    ev = p3.events(fills)
    assert [e["fills"] for e in ev] == [2, 1] and ev[0]["usd"] == pytest.approx(0.3)
