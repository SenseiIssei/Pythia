"""xs_daily's features rebuilt per cut (results/xs_daily_pit_prereg.md): the rebuild from the rows up to a cut equals a
build on those rows alone, perp_daily's cut, the cell comparison and its tolerance, the point in time panel's restored
perps, the reading rule and the results file. Synthetic rows only. Run from research/lab:
python -m pytest tests/test_xs_daily_pit.py
"""

from __future__ import annotations

import numpy as np
import polars as pl
import pytest

from lab.experiments import picks, xs_daily as xs, xs_daily_pit as xp
from lab.leak import checks
from test_leak import xs_raw_fixture

DAY = xs.DAY_US


@pytest.fixture
def raw():
    """The leak test's three coins with AAA listed again after a five-day gap from day 200 (two segments)."""
    r = xs_raw_fixture()
    t0 = int(r["spot"]["open_time_us"].min())
    gap = (pl.col("symbol") == "AAAUSDT") & pl.col("open_time_us").is_between(t0 + 200 * DAY, t0 + 205 * DAY)
    r["spot"] = r["spot"].filter(~gap)
    return r


def at(root, monkeypatch):
    for m in (xs, picks, xp):
        monkeypatch.setattr(m, "ROOT", root)
    monkeypatch.setattr(xs, "CACHE", root / "cache")


def test_the_rebuild_at_a_cut_is_a_build_on_the_rows_up_to_it(raw, tmp_path, monkeypatch):
    t0 = int(raw["spot"]["open_time_us"].min())
    cuts = [t0 + 150 * DAY, t0 + 230 * DAY]
    at(tmp_path / "all", monkeypatch)
    checks.xs_write(raw, tmp_path / "all")
    R, seen = xp.rebuild(cuts, log=lambda s: None)
    assert sorted(seen) == sorted([("AAAUSDT", t0), ("AAAUSDT", t0 + 205 * DAY), ("BBBUSDT", t0), ("BTCUSDT", t0)])
    for c in cuts:
        root = tmp_path / str(c)
        # the rows known by the end of the cut day: bars closed by then, settlements by 00:00 of the next day
        cut = {"spot": raw["spot"].filter(pl.col("open_time_us") < c + DAY),
               "perp": raw["perp"].filter(pl.col("open_time_us") < c + DAY),
               "funding": raw["funding"].filter(pl.col("funding_time_us") <= c + DAY)}
        checks.xs_write(cut, root)
        at(root, monkeypatch)
        full = xp.decision_rows(xs.build_panel(refresh=True), c)
        assert R[c]["eligible"].sum() > 0
        d = xp.compare(R[c], full)
        assert d["differ"] == 0 and d["renamed"] == [], d
    # The full build (every row) names AAA's first segment AAAUSDT~0. It joined no perp to it (the look-ahead found,
    # red to 2026-12-20); since results/xs_daily_leak_fix_prereg.md the base comes from the ticker: only the name moves.
    at(tmp_path / "all", monkeypatch)
    full = xp.decision_rows(xs.build_panel(refresh=True), cuts[0])
    a = R[cuts[0]].filter(pl.col("symbol") == "AAAUSDT")
    assert a["eligible"].item() and a["perp"].item() == "AAAUSDT"
    assert full.filter(pl.col("symbol") == "AAAUSDT~0")["perp"].item() == "AAAUSDT"
    d = xp.compare(R[cuts[0]], full)
    assert d["renamed"] == ["AAAUSDT / AAAUSDT~0"] and d["differ"] == 0, d


def test_perp_daily_reads_only_the_rows_known_by_the_end_of_the_cut(tmp_path, monkeypatch):
    raw = xs_raw_fixture(days=60)
    checks.xs_write(raw, tmp_path)
    at(tmp_path, monkeypatch)
    t0 = int(raw["spot"]["open_time_us"].min())
    c = t0 + 40 * DAY
    full, cut = xs.perp_daily(), xs.perp_daily(c)
    assert int(cut["day"].max()) == c and int(full["day"].max()) == t0 + 59 * DAY
    cols = [x for x in full.columns if x not in ("fund_hold",)]          # fund_hold is the next day's: a label
    a = full.filter(pl.col("day") <= c).select(cols).sort("day", "base")
    b = cut.select(cols).sort("day", "base")
    assert a.select("day", "base", "perp").equals(b.select("day", "base", "perp"))
    for x in ("perp_qv", "perp_adv28", "fund1", "fund7"):       # sums in another order: the last bits may differ
        assert np.allclose(a[x].to_numpy(), b[x].to_numpy(), rtol=1e-12, atol=1e-15, equal_nan=True), x
    # the settlement at 00:00 of c + 1 belongs to day c (known at its end) and is read; the one 8 hours later is not
    f = raw["funding"].filter(pl.col("symbol") == "AAAUSDT")
    day_c = f.filter((pl.col("funding_time_us") > c) & (pl.col("funding_time_us") <= c + DAY))["funding_rate"].sum()
    assert cut.filter((pl.col("day") == c) & (pl.col("base") == "AAA"))["fund1"].item() == pytest.approx(day_c)


def rows(day: int, syms, **cols) -> pl.DataFrame:
    n = len(syms)
    d = {"day": [day] * n, "symbol": list(syms), "eligible": [True] * n, "perp": [s.split("~")[0] for s in syms]}
    for c in xp.CHECKED:
        if c != "perp":
            d[c] = cols.get(c, [1.0] * n)
    return pl.DataFrame(d)


def test_compare_counts_universe_and_feature_cells_within_the_tolerance():
    a = rows(0, ["AUSDT", "BUSDT", "CUSDT"], r1=[1.0, 2.0, 3.0])
    b = rows(0, ["AUSDT~0", "BUSDT", "DUSDT"], r1=[1.0 + 1e-12, 2.5, 3.0])
    d = xp.compare(a, b)
    n = len(xp.CHECKED)
    assert d["coins"] == 4 and d["cells"] == 4 + 2 * n
    assert d["only_rebuild"] == ["CUSDT"] and d["only_other"] == ["DUSDT"] and d["renamed"] == ["AUSDT / AUSDT~0"]
    assert d["features"] == {"r1": 1} and d["differ"] == 2 + 1 and d["max_rel"]["r1"] == pytest.approx(0.2)
    z = xp.compare(rows(0, ["AUSDT"], fund7=[0.0]), rows(0, ["AUSDT"], fund7=[-1.7e-18]))
    assert z["features"] == {"fund7": 1} and z["rounding"] == 1           # counted, and shown as rounding
    b2 = b.with_columns(perp=pl.when(pl.col("symbol") == "BUSDT").then(None).otherwise(pl.col("perp")))
    assert xp.compare(a, b2)["features"] == {"r1": 1, "perp": 1}
    nan = rows(0, ["AUSDT"], fund1=[float("nan")])
    assert xp.compare(nan, nan.with_columns(fund1=pl.lit(None, pl.Float64)))["differ"] == 0


def test_the_cut_day_decides_without_the_entry_price():
    p = pl.DataFrame({"day": [5, 5, 5, 4], "symbol": ["A", "B", "C", "A"], "age": [200.0, 200.0, 30.0, 199.0],
                      "adv28": [20.0, 20.0, 20.0, 20.0], "r112": [0.1, 0.2, None, 0.1], "r1": [0.01, 0.03, 0.5, 0.0],
                      "P": [None, None, None, 1.0], "eligible": [False, False, False, True], "disp1": [None] * 4})
    d = xp.decision_rows(p, 5)
    assert d["eligible"].to_list() == [True, True, False]
    assert d["disp1"][0] == pytest.approx(np.std([0.01, 0.03], ddof=1))


def test_the_point_in_time_panel_gives_an_old_segment_its_perp_until_the_next_listing():
    days = [0, DAY, 2 * DAY, 3 * DAY]
    P = pl.DataFrame({"day": days + days[2:], "symbol": ["XUSDT~0"] * 4 + ["XUSDT"] * 2, "base": ["XUSDT~0"] * 4 + ["X"] * 2,
                      "close": [1.0] * 6, "qv": [100.0] * 6, "eligible": [True] * 4 + [False] * 2,
                      **{c: [None] * 4 + [None] * 2 for c in xp.PERP_COLS}}).with_columns(
        [pl.col(c).cast(pl.String if c == "perp" else pl.Float64) for c in xp.PERP_COLS])
    starts = xp.segment_starts([("XUSDT", 0), ("XUSDT", 2 * DAY)])
    assert starts["next"].to_list() == [2 * DAY, None]
    pf = pl.DataFrame({"day": days, "base": ["X"] * 4, "perp_close": [1.0] * 4, "perp_qv": [9.0] * 4,
                       "fund_hold": [0.0] * 4, "fund1": [1e-4, 2e-4, 3e-4, 4e-4], "fund7": [0.0] * 4,
                       "perp_adv28": [5.0] * 4, "oi_chg1": [None] * 4, "oi_chg7": [None] * 4, "ls_top": [None] * 4,
                       "perp": ["XUSDT"] * 4}).with_columns([pl.col(c).cast(pl.Float64) for c in
                                                             ("oi_chg1", "oi_chg7", "ls_top")])
    Q = xp.pit_panel(P, starts, pf)
    old = Q.filter(pl.col("symbol") == "XUSDT~0").sort("day")
    assert old["perp"].to_list() == ["XUSDT", "XUSDT", None, None]       # from the next listing's day on: X~0
    assert old["fund1"].to_list()[:2] == [1e-4, 2e-4] and old["basis"][0] == pytest.approx(0.0)
    assert Q.filter(pl.col("symbol") == "XUSDT")["perp"].null_count() == 2 and Q.height == P.height
    assert xp.restored(P, Q) == [{"symbol": "XUSDT~0", "days": 2, "holdout": 0, "perp": "XUSDT",
                                  "first": "1970-01-01", "last": "1970-01-02"}]


def test_the_reading_rule():
    cut = {"cut": "2024-01-01", "cache": {"share": 0.004}, "frozen": {"share": 0.002}}
    bk = {"m4_perps": {"frozen": {c: {"sharpe": 0.89} for c in xp.CASES}, "pit": {c: {"sharpe": 0.95} for c in xp.CASES}},
          "funding_carry": {"frozen": {"sharpe": 0.70}, "pit": {"sharpe": 0.60}}}
    v = xp.verdict({"cuts": [cut], "books": bk})
    assert v["result"] == "pass" and v["moves"]["funding_carry"] == pytest.approx(-0.1) and v["max_share"] == 0.004
    assert xp.verdict({"cuts": [{**cut, "frozen": {"share": 0.011}}], "books": bk})["result"] == "leak"
    bk["m4_perps"]["pit"]["late"] = {"sharpe": 0.60}
    assert xp.verdict({"cuts": [cut], "books": bk})["result"] == "leak"
    assert xp.verdict({"cuts": [cut]})["moves"] == {}


def test_the_results_file_names_cells_check_and_stop():
    c = {"cells": 100, "differ": 1, "share": 0.01, "coins": 10, "only_rebuild": [], "only_other": ["AUSDT"],
         "features": {}, "max_rel": {}, "top_differ": 0, "renamed": [], "rounding": 0}
    o = {"generated": "2026-11-30T00:00:00+00:00", "cache": {"file": "xs_daily_panel.parquet", "built": "2026-11-30"},
         "frozen": {"built": "2026-11-02", "cut": "2026-06-30", "rows": 729239, "sha256": "36774aa37afa" * 4},
         "cuts": [{"cut": "2024-01-01", "cache": c, "frozen": c}],
         "pit_check": [{"cut": "2024-01-01", "cells": 100, "differ": 3, "rounding": 1}], "restored": [],
         "stopped": "the point in time panel differs from the rebuild at a cut: no book run"}
    o["verdict"] = xp.verdict(o)
    md = xp.markdown(o)
    assert "**pass**" in md and "| 2024-01-01 | 10 | 100 | 1 (1.000 %)" in md and "-AUSDT" in md
    assert "differs at 2024-01-01 (2)" in md and "**Stopped:**" in md and "\u2014" not in md
