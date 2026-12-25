"""The plain low volatility rule in m4_hl_small's shape (results/lowvol_hl_small_prereg.md): the score against
xs_daily's vol28 and with rows missing, the leak check on it, the ranking, the 50 % buffer and the 10 USD minimum on a
small hand-built panel, the four conditions. Synthetic data only.

Run from research/lab:  python -m pytest tests/test_lowvol_hl_small.py
"""

from __future__ import annotations

import numpy as np
import polars as pl
import pytest

from lab import leak
from lab.experiments import director_common as dc
from lab.experiments import lowvol_hl_small as V
from lab.experiments import m4_bagged as mb
from lab.experiments import m4h
from lab.ops import trial_audit

DAY = m4h.DAY_US
D0 = 19_700 * DAY


def rows(T: int = 60, N: int = 5, seed: int = 0) -> pl.DataFrame:
    rv = np.random.default_rng(seed).gamma(2.0, 1e-3, size=(T, N))
    return pl.DataFrame({"day": np.repeat(D0 + np.arange(T) * DAY, N), "symbol": [f"C{j}" for j in range(N)] * T,
                         "rv": rv.ravel()})


def book(vol: np.ndarray, px: float = 1.0) -> dict:
    """m4h.simulate's inputs of a (T, N) volatility: flat prices, every coin equally priced, the first most traded."""
    T, N = vol.shape
    z = np.zeros((T, N))
    return {"days": D0 + np.arange(T) * DAY, "syms": [f"C{j}" for j in range(N)], "score": -vol, "R": z, "R2": z,
            "P": z + px, "P2": z + px, "F": z, "F2": z, "Fb": z, "F_hl": z, "slip": z, "dec": [None] * N,
            "mult": np.ones(N), "liq": np.tile(1e9 - np.arange(N, dtype=float), (T, 1))}


# ---------------------------------------------------------------- the score

def test_the_score_is_minus_the_root_of_the_mean_daily_variance_over_28_rows():
    p = rows()
    s = V.vol_score(p).filter(pl.col("symbol") == "C1").sort("day")["s"].to_numpy()
    x = p.filter(pl.col("symbol") == "C1").sort("day")["rv"].to_numpy()
    assert np.isnan(s[:27].astype(float)).all() and s[27] == pytest.approx(-np.sqrt(x[:28].mean()))
    assert s[59] == pytest.approx(-np.sqrt(x[32:60].mean()))


def test_the_score_equals_xs_dailys_vol28():
    from lab.experiments import xs_daily as xs
    T = 130
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, T * 24)))
    h = pl.DataFrame({"open_time_us": D0 + np.arange(T * 24) * m4h.HOUR_US, "close": c, "high": c * 1.01, "low": c * 0.99,
                      "quote_volume": c * 0 + 1e6, "taker_buy_quote_volume": c * 0 + 5e5, "trades": c * 0 + 100})
    f = xs._segment_frame(h, "AAAUSDT", int(h["open_time_us"][-1]), True)
    if f is None:
        pytest.skip("the builder needs a longer history")
    j = f.join(V.vol_score(f), on=["day", "symbol"]).filter(pl.col("vol28").is_not_null())
    assert j.height == T - 27 and j["s"].to_numpy() == pytest.approx(-j["vol28"].to_numpy(), rel=1e-12)


def test_a_missing_row_leaves_the_mean_and_its_day_keeps_the_day_before():
    p = rows()
    x = p.filter(pl.col("symbol") == "C2").sort("day")["rv"].to_numpy()
    gone = pl.DataFrame({"day": [D0 + 40 * DAY], "symbol": ["C2"]})
    a, b = V.vol_score(p), V.vol_score(p, gone)
    s = b.filter(pl.col("symbol") == "C2").sort("day")["s"].to_numpy()
    assert s[40] == s[39] and s[41] == pytest.approx(-np.sqrt(np.r_[x[13:40], x[41]].mean()))
    other = pl.col("symbol") != "C2"
    assert a.filter(other).drop_nulls().equals(b.filter(other).drop_nulls())


def test_the_score_does_not_leak_and_a_window_that_looks_ahead_is_caught():
    p = rows(120)
    res = V.leak_check(p, n_cuts=3)
    assert res["ok"] and res["runs"] == 12, leak.reason(res)
    q = p.with_columns(known_us=pl.col("day") + DAY)
    bad = leak.check(lambda x: V.score_rows(x.sort("symbol", "day").with_columns(
        rv=pl.col("rv").shift(-1).over("symbol"))), q, n_cuts=3)
    assert not bad["ok"]


def test_the_held_weights_do_not_leak():
    T, N = 40, 30
    rng = np.random.default_rng(3)
    X = {**book(rng.uniform(0.01, 0.1, (T, N))), "R": rng.normal(0, 0.03, (T, N))}
    late = np.ones((T, N), dtype=bool)
    P = {"days": X["days"], "score": X["score"], "R": X["R"], "P": X["P"] * 2}

    def fn(d):
        n = len(d["days"])
        x = {**{k: (v[:n] if isinstance(v, np.ndarray) and v.ndim == 2 else v) for k, v in X.items()}, **d}
        return mb.held_sides(x, 0, n - 1, x["slip"], late[:n], True)
    res = leak.check(fn, P, n_cuts=2, columns=X["syms"])
    assert res["ok"] and res["runs"] > 0, leak.reason(res)


def test_the_score_sits_exactly_where_the_model_has_one():
    X = {"days": D0 + np.arange(3) * DAY, "syms": ["A", "B"], "score": np.array([[1, np.nan], [2, 3], [np.nan, 4.0]])}
    s = pl.DataFrame({"day": np.repeat(X["days"], 2), "symbol": ["A", "B"] * 3, "s": [-1.0, -2, -3, -4, -5, -6]})
    assert np.array_equal(V.on_cells(X, s), [[-1, np.nan], [-3, -4], [np.nan, -6]], equal_nan=True)
    with pytest.raises(ValueError, match="1 coin days"):
        V.on_cells(X, s.filter(pl.col("s") != -4))


# ---------------------------------------------------------------- the book

def sides(vol: np.ndarray, listed: np.ndarray | None = None) -> np.ndarray:
    X = book(vol)
    ls = np.ones(vol.shape, dtype=bool) if listed is None else listed
    return mb.held_sides(X, 0, len(vol) - 1, X["slip"], ls, True)


def test_the_calmest_ten_are_long_and_the_wildest_ten_short_one_close_late():
    vol = np.tile(np.linspace(0.01, 0.4, 40), (3, 1))
    W = sides(vol)
    assert (W[0] == 0).all()                                 # no score of the day before
    assert (W[1:, :10] == 1).all() and (W[1:, 30:] == -1).all() and (W[1:, 10:30] == 0).all()
    ls = np.ones(vol.shape, dtype=bool)
    ls[:, :5] = False                                        # not on Hyperliquid: the next five calm ones
    W = sides(vol, ls)
    assert (W[1:, :5] == 0).all() and (W[1:, 5:15] == 1).all()


def test_a_name_stays_until_it_leaves_its_sides_better_half():
    vol = np.tile(np.linspace(0.01, 0.4, 40), (4, 1))
    vol[1, 0] = 0.155                                        # coin 0 falls to rank 15 of 40: kept
    vol[2, 0] = 0.255                                        # to rank 25: sold a close later, coin 10 comes in
    W = sides(vol)
    assert W[1, 0] == 1 and W[2, 0] == 1 and W[2, 10] == 0
    assert W[3, 0] == 0 and W[3, 10] == 1 and (W[3] == 1).sum() == 10


def test_under_200_usd_no_new_name_reaches_the_ten_dollar_minimum():
    vol = np.tile(np.linspace(0.01, 0.4, 40), (3, 1))
    X = book(vol)
    args = (0, 2, 10, 1, )
    ls = np.ones(vol.shape, dtype=bool)
    a = m4h.simulate(X, *args, 230.0, 0.0, "base", ls)
    b = m4h.simulate(X, *args, 199.0, 0.0, "base", ls)
    assert (a["wanted"], a["sent"], a["skip_min"]) == (20, 20, 0)      # 11.50 USD each
    assert b["sent"] == 0 and b["wanted"] == b["skip_min"] == 60       # 9.95 USD each, wanted again every day


# ---------------------------------------------------------------- the conditions

def test_the_longest_run_under_the_line_is_in_a_row():
    x = np.array([0.0, -0.2, 0.0, 0.3, -0.3, 0.0, 0.0, 0.5])
    assert V.longest_under(x, 230.0, 200.0) == 3 and V.longest_under(np.zeros(5), 230.0, 200.0) == 0


GOOD = {"2024": 0.1, "2025": 0.2, "2026": 0.01}


def test_each_condition_can_fail_alone():
    ok = lambda *a: [c["ok"] for c in V.rule(*a).values()]             # noqa: E731
    assert ok(1.23, 0.01, GOOD, 30) == [True] * 4
    assert ok(1.2299, 0.01, GOOD, 30) == [False, True, True, True]
    assert ok(1.3, 0.0, GOOD, 30) == [True, False, True, True]
    assert ok(1.3, 0.01, {**GOOD, "2026": -0.001}, 30) == [True, True, False, True]
    assert ok(1.3, 0.01, {"2024": 0.1, "2025": 0.2}, 30)[2] is False   # a year without days is no pass
    assert ok(1.3, 0.01, GOOD, 31) == [True, True, True, False]


def test_years_compound_and_btc_is_taken_out():
    days = np.array([dc.us("2024-12-31"), dc.us("2025-01-01"), dc.us("2025-01-02"), dc.us("2026-06-28")])
    y = V.year_returns(np.array([0.1, 0.1, 0.1, -0.1]), days)
    assert y == pytest.approx({"2024": 0.1, "2025": 0.21, "2026": -0.1})
    rng = np.random.default_rng(2)
    b, e = rng.normal(0, 0.03, 900), rng.normal(0, 1e-4, 900)
    r = V.after_btc(0.001 - 0.2 * b + e, b)
    assert r["beta"] == pytest.approx(-0.2, abs=1e-3) and r["alpha_ann"] == pytest.approx(0.365, abs=0.01)


def test_the_trial_is_declared_and_the_bars_are_the_registered_ones():
    text = (dc.RESULTS / "lowvol_hl_small_prereg.md").read_text(encoding="utf-8")
    assert f"`{V.ID}`" in text and "at least 1.23" in text and "at flat 20 bps" in text
    assert "under 200 USD for more than 30 days in a row" in text
    assert (V.MIN_SHARPE, V.FLAT, V.LINE, V.MAX_UNDER) == (1.23, 20, 200.0, 30)
    assert {(s, f): n for s, f, n, *_ in trial_audit.DECLARED}[("lowvol_hl_small", "hand")] == 1
    assert m4h.CUT == "2026-06-30" and dc.us(m4h.OOS_TO) < dc.us("2026-07-01")
