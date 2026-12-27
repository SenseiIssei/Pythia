"""The stink bids against Hyperliquid's own daily lows (results/stinkbid_hl_lows_prereg.md), on made-up minutes: the basis
at 00:00, reached, missed and tested fills at the edge of S1's rule, placeholders without volume, the lowered marks in
both versions, funding over a hold, the change, each condition of the reading at its edge, a whole run that registers
nothing and reads nothing of the lockbox before the check's days, and the second program on the same files.

Run from research/lab:  python -m pytest tests/test_stinkbid_hl_lows.py
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_hl_lows as H
from lab.experiments import stinkbid_hl_lows_check as K
from lab.experiments import stinkbid_s1 as s1

MIN, HOUR, DAY = H.MIN_US, H.HOUR_US, H.DAY_US
D = s1._us("2025-03-03")


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def frame(low, open_=100.0, t0=D, skip=()):
    t = t0 + np.arange(len(low), dtype=np.int64) * MIN
    keep = np.array([i not in skip for i in range(len(low))])
    return pl.DataFrame({"t": t[keep], "open": np.full(len(low), open_)[keep], "low": np.array(low, dtype=float)[keep]})


def test_numbers_are_the_preregistered():
    assert (H.WORSE_MISS, H.WORSE_BPS, H.OK_MISS, H.OK_TESTED, H.OK_BPS, H.OK_DENIED, H.MIN_TOUCH) == (0.10, -10, 0.05, 0.10, -5, 0.10, 20)
    assert (H.OFF, H.FULL, H.LEVERAGE, H.day_of(H.CUT)) == (0.05, 1430, (1, 2), "2026-07-01")
    assert H.HOURLY == K.EVERY_HOUR == 1686157200 * 10**6 and set(H.CHECK_FROM) == set(k.COINS)
    text = (H.RESULTS / f"{H.NAME}_prereg.md").read_text(encoding="utf-8")
    for x in ("**10 %** of the covered", "**-10 bps** a fill", "**5 %** of the covered", "**10 %** of the tested", "**-5 bps**", "20 such touches"):
        assert x in text


def test_a_day_knows_its_open_its_low_and_the_first_hour_of_it():
    low = np.full(1440, 99.0)
    low[130] = low[900] = 95.0
    d = H.day_table(frame(low))[D]
    assert d == {"open": 100.0, "low": 95.0, "hour": D + 2 * HOUR, "n": 1440}
    assert H.day_table(frame(low, skip={0}))[D]["open"] is None                 # no minute at 00:00, no basis


def test_basis_scales_a_thousand_coin_and_drops_a_day_without_one():
    spot = {D + i * DAY: {"open": 0.01, "low": 0.009, "hour": D, "n": 1440} for i in range(3)} | {D: {"open": None, "low": 1, "hour": D, "n": 9}}
    ok, gone = H.both("PEPE", spot, {D: {"open": 10.0, "low": 9.0}, D + DAY: {"open": 10.1, "low": 8.08}, D + 2 * DAY: {"open": 10.6, "low": 9.0}})
    assert list(ok) == [D + DAY] and [g["day"] for g in gone] == ["2025-03-03", "2025-03-05"] and gone[1]["off"] == pytest.approx(0.06)
    x = ok[D + DAY]
    assert (x["ratio"], x["off"], x["g"]) == (pytest.approx(1010), pytest.approx(0.01), pytest.approx(0.8 / 0.9))


def test_reached_missed_and_tested():
    x = {"ratio": 2.0, "hour": D + 5 * HOUR}
    f = [{"coin": "BTC", "entry": 96.0, "fill_t": D + 5 * HOUR + 7 * MIN}, {"coin": "BTC", "entry": 96.0, "fill_t": D + 6 * HOUR},
         {"coin": "BTC", "entry": 96.0, "fill_t": D + DAY}]
    at = 96.0 * 2.0 * (1 - 0.002)
    H.reach(f, {"BTC": {D: {**x, "hl_low": at}}})                                # exactly 0.2 % through is a fill
    assert [(r["covered"], r["missed"], r["tested"]) for r in f] == [(True, False, True), (True, False, False), (False, False, False)]
    H.reach(f, {"BTC": {D: {**x, "hl_low": np.nextafter(at, 1e9)}}})
    assert [r["missed"] for r in f] == [True, True, False]


def test_lowered_marks_by_day_and_by_hour_and_never_raised():
    lo = s1.VALID[0]
    a = (D + DAY - 3 * MIN - lo) // MIN                                          # three minutes before midnight, three after
    f = {"a": a, "b": a + 5, "lows": np.full(6, 0.9)}
    days = {D: {"g": 0.5, "hour": D + 23 * HOUR}, D + DAY: {"g": 0.8, "hour": D + DAY + 4 * HOUR}}
    assert H.lowered(f, days, False)["lows"] == pytest.approx([0.45] * 3 + [0.72] * 3)
    assert H.lowered(f, days, True)["lows"] == pytest.approx([0.45] * 3 + [0.9] * 3)
    days[D]["g"] = 1.2                                                           # shallower there: the help is left out
    assert H.lowered(f, days, True)["lows"] == pytest.approx([0.9] * 6) and f["lows"] == pytest.approx([0.9] * 6)


def test_funding_of_a_hold():
    f = {"fill_t": D + 59 * MIN, "exit_t": D + 3 * HOUR - MIN, "closes": np.linspace(1.0, 2.2, 121)}
    r = {D + i * HOUR: v for i, v in enumerate((9.0, 0.01, 0.02, 0.03, 9.0))}
    c = f["closes"]                                                              # 01:00 to 03:00, the end of the exit minute
    assert H.pays(f, r) == (pytest.approx(0.01 * c[0] + 0.02 * c[60] + 0.03 * c[120]), 3, 0)
    del r[D + 2 * HOUR]
    assert H.pays(f, r) == (pytest.approx((0.01 * c[0] + 0.03 * c[120]) * 1.5), 2, 1)
    assert H.pays(f, {D + 2 * HOUR: 0.1})[0] is None                             # before the coin's first settlement
    old = s1._us("2023-06-01")
    g = {**f, "fill_t": old + 59 * MIN, "exit_t": old + 3 * HOUR - MIN}
    assert H.pays(g, {old: 0.1, old + 8 * HOUR: 0.1}) == (0.0, 0, 0)             # settled every 8 hours then: nothing missing
    assert H.pays({**f, "exit_t": f["fill_t"] + 0 * MIN, "fill_t": D + 5 * MIN}, r)[1] == 1


def test_change_counts_a_missed_fill_as_nothing_made():
    f = [{"gross": 0.0309, "fund": 0.001, "missed": True}, {"gross": -0.0091, "fund": 0.0002, "missed": False}]
    c = H.change(f, 0.0009)
    assert (c["net"], c["funding"], c["missed"], c["total"]) == tuple(pytest.approx(x) for x in (100, -1, -150, -151))


def test_only_and_spread():
    rows = [{"spot": -0.04, "hl": -0.039}, {"spot": -0.05, "hl": -0.11}, {"spot": -0.01, "hl": -0.01}]
    assert [(x["both"], x["hl_only"], x["spot_only"]) for x in H.only(rows)] == [(1, 0, 1), (0, 1, 0), (0, 1, 0)]
    s = H.spread(rows)
    assert (s["days"], s["p50"], s["deeper"], s["deeper_100"]) == (3, 0, pytest.approx(1 / 3), pytest.approx(1 / 3))
    assert H.spread([]) == {"days": 0}


def cell(v, lev, n):
    return {"version": v, "leverage": lev, "liquidations": n}


@pytest.mark.parametrize("miss, tested, chg, cells, denied, n, want", [
    (0.05, 0.10, -4.99, [cell("day", 2, 0), cell("hour", 2, 0)], 0.10, 20, "carries over"),
    (0.05, 0.10, -4.99, [], 0.11, 20, "cannot be told from daily lows"),
    (0.05, 0.10, -4.99, [], 0.99, 19, "carries over"),
    (0.051, 0.10, -1, [], 0.0, 20, "cannot be told from daily lows"),
    (0.05, 0.11, -1, [], 0.0, 20, "cannot be told from daily lows"),
    (0.0, 0.0, -5.0, [], 0.0, 20, "cannot be told from daily lows"),
    (0.0, 0.0, 0.0, [cell("day", 2, 1)], 0.0, 20, "cannot be told from daily lows"),
    (0.0, 0.0, 0.0, [cell("hour", 1, 1)], 0.0, 20, "cannot be told from daily lows"),
    (0.0, 0.0, 0.0, [cell("hour", 2, 1)], 0.0, 20, "worse at the venue"),
    (0.10, 0.0, 0.0, [], 0.0, 20, "worse at the venue"),
    (0.0, 0.0, -10.0, [], 0.0, 20, "worse at the venue")])
def test_reading_at_its_edges(miss, tested, chg, cells, denied, n, want):
    assert H.reading({"share": miss, "tested_share": tested}, chg, cells, denied, n)["label"] == want


# ---------------------------------------------------------------- a whole run

COINS = ("BTC", "PEPE", "XLM")
UNIT = {"BTC": 100.0, "PEPE": 0.01, "XLM": 1.0}
PAST = [s1._us("2025-10-08") + i * DAY for i in range(4)]
LAST = [s1._us("2026-12-05") + i * DAY for i in range(5)]


def path(seed, days, dips):
    """Minutes of a random walk with sudden dips: (t, open, high, low, close)."""
    rng = np.random.default_rng(seed)
    n = len(days) * 1440
    c = np.exp(np.cumsum(rng.normal(0, 4e-4, n)))
    low, o = c * (1 - 2e-4), np.r_[1.0, c[:-1]]
    for i, d in dips:
        low[i] = c[i] * (1 - d)
    return np.concatenate([d + np.arange(1440, dtype=np.int64) * MIN for d in days]), o, np.maximum(o, c) * (1 + 2e-4), np.minimum(low, o), c


def lake(root):
    """Three coins with four days of October 2025 and five of December 2026 on both venues, PEPE's perp in thousands."""
    candles, m1 = [], []
    rng = np.random.default_rng(5)
    for s, coin in enumerate(COINS):
        folder = root / f"hist/binance_spot/klines_1m/symbol={coin}USDT"
        folder.mkdir(parents=True)
        for j, days in enumerate((PAST, LAST)):
            dips = [(int(i), float(d)) for i, d in zip(rng.integers(70, len(days) * 1440 - 400, 14), rng.uniform(0.05, 0.14, 14))]
            t, o, h, low, c = path(10 * s + j, days, dips)
            u = UNIT[coin]
            pl.DataFrame({"open_time_us": t, "open": o * u, "high": h * u, "low": low * u, "close": c * u}).write_parquet(folder / f"{j}.parquet")
            v = u * (1000 if coin == "PEPE" else 1) * 1.001
            theirs = o * v, c * v, np.where(low < c * 0.97, np.minimum(low * rng.uniform(0.96, 1.05, len(low)), np.minimum(o, c)), low) * v
            name = "kPEPE" if coin == "PEPE" else coin
            for i, d in enumerate(days):
                w = slice(i * 1440, (i + 1) * 1440)
                hold = coin == "XLM" and d == PAST[0]                            # a placeholder: a price, no volume
                candles.append({"coin": name, "ts_us": d, "open": theirs[0][w][0], "low": theirs[2][w].min(), "volume": 0.0 if hold else 5.0})
            if j:
                m1.append(pl.DataFrame({"coin": name, "ts_us": t, "open": theirs[0], "low": theirs[2], "close": theirs[1]}))
        f = root / "free/perps_all/hyperliquid/funding"
        f.mkdir(parents=True, exist_ok=True)
        ts = [d + h * HOUR for d in PAST for h in range(24) if h % 5 != 3]                    # every fifth hour is missing
        ts = [x for x in ts if coin != "PEPE" or x >= PAST[2]]                   # PEPE's settlements begin on the third day
        pl.DataFrame({"ts_us": ts + [s1._us("2026-07-02")], "funding_rate": [1e-5 * ((i * 7) % 11 - 3) for i in range(len(ts))] + [9.0]}).write_parquet(
            f / f"{'kPEPE' if coin == 'PEPE' else coin}.parquet")
    for sub in ("hl_perps_1d", "hl_candles"):
        (root / "free" / sub).mkdir(parents=True)
    extra = [{"coin": "BTC", "ts_us": s1._us("2026-07-01"), "open": 1.0, "low": 0.1, "volume": 5.0}]
    pl.DataFrame(candles + extra).write_parquet(root / "free/hl_perps_1d/candles.parquet")
    pl.concat(m1).write_parquet(root / "free/hl_candles/m1.parquet")
    return root / "hist/binance_spot/klines_1m"


@pytest.fixture()
def world(tmp_path, monkeypatch):
    hist, res = lake(tmp_path), tmp_path / "results"
    res.mkdir()
    monkeypatch.setattr(H, "RESULTS", res)
    monkeypatch.setattr(K, "RESULTS", res)
    monkeypatch.setattr(k, "COINS", COINS)
    raw, fills = {}, []
    for c in COINS:
        m = s1.load(c, hist, s1.VALID[1])
        raw[c] = s1.run_all({c: m})
        a = [dict(f) for f in raw[c]]
        k.paths(m, a, s1.VALID[0])
        fills += a
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    one, rest = raw["BTC"], sorted(raw["PEPE"] + raw["XLM"], key=lambda f: f["fill_t"])
    for n, x in (("stinkbid_s1", one), ("stinkbid_x17", rest)):
        (res / f"{n}.json").write_text(json.dumps({"fills": x}, default=float), encoding="utf-8")
    monkeypatch.setattr(k, "EXPECT", {"stinkbid_s1": len(one), "stinkbid_x17": len(rest)})
    n = (s1.VALID[1] - s1.VALID[0]) // MIN
    cells = [{"cost": q, **k.account(fills, lev, c, n)} for q, c in k.COSTS.items() for lev in (1, 2)]
    (res / f"{k.NAME}.json").write_text(json.dumps({"concurrency": k.concurrency(fills, n), "cells": cells}, default=float), encoding="utf-8")
    return tmp_path, hist, res


def test_a_whole_run_and_the_second_program(world, reg, monkeypatch, capsys):
    root, hist, res = world
    o = json.loads(json.dumps(H.run(root, hist), default=float))
    assert not reg.exists() and o["trials"] == 0
    m = o["missed"]
    assert m["fills"] > 20 and 0 < m["missed"] < m["fills"] and 0 < m["tested"] < m["fills"] and o["same"] == 0
    cov = {x["coin"]: x["years"]["2025"] for x in o["coverage"]}
    assert cov["BTC"][0] == cov["BTC"][1] and cov["XLM"][0] < cov["XLM"][1]     # the placeholder's day is not covered
    assert o["funding"]["unknown"] > 0 and o["funding"]["missing"] > 0
    assert abs(o["basis"]["PEPE"][1] - 10) < 1e-6
    c = o["check"]["all"]
    assert c["touches"] > 10 and c["no_but_minutes"] == 0 and c["denied"] > 0     # a no is certain, a yes is not
    assert o["check"]["candle_off"]["same"] == o["check"]["candle_off"]["days"] == 5 + 3 + 3
    drop = {(x["version"], x["leverage"], x["cost"]): x["dd_low"] for x in o["accounts"]}
    assert drop["day", 2, "9"] >= drop["hour", 2, "9"] >= drop["stored", 2, "9"] and drop["day", 2, "9"] > drop["stored", 2, "9"]
    w = o["later"]
    assert sum(x["fills"] for x in o["years"].values()) == m["fills"] and w["years"]["2025"]["total"] == pytest.approx(o["change"]["9"]["total"])
    assert w["gap"]["p50"] > 0 and [x["hl"] - x["spot"] for x in w["deepest"]] == sorted(x["hl"] - x["spot"] for x in w["deepest"])
    md = H.markdown(o)
    assert "## Reading: " in md and "\u2014" not in md and len(o["crash"]) == 3

    (res / f"{H.NAME}.json").write_text(json.dumps(o), encoding="utf-8")
    monkeypatch.setenv("PYTHIA_DATA", str(root))
    assert K.main() == 0, capsys.readouterr().out
    o["accounts"][5]["dd_low"] += 1e-6
    (res / f"{H.NAME}.json").write_text(json.dumps(o), encoding="utf-8")
    assert K.main() == 1


def test_the_run_stops_before_a_price_when_a_stored_number_is_off(world, monkeypatch):
    root, hist, res = world
    monkeypatch.setattr(H, "venue_days", lambda *a: pytest.fail("read a Hyperliquid price"))
    p = res / f"{k.NAME}.json"
    o = json.loads(p.read_text(encoding="utf-8"))
    o["cells"][1]["dd_low"] *= 1 + 1e-9
    p.write_text(json.dumps(o), encoding="utf-8")
    with pytest.raises(SystemExit, match="do not come back"):
        H.run(root, hist)
    p = res / "stinkbid_s1.json"
    f = json.loads(p.read_text(encoding="utf-8"))
    f["fills"][0]["exit"] += 1e-9
    p.write_text(json.dumps(f), encoding="utf-8")
    with pytest.raises(SystemExit, match="not the stored ones"):
        H.run(root, hist)


def test_the_second_accounts_liquidation_is_the_studys():
    lo = s1.VALID[0]
    mk = lambda a, b, low, end, c: {"coin": c, "level": 0.04, "fill_t": lo + a * MIN, "a": a, "b": b, "gross": end - 1,
                                    "lows": np.full(b - a + 1, low), "closes": np.full(b - a + 1, 0.97)}
    fills = [mk(70 + i, 400 + i, 0.30 if i % 2 else 0.5, 0.9, str(i)) for i in range(55)] + [mk(1500, 1799, 0.9, 1.03, "x"), mk(46_000, 46_019, 0.9, 1.03, "x")]
    n = 60 * 24 * 62
    for lev in (1, 2):
        a = k.account(fills, lev, 0.0009, (K.END - K.START) // K.M)
        b = K.account([(f["a"], f["b"], list(f["lows"]), list(f["closes"]), f["gross"]) for f in fills], lev, 0.0009)
        assert a["liquidations"] == b["liquidations"] == lev - 1 and n > fills[-1]["b"]
        for x in ("lowest_ratio", "dd_low", "net_year"):
            assert a[x] == pytest.approx(b[x], abs=1e-12)


def test_the_second_program_imports_nothing_of_the_lab():
    tree = ast.parse(Path(K.__file__).read_text(encoding="utf-8"))
    names = {n.module or "." for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert names <= {"__future__", "json", "math", "os", "datetime", "pathlib", "numpy", "pyarrow.parquet"}
    assert not any(n.level for n in ast.walk(tree) if isinstance(n, ast.ImportFrom))
