"""The missing inputs of the HIP-4 record (results/hip4_inputs_prereg.md) on made-up answers in the sources' format, no
network: Deribit's expiries up to 3 days ahead beside an unchanged surface (lab.collect.deribit_vol), HYPE's minutes
beside F1's and F2's coins (lab.collect.hl_candles), one line per input in the report of lab.collect.hip4.

Run from research/lab:  python -m pytest tests/test_hip4_inputs.py
"""

from __future__ import annotations

import json
import math
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from scipy.stats import norm

from lab import report
from lab.collect import deribit_vol as V
from lab.collect import hip4, hl_candles as rec, pit
from lab.experiments import stinkbid_s1 as s1
from lab.ops import jobs, overview, trial_audit
from lab.paper import stinkbid as f1, stinkbid_f2 as f2

TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
FIXTURE = Path(__file__).parent / "fixtures/free_d2/deribit_book_btc.json"
H, D, M = pit.HOUR_US, pit.DAY_US, 60_000_000
RUN = datetime(2026, 12, 28, 10, 5, tzinfo=timezone.utc)
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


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
    return int(t.timestamp() * 1e6)


GOLDEN = {"atm_7": 0.36860399353670636, "rr25_7": -0.03224926931051586, "days_7": 7.0, "atm_30": 0.36799503862681876,
          "rr25_30": -0.036088028053902155, "days_30": 30.0, "atm_90": 0.3763251409981685, "rr25_90": -0.029224415822522387,
          "days_90": 90.0, "oi_call": 245919.2, "oi_put": 147877.4, "pc_oi": 0.6013251506999047, "n_options": 876}


# ---------------------------------------------------------------- Deribit's short expiries

def smile(k: float, fwd: float) -> float:
    return 0.55 - 0.8 * math.log(k / fwd)


def price(fwd, k, iv, t, kind):
    s = iv * math.sqrt(t)
    d1 = math.log(fwd / k) / s + s / 2
    call = fwd * norm.cdf(d1) - k * norm.cdf(d1 - s)
    return call if kind == "C" else call - fwd + k


def chain(at: datetime, end: datetime, fwd=48_260.0, step=500.0, n=8, name="BTC", coin=True, off=0.02, **change) -> list[dict]:
    """Calls and puts of one expiry at n strikes a side, the bid and ask `off` of volatility around the mark. `change`:
    {"<strike><C|P>": fields} over a line."""
    t = (end - at).total_seconds() / (365 * 86400)
    mid = round(fwd / step) * step
    out = []
    for i in range(-n, n + 1):
        for kind in "CP":
            k = mid + i * step
            iv, unit = smile(k, fwd), fwd if coin else 1.0
            o = {"instrument_name": f"{name}-{end.day}{MONTHS[end.month - 1]}{end:%y}-{k:g}-{kind}", "mark_iv": iv * 100,
                 "underlying_price": fwd, "open_interest": 1.0, "creation_timestamp": int(at.timestamp() * 1000),
                 "bid_price": price(fwd, k, iv - off, t, kind) / unit, "ask_price": price(fwd, k, iv + off, t, kind) / unit}
            out.append(o | change.get(f"{k:g}{kind}", {}))
    return out


def at8(day: int) -> datetime:
    return datetime(2026, 12, 28, 8, tzinfo=timezone.utc) + timedelta(days=day)


FAR = [at8(4), at8(11), at8(32), at8(88)]


class Deribit:
    """The public API: `book` the options by currency, `down` the currencies that fail."""

    def __init__(self, at=RUN, near=(1, 2, 3)):
        self.at, self.asked, self.down = at, [], set()
        days = [at8(d) for d in near] + FAR
        sol = [o for e in days for o in chain(at, e, 58.7, 1.0, name="SOL_USDC", coin=False)]
        self.book = {"BTC": [o for e in days for o in chain(at, e)], "ETH": [o for e in days for o in
                     chain(at, e, 1534.0, 20.0, name="ETH")], "USDC": sol + chain(at, days[0], 68.0, 1.0,
                     name="HYPE_USDC", coin=False)}

    def __call__(self, url, body=None, text=False):
        cur = url.split("currency=")[1].split("&")[0]
        if "get_volatility_index_data" in url:
            t = int(self.at.timestamp() * 1000) // 3_600_000 * 3_600_000 - 3_600_000
            return {"result": {"data": [[t, 50, 51, 49, 50]], "continuation": None}}
        self.asked.append(cur)
        if cur in self.down:
            raise RuntimeError("down")
        return {"result": self.book[cur]}

    def run(self, at=None):
        return V.run(fetch=self, now=us(at or self.at))


def short(**where) -> pl.DataFrame:
    df = pit.read("deribit", "short")
    for k, v in where.items():
        df = df.filter(pl.col(k) == v)
    return df.sort("currency", "expiry_us", "ts_us")


def test_every_expiry_up_to_three_days_with_both_ends_of_the_two_hours():
    d = Deribit()
    doc = d.run()
    assert doc["errors"] == {} and "notes" not in doc and d.asked == ["BTC", "ETH", "USDC"]        # one request more: SOL
    df = short()
    assert df.columns == ["ts_us", *V.SHORT, *pit.PIT[1:]] and set(df["currency"]) == {"BTC", "ETH", "SOL"}
    assert short(currency="BTC")["expiry_us"].to_list() == [us(at8(k)) for k in (1, 2, 3)]          # not the one at 4 days
    b = short(currency="BTC").row(0, named=True)
    assert b["hours_left"] == pytest.approx(21 + 55 / 60) and b["hip4_hours_left"] == pytest.approx(19 + 55 / 60)
    assert b["hip4_us"] == us(datetime(2026, 12, 29, 6, tzinfo=timezone.utc)) and b["slot_us"] == us(RUN.replace(minute=0))
    assert b["forward"] == 48_260 and (b["strike_lo"], b["strike_hi"]) == (48_000, 48_500)
    assert b["atm_iv"] == pytest.approx(0.55, abs=1e-3) and b["iv_lo"] == pytest.approx(smile(48_000, 48_260))
    assert (b["n_options"], b["n_quoted"]) == (34, 34)
    assert (b["quote_strike"], b["quote_kind"]) == (48_500, "C")                                   # out of the money
    assert b["bid_iv"] == pytest.approx(b["iv_hi"] - 0.02, abs=1e-6)
    assert b["ask_iv"] == pytest.approx(b["iv_hi"] + 0.02, abs=1e-6)
    assert b["call25_strike"] > 48_500 and b["put25_strike"] < 48_000
    assert b["rr25"] == pytest.approx(smile(b["call25_strike"], 48_260) - smile(b["put25_strike"], 48_260)) and b["rr25"] < 0
    s = short(currency="SOL").row(0, named=True)                                                   # quoted in dollars
    assert s["forward"] == 58.7 and s["quote_strike"] == 59 and s["ask_iv"] - s["bid_iv"] == pytest.approx(0.04, abs=1e-6)
    assert df["ts_us"].to_list() == [us(RUN)] * df.height == [pit.read("deribit", "surface")["ts_us"][0]] * df.height


def test_no_expiry_under_three_days_stores_nothing_and_leaves_the_surface():
    doc = Deribit(near=()).run()
    assert not pit.path("deribit", "short").exists() and doc["errors"] == {}
    assert set(doc["notes"]) == {"short BTC", "short ETH", "short SOL"}
    assert pit.read("deribit", "surface").height == 2 and doc["tables"]["short"]["rows"] == 0


def test_an_expiry_inside_the_next_hour_and_one_that_just_ended():
    at = datetime(2026, 12, 29, 7, 5, tzinfo=timezone.utc)
    d = Deribit(at)
    d.run()
    b = short(currency="BTC").row(0, named=True)
    assert b["hours_left"] == pytest.approx(55 / 60) and b["hip4_hours_left"] == pytest.approx(-65 / 60)
    assert b["atm_iv"] == pytest.approx(0.55, abs=2e-3) and b["ask_iv"] > b["bid_iv"] > 0
    wide, = V.short_rows(chain(at, at8(1), 48_500.0, 1000.0), us(at), "BTC")                      # no strike near 0.25
    assert wide["rr25"] is wide["call25_iv"] is wide["put25_strike"] is None and wide["atm_iv"] > 0
    late = Deribit(at + timedelta(hours=1), near=(2, 3))
    late.book["BTC"] += chain(at, at8(1))                                                         # still in the answer
    late.run()
    assert us(at8(1)) not in short(currency="BTC", ts_us=us(late.at))["expiry_us"].to_list()


def test_an_option_without_a_bid_is_not_quoted_and_the_next_strike_is_taken():
    d = Deribit()
    none = {"48500C": {"bid_price": None}, "48500P": {"bid_price": 0.0}, "48000P": {"ask_price": None}}
    d.book["BTC"] = chain(RUN, at8(1), **none)
    d.run()
    b = short(currency="BTC").row(0, named=True)
    assert (b["n_options"], b["n_quoted"]) == (34, 31) and (b["quote_strike"], b["quote_kind"]) == (48_000, "C")
    assert b["bid_iv"] == pytest.approx(smile(48_000, 48_260) - 0.02, abs=1e-6)
    assert b["atm_iv"] == pytest.approx(0.55, abs=1e-3)                                            # the mark is still there


def test_nothing_quoted_and_lines_without_their_fields():
    dead = [o | {"bid_price": None, "ask_price": None} for o in chain(RUN, at8(1))]
    b, = V.short_rows(dead + [{"instrument_name": "BTC-odd"}, {}], us(RUN), "BTC")
    assert b["n_quoted"] == 0 and b["bid_iv"] is b["ask_iv"] is b["quote_strike"] is None and b["atm_iv"] > 0
    bare = [{"instrument_name": o["instrument_name"]} for o in dead]
    assert V.short_rows(bare, us(RUN), "BTC") == []
    one, = V.short_rows([o for o in dead if "-50000-" in o["instrument_name"]], us(RUN), "BTC")    # strikes above only
    assert one["strike_lo"] is None and one["atm_iv"] == one["iv_hi"] == pytest.approx(smile(50_000, 48_260))


def test_forwards_that_differ_by_cents_do_not_pick_the_option_in_the_money():
    odd = {"48500P": {"underlying_price": 48_260.9}}
    b, = V.short_rows(chain(RUN, at8(1), **odd), us(RUN), "BTC")
    assert (b["quote_strike"], b["quote_kind"], b["forward"]) == (48_500, "C", 48_260)


def test_a_second_run_in_the_hour_changes_nothing_and_fills_what_was_missing():
    d = Deribit()
    d.down = {"USDC"}
    assert set(d.run()["errors"]) == {"short SOL"} and set(short()["currency"]) == {"BTC", "ETH"}
    before = short()
    d.down = set()
    again = Deribit(RUN + timedelta(minutes=30))
    again.run()
    assert short(ts_us=us(RUN)).equals(before) and set(short(ts_us=us(again.at))["currency"]) == {"SOL"}
    assert short().height == 8 + 1 and pit.read("deribit", "surface").height == 4                  # surface as ever: a row a run
    Deribit(RUN + timedelta(hours=1)).run()
    assert short().height == 2 * 9


def test_a_value_is_never_known_before_the_venue_gave_it():
    d = Deribit()
    d.book = {k: [o | {"creation_timestamp": o["creation_timestamp"] + 40_000} for o in v] for k, v in d.book.items()}
    d.run()
    assert (short()["known_us"] == us(RUN) + 40_000_000).all() and (short()["quote_us"] == short()["known_us"]).all()
    b = short().row(0, named=True)
    assert b["hours_left"] == pytest.approx((b["expiry_us"] - b["quote_us"]) / H)


def test_surface_is_byte_identical_with_and_without_the_short_part(tmp_path, monkeypatch):
    out = {}
    for name in ("with", "without"):
        monkeypatch.setattr(pit, "FREE", tmp_path / name)
        if name == "without":
            monkeypatch.setattr(V, "short_rows", lambda *a, **k: 1 / 0)
        for k in range(3):
            doc = Deribit(RUN + timedelta(hours=k)).run()
        assert ("short" in doc["errors"]) == (name == "without") and "surface" not in doc["errors"]
        out[name] = pit.path("deribit", "surface").read_bytes()
    assert out["with"] == out["without"]


def test_surface_keeps_its_columns_and_the_values_from_before_the_change():
    book = json.loads(FIXTURE.read_text())
    now = book["recorded_ms"] * 1000
    V.run(fetch=lambda url, *a: {"result": {"data": []} if "volatility" in url else
                                 book["result"] if "currency=BTC" in url else []}, now=now)
    df = pit.read("deribit", "surface")
    assert df.columns == ["ts_us", "currency", "atm_7", "atm_30", "atm_90", "rr25_7", "rr25_30", "rr25_90", "days_7", "days_30",
                          "days_90", "oi_call", "oi_put", "pc_oi", "n_options", "collected_us", "known_us", "backfilled"]
    r = df.row(0, named=True)
    assert {k: r[k] for k in GOLDEN} == pytest.approx(GOLDEN, rel=1e-12)
    assert short()["n_quoted"].to_list() == [0] * short().height and short()["atm_iv"].is_between(0.1, 1.5).all()


def test_a_failed_short_part_is_red_and_no_failed_job(lake, monkeypatch):
    d = Deribit()
    d.run()
    t = jobs.load_table(TABLE)
    t.data = lake
    feed = next(f for f in t.feeds if f["name"] == "deribit")
    for errors, code in (({"short": "x", "short SOL": "x", "dvol": "x"}, 0), ({"dvol": "x", "surface": "x", "short": "x"}, 1)):
        monkeypatch.setattr(V, "run", lambda dry, errors=errors: {"errors": errors})
        assert V.main([]) == code
    p = pit.FREE / "deribit/health.json"
    doc = json.loads(p.read_text())
    p.write_text(json.dumps(doc | {"at": RUN.strftime("%Y-%m-%dT%H:%M:%SZ")}))
    assert jobs.feed_check(t, feed, RUN + timedelta(minutes=1))[1]
    p.write_text(json.dumps(doc | {"at": RUN.strftime("%Y-%m-%dT%H:%M:%SZ"), "errors": {"short SOL": "down"}}))
    assert not jobs.feed_check(t, feed, RUN + timedelta(minutes=1))[1]


# ---------------------------------------------------------------- HYPE's minutes

NOW = f1.START_US + 5 * D + 50 * M


def candles(url, body=None, text=False, skip=(), down=()):
    r = body["req"]
    if r["coin"] in down:
        raise RuntimeError("down")
    lo, hi = r["startTime"] * 1000, r["endTime"] * 1000
    return [{"t": t // 1000, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3"}
            for t in range(lo - lo % M, hi + 1, M) if not (r["coin"] == "HYPE" and t in skip)]


def test_hype_is_asked_last_and_its_coins_are_nobodys():
    assert rec.COINS == rec.JUDGED + ("HYPE",) and len(rec.JUDGED) == 20
    assert "HYPE" not in s1.COINS and "HYPE" not in f2.COINS
    rec.run(fetch=candles, now=NOW)
    df = pit.read("hl_candles", "m1").filter(pl.col("coin") == "HYPE")
    assert df.height == 3 * 1440 and df["ts_us"].max() + M <= NOW


@pytest.mark.parametrize("hole, down, says", [
    (range(0, 3), (), "lowest closed day 100.0%, 0 hours missing in 7 days, newest minute 1 min old"),
    (range(60, 60 + 5 * 60), (), "lowest closed day 79.2%, 5 hours missing in 7 days"),
    (range(0, 0), ("HYPE",), "no minutes stored; RuntimeError: down")])
def test_what_hype_lacks_is_a_note_and_the_row_stays_as_without_it(lake, monkeypatch, hole, down, says):
    day = NOW - NOW % D - D                                                                        # the last closed day
    skip = {day + i * M for i in hole} if len(hole) > 3 else set()
    doc = rec.run(fetch=lambda *a, **k: candles(*a, **k, skip=skip, down=down), now=NOW)
    assert doc["errors"] == {} and says in doc["notes"]["HYPE"]
    h = doc["tables"]["m1"]
    monkeypatch.setattr(rec, "NOTED", ())
    monkeypatch.setattr(rec, "COINS", rec.JUDGED)
    monkeypatch.setattr(pit, "FREE", lake / "bare")
    bare = rec.run(fetch=candles, now=NOW)
    assert all(h[k] == bare["tables"]["m1"][k] for k in ("last_ts_us", "gaps", "red", "missing", "schema_ok"))
    assert h["note"].split(";")[0] == bare["tables"]["m1"]["note"].split(";")[0]
    old = pit.table_health("hl_candles", "m1", ["open", "high", "low", "close"], H, NOW, by="coin")
    assert (old["last_ts_us"], old["gaps"]) == (h["last_ts_us"], h["gaps"])                         # the rule of before
    t = jobs.load_table(TABLE)
    t.data = lake
    p = lake / "free/hl_candles/health.json"
    p.write_text(json.dumps(doc | {"at": datetime.fromtimestamp(NOW / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
    feed = next(f for f in t.feeds if f["name"] == "hl-candles")
    assert jobs.feed_check(t, feed, datetime.fromtimestamp(NOW / 1e6, timezone.utc))[1]
    assert not any("HL-Kerzen" in ln.lead for ln in overview.feeds(lake, NOW // 1000)[1])


def test_a_hype_that_stopped_days_ago_does_not_age_the_row():
    rec.run(fetch=candles, now=NOW)
    doc = rec.run(fetch=lambda *a, **k: candles(*a, **k, down=("HYPE",)), now=NOW + 2 * D)
    h = doc["tables"]["m1"]
    assert doc["errors"] == {} and h["last_ts_us"] >= NOW + 2 * D - 2 * M and h["gaps"] == 0
    assert "newest minute 2881 min old; RuntimeError: down" in doc["notes"]["HYPE"]


def test_the_gaps_of_the_20_still_count():
    rec.run(fetch=candles, now=NOW)
    doc = rec.run(fetch=lambda url, body=None, text=False: [c for c in candles(url, body) if body["req"]["coin"] != "ADA" or
                                                            c["t"] * 1000 >= NOW + 5 * H], now=NOW + 8 * H)
    old = pit.table_health("hl_candles", "m1", ["open"], H, NOW + 8 * H, by="coin")
    assert doc["tables"]["m1"]["gaps"] == old["gaps"] == 4


def test_the_job_fails_when_the_20_do_even_if_hype_answers(monkeypatch):
    monkeypatch.setattr(pit, "paced", lambda pause: lambda *a, **k: candles(*a, **k, down=rec.JUDGED))
    monkeypatch.setattr(pit, "now_us", lambda: NOW)
    assert rec.main([]) == 1


def test_f1_and_f2_replay_the_same_with_and_without_hype(tmp_path, monkeypatch):
    t0, n = f1.START_US - H, 60 + 2 * 1440
    hi = f1.START_US + 2 * D
    t = t0 + np.arange(n, dtype=np.int64) * M
    rows = []
    for k, coin in enumerate(rec.COINS):
        c = np.full(n, 100.0 + k)
        lo = c * 0.9999
        lo[1600 + 7 * k] = c[0] * 0.955                                                            # a fill on every coin
        rows.append(pl.DataFrame({"ts_us": t, "coin": coin, "open": c, "high": c * 1.0001, "low": lo, "close": c, "volume": 1.0}))
    full = pl.concat(rows)
    out = {}
    for name, df in (("without", full.filter(pl.col("coin") != "HYPE")), ("with", full)):
        monkeypatch.setattr(pit, "FREE", tmp_path / name / "free")
        pit.append("hl_candles", "m1", pit.stamp(df, hi), ["coin", "ts_us"])
        root = tmp_path / name
        f1.run(root, now=hi, twin={})
        f2.run(root, now=hi)
        out[name] = {f"{b}/{f}": (root / "paper" / b / f).read_bytes() for b, files in
                     (("stinkbid", ("journal.csv", "fills.csv", "latest.json")),
                      ("stinkbid_f2", ("start.json", "journal.csv", "fills.csv", "latest.json"))) for f in files}
    assert out["with"] == out["without"]
    assert b"BTC" in out["with"]["stinkbid/fills.csv"] and b"XRP" in out["with"]["stinkbid_f2/fills.csv"]
    assert not any(b"HYPE" in v for v in out["with"].values())


# ---------------------------------------------------------------- the report

def test_one_line_per_input_with_counts_only():
    hip4.write_report(us(RUN))
    text = (report.REPORTS / "hip4/latest.md").read_text()
    assert text.count("nothing stored yet") == 4
    for k in (0, 1, 4):                                                                            # 12:05 and 13:05 missing
        Deribit(RUN + timedelta(hours=k)).run()
    now = us(RUN + timedelta(hours=4, minutes=30))
    hole = {now - now % M - k * M for k in range(10, 17)}
    rec.run(fetch=lambda *a, **k: candles(*a, **k, skip=hole), now=now)
    data = hip4.write_report(now)
    rows = {r["input"]: r for r in data["inputs"]}
    assert list(rows) == ["BTC one-day volatility", "ETH one-day volatility", "SOL one-day volatility", "HYPE candles"]
    assert rows["SOL one-day volatility"] == {"input": "SOL one-day volatility", "since": "2026-12-28", "stored": "3 hours",
                                              "missing": "2 hours", "newest": "30 minutes old"}
    assert (rows["HYPE candles"]["stored"], rows["HYPE candles"]["missing"]) == (f"{3 * 1440 - 7} minutes", "7 minutes")
    text = (report.REPORTS / "hip4/latest.md").read_text()
    assert "| BTC one-day volatility | 2026-12-28 | 3 hours | 2 hours | 30 minutes old |" in text
    for v in ("48260", "48,260", "0.55", "58.7"):
        assert v not in text


def test_an_hour_without_an_expiry_inside_a_day_is_no_one_day_volatility():
    Deribit(near=(2, 3)).run()
    assert hip4.input_rows(us(RUN))[0]["stored"] == "0 hours" and short().height == 6


# ---------------------------------------------------------------- the table and the trials

def test_the_jobs_stay_as_they_were():
    t = jobs.load_table(TABLE)
    for name, minute, cmd in (("free-deribit", 5, "deribit_vol"), ("free-hl-candles", 50, "hl_candles")):
        assert t.jobs[name]["command"] == f"python -m lab.collect.{cmd}" and t.jobs[name]["cron"].next_after(RUN).minute == minute
        assert not t.jobs[name].get("env_file")


def test_no_trial_is_declared():
    rows = [d for d in trial_audit.DECLARED if d[0] == "hip4_inputs"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
