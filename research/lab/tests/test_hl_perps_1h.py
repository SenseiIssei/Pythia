"""Hyperliquid's hourly candles as a job (lab.collect.hl_perps_1h, results/hl_perps_1h_job_prereg.md) on stored text
answers with made-up values in the source's format, no network: the first run and its pace, a cut run and the next one,
the overlap, a changed candle, a 429, a delisted perp, hours without trades, a missed hour, the feed row, the report, the
job table.

Run from research/lab:  python -m pytest tests/test_hl_perps_1h.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import hl_perps_1h as C
from lab.collect import pit
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
H = timedelta(hours=1)


def at(day: int, hour: int = 0, minute: int = 0, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


RUN = at(27, 1, 55)                                          # yesterday is 2026-12-26
PRICE = "71234.5"                                            # must show up in no report, health file or log
META = """{"universe": [
 {"szDecimals": 5, "name": "BTC", "maxLeverage": 40, "marginTableId": 56},
 {"szDecimals": 1, "name": "OLD", "maxLeverage": 3, "marginTableId": 3, "isDelisted": true},
 {"szDecimals": 0, "name": "kPEPE", "maxLeverage": 10, "marginTableId": 52}],
 "marginTables": [], "collateralToken": 0}"""
CANDLE = '{"t":%d,"T":%d,"s":"%s","i":"1h","o":"%s","c":"%s","h":"%s","l":"%s","v":"%s","n":%d}'


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


def us(t: datetime) -> int:
    return int(t.timestamp()) * 1_000_000


def span(a: datetime, b: datetime) -> list[datetime]:
    return [a + i * H for i in range(int((b - a) / H) + 1)]


class Venue:
    """The info endpoint behind a clock of its own, answering with text, the newest `kept` candles of a perp. `hours`
    holds each perp's hours, the open one included; `flat` those without trades (volume 0); `close` other closes by
    (perp, hour); `text` a perp's whole answer; `fail` the errors of the next candle requests (None: normally)."""

    def __init__(self, now: datetime = RUN):
        self.t = now.timestamp()
        self.kept = C.KEPT
        self.meta = META
        self.hours = {"BTC": span(at(20), at(31)), "OLD": span(at(1, month=5), at(2, month=5)),
                      "kPEPE": span(at(25, 7), at(31))}
        self.flat: set[tuple[str, datetime]] = set()
        self.close: dict[tuple[str, datetime], str] = {}
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.asked: list[tuple[str, datetime]] = []
        self.sent: list[tuple[float, int]] = []              # (time, weight) of every request
        self.slept: list[float] = []

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        assert req.full_url == C.D.API and req.get_method() == "POST"
        body = json.loads(req.data)
        self.sent.append((self.t, 20))
        if body == {"type": "meta"}:
            return io.BytesIO(self.meta.encode())
        q = body["req"]
        assert body["type"] == "candleSnapshot" and q["interval"] == "1h"
        self.asked.append((q["coin"], datetime.fromtimestamp(q["startTime"] / 1000, timezone.utc)))
        f = self.fail.pop(0) if self.fail else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        text = self.text.get(q["coin"]) or self.answer(q)
        self.sent[-1] = (self.t, 20 + -(-text.count('"t"') // 60))
        return io.BytesIO(text.encode())

    def answer(self, q: dict) -> str:
        coin, out = q["coin"], []
        for h in self.hours[coin]:
            t = us(h) // 1000
            if q["startTime"] <= t <= q["endTime"]:
                p = self.close.get((coin, h), PRICE)
                quiet = (coin, h) in self.flat
                out.append(CANDLE % (t, t + C.HOUR_MS - 1, coin, PRICE, p, PRICE, PRICE, "0.0" if quiet else "12.0",
                                     0 if quiet else 7))
        return "[" + ",".join(out[-self.kept:]) + "]"


def run(v: Venue, when: datetime | None = None, args: list[str] | None = None) -> tuple[int, dict]:
    """main() at a time, and health.json after it."""
    if when is not None:
        v.t = when.timestamp()
    v.asked.clear()
    v.sent.clear()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pit, "now_us", lambda: int(v.t * 1e6))
        code = C.main(args or [], C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t))
    p = pit.FREE / "hl_perps_1h/health.json"
    return code, json.loads(p.read_text()) if p.exists() else {}


def hours(coin: str, table: str = "candles") -> list[datetime]:
    return sorted(datetime.fromtimestamp(t / 1e6, timezone.utc)
                  for c, t in C.stored(table).select("coin", "ts_us").iter_rows() if c == coin)


def latest() -> dict:
    return json.loads((report.REPORTS / "hl_perps_1h/latest.json").read_text())


def perp(coin: str) -> dict:
    return next(r for r in latest()["perps"] if r["perp"] == coin)


def drop(coin: str, *lost: datetime) -> None:
    """Take hours out of the stored candles, as a run that missed them would leave them."""
    df = C.stored()
    df.filter(~((pl.col("coin") == coin) & pl.col("ts_us").is_in([us(h) for h in lost]))).write_parquet(
        pit.path("hl_perps_1h", "candles"))


# ---------------------------------------------------------------- first run, pace, resume

def test_the_first_run_stores_every_closed_hour_live_perps_first():
    v = Venue()
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    first = datetime(2023, 1, 1, tzinfo=timezone.utc)
    assert v.asked == [("BTC", first), ("kPEPE", first), ("OLD", first)]
    assert hours("BTC") == span(at(20), at(27)) and hours("kPEPE") == span(at(25, 7), at(27))       # 01:00 is open
    assert hours("OLD") == span(at(1, month=5), at(2, month=5))
    df = C.stored()
    live = df.filter(pl.col("ts_us") == us(at(26, 23)))
    assert live["backfilled"].to_list() == [False, False] and (live["known_us"] == live["collected_us"]).all()
    old = df.filter(pl.col("ts_us") < us(at(24)))
    assert old["backfilled"].all() and (old["known_us"] == old["ts_us"] + C.HOUR_US).all()
    h = doc["tables"]["candles"]
    assert (h["live"], h["live_have"], h["gaps"], h["missed_hours"], h["empty_hours"], h["waiting"]) == (2, 2, 0, 0, 0, 0)
    assert h["last_ts_us"] == us(at(26, 23)) and h["schema_ok"]
    assert not pit.path("hl_perps_1h", "changed").exists() and not pit.path("hl_perps_1h", "empty").exists()


def worst_minute(sent: list[tuple[float, int]]) -> int:
    return max(sum(w for t, w in sent if a <= t < a + 60) for a, _ in sent)


def test_the_pace_stays_under_a_third_of_the_venues_weight():
    names = [f"C{i}" for i in range(12)]
    v = Venue()
    v.meta = json.dumps({"universe": [{"name": n} for n in names]})
    v.hours = {n: span(at(27, 1) - 5200 * H, at(27, 1)) if i % 3 else span(at(26), at(27, 1))
               for i, n in enumerate(names)}
    v.fail = [None, (500, {}), (500, {}), None, None, (503, {})]                    # a repeated request weighs too
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and max(w for _, w in v.sent) == 104
    assert 250 < worst_minute(v.sent) <= 400
    assert len(hours("C1")) == C.KEPT - 1                                           # the cap, less the open hour
    v.hours = {n: [*h, *span(at(27, 2), at(28, 1))] for n, h in v.hours.items()}
    run(v, RUN + 24 * H)
    assert max(w for _, w in v.sent) == 21 and worst_minute(v.sent) <= 400


def test_the_first_run_of_the_whole_venue_fits_the_job():
    full, day = (20 + 235 * w for w in (104, 21))
    assert full / C.WEIGHT_MIN * 60 < 0.8 * C.RUN_MAX_S and day / C.WEIGHT_MIN < 20
    assert at(27, 1, 55) + timedelta(seconds=C.RUN_MAX_S) < at(27, 4)


def test_a_cut_run_keeps_what_it_read_and_the_next_one_starts_with_the_rest(monkeypatch):
    v = Venue()
    with monkeypatch.context() as m:
        m.setattr(C, "RUN_MAX_S", 8)
        code, doc = run(v)
    assert code == 0 and "2 of 3 perps not read" in doc["notes"]["stopped"] and "minutes are up" in doc["notes"]["stopped"]
    assert doc["errors"]["candles"].startswith("2026-12-26 whole for 1 of 2 live perps (under 95 %)")
    assert hours("BTC") and not hours("kPEPE")
    before = C.stored()
    _, doc = run(v, RUN + 24 * H)
    first = datetime(2023, 1, 1, tzinfo=timezone.utc)
    assert v.asked == [("kPEPE", first), ("BTC", at(26, 18)), ("OLD", first)] and doc["errors"] == {}
    assert hours("BTC") == span(at(20), at(28)) and hours("kPEPE")[0] == at(25, 7) and hours("OLD")
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height


def test_a_killed_run_has_stored_its_batches(monkeypatch):
    monkeypatch.setattr(C, "BATCH", 1)
    v = Venue()
    real = v.answer

    def killed(q):
        if q["coin"] == "kPEPE":
            assert hours("BTC")                                                     # on disk before the next request
            raise KeyboardInterrupt
        return real(q)

    v.answer = killed
    with pytest.raises(KeyboardInterrupt):
        run(v)
    v.answer = real
    _, doc = run(v)
    assert v.asked[0][0] == "kPEPE" and doc["errors"] == {}


# ---------------------------------------------------------------- the daily run

def test_the_daily_run_asks_from_six_hours_before_the_newest_stored_hour():
    v = Venue()
    run(v)
    before = C.stored()
    code, doc = run(v, RUN + 24 * H)
    assert code == 0 and doc["errors"] == {}
    assert sorted(v.asked) == [("BTC", at(26, 18)), ("OLD", at(1, 18, month=5)), ("kPEPE", at(26, 18))]
    df = C.stored()
    assert df.height == before.height + 48 and df.select("coin", "ts_us").is_unique().all()
    assert df.join(before, on=before.columns, how="semi").height == before.height       # nothing rewritten
    assert not df.filter(pl.col("collected_us") > us(RUN + H))["backfilled"].any()
    run(v)
    assert C.stored().height == df.height                                               # a second run adds nothing


def test_a_changed_candle_is_reported_and_the_stored_one_stays():
    v = Venue()
    run(v)
    before = C.stored()
    v.close["BTC", at(26, 23)] = "70000.0"
    _, doc = run(v, RUN + 24 * H)
    assert doc["errors"] == {} and doc["notes"]["changed"].startswith("the source now gives 1 stored candles")
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height
    assert C.stored("changed").select("coin", "ts_us", "close").rows() == [("BTC", us(at(26, 23)), 70000.0)]
    assert latest()["changed"] == [{"perp": "BTC", "hour": "2026-12-26 23:00", "seen": "2026-12-28", "fields": "close"}]
    _, doc = run(v)                                                                     # not read again: no news
    assert C.stored("changed").height == 1 and "notes" not in doc and perp("BTC")["changed"] == 1


def test_the_same_change_is_written_once_and_a_way_back_too():
    v = Venue()
    run(v)
    v.close["BTC", at(26, 23)] = "70000.0"
    run(v, RUN + timedelta(minutes=1))
    run(v, RUN + timedelta(minutes=2))
    assert C.stored("changed").height == 1
    v.close.clear()
    run(v, RUN + timedelta(minutes=3))
    assert C.stored("changed").height == 2 and latest()["changed"][0]["fields"] == "back to the stored values"


def test_a_perp_delisted_later_keeps_its_hours_and_leaves_the_rule():
    v = Venue()
    run(v)
    v.meta = META.replace('"name": "kPEPE"', '"isDelisted": true, "name": "kPEPE"')
    v.hours["kPEPE"] = span(at(25, 7), at(27, 5))
    _, doc = run(v, RUN + 48 * H)
    assert doc["errors"] == {} and doc["tables"]["candles"]["live"] == 1 and doc["tables"]["candles"]["waiting"] == 0
    row = perp("kPEPE")
    assert (row["state"], row["first"], row["last"], row["missed"]) == ("delisted", "2026-12-25 07:00",
                                                                       "2026-12-27 05:00", 0)
    v.hours["OLD"] = []                                                     # and one the venue no longer serves
    _, doc = run(v)
    assert doc["errors"] == {} and "1 perps: OLD" in doc["notes"]["empty"] and len(hours("OLD")) == 25


# ---------------------------------------------------------------- failures

def test_a_429_waits_retry_after_and_the_third_one_stops_the_run():
    v = Venue()
    v.fail = [(429, {"Retry-After": "90"}), (429, {})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and [c for c, _ in v.asked] == ["BTC"] * 3 + ["kPEPE", "OLD"]
    assert 90.0 in v.slept and 60.0 in v.slept
    v.fail = [(429, {})] * 3
    code, doc = run(v, RUN + 24 * H)
    assert code == 1 and "number 3" in doc["notes"]["stopped"] and "3 of 3 perps not read" in doc["notes"]["stopped"]
    assert "whole for 0 of 2 live perps" in doc["errors"]["candles"]
    _, doc = run(v, RUN + 25 * H)
    assert doc["errors"] == {} and hours("BTC") == span(at(20), at(28, 1))


def test_one_failing_perp_does_not_stop_the_others():
    v = Venue()
    v.fail = [(500, {})] * 3
    code, doc = run(v)
    assert code == 0 and doc["notes"]["failed"].startswith("1 perps, BTC HTTPError") and hours("kPEPE") and hours("OLD")


@pytest.mark.parametrize("text", ["null", '{"error": "x"}', '[{"t": 1, "s": "BTC"}]',
                                  "[" + CANDLE % (0, 1, "ETH", *[PRICE] * 5, 1) + "]",
                                  "[" + CANDLE % (60_000, 1, "BTC", *[PRICE] * 5, 1) + "]",
                                  "[" + CANDLE % (0, 1, "BTC", PRICE, "x" + PRICE, *[PRICE] * 3, 1) + "]"])
def test_an_answer_in_another_form_stores_nothing_and_shows_no_value(text):
    v = Venue()
    v.text["BTC"] = text
    _, doc = run(v)
    assert "BTC ValueError" in doc["notes"]["failed"] and PRICE not in json.dumps(doc) and not hours("BTC")


def test_a_list_cut_short_is_refused():
    v = Venue()
    run(v)
    v.meta = '{"universe": [{"name": "BTC"}]}'
    code, doc = run(v, RUN + 24 * H)
    assert code == 1 and "refused" in doc["errors"]["meta"] and v.asked == [] and len(C.last_list()) == 3


# ---------------------------------------------------------------- hours without trades, missed hours

def test_an_hour_without_trades_waits_and_comes_with_the_next_trade():
    """What the venue does: no candle until the next trade, then one with volume 0."""
    v = Venue()
    all_hours = v.hours["kPEPE"]
    v.hours["kPEPE"] = [h for h in all_hours if h < at(26, 22)]
    _, doc = run(v)
    assert doc["errors"] == {"candles": "2026-12-26 whole for 1 of 2 live perps (under 95 %), 1 of the others answered "
                                        "without a newer candle"}
    assert doc["tables"]["candles"]["waiting"] == 1 and doc["tables"]["candles"]["missed_hours"] == 0
    assert perp("kPEPE")["waiting"] == 3 and hours("kPEPE", "empty") == []             # 22:00, 23:00, 00:00
    v.hours["kPEPE"] = all_hours
    v.flat = {("kPEPE", h) for h in span(at(26, 22), at(27, 4))}
    _, doc = run(v, RUN + 24 * H)
    assert doc["errors"] == {} and hours("kPEPE") == span(at(25, 7), at(28))
    assert C.stored().filter((pl.col("coin") == "kPEPE") & (pl.col("volume") == 0)).height == 7
    assert perp("kPEPE")["waiting"] == 0


def test_an_hour_the_venue_leaves_out_is_counted_apart_from_a_missed_one():
    v = Venue()
    gone = [at(26, 4), at(26, 5), at(27)]                                    # the last one before the open hour
    v.hours["BTC"] = [h for h in v.hours["BTC"] if h not in gone]
    _, doc = run(v)
    h = doc["tables"]["candles"]
    assert doc["errors"] == {} and (h["empty_hours"], h["missed_hours"], h["live_have"], h["gaps"]) == (3, 0, 2, 0)
    assert hours("BTC", "empty") == gone and (perp("BTC")["empty"], perp("BTC")["missed"]) == (3, 0)
    v.hours["BTC"] = sorted([*v.hours["BTC"], at(27)])                       # its candle comes after all
    _, doc = run(v, RUN + 24 * H)
    assert at(27) in hours("BTC") and doc["tables"]["candles"]["empty_hours"] == 2 and doc["errors"] == {}


def test_a_missed_hour_is_red_and_asked_again():
    v = Venue()
    run(v)
    drop("BTC", at(22, 3), at(22, 4))
    drop("OLD", at(1, 5, month=5))
    run(v, args=["report"])
    assert perp("BTC")["missed_hours"] == ["2026-12-22 03:00 to 2026-12-22 04:00"] and perp("OLD")["missed"] == 1
    assert latest()["status"] == "watch"
    v.fail = [(500, {})] * 9                                                 # no answer: stays missed, red
    _, doc = run(v)
    assert doc["errors"]["holes"] == "3 missed hours inside 2 perps: BTC, OLD" and doc["tables"]["candles"]["gaps"] == 2
    before = C.stored()
    _, doc = run(v)
    assert ("BTC", at(22, 2)) in v.asked and ("OLD", at(1, 4, month=5)) in v.asked
    assert doc["errors"] == {} and hours("BTC") == span(at(20), at(27)) and len(hours("OLD")) == 25
    assert C.stored().height == before.height + 3 and not pit.path("hl_perps_1h", "changed").exists()


def test_hours_the_venue_no_longer_has_stay_missed():
    v = Venue()
    run(v)
    v.kept = 30                                                              # a long outage: the cap cut them off
    _, doc = run(v, at(30, 1, 55))
    assert doc["errors"]["holes"].startswith("86 missed hours inside 2 perps")     # 27th 01:00 to 28th 19:00, each
    assert hours("BTC", "empty") == [] and doc["tables"]["candles"]["live_have"] == 2


def test_a_perp_listed_yesterday_is_expected_from_its_first_hour():
    v = Venue()
    v.hours["kPEPE"] = span(at(26, 14), at(31))
    assert run(v)[1]["errors"] == {}
    v2 = [{"coin": "BTC", "delisted": False}, {"coin": "NEW", "delisted": False}]
    lack, n = C.full_days(v2, C.stored(), C.stored("empty"), us(RUN))[us(at(26))]
    assert (lack, n) == (["NEW"], 2)                                         # one without any hour lacks the day


# ---------------------------------------------------------------- the report, the other calls

def test_the_report_has_counts_and_dates_and_no_price(capsys):
    v = Venue()
    v.close["OLD", at(1, 5, month=5)] = "1.5"
    run(v)
    drop("BTC", at(22, 3))
    run(v, args=["report"])
    md = (report.REPORTS / "hl_perps_1h/latest.md").read_text()
    assert "2 of 2 live perps have every hour of 2026-12-26; 1 missed hours in 1 perps, 0 hours without a candle" in md
    assert "| BTC | live | 2026-12-20 00:00 | 2026-12-27 00:00 | 1 | 2026-12-22 03:00 |" in md
    assert "| OLD | 2026-05-01 00:00 | 2026-05-02 00:00 | 25 |" in md and "| MB a day | 0.0" in md
    assert f"`{C.BACKUP_LINE}`" in md
    said = capsys.readouterr().out + md + json.dumps(latest()) + (pit.FREE / "hl_perps_1h/health.json").read_text()
    assert "71234" not in said and 0 < latest()["mb_a_day"] < 2


def test_a_day_of_the_whole_venue_is_far_under_2_mb():
    import random
    r = random.Random(1)
    n = 24 * 177                                                             # values without any pattern, the worst case
    df = pit.stamp(pl.DataFrame({"coin": [f"C{i % 177}" for i in range(n)],
                                 "ts_us": [us(at(26)) + i // 177 * C.HOUR_US for i in range(n)],
                                 **{c: [r.random() for _ in range(n)] for c in C.VALUES}}, schema=C.SCHEMA), us(RUN))
    pit.append("hl_perps_1h", "candles", df, ["coin", "ts_us"])
    assert C.mb_a_day(df, us(at(26))) < 0.3


def test_a_dry_run_of_two_perps_writes_nothing(capsys):
    v = Venue()
    code, _ = run(v, args=["--dry-run", "--coins", "kPEPE,OLD"])
    assert code == 0 and [c for c, _ in v.asked] == ["kPEPE", "OLD"]
    assert not pit.FREE.exists() and not report.REPORTS.exists() and "2 perps (1 delisted)" in capsys.readouterr().out
    run(v, args=["--coins", "kPEPE"])
    assert hours("kPEPE") and [p.name for p in (pit.FREE / "hl_perps_1h").iterdir()] == ["candles.parquet"]


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hl-perps-1h")
    assert feed["status"] == "free/hl_perps_1h/health.json" and feed["max_gaps"] == 0
    t.data = lake
    v = Venue()
    p = pit.FREE / "hl_perps_1h/health.json"

    def stamped(when: str) -> None:
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": when}))

    run(v)
    stamped("2026-12-27T02:12:00Z")
    assert jobs.feed_check(t, feed, RUN + timedelta(hours=24, seconds=C.RUN_MAX_S))[1]    # until the next run is over
    assert not jobs.feed_check(t, feed, at(28, 4, 1))[1]                                  # a missed one is red
    drop("BTC", at(22, 3))
    v.fail = [(500, {})] * 9
    run(v)
    stamped("2026-12-27T02:12:00Z")
    _, ok, why = jobs.feed_check(t, feed, at(27, 3))
    assert not ok and "1 missed hours inside 1 perps: BTC" in why


def test_the_job_its_slot_and_its_rows():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-hl-perps-1h"]
    assert job["command"] == "python -m lab.collect.hl_perps_1h" and job["enabled"] and not job.get("env_file")
    limit = jobs.parse_duration("2h")
    assert "heavy" not in job["locks"] and C.RUN_MAX_S < limit and job["cron"].next_after(at(27)) == RUN
    assert RUN + timedelta(seconds=limit) < at(27, 4)                        # the paper books, 04:00 to 06:30
    assert t.jobs["free-hl-perps-1d"]["cron"].next_after(at(27)) + timedelta(seconds=C.D.RUN_MAX_S) < RUN
    for name in ("free-hyperliquid", "free-hip3", "free-hl-leaders", "free-hl-candles", "free-hlp", "free-perps-all",
                 "hl-live-watch", "hl-live-send", "hlp-live", "paper-hlp", "paper-upbit-fade", "paper-m4-hl-small",
                 "paper-m4-hl-5x5"):
        if t.jobs[name].get("cron"):                                         # none starts in a normal day's 17 minutes
            assert not RUN - timedelta(minutes=2) <= t.jobs[name]["cron"].next_after(RUN - timedelta(minutes=3)) \
                <= RUN + timedelta(minutes=18), name
    ds = next(d for d in t.datasets if d["name"] == "hl-perps-1h")
    assert ds["path"] == "free/hl_perps_1h" and not ds.get("retention_days")
