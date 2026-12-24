"""Bithumb's won markets (lab.collect.bithumb, results/bithumb_collector_prereg.md) against a made-up server that pages,
excludes `to` and answers an unknown market as the API does. Every candle here is invented: Bithumb's terms forbid
handing its data on. No network. Paging, a cut and resumed backfill, a vanished market, a reused ticker, a 429, the day
boundary, the health rule, the events by dates alone, no price in a report or log, the job table.

Run from research/lab:  python -m pytest tests/test_bithumb.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import polars as pl
import pytest

from lab import report
from lab.collect import bithumb as B
from lab.collect import pit
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
RUN = datetime(2026, 12, 25, 1, 5, tzinfo=timezone.utc)      # 10:05 in Korea; 2026-12-24 is the newest closed day
D24 = date(2026, 12, 24)
PRICE = 73519.0                                              # the invented prices are this number and multiples of it


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(B, "ROOT", tmp_path)
    monkeypatch.setattr(B, "MIN_LIST", 1)
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    (tmp_path / "flow").mkdir()
    upbit(tmp_path, {"KRW-BTC": date(2019, 1, 1)})
    perp(tmp_path, "BTCUSDT", date(2020, 1, 1), date(2026, 12, 23))
    return tmp_path


def span(a: date, b: date) -> list[date]:
    return [a + timedelta(days=k) for k in range((b - a).days + 1)]


def upbit(root: Path, first: dict[str, date]) -> None:
    pl.DataFrame({"market": list(first), "day_us": [pit.us_of(d) for d in first.values()],
                  "close": [1.0] * len(first)}).write_parquet(root / "flow/upbit_krw_1d.parquet")


def perp(root: Path, symbol: str, a: date, b: date) -> None:
    """Dates only: a reader that asks for a price column fails."""
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": [pit.us_of(d) for d in span(a, b)]}).write_parquet(p / "2020-01.parquet")


class Bithumb:
    """{market: its days} behind a clock of its own; `fail` answers the next candle requests with these errors (None:
    normally); `hour` moves the start of every candle."""

    def __init__(self, days: dict[str, list[date]], now: datetime = RUN):
        self.days, self.t = {k: sorted(v) for k, v in days.items()}, now.timestamp()
        self.names = {m: m[4:].title() for m in days}
        self.flags: list[dict] = []
        self.calls: list[tuple] = []
        self.at: list[float] = []
        self.slept: list[float] = []
        self.fail: list[tuple[int, dict] | None] = []
        self.hour = 0

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        u = urlparse(req.full_url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        assert u.netloc == "api.bithumb.com" and req.get_method() == "GET"
        assert "pythia" not in req.get_header("User-agent").lower()
        self.at.append(self.t)
        path = u.path.removeprefix("/v1/")
        self.calls.append((path, q.get("market"), q.get("to"), q.get("count")))
        if path == "market/all":
            body = [{"market": m, "korean_name": "x", "english_name": self.names[m],
                     "market_warning": "CAUTION" if m == "KRW-AAA" else "NONE"} for m in self.days]
            body.append({"market": "BTC-USDC", "korean_name": "x", "english_name": "x", "market_warning": "NONE"})
        elif path == "market/virtual_asset_warning":
            body = self.flags
        else:
            if self.fail and (f := self.fail.pop(0)):
                raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
            body = self.candles(q)
        return io.BytesIO(json.dumps(body).encode())

    def candles(self, q: dict):
        if q["market"] not in self.days:
            return {"error": {"name": 404, "message": "Code not found"}}
        today = (datetime.fromtimestamp(self.t, timezone.utc) + timedelta(hours=9)).date()
        end = datetime.fromisoformat(q["to"]) if "to" in q else datetime.max
        days = [d for d in self.days[q["market"]] if d <= today and datetime(d.year, d.month, d.day) < end]
        out = []
        for d in days[::-1][:int(q["count"])]:
            kst = datetime(d.year, d.month, d.day) + timedelta(hours=self.hour)
            out.append({"market": q["market"], "candle_date_time_utc": (kst - timedelta(hours=9)).isoformat(),
                        "candle_date_time_kst": kst.isoformat(), "opening_price": PRICE, "high_price": 3 * PRICE,
                        "low_price": PRICE, "trade_price": 2 * PRICE, "timestamp": 0,
                        "candle_acc_trade_price": 5 * PRICE, "candle_acc_trade_volume": 5.0})
        return out

    def api(self) -> B.Api:
        return B.Api(opener=self, sleep=self.sleep, clock=lambda: self.t)

    def asked(self, market: str) -> list[tuple]:
        return [c[2:] for c in self.calls if c[1] == market]


def run(b: Bithumb, at: datetime | None = None) -> dict:
    if at is not None:
        b.t = at.timestamp()
    b.calls.clear()
    b.rc = B.main([], b.api())
    return json.loads((pit.FREE / "bithumb/health.json").read_text())


def have(market: str) -> list[date]:
    return sorted(B.stored().filter(pl.col("market") == market)["day_kst"].to_list())


def latest() -> dict:
    return json.loads((report.REPORTS / "bithumb/latest.json").read_text())


# ---------------------------------------------------------------- days

def test_a_candle_is_a_korean_day_stored_at_its_utc_start_and_the_open_one_is_not():
    doc = run(Bithumb({"KRW-AAA": span(date(2026, 12, 20), date(2026, 12, 25))}))
    df = B.stored().sort("ts_us")
    assert df["day_kst"].to_list() == span(date(2026, 12, 20), D24)                   # 12-25 is still open in Korea
    utc = [datetime.fromtimestamp(t / 1e6, timezone.utc) for t in df["ts_us"].to_list()]
    assert utc[-1] == datetime(2026, 12, 23, 15, tzinfo=timezone.utc) and {t.hour for t in utc} == {15}
    r = df.row(0, named=True)
    assert [r[k] / PRICE for k in ("open", "high", "low", "close", "value_krw")] == [1, 3, 1, 2, 5]
    assert doc["errors"] == {} and doc["tables"]["candles_1d"]["last_ts_us"] == df["ts_us"][-1]


def test_the_korean_day_changes_at_15_utc_and_counts_as_closed_ten_minutes_later():
    at = lambda h, m: int(datetime(2026, 12, 25, h, m, tzinfo=timezone.utc).timestamp() * 1e6)  # noqa: E731
    assert B.newest_closed(at(14, 59)) == D24 and B.newest_closed(at(15, 9)) == D24
    assert B.newest_closed(at(15, 10)) == date(2026, 12, 25)
    assert B.kst_day(at(14, 59)) == date(2026, 12, 25) and B.kst_day(at(15, 0)) == date(2026, 12, 26)
    b = Bithumb({"KRW-AAA": span(D24, date(2026, 12, 27))})
    run(b, datetime(2026, 12, 25, 15, 9, tzinfo=timezone.utc))
    assert have("KRW-AAA") == [D24]
    run(b, datetime(2026, 12, 25, 15, 11, tzinfo=timezone.utc))
    assert have("KRW-AAA") == [D24, date(2026, 12, 25)]


def test_a_candle_that_starts_at_another_hour_is_refused_and_not_shifted():
    b = Bithumb({"KRW-AAA": span(date(2026, 12, 20), D24)})
    b.hour = 9                                                                        # a UTC day, as Upbit's
    doc = run(b)
    assert B.stored().is_empty()
    assert "no Korean day" in doc["notes"]["failed"] and "0 of 1" in doc["errors"]["candles"]


def test_live_rows_are_known_when_read_and_older_ones_an_hour_after_their_close():
    run(Bithumb({"KRW-AAA": span(date(2026, 12, 20), D24)}))
    df = B.stored().sort("ts_us")
    assert df["backfilled"].to_list() == [True] * 4 + [False]
    old, new = df.row(0, named=True), df.row(-1, named=True)
    assert old["known_us"] == old["ts_us"] + 25 * pit.HOUR_US
    assert new["known_us"] == new["collected_us"] >= int(RUN.timestamp() * 1e6)


# ---------------------------------------------------------------- paging, resuming

def test_pages_go_back_to_the_first_day_over_missing_days():
    days = span(date(2025, 1, 1), date(2025, 3, 1)) + span(date(2025, 4, 1), D24)
    b = Bithumb({"KRW-AAA": days})
    run(b)
    assert have("KRW-AAA") == days                                                    # every day once, the hole stays
    asked = b.asked("KRW-AAA")
    assert [n for _, n in asked] == ["200"] * len(asked)
    assert asked[0][0] is None and asked[1][0] == "2026-06-08T00:00:00"               # the oldest candle, Korean time
    assert asked[-1][0] == "2025-01-01T00:00:00"                                      # a short page did not end it
    assert min(y - x for x, y in zip(b.at, b.at[1:])) >= B.PACE_S - 1e-6 > 2 / 150


def test_the_next_day_reads_one_short_page_and_fills_a_day_that_was_missing():
    days = span(date(2026, 1, 1), date(2026, 12, 26))
    b = Bithumb({"KRW-AAA": [d for d in days if d != date(2026, 12, 23)]})
    run(b)
    first = B.stored().sort("ts_us")
    b.days["KRW-AAA"] = days
    run(b, RUN + timedelta(days=1))
    assert have("KRW-AAA") == days[:-1]
    assert b.asked("KRW-AAA") == [(None, "6")]                                        # 12-21 to the open 12-26
    kept = B.stored().sort("ts_us").filter(pl.col("day_kst").is_in(first["day_kst"].to_list()))
    assert kept.equals(first)                                                         # the first value seen stays


def test_a_cut_backfill_goes_on_without_a_hole(monkeypatch):
    monkeypatch.setattr(B, "BATCH", 1)
    days = {f"KRW-{c * 3}": span(date(2025, 6, 1), date(2026, 12, 26)) for c in "ABC"}
    b = Bithumb(days)
    b.fail = [None] * 5 + [(403, {})]                    # AAA took 4 requests, BBB is cut in its second page
    doc = run(b)
    assert b.rc == 0 and have("KRW-AAA") == days["KRW-AAA"][:-2]
    assert have("KRW-BBB") == have("KRW-CCC") == []                                   # no half history
    assert "2 of 3 markets not read" in doc["notes"]["stopped"] and "1 of 3" in doc["errors"]["candles"]
    assert latest()["complete_since"] is None and latest()["unread"] == ["KRW-BBB", "KRW-CCC"]
    doc = run(b, RUN + timedelta(days=1))
    assert len(b.asked("KRW-AAA")) == 1                                               # goes on from what is stored
    assert have("KRW-AAA") == have("KRW-BBB") == have("KRW-CCC") == days["KRW-AAA"][:-1]
    assert doc["errors"] == {} and latest()["complete_since"] == "2026-12-26"


def test_the_run_ends_itself_and_keeps_what_it_read(monkeypatch):
    monkeypatch.setattr(B, "RUN_MAX_S", 2)
    b = Bithumb({f"KRW-{c * 3}": span(date(2025, 6, 1), D24) for c in "ABC"})
    doc = run(b)
    assert "minutes are up" in doc["notes"]["stopped"] and have("KRW-AAA") and not have("KRW-CCC")


# ---------------------------------------------------------------- limits and errors

def test_a_429_waits_retry_after_and_the_third_stops_the_run():
    b = Bithumb({"KRW-AAA": span(date(2026, 12, 1), D24)})
    b.fail = [(429, {"Retry-After": "90"}), (429, {})]
    doc = run(b)
    assert [s for s in b.slept if s >= 60] == [90, B.WAIT_429_S]
    assert doc["errors"] == {} and len(have("KRW-AAA")) == 24
    b = Bithumb({"KRW-AAA": span(date(2026, 12, 1), D24), "KRW-BBB": [D24]})
    b.fail = [(429, {})] * 3
    doc = run(b, RUN + timedelta(minutes=10))
    assert "HTTP 429" in doc["notes"]["stopped"] and len(b.asked("KRW-BBB")) == 0
    b.fail = [(429, {"Retry-After": "3600"})]
    n = len(b.slept)
    assert "wait 3600 s" in run(b, RUN + timedelta(minutes=20))["notes"]["stopped"]
    assert max(b.slept[n:], default=0) < 60                                           # not waited for


def test_a_server_error_is_tried_again_and_one_bad_market_does_not_stop_the_others():
    b = Bithumb({"KRW-AAA": [D24], "KRW-BBB": [D24]})
    b.fail = [(500, {}), None, None, (400, {})]
    doc = run(b)
    assert have("KRW-AAA") == [D24] and have("KRW-BBB") == []
    assert doc["notes"]["failed"].startswith("1 markets, KRW-BBB HTTPError")


def test_a_short_list_is_refused_and_nothing_is_stored(monkeypatch):
    days = {f"KRW-A{k}": [D24, date(2026, 12, 25)] for k in range(10)}
    b = Bithumb(days)
    run(b)
    before = B.stored("markets")
    b.days = dict(list(days.items())[:7])
    doc = run(b, RUN + timedelta(days=1))
    assert b.rc == 1 and "refused" in doc["errors"]["collect"] and B.stored("markets").equals(before)
    monkeypatch.setattr(B, "MIN_LIST", 200)
    b.days = days
    assert "refused" in run(b, RUN + timedelta(days=2))["errors"]["collect"]


# ---------------------------------------------------------------- the list, vanished and reused markets

def test_the_list_keeps_the_flags_of_the_day():
    b = Bithumb({"KRW-AAA": [D24], "KRW-BBB": [D24]})
    b.flags = [{"market": "KRW-BBB", "warning_type": t, "warning_step": "DANGER", "end_date": "x"} for t in ("V", "D")]
    run(b)
    rows = {r["market"]: r for r in B.stored("markets").iter_rows(named=True)}
    assert set(rows) == {"KRW-AAA", "KRW-BBB"}                                        # won markets only
    assert (rows["KRW-AAA"]["warning"], rows["KRW-AAA"]["caution"]) == (True, "")
    assert (rows["KRW-BBB"]["warning"], rows["KRW-BBB"]["caution"]) == (False, "D:DANGER,V:DANGER")


def test_a_vanished_market_keeps_its_history_and_is_not_expected():
    days = {f"KRW-A{k}": span(date(2026, 12, 1), date(2026, 12, 27)) for k in range(6)}
    b = Bithumb(days)
    run(b)
    b.days = {k: v for k, v in days.items() if k != "KRW-A0"}
    doc = run(b, RUN + timedelta(days=1))
    assert have("KRW-A0") == span(date(2026, 12, 1), D24) and b.asked("KRW-A0") == []
    assert doc["errors"] == {} and doc["tables"]["candles_1d"]["gaps"] == 0
    assert latest()["vanished"] == ["KRW-A0"] and latest()["stored"] == 6 and latest()["listed"] == 5


def lists(*days: dict[str, str]) -> pl.DataFrame:
    return pl.DataFrame([{"ts_us": pit.us_of(date(2026, 12, 1) + timedelta(days=k)), "market": m, "name": n}
                         for k, d in enumerate(days) for m, n in d.items()])


def candles(days: dict[str, list[date]]) -> pl.DataFrame:
    return pl.DataFrame([{"market": m, "day_kst": d} for m, v in days.items() for d in v])


def test_a_reused_ticker_is_a_second_listing_and_the_same_coin_coming_back_is_not():
    c = candles({m: [date(2025, 1, 1), date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 4)] for m in
                 ("KRW-NEW", "KRW-SAME", "KRW-NAME")})
    rows, odd = B.listings(c, lists({"KRW-NEW": "Old", "KRW-SAME": "Same", "KRW-NAME": "Before"},
                                    {"KRW-NAME": "Before"}, {"KRW-NAME": "Before"},
                                    {"KRW-NEW": "Other", "KRW-SAME": "Same", "KRW-NAME": "After"}))
    assert [r for r in rows if r["reused"]] == [{"market": "KRW-NEW", "day": date(2026, 12, 3), "reused": True}]
    assert len(rows) == 4
    assert odd == {"vanished": [], "reused": ["KRW-NEW"], "renamed": ["KRW-NAME"]}


def test_a_reused_ticker_keeps_the_old_coins_rows_and_adds_the_new_ones():
    b = Bithumb({"KRW-AAA": span(date(2026, 12, 1), D24),
                 **{f"KRW-B{k}": span(D24, date(2027, 1, 9)) for k in range(5)}})
    run(b)
    days = b.days.pop("KRW-AAA")
    run(b, RUN + timedelta(days=1))
    b.days["KRW-AAA"], b.names["KRW-AAA"] = span(date(2027, 1, 2), date(2027, 1, 9)), "Another Coin"
    run(b, RUN + timedelta(days=10))
    assert have("KRW-AAA") == days + [date(2027, 1, 2), date(2027, 1, 3)]
    rows, odd = B.listings(B.stored(), B.stored("markets"))
    assert [(r["day"], r["reused"]) for r in rows if r["market"] == "KRW-AAA"] == [(date(2026, 12, 1), False),
                                                                                   (date(2027, 1, 2), True)]
    assert odd["reused"] == ["KRW-AAA"]


# ---------------------------------------------------------------- health

def test_red_under_95_percent_of_the_listed_markets_with_yesterdays_candle():
    days = {f"KRW-A{k:02d}": span(date(2026, 12, 1), date(2026, 12, 25)) for k in range(20)}
    b = Bithumb(days)
    b.days["KRW-A00"] = span(date(2026, 12, 1), date(2026, 12, 23))
    assert run(b)["errors"] == {}                                                     # 19 of 20 is 95 %
    b.days["KRW-A01"] = span(date(2026, 12, 1), D24)
    b.days["KRW-A00"] = span(date(2026, 12, 1), date(2026, 12, 23))
    doc = run(b, RUN + timedelta(days=1))
    assert doc["errors"]["candles"].startswith("2026-12-25 KST 18 of 20 won markets")
    assert doc["tables"]["candles_1d"]["last_ts_us"] == B.start_us(D24)


def test_a_day_most_markets_lack_is_a_gap_for_a_week():
    days = [d for d in span(date(2026, 12, 1), D24) if d != date(2026, 12, 20)]
    b = Bithumb({"KRW-AAA": days, "KRW-BBB": days, "KRW-NEW": [date(2026, 12, 23), D24]})
    doc = run(b)
    assert doc["errors"] == {} and doc["tables"]["candles_1d"]["gaps"] == 1           # the new market is not missed


def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "bithumb")
    assert feed["status"] == "free/bithumb/health.json" and feed["max_gaps"] == 0
    t.data = lake
    run(Bithumb({"KRW-AAA": span(date(2026, 12, 1), D24)}))
    p = pit.FREE / "bithumb/health.json"
    p.write_text(json.dumps({**json.loads(p.read_text()), "at": "2026-12-25T01:10:00Z"}))
    assert jobs.feed_check(t, feed, RUN + timedelta(hours=24))[1]                     # until the next run
    assert not jobs.feed_check(t, feed, RUN + timedelta(hours=27))[1]                 # a missed one is red


def test_the_job_runs_daily_after_flow_collect():
    t = jobs.load_table(REPO_TABLE)
    job, flow = t.jobs["bithumb-collect"], t.jobs["flow-collect"]
    assert job["command"] == "python -m lab.collect.bithumb" and job["enabled"] and not job.get("env_file")
    now = datetime(2026, 12, 25, tzinfo=timezone.utc)
    assert flow["cron"].next_after(now) < job["cron"].next_after(now) == RUN
    ds = next(d for d in t.datasets if d["name"] == "bithumb")
    assert ds["path"] == "free/bithumb" and not ds.get("retention_days")


# ---------------------------------------------------------------- the report

def test_events_need_an_old_living_perp_and_distance_from_upbit(lake):
    d = date(2025, 5, 1)
    last = date(2026, 12, 23)
    perp(lake, "FARUSDT", d - timedelta(days=30), last)
    perp(lake, "NEARUSDT", d - timedelta(days=99), last)
    perp(lake, "EDGEUSDT", d - timedelta(days=99), last)
    perp(lake, "YOUNGUSDT", d - timedelta(days=29), last)
    perp(lake, "DEADUSDT", d - timedelta(days=99), d - timedelta(days=1))
    perp(lake, "1000MULTUSDT", d - timedelta(days=99), last)
    perp(lake, "LATEUSDT", d, last)
    perp(lake, "USDCUSDT", d - timedelta(days=99), last)
    upbit(lake, {"KRW-FAR": d - timedelta(days=31), "KRW-NEAR": d + timedelta(days=30),
                 "KRW-EDGE": d + timedelta(days=31)})
    rows = [{"market": f"KRW-{c}", "day": d, "reused": False}
            for c in ("FAR", "NEAR", "EDGE", "YOUNG", "DEAD", "MULT", "NONE", "USDC")]
    rows += [{"market": "KRW-LATE", "day": x, "reused": False} for x in (B.LAST_D, date(2026, 6, 24), D24)]
    got = {(e["market"][4:], e["day"]): (e["independent"], e["window"]) for e in B.events(rows)}
    assert got == {("FAR", d): (True, "judged"), ("NEAR", d): (False, "judged"), ("EDGE", d): (True, "judged"),
                   ("MULT", d): (True, "judged"), ("LATE", date(2026, 6, 23)): (True, "judged"),
                   ("LATE", date(2026, 6, 24)): (True, "lockbox"), ("LATE", D24): (True, "lockbox")}


def test_the_report_counts_and_never_shows_a_price(lake, capsys, monkeypatch):
    perp(lake, "AAAUSDT", date(2024, 1, 1), date(2026, 12, 23))
    b = Bithumb({"KRW-OLD": span(date(2023, 5, 5), D24), "KRW-AAA": span(date(2025, 5, 1), D24),
                 "KRW-BBB": span(date(2025, 6, 1), D24), "KRW-SOON": [date(2026, 12, 25)]})
    b.fail = [None, (500, {}), None]
    run(b)
    data, md = latest(), (report.REPORTS / "bithumb/latest.md").read_text()
    assert data["at_oldest_day"] == ["KRW-OLD"] and data["years"] == {"2025": 2}   # the API's first day is none
    assert data["counts"]["judged"] == {"perp": 1, "independent": 1} and data["empty"] == ["KRW-SOON"]
    assert data["complete_since"] == "2026-12-25" and "not worth running" in data["headline"]
    monkeypatch.setattr(B, "MIN_EVENTS", 1)
    B.main(["report"], b.api())
    b.hour = 9
    run(b, RUN + timedelta(days=1))                                                   # with errors in the log
    seen = md + json.dumps(data) + capsys.readouterr().out + (pit.FREE / "bithumb/health.json").read_text()
    for x in (PRICE, 2 * PRICE, 3 * PRICE, 5 * PRICE):
        assert str(int(x)) not in seen and f"{x:,.0f}" not in seen
    assert not any(w in seen.lower() for w in ("bps", "return ", "profit", "percent"))


def test_the_replication_can_be_registered_only_with_enough_events_after_the_first_history(lake, monkeypatch):
    monkeypatch.setattr(B, "MIN_EVENTS", 1)
    perp(lake, "AAAUSDT", date(2024, 1, 1), date(2026, 12, 23))
    b = Bithumb({"KRW-OLD": span(date(2023, 5, 5), D24), "KRW-AAA": span(date(2025, 5, 1), D24)})
    run(b)
    assert latest()["headline"].endswith("can be registered from 2026-12-25.") and latest()["status"] == "ok"
