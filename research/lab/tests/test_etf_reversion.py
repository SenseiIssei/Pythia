"""etf_reversion (results/etf_reversion_prereg.md) on fake prices: the indicators, the next-open and at-close fills,
the exit, the book, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_etf_reversion.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import etf_reversion as e


def test_sma_rsi_ibs():
    assert np.allclose(e.sma(np.arange(1.0, 7.0), 3)[2:], [2, 3, 4, 5])
    c = np.array([10.0, 11.0, 10.0, 12.0])
    r = e.rsi(c, 2)
    assert np.isnan(r[:2]).all() and r[2] == pytest.approx(50.0)
    ag, al = (0.5 * 1 + 2) / 2, (0.5 * 1 + 0) / 2               # Wilder: (prev * 1 + x) / 2
    assert r[3] == pytest.approx(100 - 100 / (1 + ag / al))
    assert e.ibs(np.array([2.0, 1.0]), np.array([1.0, 1.0]), np.array([1.2, 1.0])).tolist() == pytest.approx([0.2, 0.5])


def series(close, opn=None):
    close = np.asarray(close, float)
    opn = close.copy() if opn is None else np.asarray(opn, float)
    return {"open": opn, "close": close, "high": np.maximum(opn, close), "low": np.minimum(opn, close)}


def test_next_open_fill_and_exit():
    # five flat days, a signal at close 5, a bounce above the 5-day average at close 7, out at open 8
    c = [10, 10, 10, 10, 10, 9, 9.5, 10.5, 10.5, 10.5]
    o = [10, 10, 10, 10, 10, 9.6, 9.2, 9.6, 10.4, 10.5]
    s = series(c, o)
    sig = np.zeros(10, bool)
    sig[5] = True
    r, held, tr = e.simulate(s, sig, 0.001)
    assert tr == [(6, 8, pytest.approx(10.4 / 9.2 - 1 - 0.002), 2)]
    assert r[6] == pytest.approx(9.5 / 9.2 - 1 - 0.001) and r[7] == pytest.approx(10.5 / 9.5 - 1)
    assert r[8] == pytest.approx(10.4 / 10.5 - 1 - 0.001) and r[5] == 0 and r[9] == 0
    assert held.tolist() == [False] * 6 + [True, True, False, False]
    total = np.prod(1 + r) - 1
    assert total == pytest.approx(10.4 / 9.2 - 1, abs=0.003)


def test_at_close_fill_and_time_stop():
    c = [10, 10, 10, 10, 10, 9, 8.9, 8.8, 8.7, 8.6, 8.5, 8.4]       # never above the average: out at the fifth close
    s = series(c)
    sig = np.zeros(12, bool)
    sig[5] = True
    r, held, tr = e.simulate(s, sig, 0.0, at_close=True)
    assert tr == [(5, 10, pytest.approx(8.5 / 9 - 1), 5)]
    assert held[6:11].all() and not held[5] and not held[11]
    r2, _, tr2 = e.simulate(s, sig, 0.0)
    assert tr2[0][:2] == (6, 11) and tr2[0][3] == 5


def fake(T=7000, seed=0, revert=True):
    rng = np.random.default_rng(seed)
    dates = np.datetime64("1999-03-10") + np.arange(T)
    data = {}
    for k, sym in enumerate(e.SYMS):
        x = rng.normal(0.0003, 0.012, T)
        if revert:
            x[1:] -= 0.35 * x[:-1]                  # a day's move half undone the next day
        c = 100 * np.cumprod(1 + x)
        o = c * (1 + rng.normal(0, 0.001, T))
        o[1:] = np.where(revert, c[:-1] * (1 + 0.2 * (c[1:] / c[:-1] - 1)), o[1:])
        hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.003, T)))
        lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.003, T)))
        data[sym] = {"open": o, "high": hi, "low": lo, "close": c}
    return dates, data


def test_study_finds_planted_reversion():
    dates, data = fake()
    j = e.study(dates, data)
    assert j["pick"] in e.RULES and j["rules"][j["pick"]]["oos"]["t"] > 2
    assert 0 < j["rules"]["R2"]["oos"]["invested"] < 0.6
    assert j["checks"][0]["pass"]


def test_random_walk_fails():
    dates, data = fake(seed=3, revert=False)
    assert not e.study(dates, data)["pass"]


def test_align_and_trials():
    a = {"dates": np.array(["2020-01-01", "2020-01-02"], dtype="datetime64[D]"), "close": np.array([1.0, 2.0])}
    b = {"dates": np.array(["2020-01-02"], dtype="datetime64[D]"), "close": np.array([5.0])}
    d, out = e.align({"A": a, "B": b})
    assert d.tolist() == [np.datetime64("2020-01-02")] and out["A"]["close"].tolist() == [2.0]
    assert [t["id"] for t in e.TRIALS] == [f"hand:etf_reversion:R{i}" for i in range(1, 5)]


def test_parse_yahoo():
    p = {"chart": {"result": [{"timestamp": [1577975400, 1578061800],
                               "indicators": {"quote": [{"open": [10, None], "high": [11, 12], "low": [9, 10],
                                                         "close": [10, 11]}],
                                              "adjclose": [{"adjclose": [5, 5.5]}]}}]}}
    s = e.parse_yahoo(p)
    assert s["dates"].tolist() == [np.datetime64("2020-01-02")]
    assert s["open"].tolist() == [5.0] and s["high"].tolist() == [5.5] and s["close"].tolist() == [5.0]
