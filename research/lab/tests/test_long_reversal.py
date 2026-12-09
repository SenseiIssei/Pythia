"""long_reversal (results/long_reversal_prereg.md) on a fake panel: the five-year signal without its last year, nothing
read after the decision, failed names keep their loss and take the further one, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_long_reversal.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import long_reversal as v
from lab.experiments.equities_ranking import Panel


def panel(start="1997-01-01", end="2003-04-10", N=40, seed=0):
    dates = np.arange(np.datetime64(start), np.datetime64(end))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (T, N)), axis=0)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.ones((T, N)),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=close.mean(axis=1))


def kill(P, j, t, level=0.01):
    """Name j falls to level over its last 20 sessions and ends at t; carried forward after, as the panel does."""
    P.close[t - 19:t + 1, j] *= np.linspace(1, level, 20)
    P.close[t + 1:, j] = P.close[t, j]
    P.alive[t + 1:, j] = P.member[t + 1:, j] = False


def test_signal_skips_the_last_year_and_reads_nothing_later():
    P = panel()
    t = 1400
    d = t - 1
    P.close[d - 251:, 0] *= 0.01                                           # falls only in the last year: no loser by it
    P.member[d, 1] = False
    P.alive[d - 1260, 2] = False
    lo, al, hi = v.groups(P, t)
    r = P.close[d - 252] / P.close[d - 1260]
    want = [j for j in np.argsort(r) if j not in (1, 2)]
    assert lo.tolist() == want[:3] and sorted(hi) == sorted(want[-3:]) and len(al) == 38
    P.close[t:], P.member[t:], P.alive[t:] = 1.0, False, False
    assert all((a == b).all() for a, b in zip((lo, al, hi), v.groups(P, t)))
    assert len(v.groups(P, 1260)[1]) == 0


def test_the_further_loss_hits_only_ended_cheap_names():
    P = panel()
    kill(P, 3, 1000)
    kill(P, 4, 1000)
    kill(P, 5, P.T - 3)                                                    # a feed two days behind has not ended
    raw = np.full(P.N, 50.0)
    raw[[3, 5, 6]] = 1.0                                                   # 6 is cheap but still trades
    last, low = v.ended(P, raw)
    assert np.nonzero(low)[0].tolist() == [3] and last[3] == 1000
    Q = v.with_loss(P, last, low, 0.3)
    assert Q.close[1000, 3] == P.close[1000, 3] and np.allclose(Q.close[1001:, 3], 0.7 * P.close[1000, 3])
    assert np.array_equal(np.delete(Q.close, 3, 1), np.delete(P.close, 3, 1))


def test_a_held_failure_costs_the_book():
    P = panel(end="2016-03-10")
    t = int(np.nonzero(P.dates == np.datetime64("2003-02-12"))[0][0])
    d = int(np.nonzero(P.dates == np.datetime64("2002-12-31"))[0][0]) - 1
    P.close[:d - 300, 7] *= 50                                             # the worst loser, then it fails while held
    kill(P, 7, t)
    raw = np.where(np.arange(P.N) == 7, 1.0, 50.0)
    j = v.study(P, raw)
    assert j["judged"]["gone"] == ["N7"] and j["hurt"][0]["name"] == "N7"
    assert j["hurt"][0]["sum"] < -0.2                                      # one name in four, nearly all of it lost
    m = [j["judged"][k]["mean"] for k in ("no_loss", "net", "total_loss")]
    assert m[0] > m[1] > m[2]


def planted(pull, seed=1):
    """Names whose return over the skipped-year window was low get a pull up, high ones a pull down."""
    P = panel(end="2020-02-10", N=60, seed=seed)
    r = P.close[1:] / P.close[:-1] - 1
    c = P.close
    for t in range(1262, P.T, 21):
        s = np.log(c[t - 254] / c[t - 1262])
        z = (s - s.mean()) / s.std()
        end = min(t + 21, P.T)
        c[t:end] = c[t - 1] * np.cumprod(1 + r[t - 1:end - 1] - pull * z, axis=0)
    P.spy[:] = np.cumprod(np.r_[1.0, 1 + (c[1:] / c[:-1] - 1).mean(axis=1)])
    return P


def test_study_finds_a_planted_reversal_and_not_a_missing_one():
    raw = np.full(60, 50.0)
    j = v.study(planted(0.0004), raw)
    assert j["rules"][0]["pass"] and j["rules"][1]["pass"] and j["judged"]["low_high"]["t"] > 2
    assert j["judged"]["from"] == "2003-01" and j["judged"]["to"] == "2020-01" and j["judged"]["names"] == 6
    assert j["judged"]["gross"]["mean"] > j["judged"]["net"]["mean"] > j["judged"]["stress"]["mean"]
    assert j["judged"]["no_loss"] == j["judged"]["net"] and "Verdict" in v.markdown(j)
    assert not v.study(planted(0.0), raw)["pass"]


def test_last_closes_and_trials():
    import polars as pl
    from datetime import datetime
    f = pl.DataFrame({"date": [datetime(2001, 1, 5), datetime(2001, 1, 4), datetime(2001, 1, 8)],
                      "ticker": ["A", "A", "B"], "close": [2.0, 3.0, float("nan")]})
    got = v.last_closes(f, ["A", "B"])
    assert got[0] == 2.0 and np.isnan(got[1])
    assert [t["id"] for t in v.TRIALS] == ["hand:long_reversal:D"]
