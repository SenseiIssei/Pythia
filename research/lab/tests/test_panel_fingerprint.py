"""The daily fingerprint of the xs_daily panel (lab.collect.panel_fingerprint, results/panel_fingerprint_prereg.md) on a
small panel written here: one changed cell in an old month is found and named with its training rows, row order and
last-digit noise are not reported, a new segment is, a fresh listing and labels that fill in are not red, a rename is
named, the day-level columns are one line, the month's age, the second run of a day, the job, feed and dataset.

Run from research/lab:  python -m pytest tests/test_panel_fingerprint.py
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab import report
from lab.collect import panel_fingerprint as F
from lab.experiments import xs_daily as xs
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
DAY = F.DAY_US
COINS = [f"C{i:02d}USDT" for i in range(24)]
FROM = (2026, 7, 1)


def us(*a) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1e6)


def segment(name: str, start: int, end: int, seed: int, eligible: bool = True) -> pl.DataFrame:
    """One coin's rows from start to end: every column the fingerprint reads, the labels of the last days missing."""
    n = (end - start) // DAY + 1
    rng = np.random.default_rng(seed)
    d = {"day": start + np.arange(n) * DAY, "symbol": [name] * n, "perp": [name.split("~")[0]] * n,
         "base": [name.split("~")[0][:-4]] * n, "eligible": [eligible] * n}
    d |= {c: rng.normal(size=n) for c in F.COLUMNS if c not in d}
    d |= {"P": np.round(rng.uniform(1, 90_000, n), 4), "close": np.round(rng.uniform(1, 90_000, n), 4),
          "qv": rng.uniform(1e6, 1e10, n), "perp_qv": rng.uniform(1e6, 1e10, n), "perp_adv28": rng.uniform(1e6, 1e10, n),
          "fund_hold": np.round(rng.normal(size=n) * 1e-4, 8)}
    df = pl.DataFrame(d)
    for c, k in (("P", 1), ("R1", 2), ("fwd1", 2), ("fwd3", 4)):
        df = df.with_columns(pl.when(pl.col("day") > end - k * DAY).then(None).otherwise(pl.col(c)).alias(c))
    market = np.sin(np.arange(n) + start // DAY)
    return df.with_columns(**{c: pl.Series(market * (i + 1)) for i, c in enumerate(F.MARKET_COLS)})


def panel(end: int = us(2026, 12, 24)) -> pl.DataFrame:
    return pl.concat([segment(c, us(*FROM), end, i) for i, c in enumerate(COINS)])


def cell(df: pl.DataFrame, coin: str, day: int, col: str, value) -> pl.DataFrame:
    hit = (pl.col("symbol") == coin) & (pl.col("day") == day)
    assert df.filter(hit).height == 1
    return df.with_columns(pl.when(hit).then(value).otherwise(pl.col(col)).alias(col))


@pytest.fixture(scope="module")
def base() -> pl.DataFrame:
    return panel()


@pytest.fixture()
def lake(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_PANEL_FINGERPRINT", str(tmp_path / "panel_fingerprint"))
    monkeypatch.setenv("PYTHIA_CACHE", str(tmp_path / "lab-cache"))
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    (tmp_path / "lab-cache").mkdir()
    return tmp_path


def run(lake: Path, df: pl.DataFrame, *at) -> dict:
    df.write_parquet(lake / "lab-cache" / "xs_daily_panel.parquet")
    return F.run(us(*(at or (2026, 12, 25, 9, 10, 5))))


def feed(lake: Path, now: datetime) -> tuple[str, bool, str]:
    t = jobs.load_table(REPO_TABLE)
    t.data = lake
    return jobs.feed_check(t, next(f for f in t.feeds if f["name"] == "panel-fingerprint"), now)


def step(old: pl.DataFrame, new: pl.DataFrame, *at) -> dict:
    return F.compare(F.fingerprint(old), F.fingerprint(new), us(*(at or (2026, 12, 25, 9, 10))))


# ---------------------------------------------------------------- what is found

def test_one_changed_cell_in_an_old_month_is_found_named_and_red_that_day(lake, base):
    first = run(lake, base, 2026, 12, 24, 9, 10, 5)
    assert first["errors"] == {} and "nothing to compare" in first["note"]
    d = run(lake, cell(base, "C07USDT", us(2026, 8, 13), "vol28", pl.col("vol28") + 1e-6))
    # August lies in the current fold (2026Q4, trained up to 8 days before October), all 31 days labelled.
    assert d["changed"] == [{"coin": "C07USDT", "month": "2026-08", "kind": "changed", "groups": ["features"],
                             "was": None, "rows_before": 31, "rows_after": 31, "train_before": 31, "train_after": 31}]
    # July 1 to September 22 (the embargo leaves the days before 09-23), 24 coins.
    assert d["fold"] == "2026Q4" and d["train"] == d["train_before"] == 24 * 84
    name, ok, detail = feed(lake, datetime(2026, 12, 25, 10, 7, tzinfo=UTC))
    assert name == "feed panel-fingerprint" and not ok and detail == (
        "old months failed: 1 coin-months since 2026-12-24, 31 training rows; C07USDT 2026-08: features")
    md = (lake / "reports" / "panel_fingerprint" / "latest.md").read_text()
    assert "**RED.**" in md and "| C07USDT | 2026-08 | features | 31 | 31 | 31 | 31 |" in md
    # A second run of the same day compares with yesterday again, the next day with the new state.
    same = cell(base, "C07USDT", us(2026, 8, 13), "vol28", pl.col("vol28") + 1e-6)
    assert run(lake, same, 2026, 12, 25, 15)["since"] == "2026-12-24" and not feed(
        lake, datetime(2026, 12, 25, 15, 7, tzinfo=UTC))[1]
    nxt = run(lake, same, 2026, 12, 26, 9, 10, 5)
    assert nxt["since"] == "2026-12-25" and nxt["errors"] == {} and nxt["changed"] == []


@pytest.mark.parametrize("col, value, group", [
    ("close", pl.col("close") + 1e-8, "prices"), ("qv", pl.col("qv") + 1.01, "prices"), ("ret", None, "prices"),
    ("fund7", pl.col("fund7") + 1e-8, "perp"), ("perp", pl.lit("OTHERUSDT"), "perp"), ("perp_qv", None, "perp"),
    ("r1", pl.lit(float("nan")), "features"), ("fund_hold", pl.col("fund_hold") - 1e-8, "labels"),
    ("fwd3", None, "labels")])
def test_each_group_is_told_apart(base, col, value, group):
    c = step(base, cell(base, "C03USDT", us(2026, 10, 2), col, value))
    assert [(r["coin"], r["month"], r["groups"]) for r in c["changed"]] == [("C03USDT", "2026-10", [group])]


def test_an_eligible_row_lost_costs_a_training_row(base):
    c = step(base, cell(base, "C03USDT", us(2026, 9, 2), "eligible", pl.lit(False)))
    r, = c["changed"]
    # Its label's window ends with fwd7: the 22 days of September before the embargo, less this one.
    assert r["groups"] == ["eligibility"] and (r["train_before"], r["train_after"]) == (22, 21)


def test_missing_and_moved_rows(base):
    gone = base.filter(~((pl.col("symbol") == "C05USDT") & (pl.col("day") == us(2026, 9, 30))))
    r, = step(base, gone)["changed"]
    assert (r["coin"], r["month"], r["rows_before"], r["rows_after"]) == ("C05USDT", "2026-09", 30, 29)
    r, = step(base, base.filter(~((pl.col("symbol") == "C05USDT") & (pl.col("day") < us(2026, 8, 1)))))["changed"]
    assert r["kind"] == "gone" and r["rows_after"] == 0 and r["rows_before"] == 31


def test_a_day_level_column_is_one_line_not_every_coin(base):
    c = step(base, base.with_columns(disp1=pl.when(pl.col("day") == us(2026, 8, 5)).then(9.0).otherwise(pl.col("disp1"))))
    assert [(r["coin"], r["month"], r["groups"]) for r in c["changed"]] == [(F.MARKET, "2026-08", ["features"])]


# ---------------------------------------------------------------- what is not

def test_two_reads_and_any_row_order_give_the_same_fingerprint(lake, base):
    p = lake / "p.parquet"
    base.write_parquet(p)
    a = F.fingerprint(pl.read_parquet(p))
    assert a.equals(F.fingerprint(pl.read_parquet(p)))
    assert a.equals(F.fingerprint(base.sample(fraction=1, shuffle=True, seed=3)))
    assert a.equals(F.fingerprint(base.sort("day", "symbol", descending=True)))


def test_last_digit_noise_is_not_reported_not_even_on_a_rounding_edge(base):
    floats = [c for c, t in base.schema.items() if t == pl.Float64]
    for seed in range(5):
        rng = np.random.default_rng(seed)
        noisy = base.with_columns([pl.col(c) * pl.Series(1 + rng.choice([-2.3e-16, 0, 2.3e-16], base.height))
                                   for c in floats])
        assert not noisy.equals(base) and step(base, noisy)["changed"] == []
    # Exactly half a step: the rounded value flips with the residue, the shifted one does not; then the shifted edge.
    for edge in (2.5e-9, (3 - F.SHIFT - 0.5) * 1e-9):
        lo, hi = (cell(base, "C03USDT", us(2026, 8, 2), "r1", pl.lit(edge * (1 + s))) for s in (-1e-9, 1e-9))
        a, b = F.fingerprint(lo), F.fingerprint(hi)
        assert int((a["features"] != b["features"]).sum()) + int((a["features_2"] != b["features_2"]).sum()) == 1
        assert F.compare(a, b, us(2026, 12, 25, 9))["changed"] == []
    # -0.0 is 0.0.
    assert step(cell(base, "C03USDT", us(2026, 8, 2), "r1", pl.lit(0.0)),
                cell(base, "C03USDT", us(2026, 8, 2), "r1", pl.lit(-0.0)))["changed"] == []


def test_new_days_and_labels_that_fill_in_raise_no_alarm(lake, base):
    # Yesterday's build ends a day earlier; its last labels were missing.
    before = panel(us(2026, 12, 23))
    full = {(s, d): v for s, d, v in base.select("symbol", "day", "fwd3").iter_rows()}
    assert before.filter(pl.col("fwd3").is_null()).height == 24 * 4
    run(lake, before, 2026, 12, 24, 9, 10, 5)
    # The same rows, the newest day added and the labels filled in.
    after = pl.concat([before.with_columns(fwd3=pl.Series([full[(s, d)] if v is None else v for s, d, v in before.select(
        "symbol", "day", "fwd3").iter_rows()])), base.filter(pl.col("day") == us(2026, 12, 24))])
    d = run(lake, after)
    assert d["errors"] == {} and d["changed"] == [] and d["newer"]["labels"] == 24 and d["newer"]["from"] == "2026-12"
    md = (lake / "reports" / "panel_fingerprint" / "latest.md").read_text()
    assert "**Green.**" in md and "labels filled in or changed in 24" in md
    assert feed(lake, datetime(2026, 12, 25, 10, 7, tzinfo=UTC))[1]


def test_a_month_is_old_ten_days_after_its_end(base):
    new = cell(base, "C03USDT", us(2026, 11, 30), "fwd1", None)
    at = lambda *a: [r["month"] for r in step(base, new, *a)["changed"]]  # noqa: E731
    assert at(2026, 12, 10, 9, 10) == [] and at(2026, 12, 11) == [] and at(2026, 12, 11, 9, 10) == ["2026-11"]
    assert F.month_end("2026-12") == us(2027, 1, 1) and F.month_end("2026-02") == us(2026, 3, 1)


# ---------------------------------------------------------------- segments

def test_a_new_segment_is_reported_and_a_fresh_listing_is_not_red(lake, base):
    run(lake, base, 2026, 12, 24, 9, 10, 5)
    late = segment("LATEUSDT", us(2026, 7, 5), us(2026, 12, 23), 90)               # 171 days of history out of nowhere
    fresh = segment("FRESHUSDT", us(2026, 10, 14), us(2026, 12, 23), 91, eligible=False)      # 71 days, as built
    d = run(lake, pl.concat([base, late, fresh]))
    assert d["new_segments"] == ["LATEUSDT"] and d["fresh_segments"] == ["FRESHUSDT"] and d["gone_segments"] == []
    assert {(r["coin"], r["month"], r["kind"], r["rows_before"]) for r in d["changed"]} == {
        ("LATEUSDT", f"2026-{m:02d}", "new", 0) for m in range(7, 12)}
    assert d["errors"]["old months"].startswith("5 coin-months since 2026-12-24, ")
    md = (lake / "reports" / "panel_fingerprint" / "latest.md").read_text()
    assert "New segments: LATEUSDT." in md and "not red): FRESHUSDT." in md
    # The listing alone: green. An eligible old row, or a start too long ago: not a fresh listing, red.
    assert step(base, pl.concat([base, fresh]))["changed"] == []
    odd = cell(fresh, "FRESHUSDT", us(2026, 11, 3), "eligible", pl.lit(True))
    old = segment("FRESHUSDT", us(2026, 9, 1), us(2026, 12, 23), 91, eligible=False)
    for x in (odd, old):
        c = step(base, pl.concat([base, x]))
        assert c["new_segments"] == ["FRESHUSDT"] and c["changed"] and c["fresh_segments"] == []


def test_a_renamed_and_a_vanished_segment(base):
    new = base.with_columns(symbol=pl.col("symbol").replace({"C04USDT": "C04USDT~0"}))
    c = step(base, new)
    assert {(r["coin"], r["month"], r["kind"], r["was"]) for r in c["changed"]} == {
        ("C04USDT~0", f"2026-{m:02d}", "renamed", "C04USDT") for m in range(7, 12)}
    assert c["new_segments"] == ["C04USDT~0"] and c["gone_segments"] == ["C04USDT"]
    assert F.reason(c, "2026-12-24").endswith("renamed from C04USDT, same values")
    c = step(base, base.filter(pl.col("symbol") != "C04USDT"))
    assert c["gone_segments"] == ["C04USDT"] and {r["kind"] for r in c["changed"]} == {"gone"} and len(c["changed"]) == 5


# ---------------------------------------------------------------- the run

def test_a_new_recipe_a_lost_column_and_a_missing_panel(lake, base, monkeypatch):
    run(lake, base, 2026, 12, 23, 9, 10)
    with monkeypatch.context() as m:
        m.setattr(F, "RECIPE", "other")
        d = run(lake, cell(base, "C03USDT", us(2026, 8, 2), "r1", None), 2026, 12, 24, 9, 10)
        assert d["errors"] == {} and "nothing compared this time" in d["note"]
    d = run(lake, base.drop("vol28").with_columns(extra=1), 2026, 12, 25, 9, 10)
    assert d["errors"] == {"panel": "without vol28"} and d["not_covered"] == ["extra"]
    assert not (F.root() / "2026-12-25.parquet").exists()                     # nothing stored, the next run has 12-24
    (lake / "lab-cache" / "xs_daily_panel.parquet").unlink()
    assert "unreadable" in F.run(us(2026, 12, 25, 9, 11))["errors"]["panel"] and F.main([]) == 1
    assert not feed(lake, datetime.now(UTC))[1]


def test_a_broken_last_fingerprint_is_red_once(lake, base):
    F.root().mkdir()
    (F.root() / "2026-12-24.parquet").write_bytes(b"half a file")
    d = run(lake, base)
    assert "2026-12-24 unreadable" in d["errors"]["last fingerprint"]
    assert run(lake, base, 2026, 12, 26, 9, 10)["errors"] == {}


def test_the_row_stays_green_until_the_next_run_and_a_missed_run_is_red(lake):
    # The panel of the morning of 12-24 ends on 12-23; a dead coin is carried past it and does not count.
    dead = segment("DEADUSDT", us(*FROM), us(2026, 12, 30), 92).with_columns(
        close=pl.when(pl.col("day") > us(2026, 12, 20)).then(None).otherwise(pl.col("close")))
    run(lake, pl.concat([panel(us(2026, 12, 23)), dead]), 2026, 12, 24, 9, 10, 9)
    at = lambda *a: feed(lake, datetime(*a, tzinfo=UTC))  # noqa: E731
    assert json.loads((F.root() / "health.json").read_text())["tables"]["xs_daily"]["last_ts_us"] == us(2026, 12, 23)
    assert at(2026, 12, 25, 9, 9)[1] and at(2026, 12, 25, 9, 11)[1]           # green until the next run has ended
    name, ok, detail = at(2026, 12, 25, 10, 7)                                # the 09:10 run is missed
    assert not ok and "xs_daily 58 h old" in detail


def test_job_feed_and_dataset_are_in_the_table():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["panel-fingerprint"]
    assert job["command"] == "python -m lab.collect.panel_fingerprint" and job["kind"] == "lab" and job["enabled"]
    assert job["env"] == {"PYTHIA_CACHE": "/data/lab-cache"} and job["alert"] is False and not job.get("env_file")
    # After the last paper job that rebuilds the panel, its whole lock wait included.
    minute, hour = map(int, job["schedule"].split()[:2])
    m0, h0 = map(int, t.jobs["paper-m4-hl-5x5"]["schedule"].split()[:2])
    assert timedelta(hours=hour, minutes=minute) >= timedelta(hours=h0 + 2, minutes=m0)
    f = next(f for f in t.feeds if f["name"] == "panel-fingerprint")
    assert f["status"] == "panel_fingerprint/health.json" and f["job"] == "panel-fingerprint"
    assert f["max_age_s"] == 58 * 3600 and f["max_gaps"] == 0
    ds = next(d for d in t.datasets if d["name"] == "panel-fingerprint")
    assert ds["path"] == "panel_fingerprint" and ds["retention_days"] == 60 and ds["pattern"] == ["*.parquet"]


def test_every_model_feature_is_in_a_group():
    groups = [c for g in F.GROUPS.values() for c in g] + list(F.MARKET_COLS)
    assert len(groups) == len(set(groups)) and set(xs.FEATURES) <= set(groups)
