"""R3 (lab.experiments.hip3_commodity_r3) on a synthetic lake: the futures' calendar (US holidays in, Good Friday out),
the start at 3 markets, the volume filter, sign, funding and costs, today's fee modes, the lockbox cut, the reading
rule and the trial registered first. Q1's own universe and calendar stay as they were.

Run from research/lab:  python -m pytest tests/test_hip3_commodity_r3.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import hip3_1d, pit
from lab.experiments import hip3_commodity_r3 as R
from lab.experiments import hip3_weekend_q1 as Q

DAY, H = pit.DAY_US, pit.HOUR_US
FIRST = {"GOLD": date(2025, 12, 22), "SILVER": date(2025, 12, 26), "CL": date(2026, 1, 6), "COPPER": date(2026, 1, 14)}


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def lake(tmp_path, react=-0.5, thin=None):
    """Each market moves w = +-(1.5 + i/2 + 0.2 (week mod 3)) % over the weekend (the sign alternates by week) and
    react * w on the Monday; hourly funding 1e-5; TSLA listed too; candles after the cut that must not be read."""
    free = tmp_path / "free"
    (free / "hip3_1d").mkdir(parents=True)
    rows, fr = [], []
    for i, (m, start) in enumerate({**FIRST, "TSLA": date(2025, 12, 22)}.items()):
        px, d = 100.0, start
        while d <= date(2026, 7, 10):
            k = (d - date(2025, 12, 22)).days // 7
            w = (0.015 + i * 0.005 + (k % 3) * 0.002) * (1 if k % 2 == 0 else -1)
            if d.weekday() == 6:
                px *= 1 + w
            elif d.weekday() == 0 and d > start:
                k0 = k - 1
                px *= 1 + react * (0.015 + i * 0.005 + (k0 % 3) * 0.002) * (1 if k0 % 2 == 0 else -1)
            rows.append((f"xyz:{m}", pit.us_of(d), px, 1_000.0 if m == thin and d.weekday() == 4 else 50_000.0))
            d += timedelta(days=1)
        fr += [(f"xyz:{m}", t, 1e-5) for t in range(pit.us_of(start) + H, pit.us_of(date(2026, 7, 3)), H)]
    pl.DataFrame(rows, schema=["coin", "ts_us", "close", "volume"], orient="row").write_parquet(
        free / "hip3_1d" / "candles.parquet")
    pl.DataFrame(fr, schema=["coin", "ts_us", "funding_rate"], orient="row").write_parquet(
        free / "hip3_1d" / "funding.parquet")
    return free


def test_calendar_start_and_filters(tmp_path):
    data = Q.load(lake(tmp_path, thin="COPPER"))                       # no meta.json: a collector run with --coins
    assert data["max_ts"] <= Q.CUT_US and data["listed"] == []
    wk = R.q1.weekends(data, R.UNIVERSE, R.MIN_MARKETS, R.open_day)
    sats = [e["sat"] for e in wk]
    assert sats[0] == "2026-01-10" and sats[-1] == "2026-06-27" and len(sats) == 24
    assert "2026-04-04" not in sats                                    # Good Friday
    assert {"2026-01-17", "2026-02-14", "2026-05-23", "2026-06-20"} <= set(sats)     # US holidays, futures open
    assert {r["m"] for e in wk for r in e["rows"]} == {"GOLD", "SILVER", "CL"}       # COPPER thin, TSLA not ours


def test_q1_unchanged(tmp_path):
    assert Q.weekends(Q.load(lake(tmp_path))) == []                    # one of Q1's markets here, 5 needed
    assert not set(R.UNIVERSE) & set(Q.UNIVERSE)
    assert {"xyz:CL", "xyz:GOLD", "xyz:TSLA"} <= hip3_1d.funding_coins()


def test_sign_funding_costs_and_fee_modes(tmp_path):
    wk = R.q1.weekends(Q.load(lake(tmp_path)), R.UNIVERSE, R.MIN_MARKETS, R.open_day)
    pos = Q.positions(wk, -1)
    up = next(p for p in pos if p["m"] == "GOLD" and p["w"] > 0)
    dn = next(p for p in pos if p["m"] == "CL" and p["w"] < 0)
    assert up["px"] == pytest.approx(0.5 * up["w"]) and dn["px"] == pytest.approx(-0.5 * dn["w"])
    assert up["fund"] == pytest.approx(24e-5) and dn["fund"] == pytest.approx(-24e-5)
    assert up["cost"] == pytest.approx(-24e-4)
    t = {p["m"]: p["cost"] for p in R.today_fees(pos)}
    assert t["GOLD"] == pytest.approx(-24e-4) and t["CL"] == pytest.approx(-2 * 3.9e-4)


def test_run_registers_first_and_reads(tmp_path):
    o = R.run(free=lake(tmp_path / "a"))
    assert {t["id"] for t in R.TRIALS} <= {r["id"] for r in metrics.read_registry()}
    assert o["reading"]["verdict"] == "worth a forward paper book" and o["slope"]["slope"] == pytest.approx(-0.5)
    assert o["beside"]["mirror (follow)"]["mean"] < 0 and o["beside"]["energy"]["positions"] == 24
    assert "## Verdict" in R.markdown(json.loads(json.dumps(o, default=str)))
    n = R.run(free=lake(tmp_path / "b", react=0.0), register=False)
    assert n["reading"]["verdict"] == "not worth it" and "both halves positive" in n["reading"]["failed"]


def test_reading_rule():
    s = {"weekends": 20, "positions": 60, "mean": 0.003, "t": 2.5, "boot5": 0.001, "halves": [0.002, 0.004]}
    assert R.reading(s)["verdict"] == "worth a forward paper book"
    assert R.reading({**s, "positions": 59})["failed"] == ["at least 20 weekends and 60 positions"]
    assert R.reading({**s, "mean": 0.0019})["failed"] == ["mean weekend net above 20 bps"]
    assert R.reading({"weekends": 1, "positions": 2})["verdict"] == "not worth it"
