"""Q3 (lab.experiments.hip3_gold_q3) on a synthetic lake: the lockbox cut, the z score and the funding gap, the pair's
sign, funding and costs, the exits, the reading rule and the trials registered first. The collectors' --coins filter.

Run from research/lab:  python -m pytest tests/test_hip3_gold_q3.py
"""

from __future__ import annotations

import math
import urllib.request
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import hip3_1d, hl_perps_1d, pit
from lab.experiments import hip3_gold_q3 as Q

DAY, H = pit.DAY_US, pit.HOUR_US
START = date(2025, 12, 1)
END = date(2026, 7, 10)                          # past the cut, must not be read


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))
    # Not the lab's lake: the collectors compare a list of perps with the last one stored there.
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")


def hlp_raw(rate=0.05):
    """HLP's value growing at `rate` a year over 2025 to 2027."""
    t0 = pit.us_of(date(2025, 1, 1)) // 1000
    step = 7 * 86_400_000
    v, pnl, rows_v, rows_p = 1e6, 0.0, [], []
    for i in range(160):
        rows_v.append([t0 + i * step, v])
        rows_p.append([t0 + i * step, pnl])
        g = v * ((1 + rate) ** (7 / 365) - 1)
        v, pnl = v + g, pnl + g
    return {"value": rows_v, "pnl": rows_p, "btc": [[t0 + i * step, 1.0] for i in range(160)]}


def lake(tmp_path, kicks=(), fp=1e-5, fg=1e-5, gold_gap=()):
    """PAXG at 1.0 times xyz:GOLD (3000) with a small wiggle; `kicks` {day: x} lift PAXG by x on that day only.
    Hourly funding fp and fg; `gold_gap` days without a GOLD candle."""
    free = tmp_path / "free"
    for sub in ("hl_perps_1d", "hip3_1d", "perps_all/hyperliquid/funding"):
        (free / sub).mkdir(parents=True)
    kicks = dict(kicks)
    pr, gr = [], []
    d, i = START, 0
    while d <= END:
        g = 3000.0 * (1 + 0.001 * math.sin(i))
        p = g * (1 + 0.0002 * math.cos(i * 1.7)) * (1 + kicks.get(d, 0.0))
        pr.append(("PAXG", pit.us_of(d), p))
        if d not in gold_gap:
            gr.append(("xyz:GOLD", pit.us_of(d), g))
        d, i = d + timedelta(days=1), i + 1

    def candles(rows, path):
        df = pl.DataFrame(rows, schema=["coin", "ts_us", "close"], orient="row").with_columns(
            open=pl.col("close"), high=pl.col("close"), low=pl.col("close"), volume=pl.lit(1e6))
        pit.stamp(df, 0, known=pl.col("ts_us") + DAY, backfilled=True).write_parquet(path)
    candles(pr, free / "hl_perps_1d" / "candles.parquet")
    candles(gr, free / "hip3_1d" / "candles.parquet")
    hrs = list(range(pit.us_of(START) + H, pit.us_of(END), H))
    pl.DataFrame({"ts_us": hrs, "coin": "PAXG", "funding_rate": fp}).write_parquet(
        free / "perps_all" / "hyperliquid" / "funding" / "PAXG.parquet")
    pl.DataFrame({"coin": "xyz:GOLD", "ts_us": [h + 12 for h in hrs], "funding_rate": fg}).write_parquet(
        free / "hip3_1d" / "funding.parquet")
    return free


def test_collectors_coins_filter():
    calls = []

    def fetch(url, body):
        calls.append(body["type"])
        if body["type"] == "meta":
            return {"universe": [{"name": "xyz:GOLD"}, {"name": "xyz:TSLA"}] if body.get("dex") else
                    [{"name": "PAXG"}, {"name": "BTC"}]}
        return []
    a = hip3_1d.run(dry=True, fetch=fetch, now=pit.us_of(date(2026, 1, 2)), coins=["GOLD"])
    assert a["parts"] == 2 and "xyz:GOLD" in hip3_1d.funding_coins()
    b = hl_perps_1d.run(dry=True, fetch=fetch, now=pit.us_of(date(2026, 1, 2)), coins=["PAXG"])
    assert b["parts"] == 2


def test_load_cut_and_signals(tmp_path):
    data = Q.load(lake(tmp_path, gold_gap=(date(2026, 1, 5),)))
    assert data["max_ts"] <= Q.CUT_US and data["days"][-1] == Q.LAST_DAY
    assert date(2026, 1, 5) not in data["days"]
    z = Q.zscores(data)
    assert min(z) == data["days"][Q.Z_WIN]
    g = Q.gaps(data)
    assert all(v == pytest.approx(0.0) for v in g.values())
    assert min(g) == START + timedelta(days=6)                  # 168 hours of both up to that close


def test_zspread_short_rich_paxg_and_costs(tmp_path):
    k = date(2026, 3, 2)
    data = Q.load(lake(tmp_path, kicks={k: 0.01}, fp=2e-5, fg=-1e-5))
    z = Q.zscores(data)
    assert z[k] > Q.Z_IN
    sim = Q.simulate(data, "zspread", z)
    t = sim["trips"][0]
    assert t["entry"] == str(k) and t["dir"] == -1 and t["exit"] == str(k + timedelta(days=1))
    # PAXG falls back 1 %: the short gains about 0.5 % of C; short PAXG receives 24 x 2e-5, long GOLD receives 24 x 1e-5
    assert t["price"] == pytest.approx(-0.5 * (1 / 1.01 - 1), abs=2e-4)
    assert t["funding"] == pytest.approx(0.5 * 24 * 3e-5)
    assert t["costs"] == pytest.approx(-0.5 * 2 * (6.5 + 12) / 1e4)
    assert len(sim["trips"]) == 1


def test_zspread_time_exit(tmp_path):
    k = date(2026, 3, 2)
    stay = {k + timedelta(days=j): 0.01 for j in range(15)}       # PAXG stays rich: |z| fades slowly
    data = Q.load(lake(tmp_path, kicks=stay))
    sim = Q.simulate(data, "zspread", Q.zscores(data))
    assert sim["trips"][0]["entry"] == str(k)
    assert sim["trips"][0]["days"] == Q.Z_DAYS and sim["trips"][0]["why"] == "time"


def test_carry_enters_shorts_higher_rate_and_holds_7_days(tmp_path):
    data = Q.load(lake(tmp_path, fp=3e-5, fg=0.0))                # PAXG 26 % a year above
    g = Q.gaps(data)
    assert next(iter(g.values())) == pytest.approx(3e-5 * 8760)
    sim = Q.simulate(data, "carry", g)
    t = sim["trips"][0]
    assert t["dir"] == -1 and t["why"] == "end" and t["exit"] == str(Q.LAST_DAY)
    assert t["funding"] > 0 and sim["days_held"] >= 60


def test_run_registers_first_and_reads(tmp_path):
    o = Q.run(free=lake(tmp_path, fp=3e-5, fg=0.0), raw_hlp=hlp_raw(0.05))
    assert {t["id"] for t in Q.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    c = o["rules"]["carry"]
    assert c["hlp_year"] == pytest.approx(0.05, abs=0.005)
    assert c["summary"]["a_year"] > 0.08 and c["reading"]["verdict"] == "worth a forward paper book"
    assert o["rules"]["zspread"]["reading"]["verdict"] == "not worth it"
    assert "## Reading" in Q.markdown(o)


def test_reading_rule():
    s = {"trips": 12, "days_held": 30, "a_year": 0.12, "boot5": 1e-5, "halves": [0.02, 0.03]}
    assert Q.reading("zspread", s, 0.10)["verdict"] == "worth a forward paper book"
    assert Q.reading("zspread", s, 0.15)["failed"] == ["above 8 % a year and above HLP over the same days"]
    assert Q.reading("carry", s, 0.10)["failed"] == ["at least 60 days held"]
    assert Q.reading("zspread", s, None)["verdict"] == "not worth it"
