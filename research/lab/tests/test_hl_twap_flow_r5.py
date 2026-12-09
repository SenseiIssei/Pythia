"""R5 (lab.experiments.hl_twap_flow_r5, lab.collect.hl_twaps) on synthetic orders and a synthetic lake: an order counts
only while it runs and only for a whole block ahead, an early end only from its moment on, buys minus sells, the usual
volume from the 42 candles before, the side, the cut, the resume of the fetch and the trial registered first.

Run from research/lab:  python -m pytest tests/test_hl_twap_flow_r5.py
"""

from __future__ import annotations

import json
import urllib.request

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import hl_twaps, pit
from lab.experiments import hl_funding_hour_r4 as r4
from lab.experiments import hl_twap_flow_r5 as R
from lab.ops import trial_audit

LO, B, MIN = R.LO_MS, R.B_MS, 60_000
K = (r4.CUT_US - r4.LO_US) // r4.BLOCK


@pytest.fixture(autouse=True)
def no_net(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))


def order(coin, start, side, sz, minutes, end=None, how="finished"):
    """The rows of one order: started at `start` ms, ended at `end` ms."""
    rows = [[coin, start, side, str(sz), minutes, "activated", start // 1000]]
    return rows + ([[coin, start, side, str(sz), minutes, how, end // 1000]] if end else [])


def line(*orders, rows=None):
    h = [r for o in orders for r in o]
    return json.dumps([0, rows or len(h), min((r[1] for r in h), default=None), h])


def flow(*lines):
    q, n = R.announced(lines, ["AAA", "BTC"], K)
    return q[:, 0], n


def test_an_order_counts_for_whole_blocks_ahead():
    """Started 1 hour after boundary 10 for 9 hours: it runs to 2 hours after boundary 12, so only boundary 11 counts."""
    start = LO + 10 * B + 60 * MIN
    q, n = flow(line(order("AAA", start, "B", 900, 540)))
    assert np.flatnonzero(q).tolist() == [11] and q[11] == pytest.approx(900 / 540 * 240)
    assert flow(line(order("AAA", start, "B", 900, 539 + 60)))[0].nonzero()[0].tolist() == [11]
    assert flow(line(order("AAA", start, "B", 900, 660)))[0].nonzero()[0].tolist() == [11, 12]
    assert flow(line(order("AAA", start, "B", 900, 200)))[1]["never at a boundary"] == 1
    assert flow(line(order("AAA", LO + 10 * B, "B", 900, 600)))[0].nonzero()[0].tolist() == [11]   # not its own boundary


def test_an_early_end_counts_from_its_moment():
    start = LO + 10 * B + 60 * MIN
    for end, want in ((LO + 12 * B + MIN, [11, 12]), (LO + 12 * B, [11]), (LO + 11 * B - MIN, [])):
        q, _ = flow(line(order("AAA", start, "S", 900, 6000, end, "terminated")))
        assert np.flatnonzero(q).tolist() == want and (q <= 0).all()


def test_buys_minus_sells_over_accounts_and_btc_left_out():
    a, b = order("AAA", LO + 1, "B", 2400, 480), order("AAA", LO + 2, "S", 600, 480)
    q, n = flow(line(a, order("BTC", LO + 1, "B", 5, 480), order("xyz:TSLA", LO + 1, "B", 5, 480)), line(b, rows=2000))
    assert q[1] == pytest.approx((2400 - 600) / 2) and q[2] == 0
    assert n["started on a perp"] == 2 and n["at the row limit"] == 1 and n["cut inside the window"] == 1


def test_a_row_after_the_cut_stops():
    with pytest.raises(SystemExit):
        flow(line(order("AAA", R.CUT_MS - B, "B", 1, 480, R.CUT_MS)))


def lake(tmp_path, orders, px=None, vol=1e6):
    free = tmp_path / "free"
    for p in ("hl_candles_4h", "hl_twaps", "perps_all/hyperliquid/funding"):
        (free / p).mkdir(parents=True)
    rows = []
    for c in ("AAA", "BTC"):
        x = 10.0
        for k in range(-11, K + 1):
            x = (px or {}).get(k, x) if c == "AAA" else x
            rows.append((c, r4.LO_US + (k - 1) * r4.BLOCK, x, x, x, vol / x, 5))
        pl.DataFrame({"ts_us": [r4.LO_US + h * pit.HOUR_US for h in range(-1, 4 * K)], "funding_rate": 0.0}).write_parquet(
            free / "perps_all" / "hyperliquid" / "funding" / f"{c}.parquet")
    pl.DataFrame(rows, orient="row", schema=["coin", "ts_us", "high", "low", "close", "volume", "n"]).write_parquet(
        free / "hl_candles_4h" / "candles.parquet")
    (free / "hl_twaps" / "twaps.jsonl").write_text("\n".join(orders) + "\n", encoding="utf-8")
    return free


def test_share_side_and_usual_volume(tmp_path):
    """150,000 USD announced against a usual 1 million is a share of 0.15; buys are followed long."""
    o = [line(order("AAA", LO + 50 * B + 1, "B", 15_000 * 2, 480)), line(order("AAA", LO + 60 * B + 1, "S", 15_000 * 3, 720)),
         line(order("AAA", LO + 70 * B + 1, "B", 9_000 * 2, 480)), line(order("AAA", LO + 5 * B + 1, "B", 90_000, 480))]
    d, _ = R.load(lake(tmp_path, o, {52: 11.0, 61: 10.0}))
    assert d["sig"][51, 0] == pytest.approx(-0.15) and d["sig"][61, 0] == pytest.approx(0.15)
    assert np.isnan(d["sig"][6, 0])                                  # without 42 candles there is no usual volume
    t = r4.simulate(d, R.THR)["trips"]
    assert [(x["side"], x["k"], x["blocks"]) for x in t] == [(1, 51, 1), (-1, 61, 2)]
    assert t[0]["price"] == pytest.approx(0.1) and t[0]["net"] == pytest.approx(0.1 - 14.5e-4 * 2.1 - 10e-4)
    a = R.around(d, t)
    assert a["24 hours before the entry"]["n"] == 2
    assert a["24 hours after the exit"]["mean"] == pytest.approx(0.0)
    assert a["24 hours before the entry"]["mean"] == pytest.approx((0 + -(10 / 11 - 1)) / 2)


def test_run_registers_first_and_reports(tmp_path, monkeypatch):
    start = [LO + k * B + 1 for k in range(45, K - 4, 12)]
    free = lake(tmp_path, [line(order("AAA", s, "B", 40_000, 480)) for s in start])
    t0, step = r4.LO_US // 1000 - 90 * 86_400_000, 7 * 86_400_000
    raw = {"value": [[t0 + i * step, 1e6] for i in range(130)], "pnl": [[t0 + i * step, 0.0] for i in range(130)],
           "btc": [[t0 + i * step, 1.0] for i in range(130)]}
    real, seen = R.load, []
    monkeypatch.setattr(R, "load", lambda f: seen.append(metrics.trial_pool(None)["n_trials"]) or real(f))
    before = metrics.trial_pool(None)["n_trials"]
    o = R.run(True, free, raw)
    assert seen == [before + 1]
    assert o["summary"]["trip"]["n"] == len(start) > 100
    assert o["summary"]["trip"]["mean"] == pytest.approx(-0.0039) and o["reading"]["verdict"] == "not worth it"
    md = R.markdown(json.loads(json.dumps(o, default=str)))
    assert "follow: not worth it" in md and "share at least 5 %" in md and chr(8212) not in md
    assert any(r[0] == R.NAME and r[2] == 1 for r in trial_audit.DECLARED)


def history(ts, coin="AAA", status="activated", time=None):
    return {"time": time or ts // 1000, "status": {"status": status},
            "state": {"coin": coin, "timestamp": ts, "side": "B", "sz": "1", "minutes": 60}}


def test_fetch_cuts_and_goes_on(tmp_path):
    cut = hl_twaps.CUT_MS
    board = {"leaderboardRows": [{"ethAddress": f"0x{i}", "windowPerformances": [["allTime", {"vlm": str(i), "pnl": "9"}]]}
                                 for i in range(5)]}
    asked = []

    def get(body):
        asked.append(body["user"])
        return [history(cut - 9000), history(cut - 9000, status="finished", time=cut // 1000), history(cut),
                history(cut - 9000, "@107"), history(cut - 9000, "PURR/USDC")]

    assert cut == R.CUT_MS and hl_twaps.run(tmp_path, 3, get, board, 0) == 3
    assert asked == ["0x4", "0x3", "0x2"]
    f = tmp_path / "twaps.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines()]
    assert [r[0] for r in rows] == [0, 1, 2] and all(len(r[3]) == 1 and r[1] == 5 for r in rows)
    f.write_text(f.read_text()[:-9])                                 # a cut run: the last line is asked for again
    hl_twaps.run(tmp_path, 3, get, None, 0)
    assert asked[3:] == ["0x2"] and [json.loads(x)[0] for x in f.read_text().splitlines()] == [0, 1, 2]
