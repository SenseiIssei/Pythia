"""vol_momentum (results/vol_momentum_prereg.md) on a fake panel: the 12-1 ranking skips the last month and needs
membership and history, inverse-vol weights, the exposure cap, the book follows its names, costs, the statistics and
the bootstrap. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_vol_momentum.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.experiments import vol_momentum as v
from lab.experiments.equities_ranking import Panel


def panel(T=700, N=60, seed=0, vol=0.01, common=0.0):
    rng = np.random.default_rng(seed)
    dates = np.datetime64("1999-01-01") + np.arange(T)
    drift = np.linspace(0.002, -0.001, N)                     # name 0 the strongest, steadily
    r = drift + rng.normal(0, vol, size=(T, N)) * np.linspace(0.5, 2.0, N) + rng.normal(0, common, size=(T, 1))
    close = np.cumprod(1 + r, axis=0)
    spy = np.cumprod(1 + rng.normal(0.0003, 0.01, T))
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.ones((T, N)),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=spy)


def test_ranking_skips_the_last_month_and_needs_membership():
    P = panel()
    t = 400
    idx, w, e = v.target(P, t, "ew_raw")
    assert len(idx) == v.TOP and e == 1.0 and w.sum() == pytest.approx(1.0)
    mom = P.close[t - v.SKIP] / P.close[t - v.HISTORY] - 1
    assert set(idx) == set(np.argsort(-mom)[:v.TOP])
    P.close[t - 5:t + 1, idx[0]] *= 0.01                      # a crash inside the last month does not count
    assert idx[0] in v.target(P, t, "ew_raw")[0]
    P.member[t, idx[0]] = False
    assert idx[0] not in v.target(P, t, "ew_raw")[0]
    P.alive[t - 100, idx[1]] = False
    assert idx[1] not in v.target(P, t, "ew_raw")[0]
    assert v.target(P, 100, "ew_raw")[0].size == 0


def test_inverse_vol_weights_and_the_exposure_cap():
    P = panel()
    idx, w, e = v.target(P, 400, "iv_raw")
    sd = (P.close[400 - 63:401, idx][1:] / P.close[400 - 63:400, idx] - 1).std(axis=0, ddof=1)
    assert np.allclose(w, (1 / sd) / (1 / sd).sum())
    idx, w, e = v.target(panel(common=0.03), 400, "ew_vs")    # a wild book: exposure under 1
    assert 0 < e < 1 and w.sum() == pytest.approx(e)
    assert v.target(panel(vol=0.0005), 400, "ew_vs")[2] == 1.0  # a calm book is capped at 1, no leverage


def test_book_follows_its_names_and_pays_costs():
    P = panel(T=700)
    P.close[:] = np.cumprod(np.full((700, 60), 1.001), axis=0)  # every name +0.1 % a day
    b0 = v.run(P, "ew_raw", np.datetime64("2000-03-01"), cost=0.0)
    r = b0["v"][1:] / b0["v"][:-1] - 1
    assert np.allclose(r, 0.001)
    b1 = v.run(P, "ew_raw", np.datetime64("2000-03-01"), cost=0.001)
    assert b1["v"][-1] < b0["v"][-1] and b1["drag"] > 0


def test_stats_and_bootstrap():
    P = panel(T=900)
    b = v.run(P, "ew_vs", np.datetime64("2000-03-01"))
    s = v.stats(b, np.datetime64("2001-01-01"))
    assert s["from"] <= "2001-01-01" and s["book"]["sharpe"] is not None
    bs = v.bootstrap(b, np.datetime64("2001-01-01"))
    assert 0 <= bs["share_above"] <= 1 and bs["p5"] <= bs["p50"]


def test_trials():
    assert [t["id"] for t in v.TRIALS] == [f"hand:vol_momentum:{k}" for k in ("ew_raw", "ew_vs", "iv_raw", "iv_vs")]
