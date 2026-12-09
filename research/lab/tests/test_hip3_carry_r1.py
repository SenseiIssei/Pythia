"""R1 (lab.experiments.hip3_carry_r1, lab.collect.stocks_1d, hip3_1d's hourly closes) on a synthetic lake: the
collector's closed days and splits, the funding signal, the fills (stock at the close, perp at the next 00:00 UTC),
funding and costs, the exits, the liquidity and split filters, the lockbox cut, the reading rule and the trial
registered first.

Run from research/lab:  python -m pytest tests/test_hip3_carry_r1.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, datetime, timedelta, timezone

import polars as pl
import pytest

from lab import metrics
from lab.collect import hip3_1d, pit, stocks_1d
from lab.experiments import hip3_carry_r1 as R

DAY, H = pit.DAY_US, pit.HOUR_US
START = date(2026, 1, 5)
END = date(2026, 7, 10)                          # past the cut, must not be read


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def hlp_raw(rate=0.05):
    t0 = pit.us_of(date(2025, 1, 1)) // 1000
    step = 7 * 86_400_000
    v, pnl, rv, rp = 1e6, 0.0, [], []
    for i in range(160):
        rv.append([t0 + i * step, v])
        rp.append([t0 + i * step, pnl])
        g = v * ((1 + rate) ** (7 / 365) - 1)
        v, pnl = v + g, pnl + g
    return {"value": rv, "pnl": rp, "btc": [[t0 + i * step, 1.0] for i in range(160)]}


def lake(tmp_path, rates=None, px=None, vol=50_000.0, splits=(), no_yahoo=(), hourly=None):
    """Markets TSLA, NVDA, AAPL at 100 (or px[m](d)); hourly funding rates[m](t_us) (default 0); daily perp candles
    every day, stock closes on US market days; splits [(m, day)]; markets in no_yahoo without stock closes; hourly
    closes {m: f(t_us)} from 2026-05-15."""
    rates = rates or {}
    px = px or {}
    free = tmp_path / "free"
    (free / "hip3_1d").mkdir(parents=True)
    (free / "stocks_1d").mkdir(parents=True)
    cands, funds, closes, hrs = [], [], [], []
    for m in ("TSLA", "NVDA", "AAPL"):
        d = START
        while d <= END:
            p = px.get(m, lambda d: 100.0)(d)
            cands.append((f"xyz:{m}", pit.us_of(d), p, vol))
            if R.market_day(d) and m not in no_yahoo:
                closes.append((m, pit.us_of(d), p, p))
            d += timedelta(days=1)
        f = rates.get(m, lambda t: 0.0)
        funds += [(f"xyz:{m}", t, f(t)) for t in range(pit.us_of(START) + H, pit.us_of(END), H)]
        if hourly and m in hourly:
            hrs += [(f"xyz:{m}", t, hourly[m](t)) for t in range(pit.us_of(date(2026, 5, 15)), pit.us_of(END), H)]
    cdf = pl.DataFrame(cands, schema=["coin", "ts_us", "close", "volume"], orient="row").with_columns(
        open=pl.col("close"), high=pl.col("close"), low=pl.col("close"))
    pit.stamp(cdf, 0, known=pl.col("ts_us") + DAY, backfilled=True).write_parquet(free / "hip3_1d" / "candles.parquet")
    pl.DataFrame(funds, schema=["coin", "ts_us", "funding_rate"], orient="row").write_parquet(
        free / "hip3_1d" / "funding.parquet")
    if hrs:
        pl.DataFrame(hrs, schema=["coin", "ts_us", "close"], orient="row").write_parquet(
            free / "hip3_1d" / "hourly.parquet")
    pl.DataFrame(closes, schema=["coin", "ts_us", "close", "adjclose"], orient="row").write_parquet(
        free / "stocks_1d" / "closes.parquet")
    if splits:
        pl.DataFrame([(m, pit.us_of(d)) for m, d in splits], schema=["coin", "ts_us"], orient="row").write_parquet(
            free / "stocks_1d" / "splits.parquet")
    return free


def only(data, keep):
    return {**data, "perp": {k: v for k, v in data["perp"].items() if k in keep}}


def test_collectors():
    now = pit.us_of(date(2026, 1, 8)) + 3600 * 10**6
    ts = [int(datetime(2026, 1, d, 14, 30, tzinfo=timezone.utc).timestamp()) for d in (6, 7, 8)]
    payload = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [{"close": [10.0, None, 12.0]}],
                                                                       "adjclose": [{"adjclose": [9.0, 11.0, 12.0]}]},
                                     "events": {"splits": {"1": {"date": ts[0], "numerator": 2, "denominator": 1}}}}]}}
    rows, sp = stocks_1d.parse("TSLA", payload, now)
    assert [r["ts_us"] for r in rows] == [pit.us_of(date(2026, 1, 6))]         # None and today left out
    assert sp == [{"coin": "TSLA", "ts_us": pit.us_of(date(2026, 1, 6)), "numerator": 2.0, "denominator": 1.0}]
    assert "TSLA" in stocks_1d.symbols() and "XYZ100" not in stocks_1d.symbols()
    end = pit.us_of(date(2026, 1, 2)) // 1000
    raw = [{"t": end - 2 * 3_600_000, "c": "1"}, {"t": end - 3_600_000, "c": "2"}, {"t": end, "c": "3"}]
    assert [r["close"] for r in hip3_1d.hourly_rows("xyz:TSLA", raw, end)] == [1.0, 2.0]


def test_signal_and_filters(tmp_path):
    free = lake(tmp_path, rates={"TSLA": lambda t: 3e-5}, splits=[("NVDA", date(2026, 3, 2))], no_yahoo=("AAPL",))
    data = R.load(free)
    assert data["max_ts"] <= R.CUT_US
    used, left = R.universe(data)
    assert used == ["TSLA"] and left["NVDA"].startswith("split") and left["AAPL"] == "no Yahoo closes"
    assert "HOOD" in left
    days = R.signal_days(data, used)
    assert days[0] == START + timedelta(days=7) and days[-1] == R.LAST_DAY
    assert R.g_at(data["fund"]["TSLA"], R.pit.us_of(days[0])) == pytest.approx(3e-5 * 8760)
    assert R.g_at(data["fund"]["TSLA"], R.pit.us_of(days[0]) - DAY) is None


def test_fills_funding_costs_and_end(tmp_path):
    jump = date(2026, 3, 3)
    free = lake(tmp_path, rates={"TSLA": lambda t: 3e-5},
                px={"TSLA": lambda d: 110.0 if d >= jump else 100.0})
    data = R.load(free)
    used, _ = R.universe(data)
    days = R.signal_days(data, used)
    sim = R.simulate(data, used, days)
    t = sim["trips"]
    assert len(t) == 1 and t[0]["entry"] == str(days[0]) and t[0]["exit"] == str(R.LAST_DAY) and t[0]["why"] == "end"
    fill = (9 + 3 + 0 + 2) / 1e4 * R.LEG
    assert sim["r"][0] == pytest.approx(-fill)                                  # the entry day carries only costs
    assert t[0]["costs"] == pytest.approx(-2 * fill)
    assert t[0]["price"] == pytest.approx(0.0, abs=1e-12)                       # the stock and the perp jump together
    held_days = (R.LAST_DAY - days[0]).days
    base = R.LEG * 24 * 3e-5 * held_days                                        # funding on the notional: 100 then 110
    assert base < t[0]["funding"] < 1.1 * base
    assert sim["pair_days"] == held_days


def test_exit_on_negative_funding_and_liquidity(tmp_path):
    turn = pit.us_of(date(2026, 2, 2))
    free = lake(tmp_path, rates={"TSLA": lambda t: 3e-5 if t < turn else -3e-5})
    data = R.load(free)
    used, _ = R.universe(data)
    sim = R.simulate(data, used, R.signal_days(data, used))
    t = sim["trips"][0]
    assert t["why"] == "signal" and t["g_out"] < R.G_OUT and date(2026, 2, 3) <= date.fromisoformat(t["exit"]) <=         date(2026, 2, 6)
    assert len(sim["trips"]) == 1
    thin = R.load(lake(tmp_path / "thin", rates={"TSLA": lambda t: 3e-5}, vol=1_000.0))
    assert R.simulate(thin, ["TSLA"], R.signal_days(thin, ["TSLA"]))["trips"] == []


def test_run_registers_first_and_reads(tmp_path):
    free = lake(tmp_path, rates={"TSLA": lambda t: 3e-5}, hourly={"TSLA": lambda t: 99.0})
    o = R.run(free=free, raw_hlp=hlp_raw(0.05))
    assert {t["id"] for t in R.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    assert o["reading"]["verdict"] == "not worth it"
    assert "at least 20 round trips and 300 pair-days" in o["reading"]["failed"]
    assert o["hlp_year"] == pytest.approx(0.05, abs=0.005)
    assert o["post_close"]["all"]["mean"] == pytest.approx(-(100 / 99 - 1))     # the short loses when the perp rises
    assert o["summary"]["parts"]["funding"] > 0
    assert "## Reading" in R.markdown(json.loads(json.dumps(o, default=str)))


def test_reading_rule():
    s = {"trips": 25, "pair_days": 400, "a_year": 0.12, "boot5": 1e-5, "halves": [0.02, 0.03]}
    assert R.reading(s, 0.10)["verdict"] == "worth a forward paper book"
    assert R.reading({**s, "pair_days": 299}, 0.10)["failed"] == ["at least 20 round trips and 300 pair-days"]
    assert R.reading(s, 0.15)["failed"] == ["above 8 % a year and above HLP over the same days"]
    assert R.reading(s, None)["verdict"] == "not worth it"
