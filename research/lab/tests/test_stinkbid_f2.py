"""F2 (results/stinkbid_f2_prereg.md) on fake minutes: the book waits until every one of the 17 coins has 99 % of a
day's minutes, then keeps that start; it replays S1's rule from the start with 510 USD, an unfinished exit is open and
marked; the cascade share; the band reproduces stored fills and stops when they differ; the forward report, the
ladder and the jobs table know the book. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_stinkbid_f2.py
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.collect import pit
from lab.experiments import stinkbid_f2_band as fb
from lab.experiments import stinkbid_s1 as s1
from lab.paper import stinkbid_f2 as book

M = s1.MIN_US
DAY = book.DAY_US
D0 = 1_796_515_200_000_000                     # 2026-12-06 00:00 UTC
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def minutes(n, t0, price=100.0, lows=None, skip=(), drop_at=None):
    """Flat at price; from drop_at on at 97 (under the take profit of a 4 % fill at 96)."""
    t = t0 + np.arange(n, dtype=np.int64) * M
    c = np.full(n, price)
    if drop_at is not None:
        c[drop_at:] = 97.0
    lo = c * 0.9999
    for i, v in (lows or {}).items():
        lo[i] = v
    keep = np.array([i not in skip for i in range(n)])
    return {"t": t[keep], "h": (c * 1.0001)[keep], "l": lo[keep], "c": c[keep]}


def lake(days=3, thin=None, t0=D0):
    """Every coin flat at 100 for `days` days from t0; `thin` (coin, day) drops 2 % of that day's minutes."""
    out = {}
    for c in book.COINS:
        skip = set()
        if thin and thin[0] == c:
            a = thin[1] * 1440
            skip = set(range(a, a + 30))
        out[c] = minutes(days * 1440, t0, skip=skip)
    return out


def test_waits_until_every_coin_is_full(tmp_path):
    ms = lake(2, thin=("SUI", 0))
    r = book.run(tmp_path, now=D0 + 2 * DAY + 5 * M, hl=ms)
    assert r["start_us"] == D0 + DAY                      # day 0 had SUI at 97.9 %, day 1 is the first full one
    ms = {c: m for c, m in lake(2).items() if c != "XRP"}
    r = book.run(tmp_path / "b", now=D0 + 2 * DAY + 5 * M, hl=ms)
    assert r["start_us"] is None and r["row"]["status"] == "waiting" and r["row"]["low_coin"] == "XRP"
    assert r["row"]["equity_usd"] == book.CASH == 510.0


def test_start_is_kept_and_fills_replay(tmp_path):
    ms = lake(3)
    book.run(tmp_path, now=D0 + DAY + 5 * M, hl=ms)       # finds day 0 as the start
    st = json.loads((tmp_path / "paper" / "stinkbid_f2" / "start.json").read_text(encoding="utf-8"))
    assert st["start_us"] == D0
    ms["ADA"] = minutes(3 * 1440, D0, lows={1440 + 70: 95.5}, drop_at=1440 + 71)   # 4 % filled on day 1, out at 6 h
    r = book.run(tmp_path, now=D0 + DAY + 600 * M, hl=ms)
    assert r["start_us"] == D0                            # kept, never searched again
    f = r["fills"]
    assert len(f) == 1 and f[0]["coin"] == "ADA" and f[0]["level"] == 0.04 and f[0]["how"] == "time"
    row = r["row"]
    assert row["closed"] == 1 and row["net_bps"] == pytest.approx((97 / 96 - 1 - s1.COST) * 1e4, abs=0.1)
    assert row["net_bps_20"] == pytest.approx(row["net_bps"] - 11, abs=0.1)
    j = (tmp_path / "paper" / "stinkbid_f2" / "journal.csv").read_text(encoding="utf-8").splitlines()
    assert len(j) == 2 and j[0].startswith("day,status,start_day")
    latest = json.loads((tmp_path / "paper" / "stinkbid_f2" / "latest.json").read_text(encoding="utf-8"))
    assert latest["judged"] == "2027-12-06" and latest["by"]["coin"]["ADA"]["fills"] == 1


def test_open_fill_is_marked(tmp_path):
    ms = lake(2)
    ms["DOGE"] = minutes(1440 + 200, D0, lows={1440 + 70: 95.5}, drop_at=1440 + 71)   # the data ends 2 h after
    r = book.run(tmp_path, now=D0 + DAY + 200 * M, hl=ms, write=False)
    assert r["row"]["open"] == 1 and r["row"]["closed"] == 0
    assert r["row"]["equity_usd"] == pytest.approx(510 + 10 * (97 / 96 - 1), abs=1e-3)


def test_cascade_share():
    h = s1.HOUR_US
    f = [{"coin": "ADA", "fill_t": h}, {"coin": "XRP", "fill_t": h + 5 * M}, {"coin": "ADA", "fill_t": 5 * h}]
    assert book.cascade_share(f) == pytest.approx(2 / 3)


def test_reads_only_its_coins_lazily(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    rows = [{"coin": c, "ts_us": D0 + i * M, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}
            for c in ("BTC", "ADA") for i in range(3)]
    p = pit.path("hl_candles", "m1")
    p.parent.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows).write_parquet(p)
    ms = book.hl_minutes(None, D0 + 2 * M)
    assert list(ms) == ["ADA"] and len(ms["ADA"]["t"]) == 2


def test_band_reproduces_and_stops(monkeypatch):
    monkeypatch.setattr(fb, "LO", D0)
    monkeypatch.setattr(fb, "HI", D0 + 40 * DAY)
    monkeypatch.setattr(fb, "HORIZONS", (30,))

    def load(c):
        lows = {1440 * k + 70: 95.5 for k in range(1, 40, 3)} if c == "AAVE" else None
        return minutes(41 * 1440, D0 - s1.HOUR_US, lows=lows)
    ref = fb.study(load, None)
    assert ref["judged"]["fills"] == 13
    fills = []
    for c in fb.x17.COINS:
        fills += fb.coin_part(load(c), c, np.array([D0], dtype=np.int64))[0]
    ok = fb.study(load, fills)
    assert ok["check"]["x17_fills"] is True
    b = ok["bands"]["stinkbid_f2"]["horizons"]["30"]
    assert b["fills"]["median"] > 0 and b["equity_usd"]["median"] > 510
    bad = fb.study(load, fills[1:])
    assert "stopped" in bad


def test_report_ladder_weekly_and_table_know_the_book():
    from lab.ops import ladder, weekly
    from lab.paper import forward_report as fr
    assert fr.USD_BOOKS["stinkbid_f2"] == "equity_usd" and fr.STORED_BANDS["stinkbid_f2"] == "stinkbid_f2_band.json"
    assert ladder.PREREG["stinkbid_f2"][0] == "stinkbid_f2_prereg.md"
    assert ladder.TESTED_HISTORY["stinkbid_f2"] == "stinkbid_x17.md" and "stinkbid_f2" in weekly.YOUNG_FIRST
    t = TABLE.read_text(encoding="utf-8")
    assert "name: paper-stinkbid-f2" in t and "command: python -m lab.paper.stinkbid_f2" in t


def test_report_line(tmp_path):
    from lab.paper import forward_report as fr
    d = tmp_path / "paper" / "stinkbid_f2"
    d.mkdir(parents=True)
    (d / "latest.json").write_text("{}", encoding="utf-8")
    rows, start, line = fr.usd_record("stinkbid_f2", [{"day": "2026-12-10", "status": "running", "start_day":
                                                       "2026-12-08", "equity_usd": "512.5", "closed": "3", "open": "1",
                                                       "net_bps": "80.0", "net_bps_20": "69.0", "low_coin": "ADA",
                                                       "low_coverage": "1.0"}], tmp_path)
    assert start == 510.0 and rows[-1]["equity"] == "512.5"
    assert "from 2026-12-08" in line["text"] and "3 closed" in line["text"]
