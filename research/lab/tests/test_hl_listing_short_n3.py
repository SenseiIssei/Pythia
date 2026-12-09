"""N3 (lab.experiments.hl_listing_short_n3, lab.collect.hl_perps_1d) on a synthetic lake: closed candles only, the
event rules (launch batch, late funding, day L + 2), the trade's parts, the squeeze stop, a delisting inside the hold,
the lockbox cut, the reading rule, the 150 USD account and the trials registered first.

Run from research/lab:  python -m pytest tests/test_hl_listing_short_n3.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import hl_perps_1d as C
from lab.collect import pit
from lab.experiments import hl_listing_short_n3 as N

DAY = pit.DAY_US
H = pit.HOUR_US


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def test_collector_keeps_closed_days_and_delisted_perps():
    meta = {"universe": [{"name": "BTC"}, {"name": "OLD", "isDelisted": True}]}
    assert C.perps(meta) == [{"coin": "BTC", "delisted": False}, {"coin": "OLD", "delisted": True}]
    now = pit.us_of(date(2026, 1, 3)) // 1000 + 1000
    raw = [{"t": pit.us_of(date(2026, 1, d)) // 1000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1} for d in (1, 2, 3)]
    assert len(C.candle_rows("BTC", raw, now)) == 2


def lake(tmp_path, n_new=50, drift=-0.003, fund=2e-5):
    """BTC flat from 2023-05-12; n_new listings from 2023-06-05 every 14 days falling `drift` a day; an early coin
    (May 2023), a pre-launch hyperp (funding 20 days after its first candle), a squeeze (+60 % on day 6), a coin
    delisted on day 10, and candles and funding after the cut that must not be read."""
    free = tmp_path / "free"
    (free / "hl_perps_1d").mkdir(parents=True)
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    fdir.mkdir(parents=True)
    rows, metas = [], []

    def coin(name, start, prices, highs=None, f=fund, fund_start=None):
        metas.append({"coin": name, "delisted": False})
        for j, p in enumerate(prices):
            t = pit.us_of(start + timedelta(days=j))
            hi = highs[j] if highs is not None else p * 1.001
            rows.append((name, t, p, hi, p * 0.999, p, 1.0))
        fs = pit.us_of(fund_start or start)
        ts = list(range(fs + H, pit.us_of(start) + len(prices) * DAY + 1, H))
        pl.DataFrame({"ts_us": ts, "coin": [name] * len(ts), "funding_rate": [f] * len(ts)}).write_parquet(
            fdir / f"{name}.parquet")

    btc_days = (date(2026, 7, 10) - date(2023, 5, 12)).days
    coin("BTC", date(2023, 5, 12), [30_000.0] * btc_days, f=1e-5)
    for k in range(n_new):
        coin(f"NEW{k}", date(2023, 6, 5) + timedelta(days=14 * k), [10.0 * (1 + drift) ** j for j in range(60)])
    coin("EARLY", date(2023, 5, 20), [5.0] * 60)
    coin("HYPERP", date(2024, 3, 1), [2.0] * 60, fund_start=date(2024, 3, 21))
    sq = [1.0] * 60
    hs = [1.0] * 60
    hs[6] = 1.6
    coin("SQUEEZE", date(2024, 6, 3), sq, highs=hs)
    coin("GONE", date(2024, 9, 2), [3.0] * 10)
    late = [(n, t, p, h, lo, c, v) for (n, t, p, h, lo, c, v) in rows if n == "BTC" and t + DAY > N.CUT_US]
    assert late                                        # BTC's candles after the cut are in the file
    df = pl.DataFrame(rows, schema=["coin", "ts_us", "open", "high", "low", "close", "volume"], orient="row")
    pit.stamp(df, 0, known=pl.col("ts_us") + DAY, backfilled=True).write_parquet(free / "hl_perps_1d" / "candles.parquet")
    (free / "hl_perps_1d" / "meta.json").write_text(json.dumps({"at_us": 0, "perps": metas}), encoding="utf-8")
    return free


def test_events_follow_the_rules(tmp_path):
    data = N.load(lake(tmp_path))
    assert data["max_ts"] <= N.CUT_US
    evs, left = N.universe(data)
    names = {e["coin"] for e in evs}
    assert "EARLY" not in names and left["before"] == 1
    assert [x["coin"] for x in left["late_funding"]] == ["HYPERP"]
    assert {"SQUEEZE", "GONE", "NEW0"} <= names and "BTC" not in names


def test_trade_parts_stop_and_delisting(tmp_path):
    data = N.load(lake(tmp_path))
    evs = {e["coin"]: e for e in N.universe(data)[0]}
    t = N.trade(evs["NEW0"], data, 30)
    assert t["coin_px"] == pytest.approx(1 - (1 - 0.003) ** 30, rel=1e-9) and t["btc_px"] == 0
    assert t["funding"] == pytest.approx(30 * 24 * (2e-5 - 1e-5), rel=1e-6)
    assert t["cost"] == pytest.approx(-(2 * (4.5 + 15) + 2 * (4.5 + 1)) / 1e4)
    s = N.trade(evs["SQUEEZE"], data, 30)
    assert s["why"] == "stop" and s["coin_px"] == pytest.approx(-0.40) and s["exit"] == "2024-06-09"
    g = N.trade(evs["GONE"], data, 30)
    assert g["why"] == "delisted" and g["exit"] == "2024-09-11"


def test_run_registers_first_and_reads(tmp_path):
    o = N.run(free=lake(tmp_path))
    assert {t["id"] for t in N.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    x = o["rules"]["h30"]
    assert x["summary"]["events"] >= 40 and x["summary"]["stops"] == 1 and x["summary"]["delisted"] == 1
    assert x["summary"]["mean"] > 0.01                     # the synthetic listings fall 0.3 % a day
    assert x["account"]["taken"] > 0 and x["account"]["most_open"] >= 1
    assert x["reading"]["verdict"] in ("worth a forward paper book", "not worth it")
    assert "## Reading" in N.markdown(json.loads(json.dumps(o, default=str)))


def test_a_flat_listing_fails(tmp_path):
    o = N.run(free=lake(tmp_path, drift=0.0, fund=1e-5), register=False)
    r = o["rules"]["h30"]["reading"]
    assert r["verdict"] == "not worth it" and "mean net above 100 bps" in r["failed"]


def test_reading_rule():
    s = {"events": 60, "mean": 0.02, "t": 2.5, "boot5": 0.004, "halves": [{"mean": 0.01}, {"mean": 0.03}]}
    assert N.reading(s)["verdict"] == "worth a forward paper book"
    assert N.reading({**s, "events": 39})["failed"] == ["at least 40 events"]
    assert N.reading({**s, "boot5": -0.001})["failed"] == ["t above 2 and month bootstrap 5th percentile above 0"]
