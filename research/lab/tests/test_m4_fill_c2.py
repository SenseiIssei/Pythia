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


# ---------------------------------------------------------------- the second look (results/m4_fill_c2_r2_prereg.md)

def test_the_second_look_waits_for_its_last_full_day():
    from datetime import datetime, timezone
    assert (fc.R2_FIRST, fc.R2_LAST) == ("2026-11-24", "2026-12-23") and len(fc.days(fc.R2_FIRST, fc.R2_LAST)) == 30
    assert not fc.r2_ready(datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc))
    assert not fc.r2_ready(datetime(2026, 12, 24, 0, 5, tzinfo=timezone.utc))
    assert fc.r2_ready(datetime(2026, 12, 24, 0, 10, tzinfo=timezone.utc))
    assert [t["id"] for t in fc.TRIALS] == ["hand:m4_fill_c2:kraken_futures", "hand:m4_fill_c2:hyperliquid"]


def snap(day: str, coin: str, bk: dict) -> pl.DataFrame:
    return pl.DataFrame([{"day": dc.us(day), "coin": coin, **bk}],
                        schema={"day": pl.Int64, "coin": pl.Utf8, **{k: pb.LEVEL for k in bk}})


def test_zero_fields_one_tick_and_a_paper_mid_through_the_touch():
    # one tick: 99.99 / 100.00, then 0.01 a level; the paper's mid rounded to the ask (limit 1 % through: 101.0)
    one = {"bid_px": [99.99 - 0.01 * k for k in range(20)], "bid_sz": [1.0] * 20,
           "ask_px": [100.0 + 0.01 * k for k in range(20)], "ask_sz": [1.0] * 20}
    R = snap(D1, "AAA", one)
    z = fc.zero_fields(R, dc.us(D1), "AAA", True, 0.05, "101.0")
    assert z["one_tick"] is True and z["through"] is True
    assert z["paper_mid_bps"] == pytest.approx((100.0 / 99.995 - 1) * 1e4)
    assert z["replay_paper"] == 0.0 and z["replay_book"] == pytest.approx(0.5, abs=0.01)
    # wide: 10 bps half spread, 10 bps a level; a sell whose paper mid lies below the best bid floors at 0
    R = snap(D1, "BBB", book(100.0, 10, 10, 1.0))
    z = fc.zero_fields(R, dc.us(D1), "BBB", False, 0.5, str(99.85 * 0.99))
    assert z["one_tick"] is False and z["through"] is True and z["replay_paper"] == 0.0
    assert z["paper_mid_bps"] == pytest.approx(15.0) and z["replay_book"] == pytest.approx(10.0)
    z = fc.zero_fields(R, dc.us(D1), "BBB", False, 0.5, None)              # no limit price: the book side only
    assert "through" not in z and z["replay_book"] == pytest.approx(10.0)
    assert fc.zero_fields(R, dc.us(D2), "BBB", False, 0.5, "99") == {}     # no snapshot that day


def test_zero_summary_persists_and_its_cause():
    def o(day, side, booked, one, through=False, raw=None, frm="book"):
        return {"day": day, "side": side, "booked": abs(booked), "booked_raw": booked if raw is None else raw,
                "booked_from": frm, "one_tick": one, "through": through, "spread_bps": 1.0,
                "paper_mid_bps": 0.5, "replay_book": 0.5, "replay_paper": 0.0 if booked == 0 else booked}
    rows = [o("2026-11-25", "buy", 0.0, True, True), o("2026-12-02", "sell", 0.0, True, raw=-0.0),
            o("2026-12-03", "buy", 3.0, False), o("2026-12-09", "buy", 2.0, False),
            o("2026-12-09", "sell", 50.0, False, frm="impact")]
    z = fc.zero_summary(json.loads(json.dumps(rows)))                       # -0.0 survives the JSON
    assert (z["walked"], z["zeros"], z["cap"]) == (4, 2, 0)
    assert z["new_days"] == {"walked": 3, "zeros": 1, "share": pytest.approx(1 / 3)} and z["persists"] == "persists"
    assert z["first_look_days"]["zeros"] == 1 and z["sells_exact"] == 1 and z["sells"] == 1
    assert z["weeks"] == [{"week": "2026-11-23", "walked": 1, "zeros": 1}, {"week": "2026-11-30", "walked": 2,
                                                                            "zeros": 1},
                          {"week": "2026-12-07", "walked": 1, "zeros": 0}]
    assert z["one_tick_zero"] == 1.0 and z["one_tick_nonzero"] == 0.0 and z["cause"] == "mid rounded to the touch"
    assert z["replay_paper_zero"] == 2 and z["replay_book_zero"] == 0
    rows = [o("2026-12-02", "buy", 0.0, False, True), o("2026-12-03", "sell", 0.0, False, True),
            o("2026-12-04", "buy", 2.0, False), o("2026-12-05", "buy", 2.0, True), o("2026-12-06", "buy", 2.0, True)]
    z = fc.zero_summary(rows)
    assert z["cause"] == "mid read before the book" and z["persists"] == "persists" and z["sells_exact"] == 0
    rows = [o("2026-12-02", "buy", 0.0, True), o("2026-12-03", "buy", 0.0, False)] + \
        [o("2026-12-04", "buy", 2.0, False)] * 7
    z = fc.zero_summary(rows)
    assert z["cause"] == "not decided by the recorded book" and z["persists"] == "faded"   # 2 of 9
    z = fc.zero_summary([])
    assert z["cause"] == "no data" and z["persists"] == "no data"


def test_coin_shares_name_the_thin_coins():
    orders = [{"coin": "ACE", "usd": 100.0, "book": 100.0}, {"coin": "BTC", "usd": 900.0, "book": 2.0},
              {"coin": "XPL", "usd": 100.0, "book": 12.0}, {"coin": "ZZZ", "usd": 50.0, "book": None},
              {"coin": "YYY", "usd": 50.0, "book": float("nan")}]
    s = fc.coin_shares(orders)
    tot = 100 * 100 + 900 * 2 + 100 * 12
    assert [c["coin"] for c in s["top"]] == ["ACE", "BTC", "XPL"]
    assert s["thin"] == pytest.approx((10000 + 1200) / tot)
    assert fc.coin_shares([]) == {"top": [], "thin": None}


def journal(path, n: int = 40) -> None:
    (path / "paper" / "m4_perps").mkdir(parents=True, exist_ok=True)
    with (path / "paper" / "m4_perps" / "journal.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "equity", "paper_cost_bps", "turnover", "weights"])
        w.writeheader()
        for i in range(n):
            w.writerow({"date": dc.day_str(dc.us("2026-10-21") + i * pb.pit.DAY_US),
                        "equity": 10000 * (1.002 ** i), "paper_cost_bps": 0.2 * 6.4 if i else 0,
                        "turnover": 0.2 if i else 0, "weights": "{}"})


def test_w2_line_reproduces_paper_review_and_moves_with_the_cost(tmp_path):
    from lab.paper import review_perps as rp
    journal(tmp_path)
    rows = rp.journal("m4_perps", tmp_path)
    assert fc.restated_at(rows, rp.BOOKS["m4_perps"]["c2"]) == pytest.approx(rp.restated("m4_perps", rows))
    rv = rp.book_review("m4_perps", rows[:35], None)                      # paper_review a few days behind
    w = fc.w2_line(20.0, tmp_path, json.loads(json.dumps(rv, default=float)))
    c = w["check"]
    assert c["agree"] and c["rows"] == 35 and c["last"] == rows[34]["date"]
    assert w["rows"] == 40 and w["booked"]["kind"] == "cap" and w["at_measured"]["kind"] == "cap"
    assert w["at_measured"]["eur"] > rp.capital_line(rows, rp.restated("m4_perps", rows))["eur"]   # dearer: more EUR
    rv["capital_c2"] = {**rv["capital_c2"], "eur": rv["capital_c2"]["eur"] + 5}
    assert not fc.w2_line(20.0, tmp_path, rv)["check"]["agree"]
    assert "check" not in fc.w2_line(None, tmp_path, None) and fc.w2_line(None, tmp_path / "none", None) == {
        "rows": 0}


def test_second_look_replay_on_the_fixture(fixture, tmp_path, monkeypatch):
    root, paper = fixture
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    assert paper == tmp_path / "paper"
    o = fc.run_r2(True, root, tmp_path, D1, D2, log=lambda s: None)
    ids = [json.loads(x)["id"] for x in reg.read_text().splitlines()]
    assert ids.count("hand:m4_fill_c2:kraken_futures") == 1 and not any("r2" in i for i in ids)
    fc.run_r2(True, root, tmp_path, D1, D2, log=lambda s: None)
    assert len(reg.read_text().splitlines()) == len(ids)                   # first id wins: nothing added
    r2 = o["r2"]
    assert o["prereg"] == fc.R2_PREREG and r2["missing"] == {"kraken_futures": [], "hyperliquid": []}
    assert r2["w2"]["rows"] == 2 and "check" not in r2["w2"]               # no paper_review under tmp_path
    # m4_hl_small's BBB buy booked 0.0 at a 10 bps spread step book: not one tick, no limit price
    z = r2["zeros"]
    assert z["walked"] == 2 and z["zeros"] == 1 and z["with_book"] == 1 and z["one_tick_zero"] == 0.0
    assert r2["shares"]["kraken_futures"]["top"][0]["coin"] == "CCC"
    md = fc.markdown_r2(json.loads(json.dumps(o, default=float)))
    assert "## Old against new" in md and "## m4_hl_small's 0 bps" in md and "## W2's line of m4_perps" in md
    assert "| Kraken Futures (m4_perps) | median bps | 4.6 |" in md and "14 of 30" in md
    assert "## Kraken Futures (m4_perps)" in md and "\u2014" not in md
    o2 = fc.run_r2(False, root, tmp_path / "x", D1, D2, log=lambda s: None)
    assert o2["r2"]["w2"] == {"rows": 0}
