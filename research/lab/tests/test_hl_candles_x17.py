"""hl_candles_x17 (results/hl_candles_x17_prereg.md) on fake minutes: the collector asks for every listed coin (the
17 of S1's extension as Hyperliquid spells them), at most 3 days back on a coin's first run; the health names coins and
coverage, red under 99 % of a closed day or above the budget, carried as the error of the part `coverage` into the
feeds row and the overview (lab.ops.jobs and lab.ops.overview unchanged), and a red coverage alone is no failed job;
the file is scanned, not read, for the newest minutes; F1's book reads BTC, ETH and SOL only, its journal byte
identical with the 17 coins in the file. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_hl_candles_x17.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from lab.collect import hl_candles as rec, pit
from lab.experiments import stinkbid_s1 as s1, stinkbid_x17 as x17
from lab.ops import jobs, overview
from lab.paper import stinkbid as book

M = 60_000_000
D = pit.DAY_US
NOW = 1_796_169_600_000_000 + 5 * D + 50 * M          # 2026-12-07 00:50 UTC
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


def api(skip=()):
    """Every minute the request spans (the newest one open), but none in `skip`."""
    asked = []

    def f(url, body=None, text=False):
        r = body["req"]
        asked.append((r["coin"], r["startTime"] * 1000))
        lo, hi = r["startTime"] * 1000, r["endTime"] * 1000
        return [{"t": t // 1000, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3"}
                for t in range(lo - lo % M, hi + 1, M) if t not in skip]
    f.asked = asked
    return f


def test_the_list_is_s1s_extension_as_hyperliquid_spells_it():
    assert rec.COINS[:3] == s1.COINS and len(rec.X17) == 17
    assert set(rec.X17) == {x17.HL_NAME.get(c, c) for c in x17.COINS}
    assert "kPEPE" in rec.X17 and "PEPE" not in rec.X17


def test_first_run_three_days_every_coin_then_on(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    f = api()
    res = rec.run(fetch=f, now=NOW)
    assert not res["errors"] and [c for c, _ in f.asked] == list(rec.COINS)
    assert all(lo == NOW - 3 * D for _, lo in f.asked)
    df = pit.read("hl_candles", "m1")
    assert set(df["coin"].unique()) == set(rec.COINS) and df["ts_us"].max() + M <= NOW
    h = res["tables"]["m1"]
    assert h["red"] == [] and set(h["coverage"]) == set(rec.COINS)
    assert all(v == 1.0 for v in h["coverage"].values())           # 12-05 and 12-06 whole, 12-04 not counted
    assert h["note"].startswith("20 coins, lowest closed day: all 100 %") and 0 < h["mb_day"] < rec.BUDGET_MB
    f2 = api()
    rec.run(fetch=f2, now=NOW + 60 * M)
    assert all(lo > NOW - 2 * M for _, lo in f2.asked)             # on from each coin's newest stored minute


def test_red_under_99_percent_and_names_the_coin(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    day = NOW - NOW % D - D                                          # 2026-12-06, closed
    skip = {day + i * M for i in range(15)}                          # 15 of 1,440 minutes: 98.96 %
    base = api()

    def f(url, body=None, text=False):
        out = base(url, body, text)
        return [c for c in out if c["t"] * 1000 not in skip] if body["req"]["coin"] == "ATOM" else out
    res = rec.run(fetch=f, now=NOW)
    h = res["tables"]["m1"]
    assert h["red"] == ["ATOM 99.0% of a day's minutes"] and h["coverage"]["ATOM"] < 0.99
    assert "ATOM 99.0%, the others 100 %" in h["note"]
    assert res["errors"] == {"coverage": "ATOM 99.0% of a day's minutes"}
    assert pit.exit_code({k: v for k, v in res["errors"].items() if k != "coverage"}, len(rec.COINS)) == 0


def test_a_coin_without_minutes_and_over_budget_are_red(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    base = api()

    def f(url, body=None, text=False):
        if body["req"]["coin"] == "XRP":
            raise RuntimeError("down")
        return base(url, body, text)
    res = rec.run(fetch=f, now=NOW)
    assert "XRP" in res["errors"] and "XRP no minutes" in res["tables"]["m1"]["red"]
    assert "XRP no minutes" in res["errors"]["coverage"]
    monkeypatch.setattr(rec, "BUDGET_MB", 0.0001)
    assert any("MB a day, budget" in r for r in rec.coverage(NOW)["red"])


def test_feeds_row_and_overview(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    rec.run(fetch=api(), now=NOW)
    t = jobs.load_table(TABLE)
    t.data = tmp_path
    feed = next(f for f in t.feeds if f["name"] == "hl-candles")
    now = datetime.fromtimestamp(NOW / 1e6, timezone.utc)
    name, ok, detail = jobs.feed_check(t, feed, now)
    assert ok and "m1 0 h old" in detail
    skip = {NOW - NOW % D - D + i * M for i in range(44)}            # 2026-12-06: 97.0 % of ATOM's minutes
    base = api()

    def f(url, body=None, text=False):
        out = base(url, body, text)
        return [c for c in out if c["t"] * 1000 not in skip] if body["req"]["coin"] == "ATOM" else out
    monkeypatch.setattr(pit, "FREE", tmp_path / "free2")
    rec.run(fetch=f, now=NOW)
    t.data = tmp_path
    feed = dict(feed, status="free2/hl_candles/health.json")
    name, ok, detail = jobs.feed_check(t, feed, now)
    assert not ok and "coverage failed: ATOM 96.9% of a day's minutes" in detail
    (tmp_path / "free").rename(tmp_path / "free0")
    (tmp_path / "free2").rename(tmp_path / "free")
    good, bad = overview.feeds(tmp_path, NOW // 1000)
    assert any("coverage: ATOM 96.9%" in f"{ln.lead} {ln.text}" for ln in bad)


def test_newest_is_one_scan_per_run(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    rec.run(fetch=api(), now=NOW)
    reads = []
    real = pit.read
    monkeypatch.setattr(pit, "read", lambda *a: reads.append(a) or real(*a))
    have = rec.newest()
    assert set(have) == set(rec.COINS) and max(have.values()) + M <= NOW and reads == []


def test_job_unchanged_at_50():
    t = TABLE.read_text(encoding="utf-8")
    job = t[t.index("  - name: free-hl-candles"):]
    job = job[:job.index("\n\n")]
    assert 'schedule: "50 * * * *"' in job and "command: python -m lab.collect.hl_candles" in job
    assert "timeout: 10m" in job and "memory: 1g" in job


def test_f1_book_byte_identical_with_the_17_coins_in_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    t0 = book.START_US - s1.HOUR_US
    n = 60 + 600
    t = t0 + np.arange(n, dtype=np.int64) * M
    rows = []
    for k, coin in enumerate(rec.COINS):
        c = np.full(n, 100.0 + k)
        lo = c * 0.9999
        lo[70 + 7 * k] = c[0] * 0.955                                # a fill on every coin
        rows.append(pl.DataFrame({"ts_us": t, "coin": coin, "open": c, "high": c * 1.0001, "low": lo, "close": c,
                                  "volume": 1.0}))
    full = pl.concat(rows)
    hi = book.START_US + 600 * M
    out = {}
    for name, df in (("before", full.filter(pl.col("coin").is_in(list(s1.COINS)))), ("after", full)):
        pit.append("hl_candles", "m1", pit.stamp(df, hi), ["coin", "ts_us"])
        root = tmp_path / name
        book.run(root, now=hi, twin={})
        out[name] = {f: (root / "paper" / "stinkbid" / f).read_bytes() for f in ("journal.csv", "fills.csv",
                                                                                     "latest.json")}
        assert len(book.hl_minutes(hi)) == 3
    assert out["before"] == out["after"]
    assert b"hyperliquid,BTC" in out["after"]["fills.csv"] and b"ATOM" not in out["after"]["fills.csv"]
