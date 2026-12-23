"""Fading Upbit won listings (results/upbit_listing_fade_prereg.md): the event table's exclusions from the days up to d
only, the trade's signs, funding and costs, the bootstrap, halves and pass rule, and a whole run that never reads the
lockbox and registers its one trial first.

Run from research/lab:  python -m pytest tests/test_upbit_listing_fade.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import upbit_listing_fade as U

DAY = U.DAY_US
KRW = 1300.0


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, symbol, first, last, price=lambda d: 10.0, rate=0.0, volume=lambda d: 5.0, open_=None):
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    close = [price(d) for d in days]
    op = [open_(d) if open_ else (close[i - 1] if i else close[0]) for i, d in enumerate(days)]
    t = [pit.us_of(d) for d in days]
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": t, "open": op, "high": [max(a, b) for a, b in zip(op, close)], "close": close,
                  "volume": [float(volume(d)) for d in days]}).write_parquet(p / "2025-01.parquet")
    f = root / "hist/binance_um/funding" / f"symbol={symbol}"
    f.mkdir(parents=True)
    ts = [x + h * 3_600_000_000 + 3000 for x in t for h in (0, 8, 16)]          # stamped 3 ms late, as Binance does
    pl.DataFrame({"funding_time_us": ts, "interval_hours": [8] * len(ts),
                  "funding_rate": [rate] * len(ts)}).write_parquet(f / "2025-01.parquet")


def lake(root, markets, hl=None, kr=None):
    """markets: {coin: (d, Upbit's close in USD)}."""
    (root / "flow").mkdir(parents=True, exist_ok=True)
    rows = [{"market": f"KRW-{c}", "day_us": pit.us_of(d) + i * DAY, "close": px * KRW}
            for c, (d, px) in markets.items() for i in range(3)]
    pl.DataFrame(rows).write_parquet(root / "flow/upbit_krw_1d.parquet")
    pl.DataFrame({"day_us": [pit.us_of(date(2020, 1, 1))], "usdkrw": [KRW]}).write_parquet(root / "flow/fx_usdkrw.parquet")
    for sub, d in (("hyperliquid", hl or {}), ("kraken_futures", kr or {})):
        p = root / "free/perps_all" / sub
        p.mkdir(parents=True, exist_ok=True)
        (p / "listings.json").write_text(json.dumps(d))


D = date(2025, 3, 3)


def test_every_exclusion_has_its_reason(tmp_path):
    a, z = D - timedelta(days=30), D + timedelta(days=20)
    lake(tmp_path, {"GOOD": (D, 10.2), "USDT": (D, 1.0), "POL": (D, 1.0), "NONE": (D, 1.0), "YOUNG": (D, 10.0),
                    "LATE": (D, 10.0), "DEAD": (D, 10.0), "REUSED": (D, 10.0), "CLASH": (D, 16.0), "PEPE": (D, 0.01),
                    "RAY": (D, 10.0), "AFTER": (date(2026, 6, 24), 10.0), "OLD": (date(2020, 8, 4), 10.0)},
         hl={"GOOD": {"base": "GOOD", "first_day": str(D), "last_day": None},
             "PEPE": {"base": "PEPE", "first_day": "2024-01-01", "last_day": str(D)}},
         kr={"PF_PEPEUSD": {"base": "PEPE", "first_day": "2025-10-15", "last_day": None,
                            "opening_us": pit.us_of(date(2024, 1, 1))}})
    for s in ("GOODUSDT", "CLASHUSDT", "1000PEPEUSDT", "RAYSOLUSDT", "AFTERUSDT"):
        perp(tmp_path, s, a, z)
    perp(tmp_path, "OLDUSDT", date(2020, 7, 1), date(2020, 9, 1))
    perp(tmp_path, "YOUNGUSDT", a + timedelta(days=1), z)
    perp(tmp_path, "LATEUSDT", D + timedelta(days=1), z)
    perp(tmp_path, "DEADUSDT", a, z, volume=lambda d: 0.0 if d == D else 1.0)
    perp(tmp_path, "REUSEDUSDT", a, z, price=lambda d: 10.0 if d >= D else 2.0, open_=lambda d: 10.0 if d >= D else 2.0)
    perp(tmp_path, "RAYUSDT", a, z, volume=lambda d: 0.0)
    r = {x["market"][4:]: x for x in U.table(tmp_path)}
    why = {k: (v["status"], v["reason"]) for k, v in r.items()}
    assert why == {"GOOD": ("event", ""), "USDT": ("out", "pegged"), "POL": ("out", "renamed or migrated"),
                   "NONE": ("out", "no perp"), "YOUNG": ("out", "perp under 30 days old"),
                   "LATE": ("out", "perp under 30 days old"), "DEAD": ("out", "perp dead or reused"),
                   "REUSED": ("out", "perp dead or reused"), "CLASH": ("out", "ticker clash"), "PEPE": ("event", ""),
                   "RAY": ("event", ""), "AFTER": ("unread", "exit after 2026-06-30"), "OLD": ("before", "")}
    assert r["PEPE"]["perp"] == "1000PEPEUSDT" and float(r["PEPE"]["price_ratio"]) == pytest.approx(1.0)
    assert r["RAY"]["perp"] == "RAYSOLUSDT" and r["LATE"]["note"] == "opened after d"
    assert (r["GOOD"]["hyperliquid"], r["GOOD"]["kraken"]) == ("yes", "no")
    assert (r["PEPE"]["hyperliquid"], r["PEPE"]["kraken"]) == ("no", "yes"), "gone from Hyperliquid on d itself"


def test_the_table_never_looks_past_d(tmp_path):
    a = D - timedelta(days=40)
    for i, after in enumerate((10.0, 90.0)):
        root = tmp_path / str(i)
        lake(root, {"X": (D, 10.0)})
        perp(root, "XUSDT", a, D + timedelta(days=9), price=lambda d: 10.0 if d <= D else after)
    assert U.table(tmp_path / "0") == U.table(tmp_path / "1")


def test_an_older_break_is_noted_and_kept(tmp_path):
    lake(tmp_path, {"X": (D, 10.0)})
    old = D - timedelta(days=50)
    perp(tmp_path, "XUSDT", D - timedelta(days=90), D, price=lambda d: 10.0 if d >= old else 1.0,
         open_=lambda d: 10.0 if d >= old else 1.0)
    r = U.table(tmp_path)[0]
    assert r["status"] == "event" and r["note"] == f"ticker broken before, last on {old}"


def _ev(d=D, **k):
    return {"market": "KRW-X", "day": str(d), "status": "event", "hyperliquid": "no", "kraken": "yes", **k}


def test_the_trade_signs_funding_and_costs(tmp_path):
    a, z = D - timedelta(days=3), D + timedelta(days=20)
    perp(tmp_path, "XUSDT", a, z, price=lambda d: 10.0 if d <= D else 8.0, rate=0.001)
    perp(tmp_path, "BTCUSDT", a, z, price=lambda d: 100.0 if d < D + timedelta(days=7) else 105.0, rate=0.0001)
    x, b = ((U.bars(tmp_path, s), U.funding(tmp_path, s)) for s in ("XUSDT", "BTCUSDT"))
    t = U.trade(_ev(), x, b)
    assert t["exit"] == str(D + timedelta(days=7)) and t["why"] == "hold" and t["reachable"]
    assert t["coin_px"] == pytest.approx(0.2) and t["btc_px"] == pytest.approx(0.05)
    # 21 settlements after the entry close up to the exit close: two on the entry's price, the rest on 8 of 10
    assert t["f_coin"] == pytest.approx(0.001 * (2 + 19 * 0.8))
    assert t["f_btc"] == pytest.approx(-0.0001 * (20 + 1.05))
    assert t["net"] == pytest.approx(0.2 + 0.05 + t["f_coin"] + t["f_btc"] - 0.004)
    with pytest.raises(SystemExit):
        U.trade(_ev(date(2026, 6, 24)), x, b)


def test_a_perp_that_stops_inside_leaves_at_its_last_close_with_volume(tmp_path):
    a, z, stop = D - timedelta(days=3), D + timedelta(days=20), D + timedelta(days=4)
    perp(tmp_path, "XUSDT", a, z, price=lambda d: 10.0 if d <= D else (5.0 if d <= stop else 20.0),
         volume=lambda d: 1.0 if d <= stop else 0.0)
    perp(tmp_path, "BTCUSDT", a, z, price=lambda d: 100.0 if d <= stop else 200.0)
    x, b = ((U.bars(tmp_path, s), U.funding(tmp_path, s)) for s in ("XUSDT", "BTCUSDT"))
    t = U.trade(_ev(), x, b)
    assert (t["exit"], t["why"], t["coin_px"], t["btc_px"]) == (str(stop), "stopped trading", 0.5, 0.0)


def _rows(nets, start=date(2024, 1, 5), step=11, reach=True):
    return [{"market": f"M{i:03d}", "day": str(start + timedelta(days=step * i)), "net": x, "reachable": reach,
             "coin_px": x, "btc_px": 0.0, "f_coin": 0.0, "f_btc": 0.0, "cost": 0.0, "peak": 0.0, "why": "hold"}
            for i, x in enumerate(nets)]


def test_halves_keep_a_day_together_and_the_months_are_drawn_whole():
    r = _rows([0.0] * 6)
    r[3]["day"] = r[2]["day"]
    a, b = U.halves(r)
    assert [len(a), len(b)] == [4, 2]
    one = _rows([0.02, 0.04], step=1)                      # one month: every draw is the same
    assert U.boot_months(one) == pytest.approx(0.03)


def test_the_pass_rule_needs_all_seven():
    s = U.summary(_rows([0.05, 0.03] * 35))
    assert U.reading(s, 0.036)["verdict"] == "pass" and s["without_best3"]["events"] == 67
    fails = lambda s, st=0.01: [r["rule"] for r in U.reading(s, st)["rules"] if not r["pass"]]  # noqa: E731
    assert fails(U.summary(_rows([0.05, 0.03] * 20))) == ["at least 60 events"]
    assert "mean net above 150 bps" in fails(U.summary(_rows([0.015] * 35 + [0.014] * 35)))
    assert fails(U.summary(_rows([0.09, 0.07] * 20 + [-0.02, -0.01] * 20))) == ["both halves above 0"]
    assert fails(s, 0.0) == ["mean at 80 bps above 0"]
    assert fails(U.summary(_rows([0.05, 0.03] * 35, reach=False))) == ["reachable subset above 0"]


def test_a_whole_run_reads_no_lockbox_and_registers_first(tmp_path, reg, monkeypatch):
    first, last = date(2025, 1, 1), date(2026, 8, 31)
    ds = [date(2025, 3, 3) + timedelta(days=6 * i) for i in range(60)]
    coins = {f"C{i}X": (d, 10.0) for i, d in enumerate(ds)} | {"LAST": (date(2026, 6, 23), 10.0)}
    lake(tmp_path, coins, hl={c: {"base": c, "first_day": "2025-01-01", "last_day": None} for c in coins})
    for i, (c, (d, _)) in enumerate(coins.items()):
        # each falls by 9 to 11 % after its listing; in the lockbox everything is worth a thousand times more
        perp(tmp_path, f"{c}USDT", first, last, price=lambda x, d=d, i=i: 1e4 if x > U.LAST_EXIT else
             (10.0 if x <= d else 9.0 + 0.1 * (i % 3 - 1)))
    perp(tmp_path, "BTCUSDT", first, last, price=lambda x: 1e9 if x > U.LAST_EXIT else 100.0)
    seen = []
    real = U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = U.run(root=tmp_path, events=U.table(tmp_path))
    assert reg.exists() and [json.loads(x)["id"] for x in reg.read_text().splitlines()][-1] == "hand:upbit_listing_fade:rule"
    assert seen and seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    s = o["summary"]
    assert s["events"] == 61 and s["mean"] == pytest.approx(0.1 - 0.004, abs=1e-3) and o["reading"]["verdict"] == "pass"
    assert o["stress"]["mean"] == pytest.approx(s["mean"] - 0.004)
    assert U.bars(tmp_path, "BTCUSDT")["day"].max() == U.LAST_EXIT
    assert max(t for t, _ in U.funding(tmp_path, "BTCUSDT")) < U.CUT_US
    md = U.markdown(o)
    assert "## Verdict: pass" in md and "KRW-LAST" in md and chr(0x2014) not in md


def test_the_committed_table_holds_the_registered_rule():
    rows = U.read_events()
    assert [c for c in rows[0]] == U.COLS and len({r["market"] for r in rows}) == len(rows)
    for r in rows:
        assert r["status"] in ("event", "before", "out", "unread") and (r["reason"] == "") == (r["status"] in ("event", "before"))
        if r["status"] == "event":
            assert "2021-01-01" <= r["day"] <= "2026-06-23" and int(r["age_days"]) >= U.MIN_AGE
            assert 1 / U.CLASH <= float(r["price_ratio"]) <= U.CLASH
