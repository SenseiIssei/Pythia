"""Hyperliquid's daily candles as a job (lab.collect.hl_perps_1d, results/hl_perps_1d_job_prereg.md) on stored text
answers with made-up values in the source's format, no network: the first run, the daily run, a delisted perp, a 429, a
changed old candle, an empty answer, one failing perp, the feed row, the report, the job table.

Run from research/lab:  python -m pytest tests/test_hl_perps_1d.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from lab import report
from lab.collect import hl_perps_1d as C
from lab.collect import pit
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
RUN = datetime(2026, 12, 25, 1, 2, tzinfo=timezone.utc)
D = date(2026, 12, 24)                                       # yesterday at RUN
PRICE = "71234.5"                                            # must show up in no report, health file or log
META = """{"universe": [
 {"szDecimals": 5, "name": "BTC", "maxLeverage": 40, "marginTableId": 56},
 {"szDecimals": 1, "name": "OLD", "maxLeverage": 3, "marginTableId": 3, "isDelisted": true},
 {"szDecimals": 0, "name": "kPEPE", "maxLeverage": 10, "marginTableId": 52}],
 "marginTables": [], "collateralToken": 0}"""
CANDLE = '{"t":%d,"T":%d,"s":"%s","i":"1d","o":"%s","c":"%s","h":"%s","l":"%s","v":"%s","n":7}'


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


def span(a: date, b: date) -> list[date]:
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


class Venue:
    """The info endpoint behind a clock of its own, answering with text. `days` holds each perp's days, the open one
    included; `close` other closes by (perp, day); `text` a perp's whole answer; `fail` the errors of the next candle
    requests (None: normally); `broken` perps that always answer HTTP 500."""

    def __init__(self, now: datetime = RUN):
        self.t = now.timestamp()
        self.meta = META
        self.days = {"BTC": span(date(2026, 12, 1), date(2027, 1, 31)), "OLD": span(date(2024, 5, 1), date(2024, 5, 9)),
                     "kPEPE": span(date(2026, 12, 10), date(2027, 1, 31))}
        self.close: dict[tuple[str, date], str] = {}
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.broken: set[str] = set()
        self.asked: list[tuple[str, date]] = []
        self.at: list[float] = []
        self.slept: list[float] = []

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        assert req.full_url == C.API and req.get_method() == "POST"
        assert req.get_header("User-agent") == "daily-candle-collector/1.0"
        self.at.append(self.t)
        body = json.loads(req.data)
        if body == {"type": "meta"}:
            return io.BytesIO(self.meta.encode())
        q = body["req"]
        assert body["type"] == "candleSnapshot" and q["interval"] == "1d"
        self.asked.append((q["coin"], pit.day_of(q["startTime"] * 1000)))
        f = self.fail.pop(0) if self.fail else (500, {}) if q["coin"] in self.broken else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        return io.BytesIO(self.answer(q).encode())

    def answer(self, q: dict) -> str:
        coin = q["coin"]
        if coin in self.text:
            return self.text[coin]
        out = []
        for d in self.days[coin]:
            t = pit.us_of(d) // 1000
            if t + C.DAY_MS > q["startTime"] and t <= q["endTime"]:
                out.append(CANDLE % (t, t + C.DAY_MS - 1, coin, PRICE, self.close.get((coin, d), PRICE), PRICE, PRICE,
                                     "12.0"))
        return "[" + ",".join(out) + "]"


def run(v: Venue, at: datetime | None = None) -> tuple[int, dict]:
    """main() at a time, and health.json after it."""
    if at is not None:
        v.t = at.timestamp()
    v.asked.clear()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pit, "now_us", lambda: int(v.t * 1e6))
        code = C.main([], C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t))
    return code, json.loads((pit.FREE / "hl_perps_1d/health.json").read_text())


def days(coin: str) -> list[date]:
    return sorted(pit.day_of(t) for c, t in C.stored().select("coin", "ts_us").iter_rows() if c == coin)


def latest() -> dict:
    return json.loads((report.REPORTS / "hl_perps_1d/latest.json").read_text())


# ---------------------------------------------------------------- first and daily run

def test_the_first_run_stores_every_closed_day_of_live_and_delisted_perps():
    v = Venue()
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert v.asked == [("BTC", date(2023, 1, 1)), ("kPEPE", date(2023, 1, 1)), ("OLD", date(2023, 1, 1))]
    assert days("BTC") == span(date(2026, 12, 1), D) and days("kPEPE") == span(date(2026, 12, 10), D)   # no open day
    assert days("OLD") == span(date(2024, 5, 1), date(2024, 5, 9))
    assert min(b - a for a, b in zip(v.at, v.at[1:])) >= C.PACE_S
    df = C.stored()
    live = df.filter(df["ts_us"] == pit.us_of(D))
    assert live["backfilled"].to_list() == [False, False] and (live["known_us"] == live["collected_us"]).all()
    old = df.filter(df["ts_us"] < pit.us_of(D))
    assert old["backfilled"].all() and (old["known_us"] == old["ts_us"] + C.DAY_US).all()
    h = doc["tables"]["candles"]
    assert (h["live"], h["live_have"], h["gaps"], h["last_ts_us"]) == (2, 2, 0, pit.us_of(D)) and h["schema_ok"]
    meta = json.loads((pit.FREE / "hl_perps_1d/meta.json").read_text())                # the studies' format
    assert meta["perps"][1] == {"coin": "OLD", "delisted": True} and meta["at_us"] > 0


def test_the_daily_run_asks_only_from_three_days_before_the_newest_stored_day():
    v = Venue()
    run(v)
    before = C.stored()
    code, doc = run(v, RUN + timedelta(days=1))
    assert code == 0 and doc["errors"] == {}
    assert sorted(v.asked) == [("BTC", date(2026, 12, 21)), ("OLD", date(2024, 5, 6)), ("kPEPE", date(2026, 12, 21))]
    assert C.stored().height == before.height + 2 and days("BTC")[-1] == date(2026, 12, 25)
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height   # nothing rewritten
    assert not pit.path("hl_perps_1d", "changed").exists()


def test_missed_days_are_read_later_and_a_second_run_adds_nothing():
    v = Venue()
    run(v)
    run(v, RUN + timedelta(days=9))
    assert days("BTC") == span(date(2026, 12, 1), date(2027, 1, 2))
    n = C.stored().height
    run(v)
    assert C.stored().height == n


def test_a_perp_delisted_later_keeps_its_days_and_leaves_the_rule():
    v = Venue()
    run(v)
    v.meta = META.replace('"name": "kPEPE"', '"isDelisted": true, "name": "kPEPE"')
    v.days["kPEPE"] = span(date(2026, 12, 10), D)
    _, doc = run(v, RUN + timedelta(days=3))
    assert doc["errors"] == {} and doc["tables"]["candles"]["live"] == 1
    assert days("kPEPE")[-1] == D
    row = next(r for r in latest()["perps"] if r["perp"] == "kPEPE")
    assert (row["state"], row["first"], row["last"], row["missing"]) == ("delisted", "2026-12-10", "2026-12-24", 0)


# ---------------------------------------------------------------- failures

def test_a_429_waits_retry_after_and_asks_again():
    v = Venue()
    v.fail = [(429, {"Retry-After": "90"}), (429, {})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and [c for c, _ in v.asked] == ["BTC"] * 3 + ["kPEPE", "OLD"]
    assert 90.0 in v.slept and 60.0 in v.slept


def test_the_third_429_stops_the_run_and_the_next_one_starts_with_the_rest():
    v = Venue()
    v.fail = [None, (429, {}), (429, {}), (429, {})]
    code, doc = run(v)
    assert code == 0 and "number 3" in doc["notes"]["stopped"] and "2 of 3 perps not read" in doc["notes"]["stopped"]
    assert doc["errors"]["candles"].startswith("2026-12-24 1 of 2 live perps (under 95 %); HTTP 429")
    assert days("BTC") and not days("kPEPE")                                  # what was read is stored
    _, doc = run(v, RUN + timedelta(hours=1))
    assert v.asked[0] == ("kPEPE", date(2023, 1, 1)) and doc["errors"] == {}


@pytest.mark.parametrize("err", [(403, {}), (429, {"Retry-After": "3600"})])
def test_a_block_stops_at_once(err):
    v = Venue()
    v.fail = [err]
    code, doc = run(v)
    assert code == 1 and len(v.asked) == 1 and "stopped" in doc["notes"]


def test_the_run_ends_itself(monkeypatch):
    monkeypatch.setattr(C, "RUN_MAX_S", 2 * C.PACE_S + 1)
    v = Venue()
    _, doc = run(v)
    assert "minutes are up" in doc["notes"]["stopped"] and len(v.asked) == 2


def test_one_failing_perp_does_not_stop_the_others():
    v = Venue()
    v.broken = {"BTC"}
    code, doc = run(v)
    assert code == 0 and doc["notes"]["failed"].startswith("1 perps, BTC HTTPError")
    assert [c for c, _ in v.asked] == ["BTC"] * 3 + ["kPEPE", "OLD"] and days("kPEPE") and days("OLD")
    assert doc["errors"]["candles"] == "2026-12-24 1 of 2 live perps (under 95 %)"


@pytest.mark.parametrize("text", ["null", '{"error": "x"}', '[{"t": 1, "s": "BTC"}]',
                                  "[" + CANDLE % (0, 1, "ETH", *[PRICE] * 5) + "]",
                                  "[" + CANDLE % (3_600_000, 1, "BTC", *[PRICE] * 5) + "]",
                                  "[" + CANDLE % (0, 1, "BTC", PRICE, "x" + PRICE, *[PRICE] * 3) + "]",
                                  "[" + CANDLE % (0, 1, "BTC", PRICE, "NaN", *[PRICE] * 3) + "]"])
def test_an_answer_in_another_form_stores_nothing_and_shows_no_value(text):
    v = Venue()
    v.text["BTC"] = text
    _, doc = run(v)
    assert "BTC ValueError" in doc["notes"]["failed"] and PRICE not in json.dumps(doc) and not days("BTC")


def test_an_empty_answer_is_a_note_and_the_rule_sees_the_perp():
    v = Venue()
    v.text["kPEPE"] = "[]"
    code, doc = run(v)
    assert code == 0 and doc["notes"]["empty"] == "no closed day in the answer of 1 perps: kPEPE"
    assert doc["errors"]["candles"].startswith("2026-12-24 1 of 2 live perps")
    assert latest()["without_candles"] == ["kPEPE"] and latest()["without_yesterday"] == ["kPEPE"]
    del v.text["kPEPE"]
    run(v, RUN + timedelta(days=1))
    assert days("kPEPE")[0] == date(2026, 12, 10)                             # its whole history, asked again


@pytest.mark.parametrize("meta", ["{}", '{"universe": []}', '{"universe": [{"name": "BTC"}]}'])
def test_a_list_cut_short_is_refused(meta):
    v = Venue()
    run(v)
    v.meta = meta
    code, doc = run(v, RUN + timedelta(days=1))
    assert code == 1 and "refused" in doc["errors"]["meta"] and v.asked == []
    assert len(C.last_list()) == 3 and doc["tables"]["candles"]["live"] == 2       # judged on the last good list


# ---------------------------------------------------------------- a changed old candle

def test_a_changed_candle_is_reported_and_the_stored_one_stays(capsys):
    v = Venue()
    run(v)
    before = C.stored()
    v.close["BTC", D] = "70000.0"
    _, doc = run(v, RUN + timedelta(days=1))
    assert doc["errors"] == {} and doc["notes"]["changed"].startswith("the source now gives 1 stored candles")
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height
    ch = C.stored("changed")
    assert ch.select("coin", "ts_us", "close").rows() == [("BTC", pit.us_of(D), 70000.0)]
    assert latest()["changed"] == [{"perp": "BTC", "day": "2026-12-24", "seen": "2026-12-26", "fields": "close"}]
    _, doc = run(v, RUN + timedelta(days=2))                                       # the same change once
    assert C.stored("changed").height == 1 and "notes" not in doc
    del v.close["BTC", D]
    run(v, RUN + timedelta(days=3))
    assert C.stored("changed").height == 2 and latest()["changed"][0]["fields"] == "back to the stored values"
    assert next(r for r in latest()["perps"] if r["perp"] == "BTC")["changed"] == 1


# ---------------------------------------------------------------- the rule, the report, the other calls

def test_a_day_most_perps_lack_is_a_gap_for_a_week():
    v = Venue()
    for c in ("BTC", "kPEPE"):
        v.days[c].remove(date(2026, 12, 20))
    _, doc = run(v)
    assert doc["errors"] == {} and doc["tables"]["candles"]["gaps"] == 1


def test_the_report_has_counts_and_dates_and_no_price(capsys):
    v = Venue()
    for d in (12, 13, 14, 20):
        v.days["BTC"].remove(date(2026, 12, d))
    v.close["OLD", date(2024, 5, 9)] = "1.5"
    run(v)
    md = (report.REPORTS / "hl_perps_1d/latest.md").read_text()
    assert "2 of 2 live perps have the candle of 2026-12-24; 4 missing days in 1 perps, 0 changed candles." in md
    assert "| BTC | live | 2026-12-01 | 2026-12-24 | 4 | 2026-12-12 to 2026-12-14; 2026-12-20 |" in md
    assert "| OLD | 2024-05-01 | 2024-05-09 | 9 |" in md and "| perps delisted | 1 |" in md
    said = capsys.readouterr().out + md + json.dumps(latest()) + (pit.FREE / "hl_perps_1d/health.json").read_text()
    assert "71234" not in said and latest()["status"] == "ok"


def test_the_report_alone_reads_only_the_lake():
    run(Venue())
    (report.REPORTS / "hl_perps_1d/latest.json").unlink()
    assert C.main(["report"]) == 0 and latest()["live"] == 2


def test_a_dry_run_and_single_perps_leave_the_jobs_files():
    v = Venue()
    api = C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t)
    now = int(v.t * 1e6)
    doc = C.run(dry=True, fetch=api, now=now)
    assert doc["errors"] == {} and doc["read"] == 3 and not pit.FREE.exists() and not report.REPORTS.exists()
    doc = C.run(fetch=api, now=now, coins=["kPEPE"])
    assert doc["parts"] == 2 and days("kPEPE") and not days("BTC") and not report.REPORTS.exists()
    assert [p.name for p in (pit.FREE / "hl_perps_1d").iterdir()] == ["candles.parquet"]


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hl-perps-1d")
    assert feed["status"] == "free/hl_perps_1d/health.json" and feed["max_gaps"] == 0
    t.data = lake
    v = Venue()
    p = pit.FREE / "hl_perps_1d/health.json"

    def at(when: str) -> None:
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": when}))

    run(v)
    at("2026-12-25T01:12:00Z")
    assert jobs.feed_check(t, feed, RUN + timedelta(hours=24, seconds=C.RUN_MAX_S))[1]    # until the next run is over
    assert not jobs.feed_check(t, feed, RUN + timedelta(hours=27))[1]                     # a missed one is red
    v.text["kPEPE"] = "[]"
    run(v, RUN + timedelta(days=1))
    at("2026-12-26T01:12:00Z")
    _, ok, why = jobs.feed_check(t, feed, RUN + timedelta(days=1, hours=1))
    assert not ok and "1 of 2 live perps" in why


def test_the_job_meets_no_other_hyperliquid_job_and_the_table_is_complete():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-hl-perps-1d"]
    assert job["command"] == "python -m lab.collect.hl_perps_1d" and job["enabled"] and not job.get("env_file")
    assert "heavy" not in job["locks"] and C.RUN_MAX_S < jobs.parse_duration("45m")
    day = datetime(2026, 12, 25, tzinfo=timezone.utc)
    assert job["cron"].next_after(day) == RUN
    for name in ("free-hyperliquid", "free-hip3", "free-hl-leaders", "free-hl-candles", "free-hlp", "free-perps-all",
                 "hl-live-watch", "hl-live-send", "hlp-live", "paper-hlp", "paper-upbit-fade", "paper-m4-hl-small",
                 "paper-m4-hl-5x5"):
        if t.jobs[name].get("cron"):                                  # none starts in the 13 minutes the run takes
            assert not RUN - timedelta(minutes=2) <= t.jobs[name]["cron"].next_after(RUN - timedelta(minutes=3)) \
                <= RUN + timedelta(minutes=12), name
    ds = next(d for d in t.datasets if d["name"] == "hl-perps-1d")
    assert ds["path"] == "free/hl_perps_1d" and not ds.get("retention_days")
