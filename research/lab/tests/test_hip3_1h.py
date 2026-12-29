"""Hourly and daily candles of the HIP-3 markets as a job (lab.collect.hip3_1h, results/hip3_hours_job_prereg.md) on
invented answers in the source's format, no network: the market list from ctx.parquet, the first run, its pace, a cut run
and the next one, a changed candle, a 429, hours without trades, a venue that stands still, a missed hour, the feed row,
the report, the size, the job table.

Run from research/lab:  python -m pytest tests/test_hip3_1h.py
"""

from __future__ import annotations

import io
import json
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import hip3_1h as C
from lab.collect import pit
from lab.ops import jobs, trial_audit

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
H = timedelta(hours=1)
DAY = timedelta(days=1)
FIRST = datetime(2023, 1, 1, tzinfo=timezone.utc)
GOLD, TWIN, QUIET, OLD, SMALL = "xyz:GOLD", "io:GOLD", "para:TINY", "mkts:OLD", "xyz:SMALL"
PRICE = "71234.5"                                            # must show up in no report, health file or log
CANDLE = '{"t":%d,"T":%d,"s":"%s","i":"%s","o":"%s","c":"%s","h":"%s","l":"%s","v":"%s","n":%d}'


def at(day: int, hour: int = 0, minute: int = 0, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


RUN = at(27, 7, 2)                                           # yesterday is 2026-12-26


def us(t: datetime) -> int:
    return int(t.timestamp()) * 1_000_000


def span(a: datetime, b: datetime, step: timedelta = H) -> list[datetime]:
    return [a + i * step for i in range(int((b - a) / step) + 1)]


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


def ctx(volumes: dict[str, object], a: datetime = at(24), b: datetime = at(31), delisted: dict | None = None) -> None:
    """free/hip3/ctx.parquet: a row per market and hour from a to b, read at :25. A volume is a number (it rises by 1 USD an
    hour, so the market trades) or a function of the hour; None: no row."""
    rows = []
    for coin, v in volumes.items():
        for i, h in enumerate(span(a, b)):
            vol = v(h) if callable(v) else v + i
            if vol is not None:
                rows.append({"ts_us": us(h), "dex": coin.split(":")[0], "coin": coin, "day_ntl_vlm": float(vol),
                             "mark": float(PRICE), "delisted": h >= (delisted or {}).get(coin, b + DAY)})
    df = pl.DataFrame(rows).with_columns(collected_us=pl.col("ts_us") + 25 * 60_000_000, backfilled=False)
    p = pit.path("hip3", "ctx")
    p.parent.mkdir(parents=True, exist_ok=True)
    df.with_columns(known_us=pl.col("collected_us")).write_parquet(p)


class Venue:
    """The info endpoint behind a clock of its own, answering with text, the newest `kept` candles of a market. `hours` and
    `days` hold what each market has, the open one included; `flat` the hours without trades (volume 0); `close` other
    closes by (market, time); `text` a market's whole answer; `fail` the errors of the next requests (None: normally)."""

    def __init__(self, now: datetime = RUN):
        self.t, self.kept = now.timestamp(), C.H.KEPT
        self.hours = {GOLD: span(at(20), at(31)), TWIN: span(at(25, 7), at(31)), QUIET: span(at(22), at(31)),
                      OLD: span(at(1), at(20, 4))}
        self.days = {c: span(at(1, month=6), h[-1].replace(hour=0), DAY) for c, h in self.hours.items()}
        self.flat: set[tuple[str, datetime]] = set()
        self.close: dict[tuple[str, datetime], str] = {}
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.asked: list[tuple[str, str, datetime]] = []
        self.sent: list[tuple[float, int]] = []              # (time, weight) of every request
        self.slept: list[float] = []

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        assert req.full_url == C.D.API and req.get_method() == "POST" and "pythia" not in req.headers["User-agent"].lower()
        body = json.loads(req.data)
        q = body["req"]
        assert body["type"] == "candleSnapshot"
        self.asked.append((q["interval"], q["coin"], datetime.fromtimestamp(q["startTime"] / 1000, timezone.utc)))
        self.sent.append((self.t, 20))
        f = self.fail.pop(0) if self.fail else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        text = self.text.get(q["coin"]) or self.answer(q)
        self.sent[-1] = (self.t, 20 + -(-text.count('"t"') // 60))
        return io.BytesIO(text.encode())

    def answer(self, q: dict) -> str:
        coin, out, hourly = q["coin"], [], q["interval"] == "1h"
        for h in (self.hours if hourly else self.days)[coin]:
            t = us(h) // 1000
            if q["startTime"] <= t <= q["endTime"]:
                p, flat = self.close.get((coin, h), PRICE), (coin, h) in self.flat
                out.append(CANDLE % (t, t + 1, coin, q["interval"], PRICE, p, PRICE, PRICE, "0.0" if flat else "12.0",
                                     0 if flat else 7))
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
    p = pit.FREE / "hip3_1h/health.json"
    return code, json.loads(p.read_text()) if p.exists() else {}


def times(coin: str, table: str = "candles") -> list[datetime]:
    return sorted(datetime.fromtimestamp(t / 1e6, timezone.utc)
                  for c, t in C.stored(table).select("coin", "ts_us").iter_rows() if c == coin)


def latest() -> dict:
    return json.loads((report.REPORTS / "hip3_1h/latest.json").read_text())


def market(coin: str) -> dict:
    return next(r for r in latest()["markets"] if r["market"] == coin)


def four() -> Venue:
    """Three live markets and a delisted one over the bar, one under it."""
    ctx({GOLD: 5e6, TWIN: 2e6, QUIET: lambda h: 3e6 if h < at(25) else 100 + h.day * 24 + h.hour, OLD: 1e6, SMALL: 9e5},
        delisted={OLD: at(24, 5)})
    return Venue()


# ---------------------------------------------------------------- the markets

def test_the_list_is_every_market_that_ever_met_the_bar_and_only_what_was_known():
    four()
    got = C.markets(C.contexts(us(RUN)), [])
    assert [(m["coin"], m["dex"], m["delisted"]) for m in got] == [
        (TWIN, "io", False), (OLD, "mkts", True), (QUIET, "para", False), (GOLD, "xyz", False)]
    assert {m["since_us"] for m in got} == {us(at(24))}
    ctx({SMALL: lambda h: 1e6 if h == at(27, 7) else 5.0, GOLD: 1e6})
    assert [m["coin"] for m in C.markets(C.contexts(us(RUN)), [])] == [GOLD]             # 07:00 is read at 07:25
    assert [m["coin"] for m in C.markets(C.contexts(us(at(27, 7, 30))), [])] == [GOLD, SMALL]


def test_a_market_once_in_is_never_dropped():
    v = four()
    run(v)
    ctx({GOLD: 5e6, QUIET: 5.0, TWIN: lambda h: 5.0 if h < at(27, 12) else None})        # OLD is gone, TWIN goes silent
    _, doc = run(v, RUN + 2 * DAY)
    assert {c for _, c, _ in v.asked} == {GOLD, TWIN, QUIET, OLD} == {m["coin"] for m in C.last_list()}
    assert {m["coin"]: m["delisted"] for m in C.last_list()} == {GOLD: False, QUIET: False, TWIN: True, OLD: True}
    assert doc["tables"]["candles"]["live"] == 2 and {m["since_us"] for m in C.last_list()} == {us(at(24))}


def test_without_the_quotes_the_last_list_is_read_and_the_row_is_red():
    v = four()
    run(v)
    pit.path("hip3", "ctx").unlink()
    code, doc = run(v, RUN + DAY)
    assert code == 0 and "ctx.parquet" in doc["errors"]["markets"] and len(times(GOLD)) == 24 * 8 + 7
    assert len(C.last_list()) == 4


# ---------------------------------------------------------------- first run, pace, resume

def test_the_first_run_stores_every_closed_candle_live_markets_first_hours_before_days():
    v = four()
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert [(s, c) for s, c, _ in v.asked[:4]] == [("1h", TWIN), ("1h", QUIET), ("1h", GOLD), ("1h", OLD)]
    assert [s for s, _, _ in v.asked[4:]] == ["1d"] * 4 and {t for _, _, t in v.asked} == {FIRST}
    assert times(GOLD) == span(at(20), at(27, 6)) and times(TWIN) == span(at(25, 7), at(27, 6))       # 07:00 is open
    assert times(OLD) == span(at(1), at(20, 4)) and times(GOLD, "days") == span(at(1, month=6), at(26), DAY)
    df = C.stored()
    assert dict(df.select("coin", "dex").unique().iter_rows()) == {GOLD: "xyz", TWIN: "io", QUIET: "para", OLD: "mkts"}
    new = df.filter(pl.col("ts_us") == us(at(26, 23)))
    assert not new["backfilled"].any() and (new["known_us"] == new["collected_us"]).all()
    old = df.filter(pl.col("ts_us") < us(at(24)))
    assert old["backfilled"].all() and (old["known_us"] == old["ts_us"] + C.HOUR_US).all()
    d = C.stored("days").filter(pl.col("backfilled"))
    assert d.height and (d["known_us"] == d["ts_us"] + C.DAY_US).all()
    h = doc["tables"]["candles"]
    assert (h["live"], h["live_have"], h["quiet"], h["gaps"], h["missed_hours"], h["empty_hours"]) == (3, 3, 0, 0, 0, 0)
    assert h["last_ts_us"] == us(at(26, 23)) and h["schema_ok"]
    assert {p.name for p in (pit.FREE / "hip3_1h").iterdir()} == {"candles.parquet", "days.parquet", "meta.json",
                                                                 "health.json"}


def many(n: int, old: int) -> Venue:
    """n live markets with a day of candles, the first `old` of them with more hours than the venue keeps."""
    names = [f"xyz:C{i:03d}" for i in range(n)]
    ctx({c: 2e6 for c in names}, a=at(26))
    v = Venue()
    v.hours = {c: span(at(27, 7) - 5200 * H if i < old else at(25), at(27, 7)) for i, c in enumerate(names)}
    v.days = {c: span(at(1, month=6), at(27), DAY) for c in names}
    return v


def worst_minute(sent: list[tuple[float, int]]) -> int:
    return max(sum(w for t, w in sent if a <= t < a + 60) for a, _ in sent)


def test_the_pace_is_a_request_every_2_5_s_and_dear_answers_wait_longer():
    v = many(60, 12)
    v.fail = [None, (500, {}), None, (503, {})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and max(w for _, w in v.sent) == 104
    steps = [b - a for (a, _), (b, _) in zip(v.sent, v.sent[1:])]
    assert min(steps) >= 2.5 and any(abs(s - 2.5) < 1e-6 for s in steps)
    assert worst_minute(v.sent) <= 620
    dear = [b - a for (a, w), (b, _) in zip(v.sent, v.sent[1:]) if w == 104]
    assert min(dear) >= 104 * 60 / C.WEIGHT_MIN - 1e-3                                  # 290 a minute
    late = [x for x in v.sent if x[0] >= RUN.timestamp() + C.QUIET_S]
    assert not late or worst_minute(late) <= 400


def test_a_later_run_of_todays_markets_is_through_before_quarter_past():
    v = many(139, 0)
    run(v)
    v.hours = {c: [*h, *span(at(27, 8), at(28, 7))] for c, h in v.hours.items()}
    _, doc = run(v, RUN + DAY)
    assert doc["errors"] == {} and "stopped" not in doc.get("notes", {}) and len(v.sent) == 139 + C.DAYS_A_RUN
    assert v.t < at(28, 7, 12).timestamp() and worst_minute(v.sent) <= 525                # half the days are still new
    assert RUN + timedelta(seconds=C.QUIET_S) < at(27, 7, 15)


def test_the_first_run_ends_itself_after_30_minutes_and_the_second_night_ends_the_hours():
    v = many(139, 139)                                       # the worst case: every market has all the venue keeps
    code, doc = run(v)
    assert code == 0 and "30 minutes are up" in doc["notes"]["stopped"] and v.t < RUN.timestamp() + C.RUN_MAX_S
    assert "whole for" in doc["errors"]["candles"] and not any(s == "1d" for s, _, _ in v.asked)
    done = set(C.stored()["coin"].unique().to_list())
    assert 70 < len(done) < 139
    before = C.stored()
    _, doc = run(v, RUN + DAY)
    assert not {c for _, c, _ in v.asked[:139 - len(done)]} & done                      # the rest comes first
    assert C.stored()["coin"].n_unique() == 139
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height


def test_a_killed_run_has_stored_its_batches(monkeypatch):
    monkeypatch.setattr(C, "BATCH", 1)
    v = four()
    real = v.answer

    def killed(q):
        if q["coin"] == GOLD:
            assert times(TWIN) and times(QUIET)                                         # on disk before the next request
            raise KeyboardInterrupt
        return real(q)

    v.answer = killed
    with pytest.raises(KeyboardInterrupt):
        run(v)
    v.answer = real
    _, doc = run(v)
    assert v.asked[0] == ("1h", GOLD, FIRST) and doc["errors"] == {}


# ---------------------------------------------------------------- the daily run

def test_the_daily_run_asks_from_the_overlap_on_and_stores_every_candle_once():
    v = four()
    run(v)
    before = C.stored()
    code, doc = run(v, RUN + DAY)
    assert code == 0 and doc["errors"] == {}
    assert {c: t for s, c, t in v.asked if s == "1h"} == {GOLD: at(27), TWIN: at(27), QUIET: at(27), OLD: at(19, 22)}
    assert {c: t for s, c, t in v.asked if s == "1d"} == {GOLD: at(23), TWIN: at(23), QUIET: at(23), OLD: at(17)}
    df = C.stored()
    assert df.height == before.height + 3 * 24 and df.select("coin", "ts_us").is_unique().all()
    assert df.join(before, on=before.columns, how="semi").height == before.height       # nothing rewritten
    run(v)
    assert C.stored().height == df.height                                               # a second run adds nothing


def test_the_days_take_turns(monkeypatch):
    monkeypatch.setattr(C, "DAYS_A_RUN", 2)
    v = four()
    turns = []
    for k in range(3):
        run(v, RUN + k * DAY)
        turns.append({c for s, c, _ in v.asked if s == "1d"})
    assert turns[0] | turns[1] == {GOLD, TWIN, QUIET, OLD} and turns[2] == turns[0]


def test_a_changed_candle_is_reported_and_the_stored_one_stays():
    v = four()
    run(v)
    before, days = C.stored(), C.stored("days")
    v.close[GOLD, at(27, 3)] = "70000.0"                     # an hour
    v.close[TWIN, at(26)] = "60000.0"                        # a day, and an hour not read again
    _, doc = run(v, RUN + DAY)
    assert doc["errors"] == {} and doc["notes"]["changed"].startswith("the source now gives 1 stored hours and 1 days")
    assert C.stored().join(before, on=before.columns, how="semi").height == before.height
    assert C.stored("days").join(days, on=days.columns, how="semi").height == days.height
    assert C.stored("changed").select("coin", "dex", "ts_us", "close").rows() == [(GOLD, "xyz", us(at(27, 3)), 70000.0)]
    assert C.stored("days_changed").select("coin", "ts_us").rows() == [(TWIN, us(at(26)))]
    assert latest()["changed"] == [{"market": GOLD, "hour": "2026-12-27 03:00", "seen": "2026-12-28", "fields": "close"}]
    run(v, RUN + DAY + H)
    assert C.stored("days_changed").height == 1                                         # the same change is written once


# ---------------------------------------------------------------- failures

def test_a_429_waits_retry_after_and_the_third_one_stops_the_run():
    v = four()
    v.fail = [(429, {"Retry-After": "90"}), (429, {})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and [c for _, c, _ in v.asked[:4]] == [TWIN] * 3 + [QUIET]
    assert 90.0 in v.slept and 60.0 in v.slept
    v.fail = [(429, {})] * 3
    code, doc = run(v, RUN + DAY)
    assert code == 1 and "number 3" in doc["notes"]["stopped"] and len(v.asked) == 3
    assert "the hours of 4 and the days of 4 markets not read" in doc["notes"]["stopped"]
    assert "whole for 0 of 3 live markets" in doc["errors"]["candles"]
    _, doc = run(v, RUN + DAY + H)
    assert doc["errors"] == {} and times(GOLD) == span(at(20), at(28, 7))


@pytest.mark.parametrize("text", ["null", '{"error": "x"}', '[{"t": 1, "s": "xyz:GOLD"}]',
                                  "[" + CANDLE % (0, 1, TWIN, "1h", *[PRICE] * 5, 1) + "]",
                                  "[" + CANDLE % (0, 1, GOLD, "1h", PRICE, "x" + PRICE, *[PRICE] * 3, 1) + "]"])
def test_an_answer_in_another_form_stores_nothing_and_shows_no_value(text):
    """The third case above is the same ticker of another dex."""
    v = four()
    v.text[GOLD] = text
    _, doc = run(v)
    assert "2 answers, xyz:GOLD 1h ValueError" in doc["notes"]["failed"] and PRICE not in json.dumps(doc)
    assert not times(GOLD) and not times(GOLD, "days") and times(TWIN)


# ---------------------------------------------------------------- quiet markets, a venue that stands still, missed hours

def stops(v: Venue, coin: str, after: datetime) -> list[datetime]:
    """The market's last candle is `after`'s; its whole list is given back."""
    whole = v.hours[coin]
    v.hours[coin] = [h for h in whole if h <= after]
    return whole


def test_a_market_without_a_trade_is_counted_apart_and_its_hours_come_later():
    v = four()
    ctx({GOLD: 5e6, TWIN: 2e6, QUIET: lambda h: 3e6 - 1000 * min(h.day * 24 + h.hour, 26 * 24 + 21)})     # no rise after 21:00
    whole = stops(v, QUIET, at(26, 20))
    _, doc = run(v)
    h = doc["tables"]["candles"]
    assert doc["errors"] == {} and (h["live"], h["live_have"], h["quiet"]) == (3, 2, 1)
    assert doc["notes"]["quiet"] == f"no trade in the last hours of 2026-12-26 in 1 markets: {QUIET}"
    assert latest()["quiet"] == [QUIET] and latest()["without_yesterday"] == [] and market(QUIET)["waiting"] == 10
    v.hours[QUIET] = whole                                   # its next trade: the hours come with volume 0
    v.flat = {(QUIET, t) for t in span(at(26, 21), at(27, 9))}
    _, doc = run(v, RUN + DAY)
    assert doc["errors"] == {} and doc["tables"]["candles"]["quiet"] == 0 and times(QUIET) == span(at(22), at(28, 6))
    assert C.stored().filter((pl.col("coin") == QUIET) & (pl.col("volume") == 0)).height == 13


def test_a_market_that_traded_and_has_no_candle_is_lacking():
    v = four()                                               # its day volume rises every hour
    stops(v, QUIET, at(26, 20))
    _, doc = run(v)
    assert doc["errors"]["candles"] == "2026-12-26 whole for 2 of 3 live markets (under 95 %), 0 quiet ones apart"
    assert latest()["without_yesterday"] == [QUIET] and latest()["status"] == "watch"


def test_quiet_needs_an_answer_after_the_day_and_readings_of_the_volume():
    v = four()
    flat = {GOLD: 5e6, TWIN: 2e6, QUIET: lambda h: 3e6}
    ctx(flat)
    stops(v, QUIET, at(26, 20))
    v.fail = [None, *[(500, {})] * 3]                        # QUIET, asked second, does not answer
    _, doc = run(v)
    assert "QUIET" not in str(doc) and doc["tables"]["candles"]["quiet"] == 0 and "2 of 3" in doc["errors"]["candles"]
    ctx(flat, b=at(26, 21))                                  # the quotes' job stood still: nothing shows it
    _, doc = run(v, RUN + H)
    assert doc["tables"]["candles"]["quiet"] == 0 and "2 of 3" in doc["errors"]["candles"]
    ctx(flat)
    assert run(v, RUN + 2 * H)[1]["errors"] == {}


def test_a_venue_that_stands_still_is_red():
    v = four()
    for c in (GOLD, TWIN, QUIET):
        stops(v, c, at(26, 20))
    _, doc = run(v)
    assert "whole for 0 of 3" in doc["errors"]["candles"]
    ctx({GOLD: lambda h: 5e6, TWIN: lambda h: 5e6, QUIET: lambda h: 5e6})                # and quotes that stand still too
    _, doc = run(v)
    assert doc["errors"]["candles"].startswith("2026-12-26 whole for 0 of 0 live markets")


def test_the_share_of_95_percent():
    v = many(40, 0)
    names = sorted(v.hours)
    for c in names[:2]:
        stops(v, c, at(26, 20))
    _, doc = run(v)
    assert doc["errors"] == {} and doc["tables"]["candles"]["live_have"] == 38           # 95 %
    v = many(40, 0)
    pit.path("hip3_1h", "candles").unlink()
    for c in names[:3]:
        stops(v, c, at(26, 20))
    assert "37 of 40" in run(v)[1]["errors"]["candles"]


def test_an_empty_hour_is_counted_apart_from_a_missed_one_and_a_missed_one_is_red():
    v = four()
    v.hours[GOLD] = [h for h in v.hours[GOLD] if h != at(26, 4)]
    _, doc = run(v)
    h = doc["tables"]["candles"]
    assert doc["errors"] == {} and (h["empty_hours"], h["missed_hours"], h["live_have"]) == (1, 0, 3)
    assert times(GOLD, "empty") == [at(26, 4)] and market(GOLD)["empty"] == 1
    df = C.stored()
    df.filter(~((pl.col("coin") == TWIN) & (pl.col("ts_us") == us(at(25, 9))))).write_parquet(
        pit.path("hip3_1h", "candles"))
    v.fail = [(500, {})] * 99
    _, doc = run(v)
    assert doc["errors"]["holes"] == f"1 missed hours inside 1 markets: {TWIN}" and doc["tables"]["candles"]["gaps"] == 1
    v.fail = []
    _, doc = run(v)
    assert ("1h", TWIN, at(25, 8)) in v.asked and doc["errors"] == {} and C.stored().height == df.height


# ---------------------------------------------------------------- the report, the size, the other calls

def test_the_report_has_counts_and_dates_and_no_price(capsys):
    v = four()
    v.close[GOLD, at(25)] = "1.5"
    run(v)
    run(v, args=["report"])
    md = (report.REPORTS / "hip3_1h/latest.md").read_text()
    assert "3 of 3 live markets have every hour of 2026-12-26, 0 quiet ones apart; 0 missed and 0 empty hours" in md
    assert "| mkts | 0 | 1 | 461 | 2026-12-01 00:00 | 2026-12-20 04:00 |" in md
    assert "| xyz:GOLD | live | 2026-12-20 00:00 | 2026-12-27 06:00 | 175 | 2026-06-01 | 209 |" in md
    assert "| MB a day | 0.0" in md and f"`{C.BACKUP_LINE}`" in md
    said = capsys.readouterr().out + md + json.dumps(latest()) + (pit.FREE / "hip3_1h/health.json").read_text()
    assert "71234" not in said and "volume" not in md.lower().replace("day volume", "") and latest()["mb_a_day"] < 2


def test_a_day_of_every_market_is_far_under_2_mb():
    r, n = random.Random(1), 24 * 371                        # all of today's markets, values without any pattern
    raw = pl.DataFrame({"coin": [f"xyz:C{i % 371}" for i in range(n)], "ts_us": [us(at(26)) + i // 371 * C.HOUR_US
                                                                                  for i in range(n)],
                        "dex": "xyz", **{c: [r.random() for _ in range(n)] for c in C.VALUES}})
    df = pit.stamp(raw, us(RUN)).select(list(C.STORED))
    pit.append("hip3_1h", "candles", df, ["coin", "ts_us"])
    pit.append("hip3_1h", "days", df.filter(pl.col("ts_us") == us(at(26))), ["coin", "ts_us"])
    assert 0.1 < C.mb_a_day(df, us(at(26))) < 0.6


def test_a_dry_run_writes_nothing_and_named_markets_leave_the_side_files_alone(capsys):
    v = four()
    code, _ = run(v, args=["--dry-run"])
    assert code == 0 and len(v.asked) == 8 and "4 markets (1 delisted or gone)" in capsys.readouterr().out
    assert not (pit.FREE / "hip3_1h").exists() and not report.REPORTS.exists()
    run(v, args=["--coins", GOLD])
    assert times(GOLD) and {p.name for p in (pit.FREE / "hip3_1h").iterdir()} == {"candles.parquet", "days.parquet"}


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hip3-1h")
    assert feed["status"] == "free/hip3_1h/health.json" and feed["job"] == "free-hip3-1h" and feed["max_gaps"] == 0
    t.data = lake
    v, p = four(), pit.FREE / "hip3_1h/health.json"

    def stamped(when: str) -> None:
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": when}))

    run(v)
    stamped("2026-12-27T07:10:00Z")
    assert jobs.feed_check(t, feed, RUN + timedelta(hours=24, seconds=C.RUN_MAX_S))[1]    # until the next run is over
    assert not jobs.feed_check(t, feed, at(28, 8, 1))[1]                                  # a missed one is red
    stops(v, QUIET, at(27, 6))                                                            # it traded, no candle came
    run(v, RUN + DAY)
    stamped("2026-12-28T07:10:00Z")
    _, ok, why = jobs.feed_check(t, feed, at(28, 7, 30))
    assert not ok and "whole for 2 of 3 live markets" in why


def test_the_job_its_slot_and_its_rows():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-hip3-1h"]
    assert job["command"] == "python -m lab.collect.hip3_1h" and job["enabled"] and not job.get("env_file")
    assert "heavy" not in job["locks"] and C.RUN_MAX_S < jobs.parse_duration("45m") and job["cron"].next_after(at(27)) == RUN
    day = datetime(2026, 12, 28, tzinfo=timezone.utc)                                     # a Monday
    every_hour = {"free-hyperliquid", "free-hip3", "free-hl-candles", "free-hlp", "free-perps-all", "free-hlp-positions",
                  "free-hip4", "free-hl-liq-list", "free-hl-liq-levels", "perps-books", "upbit-quotes", "hl-live-watch"}
    once_a_day = {"free-hl-leaders", "free-hl-perps-1d", "free-hl-perps-1h", "hlp-live", "paper-upbit-fade",
                  "paper-m4-hl-small", "paper-m4-hl-5x5", "hl-live-send", "paper-weekend-fade"}
    for name in every_hour | once_a_day:
        cron, x = t.jobs[name]["cron"], day - timedelta(minutes=1)
        while (x := cron.next_after(x)) and x < day + DAY:
            assert x.minute != RUN.minute or name == "free-hl-perps-1d", name             # that one is at 01:02
            if name in once_a_day:                                                        # none in the whole 45 minutes
                assert not day.replace(hour=7) <= x <= day.replace(hour=7, minute=47), name
    ds = next(d for d in t.datasets if d["name"] == "hip3-1h")
    assert ds["path"] == "free/hip3_1h" and not ds.get("retention_days") and C.BACKUP_LINE.strip("- ") == ds["path"]


def test_no_trial_is_declared():
    rows = [d for d in trial_audit.DECLARED if d[0] == "hip3_hours_job"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
