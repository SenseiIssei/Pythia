"""volume_shock (results/volume_shock_prereg.md) on a fake panel: calendar weeks, the shock and who counts, nothing read
after the decision, the four quarters against a plain day-by-day account, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_volume_shock.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import volume_shock as v
from lab.experiments.equities_ranking import Panel


def panel(start="2011-06-01", end="2013-06-12", N=40, seed=0):
    dates = np.arange(np.datetime64(start), np.datetime64(end))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (T, N)), axis=0)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.exp(rng.normal(10, 0.2, (T, N))),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=close.mean(axis=1))


def test_weeks():
    d = np.array(["2024-01-04", "2024-01-05", "2024-01-08", "2024-01-12", "2024-01-16", "2024-01-19", "2024-01-22"],
                 dtype="datetime64[D]")
    assert v.weeks(d) == [(0, 1), (2, 3), (4, 5)]                         # the last week may still be open


def test_shock_and_who_counts():
    P = panel()
    a, t = [w for w in v.weeks(P.dates) if w[1] >= 300][0]
    P.dv[:] = 10.0
    P.dv[a:t + 1, 0] = 30.0
    P.dv[a - 5:a, 1] = np.nan                                              # 40 of 45 left: counts
    P.dv[a - 6:a, 2] = np.nan                                              # 39: does not
    P.dv[t, 3] = 0.0
    P.member[t, 4] = False
    P.alive[t - 100, 5] = False
    s = v.shock(P, a, t)
    assert s[0] == pytest.approx(3.0) and s[1] == pytest.approx(1.0)
    assert np.isnan(s[2:6]).all() and np.isfinite(s[6:]).all()
    hi, al, lo = v.picks(s)
    assert hi.tolist()[0] == 0 and len(hi) == len(lo) == 3 and len(al) == 36
    P.dv[t + 1:], P.close[t + 1:], P.member[t + 1:], P.alive[t + 1:] = 99.0, 1.0, False, False
    assert np.allclose(s, v.shock(P, a, t), equal_nan=True)                 # nothing after t is read


def account(P, sets, fills, end, cost):
    """The same book the slow way: shares in four purses, marked every session."""
    purse = [{"cash": 0.25, "sh": np.zeros(P.N)} for _ in range(4)]
    out = []
    at = {int(f): k for k, f in enumerate(fills)}
    for t in range(fills[0], end + 1):
        k = at.get(t)
        if k is not None:
            p = purse[k % 4]
            val = p["cash"] + p["sh"] @ P.close[t]
            w = np.zeros(P.N)
            w[sets[k]] = 1 / len(sets[k])
            traded = np.abs(w - p["sh"] * P.close[t] / val).sum()
            val *= 1 - cost * traded
            p["cash"], p["sh"] = 0.0, w * val / P.close[t]
        out.append(sum(p["cash"] + p["sh"] @ P.close[t] for p in purse))
    return np.array(out)


@pytest.mark.parametrize("cost", [0.0, 0.002])
def test_quarters_match_a_plain_account(cost):
    P = panel()
    rng = np.random.default_rng(3)
    wk = [w for w in v.weeks(P.dates) if 252 <= w[1] < P.T - 6]
    fills = np.array([t + 1 for _, t in wk])
    sets = [rng.choice(P.N, 5, replace=False) for _ in wk]
    for end in (int(fills[-1]), int(fills[-1]) - 2, int(fills[-1]) + 2):
        n = fills <= end
        b = v.run(P, sets, fills, end, cost)
        assert np.allclose(b["v"], account(P, sets, fills[n], end, cost))
    assert b["turn"][0] == pytest.approx(0.25 / (1 - 0.25 * cost), rel=1e-6)


def planted(bump, seed=1):
    P = panel(start="2006-01-02", end="2023-02-10", N=100, seed=seed)
    rng = np.random.default_rng(seed)
    for a, t in v.weeks(P.dates):
        hot = rng.choice(P.N, 10, replace=False)
        P.dv[a:t + 1, hot] *= 4
        P.close[t + 2:t + 22, hot] *= np.cumprod(np.full((len(P.close[t + 2:t + 22]), 1), 1 + bump), axis=0)
        P.close[t + 22:, hot] *= (1 + bump) ** 20
    return P


def test_study_finds_a_planted_premium_and_not_a_missing_one():
    j = v.study(planted(0.001))
    assert j["rules"][0]["pass"] and j["rules"][1]["pass"]
    assert j["judged"]["from"] == "2013-01" and j["judged"]["to"] == "2023-01"
    assert j["judged"]["names"] == pytest.approx(10) and j["judged"]["shock"] > 2.5
    assert j["judged"]["gross"]["mean"] > j["judged"]["net"]["mean"] > j["judged"]["stress"]["mean"]
    assert 20 < j["judged"]["turnover"] < 26 and "Verdict" in v.markdown(j)
    assert not v.study(planted(0.0))["pass"]


def test_trials():
    assert [t["id"] for t in v.TRIALS] == ["hand:volume_shock:D"]
