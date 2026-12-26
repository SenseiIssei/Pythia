"""The forward report's band and sentence rules on synthetic journals. No network, no lab data.

Run from research/lab:  python -m pytest tests
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
import math
import sys

import numpy as np
import pytest

from lab import report
from lab.paper import forward_report as fr

START = fr.START_EQUITY


@pytest.fixture()
def reports(tmp_path, monkeypatch):
    """Reports (and the exported backtest series) in a temp folder, and the data root there too (fr.ROOT is
    bound from lab.data at import, so without this report_stats reads the lab's real reports)."""
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(fr, "ROOT", tmp_path)
    return tmp_path


def write_series(book: str, returns, period_days: float = 1.0) -> None:
    d = fr.backtest_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{book}.json").write_text(json.dumps({"book": book, "source": "synthetic", "period_days": period_days,
                                                "max_dd_pct": 10.0, "returns": list(map(float, returns))}))


def journal(root, book: str, equity: list[float], start_day: int = 1, **cols) -> list[dict]:
    rows = []
    for i, e in enumerate(equity):
        row = {"date": f"2026-10-{start_day + i:02d}", "equity": f"{e:.2f}", "turnover": "0.5" if i == 0 else "0.0",
               "paper_cost_bps": "5.0" if i == 0 else "0.0", "model_cost_bps": "7.5" if i == 0 else "0.0"}
        row.update({k: v[i] for k, v in cols.items()})
        rows.append(row)
    d = root / "paper" / book
    d.mkdir(parents=True, exist_ok=True)
    with (d / "journal.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return fr.read_journal(book, root)


# ---------------------------------------------------------------- band

def test_constant_returns_give_a_point_band():
    b = fr.bootstrap_band(np.full(500, 0.001), 20)
    want = (1.001 ** 20 - 1) * 100
    assert b["low_pct"] == pytest.approx(want) and b["high_pct"] == pytest.approx(want)
    assert b["median_pct"] == pytest.approx(want)
    assert b["dd_p95_pct"] == pytest.approx(0.0)


def test_band_widens_like_the_square_root_of_time():
    r = np.random.default_rng(1).normal(0.0, 0.02, 3000)
    short, long_ = fr.bootstrap_band(r, 5, block_days=1), fr.bootstrap_band(r, 20, block_days=1)
    assert short["low_pct"] < 0 < short["high_pct"]
    ratio = (long_["high_pct"] - long_["low_pct"]) / (short["high_pct"] - short["low_pct"])
    assert 1.7 < ratio < 2.3        # sqrt(4) = 2, give or take compounding and sampling
    assert abs(long_["median_pct"]) < 1.0


def test_weekly_series_scale_the_last_week():
    weekly = np.full(100, 0.07)
    assert fr.bootstrap_band(weekly, 14, period_days=7)["median_pct"] == pytest.approx((1.07 ** 2 - 1) * 100)
    # 10.5 days: one full week and half of another.
    assert fr.bootstrap_band(weekly, 10.5, period_days=7)["median_pct"] == pytest.approx((1.07 * 1.035 - 1) * 100)


def test_no_band_without_horizon_or_history():
    assert fr.bootstrap_band(np.full(100, 0.01), 0) is None
    assert fr.bootstrap_band(np.array([0.01]), 5) is None


def test_worst_dip_band_sees_losing_stretches():
    r = np.r_[np.full(50, -0.01), np.full(50, 0.01)]
    assert fr.bootstrap_band(r, 10)["dd_p95_pct"] > 5


def test_normal_band_from_growth_and_volatility():
    b = fr.normal_band(0.0, 0.20, 365)
    assert b["median_pct"] == pytest.approx(0.0)
    assert b["low_pct"] == pytest.approx(math.expm1(-1.6448536 * 0.2) * 100, rel=1e-6)
    assert fr.normal_band(0.1, 0.0, 30) is None


def test_position():
    band = {"low_pct": -2.0, "high_pct": 3.0}
    assert fr.position(-2.5, band) == "below"
    assert fr.position(0.0, band) == "inside"
    assert fr.position(3.5, band) == "above"
    assert fr.position(1.0, None) is None


# ---------------------------------------------------------------- sentence rules

def test_sentences_for_books():
    assert fr.book_verdict(0, 0, None, False, None, False, 0.0)[0] == "none"
    s, t = fr.book_verdict(3, 2, "inside", False, None, False, 0.4)
    assert s == "early" and t.startswith("Too early to say: 3 days of practice")
    s, t = fr.book_verdict(3, 2, "below", False, None, False, -3.0)
    assert s == "watch" and "worth watching" in t and "very little" in t
    s, t = fr.book_verdict(12, 11, "below", False, None, False, -6.0)
    assert (s, t) == ("watch", "Below the backtest's range after 11 days, worth watching.")
    assert fr.book_verdict(12, 11, "inside", False, None, False, 1.0) == (
        "on_track", "On track: inside the backtest's range after 11 days.")
    assert fr.book_verdict(12, 11, "above", False, None, False, 9.0)[0] == "ahead"
    assert fr.book_verdict(12, 11, None, False, None, False, 1.0)[0] == "unknown"
    s, t = fr.book_verdict(12, 11, "inside", True, None, False, -1.0)
    assert s == "watch" and "worst dip" in t
    assert "costs" not in fr.book_verdict(12, 11, "inside", False, 1.2, False, 1.0)[1]
    assert "2.0x what the backtest assumes" in fr.book_verdict(12, 11, "inside", False, 2.0, False, 1.0)[1]
    assert fr.book_verdict(31, 30, "inside", False, None, True, 1.0)[1].startswith("Ready for the gate 7 review.")


def test_sentences_for_autopilots():
    s, t = fr.autopilot_verdict("stopped", "stopped by you", 2.0, -0.5, 1.0, None, False, 10.0, -40.0)
    assert s == "stopped" and t.startswith("Stopped (stopped by you) after 2 days at -0.50 % (BTC +1.00 %).")
    assert "lost money even before fees" in t
    s, t = fr.autopilot_verdict("running", None, 0.25, -0.5, None, None, False, 2.0, -3.0)
    assert s == "early" and "6 hours running" in t
    assert fr.autopilot_verdict("running", None, 10, -9.0, None, None, True, 5.0, -800.0)[0] == "watch"
    s, t = fr.autopilot_verdict("running", None, 10, 1.0, 3.0, None, False, 120.0, 180.0)
    assert s == "unknown" and "behind BTC by 2.00 points" in t and "Fees took 67 %" in t
    assert "Fees" not in fr.autopilot_verdict("running", None, 10, 1.0, 3.0, None, False, 60.0, 180.0)[1]
    assert fr.autopilot_verdict("running", None, 10, 1.0, 0.0, "inside", False, 1.0, 2.0)[0] == "on_track"
    assert fr.fees_share_of_gross(10.0, -5.0) is None


# ---------------------------------------------------------------- synthetic journals

def test_book_below_its_backtest_is_worth_watching(reports):
    write_series("tsmom", np.random.default_rng(2).normal(0.001, 0.005, 800))
    j = journal(reports, "tsmom", [START * (1 - 0.01 * i) for i in range(1, 13)])
    row = fr.book_row("tsmom", j)
    assert row["days"] == 12 and row["elapsed_days"] == 11
    assert row["position"] == "below" and row["status"] == "watch"
    assert row["expected"]["method"] == "bootstrap"
    assert row["max_dd_pct"] == pytest.approx(12.0, abs=0.01)
    assert row["costs"]["ratio"] == pytest.approx(5.0 / 7.5)
    assert row["gate7"] == {"days": 12, "days_needed": 30, "trades": 1, "trades_needed": 30,
                            "trades_label": "rebalances", "progress": pytest.approx(1 / 30), "ready": False}


def test_book_inside_its_backtest_is_on_track(reports):
    write_series("tsmom_regime", np.random.default_rng(3).normal(0.001, 0.01, 800))
    eq = [START * (1.001 ** i) for i in range(1, 13)]
    row = fr.book_row("tsmom_regime", journal(reports, "tsmom_regime", eq))
    assert (row["position"], row["status"]) == ("inside", "on_track")


def test_modelled_only_books_and_funding(reports):
    eq = [9990.0, 10010.0, 10030.0]
    j = journal(reports, "picks_ls", eq, rebalanced=["True", "False", "False"], funding_pnl=["0", "-2", "-3"])
    row = fr.book_row("picks_ls", j)
    assert row["costs"]["modelled_only"] and row["costs"]["ratio"] is None
    assert row["costs"]["paper_pct"] == pytest.approx(0.05)     # 0.5 turnover at 10 bps
    assert row["funding_pct"] == pytest.approx(-0.05)
    assert row["expected"] is None and row["status"] == "early"


def test_missing_journal_is_not_started(reports):
    row = fr.book_row("m4_ls", [])
    assert row["status"] == "none" and row["gate7"]["progress"] == 0.0


def test_paused_books_say_so_and_keep_their_record(reports):
    eq = [START * (1 - 0.05 * i) for i in range(1, 13)]
    for b in ("pumpfun_migration", "eq1_hold_world_once", "onchain_meme_momentum_trail", "onchain_meme_trend_top"):
        row = fr.book_row(b, journal(reports, b, eq))
        assert row["paused"] == "2026-12-01" and row["sentence"].startswith("Paused since 2026-12-01")
        assert row["days"] == 12 and row["return_pct"] == pytest.approx(-60.0)
    for b in ("pumpfun_rt", "onchain_meme_organic_trend", "onchain_meme_fresh_win", "tsmom"):
        assert "paused" not in fr.book_row(b, journal(reports, b, eq)) and not fr.paused(b)


# ---------------------------------------------------------------- autopilots

def state(**over) -> dict:
    ap = {"config": {"id": "ap_1", "name": "Practice", "mode": "paper", "venue": "kraken", "capitalUsd": 10000,
                     "sleeves": []},
          "state": "running", "stopReason": None, "startedMs": 0, "stoppedMs": None, "startCapital": 10000.0,
          "equity": 10100.0, "pnl": 100.0, "fees": 20.0, "trades": 12, "floorEquity": 8500.0, "drawdownPct": 1.0,
          "bySleeve": [{"strategyId": "lab:breakout_top10", "name": "Lab breakout", "weight": 1.0}]}
    ap.update(over)
    return ap


ORDERS = [
    {"strategyId": "lab:breakout_top10", "status": "filled", "ts": 1000, "route": "paper",
     "realisedSlippageBps": 2.0, "modelledSlippageBps": 1.0},
    {"strategyId": "lab:breakout_top10", "status": "filled", "ts": 2000, "route": "paper",
     "realisedSlippageBps": 4.0, "modelledSlippageBps": 1.0},
    {"strategyId": "lab:breakout_top10", "status": "filled", "ts": 3000, "route": "demo",
     "realisedSlippageBps": 1.0, "modelledSlippageBps": 2.0},
    {"strategyId": "other", "status": "filled", "ts": 1500, "route": "paper",
     "realisedSlippageBps": 50.0, "modelledSlippageBps": 1.0},
    {"strategyId": "lab:breakout_top10", "status": "rejected", "ts": 1500, "route": "paper"},
]


def test_slippage_per_route_only_counts_its_own_fills():
    rows = fr.slippage_by_route(ORDERS, {"lab:breakout_top10"}, 0, 2500)
    assert rows == [{"route": "paper", "fills": 2, "median_realised_bps": 3.0, "median_modelled_bps": 1.0,
                     "ratio": 3.0}]
    assert [r["route"] for r in fr.slippage_by_route(ORDERS, {"lab:breakout_top10"}, 0, 9999)] == ["demo", "paper"]


def test_autopilot_row_against_btc_and_its_lab_book(reports):
    write_series("breakout_top10", np.random.default_rng(4).normal(0.0005, 0.01, 800))
    now = 10 * fr.DAY_MS
    prices = {0: 100.0, now: 103.0}
    row = fr.autopilot_row(state(), ORDERS, now, price_at=lambda ms: prices.get(ms))
    assert row["return_pct"] == pytest.approx(1.0) and row["btc_return_pct"] == pytest.approx(3.0)
    assert row["fees_share_of_gross"] == pytest.approx(20 / 120)
    assert row["trades_per_day"] == pytest.approx(1.2)
    assert row["lab_book"] == "breakout_top10" and row["expected"]["method"] == "bootstrap"
    assert row["status"] in ("on_track", "ahead")
    assert row["gate7"]["trades_label"] == "closed trades" and row["gate7"]["days"] == 10


def test_a_cut_amount_does_not_turn_dollars_into_a_bigger_return(reports):
    # ap_29742: $99,500 for nearly all of its run, cut to $20,000 minutes before its stop.
    ap = state(startCapital=20_000.0, equity=18_034.22, pnl=-1_965.78, fees=145.67, avgCapital=99_424.0,
               state="stopped", stopReason="stopped by you", stoppedMs=2 * fr.DAY_MS, bySleeve=[],
               curveNote="Curve repaired after the fact: 2 amount change(s).")
    row = fr.autopilot_row(ap, [], 2 * fr.DAY_MS, price_at=lambda ms: None)
    assert row["return_pct"] == pytest.approx(-1.977, abs=1e-3), "not -9.83 % of the new amount"
    assert row["fees_pct_of_capital"] == pytest.approx(0.1465, abs=1e-4), "not 0.73 %"
    assert "the $99,424 it worked with on average" in row["sentence"] and "Curve repaired" in row["sentence"]
    plain = fr.autopilot_row(state(), [], 10 * fr.DAY_MS, price_at=lambda ms: None)
    assert plain["return_pct"] == pytest.approx(1.0) and "worked with" not in plain["sentence"]


def test_trades_per_day_counts_orders_not_maker_child_fills(reports):
    # 12 closed-trade ticks from child fills, but 7 orders over ten days.
    row = fr.autopilot_row(state(orders=7), ORDERS, 10 * fr.DAY_MS, price_at=lambda ms: None)
    assert row["trades_per_day"] == pytest.approx(0.7)
    assert row["orders"] == 7 and row["trades"] == 12


def test_autopilot_near_its_floor_and_without_prices(reports):
    row = fr.autopilot_row(state(equity=9000.0, pnl=-1000.0, bySleeve=[]), [], 10 * fr.DAY_MS, price_at=lambda ms: None)
    assert row["btc_return_pct"] is None and row["status"] == "watch"
    assert "Closer to its stop than to its start" in row["sentence"]


def test_engine_down_is_reported_not_raised(reports, tmp_path):
    data = fr.build(now_ms=fr.DAY_MS, url="http://127.0.0.1:9/api/state", price_at=lambda ms: None, root=tmp_path)
    assert data["engine"]["reachable"] is False and data["engine"]["error"]
    assert data["autopilots"] == []
    assert "not reachable" in data["verdict"]
    assert len(data["books"]) == len(fr.BOOKS)          # every book listed, all "not started"
    assert "# Forward tests" in fr.markdown(data)
    off = fr.build(now_ms=fr.DAY_MS, url="off", price_at=lambda ms: None, root=tmp_path)
    assert "switched off" in off["engine"]["error"]


def test_engine_state_from_a_file(reports, tmp_path):
    f = tmp_path / "state.json"
    f.write_text(json.dumps({"autopilots": [state(state="stopped", stopReason="stopped by you", stoppedMs=fr.DAY_MS)],
                             "orders": ORDERS, "slippage": [{"venue": "kraken", "route": "paper", "fills": 3,
                                                             "medianRealisedBps": 1.0, "medianModelledBps": 2.0,
                                                             "ratio": 0.5, "enough": False}]}))
    data = fr.build(now_ms=2 * fr.DAY_MS, url=f.as_uri(), price_at=lambda ms: 100.0, root=tmp_path)
    assert data["engine"]["reachable"] and data["autopilots"][0]["status"] == "stopped"
    assert data["engine"]["slippage"][0]["ratio"] == 0.5
    assert "Practice" in fr.markdown(data)


# ---------------------------------------------------------------- evidence.json for the engine

def test_evidence_status_waits_ten_days():
    assert fr.EVIDENCE_MIN_DAYS == 10
    assert fr.evidence_status(9.9, "below", "watch") == "early"
    assert fr.evidence_status(10, "below", "watch") == "below"
    assert fr.evidence_status(12, "inside", "watch") == "watch"
    assert fr.evidence_status(12, "inside", "on_track") == "ok"
    assert fr.evidence_status(12, "above", "ahead") == "ok"
    assert fr.evidence_status(12, None, "unknown") == "none"


def test_evidence_file_per_book_and_autopilot(reports, tmp_path):
    write_series("tsmom", np.random.default_rng(2).normal(0.001, 0.005, 800))
    journal(tmp_path, "tsmom", [START * (1 - 0.01 * i) for i in range(1, 13)])          # 11 days, far below
    journal(tmp_path, "tsmom_regime", [START * 0.9, START * 0.8, START * 0.7])         # below, but 2 days
    f = tmp_path / "state.json"
    f.write_text(json.dumps({"autopilots": [state(bySleeve=[])], "orders": []}))
    data = fr.build(now_ms=3 * fr.DAY_MS, url=f.as_uri(), price_at=lambda ms: None, root=tmp_path)
    p = fr.write_evidence(data)
    assert p.name == "evidence.json" and p.parent == report.REPORTS / "forward"
    ev = json.loads(p.read_text(encoding="utf-8"))
    assert ev["min_days"] == 10 and ev["generated_ms"] == 3 * fr.DAY_MS
    ts = ev["books"]["tsmom"]
    assert ts["status"] == "below" and ts["days"] == 11
    assert ts["return_pct"] == pytest.approx(-12.0)
    assert ts["band_low_pct"] < ts["band_high_pct"] and ts["return_pct"] < ts["band_low_pct"]
    assert ts["band_method"] == "bootstrap"
    assert ev["books"]["tsmom_regime"]["status"] == "early"
    assert "m4_ls" not in ev["books"], "a book that has not started says nothing"
    ap = ev["autopilots"]["ap_1"]
    assert ap["status"] == "early" and ap["state"] == "running" and ap["band_low_pct"] is None
    assert not list(p.parent.glob("*.tmp"))


def test_evidence_is_strict_json(reports):
    data = {"generated_ms": 1, "books": [{"name": "x", "days": 12, "elapsed_days": 11.0, "return_pct": float("nan"),
                                          "expected": None, "position": None, "status": "unknown"}],
            "autopilots": []}
    text = json.dumps(fr.evidence(data), allow_nan=False)
    assert json.loads(text)["books"]["x"] == {"days": 11.0, "return_pct": None, "band_low_pct": None,
                                              "band_high_pct": None, "band_method": None, "status": "none"}


# ---------------------------------------------------------------- BTC above its 200-day average

def test_the_gate_calendar_holds_btc_on_a_day_after_a_close_above_its_200_day_average():
    D = fr.DAY_MS
    t0 = 20_000 * D
    # 200 closes at 100, then 120 (above), then 90 (below), then today.
    closes = [(t0 + i * D, 100.0) for i in range(200)] + [(t0 + 200 * D, 120.0), (t0 + 201 * D, 90.0)]
    cal = fr.gate_calendar(closes, t0 + 202 * D + 3_600_000)
    days = {d["day_ms"]: d for d in cal["days"]}
    assert cal["sma_days"] == 200
    assert days[t0 + 200 * D]["on"] is False, "100 is not above an average of 100"
    assert days[t0 + 201 * D]["on"] is True and days[t0 + 201 * D]["close"] == 90.0
    assert days[t0 + 202 * D]["on"] is False and days[t0 + 202 * D]["close"] is None, "today: set by yesterday's close"
    assert max(days) == t0 + 202 * D, "nothing after today"
    assert fr.gate_calendar(closes[:150], t0 + 202 * D) is None, "fewer than 200 closes"
    assert fr.gate_calendar(closes[:100] + closes[101:], t0 + 202 * D) is None, "a gap in the days"

    # On day 201 (gate on) from noon at 110 to its close at 90; day 202 off.
    r = fr.gated_return_pct(cal, t0 + 201 * D + D // 2, 110.0, t0 + 202 * D + 3_600_000, 95.0)
    assert r == pytest.approx((90.0 / 110.0 - 1) * 100)
    assert fr.gated_return_pct(cal, t0 + 202 * D, 90.0, t0 + 202 * D + 60_000, 99.0) == 0.0, "off: cash"
    assert fr.gated_return_pct(None, 0, 1.0, 1, 1.0) is None
    assert fr.gated_return_pct(cal, t0 - 5 * D, 1.0, t0 + 202 * D, 1.0) is None, "a day the calendar does not have"


def test_autopilots_carry_gated_btc_and_the_evidence_file_carries_the_calendar(reports, tmp_path):
    D = fr.DAY_MS
    now = 300 * D
    closes = [(i * D, 100.0 + i) for i in range(300)]        # rising: the gate is on
    f = tmp_path / "state.json"
    ap = state(bySleeve=[])
    ap.update(startedMs=now - D, stoppedMs=None)
    f.write_text(json.dumps({"autopilots": [ap], "orders": []}))
    data = fr.build(now_ms=now, url=f.as_uri(), price_at=lambda ms: 100.0 + ms / D, root=tmp_path,
                    closes_fetch=lambda: closes)
    row = data["autopilots"][0]
    assert row["btc_gated_return_pct"] == pytest.approx(row["btc_return_pct"]), "on every day: gated BTC is BTC"
    assert "btc_gated" in fr.markdown(data)
    ev = json.loads(fr.write_evidence(data).read_text(encoding="utf-8"))
    assert ev["btc_gate"]["sma_days"] == 200 and ev["btc_gate"]["days"][-1]["day_ms"] == now
    # Without closes: no calendar, n/a, nothing guessed.
    data = fr.build(now_ms=now, url=f.as_uri(), price_at=lambda ms: 100.0, root=tmp_path)
    assert data["btc_gate"] is None and data["autopilots"][0]["btc_gated_return_pct"] is None


# ---------------------------------------------------------------- M4L: the M4 paper books' bands

def test_export_backtests_writes_m4_hl_small_and_m4_perps_from_m4hs_series(reports, tmp_path, monkeypatch, capsys):
    import polars as pl

    from lab.experiments import fam_common, m4h
    monkeypatch.setattr(fam_common, "OUT", tmp_path / "sweep")              # the other books find nothing here
    monkeypatch.delenv("PYTHIA_AGENT_OUT", raising=False)
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setenv("PYTHIA_CACHE", str(cache))
    rng = np.random.default_rng(5)
    day0 = 1_704_067_200_000_000                                             # 2024-01-01
    for book, mu in (("m4_hl_small", 0.0015), ("m4_perps", 0.001)):
        pl.DataFrame({"day": day0 + np.arange(900, dtype=np.int64) * 86_400_000_000,
                      "ret": rng.normal(mu, 0.012, 900)}).write_parquet(cache / m4h.SERIES[book]["file"])
    monkeypatch.setattr(m4h, "build", lambda log=print, panel=None, tag="": pytest.fail("both series are there"))
    stamp = {"sha256": "c0ffee" + "0" * 58, "built": "2026-11-02", "rows": 9}
    (cache / "m4l_series.json").write_text(json.dumps({"panel": stamp, "books": {}}))
    fr.export_backtests(tmp_path / "source")
    for book in ("m4_hl_small", "m4_perps"):
        s = fr.load_series(book)
        assert s is not None and len(s["returns"]) == 900 and s["first"] == "2024-01-01"
        assert s["source"] == m4h.SERIES[book]["source"] and s["panel"] == stamp
        band = fr.expectation(book, 10)
        assert "frozen panel built 2026-11-02 sha256 c0ffee000000" in band["source"]
    assert "m4_hl_small and m4_perps skipped" not in capsys.readouterr().err


def test_m4l_only_exports_the_two_m4_books_and_nothing_else(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fr, "export_backtests", lambda src: calls.append(("all", src)))
    monkeypatch.setattr(fr, "export_m4l", lambda src: calls.append(("m4l", src)))
    monkeypatch.setattr(sys, "argv", ["x", "--export-backtests", "--m4l-only", "--source", str(tmp_path)])
    assert fr.main() == 0 and calls == [("m4l", tmp_path)]
    monkeypatch.setattr(sys, "argv", ["x", "--export-backtests"])
    assert fr.main() == 0 and calls[-1] == ("all", fr.ROOT)


def test_m4_hl_small_gets_a_band_and_a_position(reports):
    write_series("m4_hl_small", np.random.default_rng(6).normal(0.0015, 0.012, 900))
    row = fr.book_row("m4_hl_small", journal(reports, "m4_hl_small", [9990.2, 10013.5, 9967.3, 10136.8]))
    assert row["expected"]["method"] == "bootstrap" and row["position"] == "inside"
    assert row["expected"]["low_pct"] < row["return_pct"] < row["expected"]["high_pct"]


def test_m4_perps_gets_a_band_and_a_position(reports):
    write_series("m4_perps", np.random.default_rng(7).normal(0.001, 0.012, 900))
    eq = [10000.0 * (1.005 ** i) for i in range(13)]
    row = fr.book_row("m4_perps", journal(reports, "m4_perps", eq))
    assert row["expected"]["method"] == "bootstrap" and row["position"] in ("inside", "above")
    assert row["status"] != "unknown"


def test_funding_carry_gets_fcs2s_stored_band_when_no_file_is_exported(reports, tmp_path, monkeypatch):
    # results/funding_carry_step2_prereg.md: the band stored in results/funding_carry_step2.json, an exported file first
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setattr(fr, "RESULTS", res)
    assert fr.load_series("funding_carry") is None
    x = list(np.random.default_rng(8).normal(0.0005, 0.02, 910))
    (res / "funding_carry_step2.json").write_text(json.dumps({"band": {
        "book": "funding_carry", "source": "FCS2: synthetic", "period_days": 1, "max_dd_pct": 36.5, "returns": x,
        "panel": {"built": "2026-11-02", "sha256": "36774aa37afa" + "0" * 52}}}))
    row = fr.book_row("funding_carry", journal(reports, "funding_carry", [10000.0 * 1.002 ** i for i in range(25)]))
    e = row["expected"]
    assert e["method"] == "bootstrap" and "FCS2: synthetic, 910 out-of-sample days" in e["source"]
    assert "sha256 36774aa37afa" in e["source"] and row["position"] is not None and row["status"] != "unknown"
    write_series("funding_carry", [0.001] * 40)
    assert fr.load_series("funding_carry")["source"] == "synthetic"
    assert fr.stored_series("m4_perps", res) is None


def test_the_stink_bid_books_get_sb2s_bands_c1_by_its_schedule_in_weekly_blocks(tmp_path, monkeypatch):
    # results/stinkbid_step2_prereg.md: "bands" by book, C1's per fee schedule, bootstrapped in the stored blocks
    monkeypatch.setattr(fr, "RESULTS", tmp_path)
    rng = np.random.default_rng(4)
    bands = {k: {"source": f"SB2 {k}", "period_days": 1, "block_days": 7, "returns": list(rng.normal(0, 0.003, 400))}
             for k in ("stinkbid", "stinkbid_cb:eu_entry", "stinkbid_cb:intro")}
    (tmp_path / "stinkbid_step2.json").write_text(json.dumps({"bands": bands}))
    assert fr.stored_series("stinkbid")["source"] == "SB2 stinkbid"
    assert fr.stored_series("stinkbid_cb", schedule="intro")["source"] == "SB2 stinkbid_cb:intro"
    assert fr.stored_series("stinkbid_cb") is None and fr.stored_series("stinkbid_cb", schedule="mid") is None
    e = fr.expectation("stinkbid_cb", 30, "eu_entry")
    want = fr.bootstrap_band(np.array(bands["stinkbid_cb:eu_entry"]["returns"]), 30, block_days=7)
    assert {k: e[k] for k in want} == want and want != fr.bootstrap_band(
        np.array(bands["stinkbid_cb:eu_entry"]["returns"]), 30)
    idx, w = fr.block_draws(400, 10.5, block_days=7)
    assert idx.shape == (fr.SIMS, 11) and w[-1] == 0.5


def test_a_stored_band_too_short_or_unreadable_gives_none(tmp_path):
    (tmp_path / "funding_carry_step2.json").write_text(json.dumps({"band": {"returns": [0.01] * 29}}))
    assert fr.stored_series("funding_carry", tmp_path) is None
    (tmp_path / "funding_carry_step2.json").write_text("{not json")
    assert fr.stored_series("funding_carry", tmp_path) is None


def test_perps_neutral_gets_pns2bs_stored_band(reports, tmp_path, monkeypatch):
    # results/perps_neutral_step2b_prereg.md: the band stored in results/perps_neutral_step2b.json, an exported file first
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setattr(fr, "RESULTS", res)
    assert fr.load_series("perps_neutral") is None
    x = list(np.random.default_rng(9).normal(0.0008, 0.01, 910))
    (res / "perps_neutral_step2b.json").write_text(json.dumps({"band": {
        "book": "perps_neutral", "source": "PNS2B: synthetic", "period_days": 1, "max_dd_pct": 20.0, "returns": x,
        "panel": {"built": "2026-11-02", "sha256": "abcdef123456" + "0" * 52}}}))
    row = fr.book_row("perps_neutral", journal(reports, "perps_neutral", [10000.0 * 1.003 ** i for i in range(25)]))
    e = row["expected"]
    assert e["method"] == "bootstrap" and "PNS2B: synthetic, 910 out-of-sample days" in e["source"]
    assert row["position"] is not None and row["status"] != "unknown"
    write_series("perps_neutral", [0.001] * 40)
    assert fr.load_series("perps_neutral")["source"] == "synthetic"


def test_picks_ls_v2_gets_pls2s_stored_band_in_place_of_the_approximate_one(reports, tmp_path, monkeypatch):
    # results/picks_ls_v2_retro_prereg.md (registered after the fact): the band in results/picks_ls_v2_step2.json
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setattr(fr, "RESULTS", res)
    assert fr.load_series("picks_ls_v2") is None
    x = list(np.random.default_rng(10).normal(0.0007, 0.012, 903))
    (res / "picks_ls_v2_step2.json").write_text(json.dumps({"band": {
        "book": "picks_ls_v2", "source": "PLS2 (nachträglich): synthetic", "period_days": 1, "max_dd_pct": 28.0,
        "returns": x}}))
    row = fr.book_row("picks_ls_v2", journal(reports, "picks_ls_v2", [10000.0 * 1.002 ** i for i in range(25)]))
    e = row["expected"]
    assert e["method"] == "bootstrap" and "PLS2 (nachträglich): synthetic, 903 out-of-sample days" in e["source"]
    assert "frozen panel" not in e["source"] and row["position"] is not None and row["status"] != "unknown"
    assert fr.stored_series("picks_ls", res) is None


# ---------------------------------------------------------------- funding drag of the perps books

def write_funding(book: str, paid) -> None:
    d = fr.funding_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{book}.json").write_text(json.dumps({"book": book, "source": "synthetic replay", "first": "2024-01-01",
                                                "last": "2026-06-28", "funding": list(map(float, paid))}))


def long_journal(root, book: str, equity, funding_pct) -> list[dict]:
    """A journal of len(equity) consecutive days from 2026-10-01 (journal() stops at the month's end)."""
    from datetime import date, timedelta
    d = root / "paper" / book
    d.mkdir(parents=True, exist_ok=True)
    with (d / "journal.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "equity", "turnover", "paper_cost_bps", "model_cost_bps", "funding_pct"])
        for i, (e, f) in enumerate(zip(equity, funding_pct)):
            w.writerow([(date(2026, 10, 1) + timedelta(days=i)).isoformat(), f"{e:.2f}", "0.5" if i == 0 else "0.0",
                        "5.0" if i == 0 else "0.0", "7.5" if i == 0 else "0.0", f])
    return fr.read_journal(book, root)


def spike_journal(root, book: str = "m4_hl_small") -> list[dict]:
    """40 days of m4_hl_small's journal: 1 bp of equity paid a day, then 3 days at 1 % each (the spike), then calm."""
    paid = [0.0] + [0.0001] * 33 + [0.01, 0.01, 0.01] + [0.0001] * 3
    eq = list(START * np.cumprod(1 - np.array(paid)))
    return long_journal(root, book, eq, [f"{-p * 100:.4f}" for p in paid])


def test_journal_funding_reads_funding_pct_and_funding_pnl(reports):
    j = journal(reports, "m4_perps", [10000.0, 9990.0, 10010.0], funding_pct=["0.0", "-0.05", "0.02"])
    assert [p for _, p in fr.journal_funding(j)] == pytest.approx([0.0, 0.0005, -0.0002])
    j = journal(reports, "picks_ls_v2", [9990.0, 10000.0, 10050.0], funding_pnl=["0", "-9.99", "5"])
    # funding_pnl in USD on the equity before the row (9990, then 10000)
    assert [p for _, p in fr.journal_funding(j)] == pytest.approx([0.0, 0.001, -0.0005])
    assert fr.journal_funding(journal(reports, "perps_neutral", [10000.0, 10010.0])) is None
    assert fr.journal_funding([]) is None


def test_funding_windows_cover_calendar_days_and_annualise(reports):
    rows = fr.journal_funding(spike_journal(reports))
    w7, w30, all_ = fr.funding_window(rows, 7), fr.funding_window(rows, 30), fr.funding_window(rows, None)
    assert w7["days"] == 7 and w7["paid_pct"] == pytest.approx(3.0 + 0.04)          # the 3 spike days and 4 calm ones
    assert w7["ann_pct"] == pytest.approx(3.04 / 7 * 365)
    assert w30["days"] == 30 and w30["paid_pct"] == pytest.approx(3.0 + 27 * 0.01)
    assert all_["days"] == 39 and all_["paid_pct"] == pytest.approx(3.0 + 36 * 0.01)
    young = fr.funding_window(rows[:4], 7)
    assert young["days"] == 3 and young["ann_pct"] == pytest.approx(0.03 / 3 * 365)
    assert fr.funding_window(rows[:1], 7)["ann_pct"] is None


def test_a_funding_spike_beyond_the_backtests_7_day_windows_is_flagged_and_moves_no_status(reports):
    write_series("m4_hl_small", np.random.default_rng(11).normal(0.001, 0.01, 900))
    before = fr.book_row("m4_hl_small", spike_journal(reports))
    # The backtest: 0.03 % of equity a day give or take 0.02, so 7-day windows top out near 30 % a year.
    write_funding("m4_hl_small", np.random.default_rng(12).normal(0.0003, 0.0002, 900))
    row = fr.book_row("m4_hl_small", spike_journal(reports))
    f = row["funding_line"]
    assert f["booked"] and f["backtest"]["ann_pct"] == pytest.approx(10.95, abs=0.5)
    assert 11 < f["backtest"]["d7_p95_ann_pct"] < 20
    assert f["d7"]["ann_pct"] > 100 and f["beyond_p95"] is True
    assert "Funding paid 158.5 % a year over the last 7 days (backtest paid 1" in row["sentence"]
    assert "beyond 19 in 20 of the backtest's 7-day windows (their 95th percentile paid 1" in row["sentence"] and "worth watching" in row["sentence"]
    # Measurement only: the status and the evidence the engine reads stay what the returns say.
    assert before["funding_line"]["beyond_p95"] is None
    assert (row["status"], row["position"]) == (before["status"], before["position"])
    assert fr.evidence_entry(row) == fr.evidence_entry(before)
    # Calm again: 7 days at 1 bp a day stay under the backtest's 95th percentile.
    eq = list(START * 0.9999 ** np.arange(40))
    calm = long_journal(reports, "m4_hl_small", eq, ["-0.0100"] * 40)
    f = fr.book_row("m4_hl_small", calm)["funding_line"]
    assert f["beyond_p95"] is False and "worth watching" not in f["sentence"]


def test_without_an_exported_backtest_funding_the_line_shows_the_book_alone(reports):
    row = fr.book_row("m4_hl_small", spike_journal(reports))
    f = row["funding_line"]
    assert f["backtest"] is None and f["beyond_p95"] is None
    assert f["d30"]["paid_pct"] == pytest.approx(3.27) and row["sentence"].endswith("over the last 7 days.")
    assert fr.backtest_funding("m4_perps") is None
    write_funding("m4_perps", [0.001] * 29)                                       # too short to say anything
    assert fr.backtest_funding("m4_perps") is None


def test_only_the_perps_books_carry_a_funding_line(reports):
    eq = [START * 1.001 ** i for i in range(1, 13)]
    assert "funding_line" not in fr.book_row("tsmom", journal(reports, "tsmom", eq))
    assert "funding_line" not in fr.book_row("picks_ls", journal(reports, "picks_ls", eq, funding_pnl=["-1"] * 12))
    pn = fr.book_row("perps_neutral", journal(reports, "perps_neutral", eq))
    assert pn["funding_line"]["booked"] is False and pn["sentence"].endswith("Its journal books no funding apart.")
    v2 = fr.book_row("picks_ls_v2", journal(reports, "picks_ls_v2", eq, funding_pnl=["2"] * 12))
    assert v2["funding_line"]["d7"]["paid_pct"] < 0 and "Funding received" in v2["sentence"]


def test_the_report_shows_the_funding_table_and_stays_strict_json(reports):
    write_funding("m4_hl_small", np.random.default_rng(12).normal(0.0003, 0.0002, 900))
    spike_journal(reports)
    journal(reports, "perps_neutral", [START * 1.001 ** i for i in range(1, 13)])
    data = fr.build(now_ms=40 * fr.DAY_MS, url="off", price_at=lambda ms: None, root=reports)
    md = fr.markdown(data)
    assert "## Funding drag (perps books)" in md
    line = next(x for x in md.splitlines() if x.startswith("| m4_hl_small |") and "a year" in x)
    assert "+3.040 % (+158.5 % a year)" in line and "beyond p95" in line
    assert "| perps_neutral |" in md and "not booked apart" in md
    json.dumps(data, allow_nan=False)
    json.dumps(fr.evidence(data), allow_nan=False)
    assert "funding_line" not in json.dumps(fr.evidence(data))


def test_save_funding_writes_only_a_replay_equal_to_its_band(reports, capsys):
    net = np.random.default_rng(13).normal(0.0, 0.01, 100)
    paid = np.full(100, 0.0002)
    assert not fr.save_funding("m4_perps", paid, net, net + 1e-6, "s", "2024-01-01", "2024-04-09")
    assert not fr.save_funding("m4_perps", paid, net, net[:-1], "s", "2024-01-01", "2024-04-09")
    assert not fr.save_funding("m4_perps", paid, net, None, "s", "2024-01-01", "2024-04-09")
    assert not (fr.funding_dir() / "m4_perps.json").exists()
    assert "differs from its band" in capsys.readouterr().err
    assert fr.save_funding("m4_perps", paid, net, net + 1e-12, "s", "2024-01-01", "2024-04-09")
    ref = fr.backtest_funding("m4_perps")
    assert ref["ann_pct"] == pytest.approx(7.3) and ref["d7_p95_ann_pct"] == pytest.approx(7.3)
    assert ref["days"] == 100 and ref["source"] == "s"


def test_export_funding_runs_from_main(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fr, "export_funding", lambda src: calls.append(src))
    monkeypatch.setattr(sys, "argv", ["x", "--export-funding", "--source", str(tmp_path)])
    assert fr.main() == 0 and calls == [tmp_path]


# ---------------------------------------------------------------- the USD books (F1, C1, H2)

def usd_book(root, book: str, rows: list[dict], latest: dict | None = None) -> list[dict]:
    d = root / "paper" / book
    d.mkdir(parents=True, exist_ok=True)
    with (d / "journal.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    if latest is not None:
        (d / "latest.json").write_text(json.dumps(latest))
    return fr.read_journal(book, root)


def test_stinkbid_reads_its_usd_journal_and_twin(reports):
    eq = [90.0, 90.0, 90.4, 91.2, 91.9159, 91.9159]
    usd_book(reports, "stinkbid", [
        {"day": f"2026-12-{2 + i:02d}", "last_hour_us": "0", "equity_usd": e, "dd": "0.0", "closed": 3 * i, "open": 0,
         "net_bps": "127.7", "twin_equity_usd": "91.6411", "twin_closed": 2 * i, "twin_open": 0, "twin_net_bps": "126.2",
         "both": 2 * i, "hl_only": i, "twin_only": 0} for i, e in enumerate(eq)])
    row = next(b for b in fr.paper_books(reports) if b["name"] == "stinkbid")
    assert row["since"] == "2026-12-02" and row["days"] == 6 and row["elapsed_days"] == 5.0
    assert abs(row["return_pct"] - (eq[-1] / 90.0 - 1) * 100) < 1e-9
    assert row["status"] == "early" and row["usd"]["start_usd"] == 90.0
    assert row["gate7"]["trades"] == 15 and row["gate7"]["trades_label"] == "closed fills"
    assert "91.92 of 90.00 USD" in row["sentence"] and "hl_only 5, twin_only 0" in row["sentence"]
    assert "Binance twin 91.64 USD, 10 closed" in row["sentence"]
    assert "15/30 fills" in fr.markdown({"generated": "x", "verdict": "x", "books": [row], "autopilots": [],
                                         "engine": {"reachable": False, "url": "off", "error": "off"}})


def test_stinkbid_cb_follows_its_default_schedule(reports):
    sched = {"eu_entry": [0.0025, 0.005], "mid": [0.004, 0.006], "intro": [0.006, 0.012]}
    rows = []
    for i, (a, b, c) in enumerate([(90.0, 90.0, 90.0), (90.1, 90.07, 89.99), (91.0, 90.63, 89.91)]):
        rows.append({"day": f"2026-12-{3 + i:02d}", "closed": 13, "open": 0, "gross_bps": "136.3",
                     "equity_usd_eu_entry": a, "net_bps_eu_entry": "76.6", "dd_eu_entry": "0.0",
                     "equity_usd_mid": b, "net_bps_mid": "48.6", "dd_mid": "0.0",
                     "equity_usd_intro": c, "net_bps_intro": "-6.8", "dd_intro": "0.0",
                     "twin_closed": 13, "both": 13, "cb_only": 0, "twin_only": 0})
    j = usd_book(reports, "stinkbid_cb", rows, {"schedules": sched, "default_schedule": "intro"})
    row = fr.book_row("stinkbid_cb", j, root=reports)
    assert row["since"] == "2026-12-03" and row["days"] == 3
    assert abs(row["return_pct"] - (89.91 / 90.0 - 1) * 100) < 1e-9
    assert row["usd"]["schedule"] == "intro"
    assert "Fee schedule intro (its default): 89.91 of 90.00 USD" in row["sentence"]
    assert "eu_entry 91.00 USD (+76.6 bps); mid 90.63 USD (+48.6 bps)" in row["sentence"]
    (reports / "paper" / "stinkbid_cb" / "latest.json").write_text(json.dumps({"default_schedule": "mid"}))
    row = fr.book_row("stinkbid_cb", j, root=reports)                 # the schedule latest.json names
    assert abs(row["return_pct"] - (90.63 / 90.0 - 1) * 100) < 1e-9 and "intro 89.91 USD" in row["sentence"]


def test_hlp_from_its_start_usd_with_status_and_reason(reports):
    eq = [54.47, 54.477, 54.48, 54.4841, 54.4931]
    rows = [{"day": f"2026-12-{2 + i:02d}", "ts_us": "0", "index": e / 54.47, "equity_usd": e, "peak_usd": e,
             "dd": "0.0", "status": "in", "why": ""} for i, e in enumerate(eq)]
    j = usd_book(reports, "hlp", rows, {"state": {"start_usd": 54.47, "status": "in"}})
    row = fr.book_row("hlp", j, root=reports)
    assert row["since"] == "2026-12-02" and row["days"] == 5
    assert abs(row["return_pct"] - (54.4931 / 54.47 - 1) * 100) < 1e-9
    assert "status in, no withdrawal reason" in row["sentence"] and row["gate7"]["trades_label"] == "rebalances"
    rows[-1].update(status="exiting", why="drawdown 10 % from the peak")
    j = usd_book(reports, "hlp", rows, None)
    row = fr.book_row("hlp", j, root=reports)
    assert "status exiting, withdrawal reason: drawdown 10 % from the peak" in row["sentence"]
    assert "H2: not yet, judged on 2026-12-16." in row["sentence"]


def test_hlp_line_shows_the_frozen_h2_verdict(reports):
    # lab.paper.hlp_h2: the verdict of 2026-12-16 in one sentence once reports/hlp/h2.json exists
    rows = [{"day": "2026-12-16", "ts_us": "0", "index": 1.0, "equity_usd": 54.47, "status": "in", "why": ""}]
    j = usd_book(reports, "hlp", rows, {"state": {"start_usd": 54.47, "status": "in"}})
    (reports / "reports" / "hlp").mkdir(parents=True)
    (reports / "reports" / "hlp" / "h2.json").write_text(json.dumps({
        "verdict": "not ready", "book": "in", "missing_hours": 7, "blind_days": [], "return_14d": 0.0021}))
    row = fr.book_row("hlp", j, root=reports)
    assert ("H2 of 2026-12-16: not ready (book in, 7 missing hours of at most 6, blind days: none; 14 days +0.21%, "
            "reported, never judged).") in row["sentence"]


def test_stinkbid_f2_shows_its_bands_expected_fills_a_month(reports, monkeypatch):
    # results/stinkbid_f2_fillgap_prereg.md: F2's prereg band defines fills a month; the line shows horizon 30's
    monkeypatch.setattr(fr, "RESULTS", reports)
    rows = [{"day": f"2026-12-{9 + i:02d}", "status": "running", "start_day": "2026-12-07", "equity_usd": 510.291,
             "closed": 1, "open": 0, "net_bps": "291.0", "net_bps_20": "280.0", "low_coverage": 1.0,
             "low_coin": "AAVE"} for i in range(3)]
    j = usd_book(reports, "stinkbid_f2", rows)
    assert "Expected fills" not in fr.book_row("stinkbid_f2", j, root=reports)["sentence"]   # no band stored
    band = {"returns": [0.0] * 40, "period_days": 1, "block_days": 7,
            "horizons": {"30": {"fills": {"low": 20.0, "median": 77.0, "high": 191.0}}}}
    (reports / "stinkbid_f2_band.json").write_text(json.dumps({"bands": {"stinkbid_f2": band}}))
    s = fr.book_row("stinkbid_f2", j, root=reports)["sentence"]
    assert "1 closed fills (0 open)" in s
    assert "Expected fills in 30 days by X17's band 20 / 77 / 191 (5th / 50th / 95th percentile)." in s


# ---------------------------------------------------------------- a book of single events (results/event_books_leak_prereg.md)

def upbit_state(root, events: list[dict], ended: str | None = None) -> None:
    d = root / "paper" / "upbit_fade"
    d.mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text(json.dumps({"start_ms": 1, "ended": ended,
                                              "events": {e["market"]: e for e in events}}))


def upbit_event(coin: str, status: str, day: int = 1, net: float | None = None) -> dict:
    t0 = int(datetime(2027, 1, day, 0, 30, tzinfo=timezone.utc).timestamp() * 1000)
    e = {"market": f"KRW-{coin}", "coin": coin, "status": status, "d": f"2027-01-{day:02d}"}
    if status in ("open", "closed"):
        e["entry_ms"] = t0
    if status == "closed":
        e |= {"exit_ms": t0 + 7 * fr.DAY_MS, "net": net, "controls": []}
    return e


def upbit_page(row: dict) -> tuple[str, str]:
    md = fr.markdown({"generated": "x", "verdict": "x", "books": [row], "autopilots": [],
                      "engine": {"reachable": False, "url": "off", "error": "off"}})
    lines = [ln for ln in md.splitlines() if "upbit_fade" in ln]
    assert len(lines) == 2
    return lines[0], lines[1]


def test_a_book_without_an_event_shows_its_counts_and_never_a_percentage(reports):
    assert not [b for b in fr.paper_books(reports) if b["name"] == "upbit_fade"]             # before its first run
    upbit_state(reports, [])
    row = next(b for b in fr.paper_books(reports) if b["name"] == "upbit_fade")
    assert "return_pct" not in row and "max_dd_pct" not in row and "since" not in row and row["days"] == 0
    assert row["sentence"] == ("No event yet: 0 new markets seen, 0 entered, 0 skipped, 0 missed, 0 ruled out. "
                               "Judged once, at the 40th entered event.")
    assert row["gate7"]["trades_needed"] == 40 and not row["gate7"]["ready"] and row["status"] == "early"
    upbit_state(reports, [upbit_event("A", "out"), upbit_event("B", "missed"), upbit_event("C", "skipped"),
                          upbit_event("D", "open", 3)])
    row = next(b for b in fr.paper_books(reports) if b["name"] == "upbit_fade")
    assert row["sentence"].startswith("No closed event yet, 1 open: 4 new markets seen, 1 entered, 1 skipped, 1 missed, "
                                      "1 ruled out.")
    assert "return_pct" not in row and row["since"] == "2027-01-03"
    text, table = upbit_page(row)
    assert "%" not in text and "%" not in table and "1/40 events" in table and table.count("n/a") == 5


def test_a_book_of_events_counts_its_closed_ones(reports):
    upbit_state(reports, [upbit_event("A", "closed", 1, 0.10), upbit_event("B", "closed", 5, -0.04),
                          upbit_event("C", "open", 20)])
    row = fr.event_row("upbit_fade", reports)
    assert abs(row["return_pct"] - 50 * 0.06 / 1000 * 100) < 1e-9 and row["events"]["net_bps"] == pytest.approx(300)
    assert row["max_dd_pct"] == pytest.approx((1 - 1003 / 1005) * 100)
    assert (row["since"], row["last"], row["days"], row["gate7"]["trades"]) == ("2027-01-01", "2027-01-12", 12, 3)
    assert "2 closed events, 1 open" in row["sentence"] and "+300.0 bps net an event, 1003.00 of 1000 USD" in row["sentence"]
    assert "+0.30 %" in upbit_page(row)[1]
    upbit_state(reports, [upbit_event("A", "closed", 1, 0.10)], ended="not passed: x")
    assert fr.event_row("upbit_fade", reports)["sentence"].endswith("Ended, not passed: x.")
    (reports / "paper" / "upbit_fade" / "state.json").write_text("{")
    row = fr.event_row("upbit_fade", reports)
    assert "cannot be read" in row["sentence"] and row["status"] == "watch"
    assert "%" not in "".join(upbit_page(row))


def test_the_event_book_moves_no_other_row_and_nothing_the_engine_reads(reports):
    eq = [90.0, 90.4, 91.2]
    usd_book(reports, "stinkbid", [{"day": f"2026-12-{2 + i:02d}", "equity_usd": e, "closed": i, "open": 0}
                                   for i, e in enumerate(eq)])

    def build() -> tuple[str, list[dict]]:
        d = fr.build(1_798_000_000_000, url="off", price_at=lambda ms: None, root=reports)
        return json.dumps(fr.evidence(d), sort_keys=True), [b for b in d["books"] if b["name"] != "upbit_fade"]
    before = build()
    assert "stinkbid" in before[0]
    for events in ([], [upbit_event("A", "closed", 1, 0.10)]):
        upbit_state(reports, events)
        assert build() == before
