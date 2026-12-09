"""F1 (results/stinkbid_f1_prereg.md) on fake minutes: the recorder keeps closed minutes only and goes on from the
newest stored one, first value wins; the paper book replays S1's rule from the start, an unfinished exit is open and
marked, the twin is compared by coin, level and hour; the jobs, feed and dataset in the table. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_stinkbid_f1.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from lab.collect import hl_candles as rec, pit
from lab.experiments import stinkbid_s1 as s1
from lab.paper import stinkbid as book

M = s1.MIN_US
T0 = book.START_US
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


def test_recorder(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    asked = []

    def f(url, body=None, text=False):
        asked.append(body["req"]["startTime"])
        t = body["req"]["endTime"] // 60_000 * 60_000 - 4 * 60_000      # the last five minutes, the newest open
        return [{"t": t + i * 60_000, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3"} for i in range(5)]

    now = T0 + 3 * M + 30_000_000                       # the minute at T0 + 3 min is still open
    res = rec.run(fetch=f, now=now)
    assert not res["errors"]
    df = pit.read("hl_candles", "m1")
    assert df.height == 4 * len(rec.COINS) and df.filter(df["coin"] == "BTC")["ts_us"].max() + M <= now
    rec.run(fetch=f, now=now + 2 * M)
    assert asked[-1] * 1000 > T0                         # goes on after the newest stored minute


def minutes(prices, lows=None, t0=T0 - s1.HOUR_US):
    n = len(prices)
    c = np.array(prices, float)
    return {"t": t0 + np.arange(n, dtype=np.int64) * M, "h": c * 1.0001,
            "l": np.array(lows, float) if lows is not None else c * 0.9999, "c": c}


def test_fill_tp_open_and_twin(tmp_path):
    n = 60 + 600
    p = [100.0] * n
    lows = [x * 0.9999 for x in p]
    lows[70] = 95.5                                       # 4 % level: bid 96, 0.2 % through at 95.81
    hl = {"BTC": minutes(p, lows)}
    p2 = [100.0] * n
    lows2 = [x * 0.9999 for x in p2]
    lows2[200] = 95.5                                     # the twin fills later, in another hour
    twin = {"BTC": minutes(p2, lows2)}
    r = book.run(tmp_path, now=T0 + 600 * M, hl=hl, twin=twin)
    row, f = r["row"], [x for x in r["fills"] if x["venue"] == "hyperliquid"]
    assert len(f) == 1 and f[0]["how"] == "tp" and not f[0]["open"]
    assert f[0]["net"] == pytest.approx(0.03 - s1.COST)
    assert row["equity_usd"] == pytest.approx(90 + 10 * (0.03 - s1.COST))
    assert row["both"] == 0 and row["hl_only"] == 1 and row["twin_only"] == 1
    assert (tmp_path / "paper" / "stinkbid" / "journal.csv").exists()


def test_unfinished_exit_is_open():
    n = 60 + 120
    p = [100.0] * 70 + [95.0] * (n - 70)
    lows = [x * 0.9999 for x in p]
    lows[70] = 95.5
    hl = {"ETH": minutes(p, lows)}
    fills, b = book.replay(hl, T0 + 120 * M)
    assert len(fills) == 1 and fills[0]["open"]
    assert b["equity"] == pytest.approx(90 + 10 * (95.0 / 96.0 - 1))


def test_jobs_feed_dataset_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    for s in ("name: free-hl-candles", "python -m lab.collect.hl_candles", "name: paper-stinkbid",
              "python -m lab.paper.stinkbid", "status: free/hl_candles/health.json", "path: free/hl_candles"):
        assert s in t
