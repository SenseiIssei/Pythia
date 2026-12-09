"""M4's fill cost on C2's recorded books (results/m4_fill_c2_prereg.md): the walk of a recorded book, the rebalance
snapshot, the reading rule, m4_perps' rebuilt orders, and a replay of the whole study on a small fixture of recorded
snapshots in the collector's layout. Synthetic rows only. Run from research/lab:
python -m pytest tests/test_m4_fill_c2.py
"""

from __future__ import annotations

import csv
import json

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import perps_books as pb
from lab.experiments import director_common as dc
from lab.experiments import m4_fill_c2 as fc

D1, D2 = "2026-11-24", "2026-11-25"
MIN_US = 60_000_000


def book(mid: float, half_bps: float, step_bps: float, sz: float, n: int = 20) -> dict:
    """A symmetric book: best levels half_bps from the mid, then every step_bps, sz coins a level."""
    b = [mid * (1 - (half_bps + k * step_bps) / 1e4) for k in range(n)]
    a = [mid * (1 + (half_bps + k * step_bps) / 1e4) for k in range(n)]
    return {"bid_px": b, "bid_sz": [sz] * n, "ask_px": a, "ask_sz": [sz] * n}


def row(venue: str, day: str, minute: int, coin: str, rebalance: bool, bk: dict) -> dict:
    t = dc.us(day) + minute * MIN_US + 5_000_000
    return {"ts_us": t, "collected_us": t, "known_us": t, "backfilled": False, "slot_us": t - t % pb.SLOT_US,
            "symbol": f"PF_{coin}USD" if venue == "kraken_futures" else coin, "coin": coin, "rebalance": rebalance,
            **bk}


def write(root, venue: str, day: str, rows: list[dict]) -> None:
    (root / venue).mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, schema=pb.SCHEMA).write_parquet(root / venue / f"{day}.parquet")


@pytest.fixture
def fixture(tmp_path):
    """Two days of both venues: AAA deep (1 bp half spread), BBB thin (10 bps, 1 coin a level), a marked rebalance
    row each, an hour-14 snapshot, CCC on Kraken unmarked 3 minutes after 05:15 on D2 only; m4_perps' journal and
    m4_hl_small's orders."""
    root, paper = tmp_path / "perps_books", tmp_path / "paper"
    for v in fc.VENUES:
        h, m = pb.REBALANCE[v]
        rb = h * 60 + m
        for d in (D1, D2):
            rows = [row(v, d, rb, "AAA", True, book(100.0, 1, 1, 1000.0)),
                    row(v, d, rb, "BBB", True, book(10.0, 10, 10, 1.0)),
                    row(v, d, 14 * 60, "AAA", False, book(100.0, 8, 1, 1000.0)),
                    row(v, d, 14 * 60, "BBB", False, book(10.0, 30, 10, 1.0))]
            if v == "kraken_futures" and d == D2:
                rows.append(row(v, d, rb + 3, "CCC", False, book(50.0, 2, 1, 1000.0)))
                rows.append(row(v, d, rb + 9, "CCC", False, book(50.0, 50, 1, 1000.0)))
            write(root, v, d, rows)
    (paper / "m4_perps").mkdir(parents=True)
    with (paper / "m4_perps" / "journal.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "equity", "paper_cost_bps", "turnover", "weights"])
        w.writeheader()
        w.writerow({"date": D1, "equity": 10000, "paper_cost_bps": 0, "turnover": 0,
                    "weights": json.dumps({"AAAUSDT": 0.05})})
        # D2: AAA to 0.03 (sell 0.02 = 200 USD), CCC 0.05 new (buy 500 USD); booked 5 + 2 bps per unit traded
        w.writerow({"date": D2, "equity": 10000, "paper_cost_bps": 0.07 * 7, "turnover": 0.07,
                    "weights": json.dumps({"AAAUSDT": 0.03, "CCCUSDT": 0.05})})
    (paper / "m4_hl_small" / "orders").mkdir(parents=True)
    (paper / "m4_hl_small" / "orders" / f"{D2}.json").write_text(json.dumps({"orders": [
        {"coin": "BBB", "side": "buy", "size": "1.5", "notional_usd": 15.0, "slip_from": "book", "slip_bps": 0.0},
        {"coin": "AAA", "side": "sell", "size": "0.1", "notional_usd": 10.0, "slip_from": "book", "slip_bps": 2.0},
        {"coin": "ZZZ", "side": "sell", "size": "1", "notional_usd": 10.0, "slip_from": "impact", "slip_bps": 50.0}]}))
    return root, paper


def test_the_walk_is_half_spread_plus_impact_and_nan_past_twenty_levels():
    S = fc.sides(pl.DataFrame([book(10.0, 10, 10, 1.0)], schema={k: pb.LEVEL for k in
                                                                ("bid_px", "bid_sz", "ask_px", "ask_sz")}))
    assert S["mid"][0] == pytest.approx(10.0)
    c = fc.cost(S, np.array([10.0]))                  # one coin: the best level only
    assert c["buy"][0] == pytest.approx(10.0) and c["sell"][0] == pytest.approx(10.0)
    c = fc.cost(S, np.array([15.0]))                  # 1.5 coins: 1 at 10 bps, 0.5 at 20 bps
    assert c["buy"][0] == pytest.approx((10 * 1 + 20 * 0.5) / 1.5)
    assert np.isnan(fc.cost(S, np.array([10.0 * 21]))["buy"][0])         # 21 coins, 20 on the book
    # a crossed or empty book has no mid
    bad = pl.DataFrame([{"bid_px": [10.1], "bid_sz": [1.0], "ask_px": [10.0], "ask_sz": [1.0]},
                        {"bid_px": [], "bid_sz": [], "ask_px": [10.0], "ask_sz": [1.0]}],
                       schema={k: pb.LEVEL for k in ("bid_px", "bid_sz", "ask_px", "ask_sz")})
    S = fc.sides(bad)
    assert not S["ok"].any() and np.isnan(fc.cost(S, np.array([1.0, 1.0]))["buy"]).all()


def test_the_rebalance_snapshot_is_the_marked_row_else_the_nearest_within_five_minutes(fixture):
    root, _ = fixture
    R = fc.rebalance_rows(fc.load("kraken_futures", [D1, D2], root), "kraken_futures")
    got = {(dc.day_str(d), c): (m, t)
           for d, c, m, t in R.select("day", "coin", "marked_row", "collected_us").iter_rows()}
    assert set(got) == {(D1, "AAA"), (D1, "BBB"), (D2, "AAA"), (D2, "BBB"), (D2, "CCC")}
    assert got[(D2, "CCC")][0] is False                                    # 3 minutes after, not the 9-minute one
    assert got[(D2, "CCC")][1] == dc.us(D2) + (5 * 60 + 18) * MIN_US + 5_000_000
    assert all(m for k, (m, _) in got.items() if k[1] != "CCC")


def test_the_reading_rule():
    assert fc.reading(3.0, 5.0, 3.8) == "fine"
    assert fc.reading(2.0, 5.0, 3.8) == "model too dear"
    assert fc.reading(6.0, 7.0, 3.8) == "model too cheap"
    assert fc.reading(4.0, 6.0, 3.8) == "tail dearer"
    assert fc.reading(None, None, 3.8) == "no data"
    p = fc.proposal("hyperliquid", "model too dear", {"book_wmean": 2.04}, [{"size": "11.5 USD", "mean": 9.0}])
    assert p["proposed"] == 2.0 and "paper orders" in p["from"]
    p = fc.proposal("hyperliquid", "fine", {"book_wmean": 2.04}, [{"size": "11.5 USD", "mean": 9.0}])
    assert p["proposed"] is None and p["value"] == 2.04
    p = fc.proposal("kraken_futures", "model too cheap", {"book_wmean": None},
                    [{"size": "m4_perps paper", "mean": 9.04}])
    assert p["proposed"] == 9.0 and "universe" in p["from"]


def test_m4_perps_orders_are_the_target_less_the_drifted_previous_target():
    prev, tgt = {"AAAUSDT": 0.05, "1000BBBUSDT": -0.05}, {"AAAUSDT": 0.05, "CCCUSDT": 0.05}
    delta, drifted = fc.kf_orders(prev, tgt, {"AAA": 100.0, "BBB": 1.0}, {"AAA": 110.0, "BBB": 1.0})
    g = 0.05 * 0.10
    assert delta["AAAUSDT"] == pytest.approx(0.05 - 0.05 * 1.1 / (1 + g))
    assert delta["1000BBBUSDT"] == pytest.approx(0.05 / (1 + g))           # closed: buy back the drifted short
    assert delta["CCCUSDT"] == pytest.approx(0.05) and drifted == 1.0
    delta, drifted = fc.kf_orders(prev, tgt, {}, {"AAA": 110.0})
    assert "AAAUSDT" not in delta and drifted == 0.0                        # no previous mid: no drift


def test_replay_on_the_fixture(fixture, tmp_path, monkeypatch):
    root, paper = fixture
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    o = fc.run(True, root, paper, D1, D2, D2, log=lambda s: None)
    ids = {json.loads(x)["id"] for x in reg.read_text().splitlines()}
    assert set(o["trials"]) <= ids and o["pool"] == metrics.trial_pool(None)["n_trials"]

    k, h = o["venues"]["kraken_futures"], o["venues"]["hyperliquid"]
    assert k["rebalances"] == 2 and k["rebalance_rows"] == 5 and k["rebalance_marked"] == 4
    assert k["paper_size"] == {D1: 500.0, D2: 500.0}
    s = {r["size"]: r for r in k["sizes"]}
    # 11.5 USD: AAA 1 bp, BBB 1.15 coins (1 at 10, 0.15 at 20 bps), CCC 2 bps; both sides alike
    bbb = (10 + 20 * 0.15) / 1.15
    assert s["11.5 USD"]["orders"] == 10 and s["11.5 USD"]["unfilled"] == 0
    assert s["11.5 USD"]["median"] == pytest.approx(2.0) and s["11.5 USD"]["mean"] == pytest.approx(
        (4 * 1 + 4 * bbb + 2 * 2) / 10)
    # 500 USD: BBB needs 50 coins of its 20, so it is unfilled on both days and sides
    assert s["m4_perps paper"]["unfilled"] == 4 and s["m4_perps paper"]["unfilled_share"] == pytest.approx(0.4)
    assert s["1,500 USD"]["reading"] == fc.reading(s["1,500 USD"]["median"], s["1,500 USD"]["p90"], fc.MODEL[
        "kraken_futures"])
    assert k["reading"] == s["m4_perps paper"]["reading"]

    # the hour profile on Hyperliquid at 11.5 USD: hour 14 (AAA 8 bps, BBB 31) makes the day's median 9.65, the
    # rebalance hour's (AAA 1, BBB 11.3) is 0.64x of it: cheap
    p = h["profile"]["11.5 USD"]["hours"]
    assert p[6]["median"] == pytest.approx(fc.stats(np.array([1.0, 1.0, bbb, bbb]))["median"])
    assert p[14]["orders"] == 8 and p[3]["orders"] == 0 and p[3]["median"] is None
    assert h["rebalance_vs_day"]["11.5 USD"]["reading"] == "cheap"

    # m4_perps on D2: sell 200 USD of AAA (AAA does not move: no drift), buy 500 USD of CCC at the 3-minute snapshot
    f = k["fills"]
    (d2,) = f["days"]
    assert d2["day"] == D2 and d2["orders"] == 2 and d2["with_book"] == 2
    assert d2["rebuilt_turnover"] == pytest.approx(0.07) and d2["booked"] == pytest.approx(2.0)
    assert d2["book"] == pytest.approx((200 * 1 + 500 * 2) / 700)
    assert f["book_wmean"] == pytest.approx(d2["book"]) and f["no_book"] == 0

    # m4_hl_small on D2: BBB buy 1.5 coins at 13.33 bps, AAA sell 0.1 coin at 1 bp, ZZZ has no book
    g = h["fills"]
    assert g["matched"] == 2 and g["no_book"] == 1 and g["booked_zero"] == 1 and g["booked_cap"] == 1
    assert g["book_median"] == pytest.approx(((10 + 20 * 0.5) / 1.5 + 1) / 2)
    assert g["book_wmean"] == pytest.approx((15 * (10 + 20 * 0.5) / 1.5 + 10 * 1) / 25)
    assert g["booked_wmean"] == pytest.approx((15 * 0 + 10 * 2) / 25)

    md = fc.markdown(json.loads(json.dumps(o, default=float)))
    assert "## Kraken Futures (m4_perps)" in md and "## Hyperliquid (m4_hl_small)" in md
    assert "| 1,500 USD |" in md and "3.8 (8.8 with taker)" in md and "4.4 (8.9 with taker)" in md
    assert "\u2014" not in md


def test_the_study_reads_and_registers_nothing_live(tmp_path, monkeypatch):
    """--no-register leaves the registry alone; a venue with no file gives empty tables, not an error."""
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    o = fc.run(False, tmp_path / "none", tmp_path / "paper", D1, D1, D1, log=lambda s: None)
    assert not reg.exists() or not any("m4_fill_c2" in x for x in reg.read_text().splitlines())
    assert o["venues"]["hyperliquid"]["rebalances"] == 0
    assert o["venues"]["hyperliquid"]["reading"] == "no data"
