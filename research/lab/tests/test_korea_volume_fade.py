"""Fading a Korean turnover spike (results/korea_volume_fade_prereg.md): the limits of an event at their edges and each
reason to leave one out, that events see nothing after d, who may be a control and the nearest five, the t clustered by
day, the pass rule, the overlap, and a whole run that registers first and never reads the lockbox.

Run from research/lab:  python -m pytest tests/test_korea_volume_fade.py
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import korea_volume_fade as K
from lab.experiments import upbit_fade_control as C
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=70), D + timedelta(days=25)
RATE = 1000.0                                   # KRW per USD


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def span(a, z):
    return [a + timedelta(days=i) for i in range((z - a).days + 1)]


def perp(root, symbol, first=A, last=Z, price=lambda d: 10.0, qv=lambda d: 1e7, volume=lambda d: 5.0, rate=0.0):
    days = span(first, last)
    close, t = [float(price(d)) for d in days], [pit.us_of(d) for d in days]
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": t, "open": close, "high": close, "close": close, "volume": [float(volume(d)) for d in days],
                  "quote_volume": [float(qv(d)) for d in days]}).write_parquet(p / "x.parquet")
    f = root / "hist/binance_um/funding" / f"symbol={symbol}"
    f.mkdir(parents=True)
    ts = [x + h * C.HOUR_US + 3000 for x in t for h in (8, 16, 24)]
    pl.DataFrame({"funding_time_us": ts, "funding_rate": [rate] * len(ts)}).write_parquet(f / "x.parquet")


def up(d):
    """A coin that gains 20 % on D and keeps it."""
    return 12.0 if d >= D else 10.0


def flow(root, markets):
    """markets: {coin: (first, last, won turnover by day, close in USD by day)}."""
    rows = [{"market": f"KRW-{c}", "day_us": pit.us_of(d), "value_krw": float(v(d)), "close": float(p(d)) * RATE}
            for c, (a, z, v, p) in markets.items() for d in span(a, z)]
    (root / "flow").mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows).write_parquet(root / "flow/upbit_krw_1d.parquet")
    pl.DataFrame({"day_us": [pit.us_of(date(2020, 1, 1))], "usdkrw": [RATE]}).write_parquet(root / "flow/fx_usdkrw.parquet")
    for v in ("hyperliquid", "kraken_futures"):
        p = root / "free/perps_all" / v
        p.mkdir(parents=True, exist_ok=True)
        live = {"x": {"base": "GOOD", "first_day": "2024-01-01", "last_day": None}} if v == "hyperliquid" else {}
        (p / "listings.json").write_text(json.dumps(live))


def spike(d):
    return 6e9 if d == D else 1.2e9


def test_the_limits_on_won_turnover_at_their_edges():
    won = lambda v, first=A: {d: (float(v(d)), 1.0) for d in span(first, Z)}  # noqa: E731
    days = lambda *a: [d for d, _ in K.spikes(won(*a))]  # noqa: E731
    assert days(spike) == [D], "5 times the median counts"
    assert days(lambda d: 5.99e9 if d == D else 1.2e9) == []
    assert days(lambda d: 5e9 if d == D else 1e8) == [D] and days(lambda d: 4.99e9 if d == D else 1e8) == []
    assert days(spike, D - timedelta(days=60)) == [D] and days(spike, D - timedelta(days=59)) == []
    late = {d: (6e9 if d >= K.LAST_D else 1.0, 1.0) for d in span(date(2026, 1, 1), U.LAST_EXIT)}
    assert [d for d, _ in K.spikes(late)] == [date(2026, 6, 23)], "the exit lies before the lockbox"


def test_who_is_an_event_and_why_not(tmp_path):
    M = {"BTC": (A, Z, spike, up)}
    perp(tmp_path, "BTCUSDT", price=lambda d: 100.0)

    def coin(name, v=spike, p=up, symbol=None, usd=None, **k):
        perp(tmp_path, symbol or f"{name}USDT", price=p, **k)
        M[name] = (A, Z, v, usd or p)
    coin("GOOD")
    coin("EDGE", qv=lambda d: 1.2e7)                                            # a share of exactly 0.5
    coin("THIN", qv=lambda d: 1.21e7)
    coin("FLAT", p=lambda d: 10.9 if d >= D else 10.0)
    coin("NEW", first=D - timedelta(days=29))
    coin("PEPE", symbol="1000PEPEUSDT", usd=lambda d: up(d) / 1000)
    coin("CLASH", usd=lambda d: 7.0)
    coin("DEAD", volume=lambda d: 0.0 if d == D - timedelta(days=9) else 1.0)
    coin("REUSED", p=lambda d: 12.0 if d >= D else (10.0 if d > D - timedelta(days=9) else 2.0))
    coin("USDS")
    coin("POL")
    again = {D, D + timedelta(days=14), D + timedelta(days=15)}
    coin("TWICE", v=lambda d: 6e9 if d in again else 1e9, p=lambda d: 10 * 1.2 ** sum(d >= x for x in again))
    M["NOPERP"] = (A, Z, spike, up)
    flow(tmp_path, M)
    rows = K.table(tmp_path)
    ev = [(r["market"][4:], r["day"]) for r in rows if r["status"] == "event"]
    assert ev == [("EDGE", str(D)), ("GOOD", str(D)), ("PEPE", str(D)), ("TWICE", str(D)), ("TWICE", str(D + timedelta(days=15)))]
    assert {r["market"][4:]: r["reason"].split(":")[0] for r in rows if r["status"] == "out"} == {
        "CLASH": "ticker clash", "DEAD": "perp dead or reused", "REUSED": "perp dead or reused", "USDS": "pegged",
        "POL": "renamed or migrated", "TWICE": "within 14 days of an event"}
    good = next(r for r in rows if r["market"] == "KRW-GOOD")
    assert (good["share"], good["times"], good["gain"], good["hyperliquid"], good["kraken"]) == ("0.60", "5.0", "0.2000", "yes", "no")


def test_an_event_sees_nothing_after_its_day(tmp_path):
    out = []
    for k, after in enumerate((1.0, 40.0)):
        root = tmp_path / str(k)
        late = lambda x, a=after: lambda d: x(d) * (a if d > D else 1.0)  # noqa: E731
        perp(root, "BTCUSDT", price=late(lambda d: 100.0))
        perp(root, "GOODUSDT", price=late(up), qv=late(lambda d: 1e7), volume=late(lambda d: 1.0))
        flow(root, {"GOOD": (A, Z, late(spike), late(up))})
        out.append([r for r in K.table(root) if r["day"] <= str(D)])
    assert out[0] == out[1] and len(out[0]) == 1


def test_who_may_be_a_control(tmp_path):
    perp(tmp_path, "BTCUSDT", price=lambda d: 100.0)
    for s in ("UNLISTED", "LOW", "MID", "CLASH", "MATIC", "SOON", "TSLA"):
        perp(tmp_path, f"{s}USDT", price=up)
    perp(tmp_path, "FLATUSDT", price=lambda d: 10.9 if d >= D else 10.0)
    perp(tmp_path, "YOUNGUSDT", price=up, first=D - timedelta(days=29))
    share = lambda x: lambda d: x * 1e7 * RATE  # noqa: E731
    flow(tmp_path, {"LOW": (A, Z, share(0.099), up), "MID": (A, Z, share(0.1), up), "CLASH": (A, Z, share(0.01), lambda d: 1.0),
                    "POL": (A, Z, share(0.3), up), "UNLISTED": (D + timedelta(days=1), Z, share(0.9), up)})
    P = C.panel(tmp_path)
    got = K.pool(tmp_path, P, [(D + timedelta(days=30), {"SOONUSDT"})], K.upbit(tmp_path), K.rates(tmp_path))
    assert list(got) == [(2025, 0)]
    assert [(c["perp"], c["day"], c["listed"]) for c in got[2025, 0]] == [("LOWUSDT", D, True), ("UNLISTEDUSDT", D, False)]
    assert got[2025, 0][0]["gain"] == pytest.approx(0.2)


def test_the_nearest_five_one_a_coin():
    c = lambda s, day, g: {"perp": s, "day": date(2025, 1, day), "gain": g}  # noqa: E731
    cands = [c("OWN", 1, 0.2), c("AA", 5, 0.21), c("AA", 6, 0.2), c("BB", 9, 0.25), c("CC", 8, 0.25), c("DD", 1, 0.5),
             c("EE", 1, 0.4), c("FF", 1, 0.9)]
    got = K.nearest(cands, "OWN", 0.2)
    assert [(x["perp"], x["day"].day) for x in got] == [("AA", 6), ("CC", 8), ("BB", 9), ("EE", 1), ("DD", 1)]
    assert len(K.nearest(cands[:4], "OWN", 0.2)) == 2


def row(i, net, day=None, market=None):
    return {"market": market or f"M{i:03d}", "day": str(day or date(2024, 1, 5) + timedelta(days=5 * i)), "net": net,
            "reachable": i % 2 == 0, "peak": 0.0, "why": "hold", **dict.fromkeys(K.PARTS, 0.0)}


def test_the_t_counts_a_day_once():
    x = [0.03, -0.01, 0.05, 0.02]
    alone = [row(i, v) for i, v in enumerate(x)]
    assert K.clustered_t(alone) == pytest.approx(U.brief(alone)["t"]), "one event a day: the plain t"
    twins = [row(i, v) for i, v in enumerate(x) for _ in range(3)]
    assert K.clustered_t(twins) == pytest.approx(K.clustered_t(alone)) and U.brief(twins)["t"] > 1.5 * K.clustered_t(alone)
    assert K.clustered_t(twins[:3]) is None and K.brief([]) == {"events": 0}
    mixed = [row(0, 0.04), row(0, 0.02), row(1, -0.03)]
    e = np.array([0.03 + 0.01 - 0.0 - 0.0, -0.04])                              # mean 0.01: day sums of 0.04 and -0.04
    assert K.clustered_t(mixed) == pytest.approx(0.01 / (math.sqrt(2 * (e ** 2).sum()) / 3))


def test_the_pass_rule_needs_all_seven():
    s = lambda x: K.summary([row(i, v) for i, v in enumerate(x)])  # noqa: E731
    ok = s([0.03, 0.01] * 100)
    read = lambda a, stress=0.01, diff=ok: [r["rule"] for r in K.reading(a, stress, diff)["rules"] if not r["pass"]]  # noqa: E731
    assert read(ok) == [] and K.reading(ok, 0.01, ok)["verdict"] == "pass"
    assert read(s([0.03, 0.01] * 99)) == ["at least 200 events"]
    assert read(s([0.011, 0.009] * 100)) == ["mean net above 100 bps"], "exactly 100 bps is not above"
    assert "t with days clustered above 3" in read(s([0.33, -0.27] * 100))
    assert read(s([0.06, 0.05] * 50 + [-0.01, -0.02] * 50)) == ["both halves above 0"]
    assert read(ok, stress=0.0) == ["mean at 80 bps above 0"]
    last = ["event minus control above 0, its bootstrap bound too"]
    assert read(ok, diff={"mean": 0.01, "boot5": -0.001}) == last == read(ok, diff={"mean": -0.01, "boot5": 0.001})
    assert K.reading(ok, 0.0, ok)["verdict"] == "fail"


def test_the_overlap_with_the_listing_events():
    rows = [row(0, 0.1, D, "KRW-A"), row(1, 0.2, D + timedelta(days=6), "KRW-B"), row(2, 0.4, D + timedelta(days=7), "KRW-C")]
    o = K.overlap(rows, [{"market": "KRW-A", "day": str(D - timedelta(days=200))}, {"market": "KRW-X", "day": str(D)}])
    assert (o["same_coin"], o["same_time"], o["identical"]) == (1, 2, 0)
    assert o["other_coins"]["mean"] == pytest.approx(0.3) and o["other_times"]["mean"] == pytest.approx(0.4)


def world(root):
    """Two coins with a Korean spike fall by 20 %, six without by 5 %; in July 2026 everything is worth 1e4."""
    first, last = date(2026, 1, 1), date(2026, 8, 31)
    ds = [date(2026, 4, 6), date(2026, 6, 23)]
    end = lambda d, p: 1e4 if d > U.LAST_EXIT else p  # noqa: E731
    perp(root, "BTCUSDT", first, last, price=lambda d: end(d, 100.0))
    fade = lambda x, k, g=1.2: lambda d: end(d, 10.0 if d < x else 10 * g * (k if d > x else 1.0))  # noqa: E731
    for i, x in enumerate(ds):
        perp(root, f"E{i}XUSDT", first, last, price=fade(x, 0.8))
    for i in range(6):
        perp(root, f"C{i}XUSDT", first, last, price=fade(date(2026, 5, 4 + i), 0.95, 1.2 + 0.01 * i))
    flow(root, {f"E{i}X": (first, last, lambda d, x=x: 6e9 if d == x else 1e9, fade(x, 0.8)) for i, x in enumerate(ds)})
    return ds


def test_a_whole_run_registers_first_and_reads_no_lockbox(tmp_path, reg, monkeypatch):
    ds = world(tmp_path)
    events = K.table(tmp_path)
    assert [(r["status"], r["day"]) for r in events] == [("event", str(d)) for d in ds]
    seen, real = [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = K.run(root=tmp_path, events=events, listings=[])
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == "hand:korea_volume_fade:rule"
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    assert o["summary"]["mean"] == pytest.approx(0.2 - U.COST) and o["stress"]["mean"] == pytest.approx(0.2 - U.STRESS)
    assert o["control"]["mean"] == pytest.approx(0.05 - U.COST) and o["diff"]["mean"] == pytest.approx(0.15)
    assert [[c["perp"] for c in r["control"]] for r in o["rows"]] == [[f"C{i}XUSDT" for i in range(5)]] * 2
    assert o["match"]["distinct"] == 5 and max(x["last"] for x in C.panel(tmp_path).values()) == U.LAST_EXIT
    md = K.markdown(json.loads(json.dumps(o)))
    assert "## Verdict: fail" in md and "| at least 200 events | no |" in md and chr(0x2014) not in md


def test_a_run_without_five_controls_stops(tmp_path):
    world(tmp_path)
    events = K.table(tmp_path)
    for s in ("C0XUSDT", "C1XUSDT"):
        (tmp_path / "hist/binance_um/klines_1d" / f"symbol={s}" / "x.parquet").unlink()
    with pytest.raises(SystemExit, match="fewer than 5 controls"):
        K.run(root=tmp_path, events=events, listings=[])


def test_the_committed_table_and_the_registered_limits():
    rows = U.read_events(K.EVENTS)
    use = [r for r in rows if r["status"] == "event"]
    assert len(use) == 385 and all(r["reason"] for r in rows if r["status"] != "event")
    assert min(r["day"] for r in use) >= "2021-01-01" and max(r["day"] for r in use) <= "2026-06-23"
    assert not {(r["market"], r["day"]) for r in use} & {(r["market"], r["day"]) for r in U.read_events()}
    assert not {r["perp"] for r in use} & C.NEVER
    assert (K.MIN_LISTED, K.MIN_WON, K.TIMES, K.SHARE, K.GAIN, K.APART, K.LOW, K.K) == (60, 5e9, 5.0, 0.5, 0.10, 14, 0.1, 5)
    assert (U.HOLD, U.COST, U.STRESS, U.MIN_AGE, K.BAR) == (7, 0.0040, 0.0080, 30, {"events": 200, "mean": 0.0100, "t": 3.0})
