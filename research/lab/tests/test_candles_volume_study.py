"""The CV1 study's own parts on synthetic bars (lab.experiments.candles_volume): the inside bar break, the candles'
target and invalidation, the volume mark, the effect within a signal, no leak, and the whole path to the report.

Run from research/lab:  python -m pytest tests/test_candles_volume_study.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab import leak
from lab.experiments import candles_volume as V
from lab.experiments import chart_patterns as S

DAY = S.DAY_US
T0 = 1_609_459_200_000_000


def bars(rows):
    return tuple(np.array(x, float)[:, None] for x in zip(*rows))


QUIET = [(100, 101 + i / 100, 99, 100) for i in range(25)]          # each high a little higher: none lies inside another


def fired(rows, key):
    x = V.candles(*bars(rows))
    return [(int(t), float(x[f"{key}:target"][t, 0]), float(x[f"{key}:invalid"][t, 0])) for t in np.flatnonzero(x[key][:, 0])]


def test_inside_break_by_hand():
    mother, inside = (98, 104, 97, 103), (102, 103, 100, 101)
    n = len(QUIET)
    up = QUIET + [mother, inside, (101, 106, 101, 105)]
    assert fired(up, "inside_break:1") == [(n + 2, 105 + 2 * 8, 97)] and fired(up, "inside_break:-1") == []
    down = QUIET + [mother, inside, (101, 102, 95, 96)]
    assert fired(down, "inside_break:-1") == [(n + 2, 96 - 2 * 8, 104)] and fired(down, "inside_break:1") == []
    wait = [(101, 103.2 + i / 5, 100, 101) for i in range(3)]          # inside the mother bar, not inside each other
    assert [x[0] for x in fired(QUIET + [mother, inside] + wait[:2] + [(101, 106, 101, 105)], "inside_break:1")] == [n + 4]
    assert fired(QUIET + [mother, inside] + wait + [(101, 106, 101, 105)], "inside_break:1") == [], "three bars, no more"
    assert fired(QUIET + [mother, (102, 105, 100, 101), (101, 107, 101, 106)], "inside_break:1") == [], "not inside"
    assert fired(QUIET + [(100, 100.5, 99.5, 100), (100, 100.2, 99.8, 100), (100, 102, 100, 101)], "inside_break:1") == [], "mother too small"
    again = QUIET + [mother, inside, (101, 106, 101, 105), (105, 109, 104, 108)]
    assert [x[0] for x in fired(again, "inside_break:1")] == [n + 2], "the first close only"


def test_the_later_mother_bar_counts():
    rows = QUIET + [(98, 106, 94, 103), (102, 105, 99, 101), (101, 104, 100, 102), (102, 108, 102, 107)]
    assert fired(rows, "inside_break:1")[0][2] == 99


def test_a_hammer_carries_its_low_as_invalidation():
    rows = QUIET + [(100 - i, 100.5 - i, 98.5 - i, 99 - i) for i in range(6)] + [(93.5, 94.1, 90, 94)]
    got = fired(rows, "pin_bar:1")
    assert got == [(len(rows) - 1, 94 + 2 * 4, 90)]


def panel(T, N, seed):
    r = np.random.default_rng(seed).normal(0, 0.006, (T * 12, N))
    x = 100 * np.exp(np.cumsum(r, 0)).reshape(T, 12, N)
    o = np.concatenate([x[:1, 0], x[:-1, -1]])
    return o, np.maximum(x.max(1), o), np.minimum(x.min(1), o), x[:, -1]


def test_no_leak():
    o, h, l, c = panel(260, 4, 1)
    v = np.random.default_rng(2).lognormal(0, 0.6, c.shape)
    f = lambda x: V.candles(x["o"], x["h"], x["l"], x["c"]) | {"hv": V.high_volume(x["v"])}       # noqa: E731
    out = f({"o": o, "h": h, "l": l, "c": c, "v": v})
    assert all(out[f"{k}:{d}"].sum() > 0 for k in ("pin_bar", "engulfing", "inside_break") for d in (1, -1))
    r = leak.check(f, {"o": o, "h": h, "l": l, "c": c, "v": v}, n_cuts=3, name="cv1")
    assert r["ok"], r["leaks"][:3]


def test_high_volume_needs_twenty_bars_before_and_leaves_its_own_out():
    v = np.full((30, 1), 10.0)
    v[25] = 15
    v[26] = 15.3                                   # the mean before it is 10.25: 1.5 times that is 15.375
    x = V.high_volume(v)[:, 0]
    assert np.isnan(x[:20]).all() and x[20] == 0 and x[25] == 1 and x[26] == 0
    v[27] = np.nan
    x = V.high_volume(v)[:, 0]
    assert np.isnan(x[27:]).all()


def test_the_effect_is_measured_within_a_signal():
    r = np.random.default_rng(0)
    n = 6000
    sig = r.integers(0, 3, n)
    x = (r.random(n) < np.array([0.1, 0.5, 0.9])[sig]).astype(float)       # signal 2 is mostly high volume
    base = np.array([0.0, 1.0, 2.0])[sig] + r.normal(0, 1, n)               # and better anyway
    g = r.integers(0, 100, n)
    b, t, m = V.within_t(base, x, sig, g)
    assert abs(t) < 3 and abs(b) < 0.12 and m == 100
    b, t, _ = V.within_t(base + 0.3 * x, x, sig, g)
    assert b == pytest.approx(0.3, abs=0.12) and t > 5


def test_the_registered_count():
    assert len(V.TRIALS) == 11 and len(V.BREAKS) == 29


def test_every_set_runs_through_to_the_report(tmp_path, monkeypatch):
    def fake(which):
        o, h, l, c = panel(420, 14, V.SETS.index(which))
        T, N = c.shape
        elig = np.ones((T, N), bool)
        twin = None
        if which in S.CRYPTO:
            elig[:, 7:] = False
            twin = ~elig
        v = np.random.default_rng(5).lognormal(0, 0.7, c.shape)
        return S.Grid(which, T0 + DAY * np.arange(T, dtype=np.int64), [f"X{j}" for j in range(N)], o, h, l, c, elig, twin, np.ones((T, N)),
                      np.full(N, 0.001), 0.0, np.zeros((T + 1, N)) if which in S.CRYPTO else None, T0, T0 + DAY * 210, v=v).finish()

    monkeypatch.setattr(V, "load", fake)
    monkeypatch.setattr(V, "OUT", tmp_path / "cv1")
    monkeypatch.setattr(S, "RESULTS", tmp_path)
    monkeypatch.setattr(S, "MIN_IS", 5)
    monkeypatch.setattr(S, "MIN_OOS", 3)
    monkeypatch.setattr(S, "SCREEN_T", -9.0)
    monkeypatch.setattr(S, "holm", lambda p: [True] * len(p))              # force the gates to be computed
    monkeypatch.setattr(V, "trial_pool", lambda extra: {"n_trials": len(extra), "sr0_annual": 1.0})
    monkeypatch.setattr(V, "dsr", lambda x, pool: 0.1)
    for w in V.SETS:
        V.run_set(w, 1)
    V.report()
    md = (tmp_path / "candles_volume.md").read_text(encoding="utf-8")
    assert "## B. High volume" in md and "| tradeable |" in md
    ids = [json.loads(x)["id"] for x in (tmp_path / "cv1" / "trials.jsonl").read_text().splitlines()]
    assert len(ids) == len(set(ids)) and 11 < len(ids) <= 43
    assert {f"hand:cv1:{w}:{k}" for w, k in V.TRIALS} <= set(ids)
    f = pl.read_parquet(tmp_path / "cv1" / "SP.parquet")
    assert set(f["part"].unique()) == {"B"} and set(f["sig"].unique()) <= set(V.BREAKS)
