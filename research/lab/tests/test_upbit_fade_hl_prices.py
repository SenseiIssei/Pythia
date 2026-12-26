"""The Upbit fade's events on Hyperliquid's own candles and funding (results/upbit_fade_hl_prices_prereg.md), on made-up
data: the stop when a stored Binance return does not come back, the book's eligibility on the venue's candles, both
legs with hourly funding, the 3.2 N margin, the split of the difference, the forward reference, the reading, a whole
run that registers nothing and never reads the lockbox, and the second program.

Run from research/lab:  python -m pytest tests/test_upbit_fade_hl_prices.py
"""

from __future__ import annotations

import ast
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.collect import pit
from lab.experiments import upbit_fade_hl_prices as H
from lab.experiments import upbit_fade_hl_prices_check as K
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=35), D + timedelta(days=12)
HOUR = H.HOUR_US


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def span(a=A, z=Z):
    return [a + timedelta(days=i) for i in range((z - a).days + 1)]


def binance(root, symbol, price, rate=0.0, days=None):
    days = days or span()
    t, close = [pit.us_of(d) for d in days], [float(price(d)) for d in days]
    for sub, df in (("klines_1d", {"open_time_us": t, "open": close, "high": close, "close": close, "volume": [5.0] * len(t)}),
                    ("funding", {"funding_time_us": [x + h * HOUR + 3000 for x in t for h in (0, 8, 16)],
                                 "funding_rate": [rate] * 3 * len(t)})):
        p = root / "hist/binance_um" / sub / f"symbol={symbol}"
        p.mkdir(parents=True)
        pl.DataFrame(df).write_parquet(p / "2025-01.parquet")


def venue(root, perps):
    """perps: {coin: {price, rate(ts), high, open, volume, days, skip}}, functions of the day (rate: of the settlement)."""
    rows, f = [], root / "free/perps_all/hyperliquid/funding"
    f.mkdir(parents=True)
    (root / "free/hl_perps_1d").mkdir(parents=True)
    for coin, p in perps.items():
        days, px = p.get("days") or span(), p["price"]
        for d in days:
            c = float(px(d))
            rows.append({"coin": coin, "ts_us": pit.us_of(d), "open": float(p.get("open", px)(d)),
                         "high": float(p.get("high", px)(d)), "close": c, "volume": float(p.get("volume", lambda d: 3.0)(d))})
        ts = [pit.us_of(d) + h * HOUR for d in days for h in range(24)]
        ts = [t for t in ts if t not in p.get("skip", ())]
        pl.DataFrame({"ts_us": ts, "funding_rate": [float(p.get("rate", lambda t: 0.0)(t)) for t in ts]}).write_parquet(
            f / f"{coin}.parquet")
    pl.DataFrame(rows).write_parquet(root / "free/hl_perps_1d/candles.parquet")


def event(coin, perp=None, d=D, ratio="1.0", **kw):
    return dict.fromkeys(U.COLS, "") | {"market": f"KRW-{coin}", "day": str(d), "status": "event", "perp": perp or f"{coin}USDT",
                                        "price_ratio": ratio, "hyperliquid": "yes", "kraken": "no"} | kw


def stored(root, events):
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    return [U.trade(e, (U.bars(root, e["perp"]), U.funding(root, e["perp"])), btc) for e in events]


def fall(to, at=1.0):
    return lambda d: at * (to if d > D else 1.0)


def test_a_whole_run_and_the_second_program(tmp_path, reg):
    ev = [event("GOOD"), event("PEPE", "1000PEPEUSDT"), event("QUIET"), event("JUMP"), event("CLASH"),
          event("NONE", hyperliquid="no"), event("LATER", status="unread")]
    binance(tmp_path, "BTCUSDT", fall(1.10), 0.0001)
    binance(tmp_path, "GOODUSDT", fall(0.90), -0.001)
    binance(tmp_path, "1000PEPEUSDT", fall(0.80, 0.01))
    for s in ("QUIETUSDT", "JUMPUSDT", "CLASHUSDT"):
        binance(tmp_path, s, fall(0.70))
    hole = pit.us_of(D + timedelta(days=3)) + 5 * HOUR
    venue(tmp_path, {
        "BTC": {"price": fall(1.10, 90.0), "rate": lambda t: 0.0001},
        "GOOD": {"price": fall(0.88), "rate": lambda t: -0.0002, "high": lambda d: 1.5 if d == D + timedelta(days=2) else 1.0,
                 "skip": (hole,)},
        "kPEPE": {"price": fall(0.80, 0.01)},
        "QUIET": {"price": fall(0.70), "volume": lambda d: 0.0 if d == D - timedelta(days=30) else 1.0},
        "JUMP": {"price": lambda d: 1.0 if d >= D else 0.5, "open": lambda d: 1.0 if d >= D else 0.5},
        "CLASH": {"price": fall(0.70, 5.0)}})
    old = stored(tmp_path, ev[:5])
    o = H.run(tmp_path, ev, old)
    assert not reg.exists(), "0 trials: nothing registered"
    assert [(g["market"], g["reason"]) for g in o["dropped"]] == [
        ("KRW-QUIET", "1 of 31 days without a bar or volume"), ("KRW-JUMP", f"opens at 2 times the close before it on {D}"),
        ("KRW-CLASH", "ticker clash (0.2)")]
    good, pepe = o["events"]
    assert (good["hl"], pepe["hl"]) == ("GOOD", "kPEPE")
    # 23 settlements on the entry's notional (01:00 to 23:00 of d + 1), then 145 on 0.88, from the one at 00:00 of d + 2
    # on; one of those is missing and counts at the mean
    units = 23 + 144 * 0.88
    assert good["f_coin"] == pytest.approx(-0.0002 * units * 168 / 167) and good["missing_hours"] == [1, 0]
    assert good["f_btc"] == pytest.approx(-0.0001 * (23 + 145 * 1.10))
    assert good["net"] == pytest.approx(0.12 + 0.10 + good["f_coin"] + good["f_btc"] - 0.0040)
    assert good["net_book"] == pytest.approx(good["net"] + 0.0014)
    assert good["diff"]["coin_px"] == pytest.approx(0.02) and good["diff"]["btc_px"] == pytest.approx(0.0)
    assert sum(good["diff"][k] for k in H.PARTS) == pytest.approx(good["diff"]["net"])
    assert good["margin"]["day"] == str(D + timedelta(days=2)) and not good["margin"]["possible"]
    assert good["margin"]["need"] == pytest.approx(0.5 + 0.0002 * (23 + 25 * 0.88) + 1.5 / 6)
    s = o["split"]
    assert sum(s[k] for k in (*H.PARTS, "missing events")) == pytest.approx(s["total"])
    assert s["total"] == pytest.approx(o["summary"]["hyperliquid"]["mean"] - o["summary"]["binance, all"]["mean"])
    assert set(s["per missing event"]) == {"KRW-QUIET", "KRW-JUMP", "KRW-CLASH"}
    assert (o["largest"][0]["market"], o["largest"][0]["part"]) == ("KRW-PEPE", "f_btc") and o["liquidation_possible"] == []
    o = json.loads(json.dumps(o))
    assert "## Reading: " in H.markdown(o) and "KRW-JUMP" in H.markdown(o)
    # the second program knows the volume and jump rules, the clash is the study's: without it the two agree
    table = [e for e in ev if e["market"] != "KRW-CLASH"]
    o = H.run(tmp_path, table, old)
    c = K.check(tmp_path, table, o)
    assert c["same"] and c["worst"] < 1e-12 and c["events"] == 2
    o["events"][0]["f_coin"] += 1e-6
    assert not K.check(tmp_path, table, o)["same"]


def test_a_binance_return_that_does_not_come_back_stops_before_hyperliquid_is_read(tmp_path):
    ev = [event("GOOD")]
    binance(tmp_path, "BTCUSDT", fall(1.0))
    binance(tmp_path, "GOODUSDT", fall(0.9))
    old = stored(tmp_path, ev)
    assert H.binance(tmp_path, ev, old)["KRW-GOOD"]["net"] == old[0]["net"]
    old[0]["f_coin"] += 1e-9
    with pytest.raises(SystemExit, match="f_coin does not come back"):          # there is no Hyperliquid file at all
        H.run(tmp_path, ev, old)


def test_nothing_from_the_lockbox_is_read(tmp_path):
    days = span(date(2026, 6, 28), date(2026, 7, 3))
    venue(tmp_path, {"X": {"price": lambda d: 1.0, "days": days}})
    assert H.bars(tmp_path, "X")["day"].max() == date(2026, 6, 30)
    assert max(t for t, _ in H.funding(tmp_path, "X")) == U.CUT_US - HOUR
    bar, rate = K.load(tmp_path / "free", "X")
    assert max(bar) == K.LOCKBOX and max(rate) < K.LOCKBOX


def test_the_margin_counts_the_high_and_the_funding_paid_by_then():
    days = [D + timedelta(days=i) for i in range(8)]
    b = pl.DataFrame({"day": days, "high": [9.0, 1.0, 1.0, 3.3, 1.0, 1.0, 1.0, 1.0]})
    t0 = pit.us_of(D) + U.DAY_US
    late = [(t0 + 100 * HOUR, -0.5)]                                    # paid after the day of the high
    m = H.margin(b, late, D, days[-1], 1.0)
    assert (m["day"], m["paid"]) == (str(days[3]), 0.0) and m["need"] == pytest.approx(2.3 + 3.3 / 6) and not m["possible"]
    early = [(t0 + HOUR, -0.5), (t0 + 2 * HOUR, 0.4)]                   # the most paid counts, not what came back
    m = H.margin(b, early, D, days[-1], 1.0)
    assert m["paid"] == pytest.approx(0.5) and m["possible"], "the entry day's own high of 9 is before the entry"


def test_the_notional_of_the_settlements_own_day():
    closes = {D: 1.0, D + timedelta(days=1): 2.0}
    t0 = pit.us_of(D) + U.DAY_US
    rates = [(t0, 1.0), (t0 + HOUR, 1.0), (t0 + 24 * HOUR, 1.0), (t0 + 25 * HOUR, 1.0)]
    x = D + timedelta(days=1)
    assert H.settled(rates, closes, D, x) == ([(t0 + HOUR, 1.0), (t0 + 24 * HOUR, 2.0)], 22)
    assert [v for _, v in H.settled(rates, closes, D, x, True)[0]] == [2.0, 2.0]
    with pytest.raises(SystemExit):
        H.total([], 24)


def test_the_reference_keeps_the_events_mean_and_the_months_together():
    rng = np.random.default_rng(1)
    rows = [{"day": f"2025-{m:02d}-{i + 1:02d}", "market": "x", "net": float(v)}
            for m in range(1, 13) for i, v in enumerate(rng.normal(0.05, 0.1, 1 + m % 4))]
    r = H.reference(rows, "net")
    assert r == H.reference(rows[::-1], "net") and r["months"] == 12 and r["events"] == len(rows)
    w = [b - a for a, b in r["range_5_95"].values()]
    assert w == sorted(w, reverse=True) and all(a < r["mean"] < b for a, b in r["range_5_95"].values())
    assert r["sd"] == pytest.approx(np.std([x["net"] for x in rows], ddof=1))
    # one month of ten equal events against ten months of one: a draw of 10 keeps the month whole
    lump = [{"day": f"2025-01-{i + 1:02d}", "market": "x", "net": 1.0} for i in range(10)]
    lump += [{"day": f"2024-{m:02d}-01", "market": "x", "net": 0.0} for m in range(1, 11)]
    lo, hi = H.reference(lump, "net")["range_5_95"]["10"]
    assert lo == 0.0 and hi >= 0.9


def test_the_reading_is_the_registered_one():
    f = lambda m, b: H.reading(m, b)["label"]  # noqa: E731
    assert f(0.05, 0.06) == "carries over" and f(0.0150, 0.0150) == "weaker on the venue"
    assert f(0.03, 0.06) == f(0.09, 0.06) == f(0.01, 0.01) == "weaker on the venue"
    assert f(0.0, 0.01) == f(-0.02, -0.02) == "does not carry over"


def test_the_second_program_imports_no_study():
    tree = ast.parse(Path(K.__file__).read_text(encoding="utf-8"))
    names = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree)) and not any("lab" in n for n in names)


def test_the_committed_result_is_the_table_s():
    o = json.loads((U.RESULTS / f"{H.NAME}.json").read_text(encoding="utf-8"))
    use = {(e["market"], e["day"]) for e in U.read_events() if e["status"] == "event" and e["hyperliquid"] == "yes"}
    assert len(use) == 49 and {(r["market"], r["day"]) for r in o["events"] + o["dropped"]} == use
    old = {(r["market"], r["day"]): r["net"] for r in json.loads((U.RESULTS / f"{U.NAME}.json").read_text(encoding="utf-8"))["events"]}
    assert all(abs(r["binance"]["net"] - old[r["market"], r["day"]]) <= H.SAME for r in o["events"] + o["dropped"])
    s = o["summary"]
    assert H.reading(s["hyperliquid"]["mean"], s["binance, same events"]["mean"]) == o["reading"] and o["trials"] == 0
    assert max(r["exit"] for r in o["events"]) <= "2026-06-30"
    f = o["forward_reference"]
    again, kept = H.reference(o["events"], "net_book"), f["at 26 bps (the book's net)"]
    assert again["mean"] == pytest.approx(kept["mean"])
    assert all(again["range_5_95"][k] == pytest.approx(v) for k, v in kept["range_5_95"].items())
