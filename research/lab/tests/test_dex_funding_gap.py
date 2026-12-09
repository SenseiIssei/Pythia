"""The funding gap study between Hyperliquid, dYdX v4 and Lighter (lab.experiments.dex_funding_gap) on a synthetic
lake in the collectors' format: the capture and its window, missing hours, half-lives, the round trip, the checks
that stop the run, the spread snapshots, the reading rule, the lockbox cut and the trials registered first.

Run from research/lab:  python -m pytest tests/test_dex_funding_gap.py
"""

from __future__ import annotations

import json
import math
import urllib.request

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import dex_funding_gap as G

H = pit.HOUR_US


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def write_coin(folder, coin, ts, f):
    p = folder / "funding" / f"{coin}.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"ts_us": ts, "coin": [coin] * len(ts), "funding_rate": f}).write_parquet(p)


def lake(tmp_path, sign=1.0, seed=1):
    """Hyperliquid, dYdX (2024-01 to 2024-03) and Lighter (2025-02 to 2025-04): BTC, ETH, SOL with a persistent
    gap; dYdX's BTC also has rows after the lockbox cut that must not be read."""
    rng = np.random.default_rng(seed)
    free = tmp_path / "free"
    spans = {"dydx": (G.us("2024-01-01"), G.us("2024-03-01")), "lighter": (G.us("2025-02-01"), G.us("2025-04-01"))}
    hl_dir = free / "perps_all" / "hyperliquid"
    hl_rows: dict[str, tuple[list, list]] = {}
    lst = {}
    for v, (a, b) in spans.items():
        ts = np.arange(a, b, H)
        vl = {}
        for coin, name in (("BTC", "BTC"), ("ETH", "ETH"), ("PEPE", "1000PEPE" if v == "lighter" else "PEPE")):
            fh = 1e-5 + 2e-6 * rng.standard_normal(ts.size)
            gap = np.zeros(ts.size)
            for i in range(1, ts.size):
                gap[i] = 0.95 * gap[i - 1] + 2e-6 * rng.standard_normal()
            fo = sign * (fh + gap + 3e-6)
            t_o = ts
            if v == "dydx" and coin == "BTC":                       # after the cut: must not be read
                t_o = np.concatenate([ts, np.arange(G.CUT_US, G.CUT_US + 48 * H, H)])
                fo = np.concatenate([fo, np.full(48, 0.01)])
            write_coin(free / v, name, t_o.tolist(), fo.tolist())
            vl[name] = {"base": "PEPE" if coin == "PEPE" else coin, "symbol": f"{name}-USD", "market_id": 1,
                        "delisted": False}
            hc = "kPEPE" if coin == "PEPE" else coin
            r = hl_rows.setdefault(hc, ([], []))
            r[0].extend(ts.tolist())
            r[1].extend(fh.tolist())
            lst[hc] = {"base": coin, "delisted": False}
        (free / v / "listings.json").write_text(json.dumps(vl))
    for hc, (ts, f) in hl_rows.items():
        write_coin(hl_dir, hc, ts, f)
    (hl_dir / "listings.json").write_text(json.dumps(lst))
    return free


SPREADS = {"hyperliquid": {"BTC": 0.1, "ETH": 0.2, "PEPE": 1.0}, "dydx": {"BTC": 0.5, "ETH": 0.6},
           "lighter": {"BTC": 0.3, "ETH": 0.4, "PEPE": 2.0}}


def test_capture_sums_the_hours_after_t_in_the_direction_of_g_t_and_stays_in_the_window():
    lo = 0
    ts = np.array([0, 1, 2, 4, 5]) * H                   # hour 3 missing: counts 0
    g = np.array([2.0, -1.0, 3.0, 5.0, 0.0])
    k = G.capture(ts, g, lo, lo + 7 * H, 2)
    # t=0: +(g1 + g2) = 2; t=1: -(g2 + 0) = -3; t=2: +(0 + g4) = 5; t=4: +(g5 + g6) = 0; t=5 (g 0) not entered
    assert k["t"].tolist() == [0, H, 2 * H, 4 * H]
    assert k["k"].tolist() == [2.0, -3.0, 5.0, 0.0] and k["a"].tolist() == [2.0, 1.0, 3.0, 5.0]
    assert G.capture(ts, g, lo, lo + 6 * H, 2)["t"].tolist() == [0, H, 2 * H]   # t + H past the window: out


def test_half_life_lag_pairs_and_the_round_trip():
    assert G.half_life(0.5) == pytest.approx(1.0) and G.half_life(-0.2) == 0.0 and G.half_life(1.0) == math.inf
    a, b = G.lag1(np.array([0, 1, 2, 4]), np.array([1.0, 2.0, 3.0, 4.0]), 1)
    assert a.tolist() == [1.0, 2.0] and b.tolist() == [2.0, 3.0]          # 2 to 4 is not consecutive
    assert G.cost_bps("dydx", 1.0, 1.0, 100) == pytest.approx(2 * 9.5 + 4 + 100)
    assert G.cost_bps("lighter", 1.0, 1.0, 50) == pytest.approx(9 + 4 + 200)
    assert G.cost_bps("lighter", 1.0, 1.0, 50, move=0) == pytest.approx(13)
    d, m = G.daily(np.arange(0, 43) * H, np.ones(43))
    assert d.tolist() == [0] and m.tolist() == [1.0]                      # the second day has 19 hours: out


def test_spread_snapshots_take_the_median_and_skip_failed_or_crossed_books():
    answers = {"BTC": [(99.0, 101.0), (99.5, 100.5), (100.0, 100.0)], "ETH": [(9.9, 10.1)] * 3}
    calls, slept = {"BTC": 0, "ETH": 0}, []

    def hl(coin):
        calls[coin] += 1
        if coin == "ETH" and calls[coin] == 2:
            raise RuntimeError("no answer")
        return answers[coin][calls[coin] - 1]

    s = G.snapshot({"hyperliquid": {"BTC": "BTC", "ETH": "ETH"}}, {"hyperliquid": hl}, sleep=slept.append,
                   log=lambda *a: None)
    assert slept == [G.SNAP_GAP_S] * 2
    assert s["hyperliquid"]["BTC"] == pytest.approx(np.median([100.0, 50.0]))   # the crossed third skipped
    assert s["hyperliquid"]["ETH"] == pytest.approx(100.0)
    hs, filled = G.spread_of({"dydx": {"A": 1.0, "B": 3.0}}, "dydx", "C")
    assert filled and hs == pytest.approx(np.quantile([1.0, 3.0], 0.9))
    assert G.spread_of({"dydx": {"A": 1.0}}, "dydx", "A") == (1.0, False)


def test_reading_needs_the_share_the_pick_and_both_halves():
    good = {"hold": 24, "share": 0.3, "pick_lo": 5.0, "halves": [{"pick_mean": 1.0}, {"pick_mean": 2.0}]}
    assert G.reading([good])["verdict"] == "worth a forward look"
    for bad in ({"share": 0.1}, {"pick_lo": -1.0}, {"halves": [{"pick_mean": 1.0}, {"pick_mean": -1.0}]},
                {"pick_lo": float("nan")}):
        r = G.reading([{**good, **bad}])
        assert r["verdict"] == "not worth it at this size" and r["missing"]
    assert G.reading([{**good, "share": 0.1}, {**good, "hold": 168}])["hold"] == 168


def test_run_registers_first_reads_no_lockbox_row_and_writes_the_tables(tmp_path):
    free = lake(tmp_path)
    o = G.run(free=free, spreads=SPREADS, log=lambda *a: None)
    ids = [json.loads(x)["id"] for x in (tmp_path / "registry.jsonl").read_text().splitlines()]
    assert [t["id"] for t in G.TRIALS] == [i for i in ids if i.startswith("hand:dexgap:")] and len(G.TRIALS) == 8
    assert all(c["ok"] for cs in o["checks"].values() for c in cs)
    for v in G.VENUES:
        x = o["pairs"][v]
        assert x["coins"] == ["BTC", "ETH", "PEPE"]                       # 1000PEPE and kPEPE are one base
        assert 0.5 < x["persistence"]["rho_h"] < 1 and len(x["cells"]) == 4
        assert x["pooled"]["mean"] == pytest.approx(3e-6 * G.YEAR_H * 100, rel=0.5)
        assert set(x["reading"]) == set(G.CAPITAL)
        pepe = next(r for r in x["rows"] if r["coin"] == "PEPE")
        assert pepe["hs_filled"] == (v == "dydx")                         # dYdX has no PEPE book in SPREADS
    btc = G.load_hourly(free / "dydx", G.dx.base_of)["BTC"]
    assert int(btc["ts_us"].max()) < G.CUT_US and btc["f"].max() < 0.001
    assert o["pairs"]["dydx"]["in_sample"] is None                        # no in-sample rows in the lake
    md = G.markdown(json.loads(json.dumps(o, default=float)))
    assert "## dYdX v4 against Hyperliquid" in md and "## Lighter against Hyperliquid" in md and "| Drift |" in md
    assert md.count("**50 USD: ") == 2 and md.count("**100 USD: ") == 2
    assert o["overlap"]["lighter"] == {"live": 3, "on_hl": 3, "hl_live": 3}


def test_a_wrong_sign_stops_the_run_before_any_spread_is_taken(tmp_path):
    free = lake(tmp_path, sign=-1.0)
    with pytest.raises(SystemExit):
        G.run(free=free, fetchers={}, log=lambda *a: None)
