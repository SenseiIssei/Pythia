"""X17 (results/stinkbid_x17_prereg.md) on made-up minutes: S1's code on the 17 coins, the six rules, the cut at
2026-12-01, the 20 bps run, the volatility at the fill and its terciles, S1's rerun against its own result, the
capital and Hyperliquid's listing. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_x17.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import polars as pl
import pytest

import test_stinkbid_s1 as S
from lab.experiments import stinkbid_s1 as s1
from lab.experiments import stinkbid_x17 as x

T0 = s1.VALID[0] - 72 * s1.HOUR_US


def ctx(root, coins, ts=1_796_600_000_000_000):
    d = root / "free" / "hyperliquid"
    d.mkdir(parents=True)
    pl.DataFrame({"ts_us": [ts - 3 * 86_400_000_000] + [ts] * len(coins), "coin": ["DOGE"] + list(coins),
                  "day_volume_usd": [1.0] + [2e6] * len(coins), "oi_usd": [1.0] + [5e5] * len(coins)}
                 ).write_parquet(d / "ctx.parquet")


def fill(coin, t, net, level=0.04):
    return {"coin": coin, "level": level, "fill_t": t, "entry": 1.0, "exit_t": t + s1.MIN_US, "exit": 1.0,
            "how": "time", "gross": net + s1.COST, "net": net}


def test_numbers_are_the_preregistered():
    assert len(x.COINS) == 17 and not set(x.COINS) & set(s1.COINS)
    assert x.CASH == 510 and x.CUT == s1.VALID[1] and x.COST == pytest.approx(0.0009)
    assert x.COST_THIN == pytest.approx(0.002)
    assert (s1.LEVELS, s1.THROUGH, s1.TP, s1.HOLD_MIN, s1.ORDER_USD) == ((0.04, 0.07, 0.10), 0.002, 0.03, 360, 10.0)
    assert x.TRIAL["id"] == "hand:stinkbid_x17:rule" and x.TRIAL["n"] == 1


def test_cut_drops_december(tmp_path):
    S.lake(tmp_path, ("ADA",), x.CUT - 10 * s1.HOUR_US, n=1200, month="2026-11")
    m = s1.load("ADA", tmp_path, x.CUT)
    assert m["t"].max() == x.CUT - s1.MIN_US and len(m["t"]) == 600


def test_vol_at_is_annualised_hourly_std():
    n = (x.VOL_HOURS + 5) * 60
    m = S.minutes(n)
    m["t"] = s1.VALID[0] + np.arange(n, dtype=np.int64) * s1.MIN_US
    r = np.where(np.arange(x.VOL_HOURS + 5) % 2, 0.01, -0.01)            # hourly log returns of +-1 %
    px = 100 * np.exp(np.cumsum(r))
    m["c"] = np.repeat(px, 60)
    late = {"fill_t": int(m["t"][-1])}
    early = {"fill_t": int(m["t"][100 * 60])}
    v = x.vol_at(m, [late, early])
    assert math.isnan(v[1])
    assert v[0] == pytest.approx(0.01 * math.sqrt(x.VOL_HOURS / (x.VOL_HOURS - 1)) * math.sqrt(24 * 365), rel=1e-6)


def test_judge_rules():
    ms = {c: S.minutes(60) for c in ("ADA", "XRP", "TRX")}
    y4 = s1.YEARS[3][1]
    fills = []
    for _, a, _ in s1.YEARS:
        fills += [fill("ADA", a + i * s1.HOUR_US, 0.01) for i in range(40)]
        fills += [fill("XRP", a + i * s1.HOUR_US, 0.01) for i in range(10)]
    fills += [fill("TRX", y4 + i * s1.HOUR_US, -0.002) for i in range(12)]
    fills += [fill("ADA", s1.VALID[0] - s1.HOUR_US, -0.5)]               # before: not judged
    j = x.judge(sorted(fills, key=lambda f: f["fill_t"]), ms)
    assert [r["pass"] for r in j["rules"]] == [True, True, True, True, True, True]
    assert j["coins_10"] == ["ADA", "XRP", "TRX"] and j["positive_coins"] == ["ADA", "XRP"]
    assert j["pooled"]["fills"] == 212 and j["before"]["fills"] == 1
    fills += [fill("TRX", y4 + (20 + i) * s1.HOUR_US, -0.05) for i in range(40)]
    j = x.judge(sorted(fills, key=lambda f: f["fill_t"]), ms)
    assert j["rules"][3]["pass"] is False and not j["pass"]
    assert j["rules"][4]["value"] == "2 of 3 (67%)" and j["rules"][4]["pass"]


def test_terciles_split_groups():
    fills = [{**fill(c, s1.VALID[0] + i * s1.HOUR_US, 0.001 * i), "vol": float(i)}
             for i, c in enumerate(["BTC", "ADA", "ADA", "SOL", "XRP", "ETH"])]
    fills.append({**fill("ADA", s1.VALID[0], 0.0), "vol": None})
    t = x.terciles(fills)
    assert t["no_vol"] == 1 and len(t["rows"]) == 9
    rows = {(r["group"], r["tercile"]): r for r in t["rows"]}
    assert [rows[("all", k)]["fills"] for k in ("low", "mid", "high")] == [2, 2, 2]
    assert rows[("S1's 3", "low")]["fills"] == 1 and rows[("17 new", "low")]["fills"] == 1
    assert rows[("all", "low")]["years"][0]["fills"] == 2


def test_fixture_run(tmp_path, monkeypatch):
    """The whole study on made-up minutes of the 20 coins: S1 run on the same lake reproduces through X17."""
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "reg.jsonl"))
    monkeypatch.setattr(s1, "RESULTS", tmp_path)
    monkeypatch.setattr(x, "RESULTS", tmp_path)
    hist = tmp_path / "hist"
    S.lake(hist, x.COINS + s1.COINS, T0, n=6000)
    ctx(tmp_path, [c for c in x.COINS if c not in ("PEPE", "SUI")] + ["kPEPE"])
    s1.main(["--hist", str(hist)])
    from lab import data
    monkeypatch.setattr(data, "ROOT", tmp_path)
    assert x.main(["--hist", str(hist)]) == 0
    reg = [json.loads(line) for line in (tmp_path / "reg.jsonl").read_text().splitlines()]
    assert any(r["id"] == "hand:stinkbid_x17:rule" for r in reg)
    out = json.loads((tmp_path / "stinkbid_x17.json").read_text())
    r = out["result"]
    assert r["s1_repro"] == {"result": True, "fills": True, "fills_n": r["s1_repro"]["fills_n"],
                             "fills_ref": r["s1_repro"]["fills_n"]}
    assert {f["coin"] for f in out["fills"]} <= set(x.COINS) and len(out["fills"]) > 50
    assert len(r["judged"]["rules"]) == 6 and r["judged"]["pooled"]["fills"] > 0
    assert r["thin"]["pooled"]["fills"] == r["judged"]["pooled"]["fills"]
    assert r["thin"]["pooled"]["net_bps"] == pytest.approx(r["judged"]["pooled"]["net_bps"] - 11)
    hl = r["hl"]["coins"]
    assert hl["PEPE"] == {"name": "kPEPE", "listed": True, "day_volume_usd": 2e6, "oi_usd": 5e5}
    assert hl["SUI"]["listed"] is False and hl["DOGE"]["listed"] is True
    assert r["capital"]["tied_usd"] == 510
    assert r["capital"]["usd_per_100_a_year"] == pytest.approx(
        r["judged"]["pooled"]["pnl_usd"] / r["capital"]["years"] / 5.1)
    md = (tmp_path / "stinkbid_x17.md").read_text()
    first = md[md.index("| rule |"):].split("\n\n")[0]
    assert first.count("\n| ") == 6 and "last block" in first and "of coins with 10" in first
    assert "**Verdict:" in md and "\u2014" not in md


def test_trial_is_declared():
    from lab.ops import trial_audit
    assert any(r[0] == "stinkbid_x17" and r[2] == 1 for r in trial_audit.DECLARED)
