"""Maker instead of taker on C2's recorded books (results/maker_c2_prereg.md): the level size read, the trade-through
and queue fills, the cross after N snapshots, the reading rule, the yearly turnover, and a replay of the whole study
on a small fixture of recorded snapshots in the collector's layout. Synthetic rows only. Run from research/lab:
python -m pytest tests/test_maker_c2.py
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
from lab.experiments import maker_c2 as mk

D1 = "2026-11-24"
HL = "hyperliquid"


def book(mid: float, half_bps: float, step_bps: float, sz: float, n: int = 20) -> dict:
    """A symmetric book: best levels half_bps from the mid, then every step_bps, sz coins a level."""
    b = [mid * (1 - (half_bps + k * step_bps) / 1e4) for k in range(n)]
    a = [mid * (1 + (half_bps + k * step_bps) / 1e4) for k in range(n)]
    return {"bid_px": b, "bid_sz": [sz] * n, "ask_px": a, "ask_sz": [sz] * n}


def row(day: str, slot: int, coin: str, bk: dict, venue: str = HL) -> dict:
    """slot: 5-minute steps after the venue's rebalance minute (slot 0 is the marked rebalance row)."""
    h, m = pb.REBALANCE[venue]
    t = dc.us(day) + (h * 60 + m) * 60_000_000 + slot * pb.SLOT_US + 7_000_000
    return {"ts_us": t, "collected_us": t, "known_us": t, "backfilled": False, "slot_us": t - t % pb.SLOT_US,
            "symbol": coin, "coin": coin, "rebalance": slot == 0, **bk}


def bbb(bid0_sz: float) -> dict:
    bk = book(10.0, 10, 10, 1.0)
    bk["bid_sz"] = [bid0_sz] + bk["bid_sz"][1:]
    return bk


def rows() -> list[dict]:
    """AAA: the price falls 2 bps at slot 2 (the ask reaches the posted bid: a buy fills by trade-through, a sale
    runs away). BBB: a still price, the best bid's size 1, 0.5, 3, 0.5 ... (3 coins left the level by slot 3: the
    queue fills a buy of 1.15 coins behind 1), slot 6 missing. CCC: the snapshot alone (dropped)."""
    out = [row(D1, 0, "AAA", book(100.0, 1, 1, 10.0))]
    out.append(row(D1, 1, "AAA", book(100.0, 1, 1, 10.0)))
    out += [row(D1, k, "AAA", book(99.98, 1, 1, 10.0)) for k in range(2, 9)]
    sizes = [1.0, 0.5, 3.0, 0.5, 0.5, 0.5, None, 0.5, 0.5]
    out += [row(D1, k, "BBB", bbb(s)) for k, s in enumerate(sizes) if s is not None]
    out.append(row(D1, 0, "CCC", book(50.0, 2, 1, 100.0)))
    return out


def frame(rs: list[dict]) -> pl.DataFrame:
    return (pl.DataFrame(rs, schema=pb.SCHEMA)
            .with_columns(day=pl.col("collected_us") // pb.pit.DAY_US * pb.pit.DAY_US,
                          hour=pl.col("slot_us") % pb.pit.DAY_US // 3_600_000_000)
            .sort("symbol", "slot_us"))


def test_level_size_reads_listed_emptied_and_unknown():
    px = np.array([[10.0, 9.9, 9.8], [10.0, 9.9, 9.8], [10.0, 9.9, 9.8]])
    sz = np.array([[1.0, 2.0, 3.0]] * 3)
    s = mk.level_size(px, sz, np.array([9.9, 9.85, 9.5]), True)
    assert s[0] == 2.0 and s[1] == 0.0 and np.isnan(s[2])       # listed, inside the range (emptied), past it
    ask = np.array([[10.1, 10.2, 10.3]] * 2)
    s = mk.level_size(ask, sz[:2], np.array([10.05, 10.4]), False)
    assert s[0] == 0.0 and np.isnan(s[1])                       # below the best ask: emptied; past the 20th: unknown


def test_replay_fills_by_trade_through_and_queue_and_crosses_after_n():
    D = frame(rows())
    A = mk.arrays(D)
    first = D.with_row_index("i").filter(pl.col("rebalance")).sort("symbol")
    O = first["i"].to_numpy().astype(np.int64)                  # AAA, BBB, CCC
    usd = np.full(3, 11.5)
    b, s = mk.replay(A, O, usd, True, HL), mk.replay(A, O, usd, False, HL)
    # AAA buy: taker 1 bp + 4.5; filled at the bid earns 1 bp and pays 1.5; filled at slot 2 (not within 1)
    assert b["taker0"][0] == pytest.approx(5.5) and b["filled_cost"][0] == pytest.approx(0.5)
    assert not b[1]["tt"][0] and b[3]["tt"][0] and b[6]["tt"][0]
    assert b[1]["net_tt"][0] == pytest.approx(0.0, abs=1e-6) and b[3]["net_tt"][0] == pytest.approx(5.0)
    # AAA sale: never filled; crossing at slot 3 sells at 99.98's bid: 3 bps under the old mid, adverse 2 bps
    assert not s[6]["tt"][0] and not s[6]["q"][0]
    assert s[3]["cross"][0] == pytest.approx(3.0 + 4.5, abs=1e-3) and s[3]["adverse"][0] == pytest.approx(2.0)
    assert s[3]["net_tt"][0] == pytest.approx(5.5 - 7.5, abs=1e-3)
    # BBB buy: 1.15 coins behind 1; 0.5 + 2.5 left by slot 3: the queue fills, trade-through never
    tk = (10 * 1 + 20 * 0.15) / 1.15 + 4.5
    assert b["taker0"][1] == pytest.approx(tk)
    assert not b[1]["q"][1] and b[3]["q"][1] and not b[6]["tt"][1]
    assert b[3]["net_q"][1] == pytest.approx(tk - (1.5 - 10)) and b[3]["net_tt"][1] == pytest.approx(0.0, abs=1e-9)
    # slot 6 is missing: N 6 crosses at slot 7 and stays valid; CCC has no later snapshot: dropped
    assert b[6]["valid"][1] and not b[1]["valid"][2] and not b[6]["valid"][2]


def test_boot_reading_proposal_and_turnover():
    net, day = np.array([1.0, 2.0, 3.0, 4.0]), np.array([0, 0, 1, 1])
    lo, hi = mk.boot(net, day, n=500)
    assert 1.5 <= lo <= hi <= 3.5
    assert mk.boot(np.array([]), np.array([])) == (None, None)
    assert mk.reading(0.2, 3.0) == "maker saves" and mk.reading(-3.0, -0.1) == "maker costs"
    assert mk.reading(-1.0, 1.0) == "unclear" and mk.reading(None, None) == "no data"
    rs = [{"n": 1, "net_tt": 2.0, "reading": "maker saves"}, {"n": 3, "net_tt": 4.04, "reading": "maker saves"},
          {"n": 6, "net_tt": 9.0, "reading": "unclear"}]
    p = mk.proposal(8.9, rs)
    assert p["proposed"] == 4.9 and p["n"] == 3
    assert mk.proposal(8.9, [dict(r, reading="unclear") for r in rs])["proposed"] is None
    assert mk.turnover_year([{"turnover": "0.9"}, {"turnover": "0.2"}, {"turnover": "0"}]) == pytest.approx(36.5)
    assert mk.turnover_year([]) is None


def test_replay_on_the_fixture(tmp_path, monkeypatch):
    root, paper = tmp_path / "perps_books", tmp_path / "paper"
    (root / HL).mkdir(parents=True)
    pl.DataFrame(rows(), schema=pb.SCHEMA).write_parquet(root / HL / f"{D1}.parquet")
    for b, rs in (("m4_perps", [{"date": D1, "equity": 10000, "turnover": 0.5}]),
                  ("perps_neutral", [{"date": D1, "equity": 10000, "turnover": 0.9}]),
                  ("m4_hl_small", [{"date": "2026-11-22", "equity": 10000, "turnover": 0.9},
                                   {"date": "2026-11-23", "equity": 10000, "turnover": 0.2},
                                   {"date": D1, "equity": 10000, "turnover": 0.0}])):
        (paper / b).mkdir(parents=True)
        with (paper / b / "journal.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["date", "equity", "turnover"])
            w.writeheader()
            w.writerows(rs)
    (paper / "perps_neutral" / "state.json").write_text(json.dumps({"weights": {"A": 0.02, "B": -0.04, "C": 0.03}}))
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    o = mk.run(True, root, paper, D1, D1, D1, log=lambda s: None)
    ids = {json.loads(x)["id"] for x in reg.read_text().splitlines()}
    assert set(o["trials"]) <= ids and len(o["trials"]) == 6 and o["pool"] == metrics.trial_pool(None)["n_trials"]

    h = o["venues"][HL]
    assert h["rebalances"] == 1 and h["rebalance_rows"] == 3
    assert h["sizes_usd"] == {"m4_perps paper": {D1: 500.0}, "perps_neutral paper": {D1: 300.0}}
    r = {(x["size"], x["n"]): x for x in h["rows"]}
    x = r[("11.5 USD", 3)]
    assert x["orders"] == 6 and x["valid"] == 4 and x["dropped"] == 2         # CCC both sides
    assert x["fill_tt"] == pytest.approx(0.25) and x["fill_q"] == pytest.approx(0.5)
    assert x["saving_filled"] == pytest.approx(5.0)
    # AAA buy +5, BBB buy 0 (same book), AAA sale -2, BBB sale crosses a bid thinned to 0.5: 18 / 1.15 against 13 / 1.15
    assert x["net_tt"] == pytest.approx((5.0 + 0 - 2.0 - 5 / 1.15) / 4, abs=1e-3)
    assert r[("11.5 USD", 1)]["fill_tt"] == 0.0 and r[("11.5 USD", 1)]["net_tt"] == pytest.approx(-5 / 1.15 / 4)
    assert x["reading"] == mk.reading(x["lo"], x["hi"])
    assert [p["hour"] for p in h["profile"]["11.5 USD"] if p["orders"]] == [6]
    assert o["venues"]["kraken_futures"]["rows"][0]["reading"] == "no data"

    y = o["yearly"]["m4_hl_small"]
    assert y["turnover_year"] == pytest.approx(36.5) and y["model"] == pytest.approx(8.9)
    assert o["books"]["perps_neutral"]["proposed"] is None and o["books"]["perps_neutral"]["model"] == 10.0

    md = mk.markdown(json.loads(json.dumps(o, default=float)))
    assert "## Hyperliquid" in md and "## Yearly cost at 50 and 500 USD of capital" in md
    assert "| m4_hl_small (Hyperliquid) | 50 USD |" in md and "\u2014" not in md


def test_the_study_registers_nothing_without_register(tmp_path, monkeypatch):
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    o = mk.run(False, tmp_path / "none", tmp_path / "paper", D1, D1, D1, log=lambda s: None)
    assert not reg.exists() or not any("maker_c2" in x for x in reg.read_text().splitlines())
    assert all(b["proposed"] is None for b in o["books"].values())
