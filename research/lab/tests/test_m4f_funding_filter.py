"""M4F, a funding filter on m4_hl_small's legs: the 3-day signal (Binance's, Hyperliquid's window and fallback), X from
the in-sample candidates, the blocks and their late shift, the filtered targets and account (equal to m4h's without a
filter), the checks, the pass rule and the proposal, the 6 trials, the json and the table. Synthetic data only.

Run from research/lab:  python -m pytest tests/test_m4f_funding_filter.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import director_common as dc
from lab.experiments import m4f_funding_filter as F
from lab.experiments import m4h

D0 = dc.us("2024-01-01")
DAY = F.DAY_US


def world(T: int = 8, N: int = 30, r: float = 0.0, seed: int | None = None) -> dict:
    """N coins, column 0 the best score and the most liquid; with a seed random scores, returns and funding."""
    R = np.full((T, N), r)
    score = np.tile(-np.arange(N, dtype=float), (T, 1))
    Fh = np.zeros((T, N))
    if seed is not None:
        g = np.random.default_rng(seed)
        R, score, Fh = g.normal(0, 0.03, (T, N)), g.normal(size=(T, N)), g.normal(0, 1e-3, (T, N))
    return {"days": D0 + np.arange(T) * DAY, "score": score, "liq": np.tile(1e9 - np.arange(N, dtype=float), (T, 1)),
            "R": R, "R2": R.copy(), "P": np.ones((T, N)), "P2": np.ones((T, N)), "F": Fh, "F2": Fh,
            "Fb": np.zeros((T, N)), "F_hl": Fh, "slip": np.full((T, N), 5e-4), "dec": [None] * N,
            "mult": np.ones(N), "listed": np.ones((T, N), dtype=bool)}


# ---------------------------------------------------------------- the signal

def test_binances_signal_sums_fund1_over_three_days():
    days = D0 + np.arange(5) * DAY
    F1 = np.array([[1.0], [2.0], [np.nan], [4.0], [8.0]])
    assert F.fund3_binance(F1, days)[:, 0].tolist() == [1.0, 3.0, 3.0, 6.0, 12.0]


def test_hyperliquids_signal_needs_48_hours_in_the_72_before_the_close():
    days = D0 + np.arange(4) * DAY
    end = days[2] + DAY                                      # the close of day 2
    ts = end - np.arange(72)[::-1] * F.HOUR_US                 # 72 hourly rates ending at the close
    rec = {"AAA": (ts, np.full(72, 1e-5)), "BBB": (ts[-40:], np.full(40, 1e-5))}
    h = F.fund3_hl(days, ["AAA", "BBB", None], rec)
    assert h[2, 0] == pytest.approx(72e-5)
    assert np.isnan(h[2, 1]) and np.isnan(h[:, 2]).all()       # 40 hours only; no record
    assert h[3, 0] == pytest.approx(48e-5)                     # day 3's window holds the last 48 of them
    assert np.isnan(h[0, 0])
    sig = F.signal(np.ones((4, 3)), h)
    assert sig[2, 0] == pytest.approx(72e-5) and sig[2, 1] == 1.0
    assert F.signal(np.ones((4, 3)), None).tolist() == np.ones((4, 3)).tolist()


def test_hl_records_take_the_free_file_first_and_perps_all_for_the_rest(tmp_path):
    free = tmp_path / "funding.parquet"
    pl.DataFrame({"ts_us": [D0, D0, dc.us(m4h.LOCKBOX)], "coin": ["AAA", "ZZZ", "AAA"],
                  "funding_rate": [1.0, 9.0, 7.0]}).write_parquet(free)
    pa = tmp_path / "pa"
    pa.mkdir()
    for c, v in (("AAA", 2.0), ("BBB", 3.0)):
        pl.DataFrame({"ts_us": [D0], "funding_rate": [v]}).write_parquet(pa / f"{c}.parquet")
    rec = F.hl_records(["AAA", "BBB", None, "CCC"], free, pa)
    assert set(rec) == {"AAA", "BBB"}
    assert rec["AAA"][1].tolist() == [1.0]                     # the free file's, the lockbox's row dropped
    assert rec["BBB"][1].tolist() == [3.0]


def test_x_comes_from_the_in_sample_candidates_and_is_never_against_the_side():
    X = world(T=3, N=40)
    sig = np.tile(np.linspace(1e-3, -1e-3, 40), (3, 1))        # the best scored pay the most, the worst receive less
    th = F.thresholds(X, sig, 0, 2)
    assert th["n_short"] == th["n_long"] == 30
    short_c = sig[0, 30:40]
    assert th["q10_short"] == pytest.approx(np.percentile(short_c, 10))
    assert th["x_short"] == pytest.approx(-th["q10_short"]) and th["x_long"] == pytest.approx(th["q90_long"])
    th2 = F.thresholds(X, np.abs(sig) + 1e-4, 0, 2)              # every short receives funding: X 0
    assert th2["x_short"] == 0.0


def test_blocks_by_variant_and_one_close_late():
    sig = np.array([[-5.0, 0.0, 5.0], [0.0, 0.0, 0.0]])
    th = {"x_short": 1.0, "x_long": 1.0}
    assert F.blocks(sig, th, None, False) == (None, None)
    nl, ns = F.blocks(sig, th, "short", False)
    assert nl is None and ns[0].tolist() == [True, False, False]
    nl, ns = F.blocks(sig, th, "long", False)
    assert ns is None and nl[0].tolist() == [False, False, True]
    nl, ns = F.blocks(sig, th, "both", True)
    assert not nl[0].any() and not ns[0].any()                 # the first late row has no signal
    assert ns[1].tolist() == [True, False, False] and nl[1].tolist() == [False, False, True]


# ---------------------------------------------------------------- the account

def test_targets_without_blocks_are_m4hs():
    g = np.random.default_rng(3)
    for _ in range(50):
        N = 40
        score, w = g.normal(size=N), np.where(g.random(N) < 0.3, g.normal(0, 0.05, N), 0.0)
        idx = np.sort(g.choice(N, 30, replace=False))
        assert np.array_equal(F.targets(w, score, idx, 10, 1), m4h.targets(w, score, idx, 10, 1))


def test_a_blocked_short_is_not_entered_and_the_next_name_takes_its_place():
    N = 30
    score = -np.arange(N, dtype=float)
    ns = np.zeros(N, dtype=bool)
    ns[N - 1] = True
    t = F.targets(np.zeros(N), score, np.arange(N), 10, 1, None, ns)
    assert t[N - 1] == 0 and (t < 0).sum() == 10 and t[N - 11] < 0
    assert (t > 0).sum() == 10


def test_a_held_blocked_name_leaves_its_side():
    N = 30
    score = -np.arange(N, dtype=float)
    w = np.zeros(N)
    w[0], w[N - 1] = 0.05, -0.05
    nl = np.zeros(N, dtype=bool)
    nl[0] = True
    t = F.targets(w, score, np.arange(N), 10, 1, nl, None)
    assert t[0] == 0 and t[N - 1] == -0.05 and (t > 0).sum() == 10


@pytest.mark.parametrize("capital,late", [(None, False), (230.0, True), (100.0, False)])
def test_the_account_without_a_filter_is_m4hs(capital, late):
    X = world(T=12, N=40, seed=5)
    X["dec"] = [2] * 40
    nan = np.full(X["R"].shape, np.nan)
    mine = F.simulate(X, 0, 11, capital, X["slip"], X["listed"], late, True)
    ref = m4h.simulate({**X, "F": X["F_hl"], "F2": nan,
                        "score": F.s2.late_score(X["score"]) if late else X["score"]},
                       0, 11, 10, 1, capital, 0.0, "base", X["listed"])
    assert np.allclose(mine["ret"], ref["ret"], atol=1e-12)
    assert mine["fund_long"] + mine["fund_short"] == pytest.approx(ref["funding"])
    assert mine["cost"] == pytest.approx(ref["slip"])
    assert mine["sent"] == ref["sent"] and mine["wanted"] == ref["wanted"]


def test_funding_splits_by_leg_and_the_summary_adds_up():
    X = world(T=4, N=30)
    X["F_hl"] = np.full((4, 30), 1e-3)                          # longs pay, shorts receive
    r = F.simulate(X, 0, 3, None, X["slip"], None, False, True)
    assert r["fund_long"] > 0 > r["fund_short"]
    assert r["fund_long"] + r["fund_short"] == pytest.approx(0.0, abs=1e-12)    # 0.5 gross a side
    s = F.summary(r, X["days"][:4])
    assert s["net_ann"] == pytest.approx(s["gross_ann"] - s["funding_ann"] - s["cost_ann"])
    assert s["held"] == 20 and s["turnover"] == pytest.approx(1.0 / 4)


def test_a_small_account_sends_nothing_below_the_minimum():
    X = world(T=3, N=30)
    p = F.positions(F.simulate(X, 0, 2, 50.0, X["slip"], None, False, True))
    assert p["held"] == 0 and p["sent_share"] == 0.0 and p["wanted"] > 0       # 2.5 USD orders under 10 USD


# ---------------------------------------------------------------- checks, judging, trials

def test_the_checks_compare_the_band_m4h_and_m4s2(tmp_path):
    X = world(T=10, N=40, seed=7)
    X["dec"] = [None] * 40
    c = m4h.SERIES["m4_hl_small"]
    nan = np.full(X["R"].shape, np.nan)
    band = m4h.simulate({**X, "F": X["F_hl"], "F2": nan}, 0, 9, 10, 1, c["capital"], c["fee"], "base",
                        X["listed"])["ret"]
    pl.DataFrame({"day": X["days"], "ret": band}).write_parquet(tmp_path / c["file"])
    late = F.simulate(X, 0, 9, F.CAPITAL, X["slip"], X["listed"], True, True)["ret"]
    sp = tmp_path / "m4_step2.json"
    sp.write_text(json.dumps({"books": {"m4_hl_small": {"oos_returns": [round(float(v), 10) for v in late]}}}))
    ck = F.check_base(X, X["slip"], 0, 9, tmp_path, sp)
    assert all(v["ok"] for v in ck.values()), ck
    sp.write_text(json.dumps({"books": {"m4_hl_small": {"oos_returns": [float(v) + 1e-6 for v in late]}}}))
    assert not F.check_base(X, X["slip"], 0, 9, tmp_path, sp)["m4s2"]["ok"]
    assert not F.check_base(X, X["slip"], 0, 9, tmp_path / "none", tmp_path / "none.json")["band"]["ok"]


def row(sl, se, cl, ce, fund):
    return {"late": {"sharpe": sl, "cagr": cl, "funding_ann": fund}, "era": {"sharpe": se, "cagr": ce}}


@pytest.mark.parametrize("v,pbo,ok", [
    (row(1.6, 1.3, 0.5, 0.4, 0.05), 0.1, True),
    (row(1.6, 1.1, 0.5, 0.4, 0.05), 0.1, False),       # on time below the base
    (row(1.6, 1.3, 0.5, 0.3, 0.05), 0.1, False),       # CAGR on time below
    (row(1.6, 1.3, 0.5, 0.4, 0.20), 0.1, False),       # pays more funding
    (row(1.6, 1.3, 0.5, 0.4, 0.05), 0.2, False),       # PBO at the bar
    (row(1.6, 1.3, 0.5, 0.4, 0.05), None, False),
])
def test_the_pass_rule(v, pbo, ok):
    base = row(1.5, 1.2, 0.45, 0.38, 0.10)
    assert F.passes(v, base, pbo)["pass"] is ok


def test_the_proposal_is_the_passing_variant_with_the_best_in_sample_sharpe():
    rows = {v: {"judge": {"pass": v != "long"}} for v in F.VARIANTS}
    ins = {"short:late": 0.8, "long:late": 2.0, "both:late": 0.9}
    assert F.proposal(rows, ins) == "both"
    assert F.proposal({v: {"judge": {"pass": False}} for v in F.VARIANTS}, ins) is None


def test_six_small_trials_with_their_in_sample_sharpes():
    ins = {f"{v}:{c}": 0.1 * i for i, (v, c) in enumerate((v, c) for v in F.VARIANTS for c in F.CASES)}
    T = F.trials_of({**ins, "base:late": 9.0})
    assert [t["id"] for t in T] == ["small:m4f:short:late", "small:m4f:short:era", "small:m4f:long:late",
                                    "small:m4f:long:era", "small:m4f:both:late", "small:m4f:both:era"]
    assert all(t["family"] == "small" and t["source"] == F.PREREG for t in T)
    assert T[3]["sharpe"] == pytest.approx(0.3)


def fake_run() -> dict:
    case = {"sharpe": 1.0, "cagr": 0.3, "max_dd": 0.2, "by_year": {"2024": 1.0, "2025": 0.9}, "gross_ann": 0.5,
            "funding_ann": 0.1, "funding_long_ann": 0.06, "funding_short_ann": 0.04, "cost_ann": 0.1,
            "net_ann": 0.3, "turnover": 0.05, "held": 19.5, "dead": None}
    small = {"50usd": {"held": 0.0, "sent_share": 0.0, "wanted": 9}, "100usd": {"held": 3.0, "sent_share": 0.4,
                                                                               "wanted": 9}}
    rows = {k: {"late": case, "era": case, "small": small, "dsr_all": 0.01, "dsr_small": 0.1, "oos_returns": [0.0]}
            for k in ("base", *F.VARIANTS)}
    for v in F.VARIANTS:
        rows[v]["judge"] = {"sharpe": False, "cagr": False, "funding": True, "pbo": False, "pass": False}
    return {"generated": "2026-12-01T00:00:00+00:00", "prereg": F.PREREG, "panel": {"sha256": "ab" * 32},
            "check": {k: {"days": 910, "max_diff": 0.0, "ok": True} for k in ("band", "m4h", "m4s2")},
            "thresholds": {"x_short": 1e-3, "x_long": 2e-3, "q10_short": -1e-3, "q90_long": 2e-3, "n_short": 7000,
                           "n_long": 7000, "drop_short": 0.1, "drop_long": 0.1},
            "in_sample": {f"{k}:{c}": 0.5 for k in ("base", *F.VARIANTS) for c in F.CASES}, "rows": rows,
            "pbo": {"pbo": 0.5, "n": 4, "combos": 12870, "days": 1640, "median_logit": 0.0}, "proposal": None,
            "sources": {"2024": 0.6}, "trials": ["x"] * 6,
            "pool": {"all": {"n_trials": 7483, "sr0_annual": 3.2}, "small": {"n_trials": 1936, "sr0_annual": 2.1}}}


def test_the_json_and_the_table(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "RESULTS", tmp_path)
    o = fake_run()
    F.write_json(o)
    d = json.loads((tmp_path / "m4f_funding_filter.json").read_text())
    assert d["panel"] == "ab" * 32 and set(d["rows"]) == {"base", "short", "long", "both"}
    md = F.markdown(o)
    assert md.count("| m4f_") >= 9 and "m4_hl_small's rule (base)" in md
    assert "none; no variant passes" in md and "\u2014" not in md
    o["proposal"] = "short"
    assert "`m4f_short`" in F.markdown(o) and "not started" in F.markdown(o)


def test_a_stopped_run_says_so_and_judges_nothing():
    o = {"generated": "2026-12-01", "panel": {}, "stopped": "a check failed",
         "check": {"band": {"days": 910, "max_diff": 1e-3, "ok": False}}}
    md = F.markdown(o)
    assert "DIFFERS" in md and "No trial was registered" in md
