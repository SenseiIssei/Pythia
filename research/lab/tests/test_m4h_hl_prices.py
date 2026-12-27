"""m4_hl_small's targets at Binance's and at Hyperliquid's closes (results/m4h_hl_prices_prereg.md), on made-up data: the
replay against m4h.simulate, fixed targets under other prices, the fill one close late, k coins, reused tickers and
missing candles, funding from 00:00 to 00:00, the split, the kinds of gap, the thin candles, the reading, the stop, and
the second program on a whole run.

Run from research/lab:  python -m pytest tests/test_m4h_hl_prices.py
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import director_common as dc
from lab.experiments import m4_step2 as s2
from lab.experiments import m4h
from lab.experiments import m4h_hl_prices as H
from lab.experiments import m4h_hl_prices_check as Q
from lab.ops import trial_audit

DAY, HOUR = m4h.DAY_US, m4h.HOUR_US
D0 = dc.us("2024-01-01")
N, T, DAYS = 30, 50, 40                       # coins, rows, judged days (rows 2 to 41)
T0 = 2


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def world(seed: int = 0) -> dict:
    """N coins over T days: X as m4h.build makes it, 00:00 closes, Hyperliquid's a few bps off, all listed."""
    g = np.random.default_rng(seed)
    P = 5 * np.exp(np.cumsum(g.normal(0, 0.03, (T, N)), 0))
    close = P * np.exp(g.normal(0, 0.004, (T, N)))
    names = [f"A{chr(65 + j)}" for j in range(N - 1)] + ["PEPE"]
    coin = names[:-1] + ["kPEPE"]
    mult = np.array([m4h.unit_mult(c) for c in coin])
    X = {"days": D0 + np.arange(T) * DAY, "syms": [f"{n}USDT" for n in names], "coin": coin,
         "perp": [f"{n}USDT" for n in names[:-1]] + ["1000PEPEUSDT"], "score": g.normal(size=(T, N)).cumsum(0),
         "liq": np.tile(1e9 - np.arange(N, dtype=float), (T, 1)), "P": P, "R": H.after(P), "mult": mult,
         "dec": [1] * N, "F_hl": g.normal(1e-4, 1e-4, (T, N)), "Fb": np.full((T, N), 5e-4), "slip": np.zeros((T, N))}
    C = close * mult * np.exp(g.normal(0, 0.001, (T, N)))
    return {"X": X, "S": np.full((T, N), 7e-4), "listed": np.ones((T, N), dtype=bool), "close": close, "C": C,
            "usd": np.full((T, N), 1e6), "F": g.normal(1e-4, 1e-4, (T, N))}


def simulated(w: dict) -> np.ndarray:
    return s2.m4_run(w["X"], T0, T0 + DAYS - 1, "m4_hl_small", w["S"], w["listed"], True, hl_funding=True)["ret"]


def study(w: dict, tmp_path) -> tuple[dict, dict]:
    return H.study(w["X"], w["S"], w["listed"], w["close"], w["C"], w["usd"], w["F"], T0, T0 + DAYS - 1, simulated(w),
                   tmp_path)


# ---------------------------------------------------------------- the account and the targets

def test_the_replay_is_the_books_own_account():
    w = world()
    X = w["X"]
    V = {"px": X["P"] * X["mult"], "R": np.nan_to_num(X["R"]), "F": H.paid(X["F_hl"], X["Fb"])}
    a = H.account(X, V, w["S"], T0, DAYS, listed=w["listed"])
    assert np.abs(a["ret"] - simulated(w)).max() < 1e-12
    assert a["sent"] > 20 and ((a["sides"] == 1).sum(1) == 10).all() and ((a["sides"] == -1).sum(1) == 10).all()
    b = H.account(X, V, w["S"], T0, DAYS, a["sides"])                       # the same, the targets handed in
    assert np.abs(a["ret"] - b["ret"]).max() < 1e-12
    assert np.allclose(b["add"].sum(1), b["ret"])


def test_other_prices_change_sizes_but_no_target(tmp_path):
    w = world()
    base = study(w, tmp_path)
    w["C"] = w["C"] * np.exp(np.random.default_rng(9).normal(0, 0.05, w["C"].shape))
    o, r = study(w, tmp_path)
    assert np.array_equal(base[1]["sides"], r["sides"])
    assert np.array_equal(base[1]["B"]["ret"], r["B"]["ret"]) and not np.allclose(base[1]["H"]["ret"], r["H"]["ret"])
    assert np.array_equal(np.sign(r["H"]["W"]), np.sign(r["B"]["W"]))
    assert o["diff"]["mean_ann"] == pytest.approx(o["split"]["total"]["all"])


def test_an_entry_under_the_minimum_is_not_sent_and_tried_again():
    w = world()
    X = {**w["X"], "dec": [None] * N}
    V = {"px": np.ones((T, N)), "R": np.zeros((T, N)), "F": np.zeros((T, N))}
    want = np.zeros((3, N), dtype=np.int8)
    want[:, 0], want[1:, 1] = 1, -1
    V["R"][T0, 0] = -0.9                                                    # 219.65 USD left: an entry is 10.98
    a = H.account(X, V, np.zeros((T, N)), T0, 3, want)
    assert (a["wanted"], a["sent"], a["skip_min"]) == (2, 2, 0) and a["W"][1, 1] < 0
    X["dec"], V["px"][T0 + 1, 1] = [None, -1] + [None] * (N - 2), 3.0       # only in lots of ten at 3 USD: none that day
    b = H.account(X, V, np.zeros((T, N)), T0, 3, want)
    assert (b["wanted"], b["sent"], b["skip_min"]) == (3, 2, 1) and b["W"][1, 1] == 0 and b["W"][2, 1] < 0


def test_the_judged_pair_fills_one_close_late(tmp_path):
    """The targets of row t trade at the close of row t + 1: a price of row t cannot matter to the judged pair."""
    w = world()
    a = study(w, tmp_path)[1]
    v = {**w, "close": w["close"].copy(), "C": w["C"].copy()}
    v["close"][T0] *= 1.1
    v["C"][T0] *= 0.9
    b = study(v, tmp_path)[1]
    assert np.array_equal(a["B"]["ret"], b["B"]["ret"]) and np.array_equal(a["H"]["ret"], b["H"]["ret"])
    v["C"][T0 + 1] *= np.linspace(0.95, 1.05, N)
    assert not np.array_equal(a["H"]["ret"], study(v, tmp_path)[1]["H"]["ret"])


def test_a_replay_that_is_not_the_stored_series_stops(tmp_path):
    w = world()
    bad = simulated(w)
    bad[3] += 1e-6
    with pytest.raises(SystemExit, match="not the stored series"):
        H.study(w["X"], w["S"], w["listed"], w["close"], w["C"], w["usd"], w["F"], T0, T0 + DAYS - 1, bad, tmp_path)


# ---------------------------------------------------------------- names, candles, funding

def held_all() -> tuple[np.ndarray, np.ndarray]:
    t, j = np.nonzero(np.ones((T, N), dtype=bool))
    return t, j


def test_k_coins_missing_candles_and_reused_tickers():
    w = world()
    C = w["C"].copy()
    C[20, 0] = np.nan                                                       # no candle on one day
    C[:, 1] *= 40                                                           # another coin under the same name
    C[30, 2] *= 0.51                                                        # INIT's kind of gap, one day
    V = H.venues(w["X"], w["close"], C, w["F"], held_all())
    b, h = V["binance"], V["hyperliquid"]
    assert V["ratio"][:, -1] == pytest.approx(np.ones(T), abs=0.01)         # kPEPE against 1,000 PEPE
    assert not V["usable"][19:21, 0].any() and V["usable"][21, 0]
    assert np.array_equal(h["R"][19:21, 0], b["R"][19:21, 0]) and h["px"][20, 0] == b["px"][20, 0]
    assert V["other"][:, 1].all() and np.array_equal(h["R"][:, 1], b["R"][:, 1])
    assert not V["other"][:, 2].any() and h["R"][29, 2] < -0.4 < b["R"][29, 2]
    assert not V["other"][:, [0, *range(2, N)]].any()


def test_a_day_without_a_binance_close_takes_the_panels_price():
    w = world()
    close = w["close"].copy()
    close[10, 3] = np.nan
    V = H.venues(w["X"], close, w["C"], w["F"], held_all())
    assert V["binance"]["px"][10, 3] == w["X"]["P"][10, 3]


def test_candles_and_funding_are_cut_at_the_lockbox(tmp_path):
    days = np.array([dc.us("2026-06-29"), dc.us("2026-06-30")])
    f = tmp_path / "candles.parquet"
    pl.DataFrame({"coin": ["AA", "AA", "AA", "BB"], "ts_us": [days[0], days[1], days[1] + DAY, days[0]],
                  "close": [2.0, 3.0, 9.0, 0.0], "volume": [10.0, 0.0, 1.0, 1.0]}).write_parquet(f)
    C, usd = H.candles(days, ["AA", None, "BB", "CC"], f)
    assert C[:, 0].tolist() == [2.0, 3.0] and usd[:, 0].tolist() == [20.0, 0.0] and np.isnan(C[:, 1:]).all()
    ts = [days[0] + DAY, days[0] + DAY + HOUR, days[0] + 2 * DAY, days[0] + 2 * DAY + HOUR]
    pl.DataFrame({"ts_us": ts, "funding_rate": [1.0, 0.25, 0.5, 4.0]}).write_parquet(tmp_path / "AA.parquet")
    F = H.funding_0(days, ["AA", "CC"], np.array([0, 1]), tmp_path)
    # Held from the 00:00 after the row's day to the next: the settlement at the fill is not paid, that at the end is,
    # and 2026-07-01 00:00 and later are not read.
    assert F[0, 0] == 0.25 and np.isnan(F[1, 0]) and np.isnan(F[:, 1]).all()


# ---------------------------------------------------------------- the split, the gaps, the thin candles, the reading

def test_the_split_adds_up_and_a_closing_day_belongs_to_its_side(tmp_path):
    o, r = study(world(), tmp_path)
    s = o["split"]
    for part in ("side", "year"):
        for k in ("all", "price", "rest"):
            assert sum(v[k] for v in s[part].values()) == pytest.approx(s["total"][k], abs=1e-12)
    assert s["total"]["all"] == pytest.approx(o["diff"]["mean_ann"], abs=1e-12)
    d, z = np.zeros((2, 1)), np.zeros((2, 1))
    d[1, 0] = 0.01                                                          # the cost gap of the day that closes a short
    one = H.split({"add": d}, {"add": z, "W": z, "sides": np.array([[-1], [0]], dtype=np.int8)}, z, ["AUSDT"],
                  np.array([D0, D0 + DAY]))
    assert one["side"]["short"]["all"] == pytest.approx(0.01 / 2 * 365) and one["side"]["long"]["all"] == 0


def test_the_kinds_of_gap():
    assert H.kind(True, 0, 0) == "reused ticker" and H.kind(False, 0, 1e9) == "dead candle"
    assert H.kind(False, 1e9, 99_999) == "thin candle" and H.kind(False, 1e5, 1e5) == "real price gap"


def test_gaps_and_thin_candles_are_the_held_ones(tmp_path):
    w = world()
    r = study(w, tmp_path)[1]
    late, sides = r["late"], r["sides"]
    a = 12
    j, out = int(np.flatnonzero(sides[a] < 0)[0]), int(np.flatnonzero(sides[a] == 0)[0])
    w["C"][late + a + 1:, j] *= 1.3                                         # jumps during the held day and stays
    w["C"][late + a + 1:, out] *= 1.6                                       # wider, but not held that day
    w["usd"][late + a + 1, j] = 5e4
    pd = tmp_path / f"symbol={w['X']['perp'][j]}"
    pd.mkdir()
    at = int(w["X"]["days"][late + a])
    pl.DataFrame({"open_time_us": [at, at + DAY], "close": [2.0, 2.1]}).write_parquet(pd / "x.parquet")
    o, _ = study(w, tmp_path)
    g = o["gaps"][0]
    assert (g["coin"] + "USDT", g["day"], g["side"]) == (w["X"]["syms"][j], dc.day_str(at + DAY), "short")
    assert g["perp"] == pytest.approx(0.05) and g["ratio_after"] / g["ratio_before"] == pytest.approx(1.3, abs=0.01)
    assert g["kind"] == "thin candle" and g["points"] < 0 and len(o["gaps"]) == H.GAPS
    assert o["thin"]["thin"] == 1 and o["thin"]["dead"] == 0 and o["thin"]["by_year"]["2024"] == 1


@pytest.mark.parametrize("change, dead, verdict", [
    ({}, 0.0, "carries over"), ({"mean_ann": -0.051}, 0.0, "worse at the venue"), ({"mean_ann": 0.2}, 0.0, "carries over"),
    ({"sharpe": -0.21}, 0.0, "worse at the venue"), ({"max_dd": 0.031}, 0.0, "worse at the venue"),
    ({"band": [-0.10, 0.1]}, 0.0, "worse at the venue"), ({"none": 0.021}, 0.0, "not comparable"),
    ({"none": 0.02}, 0.0, "carries over"), ({"none": 0.02}, 0.031, "not comparable"), ({}, 0.05, "carries over")])
def test_the_reading(change, dead, verdict):
    d = {"mean_ann": -0.05, "sharpe": -0.20, "max_dd": 0.03, "band": [-0.09, 0.0], **change}
    assert H.reading(d, d.pop("none", 0.0), dead)["verdict"] == verdict


def test_declared_with_no_trial():
    row = [d for d in trial_audit.DECLARED if d[0] == H.NAME]
    assert len(row) == 1 and row[0][2] == 0


# ---------------------------------------------------------------- the second program

def raw_files(w: dict, base: Path) -> None:
    X = w["X"]
    c = []
    for j, s in enumerate(X["syms"]):
        d = base / "hist/binance_spot/klines_1h" / f"symbol={s}"
        d.mkdir(parents=True)
        t = np.concatenate([X["days"] + h * HOUR for h in range(24)])
        px = np.concatenate([w["close"][:, j] * (1 if h == 23 else 0.5) for h in range(24)])
        pl.DataFrame({"open_time_us": t, "close": px}).write_parquet(d / "2024-01.parquet")
        c.append(pl.DataFrame({"coin": X["coin"][j], "ts_us": X["days"], "close": w["C"][:, j]}).filter(
            pl.col("close").is_not_nan()))
        f = base / "free/perps_all/hyperliquid/funding"
        f.mkdir(parents=True, exist_ok=True)
        k = np.isfinite(w["F"][:, j])
        pl.DataFrame({"ts_us": X["days"][k] + 2 * DAY, "funding_rate": w["F"][k, j]}).write_parquet(
            f / f"{X['coin'][j]}.parquet")
        b = base / "hist/binance_um/funding" / f"symbol={X['perp'][j]}"
        b.mkdir(parents=True)
        pl.DataFrame({"funding_time_us": X["days"] + 2 * DAY, "funding_rate": X["Fb"][:, j]}).write_parquet(b / "a.parquet")
    (base / "free/hl_perps_1d").mkdir(parents=True)
    pl.concat(c).write_parquet(base / "free/hl_perps_1d/candles.parquet")


def test_the_second_program_gives_both_series_again(tmp_path):
    w = world()
    r = study(w, tmp_path)[1]
    a, j = 20, int(np.flatnonzero(r["sides"][20])[0])
    w["C"][r["late"] + a + 1:, j] = np.nan                                  # delisted: no candle, no settlement
    w["F"][r["late"] + a:, j] = np.nan
    raw_files(w, tmp_path)
    o, r = study(w, tmp_path)
    assert o["no_candle"] and o["no_funding"]
    t = H.handover(w["X"], w["S"], r["sides"], r["late"])
    c = Q.check(tmp_path, t.to_dicts(), o)
    assert c["same"] and max(c["diff"].values()) < 1e-12
    o["returns"]["H"][5] += 1e-6
    assert not Q.check(tmp_path, t.to_dicts(), o)["same"]


def test_the_second_program_shares_no_code():
    tree = ast.parse(Path(Q.__file__).read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            assert n.level == 0 and not (n.module or "").startswith("lab")
        if isinstance(n, ast.Import):
            assert not any(a.name.startswith("lab") for a in n.names)


# ---------------------------------------------------------------- the file

def test_the_result_file_is_written_from_the_json_and_nothing_is_registered(tmp_path, monkeypatch, reg):
    o, _ = study(world(), tmp_path)
    o = {"generated": "now", "panel": "0" * 64, "repro": {"max_diff": 0.0}, **o}
    monkeypatch.setattr(dc, "RESULTS", tmp_path)
    H.write(json.loads(json.dumps(o, default=float)))
    text = (tmp_path / "m4h_hl_prices.md").read_text(encoding="utf-8")
    assert "## Reading: " in text and "| **H**, the same, Hyperliquid |" in text and chr(0x2014) not in text
    assert not reg.exists()
