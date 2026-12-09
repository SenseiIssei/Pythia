"""C3 and C4 collectors (results/hip3_leaders_prereg.md) on fake answers: the main dex left out, one row per market
and hour, the first value wins; the leaders' selection (account floor, vaults and market makers out, top by month
P&L), the signed positions, the signal; both jobs and feeds in the table. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_hip3_leaders.py
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lab.collect import hip3, hl_leaders as hl, pit

NOW = 1_796_086_800_000_000 + 25 * 60 * 1_000_000      # 2026-12-01 01:25 UTC in us
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


@pytest.fixture
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    return tmp_path


def hip3_fetch(url, body=None, text=False):
    t = body["type"]
    if t == "perpDexs":
        return [None, {"name": "xyz"}, {"name": "flx"}]
    uni = [{"name": f"{body['dex']}:GOLD", "growthMode": "enabled", "deployerFeeScale": "1.0", "maxLeverage": 20}]
    if t == "meta":
        return {"universe": uni}
    return [{"universe": uni}, [{"funding": "0.0000125", "premium": "0.0001", "oraclePx": "4000", "markPx": "4001",
                                 "midPx": "4000.5", "impactPxs": ["4000", "4001"], "openInterest": "10",
                                 "dayNtlVlm": "1000"}]]


def test_hip3_rows_per_dex_and_hour(lake):
    res = hip3.run(fetch=hip3_fetch, now=NOW)
    df = pit.read("hip3", "ctx")
    assert not res["errors"] and sorted(df["coin"].to_list()) == ["flx:GOLD", "xyz:GOLD"]
    assert set(df["ts_us"].to_list()) == {NOW - NOW % pit.HOUR_US}
    r = df.filter(df["coin"] == "xyz:GOLD").row(0, named=True)
    assert r["funding"] == 0.0000125 and r["impact_ask"] == 4001 and r["growth_mode"] == "enabled"
    hip3.run(fetch=hip3_fetch, now=NOW + 60_000_000)       # same hour: nothing new
    assert pit.read("hip3", "ctx").height == 2


def test_hip3_one_dex_failing_keeps_the_rest(lake):
    def f(url, body=None, text=False):
        if body.get("dex") == "flx":
            raise RuntimeError("down")
        return hip3_fetch(url, body)
    res = hip3.run(fetch=f, now=NOW)
    assert "dex:flx" in res["errors"] and pit.read("hip3", "ctx").height == 1


def lrow(addr, acc, pnl_m, vlm_m):
    return {"ethAddress": addr, "accountValue": str(acc),
            "windowPerformances": [["month", {"pnl": str(pnl_m), "roi": "0.1", "vlm": str(vlm_m)}]]}


def test_selection_rules():
    board = [hl.flat(r) for r in [lrow("0xA", 2e5, 50, 1e6), lrow("0xB", 5e4, 99, 0),        # B too small
                                    lrow("0xV", 1e6, 98, 0), lrow("0xM", 2e5, 97, 1e9),       # vault, maker
                                    lrow("0xC", 3e5, 60, 0)]]
    sel = hl.select(board, {"0xv"})
    assert [r["address"] for r in sel] == ["0xc", "0xa"]


def test_positions_and_signal():
    cs = {"marginSummary": {"accountValue": "1000"},
          "assetPositions": [{"position": {"coin": "BTC", "szi": "-0.01", "positionValue": "900"}},
                             {"position": {"coin": "DOGE", "szi": "5", "positionValue": "5"}}]}
    acc, pos = hl.positions(cs)
    assert acc == 1000 and pos == {"BTC": -900.0}
    sig = {s["coin"]: s for s in hl.signal([("a", acc, pos), ("b", 1000.0, {"BTC": 300.0, "ETH": 100.0})],
                                           {"BTC": 90000.0})}
    assert sig["BTC"]["signal"] == pytest.approx(-0.3) and sig["ETH"]["signal"] == pytest.approx(0.05)
    assert sig["SOL"]["signal"] == 0 and sig["BTC"]["mid"] == 90000.0 and sig["BTC"]["accounts"] == 2


def test_leaders_run(lake):
    def f(url, body=None, text=False):
        if url == hl.BOARD_URL:
            return {"leaderboardRows": [lrow("0xA", 2e5, 50, 0), lrow("0xC", 3e5, 60, 0)]}
        if url == hl.VAULTS_URL:
            return [{"summary": {"vaultAddress": "0xV"}}]
        if body["type"] == "allMids":
            return {"BTC": "90000", "ETH": "3000", "SOL": "150", "DOGE": "0.1"}
        return {"marginSummary": {"accountValue": "100000"},
                "assetPositions": [{"position": {"coin": "ETH", "szi": "1", "positionValue": "3000"}}]}
    res = hl.run(fetch=f, now=NOW)
    assert not res["errors"]
    assert pit.read("hl_leaders", "board").height == 2 and pit.read("hl_leaders", "positions").height == 6
    s = {r["coin"]: r for r in pit.read("hl_leaders", "signal").iter_rows(named=True)}
    assert s["ETH"]["signal"] == pytest.approx(0.03) and s["ETH"]["mid"] == 3000 and s["BTC"]["accounts"] == 2


def test_jobs_and_feeds_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    for s in ("name: free-hip3", "python -m lab.collect.hip3", "name: free-hl-leaders",
              "python -m lab.collect.hl_leaders", "status: free/hip3/health.json",
              "status: free/hl_leaders/health.json"):
        assert s in t
