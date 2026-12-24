"""Short after Binance's delisting and monitoring notices (results/delisting_notice_short_prereg.md): the entry's day,
each reason to leave a notice out, that the table sees nothing after d, one observation an announcement day, the stop
under 30 days before any trial, bar or return, the pass rule, and a whole run that never reads the lockbox.

Run from research/lab:  python -m pytest tests/test_delisting_notice_short.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import delisting_notice_short as N
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=100), D + timedelta(days=90)
H = N.HOUR_US


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, symbol, first=A, last=Z, price=lambda d: 10.0, volume=lambda d: 5.0, rate=0.0):
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    close, t = [float(price(d)) for d in days], [pit.us_of(d) for d in days]
    for sub, df in (("klines_1d", pl.DataFrame({"open_time_us": t, "open": close, "high": close, "close": close,
                                                "volume": [float(volume(d)) for d in days]})),
                    ("funding", pl.DataFrame({"funding_time_us": [x + h * H for x in t for h in (8, 16, 24)],
                                              "funding_rate": [rate] * (3 * len(t))}))):
        p = root / "hist/binance_um" / sub / f"symbol={symbol}"
        p.mkdir(parents=True)
        df.write_parquet(p / "x.parquet")


def notices(root, rows, live=()):
    """rows: (coin, kind, day, hour); a perp row's coin is its symbol without USDT."""
    t = [pit.us_of(d) + int(h * H) for _, _, d, h in rows]
    (root / "book_depth").mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"symbol": [f"{r[0]}USDT" for r in rows], "base": [r[0] for r in rows], "kind": [r[1] for r in rows],
                  "announced_us": t, "known_us": t}).write_parquet(root / "book_depth/delistings.parquet")
    for v in ("hyperliquid", "kraken_futures"):
        p = root / "free/perps_all" / v
        p.mkdir(parents=True, exist_ok=True)
        spans = {c: {"base": c, "first_day": "2024-01-01", "last_day": None} for c in live} if v == "hyperliquid" else {}
        (p / "listings.json").write_text(json.dumps(spans))


def test_the_entry_is_the_first_close_an_hour_after_the_notice():
    at = lambda h: N.entry_day(pit.us_of(D) + int(h * H))  # noqa: E731
    assert at(0) == at(7) == at(23) == D, "a notice at 23:00 leaves exactly an hour"
    assert N.entry_day(pit.us_of(D) + 23 * H + 1) == at(23.5) == D + timedelta(days=1)


def test_who_is_an_event_and_why_not(tmp_path, monkeypatch):
    day = lambda n: D + timedelta(days=n)  # noqa: E731
    for c in ("GOOD", "TWICE", "SAID", "LATE", "OLD", "SETTLED", "SWAPPED", "RENAMED", "DODOX"):
        perp(tmp_path, f"{c}USDT")
    perp(tmp_path, "EDGEUSDT", first=day(-30))
    perp(tmp_path, "YOUNGUSDT", first=day(-29))
    perp(tmp_path, "UNBORNUSDT", first=day(1))
    perp(tmp_path, "DEADUSDT", volume=lambda d: 0.0 if d == D else 1.0)
    monkeypatch.setattr(N, "PERP_ENDS", {str(D): (str(day(5)), "SETTLED"), str(day(-1)): (str(day(5)), "GOOD")})
    monkeypatch.setattr(N, "SWAPS", {"SWAPPED": (str(day(-30)), "X became SWAPPED"), "RENAMED": (str(day(-31)), "Y became it")})
    one = ("GOOD", "SAID", "LATE", "OLD", "SETTLED", "SWAPPED", "RENAMED", "DODO", "EDGE", "YOUNG", "UNBORN", "DEAD", "NOPERP")
    notices(tmp_path, [(c, "spot", D, 7) for c in one]
            + [("TWICE", "monitoring", day(0), 7), ("TWICE", "spot", day(60), 7), ("TWICE", "spot", day(61), 7)]
            + [("SAID", "perp", D, 20), ("LATE", "perp", day(1), 0.5), ("OLD", "perp", day(-90), 5)], live=("GOOD",))
    rows = N.table(tmp_path)
    assert [(r["market"], r["day"]) for r in rows if r["status"] == "event"] == [
        (c, str(D)) for c in ("DODO", "EDGE", "GOOD", "LATE", "RENAMED", "TWICE")] + [("TWICE", str(day(61)))]
    assert {r["market"]: r["reason"] for r in rows if r["status"] == "out"} == {
        "NOPERP": "no perp", "TWICE": "a later notice", "SAID": "own perp's delisting announced",
        "OLD": "own perp's delisting announced", "SETTLED": "own perp's delisting announced", "YOUNG": "perp under 30 days old",
        "UNBORN": "perp under 30 days old", "DEAD": "perp dead or reused", "SWAPPED": "swap or rename"}
    by = {r["market"]: r for r in rows}
    assert by["GOOD"]["hyperliquid"] == "yes" and by["GOOD"]["kraken"] == "no" and by["DODO"]["perp"] == "DODOXUSDT"
    assert by["SETTLED"]["note"] == f"the notice settles it on {day(5)}" and by["RENAMED"]["note"].startswith("Y became it")


def test_a_left_out_first_notice_still_counts_as_the_first(tmp_path):
    perp(tmp_path, "XXUSDT", first=D - timedelta(days=10))
    notices(tmp_path, [("XX", "monitoring", D, 7), ("XX", "spot", D + timedelta(days=40), 7)])
    assert [r["reason"] for r in N.table(tmp_path)] == ["perp under 30 days old", "a later notice"]


def test_the_table_sees_nothing_after_the_entry_and_no_exit_in_the_lockbox(tmp_path):
    out = []
    for k, after in enumerate((1.0, 40.0)):
        root = tmp_path / str(k)
        perp(root, "GOODUSDT", price=lambda d, a=after: 10.0 * (a if d > D else 1.0),
             volume=lambda d, a=after: 41 - a if d > D else 1.0)
        notices(root, [("GOOD", "spot", D, 7)])
        out.append(N.table(root))
    assert out[0] == out[1] and out[0][0]["status"] == "event"
    last = date(2026, 6, 23)
    perp(tmp_path, "AAUSDT", first=date(2026, 1, 1), last=date(2026, 8, 1))
    perp(tmp_path, "BBUSDT", first=date(2026, 1, 1), last=date(2026, 8, 1))
    notices(tmp_path, [("AA", "spot", last, 7), ("BB", "spot", last, 23.5), ("BB", "monitoring", last + timedelta(days=9), 7)])
    assert [(r["market"], r["day"]) for r in N.table(tmp_path)] == [("AA", str(last))], "later notices are not even listed"


def coin(i, net, day=None, kind="spot", **k):
    return {"market": f"M{i:03d}", "day": str(day or date(2024, 1, 5) + timedelta(days=9 * i)), "net": net, "kind": kind,
            "reachable": i % 2 == 0, "peak": 0.1 * i, "why": "hold", "missed": 0.0, **dict.fromkeys(N.PARTS, 0.0), **k}


def test_one_observation_an_announcement_day():
    rows = [coin(0, 0.10), coin(1, 0.02, D), coin(2, 0.06, D, why="stopped trading"), coin(3, -0.02, D)]
    days = N.by_day(rows)
    assert [(r["market"], r["net"]) for r in days] == [("M000", 0.10), ("M001 M002 M003", pytest.approx(0.02))]
    assert days[1]["peak"] == pytest.approx(0.3) and days[1]["reachable"] and days[1]["why"] == "stopped"
    s = N.summary(rows)
    assert (s["events"], s["coins"], s["stopped"], s["mean"]) == (2, 4, 1, pytest.approx(0.06)), "not the coins' mean 0.04"
    assert s["reachable"]["mean"] == pytest.approx(0.08) and s["worst_coin"]["market"] == "M003"
    near = [coin(0, 0.1, D), coin(1, 0.1, D + timedelta(days=6)), coin(2, 0.1, D + timedelta(days=13))]
    assert N.summary(near)["overlap"] == 1, "a day exactly 7 later opens as the other closes"


def test_the_bootstrap_draws_days_not_months():
    x = [0.05, -0.03, 0.02, 0.08, -0.01, 0.04]
    days = N.by_day([coin(i, v, date(2024, 1, 2 + i)) for i, v in enumerate(x)])
    pick = np.random.default_rng(U.SEED).integers(0, 6, (U.BOOT, 6))
    assert N.boot_days(days) == pytest.approx(np.percentile(np.array(x)[pick].mean(1), 5))
    assert U.boot_months(days) == pytest.approx(np.mean(x)), "one month, no spread"


def test_the_pass_rule_needs_all_seven():
    s = lambda x: N.summary([coin(i, v) for i, v in enumerate(x)])  # noqa: E731
    read = lambda a, stress=0.01: [r["rule"] for r in N.reading(a, stress)["rules"] if not r["pass"]]  # noqa: E731
    ok = s([0.03, 0.01] * 15)
    assert read(ok) == [] and N.reading(ok, 0.01)["verdict"] == "pass"
    assert read(s([0.03, 0.01] * 14 + [0.03])) == ["at least 30 announcement days"]
    assert read(s([0.015] * 29 + [0.0149])) == ["mean net above 150 bps"]
    assert "t above 2.5" in read(s([0.33, -0.27] * 15))
    assert read(s([0.09, 0.08] * 8 + [-0.01, -0.02] * 7)) == ["both halves above 0"]
    assert read(ok, stress=0.0) == ["mean at 120 bps above 0"]
    assert "mean without the three best days above 0" in read(s([-0.001] * 27 + [0.5] * 3))
    assert N.reading(ok, 0.0)["verdict"] == "fail"


def world(root, days):
    """A coin a notice falls 20 % after its entry, with a funding of 1 bp each 8 hours; in July 2026 all is worth 1e4."""
    first, last = date(2023, 6, 1), date(2026, 8, 1)
    end = lambda d, p: 1e4 if d > U.LAST_EXIT else p  # noqa: E731
    ds = [date(2026, 6, 23) - timedelta(days=30 * i) for i in range(days)]
    perp(root, "BTCUSDT", first, last, price=lambda d: end(d, 100.0))
    for i, x in enumerate(ds):
        perp(root, f"E{i}XUSDT", first, last, rate=1e-4,
             price=lambda d, x=x: end(d, 10.0 if d < x else 9.0 if d == x else 7.2))
    notices(root, [(f"E{i}X", N.KINDS[i % 2], x, 7) for i, x in enumerate(ds)], live=("E0X",))


def test_a_whole_run_registers_first_and_reads_no_lockbox(tmp_path, reg, monkeypatch):
    world(tmp_path, 31)
    events = N.table(tmp_path)
    assert len(events) == 31 and all(r["status"] == "event" for r in events)
    seen, real = [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = N.run(root=tmp_path, events=events)
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == "hand:delisting_notice_short:rule"
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    s = o["summary"]
    paid = 1e-4 * (2 + 19 * 0.8) - 1e-4 * 0.8 / 31      # 21 settlements; the latest event's last is the lockbox's first
    assert s["mean"] == pytest.approx(0.2 + paid - 0.0060) and o["stress"]["mean"] == pytest.approx(0.2 + paid - 0.0120)
    assert s["missed"] == pytest.approx(-0.1) and s["parts"]["f_coin"] == pytest.approx(paid)
    assert [o["beside"][k]["events"] for k in N.KINDS] == [16, 15]
    md = N.markdown(json.loads(json.dumps(o)))
    assert "| at least 30 announcement days | yes |" in md and "## Verdict: " in md and chr(0x2014) not in md


def test_under_30_days_it_stops_before_the_trial_and_any_bar(tmp_path, reg, monkeypatch):
    world(tmp_path, 29)
    events = N.table(tmp_path)
    for f in ("bars", "funding", "trade"):
        monkeypatch.setattr(U, f, lambda *a, **k: pytest.fail("read past the count"))
    o = N.run(root=tmp_path, events=events)
    assert o["reading"]["verdict"] == "not judged, too few" and o["trials"] == [] and "summary" not in o
    assert not reg.exists()
    md = N.markdown(json.loads(json.dumps(o)))
    assert "29 announcement days, 30 needed" in md and "0 trials registered" in md and "## Result" not in md


def test_the_committed_table_and_the_registered_limits():
    rows = U.read_events(N.EVENTS)
    n = N.counts(rows)
    assert (n["events"], n["days"], n["kinds"]) == (56, 20, {"spot": 8, "monitoring": 12})
    assert all(r["reason"] for r in rows if r["status"] != "event") and max(r["day"] for r in rows) <= "2026-06-23"
    said = {(d, c) for d, (_, coins) in N.PERP_ENDS.items() for c in coins.split()}
    assert not said & {(r["notice"][:10], r["market"]) for r in rows if r["status"] == "event"}
    assert said <= {(r["notice"][:10], r["market"]) for r in rows if r["kind"] == "spot"}
    assert (N.APART, N.COST, N.STRESS, U.HOLD, U.MIN_AGE) == (60, 0.0060, 0.0120, 7, 30)
    assert N.BAR == {"days": 30, "mean": 0.0150, "t": 2.5}
