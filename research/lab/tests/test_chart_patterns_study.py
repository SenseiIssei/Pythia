"""The CP1 chart pattern study's machinery on synthetic bars (lab.experiments.chart_patterns). No lab data.

Run from research/lab:  python -m pytest tests/test_chart_patterns_study.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import polars as pl
import pytest

from lab import chartpatterns as cp
from lab.experiments import chart_patterns as S

DAY = S.DAY_US
T0 = 1_609_459_200_000_000            # 2021-01-01


def grid(o, h, l, c, cost=0.001, split=None, fund=None, elig=None):
    T, N = c.shape
    ts = T0 + DAY * np.arange(T, dtype=np.int64)
    return S.Grid("CD", ts, [f"X{j}" for j in range(N)], o, h, l, c, np.isfinite(c) if elig is None else elig, None,
                  np.ones((T, N)), np.full(N, cost), 0.0, np.zeros((T + 1, N)) if fund is None else fund, T0,
                  T0 + DAY * (split if split is not None else T // 2)).finish()


def flat(T, N, p=100.0):
    x = np.full((T, N), p)
    return x.copy(), x + 1, x - 1, x.copy()


def one(G, e, d, target, stop, life, j=0):
    a = lambda v, t=float: np.array([v], dtype=t)                             # noqa: E731
    r = S.trade(G, a(e, np.int64), a(j, np.int64), a(d, np.int64), G.o[[e], [j]], a(target), a(stop), a(life, np.int64))
    return bool(r["ok"][0]), float(r["exit"][0]), int(r["bar"][0]), bool(r["hit"][0])


def test_exits():
    o, h, l, c = flat(30, 1)
    h[5] = 111
    G = grid(o, h, l, c)
    assert one(G, 2, 1, 110, 95, 10) == (True, 110, 5, True)
    assert one(G, 2, 1, 120, 95, 10) == (True, 100, 11, False), "out at the close after ten bars, the entry bar counts"
    assert one(G, 2, -1, 90, 110, 10) == (True, 110, 5, False), "short: the high is the invalidation"
    l[5] = 90
    assert one(grid(o, h, l, c), 2, 1, 110, 95, 10) == (True, 95, 5, False), "both on one bar counts as the invalidation"
    o[5], h[5], l[5], c[5] = 80, 82, 78, 80
    assert one(grid(o, h, l, c), 2, 1, 110, 95, 10) == (True, 80, 5, False), "a gap fills at the open"
    assert one(grid(o, h, l, c), 25, 1, 110, 95, 10)[0] is False, "the outcome lies beyond the data"


def test_a_series_that_ends_exits_at_its_last_close():
    o, h, l, c = flat(30, 2)
    for x in (o, h, l, c):
        x[12:, 0] = np.nan
    c[11, 0] = 99.5
    G = grid(o, h, l, c)
    assert one(G, 8, 1, 110, 95, 10) == (True, 99.5, 11, False)
    assert one(G, 12, 1, 110, 95, 10)[0] is False


def test_controls_are_others_on_the_same_bar_without_repeats():
    usable = np.ones((4, 15), bool)
    usable[2, 6:] = False
    t, j = np.array([1, 1, 2, 3]), np.array([0, 7, 3, 14])
    q = S.controls(np.random.default_rng(0), t, j, usable)
    for i in range(4):
        got = q[i][q[i] >= 0]
        assert len(set(got)) == len(got) and j[i] not in got and usable[t[i], got].all()
    assert [(q[i] >= 0).sum() for i in range(4)] == [10, 10, 5, 10]


def test_cluster_t_matches_the_plain_t_with_one_trade_a_cluster():
    x = np.random.default_rng(1).normal(0.1, 1, 400)
    m, t, n = S.cluster_t(x, np.arange(400))
    assert n == 400 and m == pytest.approx(x.mean())
    assert t == pytest.approx(x.mean() / x.std(ddof=1) * math.sqrt(400), rel=1e-6)
    _, t2, _ = S.cluster_t(np.repeat(x, 5), np.repeat(np.arange(400), 5))
    assert t2 == pytest.approx(t, rel=1e-6), "copies inside a cluster add no evidence"


def test_holm():
    assert S.holm([0.001, 0.04, 0.02]) == [True, True, True]
    assert S.holm([0.03, 0.04, 0.02]) == [False, False, False]
    assert S.holm([]) == []


def walk(T, N, seed):
    r = np.random.default_rng(seed).normal(0, 0.006, (T * 12, N))
    x = 100 * np.exp(np.cumsum(r, 0)).reshape(T, 12, N)
    return x[:, 0], x.max(1), x.min(1), x[:, -1]


def test_outcomes_by_hand_and_the_event_table():
    G = grid(*walk(700, 12, 3))
    ev = S.find(G, workers=1)
    assert ev.height > 300
    f = S.outcomes(G, ev, twin=False)
    assert f["ts"].min() >= T0 and set(f["oos"].unique()) == {True, False}
    assert f.filter(~pl.col("oos"))["end"].max() < G.split
    r = f.row(50, named=True)
    n, d = cp.SIGNALS[r["sig"]]
    trig = [x for x in cp.triggers(*(m[:, r["j"]] for m in (G.o, G.h, G.l, G.c))) if x[:3] == (n, d, r["t"])]
    assert len(trig) == 1 and r["e"] == r["t"] + 1 and r["entry"] == G.o[r["e"], r["j"]]
    assert r["risk"] == pytest.approx(d * (r["entry"] - trig[0][4]) / r["entry"])
    assert r["gross"] == pytest.approx(d * (r["exit"] - r["entry"]) / r["entry"]) and r["fee"] == pytest.approx(0.002)
    assert (f["bar"] - f["e"]).max() < 60
    late = S.outcomes(G, ev, twin=False, late=1)
    assert (late["e"] - late["t"]).unique().to_list() == [2]


def test_funding_is_paid_by_longs_for_the_time_held():
    o, h, l, c = flat(30, 1)
    fund = np.arange(31, dtype=float)[:, None] * 0.001
    G = grid(o, h, l, c, fund=fund)
    e, b, j = np.array([2, 2]), np.array([11, 11]), np.array([0, 0])
    fee, f = S.costs(G, e, b, j, np.array([1, -1]))
    assert f == pytest.approx([0.010, -0.010]) and fee == pytest.approx([0.002, 0.002])


def test_the_book_holds_twenty_slots_and_adds_up():
    G = grid(*walk(400, 30, 5), split=399)
    f = S.outcomes(G, S.find(G, workers=1), twin=False)
    g = f.sort("e").head(5)
    x = S.book(g, G, G.start, G.split)
    net = (g["gross"] - g["fee"] - g["fund"]).to_numpy()
    assert x.sum() == pytest.approx(net.sum() / S.SLOTS)
    same = pl.concat([f.head(1)] * 50)
    assert S.book(same, G, G.start, G.split).sum() == pytest.approx(
        float((same["gross"] - same["fee"] - same["fund"])[0]), rel=1e-9), "twenty copies fill the book"


def test_random_walks_show_no_edge_and_a_planted_one_is_found():
    """On independent random walks the difference to random entries is noise; a drift after the signals is found."""
    ts = []
    for seed in range(4):
        G = grid(*walk(900, 12, 10 + seed))
        c = S.cell(S.outcomes(G, S.find(G, workers=1), twin=False), "CD")
        ts += [c["dhit_t"], c["dR_t"], c["p_hit_t"], c["p_R_t"]]
        assert c["random"] == pytest.approx(c["hit"], abs=0.06)
    assert np.abs(ts).max() < 3.5
    assert S.cell(S.outcomes(G, S.find(G, workers=1), twin=False).with_columns(hit=pl.lit(True)), "CD")["dhit_t"] > 10


def test_every_set_runs_through_to_the_report(tmp_path, monkeypatch):
    """The whole path on random walks: tables, candidates, gates, app numbers, trials; and nothing holds."""
    def fake(which):
        o, h, l, c = walk(420, 14, S.SETS.index(which))
        G = grid(o, h, l, c, split=210)
        G.which = which
        if which in S.CRYPTO:
            G.elig, G.twin = G.elig.copy(), G.elig.copy()
            G.elig[:, 7:], G.twin[:, :7] = False, False
        else:
            G.fund = None
        return G

    seen = {}
    monkeypatch.setattr(S, "load", fake)
    monkeypatch.setattr(S, "OUT", tmp_path / "cp1")
    monkeypatch.setattr(S, "RESULTS", tmp_path)
    monkeypatch.setattr(S, "MIN_IS", 5)
    monkeypatch.setattr(S, "MIN_OOS", 5)
    monkeypatch.setattr(S, "SCREEN_T", -9.0)
    monkeypatch.setattr(S, "ALPHA", 0.05)
    monkeypatch.setattr(S, "holm", lambda p: [True] * len(p))             # force the gates to be computed
    monkeypatch.setattr(S, "trial_pool", lambda extra: seen.update(n=len(extra)) or {"n_trials": len(extra), "sr0_annual": 1.0})
    monkeypatch.setattr(S, "dsr", lambda x, pool: 0.1)
    for w in S.SETS:
        S.run_set(w, 1)
    (tmp_path / "chart_patterns.md").write_text(f"# CP1\n\nmy reading\n\n{S.MARKER}\nold", encoding="utf-8")
    S.report()
    md = (tmp_path / "chart_patterns.md").read_text(encoding="utf-8")
    assert "my reading" in md and "\nold" not in md and "| tradeable |" in md
    rows = json.loads((tmp_path / "cp1" / "chart_pattern_stats.json").read_text())
    assert rows and all(set(r) == {"market", "tf", "name", "dir", "n", "hit", "random", "net_bps"} for r in rows)
    ids = [json.loads(x)["id"] for x in (tmp_path / "cp1" / "trials.jsonl").read_text().splitlines()]
    assert len(ids) == len(set(ids)) == seen["n"] and all(i.startswith("hand:cp1:") for i in ids)
