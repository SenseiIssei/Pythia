"""M4 as an average of refits (results/m4_bagged_prereg.md): the seeded draws, the missing rows, the bag's rank mean,
the time rule, the name overlap, the four conditions and the verdict. Synthetic data only.

Run from research/lab:  python -m pytest tests/test_m4_bagged.py
"""

from __future__ import annotations

import numpy as np
import polars as pl
import pytest

from lab.cv import Fold
from lab.experiments import director_common as dc
from lab.experiments import m4_bagged as B
from lab.experiments import m4h
from lab.ops import trial_audit

DAY = m4h.DAY_US


def data(T: int = 200, N: int = 30) -> dict:
    days = np.repeat(np.arange(T) * DAY, N)
    rng = np.random.default_rng(0)
    y = rng.normal(size=T * N)
    y[-5 * N:] = np.nan                                   # the last days have no label yet
    f = [Fold(str(s), days < (s - 8) * DAY, (days >= s * DAY) & (days < (s + 50) * DAY)) for s in (100, 150)]
    key = pl.DataFrame({"day": days, "symbol": [f"C{i:02d}" for i in range(N)] * T})
    return {"key": key, "days": days, "X": rng.normal(size=(T * N, 2)).astype(np.float32), "y": y, "folds": f}


class Recorder:
    """A model that keeps what it was trained on and predicts the first feature."""
    seen: list = []

    def fit(self, X, y):
        Recorder.seen.append((len(X), y))
        return self

    def predict(self, X):
        return X[:, 0].astype(float)


def test_a_panel_misses_a_seeded_thousandth_of_the_labelled_rows():
    y = data()["y"]
    a, b = B.drop_rows(y, 1), B.drop_rows(y, 2)
    assert B.drop_rows(y, 0).sum() == 0
    assert a.sum() == b.sum() == round(0.001 * np.isfinite(y).sum()) and not np.array_equal(a, b)
    assert np.isfinite(y[a]).all() and np.array_equal(a, B.drop_rows(y, 1))


def test_a_fit_draws_whole_days_and_the_same_ones_on_every_panel():
    D = data()
    none, drop = np.zeros(len(D["y"]), dtype=bool), B.drop_rows(D["y"], 1)
    full = B.train_rows(D, 1, none, None)
    assert np.array_equal(full, D["folds"][1].train & np.isfinite(D["y"]))
    a, p = B.train_rows(D, 1, none, 0), B.train_rows(D, 1, drop, 0)
    n = len(np.unique(D["days"][full]))
    assert len(np.unique(D["days"][a])) == round(0.8 * n) and a.sum() == round(0.8 * n) * 30
    assert np.array_equal(p, a & ~drop) and not np.array_equal(a, B.train_rows(D, 1, none, 1))


def test_the_scores_are_out_of_sample_and_only_the_training_rows_differ():
    D, Recorder.seen = data(), []
    drop = np.zeros(len(D["y"]), dtype=bool)
    drop[:30] = True
    s = B.fit_scores(D, drop, None, Recorder)
    test = D["folds"][0].test | D["folds"][1].test
    assert np.array_equal(np.isfinite(s), test) and [n for n, _ in Recorder.seen] == [(92 - 1) * 30, (142 - 1) * 30]
    assert all(np.isfinite(y).all() for _, y in Recorder.seen)


def test_the_single_fit_is_t6bs_reg7n(monkeypatch):
    lgb = pytest.importorskip("lightgbm")
    D = data()
    from lab.experiments import xs_daily as xs
    monkeypatch.setitem(xs.REG_PARAMS, "n_estimators", 5)
    monkeypatch.setitem(xs.REG_PARAMS, "min_child_samples", 20)
    s = B.fit_scores(D, np.zeros(len(D["y"]), dtype=bool))
    f = D["folds"][0]
    want = lgb.LGBMRegressor(**xs.REG_PARAMS).fit(D["X"][f.train], D["y"][f.train]).predict(D["X"][f.test])
    assert s[f.test] == pytest.approx(want, abs=1e-12)


def test_the_bag_averages_day_ranks_not_scores():
    d = np.array([0, 0, 0, 1, 1])
    r = B.day_ranks(d, np.array([5.0, 1.0, 1.0, np.nan, 3.0]))
    assert r[:3] == pytest.approx([1.0, 0.25, 0.25]) and np.isnan(r[3]) and r[4] == 0
    s = B.bagged(np.zeros(3), [np.array([0.0, 1.0, 2.0]), np.array([900.0, 0.0, 100.0])])
    assert s == pytest.approx([0.5, 0.25, 0.75])           # a fit with large scores does not outvote the other


def test_the_time_rule_takes_five_fits_over_two_and_a_half_hours():
    rows = [50, 100]
    a = B.plan_of(100.0, 100, rows)
    assert a["hours"] == pytest.approx(4 * 150 * 9 / 3600) and a["fits"] == 10
    b = B.plan_of(200.0, 100, rows)
    assert b["hours"] > 2.5 and b["fits"] == 5 and b["hours_chosen"] == pytest.approx(4 * 300 * 5 / 3600)


def test_overlap_counts_a_coin_on_the_same_side_only():
    a = np.array([[1, 1, -1, 0], [1, 0, -1, 0]])
    b = np.array([[1, -1, -1, 0], [0, 1, -1, 0]])
    assert list(B.overlap(a, b)) == [2, 1]
    o = B.pair_overlap([a, a, b])
    assert o["median"] == 2 and o["mean"] == pytest.approx((3 + 2 + 2 * (2 + 1)) / 6)


def test_held_sides_are_ten_and_ten_of_the_late_score():
    T, N = 5, 30
    z = np.zeros((T, N))
    X = {"score": np.tile(-np.arange(N, dtype=float), (T, 1)), "liq": np.tile(1e9 - np.arange(N, dtype=float), (T, 1)),
         "R": z, "R2": z, "P": z + 1, "P2": z + 1, "F": z, "F2": z, "Fb": z, "F_hl": z, "slip": z, "dec": [None] * N,
         "mult": np.ones(N)}
    W = B.held_sides(X, 0, T - 1, z, np.ones((T, N), dtype=bool), True)
    assert (W[0] == 0).all()                               # the first day has no score of the day before
    assert (W[1:, :10] == 1).all() and (W[1:, -10:] == -1).all() and (W[1:, 10:20] == 0).all()


def kind(overlap: float, late: list[float], low: float = 0.05) -> dict:
    return {"overlap": {"median": overlap}, "late": late, "cagr20": [low, 0.1, 0.1, 0.1]}


def test_each_condition_can_fail_alone():
    single = kind(16, [0.5, 0.9, 1.0, 1.1])
    ok = lambda b, s=single: {k: c["ok"] for k, c in B.rule(s, b).items()}        # noqa: E731
    good = kind(18, [0.8, 0.9, 0.9, 1.0])
    assert all(ok(good).values())
    assert ok({**good, "overlap": {"median": 17.5}}) == {"overlap": False, "range": True, "mean": True, "at20": True}
    assert not ok(good, {**single, "overlap": {"median": 18}})["overlap"]        # not above the single fit
    assert not ok({**good, "late": [0.7, 0.9, 1.0, 1.01]})["range"]
    assert not ok({**good, "late": [0.7, 0.7, 0.8, 0.8]})["mean"]
    assert not ok(kind(18, good["late"], low=0.0))["at20"]


def test_no_outcome_of_this_run_is_a_pass():
    r = B.rule(kind(16, [0.5, 0.9, 1.0, 1.1]), kind(18, [0.8, 0.9, 0.9, 1.0]))
    bad = B.rule(kind(16, [0.5, 0.9, 1.0, 1.1]), kind(17, [0.8, 0.9, 0.9, 1.0]))
    assert B.verdict({"a": r, "b": r}) == "not settled" and B.verdict({"a": r, "b": bad}) == "fail"


def test_the_study_reads_nothing_of_the_lockbox_and_its_trials_are_declared():
    assert m4h.CUT == "2026-06-30" and dc.us(m4h.OOS_TO) < dc.us("2026-07-01")
    text = (dc.RESULTS / "m4_bagged_prereg.md").read_text(encoding="utf-8")
    assert all(f"`{i}`" in text for i in B.IDS.values()) and str(B.SEED) in text
    d = {(s, f): n for s, f, n, *_ in trial_audit.DECLARED}
    assert d[("m4_bagged", "hand")] == d[("m4_bagged", "small")] == 1
