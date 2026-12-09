"""R4 (lab.experiments.hl_funding_hour_r4) on a synthetic lake: the lockbox cut, the signal an hour old and never the
settlement's own rate, four settlements a block, the sides, the hedge, the costs, the filters, the slots, a delisting,
the clustered t, the reading rule and the trial registered first.

Run from research/lab:  python -m pytest tests/test_hl_funding_hour_r4.py
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import hl_funding_hour_r4 as R
from lab.ops import trial_audit

H, B = pit.HOUR_US, R.BLOCK
K = (R.CUT_US - R.LO_US) // B


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def lake(tmp_path, coins: dict, btc=None, past=False):
    """coins: name -> {"rates": {hour from the start: rate}, "px": {k: the close at boundary k and on}, "usd": a candle,
    "end": the last boundary, "gap": the boundaries without a candle}. Every other rate is 0, every price starts at 10."""
    free = tmp_path / "free"
    (free / "hl_candles_4h").mkdir(parents=True)
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    fdir.mkdir(parents=True)
    rows, more = [], 5 if past else 0
    for name, c in {"BTC": {"px": btc or {}}, **coins}.items():
        px = 10.0
        for k in range(-5, c.get("end", K + more) + 1):             # the candle that ends at boundary k
            old, px = px, c.get("px", {}).get(k, px)
            if k not in c.get("gap", ()):
                rows.append((name, R.LO_US + (k - 1) * B, max(old, px), min(old, px), px, c.get("usd", 1e6) / px, 5))
        f = np.zeros(4 * (K + more) + 1)
        for h, v in c.get("rates", {}).items():
            f[h + 1] = v
        pl.DataFrame({"ts_us": [R.LO_US + (h - 1) * H for h in range(len(f))], "funding_rate": f}).write_parquet(
            fdir / f"{name}.parquet")
    pl.DataFrame(rows, orient="row", schema=["coin", "ts_us", "high", "low", "close", "volume", "n"]).write_parquet(
        free / "hl_candles_4h" / "candles.parquet")
    return free


def test_signal_is_an_hour_old_and_four_settlements(tmp_path):
    """The rate at H - 1 decides, H's own rate alone does not; the block takes H to H + 3 and not H + 4."""
    r = {39: -0.003, 40: -0.004, 41: -0.001, 42: 0.0005, 43: -0.0002, 44: -0.5}
    s = R.simulate(R.load(lake(tmp_path, {"AAA": {"rates": r}, "BBB": {"rates": {40: -0.01}}})))
    assert [(t["coin"], t["side"], t["k"], t["blocks"]) for t in s["trips"]] == [("AAA", 1, 10, 1)]
    t = s["trips"][0]
    assert t["funding"] == pytest.approx(0.004 + 0.001 - 0.0005 + 0.0002)
    assert t["costs"] == pytest.approx(-0.0039) and t["net"] == pytest.approx(t["funding"] - 0.0039)
    assert s["eq"][-1] == pytest.approx(1 + 0.25 * t["net"])


def test_short_side_hedge_and_hold(tmp_path):
    """A positive rate is shorted; held over two blocks with one round trip's cost; BTC long against it."""
    r = {h: 0.003 for h in range(39, 44)}
    f = lake(tmp_path, {"AAA": {"rates": r, "px": {11: 9.0, 12: 12.0}}}, btc={12: 11.0})
    t, = R.simulate(R.load(f))["trips"]
    assert (t["side"], t["k"], t["blocks"]) == (-1, 10, 2)
    assert t["price"] == pytest.approx(-0.2) and t["btc"] == pytest.approx(0.1)
    assert t["funding"] == pytest.approx(4 * 0.003)                  # 40 to 43 at the entry's close, 44 on are 0
    assert t["costs"] == pytest.approx(-(14.5e-4 * (1 + 1.2) + 5e-4 * (1 + 1.1)))
    assert t["worst"] == pytest.approx(-0.2)
    u, = R.simulate(R.load(f), hedge=False)["trips"]
    assert u["btc"] == 0 and u["costs"] == pytest.approx(-14.5e-4 * 2.2)


def test_flip_closes_and_enters(tmp_path):
    f = lake(tmp_path, {"AAA": {"rates": {39: -0.003, 43: 0.003}}})
    assert [(t["side"], t["k"]) for t in R.simulate(R.load(f))["trips"]] == [(1, 10), (-1, 11)]
    assert [(t["side"], t["k"]) for t in R.simulate(R.load(f), side=-1)["trips"]] == [(-1, 11)]


def test_filters_and_slots(tmp_path):
    r = {39: -0.003}
    coins = {f"C{i}": {"rates": {39: -0.003 - i / 1e4}} for i in range(5)}
    s = R.simulate(R.load(lake(tmp_path, {**coins, "THIN": {"rates": r, "usd": 1e5}, "GAP": {"rates": r, "gap": {7}}})))
    assert sorted(t["coin"] for t in s["trips"]) == ["C1", "C2", "C3", "C4"]             # the largest rates first
    assert s["skip"] == {"four positions held": 1, "under 1 million USD in 24 hours": 1,
                         "a candle of the last 24 hours missing": 1}


def test_delisted_closes_at_the_last_close(tmp_path):
    r = {h: -0.003 for h in range(39, 80)}
    s = R.simulate(R.load(lake(tmp_path, {"AAA": {"rates": r, "end": 12, "px": {12: 5.0}}})))
    t, = s["trips"]
    assert t["blocks"] == 2 and t["price"] == pytest.approx(-0.5)
    assert set(s["skip"]) == {"a candle of the last 24 hours missing"}


def test_cut_and_window_end(tmp_path):
    r = {4 * K - 1 - i: -0.003 for i in range(6)} | {4 * K + 3: -0.003}
    d = R.load(lake(tmp_path, {"AAA": {"rates": r}}, past=True))
    assert d["max_us"] <= R.CUT_US and len(d["close"]) == K + 1
    s = R.simulate(d)
    t, = s["trips"]
    assert (t["k"], t["blocks"]) == (K - 1, 1)
    assert s["eq"][-1] == pytest.approx(1 + 0.25 * t["net"])         # the last close's cost is in


def test_late_signal_and_btc_gap(tmp_path):
    f = lake(tmp_path, {"AAA": {"rates": {39: -0.003}}})
    assert R.simulate(R.load(f), late=1)["trips"][0]["k"] == 11
    p = f / "hl_candles_4h" / "candles.parquet"
    c = pl.read_parquet(p)
    c.filter(~((pl.col("coin") == "BTC") & (pl.col("ts_us") == R.LO_US + 9 * B))).write_parquet(p)
    with pytest.raises(SystemExit):
        R.load(f)


def test_clustered_t():
    x = np.array([1.0, 2.0, 3.0, 6.0])
    m = R.clustered(x, np.array([1, 2, 3, 4]))
    assert m["t"] == pytest.approx(3.0 / (x.std(ddof=1) / 2)) and m["days"] == 4
    assert R.clustered(np.repeat(x, 3), np.repeat([1, 2, 3, 4], 3))["t"] == pytest.approx(m["t"])


def test_reading():
    s = {"trip": {"n": 200, "days": 90, "mean": 0.01, "t": 3.0}, "a_year": 0.3, "boot5": 1e-4, "halves": [0.1, 0.1],
         "sum_wo_coin": 0.1, "sum_wo_days": 0.1}
    assert R.reading(s, 0.1)["verdict"] == "worth a forward paper book"
    for bad in ({"a_year": 0.09}, {"boot5": 0.0}, {"halves": [0.3, -0.01]}, {"sum_wo_coin": -0.1}, {"sum_wo_days": -0.1},
                {"trip": {**s["trip"], "t": 1.9}}):
        assert len(R.reading({**s, **bad}, 0.1)["failed"]) == 1
    assert R.reading({**s, "trip": {**s["trip"], "n": 99}}, 0.1)["verdict"].startswith("rests")


def hlp_raw():
    t0, step, v, p, rv, rp = pit.us_of(date(2024, 6, 1)) // 1000, 7 * 86_400_000, 1e6, 0.0, [], []
    for i in range(160):
        rv.append([t0 + i * step, v])
        rp.append([t0 + i * step, p])
        v, p = v * 1.001, p + v * 0.001
    return {"value": rv, "pnl": rp, "btc": [[t0 + i * step, 1.0] for i in range(160)]}


def test_run_registers_first_and_reports(tmp_path, monkeypatch):
    rates = {h + i: -0.004 for h in range(39, 4 * K - 8, 48) for i in range(5)}
    free = lake(tmp_path, {"AAA": {"rates": rates}})
    real, seen = R.load, []
    monkeypatch.setattr(R, "load", lambda f: seen.append(metrics.trial_pool(None)["n_trials"]) or real(f))
    before = metrics.trial_pool(None)["n_trials"]
    o = R.run(True, free, hlp_raw())
    assert seen == [before + 1]
    t = o["summary"]["trip"]
    assert t["n"] > 100 and t["mean"] == pytest.approx(0.016 - 0.0039)
    assert o["reading"]["failed"] == ["positive without the best coin and without the five best days"]    # one coin only
    md = R.markdown(json.loads(json.dumps(o, default=str)))
    assert "paid side" in md and chr(8212) not in md
    assert any(r[0] == R.NAME and r[2] == 1 for r in trial_audit.DECLARED)


def test_fetch_stops_at_the_cut(tmp_path):
    asked = []

    def get(url, body):
        if body["type"] == "meta":
            return {"universe": [{"name": "BTC"}, {"name": "OLD", "isDelisted": True}]}
        asked.append(body["req"])
        t = R.CUT_US // 1000
        return [{"t": t - i, "h": "1", "l": "1", "c": "1", "v": "2", "n": 3} for i in (14_400_000, 0)]

    doc = R.fetch(tmp_path, get)
    assert not doc["errors"] and all(q["endTime"] < R.CUT_US // 1000 for q in asked)
    assert pl.read_parquet(tmp_path / "hl_candles_4h" / "candles.parquet").height == 2
