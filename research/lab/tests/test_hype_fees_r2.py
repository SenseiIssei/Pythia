"""R2 (lab.experiments.hype_fees_r2) on a synthetic lake: the lockbox cut, V without HYPE, z against the 30 days before
only, the position a day after its signal, funding and costs, the reading rule and the trial registered first.

Run from research/lab:  python -m pytest tests/test_hype_fees_r2.py
"""

from __future__ import annotations

import json
import math
import urllib.request
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import hype_fees_r2 as R

DAY, H = pit.DAY_US, pit.HOUR_US
START, END = date(2025, 1, 1), date(2026, 7, 10)          # END is past the cut, must not be read
N = (R.CUT_US - pit.us_of(START)) // DAY


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def hlp_raw(rate=0.05):
    t0, step = pit.us_of(date(2024, 6, 1)) // 1000, 7 * 86_400_000
    v, pnl, rv, rp = 1e6, 0.0, [], []
    for i in range(160):
        rv.append([t0 + i * step, v])
        rp.append([t0 + i * step, pnl])
        g = v * ((1 + rate) ** (7 / 365) - 1)
        v, pnl = v + g, pnl + g
    return {"value": rv, "pnl": rp, "btc": [[t0 + i * step, 1.0] for i in range(160)]}


def lake(tmp_path, every=9, lift=0.0, fund=1e-5, skip=None):
    """ETH's volume wiggles and is 5 times as large every `every` days; HYPE rises by `lift` on the day after such a
    day (and its own volume is huge and erratic, which V must not see); BTC flat; hourly funding `fund`."""
    free = tmp_path / "free"
    (free / "hl_perps_1d").mkdir(parents=True)
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    fdir.mkdir(parents=True)
    rows, px, i, d = [], 10.0, 0, START
    while d <= END:
        if i and (i - 1) % every == 0:
            px *= 1 + lift
        t = pit.us_of(d)
        if d != skip:
            rows.append(("HYPE", t, px, 1e9 * (1 + i % 5)))
        rows.append(("BTC", t, 100.0, 1.0))
        rows.append(("ETH", t, 10.0, 1e6 * (1 + 0.1 * math.sin(i)) * (5.0 if i % every == 0 else 1.0)))
        d, i = d + timedelta(days=1), i + 1
    df = pl.DataFrame(rows, schema=["coin", "ts_us", "close", "volume"], orient="row")
    df.write_parquet(free / "hl_perps_1d" / "candles.parquet")
    ts = list(range(pit.us_of(START) + H, pit.us_of(END), H))
    for c in ("HYPE", "BTC"):
        pl.DataFrame({"ts_us": [x + 12 for x in ts], "funding_rate": fund}).write_parquet(fdir / f"{c}.parquet")
    return free


def test_load_cut_volume_and_funding(tmp_path):
    d = R.load(lake(tmp_path))
    assert len(d["days"]) == N and d["days"][-1] == date(2026, 6, 30) and d["max_ts"] == R.CUT_US
    assert d["v"][1] == pytest.approx(10.0 * 1e6 * (1 + 0.1 * math.sin(1)) + 100.0)       # ETH and BTC, no HYPE
    assert d["fund"][5] == pytest.approx(24e-5)
    assert d["fund"][-1] == pytest.approx(23e-5)            # the last settlement is stamped just after the cut


def test_gap_stops(tmp_path):
    with pytest.raises(SystemExit):
        R.load(lake(tmp_path, skip=date(2025, 3, 3)))


def test_z_uses_only_the_past():
    v = np.exp(np.random.default_rng(0).normal(size=80))
    z = R.zscores(v)
    assert np.isnan(z[:30]).all() and np.isfinite(z[30:]).all()
    w = np.log(v[10:40])
    assert z[40] == pytest.approx((math.log(v[40]) - w.mean()) / w.std(ddof=1))
    v2 = v.copy()
    v2[41:] *= 100
    assert (R.zscores(v2)[30:41] == z[30:41]).all()


def test_position_and_costs():
    z = np.array([np.nan, 2.0, 2.0, 0.0, 1.0, 0.0])
    pos = R.position(z)
    assert pos.tolist() == [0, 0, 1, 1, 0, 1]                   # a day after its signal, held on while z stays
    assert R.position(z, delay=1).tolist() == [0, 0, 0, 1, 1, 0]
    net, cost = R.book(pos, np.full(6, 0.01), 0.001)
    assert cost.tolist() == pytest.approx([0, 0, 0.001, 0.001, 0, 0.002])     # the last day closes what is open
    assert net.sum() == pytest.approx(0.03 - 0.004)
    t = R.trips([START + timedelta(days=i) for i in range(6)], pos, np.full(6, 0.01), np.zeros(6), net)
    assert [(x["entry"], x["exit"], x["days"]) for x in t] == [("2025-01-02", "2025-01-04", 2),
                                                              ("2025-01-05", "2025-01-06", 1)]


def test_run_finds_a_planted_effect_and_registers_first(tmp_path):
    o = R.run(free=lake(tmp_path, lift=0.01), raw_hlp=hlp_raw())
    assert {t["id"] for t in R.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    s = o["summary"]
    assert s["first"] == str(START + timedelta(days=31)) and s["last"] == "2026-06-30"
    assert s["days_held"] == s["trips"] == o["signal"]["n"][0] >= 50
    assert all(t["price"] == pytest.approx(0.01) and t["net"] == pytest.approx(0.01 - 24e-5 - 11e-4) for t in o["trips"])
    assert o["signal"]["diff"] == pytest.approx(0.01) and o["hlp_year"] == pytest.approx(0.05, abs=0.005)
    assert o["beside"]["a day later"]["a_year"] < 0 < s["a_year"]
    assert "## Verdict" in R.markdown(json.loads(json.dumps(o, default=str)))


def test_no_effect_fails(tmp_path):
    o = R.run(free=lake(tmp_path), raw_hlp=hlp_raw(), register=False)
    assert o["reading"]["verdict"] == "not worth it" and o["summary"]["a_year"] < 0


def test_reading_rule():
    s = {"trips": 25, "days_held": 70, "a_year": 0.3, "boot5": 1e-5, "halves": [0.1, 0.1]}
    assert R.reading(s, {"t": 2.1}, 0.15)["verdict"] == "worth a forward paper book"
    assert R.reading(s, {"t": 1.9}, 0.15)["failed"] == ["HYPE minus BTC better after a signal, Welch's t above 2"]
    assert R.reading(s, {"t": 2.1}, 0.35)["failed"] == ["above 8 % a year and above HLP over the same days"]
    assert R.reading({**s, "days_held": 59}, {"t": 2.1}, 0.15)["failed"] == ["at least 20 round trips and 60 days held"]
