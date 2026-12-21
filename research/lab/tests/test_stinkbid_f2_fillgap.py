"""F2's fill gap (results/stinkbid_f2_fillgap_prereg.md) on fake minutes: the window replay sees one hour before the
start for the first close; the match finds a fill or an exit the book does not hold; the per coin drop and reach
count; the close ratio scales kPEPE; the quiet-window shares; the cause's rule; the Binance reader reads only the
months spanned; the study's numbers and its markdown. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_stinkbid_f2_fillgap.py
"""

from __future__ import annotations

import csv
import json

import numpy as np
import polars as pl

from lab.experiments import stinkbid_f2_fillgap as g
from lab.experiments import stinkbid_s1 as s1

M, H = s1.MIN_US, s1.HOUR_US
LO, HI = g.WINDOW


def coin(n, t0, price=100.0, dips=()):
    """Flat minutes at price; each (minute index, low) in dips sets that minute's low."""
    t = t0 + np.arange(n, dtype=np.int64) * M
    c = np.full(n, price)
    lo = c.copy()
    for i, x in dips:
        lo[i] = x
    return {"t": t, "h": c.copy(), "l": lo, "c": c}


def test_window_fills_use_the_hour_before_the_start_and_cut_the_end():
    m = coin(3 * 60, LO - H, dips=[(65, 95.0)])                 # 5 minutes into the start hour, 5 % below 100
    f = g.window_fills({"A": m}, LO, HI)
    assert [(x["coin"], x["level"], x["fill_t"], x["entry"]) for x in f] == [("A", 0.04, LO + 5 * M, 96.0)]
    assert f[0]["how"] == "tp" and f[0]["exit_t"] == LO + 6 * M
    assert g.window_fills({"A": m}, LO + H, HI) == []            # a fill before lo is not the window's
    m = coin(3 * 60, HI - 2 * H)                                 # 30 minutes before hi down to 95.5 for good
    for k in "hlc":
        m[k][90:] = 95.5
    f = g.window_fills({"A": m}, LO, HI)
    assert len(f) == 1 and f[0]["how"] == "end" and f[0]["exit_t"] == HI - M


def test_match_finds_a_missing_fill_and_another_exit():
    a = {"coin": "A", "level": 0.04, "fill_t": LO, "entry": 96.0, "exit_t": LO + H, "exit": 98.88, "how": "tp"}
    assert g.match([a], [dict(a, open=False)], HI)["match"]
    assert g.match([a], [dict(a, open=True, how="end")], HI)["match"]   # an exit the book has not reached
    m = g.match([a], [dict(a, exit=97.0, how="time", open=False)], HI)
    assert not m["match"] and m["other_exit"] == [["A", 0.04, LO, 96.0]]
    m = g.match([a, dict(a, coin="B")], [a], HI)
    assert not m["match"] and m["only_replay"] == [["B", 0.04, LO, 96.0]] and m["only_book"] == []
    assert g.match([], [dict(a, fill_t=HI)], HI)["match"]        # a book fill after the window is not compared


def test_per_coin_counts_the_drop_the_reach_and_the_fills():
    m = coin(4 * 60, LO - H, dips=[(70, 95.5), (130, 89.0)])
    v = g.per_coin(m, [{"level": 0.04}, {"level": 0.10}], LO, HI)
    assert v["hours"] == 3 and abs(v["deepest"] - (-0.11)) < 1e-12
    assert v["reached"] == {"4%": 2, "7%": 1, "10%": 1} and v["fills"] == {"4%": 1, "7%": 0, "10%": 1}


def test_checks_scale_kpepe_and_count_missing_minutes():
    n = (HI - LO + H) // M
    hl = {"kPEPE": coin(n - 3, LO - H, price=0.004), "ADA": coin(n, LO - H, price=0.5)}
    bn = {"kPEPE": coin(n, LO - H, price=0.000004), "ADA": coin(n, LO - H, price=0.5)}
    c = g.checks(hl, bn, LO, HI)
    assert abs(c["kPEPE"]["ratio"] - 1) < 1e-9 and c["kPEPE"]["missing"] == 3
    assert c["ADA"] == {"missing": 0, "ratio": 1.0}


def test_windows_share_rolling_and_bootstrapped():
    daily = np.r_[np.zeros(20), np.full(80, 3.0)]
    w = g.windows(daily, 12, 1)
    assert w["rolling_n"] == 89 and abs(w["rolling_share"] - 9 / 89) < 1e-12
    assert 0 < w["boot_share"] < 0.5 and w["boot_q"][0] <= w["boot_q"][1] <= w["boot_q"][2]


def test_the_cause_follows_the_prereg_rule():
    assert g.cause(False, 2, 40, -0.03, -0.08) == "c"
    assert g.cause(True, 2, 6, -0.030, -0.036) == "b"
    assert g.cause(True, 2, 5, -0.030, -0.036) == "a"           # 3 more only
    assert g.cause(True, 2, 6, -0.030, -0.033) == "a"           # 0.3 points deeper only
    assert g.cause(True, 2, 2, -0.030, -0.031) == "a"


def test_binance_reader_reads_only_the_months_spanned(tmp_path):
    d = tmp_path / "symbol=PEPEUSDT"
    d.mkdir()
    for name, t0 in (("2026-12-06", LO - 24 * H), ("2026-12-07", LO), ("2026-10", LO - 60 * 24 * H)):
        m = coin(1440, t0, price=0.000004)
        pl.DataFrame({"open_time_us": m["t"], "high": m["h"], "low": m["l"], "close": m["c"]}).write_parquet(
            d / f"{name}.parquet")
    (d / "2026-10.parquet").write_bytes(b"not a parquet")       # outside the window: never opened
    ms = g.binance_minutes(tmp_path, ["PEPE", "SUI"], LO, LO + 2 * H)
    assert list(ms) == ["PEPE"] and ms["PEPE"]["t"][0] == LO - H and ms["PEPE"]["t"][-1] == LO + 2 * H - M


def test_study_names_a_quiet_market_and_writes_its_numbers(tmp_path):
    n = (HI - LO + H) // M
    hl = {"DOGE": coin(n, LO - H, dips=[(600, 95.5)]), "ADA": coin(n, LO - H)}
    bn = {"DOGE": coin(n, LO - H, dips=[(600, 95.4)]), "ADA": coin(n, LO - H)}
    book = [dict(f, open=f["how"] == "end") for f in g.window_fills(hl, LO, HI)]
    p = tmp_path / "fills.csv"
    with p.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "net", "open"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(book)
    f1 = [{"fill_t": LO - 3 * 24 * H}]
    j = g.study(hl, bn, {}, g.read_book(p), np.r_[np.zeros(30), np.full(70, 3.0)], LO, LO, f1)
    assert j["match"]["match"] and j["hl"]["fills"] == j["binance"]["fills"] == 1 and j["fills_12d"] == 1
    assert j["cause"] == "a" and j["context"]["f1_in_window"] == 0 and j["context"]["f1_by_day"] == {"2026-12-04": 1}
    assert j["history"]["14d"]["days"] == 14 and j["history"]["14d"]["at_most"] == 1
    md = g.markdown(json.loads(json.dumps(j, default=float)))
    assert "**Cause: (a) a quiet market.**" in md and "| DOGE | 336 / 336 | -4.5 % | -4.6 % |" in md
    assert "\u2014" not in md
    j = g.study(hl, bn, {}, [], np.zeros(40), LO, LO, [])        # the book lost its fill: a fault
    assert j["cause"] == "c" and j["match"]["only_replay"]
    j = g.study(hl, bn, {}, g.read_book(p), np.zeros(40), LO, LO + 24 * H, [])   # another start: a fault
    assert j["cause"] == "c"
