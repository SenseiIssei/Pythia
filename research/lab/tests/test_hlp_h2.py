"""H2 (results/hlp_h2_prereg.md) on fake answers: the recorder's snap and points, first value wins; the paper book's
index (flows do not count), each withdrawal rule, the lock-up, out means out, a gap of 6 hours is blind and not
judged; the jobs, feed and dataset in the table. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_hlp_h2.py
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lab.collect import hlp as rec, pit
from lab.paper import hlp

H = hlp.HOUR_US
T0 = 1_796_169_600_000_000          # 2026-12-02 00:00 UTC in us
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


def doc(pnls, values, t0_ms=1_796_120_000_000, closed=False):
    pts = [[t0_ms + i * 600_000, str(v)] for i, v in enumerate(values)]
    pn = [[t0_ms + i * 600_000, str(p)] for i, p in enumerate(pnls)]
    w = {"accountValueHistory": pts, "pnlHistory": pn}
    return {"portfolio": [["day", w], ["allTime", w]], "apr": 0.11, "maxDistributable": "1", "isClosed": closed,
            "allowDeposits": True}


def test_recorder(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    d = doc([0, 10, 30], [1000, 5000, 5010])
    res = rec.run(fetch=lambda url, body=None, text=False: d, now=T0 + 5 * 60_000_000)
    assert not res["errors"]
    s = pit.read("hlp", "snap").row(0, named=True)
    assert s["ts_us"] == T0 and s["value"] == 5010 and s["pnl_all"] == 30 and s["apr"] == 0.11
    p = pit.read("hlp", "points").sort("ts_us")["ret"].to_list()
    assert p == pytest.approx([0.01, 20 / 5000])                 # a 4,000 deposit is no return
    rec.run(fetch=lambda url, body=None, text=False: doc([0, 99, 99], [1, 1, 1]), now=T0 + 6 * 60_000_000)
    assert pit.read("hlp", "snap").height == 1 and pit.read("hlp", "snap")["pnl_all"][0] == 30


def snaps(rets, value=1000.0, gaps=(), closed_at=None):
    """Hourly snaps from T0 with the given hourly returns; hours in gaps are left out."""
    out, pnl = [], 0.0
    for i in range(len(rets) + 1):
        if i:
            pnl += rets[i - 1] * value
        if i not in gaps:
            out.append({"ts_us": T0 + i * H, "value": value, "pnl_all": pnl, "apr": 0.1,
                        "closed": closed_at is not None and i >= closed_at, "allow_deposits": True})
    return out


def test_steady_book_stays_in(tmp_path):
    s = snaps([0.0001] * 72)
    r = hlp.run(tmp_path, now=T0, snaps=s[:1], fx=1.1)
    assert r["state"]["start_usd"] == 55.0 and r["row"]["equity_usd"] == 55.0
    r = hlp.run(tmp_path, now=T0 + 72 * H, snaps=s)
    assert r["row"]["status"] == "in" and r["row"]["equity_usd"] == pytest.approx(55 * 1.0001 ** 72, rel=1e-6)
    assert (tmp_path / "paper" / "hlp" / "journal.csv").read_text().count("\n") == 3


def test_24h_fall_exits_after_the_lockup():
    s = snaps([0.0] * 10 + [-0.02, -0.015] + [0.001] * 120)
    st, row = hlp.step(None, s[:1], T0, 1.0)
    st, row = hlp.step(st, s, T0 + 50 * H, 1.0)
    assert st["status"] == "exiting" and st["rule_us"] == T0 + 12 * H and st["exit_us"] == T0 + 96 * H
    assert "24 hours" in st["why"]
    st, row = hlp.step(st, s, T0 + 132 * H, 1.0)
    assert st["status"] == "out" and st["exit_index"] == pytest.approx(0.98 * 0.985 * 1.001 ** 84)
    assert row["index"] == pytest.approx(st["exit_index"])      # frozen, the later gains do not count


def test_peak_rule():
    s = snaps([0.01] * 10 + [-0.001] * 130)        # slow fall: no 24 h of -3 %, but 10 % off the peak
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, _ = hlp.step(st, s, T0 + 140 * H, 1.0)
    assert st["status"] == "out" and "peak" in st["why"]


def test_closed_vault():
    s = snaps([0.0] * 120, closed_at=100)
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, _ = hlp.step(st, s, T0 + 120 * H, 1.0)
    assert st["status"] == "out" and "closed" in st["why"]


def test_gap_is_blind_and_not_judged():
    s = snaps([0.0] * 30 + [-0.01] * 8 + [0.0] * 20, gaps=range(31, 38))  # the fall happens inside a 7-hour gap
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, row = hlp.step(st, s, T0 + 48 * H, 1.0)
    assert st["status"] == "in" and row["blind"] and row["max_gap_h"] == 7


def test_jobs_feed_dataset_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    for s in ("name: free-hlp", "python -m lab.collect.hlp", "name: paper-hlp", "python -m lab.paper.hlp",
              "status: free/hlp/health.json", "path: free/hlp"):
        assert s in t
