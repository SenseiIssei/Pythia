"""Q1 (lab.experiments.hip3_weekend_q1, lab.collect.hip3_1d) on a synthetic lake: the collector's closed days and
funding pages, the weekend rules (US market days on both sides, Friday volume, the first weekend with 5 markets, the
threshold), the trade's sign, funding and costs, the lockbox cut, the reading rule, the account and the trials
registered first.

Run from research/lab:  python -m pytest tests/test_hip3_weekend_q1.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import hip3_1d as C
from lab.collect import pit
from lab.experiments import hip3_weekend_q1 as Q

DAY = pit.DAY_US
H = pit.HOUR_US
MKTS = ("TSLA", "NVDA", "AAPL", "MSFT", "AMZN", "XYZ100")


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def test_collector_closed_days_and_funding_pages():
    meta = {"universe": [{"name": "xyz:TSLA"}, {"name": "xyz:OLD", "isDelisted": True}]}
    assert C.markets(meta) == [{"coin": "xyz:TSLA", "delisted": False}, {"coin": "xyz:OLD", "delisted": True}]
    now = pit.us_of(date(2026, 1, 3)) // 1000 + 1000
    raw = [{"t": pit.us_of(date(2026, 1, d)) // 1000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1} for d in (1, 2, 3)]
    assert len(C.candle_rows("xyz:TSLA", raw, now)) == 2
    t0 = C.START_MS
    asked = []

    def fetch(url, body):
        asked.append(body["startTime"])
        s = body["startTime"]
        n = C.PAGE if len(asked) == 1 else 3
        return [{"time": s + i * 3_600_000, "fundingRate": "0.0001"} for i in range(n)]
    rows = C.funding_rows("xyz:TSLA", fetch, t0 + 10_000 * 3_600_000)
    assert len(rows) == C.PAGE + 3 and asked[1] == t0 + (C.PAGE - 1) * 3_600_000 + 1


def lake(tmp_path, react=-0.5, n_weeks=40, start=date(2025, 11, 7), thin=None, fund=1e-5):
    """MKTS with candles every day from `start` (a Friday); each weekend market i moves
    w = +-(1.5 + i/2 + 0.2 (week mod 3)) % (sign alternating by week), Monday moves react * w; `thin` gets 1,000 USD of Friday volume; candles and funding after
    the cut that must not be read."""
    free = tmp_path / "free"
    (free / "hip3_1d").mkdir(parents=True)
    rows, frows = [], []
    end = start + timedelta(days=7 * n_weeks)
    for i, m in enumerate(MKTS):
        px, d = 100.0, start
        while d <= max(end, date(2026, 7, 5)):
            wd = d.weekday()
            k = (d - start).days // 7
            w = (0.015 + i * 0.005 + (k % 3) * 0.002) * (1 if k % 2 == 0 else -1)
            if wd == 6:                                  # Sunday's close carries the weekend move
                px = px * (1 + w)
            elif wd == 0:                                # Monday reacts
                px = px * (1 + react * w)
            vol = 1_000.0 if (m == thin and wd == 4) else 50_000.0
            rows.append((f"xyz:{m}", pit.us_of(d), px, px, px, px, vol))
            d += timedelta(days=1)
        ts = list(range(pit.us_of(start) + H, pit.us_of(date(2026, 7, 3)), H))
        frows += [(f"xyz:{m}", t, fund) for t in ts]
    df = pl.DataFrame(rows, schema=["coin", "ts_us", "open", "high", "low", "close", "volume"], orient="row")
    pit.stamp(df, 0, known=pl.col("ts_us") + DAY, backfilled=True).write_parquet(free / "hip3_1d" / "candles.parquet")
    pl.DataFrame(frows, schema=["coin", "ts_us", "funding_rate"], orient="row").write_parquet(
        free / "hip3_1d" / "funding.parquet")
    meta = {"at_us": 0, "dex": "xyz", "markets": [{"coin": f"xyz:{m}", "delisted": False} for m in MKTS + ("GOLD",)]}
    (free / "hip3_1d" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return free


def test_weekend_rules(tmp_path):
    data = Q.load(lake(tmp_path, thin="AMZN"))
    assert data["max_ts"] <= Q.CUT_US
    wk = Q.weekends(data)
    sats = [e["sat"] for e in wk]
    assert sats[0] == "2025-11-08"
    assert "2026-01-17" not in sats                       # Monday 2026-01-19 is Martin Luther King Jr. Day
    assert "2026-04-04" not in sats                       # Good Friday 2026-04-03
    assert all("AMZN" not in {r["m"] for r in e["rows"]} for e in wk)     # 1,000 USD on the Friday
    assert sats[-1] <= "2026-06-27"


def test_trade_sign_funding_costs(tmp_path):
    data = Q.load(lake(tmp_path, react=-0.5, fund=1e-5))
    wk = Q.weekends(data)
    pos = Q.positions(wk, -1)
    p = next(x for x in pos if x["m"] == "TSLA" and x["sat"] == "2025-11-08")
    assert p["w"] == pytest.approx(0.015) and p["px"] == pytest.approx(0.0075, rel=1e-9)   # short, Monday -0.75 %
    assert p["fund"] == pytest.approx(24 * 1e-5)                         # the short receives positive funding
    assert p["cost"] == pytest.approx(-24e-4)
    assert not any(x["m"] == "TSLA" for x in Q.positions(wk, -1, k=0.02) if x["sat"] == "2025-11-08")


def test_run_registers_first_and_fade_passes_on_reversal(tmp_path):
    o = Q.run(free=lake(tmp_path, react=-0.5))
    assert {t["id"] for t in Q.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    f, g = o["rules"]["fade"], o["rules"]["follow"]
    assert f["summary"]["weekends"] >= 25 and f["summary"]["positions"] >= 150
    assert f["reading"]["verdict"] == "worth a forward paper book"
    assert g["reading"]["verdict"] == "not worth it" and o["slope"]["slope"] == pytest.approx(-0.5, abs=1e-6)
    assert "GOLD" in o["left_out"] and f["account"]["weekends"] > 0
    assert "## Reading" in Q.markdown(json.loads(json.dumps(o, default=str)))


def test_no_reaction_fails(tmp_path):
    o = Q.run(free=lake(tmp_path, react=0.0), register=False)
    r = o["rules"]["fade"]["reading"]
    assert r["verdict"] == "not worth it" and "mean weekend net above 20 bps" in r["failed"]


def test_reading_rule():
    s = {"weekends": 30, "positions": 200, "mean": 0.003, "t": 2.5, "boot5": 0.001, "halves": [0.002, 0.004]}
    assert Q.reading(s)["verdict"] == "worth a forward paper book"
    assert Q.reading({**s, "positions": 149})["failed"] == ["at least 25 weekends and 150 positions"]
    assert Q.reading({**s, "halves": [0.004, -0.001]})["failed"] == ["both halves positive"]
