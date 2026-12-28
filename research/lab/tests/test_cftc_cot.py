"""The CFTC positioning collector (lab.collect.cftc_cot, results/cftc_cot_prereg.md) on made-up numbers in the source's
format, no network: the publication rule (a normal, a holiday and a delayed week, two reports a week), weeks without a
safe date, a revision, a second run that adds nothing, look-alike contracts, the red rule, the report, the job table.

Run from research/lab:  python -m pytest tests/test_cftc_cot.py
"""

from __future__ import annotations

import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import polars as pl
import pytest

from lab import report as lab_report
from lab.collect import cftc_cot as C
from lab.collect import pit
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
GOLD, MICRO_GOLD, GAS, BTC, MICRO_BTC = "088691", "088695", "023651", "133741", "133742"
TUESDAYS = [date(2026, 8, 4), date(2026, 8, 11), date(2026, 8, 18)]


def ny(y, m, d, h=15, mi=30) -> int:
    return int(datetime(y, m, d, h, mi, tzinfo=C.NY).timestamp() * 1e6)


def utc(y, m, d, h=21, mi=10) -> int:
    return int(datetime(y, m, d, h, mi, tzinfo=timezone.utc).timestamp() * 1e6)


NOW = utc(2026, 9, 1)            # a week after the rule's time of the newest of TUESDAYS, before the next is overdue


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(lab_report, "REPORTS", tmp_path / "reports")

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


def row(code: str, day: date, x: int = 100, loaded: str | None = None, updated: str | None = None,
        name: str = "A CONTRACT - AN EXCHANGE", units: str = "'(CONTRACTS OF 10 UNITS)'") -> dict:
    """One row of the source: text throughout, every position from x."""
    rep = C.MARKETS[code][0] if code in C.MARKETS else "disagg"
    loaded = loaded or f"{C.release_day(day)}T19:30:04.000Z"
    r = {":created_at": loaded, ":updated_at": updated or loaded, C.CODE: code, C.DAY: f"{day}T00:00:00.000",
         C.NAME: name, C.UNITS: units}
    r |= {f: str(x + i) for i, f in enumerate(C.POSITIONS[rep].values())}
    return r | {f: str(5 + i) for i, f in enumerate(C.TRADERS[rep].values())}


def source(days=TUESDAYS, **extra) -> dict[str, list[dict]]:
    return {rep: [row(c, d) for c in C.codes(rep) for d in days] + extra.get(rep, []) for rep in C.DATASETS}


def run(src: dict[str, list[dict]], now: int = NOW) -> dict:
    by_id = {v: k for k, v in C.DATASETS.items()}
    return C.run(fetch=lambda u: src[by_id[urlparse(u).path.split("/")[-1][:-5]]], now=now)


def rows(rep: str, code: str, day: date) -> list[dict]:
    return C.stored(rep).filter((pl.col("code") == code) & (pl.col("ts_us") == pit.us_of(day))).sort(
        "version").to_dicts()


# ---------------------------------------------------------------- when a report came out

def test_a_normal_week_comes_out_on_friday_and_is_known_a_trading_day_later():
    due, known, ok, why = C.dated("disagg", GOLD, date(2026, 8, 4), 0)
    assert (due, known, ok, why) == (ny(2026, 8, 7), ny(2026, 8, 10), True, "")


@pytest.mark.parametrize("day, out", [
    ("2022-11-08", "2022-11-14"),       # Veterans Day on the Friday
    ("2022-11-22", "2022-11-28"),       # Thanksgiving
    ("2023-07-03", "2023-07-07"),       # a Monday report, the holiday on the Tuesday
    ("2024-06-18", "2024-06-24"),       # Juneteenth
    ("2025-01-07", "2025-01-13"),       # a day of mourning
    ("2025-12-23", "2025-12-31"),       # 24 and 26 December closed by order
    ("2025-12-30", "2026-01-05"),
    ("2026-03-31", "2026-04-03"),       # Good Friday is no federal holiday
    ("2026-12-08", "2026-12-11"),       # the last weekly one
    ("2026-12-14", "2026-12-16"),       # two a week from here on
    ("2026-12-16", "2026-12-18"),
    ("2026-12-21", "2026-12-23")])
def test_the_rule_gives_the_days_the_source_loaded_its_reports(day, out):
    assert C.release_day(date.fromisoformat(day)) == date.fromisoformat(out)


def test_the_margin_skips_days_the_market_is_closed():
    assert C.dated("disagg", GOLD, date(2022, 11, 22), 0)[1] == ny(2022, 11, 29)
    assert C.safe_us(date(2026, 4, 2)) == ny(2026, 4, 6)                     # over Good Friday
    assert C.dated("disagg", GOLD, date(2026, 12, 21), 0)[1] == ny(2026, 12, 28)     # over a closed 24th


def test_new_year_on_a_saturday_is_taken_the_day_before():
    assert date(2021, 12, 31) in C.fed_holidays(2021) and not C.workday(date(2021, 12, 31))
    assert date(2020, 6, 19) not in C.fed_holidays(2020) and date(2021, 6, 18) in C.fed_holidays(2021)


def test_a_delayed_week_is_known_when_it_really_came_out():
    due, known, ok, why = C.dated("tff", BTC, date(2025, 9, 30), 0)
    assert (due, known, ok) == (ny(2025, 11, 19), ny(2025, 11, 20), True) and "shutdown" in why
    assert C.dated("disagg", GOLD, date(2023, 1, 31), 0)[0] == ny(2023, 2, 24)
    assert C.dated("disagg", GOLD, date(2012, 11, 27), 0)[1] == ny(2012, 12, 6)       # today's numbers: the reissue


def test_a_week_with_only_a_planned_date_is_unusable():
    for d in (date(2010, 2, 9), date(2013, 10, 15), date(2018, 12, 24), date(2019, 2, 26)):
        due, known, ok, why = C.dated("disagg", GOLD, d, 0)
        assert not ok and why and known > due > ny(d.year, d.month, d.day) + 3 * pit.DAY_US
    assert C.dated("disagg", GOLD, date(2018, 12, 18), 0)[2] and C.dated("disagg", GOLD, date(2019, 3, 5), 0)[2]


def test_every_delay_is_later_than_the_rule_and_none_names_a_day_twice():
    assert len(C.DELAYS) == 1 + 1 + 1 + 4 + 10 + 7 + 12
    assert all(out > C.release_day(d) or d == date(2010, 2, 9) for d, (out, _, _) in C.DELAYS.items())
    late = sorted(d for d in C.DELAYS if d >= date(2025, 1, 1))
    assert [C.DELAYS[d][0] for d in late] == sorted(C.DELAYS[d][0] for d in late)


def test_before_a_report_existed_its_weeks_are_unusable_and_known_only_from_the_published_history():
    due, known, ok, why = C.dated("disagg", GOLD, date(2009, 8, 25), 0)
    assert not ok and known == ny(2009, 10, 21) and "before this report existed" in why
    assert C.dated("disagg", GOLD, date(2009, 9, 1), 0)[2]
    assert not C.dated("disagg", GAS, date(2009, 9, 1), 0)[2] and C.dated("disagg", GAS, date(2009, 12, 1), 0)[2]
    assert C.dated("tff", "13874A", date(2010, 7, 20), 0)[1:3] == (ny(2010, 12, 7), False)
    assert C.dated("tff", "13874A", date(2010, 7, 27), 0)[2]


def test_a_row_the_source_changed_later_is_known_from_the_change_but_not_from_the_bulk_load():
    changed = ny(2022, 10, 14, 16, 51)
    assert C.dated("tff", BTC, date(2022, 10, 4), changed)[1] == changed
    assert C.dated("tff", BTC, date(2022, 8, 2), ny(2022, 9, 13, 10, 16))[1] == ny(2022, 8, 8)
    assert C.dated("disagg", GOLD, date(2022, 7, 5), ny(2022, 8, 1, 14, 54))[1] == C.safe_us(date(2022, 7, 8))


# ---------------------------------------------------------------- the runs

def test_the_first_run_is_history_and_a_second_one_adds_nothing():
    doc = run(source())
    r = rows("disagg", GOLD, TUESDAYS[0])[0]
    assert doc["errors"] == {} and r["backfilled"] and r["known_us"] == ny(2026, 8, 10) and r["usable"]
    assert (r["version"], r["open_interest"], r["producer_long"], r["swap_short"]) == (1, 100, 101, 104)
    assert r["units"] == "(CONTRACTS OF 10 UNITS)"
    files = {t: pit.path(C.SOURCE, t).read_bytes() for t in C.DATASETS}
    assert run(source(), NOW + pit.HOUR_US)["errors"] == {}
    assert files == {t: pit.path(C.SOURCE, t).read_bytes() for t in C.DATASETS}


def test_a_new_report_is_known_when_seen():
    run(source())
    seen = utc(2026, 8, 28)
    run(source(TUESDAYS + [date(2026, 8, 25)]), seen)
    r = rows("tff", BTC, date(2026, 8, 25))[0]
    assert (r["known_us"], r["collected_us"], r["backfilled"], r["usable"]) == (seen, seen, False, True)


def test_the_first_run_sees_a_fresh_report_live():
    now = utc(2026, 8, 21)                    # two hours after the release, before the margin has passed
    run(source(), now)
    assert [(r["known_us"], r["backfilled"]) for r in rows("tff", BTC, TUESDAYS[2])] == [(now, False)]
    assert rows("tff", BTC, TUESDAYS[1])[0]["backfilled"]


def test_a_report_that_turns_up_late_is_not_dated_back():
    run(source([TUESDAYS[0], TUESDAYS[2]]))
    run(source(), NOW + pit.DAY_US)
    assert rows("tff", BTC, TUESDAYS[1])[0]["known_us"] == NOW + pit.DAY_US


def test_a_revision_is_a_row_beside_the_first_one():
    run(source())
    src = source()
    src["disagg"] = [row(GOLD, TUESDAYS[1], 900) if (r[C.CODE], r[C.DAY][:10]) == (GOLD, str(TUESDAYS[1])) else r
                     for r in src["disagg"]]
    later = NOW + pit.DAY_US
    doc = run(src, later)
    a, b = rows("disagg", GOLD, TUESDAYS[1])
    assert (a["version"], a["open_interest"], b["version"], b["open_interest"]) == (1, 100, 2, 900)
    assert a["known_us"] == ny(2026, 8, 17) and b["known_us"] == later and not b["backfilled"]
    assert "1 rows changed" in doc["notes"]["disagg revised"]
    old = C.as_of("disagg", later - 1).filter((pl.col("code") == GOLD) & (pl.col("ts_us") == a["ts_us"]))
    new = C.as_of("disagg", later).filter((pl.col("code") == GOLD) & (pl.col("ts_us") == a["ts_us"]))
    assert old["open_interest"].to_list() == [100] and new["open_interest"].to_list() == [900]
    n = C.stored("disagg").height
    run(src, later + 1)
    assert C.stored("disagg").height == n                                    # the same revision is stored once
    run(source(), later + 2)
    assert [r["open_interest"] for r in rows("disagg", GOLD, TUESDAYS[1])] == [100, 900, 100]     # taken back


def test_as_of_leaves_unusable_weeks_out():
    run(source([date(2018, 12, 18), date(2018, 12, 24), date(2026, 8, 18)]))
    assert C.as_of("disagg", NOW).filter(pl.col("code") == GOLD).height == 2
    assert C.as_of("disagg", NOW, usable=False).filter(pl.col("code") == GOLD).height == 3


def test_look_alike_contracts_stay_apart():
    """Micro gold under gold's own name is not gold; a rename inside a code keeps its series and is listed."""
    name = "GOLD - COMMODITY EXCHANGE INC."
    src = source(disagg=[row(MICRO_GOLD, d, 7, name=name) for d in TUESDAYS])
    src["disagg"] = [dict(r, **{C.NAME: "GOLD NEW - COMMODITY EXCHANGE INC." if r[C.DAY] >= "2026-08-18" else name})
                     if r[C.CODE] == GOLD else r for r in src["disagg"]]
    run(src)
    df = C.stored("disagg")
    assert MICRO_GOLD not in set(df["code"]) and [r["open_interest"] for r in rows("disagg", GOLD, TUESDAYS[0])] == [100]
    assert C.changes(df) == [f"{GOLD} 2026-08-18: name {name} -> GOLD NEW - COMMODITY EXCHANGE INC."]
    tff = C.stored("tff")
    assert tff.filter(pl.col("code") == BTC).height == tff.filter(pl.col("code") == MICRO_BTC).height == 3


def test_a_missing_count_of_traders_is_null_and_a_missing_position_an_error():
    src = source()
    del src["disagg"][0][C.TRADERS["disagg"]["swap_n_short"]]
    code = src["disagg"][0][C.CODE]
    run(src)
    assert rows("disagg", code, TUESDAYS[0])[0]["swap_n_short"] is None
    del src["disagg"][0]["swap__positions_short_all"]
    assert "KeyError" in run(src)["errors"]["disagg"]


def test_two_rows_for_one_report_or_a_cut_answer_are_refused(monkeypatch):
    src = source(tff=[row(BTC, TUESDAYS[0], 5)])
    doc = run(src)
    assert "two rows" in doc["errors"]["tff"] and C.stored("tff").is_empty() and C.stored("disagg").height == 15
    monkeypatch.setattr(C, "LIMIT", 10)
    assert "cut off" in run(source())["errors"]["disagg"]


def test_a_code_without_a_row_is_red_and_a_withdrawn_report_stays():
    run(source())
    src = source()
    src["tff"] = [r for r in src["tff"] if r[C.CODE] != BTC]
    doc = run(src)
    assert doc["errors"]["tff codes"] == f"no row for {BTC}" and "3 stored reports" in doc["notes"]["tff withdrawn"]
    assert len(rows("tff", BTC, TUESDAYS[0])) == 1


# ---------------------------------------------------------------- red, and the report

def feed(tmp: Path, now: int) -> tuple[str, bool, str]:
    t = jobs.load_table(REPO_TABLE)
    t.data = tmp
    doc = tmp / "free/cftc_cot/health.json"
    at = datetime.fromtimestamp(now / 1e6, timezone.utc)
    doc.write_text(doc.read_text().replace(jobs._read_json(doc)["at"], at.strftime("%Y-%m-%dT%H:%M:%SZ")))
    return jobs.feed_check(t, next(f for f in t.feeds if f["name"] == "cftc-cot"), at)


def test_red_when_the_next_report_is_five_days_overdue(lake):
    # the newest report is of Monday 01-11, the next one (01-13) due on Friday 01-15 at 15:30 New York
    src = source([date(2027, 1, 6), date(2027, 1, 11)])
    before, after = ny(2027, 1, 20, 15, 29), ny(2027, 1, 20, 15, 31)
    assert run(src, before)["errors"] == {} and feed(lake, before)[1]
    doc = run(src, after)
    assert set(doc["errors"]) == {"tff overdue", "disagg overdue"} and GOLD in doc["errors"]["disagg overdue"]
    name, ok, why = feed(lake, after)
    assert not ok and "days late" in why and "h old" not in why


def test_since_december_2026_two_reports_a_week_and_a_skipped_one_is_only_listed():
    d = [date(2026, 12, 8), date(2026, 12, 14), date(2026, 12, 16), date(2026, 12, 21)]
    assert [C.next_day(x) for x in d] == [*d[1:], date(2026, 12, 23)] and C.missing(d) == []
    assert C.missing([*d, date(2026, 12, 28)]) == [date(2026, 12, 23)]
    # after 12-21 the next is due on 12-29 (24th closed, 25th a holiday, a weekend), red five days later
    assert C.overdue(d[-1], ny(2027, 1, 3)) == 5.0
    doc = run(source([*d, date(2026, 12, 28)]), utc(2026, 12, 30))
    assert doc["errors"] == {}


def test_a_monday_report_in_a_holiday_week_is_no_missing_week():
    assert C.missing([date(2023, 6, 27), date(2023, 7, 3), date(2023, 7, 11)]) == []
    assert C.missing([date(2007, 12, 24), date(2007, 12, 31), date(2008, 1, 8)]) == []
    assert C.missing([date(2023, 6, 27), date(2023, 7, 11)]) == [date(2023, 7, 4)]


def test_the_report_holds_counts_and_dates_only(lake):
    run(source([date(2018, 12, 24), date(2026, 8, 4), date(2026, 8, 18)]))
    text = (lake / "reports/cftc_cot/latest.md").read_text()
    line = next(x for x in text.splitlines() if x.startswith(f"| {GOLD} "))
    gone = len(C.missing([date(2018, 12, 24), date(2026, 8, 4), date(2026, 8, 18)]))
    assert line == f"| {GOLD} | gold | 2018-12-24 | 2026-08-18 | 3 | {gone} | 0 | 1 | 0 |"
    assert next(x for x in text.splitlines() if x.startswith("- 2026-08-11: ")).count(", ") == 13
    assert "only the CFTC's plan" in text and "50 USD from then on" in text
    assert "open_interest" not in text


# ---------------------------------------------------------------- the request, the map, the job table

def test_the_request_asks_for_the_codes_and_every_field():
    for rep in C.DATASETS:
        q = parse_qs(urlparse(C.url(rep)).query)
        assert {*C.POSITIONS[rep].values(), *C.TRADERS[rep].values(), ":updated_at"} <= set(q["$select"][0].split(","))
        assert all(f"'{c}'" in q["$where"][0] for c in C.codes(rep))
    assert "13874%2B" in C.url("tff")                       # a bare + would be read as a blank


def test_the_client_name_is_neutral(monkeypatch):
    seen = []

    class Answer:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"[]"

    def opener(req, timeout=0):
        seen.append(req)
        if len(seen) == 1:
            raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, None)
        return Answer()

    monkeypatch.setattr(urllib.request, "urlopen", opener)
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    assert C.get(C.url("tff")) == [] and len(seen) == 2
    ua = seen[1].get_header("User-agent")
    assert not any(x in ua.lower() for x in ("pythia", "sensei", "github", "@", "http"))


def test_the_columns_and_the_markets():
    for rep in C.DATASETS:
        assert len(set(C.POSITIONS[rep].values())) == len(C.POSITIONS[rep]) == (15 if rep == "tff" else 14)
        assert len(set(C.TRADERS[rep].values())) == len(C.TRADERS[rep]) == (13 if rep == "tff" else 12)
    assert len(C.MARKETS) == 14 and MICRO_GOLD not in C.MARKETS
    assert all(m[2] - timedelta(days=m[2].weekday()) == m[2] - timedelta(days=1) for m in C.MARKETS.values())


def test_the_job_the_dataset_and_the_feed():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-cftc-cot"]
    assert job["command"] == "python -m lab.collect.cftc_cot" and job["schedule"] == "10 21 * * 1-5"
    assert job["kind"] == "lab" and "heavy" not in job["locks"] and job["enabled"]
    f = next(f for f in t.feeds if f["name"] == "cftc-cot")
    assert (f["status"], f["job"], f["max_gaps"]) == ("free/cftc_cot/health.json", "free-cftc-cot", 0)
    assert f["max_age_s"] == 15 * 86400
    ds = next(d for d in t.datasets if d["name"] == "cftc-cot")
    assert ds["path"] == "free/cftc_cot" and ds["max_age_h"] > 72                   # over a weekend
