"""Fading Bithumb won listings (results/bithumb_listing_fade_prereg.md), on made-up candles only: the event table's
exclusions, no Bithumb number in any output, no look after D, the pass rule, controls kept away from both exchanges'
listings, a whole run that registers its one trial first and never reads the lockbox, and the second program.

Run from research/lab:  python -m pytest tests/test_bithumb_listing_fade.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import bithumb_listing_fade as F
from lab.experiments import bithumb_listing_fade_check as K
from lab.experiments import upbit_fade_control as C
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=40), D + timedelta(days=20)
RATE = 1400.0                                   # won a dollar


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, symbol, first=A, last=Z, price=lambda d: 10.0, qv=1e6, rate=0.0, volume=lambda d: 5.0, high=None):
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    t, close = [pit.us_of(d) for d in days], [float(price(d)) for d in days]
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": t, "open": close, "high": [float(high(d)) for d in days] if high else close,
                  "close": close, "volume": [float(volume(d)) for d in days],
                  "quote_volume": [float(qv)] * len(t)}).write_parquet(p / "2025-01.parquet")
    f = root / "hist/binance_um/funding" / f"symbol={symbol}"
    f.mkdir(parents=True)
    ts = [x + h * C.HOUR_US + 3000 for x in t for h in (8, 16, 24)]          # stamped 3 ms late, as Binance does
    pl.DataFrame({"funding_time_us": ts, "funding_rate": [rate] * len(ts)}).write_parquet(f / "2025-01.parquet")


def lake(root, bithumb, upbit=(), hl=()):
    """bithumb: {coin: (listing day, its close in dollars)}, upbit: {coin: first won day}."""
    (root / "flow").mkdir(parents=True)
    (root / "free/bithumb").mkdir(parents=True)
    rows = [{"market": f"KRW-{c}", "day_kst": d + timedelta(days=i), "ts_us": pit.us_of(d) + i * U.DAY_US - 9 * C.HOUR_US,
             "close": x * RATE if i == 0 else 9e9} for c, (d, x) in bithumb.items() for i in range(3)]
    pl.DataFrame(rows).write_parquet(root / "free/bithumb/candles_1d.parquet")
    pl.DataFrame([{"ts_us": pit.us_of(date(2026, 12, 24)), "market": f"KRW-{c}", "name": c} for c in bithumb]
                 ).write_parquet(root / "free/bithumb/markets.parquet")
    pl.DataFrame([{"market": f"KRW-{c}", "day_us": pit.us_of(d) + i * U.DAY_US} for c, d in dict(upbit).items()
                  for i in range(3)], schema={"market": pl.Utf8, "day_us": pl.Int64}
                 ).write_parquet(root / "flow/upbit_krw_1d.parquet")
    pl.DataFrame({"day_us": [pit.us_of(date(2020, 1, 2))], "usdkrw": [RATE]}).write_parquet(root / "flow/fx_usdkrw.parquet")
    for sub, coins in (("hyperliquid", hl), ("kraken_futures", ())):
        p = root / "free/perps_all" / sub
        p.mkdir(parents=True)
        (p / "listings.json").write_text(json.dumps({c: {"base": c, "first_day": "2024-01-01", "last_day": None}
                                                     for c in coins}))


def test_every_exclusion_has_its_reason(tmp_path):
    ten = {c: (D, 10.0) for c in ("ALONE", "FAR", "NEARBEFORE", "NEARAFTER", "MET", "RON", "NOPERP", "YOUNG", "LATE",
                                  "DEAD", "REUSED", "USDT", "POL", "AI")}
    lake(tmp_path, {**ten, "PEPE": (D, 0.01), "HIGH": (D, 15.1), "LOW": (D, 6.6), "EDGE": (D, 14.9),
                    "AFTER": (date(2026, 6, 24), 10.0), "OLD": (date(2020, 12, 31), 10.0), "OLDER": (date(2020, 11, 1), 1.0)},
         {"FAR": D - timedelta(days=31), "NEARBEFORE": D - timedelta(days=30), "NEARAFTER": D + timedelta(days=30),
          "MET2": D}, hl=("ALONE",))
    for c in ("ALONE", "FAR", "NEARBEFORE", "NEARAFTER", "MET", "RONIN", "1000PEPE", "HIGH", "LOW", "EDGE", "AI"):
        perp(tmp_path, f"{c}USDT")
    perp(tmp_path, "YOUNGUSDT", first=D - timedelta(days=29))
    perp(tmp_path, "LATEUSDT", first=D + timedelta(days=1))
    perp(tmp_path, "DEADUSDT", volume=lambda d: 0.0 if d == D else 1.0)
    perp(tmp_path, "REUSEDUSDT", price=lambda d: 10.0 if d >= D else 2.0)
    r = {x["coin"]: x for x in F.table(tmp_path)}
    assert {k: v["reason"] for k, v in r.items() if v["status"] == "out"} == {
        "NEARBEFORE": "near an Upbit listing", "NEARAFTER": "near an Upbit listing", "MET": "near an Upbit listing",
        "NOPERP": "no perp", "YOUNG": "perp under 30 days old", "LATE": "perp under 30 days old",
        "DEAD": "perp dead or reused", "REUSED": "perp dead or reused", "USDT": "pegged", "POL": "renamed or migrated",
        "AI": "ticker clash", "HIGH": "ticker clash", "LOW": "ticker clash"}
    assert (r["AFTER"]["status"], r["OLD"]["status"]) == ("unread", "before") and "OLDER" not in r
    assert {k: v["perp"] for k, v in r.items() if v["status"] == "event"} == {
        "ALONE": "ALONEUSDT", "FAR": "FARUSDT", "RON": "RONINUSDT", "PEPE": "1000PEPEUSDT", "EDGE": "EDGEUSDT"}
    assert (r["ALONE"]["hyperliquid"], r["FAR"]["hyperliquid"]) == ("yes", "no")


def test_the_table_sees_nothing_after_d_and_holds_no_bithumb_number(tmp_path):
    got = []
    for i, (after, won) in enumerate(((10.0, 10.0), (90.0, 12.3456))):
        root = tmp_path / str(i)
        lake(root, {"X": (D, won)})
        perp(root, "XUSDT", price=lambda d, a=after: 10.0 if d <= D else a)
        got.append(F.table(root))
    assert got[0] == got[1] and got[0][0]["status"] == "event"
    assert not {"price_ratio", "close", "value_krw"} & set(F.COLS)


def _rows(nets, step=11, per_day=1):
    return [{"market": f"M{i:03d}", "day": str(date(2024, 1, 5) + timedelta(days=step * (i // per_day))), "net": x,
             "reachable": i % 2 == 0, "new": i % 3 > 0, "coin_px": x, "btc_px": 0.0, "f_coin": 0.0, "f_btc": 0.0, "cost": 0.0,
             "peak": 0.0, "why": "hold"} for i, x in enumerate(nets)]


def _fails(s, stress=0.01, control=0.0):
    return [r["rule"] for r in F.reading(s, stress, control)["rules"] if not r["pass"]]


def test_the_pass_rule_needs_all_seven():
    s = F.summary(_rows([0.05, 0.03] * 35))
    assert F.reading(s, 0.036, 0.0)["verdict"] == "pass"
    assert _fails(F.summary(_rows([0.05, 0.03] * 29 + [0.05]))) == ["at least 60 events"]
    assert _fails(F.summary(_rows([0.016, 0.013] * 35))) == ["mean net above 150 bps"]
    assert _fails(F.summary(_rows([0.09, 0.07] * 20 + [-0.02, -0.01] * 20))) == ["both halves above 0"]
    assert _fails(s, 0.0) == ["mean at 80 bps above 0"]
    assert _fails(s, control=0.041) == ["mean above the controls' mean"]
    assert F.reading(s, 0.036, 0.041)["verdict"] == "fail"


def test_events_of_one_day_count_as_one_in_t():
    nets = ([0.17] * 4 + [-0.09] * 4) * 10
    one, many = F.summary(_rows(nets)), F.summary(_rows(nets, per_day=4))
    assert one["mean"] == pytest.approx(many["mean"]) and one["t"] == pytest.approx(2 * many["t"], rel=0.03)
    assert one["t"] > 2 and "t with days clustered above 2" in _fails(many)


def test_the_hyperliquid_events_a_year():
    rows = [{"day": d, "reachable": h} for d, h in (("2023-12-31", True), ("2024-01-01", True), ("2025-05-05", True),
                                                    ("2025-05-06", False), ("2026-06-23", True))]
    a = F.a_year(rows)
    assert a["by_year"] == {"2023": 1, "2024": 1, "2025": 1, "2026": 1}
    assert a["rate"] == pytest.approx(3 / (905 / 365.25)) and a["to"] == "2026-06-23"


def test_no_control_near_a_listing_on_either_exchange(tmp_path):
    for s in ("BTC", "EVENT", "GOOD", "UPSOON", "BTSOON", "BTFAR", "RONIN", "MATIC"):
        perp(tmp_path, f"{s}USDT")
    upbit = [{"market": "KRW-UPSOON", "day": str(D + timedelta(days=30))}]
    ours = [{"coin": c, "day": str(d)} for c, d in (("EVENT", D), ("BTSOON", D + timedelta(days=30)), ("RON", D),
                                                    ("BTFAR", D - timedelta(days=31)), ("POL", D))]
    assert C.candidates(C.panel(tmp_path), D, F.near_days(tmp_path, upbit, ours)) == ["BTFARUSDT", "GOODUSDT"]


def _world(root):
    """Two events and seven controls; from the lockbox on every price is a thousand times higher."""
    late = date(2026, 6, 23)
    lake(root, {"X": (D, 11.2345), "Y": (late, 10.0), "LATER": (date(2026, 7, 9), 10.0)}, {"Y": date(2024, 1, 1)}, hl=("X",))
    lock = lambda f: lambda d: 1e4 if d > U.LAST_EXIT else f(d)  # noqa: E731
    first, last = date(2025, 1, 1), date(2026, 8, 31)
    perp(root, "XUSDT", first, last, lock(lambda d: 10.0 if d <= D else 8.0), rate=-0.001,
         high=lock(lambda d: 13.0 if d == D + timedelta(days=2) else 10.0))
    perp(root, "YUSDT", first, last, lock(lambda d: 10.0 if d <= late else 11.0))
    perp(root, "BTCUSDT", first, last, lock(lambda d: 100.0 if d < D + timedelta(days=7) else 105.0), rate=0.0001)
    for i in range(7):
        perp(root, f"C{i}USDT", first, last, lock(lambda d, i=i: 10.0 + 0.01 * i * (d.day % 2)), qv=1e6 * (1 + i))
    return F.table(root)


def test_the_trade_on_hand_built_bars_in_a_whole_run(tmp_path, reg, monkeypatch):
    ev = _world(tmp_path)
    seen, real = [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = F.run(root=tmp_path, events=ev, upbit=[])
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == "hand:bithumb_listing_fade:rule"
    x, y = (r["event"] for r in o["rows"])
    # short 10 to 8, BTC 100 to 105; 21 settlements after the entry close: two on the entry's price, the rest on 0.8
    f = -0.001 * (2 + 19 * 0.8)
    assert (x["exit"], x["coin_px"], x["btc_px"]) == (str(D + timedelta(days=7)), pytest.approx(0.2), pytest.approx(0.05))
    assert x["f_coin"] == pytest.approx(f) and x["f_btc"] == pytest.approx(-0.0001 * (20 + 1.05))
    assert x["net"] == pytest.approx(0.25 + f - 0.0001 * 21.05 - 0.004) and x["peak"] == pytest.approx(0.3)
    assert (x["new"], x["reachable"], y["new"], y["reachable"]) == (True, True, False, False)
    assert y["exit"] == "2026-06-30" and y["coin_px"] == pytest.approx(-0.1) and y["net"] < 0, "the lockbox is not read"
    s = o["summary"]
    assert s["mean"] == pytest.approx((x["net"] + y["net"]) / 2) and o["stress"]["mean"] == pytest.approx(s["mean"] - 0.004)
    assert o["reading"]["verdict"] == "fail" and (o["unread"], o["listings"], o["unpaid"]) == (1, 2, 0)
    assert all(len(r["a"]) == 5 and not {r["perp"], "BTCUSDT"} & {c["perp"] for c in r["a"]} for r in o["rows"])
    ctl = [sum(c["net"] for c in r["a"]) / 5 for r in o["rows"]]
    assert o["a"]["control"]["mean"] == pytest.approx(sum(ctl) / 2)
    assert o["a"]["diff"]["mean"] == pytest.approx(s["mean"] - sum(ctl) / 2)
    text = json.dumps(o)
    md = F.markdown(json.loads(text))
    assert "## Verdict: fail" in md and "| X | 2025-03-03 |" in md and chr(0x2014) not in md
    for leak in ("11.2345", str(11.2345 * RATE), "1.12345"):
        assert leak not in text + md, "Bithumb's price or a ratio to it"


def test_an_event_without_funding_stops_the_run(tmp_path):
    ev = _world(tmp_path)
    for p in (tmp_path / "hist/binance_um/funding/symbol=XUSDT").glob("*"):
        p.unlink()
    with pytest.raises(SystemExit, match="no funding"):
        F.run(register=False, root=tmp_path, events=ev, upbit=[])


def test_the_second_program_agrees_and_sees_a_wrong_number(tmp_path):
    ev = _world(tmp_path)
    o = json.loads(json.dumps(F.run(register=False, root=tmp_path, events=ev, upbit=[])))
    c = K.check(tmp_path, ev, o)
    assert c["same"] and c["worst"] < 1e-12 and (c["events"], c["controls"], c["misplaced"]) == (2, 10, [])
    o["rows"][0]["a"][2]["f_btc"] += 1e-6
    assert not K.check(tmp_path, ev, o)["same"]
    near = [{**e, "upbit_day": ""} if e["coin"] == "Y" else e for e in ev]
    assert K.check(tmp_path, near, o)["misplaced"] == ["Y"]
    with pytest.raises(SystemExit):
        K.check(tmp_path, ev[1:], o)


def test_the_committed_table_holds_the_registered_rule():
    rows = U.read_events(F.EVENTS)
    assert list(rows[0]) == F.COLS and [r["day"] for r in rows] == sorted(r["day"] for r in rows)
    for r in rows:
        assert r["status"] in ("event", "out", "before", "unread") and (r["reason"] == "") == (r["status"] == "event")
        if r["status"] == "event":
            assert "2021-01-01" <= r["day"] <= "2026-06-23" and int(r["age_days"]) >= U.MIN_AGE
            assert not r["upbit_day"] or abs((date.fromisoformat(r["upbit_day"]) - date.fromisoformat(r["day"])).days) > 30
        elif r["status"] == "unread":
            assert r["day"] > "2026-06-23" and not (r["perp"] or r["upbit_day"])


def test_the_committed_result_is_the_table_s_and_binance_s_only():
    o = json.loads((F.RESULTS / f"{F.NAME}.json").read_text(encoding="utf-8"))
    use = [r for r in U.read_events(F.EVENTS) if r["status"] == "event"]
    assert [(r["event"]["market"], r["event"]["day"], r["perp"]) for r in o["rows"]] == [
        (e["coin"], e["day"], e["perp"]) for e in use]
    assert set(o["rows"][0]) == {"event", "perp", "upbit_day", "candidates", "jump", "a"}
    assert set(o["rows"][0]["event"]) == {"market", "day", "exit", "why", "reachable", "coin_px", "btc_px", "f_coin",
                                          "f_btc", "cost", "net", "peak", "new", "unpaid"}
    again = F.reading(o["summary"], o["stress"]["mean"], o["a"]["control"]["mean"])
    assert again == o["reading"] and max(r["event"]["exit"] for r in o["rows"]) <= "2026-06-30"
