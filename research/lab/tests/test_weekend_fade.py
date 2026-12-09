"""R3F's paper book (lab.paper.weekend_fade) on a fake exchange: the signal and its filters, the order book walk, the
stop with its slip, funding, late and failed runs, missed weekends, the early ends, the judgement, and that the
report, the ladder and the (switched off) job know the book. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_weekend_fade.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pytest

from lab.experiments import hip3_commodity_r3 as r3
from lab.paper import weekend_fade as B

SAT = date(2026, 12, 12)
MON, TUE = B.ms_of(SAT + timedelta(days=2)), B.ms_of(SAT + timedelta(days=3))
SEC = 1000


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(B.time, "sleep", lambda s: None)


class Exchange:
    """Friday's close 100, Sunday's 100 (1 + w); the Monday flat there unless `dip` (minute, price); book +-1 bp."""

    def __init__(self, w, volume=50_000.0, rate=1e-5):
        self.w, self.volume, self.rate = w, volume, rate
        self.now, self.dip, self.after, self.fail = MON, {}, {}, set()
        self.calls = 0

    def price(self, m):
        return self.after.get(m, 100 * (1 + self.w[m])) if self.now >= TUE else 100 * (1 + self.w[m])

    def __call__(self, body, tries=3):
        self.calls += 1
        q = body.get("req") or body
        m = q["coin"].split(":")[1]
        if (body["type"], m) in self.fail or ("all", "all") in self.fail:
            raise OSError("down")
        if body["type"] == "l2Book":
            p = self.price(m)
            return {"time": self.now + 3 * SEC, "levels": [[{"px": str(p * 0.9999), "sz": "100"}],
                                                           [{"px": str(p * 1.0001), "sz": "100"}]]}
        if body["type"] == "fundingHistory":
            h = range(q["startTime"] // B.HOUR_MS, q["endTime"] // B.HOUR_MS + 1)
            return [{"time": k * B.HOUR_MS + 20, "fundingRate": str(self.rate)} for k in h
                    if q["startTime"] <= k * B.HOUR_MS + 20 <= q["endTime"]]
        lo, hi = q["startTime"], q["endTime"]
        if q["interval"] == "1d":
            px = {0: 100.0, 1: 100.0, 2: 100 * (1 + self.w.get(m, 0))}
            fri = B.ms_of(B.day_of(lo))
            return [{"t": fri + k * B.DAY_MS, "c": str(px[k]), "v": str(self.volume)} for k in px if m in self.w]
        step = B.MIN_MS if q["interval"] == "1m" else B.HOUR_MS
        out = []
        for t in range(lo, hi, step):
            p = self.dip.get(m, {}).get((t - B.ms_of(B.day_of(lo))) // B.MIN_MS, 100 * (1 + self.w[m]))
            out.append({"t": t, "l": str(p), "h": str(p), "c": str(p)})
        return out


@pytest.fixture
def ex(monkeypatch):
    x = Exchange({"GOLD": 0.02, "CL": -0.05, "SILVER": 0.005})
    monkeypatch.setattr(B, "ask", x)
    return x


def both(ex, root):
    B.run(root, MON + 2 * SEC)
    ex.now = TUE
    return B.run(root, TUE + 2 * SEC)


def test_same_markets_and_rule_as_r3():
    assert set(B.MARKETS) == set(r3.UNIVERSE) and B.K == r3.q1.K and B.MIN_NOTIONAL == r3.q1.MIN_NOTIONAL
    assert B.FEE == r3.q1.FEE / 1e4 and B.R3_COST == pytest.approx(2 * (r3.q1.FEE + r3.q1.HS) / 1e4)
    assert all(d.weekday() in (0, 4) for d in B.CLOSED)
    assert not B.counted(date(2026, 12, 26)) and not B.counted(date(2027, 3, 27)) and B.counted(SAT)


def test_walk():
    side = [{"px": "100", "sz": "0.05"}, {"px": "101", "sz": "1"}]
    assert B.walk(side, 5) == pytest.approx(100) and B.walk(side, 10) == pytest.approx(10 / (0.05 + 5 / 101))
    assert B.walk(side, 500) is None


def test_entry_exit_net(ex, tmp_path):
    ex.after = {"GOLD": 101.0, "CL": 97.0}
    st = both(ex, tmp_path)
    p = {x["m"]: x for x in st["weekends"][0]["positions"]}
    assert set(p) == {"GOLD", "CL"} and p["GOLD"]["side"] == -1 and p["CL"]["side"] == 1       # SILVER under 1 %
    g = p["GOLD"]
    assert g["entry"] == pytest.approx(102 * 0.9999) and g["exit"] == pytest.approx(101 * 1.0001)
    assert g["fund"] == pytest.approx(24e-5) and p["CL"]["fund"] == pytest.approx(-24e-5) and g["fund_missing"] == 0
    assert g["net"] == pytest.approx(-(g["exit"] / g["entry"] - 1) + 24e-5 - 18e-4)
    assert g["net"] == g["net_no_stop"] and g["in_half_bps"] == pytest.approx(1.0) and not g["late"]
    assert p["CL"]["net_today_fees"] - p["CL"]["net"] == pytest.approx(2 * 8.1e-4)
    j = B.journal(st)[-1]
    assert j["equity_usd"] == pytest.approx(100 + 10 * sum(x["net"] for x in p.values()), abs=1e-3)
    assert (tmp_path / "paper" / B.NAME / "journal.csv").read_text().count("\n") == 2
    n = ex.calls
    assert B.run(tmp_path, TUE + 60 * SEC)["weekends"] == st["weekends"] and ex.calls == n      # nothing due, no call


def test_stop_and_slip(ex, tmp_path):
    ex.dip = {"CL": {600: 80.0}}                                 # through the stop at 85.5: booked at the close, 80
    ex.after = {"CL": 95.0, "GOLD": 102.0}
    p = {x["m"]: x for x in both(ex, tmp_path)["weekends"][0]["positions"]}["CL"]
    assert p["stopped"] and p["exit"] == pytest.approx(80 * (1 - 14e-4)) and p["exit_ms"] == MON + 601 * B.MIN_MS
    assert p["fund"] == pytest.approx(-10e-5) and p["net"] < -0.15 < p["net_no_stop"]
    bar = [{"t": 0, "l": "89", "h": "111", "c": "95"}]
    assert B.stop_out(1, 100.0, bar, 60)[0] == pytest.approx(90 * (1 - 14e-4))
    assert B.stop_out(-1, 100.0, bar, 60)[0] == pytest.approx(110 * (1 + 14e-4))
    assert B.stop_out(1, 100.0, [{"t": 0, "l": "90.1", "h": "1", "c": "95"}], 60) is None


def test_filters_and_no_signal(ex, tmp_path):
    ex.volume = 9_000.0                                          # under 1M USD on the Friday
    st = B.run(tmp_path, MON + SEC)
    assert st["open"] is None and st["weekends"] == [{"sat": str(SAT), "positions": []}]
    assert B.journal(st)[0]["status"] == "no signal" and B.nets(st) == []


def test_late_monday_is_missed_and_tuesday_never_starts(ex, tmp_path):
    assert B.run(tmp_path, TUE + SEC)["first"] is None and not (tmp_path / "paper").exists()
    st = B.run(tmp_path, MON + 11 * B.MIN_MS)
    assert st["weekends"] == [{"sat": str(SAT), "missed": True, "positions": []}] and ex.calls == 0
    later = B.ms_of(date(2027, 1, 11)) + 11 * B.MIN_MS           # 12-26 and 01-02 do not count
    assert [w["sat"] for w in B.run(tmp_path, later)["weekends"]] == ["2026-12-12", "2026-12-19", "2027-01-09"]


def test_nothing_answers_then_missed(ex, tmp_path):
    ex.fail = {("all", "all")}
    with pytest.raises(RuntimeError):
        B.run(tmp_path, MON + SEC)
    ex.fail = set()
    assert B.run(tmp_path, MON + 5 * B.MIN_MS)["open"]           # a second try in time still counts


def test_failed_settlement_waits_then_is_lost(ex, tmp_path):
    B.run(tmp_path, MON + SEC)
    ex.now, ex.fail = TUE, {("candleSnapshot", "CL")}
    with pytest.raises(RuntimeError):
        B.run(tmp_path, TUE + SEC)
    st = json.loads((tmp_path / "paper" / B.NAME / "state.json").read_text())
    assert "exit" in st["open"]["positions"][0] and "out_book" in st["open"]["positions"][1]
    ex.fail = {("candleSnapshot", "CL"), ("candleSnapshot", "GOLD")}
    st = B.run(tmp_path, TUE + 6 * B.DAY_MS - B.DAY_MS + SEC)    # Sunday: the data still fail
    p = {x["m"]: x for x in st["weekends"][0]["positions"]}
    assert p["CL"]["net"] == pytest.approx(-0.10 - 14e-4 - 18e-4) and p["GOLD"]["net"] > -0.01


def test_late_exit_is_marked(ex, tmp_path):
    B.run(tmp_path, MON + SEC)
    ex.now = TUE
    g = B.run(tmp_path, TUE + B.HOUR_MS)["weekends"][0]["positions"][0]
    assert g["late"] and g["exit"] == pytest.approx(102 * (1 + 14e-4)) and g["out_half_bps"] is None


def record(x, first=SAT, missed=0):
    ws = [{"sat": str(first + timedelta(days=7 * i)), "positions": [{"m": "CL", "net": v, "net_no_stop": v, "net_r3": v,
                                                                     "net_today_fees": v, "stopped": False}]}
          for i, v in enumerate(x)]
    return {"first": str(first), "open": None, "ended": None,
            "weekends": ws + [{"sat": "2029-01-06", "missed": True, "positions": []}] * missed}


def test_ends_and_judgement():
    day = date(2027, 6, 1)
    assert B.ended(record([0.05, -0.08, -0.06]), day) is None
    assert "1,500 bps" in B.ended(record([0.05, -0.08, -0.07]), day)
    assert "20 %" in B.ended(record([0.3, -0.21]), day) or "1,500" in B.ended(record([0.3, -0.21]), day)
    assert "does not hold" in B.ended({**record([0.0]), "weekends": [{"sat": str(SAT), "positions": [
        {"m": "CL", "net": -0.21}, {"m": "GOLD", "net": 0.2}]}]}, day)
    assert "26 weekends" in B.ended(record([0.01, -0.011] * 13), day)
    assert B.ended(record([0.01, -0.011] * 12), day) is None
    good = [0.02, 0.0] * 26
    assert B.ended(record(good), day).startswith("passed") and B.ended(record(good[:51]), day) is None
    assert "missed" in B.ended(record(good, missed=14), day)
    assert B.ended(record(good, missed=13), day).startswith("passed")
    lucky = [0.0005, 0.0004] * 25 + [0.5, 0.5]
    assert "both halves" not in B.ended(record(lucky), day) and "t above 2" in B.ended(record(lucky), day)
    assert "78 weeks" in B.ended(record(good[:40]), SAT + timedelta(days=78 * 7 + 3))


def test_an_ended_book_takes_nothing(ex, tmp_path):
    d = tmp_path / "paper" / B.NAME
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps({**record([0.01]), "ended": "not passed: x"}))
    B.run(tmp_path, MON + 7 * B.DAY_MS + SEC)
    assert ex.calls == 0
    (d / "state.json").write_text("{broken")
    with pytest.raises(ValueError):                              # never started over
        B.run(tmp_path, MON + SEC)


def test_report_ladder_and_job_know_the_book(tmp_path, ex):
    from lab.ops import jobs, ladder, weekly
    from lab.paper import forward_report as fr
    both(ex, tmp_path)
    row = next(r for r in fr.paper_books(tmp_path) if r["name"] == B.NAME)
    assert row["usd"]["start_usd"] == 100 and "1 of 52 weekends" in row["sentence"] and row["gate7"]["trades"] == 2
    assert ladder.PREREG[B.NAME][0] == Path(B.PREREG).name and B.NAME in weekly.YOUNG_FIRST
    assert ladder.TESTED_HISTORY[B.NAME] == "hip3_commodity_r3.md"
    j = jobs.load_table(Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml").jobs["paper-weekend-fade"]
    assert not j["enabled"] and j["command"] == "python -m lab.paper.weekend_fade" and j["schedule"] == "0 0 * * 1,2"


def test_standard_library_only():
    src = Path(B.__file__).read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from) (numpy|polars|pandas)", src, re.M)
