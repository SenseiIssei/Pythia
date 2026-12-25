"""The feeds row panel-perps (results/panel_holes_prereg.md) on a small panel cache written here: a full window green,
a day without perp rows red with its day and counts (also when it is the day after another hole), a day under 90 %
red and one at 90 % green, the days inside Binance's two-day lag never judged, a panel that was not rebuilt red, the
row's age limit just before the next run and after a missed one, the job and feed in the table.

Run from research/lab:  python -m pytest tests/test_panel_perps.py
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import polars as pl
import pytest

from lab.collect import panel_perps as pp
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
DAY = pp.DAY_US


def us(*a) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1e6)


@pytest.fixture()
def lake(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_PANEL_PERPS", str(tmp_path / "panel_perps"))
    monkeypatch.setenv("PYTHIA_CACHE", str(tmp_path / "lab-cache"))
    return tmp_path


def panel(lake: Path, perps: dict[str, int], coins: int = 50) -> Path:
    """A panel cache with `coins` spot rows a day and the given number of them carrying a perp."""
    rows = []
    for d, n in perps.items():
        day = us(*map(int, d.split("-")))
        rows += [{"day": day, "symbol": f"C{i}USDT", "perp": f"C{i}USDT" if i < n else None} for i in range(coins)]
    p = lake / "lab-cache" / "xs_daily_panel.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, schema={"day": pl.Int64, "symbol": pl.String, "perp": pl.String}).write_parquet(p)
    return p


def days(first: str, n: int, perps: int = 40) -> dict[str, int]:
    d0 = us(*map(int, first.split("-")))
    return {pp.day_str(d0 + k * DAY): perps for k in range(n)}


def feed(lake: Path, now: datetime):
    t = jobs.load_table(REPO_TABLE)
    t.data = lake
    f = next(f for f in t.feeds if f["name"] == "panel-perps")
    return jobs.feed_check(t, f, now)


def test_a_full_window_is_green_and_the_lag_days_are_not_judged(lake):
    # 11-20 to 12-02 full; 12-03 (today - 1) has spot rows but no perps yet, as every morning.
    d = {**days("2026-11-20", 13), "2026-12-03": 0}
    panel(lake, d)
    doc = pp.run(us(2026, 12, 4, 9, 0, 5))
    assert doc["errors"] == {} and [x["day"] for x in doc["days"]] == [f"2026-11-{k}" for k in range(26, 31)] \
        + ["2026-12-01", "2026-12-02"]
    assert doc["tables"]["xs_daily"] == {"rows": 40, "last_ts_us": us(2026, 12, 2), "gaps": 0, "missing": [],
                                         "schema_ok": True}
    name, ok, detail = feed(lake, datetime(2026, 12, 4, 9, 1, tzinfo=UTC))
    assert name == "feed panel-perps" and ok and "xs_daily 57 h old, 40 rows" in detail


def test_a_day_without_perp_rows_is_red_naming_the_day_and_the_count(lake):
    # The hole of 2026-11-30 as the panel held it: judged on 12-02, the day its archive is due.
    d = days("2026-11-20", 13)
    d["2026-11-30"] = 0
    panel(lake, d)
    doc = pp.run(us(2026, 12, 2, 9, 0, 5))
    assert doc["errors"] == {"perp rows 2026-11-30": "2026-11-30 0 perp rows against 40 on 2026-11-29 (under 90 %)"}
    assert doc["days"][-1] == {"day": "2026-11-30", "perps": 0, "ref_day": "2026-11-29", "ref_perps": 40, "red": True}
    name, ok, detail = feed(lake, datetime(2026, 12, 2, 9, 1, tzinfo=UTC))
    assert not ok and "perp rows 2026-11-30 failed: 2026-11-30 0 perp rows against 40 on 2026-11-29" in detail
    # The next full day compares against 11-29's 40, the hole stays red for the window's 7 days.
    doc = pp.run(us(2026, 12, 3, 9, 0, 5))
    assert list(doc["errors"]) == ["perp rows 2026-11-30"] and doc["tables"]["xs_daily"]["gaps"] == 1
    panel(lake, {**d, **days("2026-12-03", 5)})                              # to 12-07, judged on 12-09
    doc = pp.run(us(2026, 12, 9, 9, 0, 5))
    assert doc["errors"] == {} and doc["days"][0]["day"] == "2026-12-01"


def test_two_holes_in_a_row_are_both_red(lake):
    d = days("2026-10-20", 12)
    d["2026-10-28"] = d["2026-10-29"] = 0
    panel(lake, d)
    doc = pp.run(us(2026, 10, 31, 9))
    assert doc["errors"]["perp rows 2026-10-29"] == "2026-10-29 0 perp rows against 40 on 2026-10-27 (under 90 %)"
    assert "perp rows 2026-10-28" in doc["errors"] and doc["tables"]["xs_daily"]["gaps"] == 2


def test_the_90_percent_line(lake):
    d = days("2026-11-01", 12, perps=100)
    d["2026-11-10"] = 90
    d["2026-11-11"] = 80
    panel(lake, d, coins=120)
    doc = pp.run(us(2026, 11, 13, 9))
    assert list(doc["errors"]) == ["perp rows 2026-11-11"]                   # 90 of 100 is not under 90 %
    assert doc["errors"]["perp rows 2026-11-11"] == "2026-11-11 80 perp rows against 90 on 2026-11-10 (under 90 %)"


def test_a_panel_not_rebuilt_is_red_and_a_missing_cache_fails_the_run(lake):
    panel(lake, days("2026-11-20", 10))                                      # ends 11-29
    doc = pp.run(us(2026, 12, 2, 9))
    assert doc["errors"] == {"perp rows 2026-11-30": "2026-11-30 not in the panel (it ends 2026-11-29)"}
    (lake / "lab-cache" / "xs_daily_panel.parquet").unlink()
    doc = pp.run(us(2026, 12, 2, 9))
    assert "xs_daily_panel.parquet unreadable" in doc["errors"]["panel"] and pp.main([]) == 1
    name, ok, detail = feed(lake, datetime(2026, 12, 2, 9, 1, tzinfo=UTC))
    assert not ok and "panel failed" in detail


def test_the_row_stays_green_until_the_next_run_and_a_missed_run_is_red(lake):
    # Seen 2026-12-25: 3 days of max age against a newest day that is 81 h old at the next run, red every night.
    panel(lake, {**days("2026-11-20", 13), "2026-12-03": 0})
    pp.run(us(2026, 12, 4, 9, 0, 5))
    at = lambda *a: feed(lake, datetime(*a, tzinfo=UTC))  # noqa: E731
    assert at(2026, 12, 5, 5, 7)[1] and "77 h old" in at(2026, 12, 5, 5, 7)[2]
    assert at(2026, 12, 5, 8, 59)[1] and at(2026, 12, 5, 9, 1)[1]
    name, ok, detail = at(2026, 12, 5, 10, 7)                                 # the 09:00 run of 12-05 is missed
    assert not ok and "xs_daily 82 h old" in detail
    panel(lake, days("2026-11-20", 14))
    pp.run(us(2026, 12, 5, 10, 30))
    assert at(2026, 12, 5, 11, 7)[1]


def test_job_and_feed_are_in_the_table():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["panel-perps"]
    assert job["command"] == "python -m lab.collect.panel_perps" and job["kind"] == "lab" and job["code"]
    assert "heavy" not in job["locks"] and job["alert"] is False and job["env"]["PYTHIA_CACHE"] == "/data/lab-cache"
    # After the last M4 paper job that rebuilds the panel, its whole heavy lock wait and timeout included.
    hour = int(job["schedule"].split()[1])
    last = t.jobs["paper-m4-hl-5x5"]
    h0, m0 = int(last["schedule"].split()[1]), int(last["schedule"].split()[0])
    assert hour * 3600 >= h0 * 3600 + m0 * 60 + 2 * 3600
    f = next(f for f in t.feeds if f["name"] == "panel-perps")
    assert f["status"] == "panel_perps/health.json" and f["job"] == "panel-perps"
    assert f["max_age_s"] == 82 * 3600 and f["max_gaps"] == 0
