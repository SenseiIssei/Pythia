"""M4MV, a minimum volume filter on m4_hl_small's universe (results/m4_minvol_prereg.md): the filtered book equals
M4H's without a filter, the short leg only and both legs keep the thin names where the rule says, the measures and
the reading rule, the trials, and the forward part on a fixture of dry-run orders and recorded books. Synthetic data
only. Run from research/lab:  python -m pytest tests/test_m4_minvol.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.collect import perps_books as pb
from lab.experiments import director_common as dc
from lab.experiments import m4_fill_c2 as fc2
from lab.experiments import m4_minvol as mv
from lab.experiments import m4h

D0 = dc.us("2024-01-01")
DAY = m4h.DAY_US


def world(T: int = 60, N: int = 40, seed: int = 0) -> dict:
    """N coins with random scores, returns and funding; liquidity descending with the column (column 0 deepest)."""
    g = np.random.default_rng(seed)
    R = g.normal(0, 0.03, (T, N))
    return {"days": D0 + np.arange(T) * DAY, "score": g.normal(size=(T, N)),
            "liq": np.tile(100e6 - np.arange(N) * 2e6, (T, 1)), "R": R, "R2": R.copy(),
            "P": g.uniform(0.5, 50, (T, N)), "F": g.normal(0, 1e-4, (T, N)), "F_hl": g.normal(0, 1e-4, (T, N)),
            "F2": np.full((T, N), np.nan), "Fb": np.zeros((T, N)), "slip": np.full((T, N), 5e-4),
            "dec": [2] * N, "mult": np.ones(N), "listed": np.ones((T, N), dtype=bool)}


def test_without_a_filter_it_is_m4hs_simulate():
    X = world()
    for cap in (230.0, 50.0, None):
        a = mv.simulate(X, 0, 59, 10, cap, 4.5e-4, X["listed"])
        b = m4h.simulate(X, 0, 59, 10, 1, cap, 4.5e-4, "base", X["listed"], keep_weights=True)
        assert np.array_equal(a["ret"], b["ret"]) and np.array_equal(a["W"], b["W"])
        assert a["slip"] == b["slip"] and a["fees"] == b["fees"]


def test_short_targets_with_everything_eligible_are_m4hs():
    g = np.random.default_rng(1)
    for _ in range(20):
        w = np.where(g.random(40) < 0.3, g.choice([-0.05, 0.1], 40), 0.0)
        s, idx = g.normal(size=40), np.sort(g.choice(40, 30, replace=False))
        assert np.array_equal(mv.short_targets(w, s, idx, 10, 1, np.ones(40, dtype=bool)),
                              m4h.targets(w, s, idx, 10, 1))


def test_short_only_never_shorts_a_thin_name_and_both_legs_never_hold_one():
    X = world()
    S = X["slip"]
    ok = mv.eligible(X["liq"], 40e6)                       # columns 31 to 39 under the threshold
    assert ok[:, :31].all() and not ok[:, 31:].any()
    base = mv.run(X, 1, 59, S, X["listed"], None, None, capital=None)
    assert (base["W"][:, 31:] < 0).any() and (base["W"][:, 31:] > 0).any()
    short = mv.run(X, 1, 59, S, X["listed"], ok, "short", capital=None)
    assert not (short["W"][:, 31:] < 0).any() and (short["W"][:, 31:] > 0).any()
    assert ((short["W"] < 0).sum(1)[5:] == 10).all()       # the short side refills from the eligible names
    both = mv.run(X, 1, 59, S, X["listed"], ok, "both", capital=None)
    assert not (both["W"][:, 31:] != 0).any()
    setn, under = mv.removed_names(X, 1, 59, X["listed"], ok)
    assert setn == 40 and under == 9


def test_a_held_short_that_falls_under_the_threshold_leaves():
    w = np.zeros(30)
    w[29] = -0.1
    s, idx = -np.arange(30, dtype=float), np.arange(30)
    ok = np.ones(30, dtype=bool)
    assert mv.short_targets(w, s, idx, 5, 1, ok)[29] == -0.1
    ok[29] = False
    t = mv.short_targets(w, s, idx, 5, 1, ok)
    assert t[29] == 0 and (t < 0).sum() == 5 and t[28] == -0.1


def test_the_run_trades_one_close_late():
    X = world()
    r = mv.run(X, 1, 59, X["slip"], X["listed"], None, None)
    Xl = {**X, "score": np.vstack([np.full((1, 40), np.nan), X["score"][:-1]]), "F": X["F_hl"]}
    b = m4h.simulate({**Xl, "slip": X["slip"]}, 1, 59, 10, 1, 230.0, 0.0, "base", X["listed"])
    assert np.array_equal(r["ret"], b["ret"])


def test_measures_and_reading():
    r = {"ret": np.array([0.01, -0.005, 0.002]), "fees": 0.0, "slip": 0.003, "eq_days": 3.0, "dead": None,
         "tr": np.array([[0.1, 0.1], [0.0, 0.0], [0.05, 0.0]])}
    m = mv.measures(r)
    assert m["cost"] == pytest.approx(0.001 * 365) and m["net"] == pytest.approx(0.007 / 3 * 365)
    assert m["gross"] == pytest.approx(m["net"] + m["cost"]) and m["turnover"] == pytest.approx(0.25 / 3)
    assert mv.reading(0.01, 0.1, 0.5) == "saves" and mv.reading(-0.01, -0.5, -0.1) == "costs"
    assert mv.reading(0.01, -0.1, 0.5) == "unclear" and mv.reading(-0.01, 0.1, 0.5) == "unclear"


def test_six_small_trials_with_their_in_sample_sharpes():
    T = mv.trials({f"{leg}:{key}": 0.5 for leg, key, _ in mv.VARIANTS})
    assert len(T) == 6 and len({t["id"] for t in T}) == 6
    assert all(t["family"] == "small" and t["sharpe"] == 0.5 and t["source"] == mv.PREREG for t in T)
    assert "small:m4_minvol:short:25m" in {t["id"] for t in T}


def test_proposal_needs_a_saving_backtest_and_a_forward_not_below_zero():
    o = {"backtest": {"variants": {"short:10m": {"reading": "saves", "net_diff": 0.02},
                                   "both:10m": {"reading": "saves", "net_diff": 0.05},
                                   "short:25m": {"reading": "unclear", "net_diff": 0.09}}},
         "forward": {"variants": {"short:10m": {"net_usd": 0.1}, "both:10m": {"net_usd": -0.2}}}}
    assert mv.proposal(o) == {"variant": "short:10m", "others": []}
    o["forward"]["variants"]["both:10m"]["net_usd"] = 0.0
    assert mv.proposal(o) == {"variant": "both:10m", "others": ["short:10m"]}
    o["backtest"]["variants"] = {"short:10m": {"reading": "costs", "net_diff": -0.1}}
    assert mv.proposal(o) is None


# ---------------------------------------------------------------- forward

def book(mid: float, half_bps: float, step_bps: float, sz: float, n: int = 20) -> dict:
    b = [mid * (1 - (half_bps + k * step_bps) / 1e4) for k in range(n)]
    a = [mid * (1 + (half_bps + k * step_bps) / 1e4) for k in range(n)]
    return {"bid_px": b, "bid_sz": [sz] * n, "ask_px": a, "ask_sz": [sz] * n}


def snap(day: str, coin: str, bk: dict) -> dict:
    t = dc.us(day) + 6 * 3_600_000_000 + 5_000_000
    return {"ts_us": t, "collected_us": t, "known_us": t, "backfilled": False, "slot_us": t - t % pb.SLOT_US,
            "symbol": coin, "coin": coin, "rebalance": True, **bk}


@pytest.fixture
def fwd(tmp_path):
    """THIN (5 M a day) shorted on 11-23 (no book yet) and added to on 11-24, closed on 11-26; DEEP (80 M) long from
    11-23; three order days and one without orders. THIN's book: 10 bps half spread, 2 coins a level."""
    od = tmp_path / "orders"
    od.mkdir()
    days = {"2026-11-23": [("THIN", "sell", 10, 20.0), ("DEEP", "buy", 2, 20.0)],
            "2026-11-24": [("THIN", "sell", 5, 10.0)], "2026-11-25": [],
            "2026-11-26": [("THIN", "buy", 15, 27.0)]}
    for d, os_ in days.items():
        (od / f"{d}.json").write_text(json.dumps({"decision_day": dc.day_str(dc.us(d) - 2 * DAY), "orders": [
            {"coin": c, "side": s, "size": str(n), "notional_usd": u} for c, s, n, u in os_]}), encoding="utf-8")
    rows = {}
    px = {"THIN": [2.0, 2.0, 2.0, 1.9, 1.8], "DEEP": [10.0, 10.0, 10.0, 10.5, 11.0]}
    for c, adv in (("THIN", 5e6), ("DEEP", 80e6)):
        for i, d in enumerate(("2026-11-20", "2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24", "2026-11-25")):
            rows[(c, d)] = (adv, px[c][min(i, 4)] if i else None)
    R = pl.DataFrame([snap(d, "THIN", book(2.0, 10, 10, 2.0)) for d in ("2026-11-24", "2026-11-26")] +
                     [snap(d, "DEEP", book(10.0, 1, 1, 1000.0)) for d in ("2026-11-24", "2026-11-26")],
                     schema=pb.SCHEMA).with_columns(day=pl.col("collected_us") // DAY * DAY, marked_row=pl.lit(True))
    return mv.order_days(od, "2026-11-20", "2026-12-01"), rows, R


def test_forward_removes_the_thin_short_and_prices_it_on_the_book(fwd):
    ds, rows, R = fwd
    o = mv.forward(ds, rows, R, 230.0)
    assert o["orders"] == 4 and o["days"] == 4 and o["priced"] == 2
    for leg in ("short", "both"):
        v = o["variants"][f"{leg}:10m"]
        assert v["coins"] == ["THIN"] and v["orders"] == 3 and v["priced"] == 2     # 11-23 has no book
        c24 = fc2.order_cost(R, dc.us("2026-11-24"), "THIN", False, coins=5.0)
        c26 = fc2.order_cost(R, dc.us("2026-11-26"), "THIN", True, coins=15.0)
        assert c24 == pytest.approx(18.0) and c26 == pytest.approx(640 / 15)
        assert v["saved_usd"] == pytest.approx((10 * (c24 + 4.5) + 27 * (c26 + 4.5)) / 1e4)
        assert v["depth_median"] is not None and v["depth_median"] > 0
    # THIN's prices by order day: 11-23 2.0 (row 11-22), 11-24 1.9, 11-25 1.8, 11-26 1.8; short 10 then 15 units
    # (scale 1: 20 USD / 10 units / 2.0): -10 x (1.9 - 2.0) + -15 x (1.8 - 1.9) + -15 x 0 = 2.5 USD given up
    assert o["variants"]["short:10m"]["pnl_usd"] == pytest.approx(2.5)
    v = o["variants"]["both:50m"]                       # DEEP stays; THIN as before
    assert v["coins"] == ["THIN"]
    v = o["variants"]["both:25m"]
    assert v["net_usd"] == pytest.approx(v["saved_usd"] - v["pnl_usd"])
    assert v["net_pct"] == pytest.approx(v["net_usd"] / 230.0)


def test_forward_short_only_keeps_a_thin_long(fwd):
    ds, rows, R = fwd
    rows = {(("THIN" if c == "DEEP" else "DEEP"), d): v for (c, d), v in rows.items()}   # swap the volumes
    o = mv.forward(ds, rows, R, 230.0)
    assert o["variants"]["short:10m"]["orders"] == 0 and o["variants"]["short:10m"]["pnl_usd"] == 0.0
    assert o["variants"]["both:10m"]["coins"] == ["DEEP"] and o["variants"]["both:10m"]["orders"] == 1


def test_markdown_renders_a_stopped_and_a_full_run():
    st = {"sha256": "36774aa37afa" + "0" * 52}
    o = {"generated": "now", "panel": st, "backtest": {"check": {"days": 3, "max_diff": 1.0, "ok": False},
                                                       "stopped": "differs"}}
    assert "Stopped" in mv.markdown(o)
    pos = {f"k{k}:{u:.0f}": [1.0, 2.0] for k, u in mv.SMALL}
    base = {"cost": 0.1, "net": 0.3, "gross": 0.4, "turnover": 0.05, "sharpe": 1.4, "cagr": 0.4, "max_dd": 0.2,
            "dsr_all": 0.0, "dsr_small": 0.1, "positions": pos}
    var = {f"{leg}:{key}": {**base, "leg": leg, "key": key, "threshold": thr, "set": 70.0, "under": 5.0,
                            "held_share": {"long": 0.1, "short": None}, "cost_saved": 0.01, "return_lost": 0.02,
                            "net_diff": -0.01, "boot_p05": -0.3, "boot_p95": 0.2, "reading": "unclear"}
           for leg, key, thr in mv.VARIANTS}
    o["backtest"] = {"check": {"days": 3, "max_diff": 0.0, "ok": True}, "first": "2024-01-01", "last": "2026-06-28",
                     "trials": ["a"], "pool": {"all": {"n_trials": 9}, "small": {"n_trials": 2}}, "base": base,
                     "variants": var}
    o["forward"] = {"first": "2026-10-30", "last": "2026-12-01", "orders": 1, "days": 1, "priced": 0,
                    "no_volume": [], "depth_all_median": None, "variants": {k: {
                        "orders": 0, "usd": 0.0, "priced": 0, "priced_usd": 0.0, "cost_bps": None, "saved_usd": 0.0,
                        "pnl_usd": 0.0, "net_usd": 0.0, "net_pct": 0.0, "depth_median": None, "coins": []}
                        for k in var}}
    o["proposal"] = None
    md = mv.markdown(o)
    assert "short 25 M" in md and "No variant" in md and "\u2014" not in md
