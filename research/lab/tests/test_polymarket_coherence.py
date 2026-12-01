"""The Polymarket coherence study (lab.experiments.polymarket_coherence) on a synthetic data folder in the collector's
format: the ladder phrases, the fill along the asks with fees, the minimums and the haircut, the units of a day
(complete events, NO sets, binaries, nested pairs), the resolution check, the snapshot to snapshot runs, the panel cut
and the trials registered first. No network, no order, no key.

Run from research/lab:  python -m pytest tests/test_polymarket_coherence.py
"""

from __future__ import annotations

import json
import math
import urllib.request
from pathlib import Path

import polars as pl
import pytest

from lab import metrics
from lab.experiments import polymarket_coherence as C

TS = 1_795_151_703_016                                  # 2026-11-20 05:15 UTC
DAY = 86_400_000


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))
    monkeypatch.setenv("PYTHIA_PM_DIR", str(tmp_path / "pm"))


def leg(asks, rate=0.0, min_size=5.0):
    return {"asks": asks, "rate": rate, "expo": 1.0, "min_size": min_size}


def test_ladder_phrases():
    assert C.rung("Will Bitcoin reach $100,000 by December 31, 2026?", "Yes")[1:] == (100_000.0, "up")
    assert C.rung("Will Bitcoin reach $110,000 by December 31, 2026?", "Yes")[0] == \
        C.rung("Will Bitcoin reach $100,000 by December 31, 2026?", "Yes")[0]
    assert C.rung("Will Hyperliquid dip to $20 by December 31, 2026?", "Yes")[1:] == (20.0, "down")
    assert C.rung("Will the price of Bitcoin be above $56,000 on November 21?", "Yes")[1:] == (56_000.0, "up")
    assert C.rung("Will X reach 120k?", "Yes")[1] == 120_000.0
    assert C.rung("Spread: Lions (-3.5)", "Lions")[1:] == (3.5, "up")
    assert C.rung("Spread: Lions (+3.5)", "Lions")[1:] == (-3.5, "up")
    assert C.rung("Magic vs. Nets: O/U 221.5", "Over")[1:] == (221.5, "up")
    assert C.rung("Magic vs. Nets: O/U 221.5", "Under") is None
    # the first run read this as an "under" (down) ladder and bought the wrong legs
    assert C.rung("Total Kills Over/Under 27.5 in Game 1?", "Over")[1:] == (27.5, "up")
    assert C.rung("Total Kills Over/Under 27.5 in Game 1?", "Under") is None
    assert C.rung("Will BTC close between $90,000 and $95,000?", "Yes") is None
    assert C.rung("Will Jerome Powell be TIME Person of the Year 2026?", "Yes") is None


def test_fill_walks_the_asks_with_the_haircut():
    legs = [leg([(0.40, 100.0)]), leg([(0.55, 100.0)])]
    f = C.fill(legs, 1.0, 50)
    assert f["exec"] and f["n"] == pytest.approx(50 / 0.95)
    assert f["net"] == pytest.approx(50 / 0.95 * 0.99 - 50)
    # the second level costs more than the payoff after the haircut: the walk stops at the first level's 100 sets
    legs = [leg([(0.40, 100.0), (0.50, 100.0)]), leg([(0.55, 100.0)] * 1 + [(0.56, 100.0)])]
    w = C.walk(legs, 1.0, None)
    assert w["n"] == pytest.approx(100.0) and w["outlay"] == pytest.approx(95.0) and not w["dry"]
    # depth runs out
    w = C.walk([leg([(0.40, 10.0)]), leg([(0.55, 100.0)])], 1.0, None)
    assert w["dry"] and w["n"] == pytest.approx(10.0)
    # a 1 cent gap is eaten by the haircut, a fee eats a 5 cent one
    assert not C.fill([leg([(0.49, 100.0)]), leg([(0.50, 100.0)])], 1.0, 50)["exec"]
    assert not C.fill([leg([(0.40, 100.0)], rate=0.25), leg([(0.55, 100.0)], rate=0.25)], 1.0, 50)["exec"]


def test_minimum_order_and_capital():
    # a leg at 0.2 cents needs 500 shares for 1 USD: 500 sets cost about 490 USD, more than 100
    legs = [leg([(0.002, 10_000.0)]), leg([(0.97, 10_000.0)])]
    assert C.min_sets(legs) == pytest.approx(500.0)
    assert not C.fill(legs, 1.0, 100)["exec"]
    assert C.fill(legs, 1.0, 1000)["exec"]
    # too little depth for 1 USD: never executable
    assert math.isinf(C.min_sets([leg([(0.01, 5.0)]), leg([(0.9, 100.0)])]))
    # 10 USD buys 5 sets of a 0.95 pair only when 5 x 0.95 fits
    f = C.fill([leg([(0.45, 100.0)]), leg([(0.50, 100.0)])], 1.0, 10)
    assert f["exec"] and f["outlay"] <= 10 + 1e-9


def day_frames(ts=TS, gap=True):
    """Event E (neg_risk, three outcomes A, B, Cc), a binary market M, a BTC ladder L1 (100k) and L2 (110k), and a
    neg_risk event F whose third market has no book."""
    live = pl.DataFrame({
        "id": ["A", "B", "Cc", "M", "L1", "L2", "F1", "F2", "F3"],
        "event_id": ["E", "E", "E", "EM", "EL", "EL", "F", "F", "F"],
        "neg_risk": [True, True, True, False, False, False, True, True, True],
        "question": ["Will A win?", "Will B win?", "Will C win?", "Will M happen?",
                     "Will Bitcoin reach $100,000 in December?", "Will Bitcoin reach $110,000 in December?",
                     "F1?", "F2?", "F3?"],
        "outcome_a": ["Yes"] * 9, "end_ms": [ts + 10 * DAY] * 9, "fee_rate": [0.0] * 9, "fee_exponent": [1.0] * 9,
        "min_size": [5.0] * 9, "ts_ms": [ts] * 9})
    a = 0.30 if gap else 0.42                           # YES asks of E sum to 0.90 (a gap) or 1.02
    books = {("A", "yes"): [(a, 1000.0)], ("B", "yes"): [(0.30, 1000.0)], ("Cc", "yes"): [(0.30, 1000.0)],
             ("A", "no"): [(0.72, 1000.0)], ("B", "no"): [(0.72, 1000.0)], ("Cc", "no"): [(0.72, 1000.0)],
             ("M", "yes"): [(0.50, 1000.0)], ("M", "no"): [(0.51, 1000.0)],
             ("L1", "yes"): [(0.40, 1000.0)], ("L1", "no"): [(0.61, 1000.0)],
             ("L2", "yes"): [(0.45, 1000.0)], ("L2", "no"): [(0.50, 1000.0)],
             ("F1", "yes"): [(0.20, 1000.0)], ("F2", "yes"): [(0.20, 1000.0)]}
    rows = [{"ts_ms": ts, "market_id": m, "side": s, "token": f"{m}{s}", "bid_px": [], "bid_sz": [],
             "ask_px": [p for p, _ in v], "ask_sz": [z for _, z in v]} for (m, s), v in books.items()]
    return live, pl.DataFrame(rows, schema_overrides={"bid_px": pl.List(pl.Float64), "bid_sz": pl.List(pl.Float64)})


def test_units_of_a_day():
    live, books = day_frames()
    us = {u["uid"]: u for u in C.units(live, books)}
    assert "event_yes:E" in us and "event_yes:F" not in us          # F3 has no book: F not complete
    assert us["event_no:E"]["payoff"] == 2.0 and len(us["event_no:E"]["legs"]) == 3
    assert "event_no:F" not in us                                   # F's markets have no NO book
    assert "binary:M" in us and "binary:F1" not in us
    # up ladder: YES of 100k and NO of 110k
    assert us["nested:L1:L2"]["legs"] == [("L1", "yes"), ("L2", "no")]
    rows = {r["uid"]: r for r in C.day_rows("2026-11-20", live, books)}
    assert rows["event_yes:E"]["gross_c"] == pytest.approx(10.0) and rows["event_yes:E"]["exec50"]
    assert rows["event_no:E"]["gross_c"] == pytest.approx(200 - 216) and not rows["event_no:E"]["exec50"]
    assert rows["binary:M"]["gross_c"] == pytest.approx(-1.0) and not rows["binary:M"]["exec10"]
    assert rows["nested:L1:L2"]["gross_c"] == pytest.approx(10.0) and rows["nested:L1:L2"]["exec10"]
    assert rows["nested:L1:L2"]["days_to_end"] == pytest.approx(10.0)


def test_resolution_as_assumed():
    assert C.realised([("L1", "yes"), ("L2", "no")], 1.0, {"L1": 1.0, "L2": 1.0}) is True
    assert C.realised([("L1", "yes"), ("L2", "no")], 1.0, {"L1": 0.0, "L2": 1.0}) is False
    assert C.realised([("A", "yes"), ("B", "yes")], 1.0, {"A": 0.0, "B": 0.0}) is False   # winner outside the set
    assert C.realised([("A", "no"), ("B", "no"), ("Cc", "no")], 2.0, {"A": 1.0, "B": 0.0, "Cc": 0.0}) is True
    assert C.realised([("A", "no"), ("B", "no")], 1.0, {"A": 1.0}) is None


def test_runs_snapshot_to_snapshot():
    days = ["d1", "d2", "d3", "d4"]
    r = C.runs(days, {"d1": {"x", "y"}, "d2": {"x"}, "d3": {"x"}, "d4": {"y"}})
    assert r["next_share"] == pytest.approx(2 / 4)          # d1->d2 keeps x of 2, d2->d3 x of 1, d3->d4 none of 1
    assert r["run_max"] == 3 and r["gaps"] == 3


def write_pm(root: Path):
    for i, d in enumerate(["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]):
        live, books = day_frames(TS - (4 - i) * DAY, gap=(i != 4))
        (root / "live").mkdir(parents=True, exist_ok=True)
        (root / "books").mkdir(parents=True, exist_ok=True)
        live.write_parquet(root / "live" / f"{d}.parquet")
        books.write_parquet(root / "books" / f"{d}.parquet")
    (root / "forecasts").mkdir(parents=True, exist_ok=True)
    (root / "forecasts" / "resolved.json").write_text(json.dumps(
        {"A": {"outcome": 0.0}, "B": {"outcome": 1.0}, "Cc": {"outcome": 0.0}, "L1": {"outcome": 1.0},
         "L2": {"outcome": 0.0}}), encoding="utf-8")
    cut = C.PANEL_CUT_S
    (root / "cache").mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"market_id": ["P1", "P2", "P1", "P2", "Q1", "Q2"], "event_id": ["P", "P", "P", "P", "Q", "Q"],
                  "t_s": [cut - 86_400, cut - 86_400, cut + 10, cut + 10, cut - 86_400, cut - 86_400],
                  "p": [0.6, 0.5, 0.9, 0.9, 0.3, 0.5], "neg_risk": [1.0, 1.0, 1.0, 1.0, 0.0, 0.0],
                  "y": [1.0, 0.0, 1.0, 0.0, 0.0, 0.0]}).write_parquet(root / "cache" / "panel.parquet")
    (root / "resolved" / "markets").mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"id": ["Q1", "Q2"], "question": ["Will ETH reach $3,000?", "Will ETH reach $3,500?"],
                  "outcome_a": ["Yes", "Yes"], "outcome": [0.0, 0.0]}).write_parquet(
        root / "resolved" / "markets" / "2026-06.parquet")


def test_run_end_to_end(tmp_path):
    write_pm(tmp_path / "pm")
    o = C.run(log=lambda *a: None)
    assert o["days"] == ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]
    reg = [json.loads(x) for x in Path(metrics.registry_path()).read_text(encoding="utf-8").splitlines()]
    ids = {r["id"] for r in reg}
    assert {t["id"] for t in C.TRIALS} <= ids and len(C.TRIALS) == 13
    ey = o["kinds"]["event_yes"]
    c50 = next(c for c in ey["cells"] if c["capital"] == 50)
    assert c50["gaps"] == 4 and c50["persist"]["run_max"] == 4 and c50["persist"]["next_share"] == pytest.approx(0.75)
    assert c50["resolved"] == 4 and c50["as_assumed"] == 1.0 and c50["events_week"] == pytest.approx(1.0)
    assert ey["reading"][50]["verdict"] == "not worth it at this size"
    nest = next(c for c in o["kinds"]["nested"]["cells"] if c["capital"] == 50)
    assert nest["gaps"] == 5 and nest["as_assumed"] == 1.0
    p = o["panel"]
    assert p["event_days"] == 1 and p["over_share"] == 1.0 and p["over_c_med"] == pytest.approx(10.0)
    assert p["pair_days"] == 1 and p["wrong_share"] == 1.0 and p["wrong_c_med"] == pytest.approx(20.0)
    md = C.markdown(json.loads(json.dumps(o, default=float)))
    assert "not worth it at this size" in md and "\u2014" not in md


def test_reading_rule():
    base = {"events_week": 4.0, "net_med": 6.0, "resolved": 12, "as_assumed": 1.0}
    assert C.reading(base)["verdict"] == "worth a forward look"
    for k, v in (("events_week", 2.0), ("net_med", 4.0), ("resolved", 9), ("as_assumed", 0.9)):
        r = C.reading(dict(base, **{k: v}))
        assert r["verdict"] == "not worth it at this size" and len(r["missing"]) == 1


def test_paper_only_no_order_code():
    src = Path(C.__file__).read_text(encoding="utf-8")
    imports = [x for x in src.splitlines() if x.startswith(("import ", "from "))]
    for bad in ("api", "web3", "eth_account", "py_clob_client", "requests", "urllib", "solders", "nacl"):
        assert not any(bad in x.split() or f".{bad}" in x or f"{bad}," in x for x in imports), bad
    for bad in ("private_key", "sign_order", "post_order", "create_order", "api_key"):
        assert bad not in src
