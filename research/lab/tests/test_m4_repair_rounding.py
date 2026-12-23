"""Repair 1 of results/m4_repairs_prereg.md: xs_daily's rounded funding sums and the fixed order of true ties.
Synthetic rows only. Run from research/lab: python -m pytest tests/test_m4_repair_rounding.py
"""

from __future__ import annotations

import numpy as np
import polars as pl

from lab.experiments import picks, xs_daily as xs
from lab.leak import checks
from lab.paper import funding_carry as carry, gate7_gap

DAY = xs.DAY_US


def perp_raw(days: int = 60) -> dict[str, pl.DataFrame]:
    """Two USDT perps' daily bars and funding every 8 hours. Rates as Binance quotes them, multiples of 1e-8; from day
    20 on they run +a, +b, -(a+b), so the true sum of every day is 0."""
    rng = np.random.default_rng(0)
    t0 = 1_700_006_400_000_000 // DAY * DAY
    perp, fund = [], []
    for s in ("AAAUSDT", "BBBUSDT"):
        perp.append(pl.DataFrame({"symbol": s, "open_time_us": t0 + np.arange(days, dtype=np.int64) * DAY,
                                  "close": rng.uniform(90, 110, days), "quote_volume": rng.uniform(5e6, 9e6, days)}))
        r = np.round(rng.normal(1e-4, 2e-4, days * 3), 8)
        # settlements 1, 2 and 3 of a day are the ones in (its start, the next day's start]
        r[61:] = np.resize([0.00012345, 0.00022229, -0.00034574], len(r) - 61)
        fund.append(pl.DataFrame({"symbol": s, "funding_time_us": t0 + np.arange(days * 3, dtype=np.int64) * DAY // 3,
                                  "funding_rate": r}))
    out = {"spot": pl.DataFrame({"symbol": ["AAAUSDT"], "open_time_us": [t0]}), "perp": pl.concat(perp),
           "funding": pl.concat(fund)}
    return {k: f.with_columns(known_us=pl.lit(0)) for k, f in out.items()}


def perp_rows(raw, root, monkeypatch) -> pl.DataFrame:
    checks.xs_write(raw, root)
    for m in (xs, picks):
        monkeypatch.setattr(m, "ROOT", root)
    return xs.perp_daily().sort("perp", "day")


def test_funding_sums_are_the_same_whatever_the_order_and_a_zero_is_zero(tmp_path, monkeypatch):
    raw = perp_raw()
    t0 = int(raw["funding"]["funding_time_us"].min())
    a = perp_rows(raw, tmp_path / "a", monkeypatch)
    b = perp_rows({**raw, "funding": raw["funding"].reverse()}, tmp_path / "b", monkeypatch)
    for c in ("fund1", "fund7", "fund_hold"):
        assert a[c].equals(b[c]), c
        assert a[c].equals(a[c].round(12)), c
    late = a.filter(pl.col("day").is_between(t0 + 30 * DAY, t0 + 50 * DAY))
    assert late.height and (late["fund7"] == 0).all() and (late["fund1"] == 0).all()


def tied_matrix(n: int = 40) -> dict:
    """One score for everyone, the liquidity rising with the column but for two equal ones at the top."""
    liq = np.arange(1.0, n + 1)
    liq[-2] = liq[-1]
    z = np.zeros((1, n))
    return {"R": z, "fund": z, "fund7_raw": z, "adv28_raw": liq[None], "perp_adv28": liq[None], "days": np.array([0])}


def test_the_books_break_true_ties_by_liquidity_then_name():
    n, k = 40, 3
    M = tied_matrix(n)
    s = np.zeros((1, n))
    seen = []
    # The book's weights are read from its cost: a cost of 1 on one coin alone returns that coin's trade.
    for i in range(n):
        C = np.zeros((1, n))
        C[0, i] = 1.0
        a = xs.book(M, s, k, 1, 20, True, C=C)[1][0]
        b = xs.book_buffer(M, s, k, 0.5, 20, C=C)[1][0]
        assert a == b, i
        seen.append(a)
    # the 20 most liquid are columns 20 to 39; the tie at the top goes to the lower column (the name), so the long
    # side is 38, 39, 37 and the short side the three least liquid of them
    assert np.flatnonzero(seen).tolist() == [20, 21, 22, 37, 38, 39]
    only = np.eye(n)[:, None]                                   # C with a cost of 1 on one coin alone
    for f in (lambda C: xs.book(M, s, 1, 1, 20, True, C=C), lambda C: xs.book_buffer(M, s, 1, 0.5, 20, C=C)):
        assert [i for i in range(n) if f(only[i])[1][0]] == [20, 38]
    W = gate7_gap.book_kept(M, s, k, 1, 20, np.zeros((1, n)))[3][0]
    assert np.flatnonzero(W > 0).tolist() == [37, 38, 39] and np.flatnonzero(W < 0).tolist() == [20, 21, 22]
    assert np.flatnonzero(gate7_gap.book_kept(M, s, 1, 1, 20, np.zeros((1, n)))[3][0] > 0).tolist() == [38]


def test_funding_carry_breaks_true_ties_by_liquidity_then_name():
    n = 40
    E = pl.DataFrame({"day": [5 * DAY] * n, "symbol": [f"C{i:02d}USDT" for i in range(n)],
                      "perp": [f"C{i:02d}USDT" for i in range(n)], "fund7_raw": [0.0] * n,
                      "perp_adv28": [1e6 * (i // 2 + 1) for i in range(n)]})         # pairs of equal liquidity
    listing = {f"C{i:02d}": f"PF_C{i:02d}USD" for i in range(n)}
    want = [f"C{i:02d}USDT" for j in range(n // 2 - 1, -1, -1) for i in (2 * j, 2 * j + 1)]
    for seed in range(5):
        c = carry.candidates(E.sample(fraction=1.0, shuffle=True, seed=seed), 5 * DAY, set(E["perp"]), listing)
        assert c["perp"].to_list() == want[:carry.N_LIQUID], seed
