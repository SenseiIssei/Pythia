"""lev_trend (results/lev_trend_prereg.md) on made series: the parsers, interest over weekends, the 2x fund, the signal
and its lag, the book against a plain account, alpha, tax, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_lev_trend.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import lev_trend as l

D = lambda s: np.datetime64(s)


def sessions(a, b):
    d = np.arange(D(a), D(b))
    return d[np.is_busday(d)]


def test_parsers():
    p = {"chart": {"result": [{"timestamp": [86400 * 3 + 50000, 86400 * 2 + 50000, 86400 * 4],
                               "indicators": {"adjclose": [{"adjclose": [3.0, 2.0, None]}]}}]}}
    d, c = l.parse_yahoo(p)
    assert d.tolist() == [D("1970-01-03").item(), D("1970-01-04").item()] and c.tolist() == [2.0, 3.0]
    d, r = l.parse_fred("observation_date,DFF\n2020-01-01,1.50\n2020-01-02,.\n2020-01-03,2.00\n")
    assert len(d) == 2 and np.allclose(r, [0.015, 0.02])


def test_interest_counts_calendar_days_at_the_rate_known_before():
    dates = np.array(["2020-01-02", "2020-01-03", "2020-01-06"], "datetime64[D]")
    rate = (np.arange(D("2020-01-01"), D("2020-01-08")), np.array([1, 2, 3, 4, 5, 6, 7]) / 100)
    rf, days = l.interest(dates, rate)
    assert np.allclose(rf, [0, 0.02 / 360, 0.03 * 3 / 360]) and np.allclose(days * 360, [0, 1, 3])


def test_fund():
    r, rf, days = np.array([0.01]), np.array([0.0001]), np.array([1 / 360])
    assert l.fund(r, rf, days)[0] == pytest.approx(0.02 - 0.0001 - 0.005 / 360 - 0.006 / 252)


def test_signal_and_lag_read_nothing_later():
    d = sessions("2000-01-03", "2002-01-01")
    px = 100 * np.cumprod(1 + np.random.default_rng(0).normal(0, 0.01, len(d)))
    on = l.signal(d, (d, px))
    assert not on[:199].any() and on[199] == (px[199] > px[:200].mean()) and on[300] == (px[300] > px[101:301].mean())
    t = 350
    later = px.copy()
    later[t + 1:] *= np.linspace(0.2, 3, len(d) - t - 1)
    assert (l.signal(d, (d, later))[:t + 1] == on[:t + 1]).all()
    up, cash = np.full(len(d), 0.01), np.zeros(len(d))
    for lag in (0, 1):
        held = l.book(on, up, cash, 0.0, lag)[1]
        assert (held[lag + 1:] == on[:-(lag + 1)]).all() and not held[:lag + 1].any()


def test_book_matches_a_plain_account():
    rng = np.random.default_rng(3)
    T = 400
    on, up, cash = rng.random(T) < 0.5, rng.normal(0, 0.02, T), np.full(T, 1e-4)
    r, _ = l.book(on, up, cash, 0.002)
    v, pos, out = 1.0, False, []
    for t in range(T):
        new = v * (1 + (up[t] if pos else cash[t]))              # the close of t
        out.append(new / v - 1)
        v = new
        want = bool(on[t - 1]) if t >= 1 else False               # yesterday's signal is filled now
        if want != pos:
            v *= 1 - 0.002
            pos = want
    assert np.prod(1 + r) * (1 - 0.002 * (pos != bool(on[T - 3]))) == pytest.approx(v)


def test_alpha_and_tax():
    rng = np.random.default_rng(1)
    x = rng.normal(0.01, 0.04, 400)
    a = l.alpha(0.005 + 1.3 * x + rng.normal(0, 0.01, 400), x)
    assert a["beta"] == pytest.approx(1.3, abs=0.05) and a["mean"] == pytest.approx(0.005, abs=0.002) and a["t"] > 5
    held = np.array([True, True, False, True])
    r = np.array([0.1, 0.1, 0.0, -0.1])
    assert l.after_tax(r, held) == pytest.approx((1 + 0.21 * (1 - l.TAX)) * 0.9)


def world(trend, seed=5):
    """Daily returns around 0; with trend, long calm rises and long wild falls the average can follow."""
    d = sessions("1970-01-01", "2026-12-09")
    rng = np.random.default_rng(seed)
    up = (np.arange(len(d)) // 500) % 3 != 2
    r = np.where(up, rng.normal(0.0010, 0.006, len(d)), rng.normal(-0.0012, 0.013, len(d))) if trend else \
        rng.normal(0.0003, 0.011, len(d))
    px = 100 * np.cumprod(1 + r)
    rate = (np.arange(D("1969-12-01"), D("2026-12-09")), np.full((D("2026-12-09") - D("1969-12-01")).astype(int), 0.03))
    k, s = d >= D("1993-01-29"), d >= D("2006-06-21")
    rr = l.returns(px)
    sso = 50 * np.cumprod(1 + 2 * rr[s] - 0.00015)
    return (d[k], px[k]), (d, px), rate, (d[s], sso)


def test_study_passes_with_trends_and_fails_without():
    j = l.study(*world(True))
    assert j["pass"] and j["judged"]["from"] == "1994-01" and j["judged"]["to"] == "2026-11"
    assert j["old"]["to"] == "2015-12" and j["new"]["from"] == "2016-01" and j["before"]["to"] == "1993-12"
    assert j["alt"]["20 bps a switch"]["D"]["cagr"] < j["judged"]["D"]["cagr"]
    assert abs(j["alt"]["2x fund always held"]["alpha"]["beta"] - 2) < 0.1 and j["check"]["corr"] > 0.999
    assert "Verdict: **PASS**" in l.markdown(j) and len(j["years"]) == 33
    assert not l.study(*world(False))["pass"]
    assert [t["id"] for t in l.TRIALS] == ["hand:lev_trend:D"]
