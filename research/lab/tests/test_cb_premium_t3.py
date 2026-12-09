"""cb_premium_t3 on synthetic hours: the premium, its z score, the book's arithmetic and the study end to end."""

import numpy as np
import pytest

from lab.experiments import cb_premium_t3 as t3

H, D = t3.HOUR_US, t3.DAY_US
DASHES = (chr(8212), chr(8211))


def hours(a: str, b: str, prem_fn, price_fn) -> dict:
    t = np.arange(t3._us(a), t3._us(b), H, dtype=np.int64)
    bn = np.array([price_fn(x) for x in t])
    cb = bn * (1 + np.array([prem_fn(x) for x in t]))
    return {"cb_t": t, "cb_c": cb, "bn_t": t.copy(), "bn_c": bn}


def test_daily_premium_needs_12_hours():
    d = hours("2024-01-01", "2024-01-03", lambda x: 0.001, lambda x: 100.0)
    keep = np.r_[np.arange(24), np.arange(24, 35)]                 # day 2 has 11 Binance hours
    d["bn_t"], d["bn_c"] = d["bn_t"][keep], d["bn_c"][keep]
    p = t3.daily_premium(d, t3.grid(d))
    assert p[0] == pytest.approx(0.001) and np.isnan(p[1])


def test_zscore():
    prem = np.r_[np.random.default_rng(1).normal(0, 0.001, 200), np.full(10, 0.01)]
    z = t3.zscore(prem)
    # a 7 day mean from day 3 (4 days), then 180 of them before d: the first z on day 183
    assert np.isnan(z[:183]).all() and np.isfinite(z[183])
    assert z[-1] > 3


def test_book_arithmetic():
    px = np.array([100.0, 110.0, 99.0, 99.0])
    dec = np.array([1.0, 0.0, 0.0, 0.0])
    r = t3.book(dec, px, 1, 3, 0.005)
    # day 1 holds (decided day 0) from 110 to 99, less the entry fee; day 2 flat, the exit fee
    assert r == pytest.approx([99 / 110 - 1 - 0.005, -0.005])
    assert t3.book(np.ones(4), px, 0, 3, 0.0, lag=1)[0] == 0.0      # no decision before day 0


def test_study_runs():
    def prem(x):                                                    # high in odd 30 day stretches
        return 0.002 if (x // D // 30) % 2 else -0.002

    def price(x):
        k = x // D
        return 20000 + 50 * (k % 60 if (k // 30) % 2 else -(k % 30))
    d = hours("2022-06-01", "2024-03-01", prem, price)
    seen = []
    o = t3.study(d, register=seen.extend)
    assert seen == [t3.TRIAL] and o["first_z"] is not None
    w = o["windows"]["judged"]["taker"]
    assert w["from"] == "2024-01-01" and w["rule"]["days"] > 50
    assert w["rule"]["switches_year"] > 0 and w["gated"]["time_in"] is not None
    md = t3.markdown(o)
    assert "**Verdict:" in md and not any(c in md for c in DASHES)
