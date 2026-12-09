"""split_drift (results/split_drift_prereg.md) on a fake panel: what counts as a split, the 252 sessions, nothing read
after the decision, the weights, the book against a plain account, the twins, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_split_drift.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import split_drift as s
from lab.experiments.dividend_month import month_ends
from lab.experiments.equities_ranking import Panel


def panel(start="2001-01-01", end="2003-06-12", N=30, seed=0):
    dates = np.arange(np.datetime64(start), np.datetime64(end))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (T, N)), axis=0)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.ones((T, N)),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=close.mean(axis=1))


def test_ratios():
    r = [1.5, 2.0, 3.0, 2.5, 7.0, 50.0, 1.4999]
    assert s.is_split(r).all()
    assert not s.is_split([2.084, 1.998, 1.25, 1.05, 0.5, 1.489, 1.518, 2.39, 9.295]).any()


def test_window_membership_and_no_look_ahead():
    P = panel()
    sp = np.zeros((P.T, P.N), bool)
    t = 400
    sp[t - 1, 0] = sp[t - 252, 1] = sp[t - 253, 2] = sp[t, 3] = sp[t - 50, 4] = sp[t - 50, 5] = True
    P.member[t - 1, 4] = False
    P.alive[t - 200, 5] = False
    ok, hot = s.groups(P, sp, t)
    assert np.nonzero(hot)[0].tolist() == [0, 1] and ok.sum() == P.N - 2
    sp[t:], P.member[t:], P.alive[t:] = True, False, False
    assert all((a == b).all() for a, b in zip((ok, hot), s.groups(P, sp, t)))
    assert not s.groups(P, sp, 252)[0].any()


def test_weights():
    ok = np.ones(30, bool)
    for n, each in ((0, 0.0), (3, 0.1), (10, 0.1), (15, 1 / 15)):
        hot = np.arange(30) < n
        w = s.weights(ok, hot)
        assert w.sum() == pytest.approx(1.0) and w[-1] == pytest.approx((1 - n * each) / 30)
        if n:
            assert w[0] == pytest.approx(each + w[-1])


@pytest.mark.parametrize("cost", [0.0, 0.002])
def test_book_matches_a_plain_account(cost):
    P = panel()
    rng = np.random.default_rng(2)
    fills = month_ends(P.dates)[:9]
    W = [s.weights(np.ones(P.N, bool), rng.random(P.N) < 0.1) for _ in fills[:-1]]
    b = s.run(P, W, fills, cost)
    val, sh, out = 1.0, np.zeros(P.N), []
    for i, w in enumerate(W):
        now = sh @ P.close[fills[i]] if i else 1.0
        now *= 1 - cost * np.abs(w - sh * P.close[fills[i]] / now).sum()
        sh = w * now / P.close[fills[i]]
        out.append(sh @ P.close[fills[i + 1]] / val - 1)
        val = sh @ P.close[fills[i + 1]]
    assert np.allclose(b["m"], out) and np.prod(1 + b["r"]) == pytest.approx(val)
    assert len(b["r"]) == fills[-1] - fills[0]


def test_twins():
    P = panel()
    hot = np.arange(P.N) == 7
    k = s.twins(P, np.ones(P.N, bool), hot, 400)[0]
    r = P.close[399] / P.close[147] - 1
    far = np.abs(np.delete(r, 7) - r[7])
    assert 7 not in k and len(k) == 10 and np.abs(r[k] - r[7]).max() == pytest.approx(np.sort(far)[9])


def planted(bump, seed=1):
    P = panel(start="1996-06-03", end="2022-02-10", N=80, seed=seed)
    rng = np.random.default_rng(seed)
    sp = np.zeros((P.T, P.N), bool)
    for t in range(30, P.T, 25):
        j = rng.integers(P.N)
        sp[t, j] = True
        P.close[t + 1:, j] *= np.cumprod(1 + bump * (np.arange(P.T - t - 1) < 252))
    return P, sp


def test_study_finds_a_planted_drift_and_not_a_missing_one():
    j = s.study(*planted(0.0008))
    assert j["rules"][0]["pass"] and j["rules"][1]["pass"] and j["judged"]["twins"]["t"] > 2
    assert j["judged"]["from"] == "2003-01" and j["judged"]["to"] == "2022-01" and 8 < j["judged"]["names"] < 11
    assert j["judged"]["without_best"]["mean"] < j["judged"]["net"]["mean"] < j["judged"]["gross"]["mean"]
    assert "Verdict" in s.markdown(j)
    assert not s.study(*planted(0.0))["pass"]


def test_split_days_and_trials():
    import polars as pl
    from datetime import datetime
    P = panel(N=2)
    f = pl.DataFrame({"date": [datetime(2001, 1, 4), datetime(2001, 1, 5), datetime(2001, 1, 5)],
                      "ticker": ["N1", "N0", "ZZ"], "stock_splits": [2.0, 1.3, 2.0]})
    sp = s.split_days(f, P.dates, P.names)
    assert sp.sum() == 1 and sp[np.searchsorted(P.dates, np.datetime64("2001-01-04")), 1]
    assert [t["id"] for t in s.TRIALS] == ["hand:split_drift:D"]
