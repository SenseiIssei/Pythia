"""direct_index (results/direct_index_prereg.md) on a fake panel: month-end decisions, eligibility and the dollar
volume ranking, the tracking weights recover a known basket, a book of names that move with SPY tracks it, the 1 USD
minimum skips legs, the statistics. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_direct_index.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import direct_index as d
from lab.experiments.equities_ranking import Panel


def panel(T=420, N=4, growth=None, seed=0):
    dates = np.datetime64("2007-01-01") + np.arange(T)
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0003, 0.01, size=T) if growth is None else np.full(T, growth)
    spy = np.cumprod(1 + r)
    close = np.tile(spy[:, None], (1, N))
    dv = np.tile(np.arange(N, 0, -1, dtype=float) * 1e6, (T, 1))
    member = np.ones((T, N), bool)
    alive = np.ones((T, N), bool)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=dv, member=member, alive=alive,
                 spy=spy)


def test_decisions_are_month_ends_with_a_next_day():
    P = panel(T=70)
    dec = d.decisions(P.dates)
    assert [str(P.dates[i]) for i in dec] == ["2007-01-31", "2007-02-28"]


def test_candidates_rank_by_dollar_volume_and_need_history_and_membership():
    P = panel()
    t = 300
    idx, _ = d.candidates(P, t, 2)
    assert idx.tolist() == [0, 1]
    P.member[t, 0] = False
    P.alive[t - 10, 1] = False                       # a gap inside the 252 days
    idx, _ = d.candidates(P, t, 2)
    assert idx.tolist() == [2, 3]
    P.dv[t - 20:t + 1, 2] = np.nan                   # 21 of 63 days without volume: under the 50 needed
    idx, _ = d.candidates(P, t, 2)
    assert idx.tolist() == [3]
    assert d.candidates(P, 100, 2)[0].size == 0      # under 252 days of history


def test_te_weights_recover_a_basket():
    rng = np.random.default_rng(1)
    R = rng.normal(0, 0.01, size=(252, 5))
    w = np.array([0.5, 0.3, 0.2, 0.0, 0.0])
    got = d.te_weights(R, R @ w)
    assert got.sum() == pytest.approx(1.0) and np.allclose(got, w, atol=1e-3)


def test_dv_book_of_names_that_move_with_spy_tracks_it():
    P = panel()
    b = d.run(P, "dv", 3, np.datetime64("2008-01-01"))
    assert str(b["days"][0]) == "2008-01-01"         # decided 2007-12-31, filled the next day
    s = d.stats(b)
    assert s["te"] < 1e-6 and b["rebalances"] >= 2
    assert b["v"][-1] == pytest.approx(b["spy"][-1], rel=1e-9)   # the first fill's cost is before the value 1


def test_te_book_runs_and_holds_at_most_n():
    P = panel(seed=2)
    rng = np.random.default_rng(3)
    P.close = P.close * np.cumprod(1 + rng.normal(0, 0.002, size=P.close.shape), axis=0)
    b = d.run(P, "te", 3, np.datetime64("2008-01-01"))
    assert b["held"] <= 3 and np.all(np.isfinite(b["v"]))


def test_the_minimum_skips_small_legs():
    P = panel(growth=0.0)
    b = d.run(P, "dv", 3, np.datetime64("2008-01-01"), start_usd=1.5)   # legs of 0.25 to 0.75 USD
    assert b["skipped"] == b["legs"] and b["legs"] > 0 and np.allclose(b["v"], 1.0)
    b = d.run(P, "dv", 3, np.datetime64("2008-01-01"), start_usd=1000.0)
    assert b["skipped"] == 0


def test_cost_and_stats():
    P = panel(growth=0.0)
    b = d.run(P, "dv", 3, np.datetime64("2008-01-01"))
    assert b["drag"] == pytest.approx(d.COST / (1 + d.COST))   # one buy of the book net of its cost, then none
    s = d.stats(b)
    assert s["gap"] == pytest.approx(0.0) and s["book"]["max_dd"] == pytest.approx(0.0)


def test_trials():
    assert len(d.TRIALS) == 6 and "hand:direct_index:te:50" in {t["id"] for t in d.TRIALS}
