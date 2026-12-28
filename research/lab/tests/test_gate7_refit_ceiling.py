"""Gate 7's ceiling (results/gate7_refit_ceiling_prereg.md) on made-up series: what a variant changes (missing training
rows, older signals, an archived fit's scores), the pair correlations and the registered reading, the shared names, the
closed gap, the planted fault, the judgement, and the second program's own book."""

from __future__ import annotations

import csv
import itertools
import json
import types

import numpy as np
import pytest

from lab import report
from lab.paper import gate7_refit_ceiling as gc
from lab.paper import gate7_refit_ceiling_check as second
from lab.paper import review_perps as rp


def test_older_rows_are_the_rows_of_the_days_before():
    M = np.arange(12.0).reshape(4, 3)
    assert gc.older_rows(M, 0) is M
    x = gc.older_rows(M, 3)
    assert np.isnan(x[:3]).all() and (x[3] == M[0]).all() and M[0, 0] == 0.0


def test_the_variants_are_the_registered_ones():
    assert (gc.SEED, gc.COPIES, gc.LINE, gc.OLDER, gc.FAULT) == (20261228, 10, 0.70, 1, 3)
    assert len(gc.VARIANTS) == 26 and gc.VARIANTS["plain"] == gc.VARIANTS["fresh0"] == (0, 0, False)
    assert gc.VARIANTS["fault"] == (0, 3, False) and gc.VARIANTS["stored_older"] == (0, 1, True)


def test_a_copy_misses_its_rows_and_every_other_label_and_rank_stays(monkeypatch):
    import polars as pl

    from lab.experiments import m4_bagged as mb
    from lab.experiments import xs_daily as xs
    y = np.where(np.arange(5000) % 5 == 0, np.nan, np.linspace(-0.5, 0.5, 5000))
    monkeypatch.setattr(xs, "ranked", lambda P: P)
    monkeypatch.setattr(gc, "QUARTER", lambda P, first, log: xs.ranked(P)["y7n"].to_numpy())
    seed, P = mb.SEED, pl.DataFrame({"y7n": y})
    got = {}
    for p in (0, 1, 2):
        note: dict = {}
        got[p] = gc.dropped_scores(P, 0, print, p, note)
        assert note["labelled"] == 4000 and note["dropped"] == (4 if p else 0)
    gone = {p: set(np.flatnonzero(np.isfinite(y) & ~np.isfinite(x.astype(float)))) for p, x in got.items()}
    assert gone[0] == set() and len(gone[1]) == len(gone[2]) == 4 and gone[1] != gone[2]
    keep = np.isfinite(got[1].astype(float))
    assert (got[1][keep] == y[keep]).all()
    assert gone[1] == set(np.random.default_rng([gc.SEED, 1001]).choice(np.flatnonzero(np.isfinite(y)), 4, replace=False))
    assert mb.SEED == seed                                           # the other study's seed is put back


def _matrices():
    from test_gate7_gap import hl_matrices
    X = hl_matrices(T=8)
    X["F_hl"] = np.zeros_like(X["R"])
    X["score"] = np.random.default_rng(2).normal(size=X["score"].shape)
    X["score"][3] = np.nan                                           # row 3 has no perp rows
    X["R"][:] = np.random.default_rng(1).normal(0, 0.02, X["R"].shape)
    return X


def _kept(h, X, t0=2, t1=6):
    listed = np.ones_like(X["score"], dtype=bool)
    h.m4("m4_perps", X, t0, t1, listed)
    h.m4_leg(X, t0, t1, listed)
    return h.kept["m4"]["m4_perps"]["W"], h.kept["m4_leg"][rp.dnum("2026-12-01") + t0 + 1]["W"]


def test_a_variant_without_a_change_is_book_hour_and_an_older_one_decides_on_the_day_before():
    X, quiet = _matrices(), lambda s: None
    a, b = _kept(rp.BookHour(quiet), X), _kept(gc.Variant(quiet), X)
    assert a == b
    late = _kept(gc.Variant(quiet, older=1), X)
    d0 = rp.dnum("2026-12-01")
    # the first day buys the best and worst ten of the day before
    long = {c for c, w in late[0][d0 + 3].items() if w > 0}
    assert long == {X["syms"][j][:-4] for j in np.argsort(-X["score"][1])[:10]} and long != {
        c for c, w in a[0][d0 + 3].items() if w > 0}
    # a decision row whose source has no perp rows keeps the book (row 4 reads row 3): the same coins as the day before
    assert set(late[0][d0 + 5]) == set(late[0][d0 + 4]) and set(late[1][d0 + 5]) == set(late[1][d0 + 4])


def test_an_archived_fit_scores_only_the_runs_that_used_it():
    X, quiet = _matrices(), lambda s: None
    run = rp.dstr(rp.dnum("2026-12-01") + 6)                         # decides on row 5
    own = {run: {s: float(j) for j, s in enumerate(X["syms"])}, "2027-05-01": {"C0USDT": 1.0}, "2026-12-06": {}}
    h = gc.Variant(quiet, stored={"m4_perps": own})
    S = h.view("m4_perps", X)["score"]
    assert (S[5] == np.arange(24)).all()
    rest = [0, 1, 2, 4, 6, 7]                                        # a run without scores (row 4) keeps its own
    assert (S[rest] == X["score"][rest]).all() and X["score"][5, 1] != 1.0
    assert (h.view("m4_hl_small", X)["score"][5] == X["score"][5]).all()


def test_the_low_vol_targets_of_a_late_variant_are_the_older_ones(monkeypatch):
    days = (rp.dnum("2026-12-01") + np.arange(6)) * rp.DAY_US
    W0, ok = np.arange(12.0).reshape(6, 2), np.ones((6, 2), dtype=bool)
    ok[3] = False                                                    # no perp rows: its target is empty, not "sell"

    def targets(P, first, last, log=print):
        t0 = int(np.searchsorted(days, rp.dnum(first) * rp.DAY_US))
        return types.SimpleNamespace(days=days, perp_ok=ok), np.where(np.arange(6)[:, None] < t0, np.nan, W0), t0
    seen = {}
    monkeypatch.setattr(rp, "lowvol_weights", targets)
    monkeypatch.setattr(rp.BookHour, "neutral", lambda self, first, last: seen.update(
        zip(("P", "W", "t0"), rp.lowvol_weights(None, first, last))))
    gc.Variant(lambda s: None, older=1).neutral("2026-12-03", int(days[-1]))
    assert seen["t0"] == 2 and np.isnan(seen["W"][[0, 1, 4]]).all() and (seen["W"][[2, 3, 5]] == W0[[1, 2, 4]]).all()
    gc.Variant(lambda s: None).neutral("2026-12-03", int(days[-1]))
    assert seen["t0"] == 2 and (seen["W"][2:] == W0[2:]).all()       # without a delay nothing is touched
    assert rp.lowvol_weights is targets


def test_pair_correlations_and_their_percentiles():
    M = np.random.default_rng(3).normal(size=(4, 60))
    want = [np.corrcoef(M[i], M[j])[0, 1] for i, j in itertools.combinations(range(4), 2)]
    assert gc.pairs_within(M) == pytest.approx(want)
    across = gc.pairs_across(M, 2 * M + 1)
    assert len(across) == 12 and sorted(across) == pytest.approx(sorted(want * 2))           # never i with itself
    s = gc.spread(want)
    assert s["n"] == 6 and s["p5"] == pytest.approx(np.percentile(want, 5)) and s["min"] == min(want)
    assert second.percentile(want, 0.05) == pytest.approx(s["p5"]) and second.pearson(*map(list, M[:2])) == pytest.approx(want[0])


def test_the_registered_reading_does_not_round():
    assert gc.reading(0.70, 0.9) == "reachable" and gc.reading(0.6999, 0.9) == "weak evidence"
    assert gc.reading(0.5, 0.70) == "weak evidence" and gc.reading(0.5, 0.6999) == "cannot be met"
    assert set(gc.WORDS) == {"reachable", "weak evidence", "cannot be met"}


def test_shared_names_need_the_same_side():
    a, b = {"d": {"A": 1, "B": -1, "C": 1}}, {"d": {"A": 1, "B": 1, "D": -1}}
    n = gc.shared_names([a, b], ["d"])
    assert (n["median"], n["held"]) == (1, 3)
    assert gc.sides({rp.dnum("2026-12-01"): {"A": 0.1, "B": -0.2, "C": 0.0}}) == {"2026-12-01": {"A": 1, "B": -1}}


def test_the_closed_gap_is_counted_on_sizes_not_on_the_sum():
    c = gc.closing([0.01, -0.01], [0.03, -0.03], [0.02, -0.02])
    assert c["rows"] == 2 and c["abs_own"] == pytest.approx(4) and c["closes"] == pytest.approx(0.5)
    assert c["signed_own"] == pytest.approx(0) and gc.closing([0.0], [0.0], [0.1])["closes"] is None


def test_a_fault_is_caught_by_the_median_against_the_copies():
    rng = np.random.default_rng(7)
    base = rng.normal(size=200)
    copies = np.array([base + rng.normal(0, 0.3, 200) for _ in range(10)])
    bad = gc.fault_check(rng.normal(size=200), copies, base, 0.5)
    fine = gc.fault_check(base + rng.normal(0, 0.3, 200), copies, base, 0.5)
    assert bad["caught"] and bad["caught_at_gate"] and not fine["caught"] and fine["same_fit"] > 0.9
    assert bad["copies_catching"] == [10, 10] and fine["copies_catching"] == [0, 0]


# ---------------------------------------------------------------- the judgement on a made-up world

DATES = [rp.dstr(rp.dnum("2026-12-01") + i) for i in range(28)]


def _world(tmp_path, broken: float = 0.0):
    rng = np.random.default_rng(11)
    market = rng.normal(0, 0.02, 27)
    root = tmp_path / "root"
    for b in gc.ALL:
        p = root / "paper" / b / "journal.csv"
        p.parent.mkdir(parents=True)
        with p.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["date", "equity", "model_trained"])
            w.writerows(zip(DATES, 10_000 * np.r_[1, np.cumprod(1 + market)], ["2026-12-20"] * 28))
    V = {}
    for n, (copy, older, stored) in gc.VARIANTS.items():
        noise = np.random.default_rng([copy, older]).normal(0, 0.004, 27)
        r = {b: market + (0 if stored else noise) for b in gc.ALL}
        if n == "fault":
            r = {b: np.random.default_rng(99).normal(0, 0.02, 27) for b in gc.ALL}
        if n == "fresh0":
            r = {b: x + broken for b, x in r.items()}
        rows = {b: [{"prev": p, "date": d, "ret": float(x)} for p, d, x in zip(DATES, DATES[1:], v)] for b, v in r.items()}
        left = {b: [] for b in gc.ALL}
        if n == "older3":                                            # one replay cannot price one row
            left["m4_perps"] = [{"date": rows["m4_perps"].pop(4)["date"], "why": "no bars yet for most of its weight"}]
        V[n] = {"name": n, "copy": copy, "older": older, "stored": stored, "panel_last": "2026-12-27", "seconds": 1,
                "last_decision": "2026-12-26", "holes": [], "rows": rows, "left_out": left,
                "fit": {} if n == "plain" else {"labelled": 4000, "dropped": 4 if copy else 0, "fit_seconds": 9.0},
                "sides": {b: {d: {"A": 1, "B": -1} for d in DATES[1:]} for b in gc.ALL}}
    return V, root


def test_the_judgement_reads_every_book_on_the_same_rows(tmp_path):
    V, root = _world(tmp_path)
    runs = {"m4_perps": dict.fromkeys(DATES[22:], "2026-12-20"), "m4_hl_small": {}}
    o = gc.judge(V, root, runs)
    m = o["m4_perps"]
    assert m["rows"] == 26 and m["left_out"] == [DATES[5]] and o["m4_hl_small"]["rows"] == 27
    assert m["refit"]["n"] == len(m["pairs"]) == 45 and m["both"]["n"] == 90 and m["reading"] == "reachable"
    assert m["both_below_paper"] > 0.9                               # the paper is the market itself, few pairs are nearer
    assert m["copy0_equals_plain"] == 0 and m["fault"]["caught"] and m["names"]["median"] == 2
    assert m["stored"]["fit"]["rows"] == 5 and m["stored"]["fit"]["closes"] == pytest.approx(1)
    assert "stored" in o["perps_neutral"] and "stored" not in o["m4_hl_small"]                # it trades m4_perps' fit
    assert "reading" not in o["funding_carry"] and "refit" not in o["funding_carry"] and o["funding_carry"]["older"] > 0.9


def test_the_run_writes_below_the_marker_and_stops_when_copy_0_is_not_the_replay(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(report, "REPORTS", tmp_path)
    monkeypatch.setattr(gc, "NAME", "x")
    V, _ = _world(tmp_path / "x")
    (tmp_path / "x" / "root" / "models" / "m4").mkdir(parents=True)
    (tmp_path / "x" / "root" / "models" / "m4" / "m4_perps_reg7n_2026-12-20.json.gz").write_bytes(b"")
    (tmp_path / "x" / "check.json").write_text("{}")
    for n, v in V.items():
        (tmp_path / "x" / f"{n}.json").write_text(json.dumps(v))
    (results / "x.md").write_text("by hand\n\n" + gc.MARKER + "\n\nSTALE")
    assert gc.run_judge(lambda s: None, results) == 0
    text = (results / "x.md").read_text(encoding="utf-8")
    assert text.startswith("by hand") and "STALE" not in text and "0.70 is reachable" in text and "| funding_carry | 27 |" in text
    assert json.loads((results / "x.json").read_text())["books"]["m4_perps"]["stored"]["fit"]["rows"] == 26
    V, _ = _world(tmp_path / "y", broken=1e-9)
    (tmp_path / "x" / "fresh0.json").write_text(json.dumps(V["fresh0"]))
    with pytest.raises(RuntimeError, match="not the unchanged replay"):
        gc.run_judge(lambda s: None, results)


def test_what_no_variant_changes_is_read_once(monkeypatch):
    import polars as pl

    from lab.experiments import m4_step2 as s2
    calls = []
    monkeypatch.setattr(s2, "carry_matrices", lambda P: calls.append(1) or {"n": P.height})
    P = pl.DataFrame({"day": [1, 2, 3, 4, 5]})
    monkeypatch.setattr(gc, "variant", lambda n, log: int(s2.carry_matrices(P)["n"] != 5))
    before = s2.carry_matrices
    assert gc.batch(["fresh1", "older1"], print) == 0 and calls == [1] and s2.carry_matrices is before
    assert gc.batch(["plain"], print) == 0 and gc.batch(["plain"], print) == 0 and calls == [1] * 3


# ---------------------------------------------------------------- the second program's own pieces

def test_the_second_programs_buffer_gives_the_replays_targets():
    from lab.experiments import m4h
    rng = np.random.default_rng(6)
    w = np.zeros(40)
    for _ in range(30):
        score, idx = rng.normal(size=40), np.arange(int(rng.integers(18, 41)))
        want = m4h.targets(w, score, idx, 10, 1)
        got = second.step({f"C{j}": x for j, x in enumerate(w) if x}, [f"C{j}" for j in idx[np.argsort(-score[idx])]])
        assert {f"C{j}": x for j, x in enumerate(want) if x} == pytest.approx(got)
        w = want * (1 + rng.normal(0, 0.05, 40))


def test_the_second_programs_book_prices_from_run_to_run():
    scores = {d: {f"C{j}": float(j) for j in range(24)} for d in (10, 12)}
    row = {f"C{j}": {"perp": f"C{j}", "liq": 1.0 + j, "r": 0.5, "fund": 0.001 if j == 23 else 0.0} for j in range(24)}
    panel = {10: row, 11: {c: {**x, "liq": None} for c, x in row.items()}, 12: row}
    runs = {d: d * second.DAY for d in (11, 12, 13, 14)}

    class Up:
        def at(self, coin, t):
            return None if coin == "C0" else 1.0 + 0.01 * (t // second.DAY) * (coin == "C23")
    out = second.book(scores, panel, 10, 12, runs, Up(), {f"C{j}": 0 for j in range(24)})
    first = 0.05 * (1.12 / 1.11 - 1 - 0.001) - 0.05 * 0.5 - 20 * 0.05 * second.COST       # C0 has no bar: the panel's day
    assert out[11] == pytest.approx(first) and set(out) == {11, 12, 13}


def test_the_study_is_declared_without_a_trial():
    from lab.ops import trial_audit
    rows = [d for d in trial_audit.DECLARED if d[0] == gc.NAME]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
