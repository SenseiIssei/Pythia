"""The perp daily bars from the API (lab.collect.um_daily_rest, results/perps_bars_rest_prereg.md) on recorded answers
(tests/fixtures/um_daily_rest, taken from the public endpoints on 2026-12-23 15:38 UTC, exchangeInfo trimmed; no
network): an open bar is never stored, a delisted perp and a renamed ticker, a 429 and a 418, the second run, the
health row, the parity rule, the books' decision days, the job table.

Run from research/lab:  python -m pytest tests/test_um_daily_rest.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import polars as pl
import pytest

from lab import report
from lab.collect import pit
from lab.collect import um_daily_rest as U
from lab.ops import jobs

FIX = Path(__file__).parent / "fixtures" / "um_daily_rest"
REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
DAY = U.DAY_US


def us(*a) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1e6)


D20, D21, D22, D23 = (us(2026, 12, d) for d in (20, 21, 22, 23))


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(U, "ROOT", tmp_path)
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


class Binance:
    """The recorded endpoints behind a clock of their own; `fail` answers the next klines requests with these
    errors (None: normally)."""

    def __init__(self, now: datetime, server_behind_s: float = 0.0):
        self.t, self.behind = now.timestamp(), server_behind_s
        self.info = json.loads((FIX / "exchangeInfo.json").read_text())
        self.klines = json.loads((FIX / "klines.json").read_text())
        self.calls: list[str] = []
        self.at: list[float] = []
        self.slept: list[float] = []
        self.fail: list[tuple[int, dict] | None] = []

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        u = urlparse(req.full_url)
        self.calls.append(u.path.rsplit("/", 1)[1] + ("" if not u.query else " " + parse_qs(u.query)["symbol"][0]))
        self.at.append(self.t)
        assert u.netloc == "fapi.binance.com" and req.get_method() == "GET"
        if self.fail and u.path.endswith("klines") and (f := self.fail.pop(0)):
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        if u.path.endswith("/time"):
            body = {"serverTime": int((self.t - self.behind) * 1000)}
        elif u.path.endswith("/exchangeInfo"):
            body = self.info
        else:
            q = parse_qs(u.query)
            assert q["interval"] == ["1d"] and q["limit"] == ["4"]
            body = self.klines[q["symbol"][0]]["body"]
        return io.BytesIO(json.dumps(body).encode())

    def api(self) -> U.Api:
        return U.Api(opener=self, sleep=self.sleep, clock=lambda: self.t)


def run(b: Binance) -> dict:
    b.rc = U.main([], b.api())
    return json.loads((pit.FREE / U.SOURCE / "health.json").read_text())


def bars() -> dict[tuple[str, int], dict]:
    return {(r["symbol"], r["ts_us"]): r for r in U.stored().iter_rows(named=True)}


RUN = datetime(2026, 12, 23, 0, 15, tzinfo=UTC)          # the job's first run on the recorded day
AFTERNOON = datetime(2026, 12, 23, 15, 38, tzinfo=UTC)   # when the answers were recorded


# ---------------------------------------------------------------- what is stored

def test_the_closed_bars_are_stored_as_the_archive_names_them_and_the_open_one_is_not():
    doc = run(b := Binance(RUN))
    got = bars()
    assert set(got) == {(s, d) for s in ("BTCUSDT", "SKYUSDT") for d in (D20, D21, D22)}      # 12-23 is open
    r = got["BTCUSDT", D22]
    assert (r["open"], r["high"], r["low"], r["close"]) == (45026.7, 49580.0, 44610.0, 48020.2)
    assert r["volume"] == 334560.986 and r["quote_volume"] == 15478758137.0302 and r["trades"] == 7618201
    assert r["taker_buy_volume"] == 170590.578 and r["taker_buy_quote_volume"] == 7894786481.4661
    assert r["open_time_us"] == D22 and r["close_time_us"] == D22 + DAY - 1000
    # known when read, never earlier; only the newest day was read in time
    assert r["known_us"] == r["collected_us"] >= us(2026, 12, 23, 0, 15) and not r["backfilled"]
    assert got["BTCUSDT", D21]["backfilled"] and got["BTCUSDT", D21]["known_us"] >= us(2026, 12, 23, 0, 15)
    assert b.rc == 0 and doc["errors"] == {}
    assert not (U.ROOT / "hist").exists()


def test_an_open_bar_is_not_stored_whatever_the_local_clock_says():
    # The bar of 12-23 closes at 24:00: not at 23:59, not five minutes after, and not when only this clock is ahead.
    for now, behind in ((datetime(2026, 12, 23, 23, 59, tzinfo=UTC), 0), (datetime(2026, 12, 24, 0, 5, tzinfo=UTC), 0),
                        (datetime(2026, 12, 24, 0, 15, tzinfo=UTC), 1200)):
        run(Binance(now, behind))
        assert ("BTCUSDT", D23) not in bars(), now
    k = json.loads((FIX / "klines.json").read_text())["BTCUSDT"]["body"]
    assert [x["ts_us"] for x in U.closed_bars(k, us(2026, 12, 24, 0, 10))] == [D21, D22, D23]
    assert [x["ts_us"] for x in U.closed_bars(k, us(2026, 12, 24, 0, 9))] == [D20, D21, D22]


def test_exchange_infos_own_server_time_is_not_the_clock():
    b = Binance(RUN)
    assert b.info["serverTime"] == 1798039109100          # recorded about 20 minutes old; the endpoint caches it
    run(b)
    assert b.calls[:2] == ["time", "exchangeInfo"] and ("BTCUSDT", D22) in bars()


def test_a_delisted_perp_and_a_dated_future_are_not_asked_and_old_bars_are_not_stored():
    b = Binance(RUN)
    run(b)
    # MKRUSDT is SETTLING (the API still answers flat bars without a trade), BTCUSDT_261225 is a quarter future
    assert b.calls[2:] == ["klines BTCUSDT", "klines SKYUSDT"]
    # delisted between the list and the request: Binance's error for an unknown symbol is noted, the run goes on
    b = Binance(datetime(2026, 12, 24, 0, 15, tzinfo=UTC))
    b.fail = [(400, {})]
    doc = run(b)
    assert doc["notes"]["failed"].startswith("1 perps, BTCUSDT HTTPError: HTTP Error 400")
    assert ("SKYUSDT", D23) in bars() and ("BTCUSDT", D23) not in bars()
    assert "2026-12-23 2 of 3 perps (under 98 %)" in doc["errors"]["bars"]


def test_a_renamed_ticker_stays_two_symbols():
    # Binance renamed MATIC to POL and MKR to SKY. The old ticker keeps answering, MATICUSDT with bars of 2024.
    k = json.loads((FIX / "klines.json").read_text())
    assert k["MATICUSDT"]["status"] == 200 and len(k["MATICUSDT"]["body"]) == 4
    assert U.closed_bars(k["MATICUSDT"]["body"], us(2026, 12, 23, 0, 15)) == []
    b = Binance(RUN)
    run(b)
    before = bars()["SKYUSDT", D22]
    # the day after, the list has SKYUSDT under a new name: the old rows stay, the new name gets its own
    b = Binance(datetime(2026, 12, 24, 0, 15, tzinfo=UTC))
    for s in b.info["symbols"]:
        if s["symbol"] == "SKYUSDT":
            s["symbol"], s["onboardDate"] = "SKY2USDT", D23 // 1000 + 3_600_000
    b.klines["SKY2USDT"] = {"body": b.klines["SKYUSDT"]["body"][-1:]}
    doc = run(b)
    assert doc["errors"] == {} and bars()["SKYUSDT", D22] == before and ("SKYUSDT", D23) not in bars()
    assert [d for s, d in bars() if s == "SKY2USDT"] == [D23]


def test_a_perp_listed_today_is_not_expected_yet():
    run(Binance(AFTERNOON))                                # INTCUSDC trades since 09:30 of 12-23
    r = U.stored("runs").row(-1, named=True)
    assert (r["ts_us"], r["trading"], r["expected"], r["have"]) == (D22, 3, 2, 2)
    assert not any(s == "INTCUSDC" for s, _ in bars())


# ---------------------------------------------------------------- pace and limits

def test_the_requests_are_paced():
    b = Binance(AFTERNOON)
    run(b)
    assert len(b.at) == 4 and all(y - x >= U.PACE_S - 1e-6 for x, y in zip(b.at, b.at[1:]))


def test_a_429_waits_retry_after_and_the_third_stops_the_run():
    b = Binance(RUN)
    b.fail = [(429, {"Retry-After": "45"})]
    doc = run(b)
    assert 45 in b.slept and b.calls[2:4] == ["klines BTCUSDT"] * 2 and doc["errors"] == {}
    b = Binance(datetime(2026, 12, 24, 0, 15, tzinfo=UTC))
    b.fail = [(429, {})] * 3
    doc = run(b)
    assert b.slept.count(U.WAIT_429_S) == 2 and len(b.calls) == 5, "no request after the third 429"
    assert "HTTP 429" in doc["errors"]["bars"] and "0 of 3 perps" in doc["errors"]["bars"]
    b = Binance(datetime(2026, 12, 24, 0, 15, tzinfo=UTC))
    b.fail = [(429, {"Retry-After": "3600"})]
    run(b)
    assert len(b.calls) == 3 and max(b.slept) < 60, "an hour is not waited for"


def test_a_ban_stops_at_once_and_keeps_what_was_read():
    b = Binance(RUN)
    b.fail = [None, (418, {"Retry-After": "120"})]
    doc = run(b)
    assert b.calls[-1] == "klines SKYUSDT" and len(b.calls) == 4
    assert ("BTCUSDT", D22) in bars() and "HTTP 418" in doc["errors"]["bars"]


def test_the_run_ends_before_its_time_is_up():
    b = Binance(RUN)
    api = b.api()
    b.t += U.RUN_MAX_S - 0.1
    with pytest.raises(U.Stopped):
        api.last = b.t
        api.get("time")
    assert b.calls == []


# ---------------------------------------------------------------- the second run and the health row

def feed(now: datetime):
    t = jobs.load_table(REPO_TABLE)
    t.data = U.ROOT
    return jobs.feed_check(t, next(f for f in t.feeds if f["name"] == "um-daily-rest"), now)


def test_the_second_run_asks_only_for_what_is_missing_and_the_first_value_stays():
    b = Binance(RUN)
    b.fail = [(500, {})] * 3                               # BTCUSDT fails three times
    doc = run(b)
    assert doc["errors"]["bars"] == "2026-12-22 1 of 2 perps (under 98 %), missing BTCUSDT"
    name, ok, detail = feed(datetime(2026, 12, 23, 0, 30, tzinfo=UTC))
    assert name == "feed um-daily-rest" and not ok and "1 of 2 perps" in detail
    b = Binance(datetime(2026, 12, 23, 2, 15, tzinfo=UTC))
    b.klines["SKYUSDT"]["body"][2][4] = "9"                # a later revision of a stored bar
    doc = run(b)
    assert b.calls[2:] == ["klines BTCUSDT"] and doc["errors"] == {} and bars()["SKYUSDT", D22]["close"] == 0.04462
    assert feed(datetime(2026, 12, 23, 2, 30, tzinfo=UTC))[1]
    b = Binance(datetime(2026, 12, 23, 3, 0, tzinfo=UTC))
    run(b)
    assert b.calls == ["time", "exchangeInfo"]
    # no run the next night: red from 03:00 on, after both runs were due
    assert feed(datetime(2026, 12, 24, 2, 50, tzinfo=UTC))[1]
    assert not feed(datetime(2026, 12, 24, 3, 10, tzinfo=UTC))[1]


def test_the_98_percent_line():
    assert U.good_days(pl.DataFrame([{"ts_us": D22, "trading": 100, "expected": 100, "have": h, "collected_us": c,
                                      "known_us": c, "backfilled": False} for h, c in ((97, 1), (98, 2), (100, 3))],
                                    schema=U.RUN_SCHEMA)) == {D22: 2}


def test_no_answer_at_all_fails_the_run_and_the_row():
    b = Binance(RUN)
    api = b.api()

    def down(req, timeout):
        raise OSError("down")

    api.opener = down
    assert U.main([], api) == 1
    assert "collect failed: OSError" in feed(datetime(2026, 12, 23, 0, 30, tzinfo=UTC))[2]


def test_a_dry_run_writes_nothing(lake):
    assert U.main(["--dry-run"], Binance(RUN).api()) == 0 and not [p for p in lake.rglob("*") if p.is_file()]


# ---------------------------------------------------------------- parity

COLS = ["open_time_us", "close_time_us", *U.BARS[2:]]


def put_archive(root: Path, symbol: str, name: str, rows: list[dict]) -> None:
    p = root / "hist" / "binance_um" / "klines_1d" / f"symbol={symbol}" / f"{name}.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    pl.DataFrame([{c: r[c] for c in COLS} for r in rows]).write_parquet(p)


def rest_rows(days: list[int], symbols=("AUSDT", "BUSDT"), late=()) -> list[dict]:
    return [{"ts_us": d, "symbol": s, "open_time_us": d, "close_time_us": d + DAY - 1000, "open": 1.0, "high": 2.0,
             "low": 0.5, "close": 1.5, "volume": 10.0, "quote_volume": 1234567.891, "taker_buy_volume": 4.0,
             "taker_buy_quote_volume": 6.0, "trades": 7, "collected_us": d + DAY + 15 * U.MIN_US,
             "known_us": d + DAY + 15 * U.MIN_US, "backfilled": d in late} for d in days for s in symbols]


def runs_of(days: list[int], n: int = 2) -> pl.DataFrame:
    return pl.DataFrame([{"ts_us": d, "trading": n, "expected": n, "have": n, "collected_us": d + DAY + 20 * U.MIN_US,
                          "known_us": d + DAY + 20 * U.MIN_US, "backfilled": False} for d in days], schema=U.RUN_SCHEMA)


def compare(rest: list[dict], arch: list[dict], days: list[int]) -> dict:
    a = pl.DataFrame(arch).select("symbol", "open_time_us", *U.COMPARED, "trades")
    return U.parity(pl.DataFrame(rest, schema=U.SCHEMA), runs_of(days), a)


SEVEN = [us(2026, 12, d) for d in range(10, 17)]


def test_equal_needs_seven_days_and_the_tolerance_is_relative():
    r = rest_rows(SEVEN)
    p = compare(r, r, SEVEN)
    assert (p["verdict"], p["days_on_time"], p["compared"], p["equal"], p["differences"]) == ("equal", 7, 14, 14, [])
    assert compare(r[:-2], r[:-2], SEVEN)["verdict"] == "not yet"
    near = [dict(x, quote_volume=x["quote_volume"] * (1 + 9e-10)) for x in r]
    assert compare(r, near, SEVEN)["equal"] == 14
    far = [dict(x, quote_volume=x["quote_volume"] * (1 + 2e-9)) if x is r[3] else x for x in r]
    p = compare(r, far, SEVEN)
    assert p["equal"] == 13 and p["verdict"] == "not equal"
    d = p["differences"][0]
    assert (d["day"], d["symbol"], d["field"], d["on_time"]) == ("2026-12-11", "BUSDT", "quote_volume", True)
    assert d["rel"] == pytest.approx(2e-9, rel=1e-3) and len(p["differences"]) == 1


def test_the_999_per_mille_line_still_lists_the_difference():
    names = tuple(f"C{i}USDT" for i in range(1000))
    r = rest_rows(SEVEN, names)
    for bad, verdict in ((7, "equal"), (8, "not equal")):
        p = compare(r, [dict(x, close=1.6) if i < bad else x for i, x in enumerate(r)], SEVEN)
        assert p["verdict"] == verdict and len(p["differences"]) == bad


def test_every_compared_field_counts_and_a_missing_value_is_a_difference():
    r = rest_rows(SEVEN[:1], ("AUSDT",))
    for c in U.COMPARED:
        assert [d["field"] for d in compare(r, [dict(r[0], **{c: 9.0})], SEVEN)["differences"]] == [c]
        assert [d["field"] for d in compare(r, [dict(r[0], **{c: None})], SEVEN)["differences"]] == [c]


def test_missing_bars_dead_contracts_foreign_perps_and_late_reads():
    d = SEVEN[0]
    rest = rest_rows([d], ("AUSDT", "NEWUSDC"))
    arch = rest_rows([d], ("AUSDT", "GONEUSDT", "DEADUSDT"))
    arch[2]["trades"] = 0
    p = compare(rest, arch, [d])
    assert (p["compared"], p["equal"], p["not_in_archive"]) == (2, 1, ["NEWUSDC"]) and p["days"][0]["dead"] == 1
    assert [(x["symbol"], x["field"]) for x in p["differences"]] == [("GONEUSDT", "no REST bar")]
    # read late: shown apart, listed, and never part of the verdict's share
    late = rest_rows([d], ("AUSDT",), late=(d,))
    p = compare(late, [dict(late[0], close=9.0)], [])
    assert (p["compared"], p["late"], p["late_equal"], p["days_on_time"]) == (0, 1, 0, 0)
    assert p["share"] is None and not p["differences"][0]["on_time"]


def test_the_report_reads_day_and_month_files_and_waits_for_the_archive(lake):
    run(Binance(RUN))
    d = json.loads((lake / "reports" / U.SOURCE / "latest.json").read_text())
    assert d["compared"] == 0 and d["days"] == [] and "Not compared yet" in d["headline"]
    got = bars()
    put_archive(lake, "BTCUSDT", "2026-12-21", [got["BTCUSDT", D21]])
    put_archive(lake, "BTCUSDT", "2026-12-22", [dict(got["BTCUSDT", D22], close=48020.3)])
    put_archive(lake, "SKYUSDT", "2026-12", [got["SKYUSDT", x] for x in (D20, D21, D22)]
                + [dict(got["SKYUSDT", D20], open_time_us=us(2026, 12, 5))])
    d = U.write_report(us(2026, 12, 24, 0, 20))
    assert [x["day"] for x in d["days"]] == ["2026-12-20", "2026-12-21", "2026-12-22"]
    assert (d["compared"], d["equal"], d["late"], d["late_equal"], d["verdict"]) == (2, 1, 3, 3, "not yet")
    assert d["days"][0]["not_in_archive"] == 1 and d["status"] == "watch" and d["differences_n"] == 1
    md = (lake / "reports" / U.SOURCE / "latest.md").read_text(encoding="utf-8")
    assert "| 2026-12-22 | BTCUSDT | close | 48020.2 | 48020.3 | 2.1e-06 | on time |" in md and "\u2014" not in md
    assert "Too early to judge (7 days needed): 1 of 2 symbol days equal" in md
    rows = (lake / "reports" / U.SOURCE / "differences.csv").read_text().splitlines()
    assert len(rows) == 2 and rows[1].startswith("2026-12-22,BTCUSDT,close,48020.2,48020.3,")


def test_the_decision_day_used_and_the_one_possible(lake):
    run(Binance(RUN))
    sig = lake / "signals" / "m4_perps" / "2026-12-23.json"
    sig.parent.mkdir(parents=True)
    sig.write_text(json.dumps({"as_of_ms": D21 // 1000, "generated_ms": us(2026, 12, 23, 5, 15) // 1000}))
    old = sig.with_name("2026-12-22.json")                  # before the collector's first run
    old.write_text(json.dumps({"as_of_ms": D20 // 1000, "generated_ms": us(2026, 12, 22, 5, 15) // 1000}))
    o = lake / "paper" / "m4_hl_small" / "orders" / "2026-12-23.json"
    o.parent.mkdir(parents=True)
    o.write_text(json.dumps({"decision_day": "2026-12-21"}))
    dec = U.decisions(U.stored("runs"), us(2026, 12, 23, 12))
    assert dec == [
        {"run": "2026-12-23", "book": "m4_perps", "used": "2026-12-21", "age_d": 2, "could": "2026-12-22", "could_age_d": 1},
        {"run": "2026-12-23", "book": "m4_hl_small", "used": "2026-12-21", "age_d": 2, "could": "2026-12-22",
         "could_age_d": 1},
        {"run": "2026-12-22", "book": "m4_perps", "used": "2026-12-20", "age_d": 2, "could": None, "could_age_d": None}]
    md = U.markdown(U.parity(U.stored(), U.stored("runs"), U.archive([])), dec, us(2026, 12, 23, 12))
    assert "| 2026-12-23 | 12-21 (2 d), could 12-22 (1 d) |  |  | 12-21 (2 d), could 12-22 (1 d) |  |" in md
    assert "| 2026-12-22 | 12-20 (2 d), no bars yet |" in md


# ---------------------------------------------------------------- the job table

def test_job_and_feed_are_in_the_table():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["um-daily-rest"]
    assert job["command"] == "python -m lab.collect.um_daily_rest" and job["kind"] == "lab" and job["code"]
    assert job["image"] == "pythia-lab" and "heavy" not in job["locks"] and job["enabled"]
    # both runs over before 04:00 UTC even at their time limit, and after the bar counts as closed
    assert job["schedule"] == "15 0,2 * * *" and U.SETTLE_US < 15 * U.MIN_US
    assert 2 * 3600 + 15 * 60 + jobs.parse_duration("45m") < 4 * 3600 and U.RUN_MAX_S < jobs.parse_duration("45m")
    f = next(f for f in t.feeds if f["name"] == "um-daily-rest")
    assert f["status"] == "free/um_daily_rest/health.json" and f["job"] == "um-daily-rest"
    assert f["max_age_s"] == 51 * 3600 and f["max_gaps"] == 0
