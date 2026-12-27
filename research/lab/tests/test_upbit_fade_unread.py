"""The Upbit fade's one look (results/upbit_fade_unread_prereg.md): the event table by the study's checks and the hand
decisions, blind after d and without a price ratio; the refusal to load anything after 2026-06-30 for returns without the
switch; every stop before the trial; a whole look on made up prices; the power against a simulation.

Run from research/lab:  python -m pytest tests/test_upbit_fade_unread.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import korea_volume_fade as V
from lab.experiments import upbit_fade_unread as N
from lab.experiments import upbit_listing_fade as U

HOUR, KRW = 3_600_000_000, 1300.0
D = date(2026, 9, 10)
A, Z = date(2026, 4, 1), date(2026, 12, 26)
ONE = timedelta(days=1)


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, coin, first=A, last=Z, price=lambda d: 10.0, volume=lambda d: 5.0, rate=0.0, skip=()):
    days = [d for i in range((last - first).days + 1) if (d := first + timedelta(days=i)) not in skip]
    close = [float(price(d)) for d in days]
    p, f = (root / "hist/binance_um" / k / f"symbol={coin}USDT" for k in ("klines_1d", "funding"))
    p.mkdir(parents=True), f.mkdir(parents=True)
    pl.DataFrame({"open_time_us": [pit.us_of(d) for d in days], "open": close, "high": close, "close": close,
                  "volume": [float(volume(d)) for d in days], "quote_volume": [1e6] * len(days)}).write_parquet(p / "a.parquet")
    ts = [pit.us_of(d) + h * HOUR + 3000 for d in days for h in (8, 16, 24)]            # stamped 3 ms late
    pl.DataFrame({"funding_time_us": ts, "funding_rate": [rate] * len(ts)}).write_parquet(f / "a.parquet")


def lake(root, markets, hl=()):
    """markets: {Upbit's ticker: (d, Upbit's close in USD)}; the study's rows of them come back."""
    (root / "flow").mkdir(parents=True)
    pl.DataFrame([{"market": f"KRW-{c}", "day_us": pit.us_of(d) + i * U.DAY_US, "close": px * KRW}
                  for c, (d, px) in markets.items() for i in range(2)]).write_parquet(root / "flow/upbit_krw_1d.parquet")
    pl.DataFrame({"day_us": [pit.us_of(A)], "usdkrw": [KRW]}).write_parquet(root / "flow/fx_usdkrw.parquet")
    for sub in ("hyperliquid", "kraken_futures"):
        (root / "free/perps_all" / sub).mkdir(parents=True)
        (root / "free/perps_all" / sub / "listings.json").write_text(json.dumps(
            {c: {"base": c, "first_day": "2026-01-01", "last_day": None} for c in hl} if sub == "hyperliquid" else {}))
    return [{**dict.fromkeys(U.COLS, ""), "market": f"KRW-{c}", "day": str(d), "status": "unread"}
            for c, (d, _) in markets.items()]


def test_the_table_has_every_reason_and_no_ratio(tmp_path):
    hole = {D - timedelta(days=5)}
    study = lake(tmp_path, {c: (D, 10.0) for c in ("GOOD", "RLUSD", "META2", "MEME2", "AI", "NONE", "YOUNG", "DEAD",
                                                   "JUMP", "WAITS", "BOTH")} | {"CLASH": (D, 16.0)}, hl=("GOOD", "MEME", "AI"))
    perp(tmp_path, "BTC", skip=hole)
    for c in ("GOOD", "META", "MEME", "AIGENSYN", "CLASH"):
        perp(tmp_path, c)
    perp(tmp_path, "AI", volume=lambda d: 0.0)
    perp(tmp_path, "YOUNG", first=D - timedelta(days=29))
    perp(tmp_path, "DEAD", volume=lambda d: 0.0 if d == D else 1.0)
    perp(tmp_path, "JUMP", price=lambda d: 10.0 if d >= D else 2.0)
    perp(tmp_path, "WAITS", skip=hole)
    perp(tmp_path, "BOTH", skip=hole, volume=lambda d: 0.0 if d == D else 1.0)
    rows = N.table(tmp_path, study)
    r = {x["market"][4:]: x for x in rows}
    ok = "eligible, every check passed"
    assert {k: (v["status"], v["reason"]) for k, v in r.items()} == {
        "GOOD": ("event", ok), "RLUSD": ("out", "pegged"), "META2": ("out", "no perp"), "MEME2": ("event", ok),
        "AI": ("event", ok), "NONE": ("out", "no perp"), "YOUNG": ("out", "perp under 30 days old"),
        "DEAD": ("out", "perp dead or reused"), "JUMP": ("out", "perp dead or reused"), "CLASH": ("out", "ticker clash"),
        "WAITS": ("waits", "undecided, the store lacks days for every perp"), "BOTH": ("out", "perp dead or reused")}
    assert (r["MEME2"]["perp"], r["AI"]["perp"]) == ("MEMEUSDT", "AIGENSYNUSDT")
    assert (r["GOOD"]["clash_check"], r["CLASH"]["clash_check"], r["DEAD"]["clash_check"]) == ("pass", "fail", "")
    assert (r["MEME2"]["hyperliquid"], r["AI"]["hyperliquid"], r["CLASH"]["hyperliquid"]) == ("yes", "no", "no")
    assert r["JUMP"]["note"] == f"an open more than 1.5 times from the close before it on {D}"
    assert str(min(hole)) in r["WAITS"]["note"] and all(list(x) == N.COLS for x in rows)


def test_the_table_never_looks_past_d(tmp_path):
    out = []
    for k, after in enumerate((10.0, 90.0)):
        study = lake(tmp_path / str(k), {"X": (D, 10.0)})
        for c in ("X", "BTC"):
            perp(tmp_path / str(k), c, price=lambda d, after=after: 10.0 if d <= D else after)
        out.append(N.table(tmp_path / str(k), study))
    assert out[0] == out[1] and out[0][0]["status"] == "event"


def test_a_moved_listing_day_stops_the_table(tmp_path):
    study = lake(tmp_path, {"X": (D, 10.0)})
    with pytest.raises(SystemExit, match="KRW-X"):
        N.table(tmp_path, [{**study[0], "day": str(D + ONE)}])


# ---------------------------------------------------------------- the look

def world(root, n=22, fall=0.9, **btc):
    """n unread events every four days, each falling after d, eight quiet perps, one event of the study."""
    days = [date(2026, 12, 17) - timedelta(days=4 * i) for i in range(n)]
    study = lake(root, {f"E{i}X": (d, 10.0) for i, d in enumerate(days)}, hl=[f"E{i}X" for i in range(5)])
    # a day after the last exit everything is worth a thousand times more
    for i, d in enumerate(days):
        perp(root, f"E{i}X", rate=0.0001, price=lambda x, d=d, i=i: 1e4 if x > N.LAST_EXIT else
             10.0 if x <= d else 10.0 * (fall + 0.01 * (i % 3 - 1)))
    for i in range(8):
        perp(root, f"K{i}X", price=lambda x: 1e4 if x > N.LAST_EXIT else 10.0)
    perp(root, "WMT")                                                                   # a stock's perp: no control
    perp(root, "BTC", **{"price": lambda x: 1e9 if x > N.LAST_EXIT else 100.0, **btc})
    old = {**study[0], "market": "KRW-OLD", "day": "2026-05-20", "status": "event", "perp": "OLDUSDT", "hyperliquid": "no",
           "kraken": "no"}
    perp(root, "OLD", price=lambda x: 10.0 if x <= date(2026, 5, 20) else 9.0)
    stored = [U.trade(old, *((U.bars(root, s), U.funding(root, s)) for s in ("OLDUSDT", "BTCUSDT")))]
    study.append(old)
    return {"root": root, "study": study, "events": N.table(root, study), "stored": stored, "done": root / "look.json"}


def test_without_the_switch_nothing_after_june_is_loaded(tmp_path, reg, monkeypatch):
    w = world(tmp_path)
    assert U.bars(tmp_path, "E0XUSDT")["day"].max() == U.LAST_EXIT == date(2026, 6, 30)
    assert max(t for t, _ in U.funding(tmp_path, "E0XUSDT")) < U.CUT_US
    x = (U.bars(tmp_path, "E0XUSDT"), U.funding(tmp_path, "E0XUSDT"))
    with pytest.raises(SystemExit, match="exits after"):
        U.trade({**w["events"][0], "kraken": ""}, x, x)                                 # the study's own door stays shut
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    monkeypatch.setattr(pl, "read_parquet", lambda *a, **k: pytest.fail("a file was read"))
    monkeypatch.setattr(pl, "scan_parquet", lambda *a, **k: pytest.fail("a file was read"))
    monkeypatch.setattr(N, "LOOK", tmp_path / "look.json")
    for f in (lambda: N.panel(tmp_path), lambda: N.run(**w), lambda: N.main([]), lambda: N.main(["--no-register"])):
        with pytest.raises(SystemExit, match="refused"):
            f()
    assert not reg.exists() and not (tmp_path / "look.json").exists()


def test_every_stop_comes_before_the_trial(tmp_path, reg, monkeypatch):
    w = world(tmp_path / "a")
    monkeypatch.setattr(U, "trade", lambda *a, _t=U.trade, **k: pytest.fail("a return") if k.get("last") else _t(*a, **k))

    def stops(match, **k):
        with pytest.raises(SystemExit, match=match):
            N.run(look=True, **{**w, **k})
        assert not reg.exists()
    stops("too few: 19", **{k: v for k, v in world(tmp_path / "b", n=19).items()})
    stops("not the store's", events=[{**w["events"][0], "day": "2026-12-16"}, *w["events"][1:]])
    stops("differ from the stored", stored=[{**w["stored"][0], "net": 0.5}])
    stops("the store lacks", **world(tmp_path / "c", skip={date(2026, 12, 1)}))
    inside = world(tmp_path / "d")
    for f in (tmp_path / "d/hist/binance_um/klines_1d/symbol=E3XUSDT").glob("*.parquet"):
        pl.read_parquet(f).filter(pl.col("open_time_us") != pit.us_of(date(2026, 12, 8))).write_parquet(f)
    stops("inside KRW-E3X's hold", **inside)
    w["done"].write_text("{}")
    stops("no second")


def test_a_whole_look_registers_first_and_reads_no_later_day(tmp_path, reg, monkeypatch):
    w, seen, real = world(tmp_path), [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: (k.get("last") and seen.append(len(metrics.read_registry(reg))))
                        or real(*a, **k))
    o = N.run(look=True, **w)
    assert [json.loads(x)["id"] for x in reg.read_text().splitlines()][-1] == "hand:upbit_fade_unread:look"
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    s = o["summary"]
    # 21 settlements a hold, the one at 24:00 of the last exit too: two on the entry's price, 19 on the fallen one
    f = 0.0001 * (2 + 19 * 0.9)
    assert s["events"] == 22 and s["mean"] == pytest.approx(0.1 + f - U.COST, abs=2e-3) and o["reading"]["verdict"] == "pass"
    last = next(r["event"] for r in o["rows"] if r["event"]["day"] == "2026-12-17")
    assert last["exit"] == "2026-12-24" and last["f_coin"] == pytest.approx(0.0001 * (2 + 19 * 0.89))
    assert o["unpaid"] == 0 and s["reachable"]["events"] == 5 and s["t"] == pytest.approx(V.clustered_t([r["event"] for r in o["rows"]]))
    used = {c["perp"] for r in o["rows"] for c in r["a"]}
    assert "WMTUSDT" not in used and used <= {f"K{i}XUSDT" for i in range(8)} | {f"E{i}XUSDT" for i in range(22)} | {"OLDUSDT"}
    pw = [{"set": "all eligible", "events": 22, "days": 22, "effect": "full", "mean": 631.0, "together": 0.3, "sim": 0.3,
           "apart": 0.3, "sim_apart": 0.3, "real": 0.3, "needed": 81}]
    md = N.markdown(w["events"], pw, json.loads(json.dumps(o)))
    assert "## The look: pass" in md and "KRW-E21X" in md and chr(0x2014) not in md
    assert "Not made" in N.markdown(w["events"], pw)


def test_the_bar_is_the_clustered_t_alone():
    assert N.reading({"t": 2.01, "mean": 0.001})["verdict"] == "pass"
    assert [N.reading({"t": t, "mean": 0.09})["verdict"] for t in (2.0, -3.0, None)] == ["fail"] * 3


# ---------------------------------------------------------------- the power

def test_the_samples_t_is_the_studys():
    m, x = [1, 3, 1, 2], np.random.default_rng(1).normal(1, 2, 7)
    day = np.repeat(np.arange(4), m)
    s = np.array([[x[day == i].sum() for i in range(4)]])
    assert N.clustered(s, m)[0] == pytest.approx(V.clustered_t([{"day": str(d), "net": v} for d, v in zip(day, x)]))


@pytest.mark.parametrize("mu", [631.0, 315.5, 0.0])
def test_the_power_agrees_with_the_simulation(mu):
    m = [1] * 21 + [2] * 2
    for together in (True, False):
        assert N.chance(mu, 1988.0, m, together) == pytest.approx(N.simulated(mu, 1988.0, m, together), abs=0.015)
    assert N.chance(mu, 1988.0, m) <= N.chance(mu, 1988.0, m, False) + 1e-12
    # the study itself: 95 events of the full effect pass nearly always
    assert N.chance(631.0, 1988.0, [1] * 95) > 0.8 and N.chance(631.0, 1988.0, [1] * N.needed(631.0, 1988.0)) >= 0.8


def test_the_power_uses_the_published_numbers():
    for k, x in N.published().items():
        assert (round(x.mean()), round(x.std(ddof=1))) == N.SETS[k]


def test_the_committed_table_is_the_studys_53():
    rows, study = U.read_events(N.EVENTS), [r for r in U.read_events() if r["status"] == "unread"]
    assert [(r["market"], r["day"]) for r in rows] == [(r["market"], r["day"]) for r in study] and len(rows) == 53
    assert list(rows[0]) == N.COLS and max(r["day"] for r in rows) == str(N.LAST_EXIT - timedelta(days=U.HOLD))
    for r in rows:
        assert r["status"] in ("event", "out", "waits") and r["reason"] and r["hyperliquid"] in ("yes", "no")
        assert r["clash_check"] == "pass" if r["status"] == "event" else r["clash_check"] in ("", "fail")
        assert "opens at" not in r["note"] and (r["status"] != "event" or int(r["age_days"]) >= U.MIN_AGE)
