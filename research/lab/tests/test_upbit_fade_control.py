"""Control group of the Upbit fade (results/upbit_fade_control_prereg.md): who may be a control and that the choice sees
nothing after d but listing days, the match by volume and by the day's return with its tie rule, the difference and the
pass rule, the spot entry one hour late, and a whole run that registers first, stops on events that do not reproduce and
never reads the lockbox.

Run from research/lab:  python -m pytest tests/test_upbit_fade_control.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import upbit_fade_control as C
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=40), D + timedelta(days=20)


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, symbol, first=A, last=Z, price=lambda d: 10.0, qv=lambda d: 1e6, rate=0.0, volume=lambda d: 5.0, paid=None):
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    close = [float(price(d)) for d in days]
    t = [pit.us_of(d) for d in days]
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": t, "open": close, "high": close, "close": close, "volume": [float(volume(d)) for d in days],
                  "quote_volume": [float(qv(d)) for d in days]}).write_parquet(p / "2025-01.parquet")
    f = root / "hist/binance_um/funding" / f"symbol={symbol}"
    f.mkdir(parents=True)
    ts = [x + h * C.HOUR_US + 3000 for d, x in zip(days, t) if paid is None or paid(d) for h in (8, 16, 24)]
    pl.DataFrame({"funding_time_us": ts, "funding_rate": [rate] * len(ts)}).write_parquet(f / "2025-01.parquet")


def spot(root, symbol, price, d=D, days=8, skip=()):
    p = root / "hist/binance_spot/klines_1h" / f"symbol={symbol}"
    p.mkdir(parents=True)
    t = [h for h in range(24 * (days + 1)) if h not in skip]
    pl.DataFrame({"open_time_us": [pit.us_of(d) + h * C.HOUR_US for h in t], "close": [float(price(h)) for h in t],
                  "volume": [1.0] * len(t)}).write_parquet(p / f"{d:%Y-%m}.parquet")


def ev(coin, d=D, status="event", **k):
    return {**dict.fromkeys(U.COLS, ""), "market": f"KRW-{coin}", "day": str(d), "status": status, "perp": f"{coin}USDT",
            "hyperliquid": "yes", "kraken": "no", **k}


def test_who_may_be_a_control(tmp_path):
    for s in ("BTC", "EVENT", "GOOD", "SOON", "PAST", "FAR", "MATIC", "USDC", "TSLA", "BTCDOM"):
        perp(tmp_path, f"{s}USDT")
    perp(tmp_path, "GONEUSDT", last=D + timedelta(days=2))                       # delisted inside the hold: stays in
    perp(tmp_path, "OVERUSDT", last=D - timedelta(days=1))
    perp(tmp_path, "YOUNGUSDT", first=D - timedelta(days=29))
    perp(tmp_path, "OLDUSDT", first=D - timedelta(days=30))
    perp(tmp_path, "DEADUSDT", volume=lambda d: 0.0 if d == D else 1.0)
    perp(tmp_path, "REUSEDUSDT", price=lambda d: 10.0 if d >= D else 2.0)
    perp(tmp_path, "UNPAIDUSDT", paid=lambda d: d < D)
    table = [ev("EVENT"), ev("SOON", D + timedelta(days=30), "unread"), ev("PAST", D - timedelta(days=30), "out"),
             ev("FAR", D + timedelta(days=31)), ev("POL", D + timedelta(days=3), "out")]
    P = C.panel(tmp_path)
    assert C.candidates(P, D, C.listed(tmp_path, table)) == ["FARUSDT", "GONEUSDT", "GOODUSDT", "OLDUSDT"]


def test_the_choice_sees_nothing_after_d(tmp_path):
    picks = []
    for k, after in enumerate((1.0, 3.0)):
        root = tmp_path / str(k)
        perp(root, "BTCUSDT", price=lambda d: 100.0 if d <= D else 100.0 * after)
        for i in range(9):
            # the volume of day d itself is not part of the match either
            perp(root, f"C{i}XUSDT", price=lambda d, i=i: 10.0 + 0.1 * i * (d == D) if d <= D else 10.0 * after,
                 qv=lambda d, i=i: 1e6 * (1 + i) if d < D else 1e6 * after * (9 - i))
        P = C.panel(root)
        cand = C.candidates(P, D, C.listed(root, [ev("C4X")]))
        picks.append(C.match(P, "C4XUSDT", D, cand))
    assert picks[0] == picks[1] and len(picks[0]["a"]) == len(picks[0]["b"]) == C.K


def test_the_match_by_volume_its_ties_and_the_jump(tmp_path):
    perp(tmp_path, "BTCUSDT")
    vol = {"EVENT": 100, "FF": 101, "BB": 101, "AA": 150, "CC": 100, "DD": 70, "EE": 102, "HUGE": 1e5, "TINY": 1, "JUMP": 300}
    jump = {"EVENT": 0.3, "JUMP": 0.3}
    for s, v in vol.items():
        perp(tmp_path, f"{s}USDT", qv=lambda d, v=v: v, price=lambda d, s=s: 10.0 * (1 + jump.get(s, 0.0) * (d >= D)))
    P = C.panel(tmp_path)
    m = C.match(P, "EVENTUSDT", D, C.candidates(P, D, C.listed(tmp_path, [ev("EVENT")])))
    assert [c["perp"][:-4] for c in m["a"]] == ["CC", "BB", "FF", "EE", "DD"], "a tie goes by name"
    assert m["a"][4]["size"] == pytest.approx(0.7) and m["a"][0]["jump"] == 0
    assert m["b"][0]["perp"] == "JUMPUSDT" and m["b"][0]["jump"] == pytest.approx(0.3)


def test_the_difference_is_the_coins_alone_and_a_stopped_control_leaves_early(tmp_path):
    stop = D + timedelta(days=3)
    perp(tmp_path, "BTCUSDT", price=lambda d: 100.0 if d <= stop else 120.0, rate=0.0001)
    perp(tmp_path, "EVENTUSDT", price=lambda d: 10.0 if d <= D else 8.0)
    perp(tmp_path, "AUSDT", price=lambda d: 10.0 if d <= D else 9.0, rate=0.001, paid=lambda d: d != stop)
    perp(tmp_path, "BUSDT", price=lambda d: 10.0 if d <= D else 5.0, last=stop)
    P = C.panel(tmp_path)
    a, b = (C.control(P, {"perp": s, "size": 1.0, "jump": 0.0}, D) for s in ("AUSDT", "BUSDT"))
    btc = (P["BTCUSDT"]["bars"], P["BTCUSDT"]["funding"])
    e = U.trade(ev("EVENT"), (P["EVENTUSDT"]["bars"], P["EVENTUSDT"]["funding"]), btc)
    x = C.minus(e, [a])
    assert a["f_coin"] == pytest.approx(0.001 * (2 + 16 * 0.9)) and (a["unpaid"], a["broke"], a["why"]) == (1, False, "hold")
    assert (x["btc_px"], x["cost"], x["f_btc"]) == (0, 0, 0) and x["net"] == pytest.approx(0.1 - a["f_coin"])
    assert (b["why"], b["btc_px"], b["broke"]) == ("stopped trading", 0.0, True)
    both = C.minus(e, [a, b])
    assert both["coin_px"] == pytest.approx(0.2 - 0.3) and both["btc_px"] == pytest.approx(0.2 - 0.1)


def test_the_pass_rule_needs_all_four():
    def s(nets):
        return U.summary([{"market": f"M{i:03d}", "day": str(date(2024, 1, 5) + timedelta(days=11 * i)), "net": x,
                           "reachable": True, "peak": 0.0, "why": "hold", **dict.fromkeys(C.PARTS, 0.0)}
                          for i, x in enumerate(nets)])
    fails = lambda x: [r["rule"] for r in C.reading(s(x))["rules"] if not r["pass"]]  # noqa: E731
    assert C.reading(s([0.05, 0.03] * 30))["verdict"] == "pass"
    assert fails([0.015, 0.014] * 30) == ["mean difference above 150 bps"]
    assert fails([0.09, 0.07] * 20 + [-0.02, -0.01] * 20) == ["both halves above 0"]
    assert set(fails([1.0, -0.95] * 30)) >= {"t above 2", "month bootstrap 5 % bound above 0"}
    assert C.reading(s([-0.05, -0.03] * 30))["verdict"] == "fail"


def test_the_late_entry_on_spot(tmp_path):
    # the coin falls from 10 to 9 in the first hour after d, then to 6; BTC rises from 100 to 110 after that hour
    spot(tmp_path, "XUSDT", lambda h: 10 if h < 24 else (9 if h == 24 else 6))
    spot(tmp_path, "BTCUSDT", lambda h: 100 if h < 25 else 110)
    x, b = (C.spot_bars(tmp_path, s, D) for s in ("XUSDT", "BTCUSDT"))
    t0 = pit.us_of(D) + U.DAY_US
    assert min(x) == pit.us_of(D) + C.HOUR_US and max(x) == pit.us_of(D + timedelta(days=8)), "out at the close of d + 7"
    rates = [(t0, 0.5), (t0 + C.HOUR_US, 0.01), (t0 + 8 * C.HOUR_US, 0.01), (t0 + 32 * C.HOUR_US, 0.01)]
    close, late = (C.spot_trade(D, k, (x, rates), (b, [])) for k in (False, True))
    assert close["coin_px"] == pytest.approx(0.4) and late["coin_px"] == pytest.approx(1 - 6 / 9)
    assert close["btc_px"] == late["btc_px"] == pytest.approx(0.1)
    assert close["f_coin"] == pytest.approx(0.01 * (1 + 1 + 0.6)), "the settlement at the entry itself is not earned"
    assert late["f_coin"] == pytest.approx(0.01 * (10 / 9 + 6 / 9)), "nor the one at 01:00 by the late entry"
    assert late["net"] == pytest.approx(sum(late[k] for k in C.PARTS))


def test_who_cannot_be_entered_on_spot(tmp_path):
    spot(tmp_path, "XUSDT", lambda h: 10.0)
    spot(tmp_path, "LATEUSDT", lambda h: 10.0, skip=(23,))
    spot(tmp_path, "PEPEUSDT", lambda h: 0.01)
    get = lambda s: C.spot_bars(tmp_path, s, D)  # noqa: E731
    assert C.uncovered(ev("X"), get("XUSDT"), 11.0) is None
    assert C.uncovered(ev("X"), get("XUSDT"), 16.0) == "another coin's price"
    assert C.uncovered(ev("X"), get("NONEUSDT"), 10.0) == "no spot bars"
    assert C.uncovered(ev("X"), get("LATEUSDT"), 10.0) == "no spot bar at the entry"
    assert C.uncovered(ev("PEPE", perp="1000PEPEUSDT"), get("PEPEUSDT"), 10.0) is None
    assert [C.spot_symbol(c) for c in ("RAY", "BEAM", "MET2", "PEPE")] == ["RAYUSDT", "BEAMXUSDT", "METUSDT", "PEPEUSDT"]


def world(root):
    """Four listings that fall by 20 % against eight controls that fall by 5 %; in July 2026 everything is worth 1e4."""
    ds = [date(2026, 3, 2), date(2026, 4, 6), date(2026, 5, 11), date(2026, 6, 23)]
    first, last = date(2026, 1, 1), date(2026, 8, 31)
    end = lambda d, p: 1e4 if d > U.LAST_EXIT else p  # noqa: E731
    perp(root, "BTCUSDT", first, last, price=lambda d: end(d, 100.0))
    for i, x in enumerate(ds):                      # as large as the controls only before its own listing
        perp(root, f"E{i}XUSDT", first, last, price=lambda d, x=x, i=i: end(d, 10.0 if d <= x else 8.0 + 0.1 * i),
             qv=lambda d, x=x: 1e6 if 0 <= (x - d).days <= 31 else 1.0)
    for i in range(8):
        steps = lambda d, i=i: sum(d > x for x in ds) + 0.01 * i * (d.day % 2)  # noqa: E731
        perp(root, f"C{i}XUSDT", first, last, price=lambda d, s=steps: end(d, 10.0 * 0.95 ** s(d)), qv=lambda d, i=i: 1e6 + i)
    spot(root, "E0XUSDT", lambda h: 10.0 if h < 24 else 8.0, ds[0])
    spot(root, "BTCUSDT", lambda h: 100.0, ds[0])
    table = [ev(f"E{i}X", d) for i, d in enumerate(ds)] + [ev("C7X", date(2026, 7, 2), "unread")]
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    stored = [U.trade(e, (U.bars(root, e["perp"]), U.funding(root, e["perp"])), btc) for e in table[:4]]
    return table, stored


def test_a_whole_run_registers_first_and_reads_no_lockbox(tmp_path, reg, monkeypatch):
    table, stored = world(tmp_path)
    seen, real = [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = C.run(root=tmp_path, table=table, stored=stored)
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == "hand:upbit_fade_control:diff"
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    s = o["a"]["summary"]
    assert s["events"] == 4 and s["mean"] == pytest.approx(0.2 - 0.015 - 0.05, abs=5e-3) and o["reproduced"] == 0
    last = o["rows"][-1]
    assert last["candidates"] == 7 + 3 and "C7XUSDT" not in [c["perp"] for k in "ab" for c in last[k]], "listed soon after"
    assert max(x["last"] for x in C.panel(tmp_path).values()) == U.LAST_EXIT
    assert o["late"]["covered"] == 1 and len(o["late"]["left_out"]) == 3
    assert o["late"]["close"]["mean"] == pytest.approx(0.2 - U.COST) and o["late"]["late"]["mean"] == pytest.approx(-U.COST)
    md = C.markdown(json.loads(json.dumps(o)))
    assert "## Verdict: pass" in md and "3 no spot bars (E1X, E2X, E3X)" in md and chr(0x2014) not in md


def test_the_run_stops_on_events_that_do_not_reproduce(tmp_path, monkeypatch):
    table, stored = world(tmp_path)
    monkeypatch.setattr(C, "panel", lambda root: pytest.fail("no control may be read"))
    for bad in ([{**stored[0], "net": stored[0]["net"] + 1e-8}, *stored[1:]], stored[1:],
                [{**stored[0], "net": float("nan")}, *stored[1:]]):
        with pytest.raises(SystemExit):
            C.run(root=tmp_path, table=table, stored=bad)


def test_the_hand_list_holds_no_event_and_the_study_changes_no_rule():
    rows = [r for r in U.read_events() if r["status"] == "event"]
    assert len(rows) == 95 and not C.NEVER & {r["perp"] for r in rows}
    assert (U.HOLD, U.COST, C.K, C.NEAR, C.BAR) == (7, 0.0040, 5, 30, {"mean": 0.0150, "t": 2.0})
    assert "BTCUSDT" in C.NEVER and "PAXGUSDT" in C.NEVER and "XAUTUSDT" in C.NEVER
