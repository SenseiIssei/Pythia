"""stinkbid_hedge (results/stinkbid_hedge_prereg.md) on made-up minutes: the short's two delays, BTC left alone, a gap in BTC's
minutes, the cut, fees and funding, the account without a short equal to stinkbid_capital's and one by hand with it, the split,
the leak check with a planted look ahead, each bar at its edge, the second program. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_stinkbid_hedge.py
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
import pytest

from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_hedge as t
from lab.experiments import stinkbid_hedge_check as second
from lab.experiments import stinkbid_s1 as s1

LO, M = t.LO, s1.MIN_US


def flat(hours: int = 24, lows: dict | None = None, highs: dict | None = None, closes: dict | None = None, start: int = LO) -> dict:
    """A coin closing at 100 but for single minutes; the highs stay under every target unless given."""
    n = hours * 60
    m = {"t": start + np.arange(n, dtype=np.int64) * M, "h": np.full(n, 90.0), "l": np.full(n, 100.0), "c": np.full(n, 100.0)}
    for y, d in (("l", lows), ("h", highs), ("c", closes)):
        for i, v in (d or {}).items():
            m[y][i] = v
    return m


def wild(seed: int, n: int = 24 * 60 * 12, sd: float = 0.004) -> dict:
    """Minutes that fall and jump enough for many fills, with gaps."""
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, sd, n)))
    m = {"t": LO + np.arange(n, dtype=np.int64) * M, "h": c * (1 + r.random(n) * 0.004), "l": c * (1 - r.random(n) * 0.004), "c": c}
    keep = r.random(n) > 0.02
    keep[0] = keep[-1] = True
    return {x: v[keep] for x, v in m.items()}


def ready(ms: dict, rates: dict | None = None, last: int | None = None) -> list[dict]:
    fs = s1.run_all(ms)
    for c, m in ms.items():
        k.paths(m, [f for f in fs if f["coin"] == c], LO)
    fs.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    t.hedge(fs, ms["BTC"], rates or {}, last or max(int(m["t"][-1]) for m in ms.values()))
    return fs


def one(btc: dict, **kw) -> dict:
    """ETH fills at 95 in minute 70 at 4 % and leaves at +3 % in minute 80."""
    fs = ready({"BTC": btc, "ETH": flat(lows={70: 95.0}, highs={80: 105.0})}, **kw)
    assert [(f["coin"], f["a"], f["b"], f["how"]) for f in fs] == [("ETH", 70, 80, "tp")]
    return fs[0]


def test_numbers_are_the_preregistered():
    assert (t.DELAY, t.SIDE, t.COST, t.JUDGED) == (1, pytest.approx(6.5e-4), pytest.approx(0.002), 2)
    assert (t.MIN_NET_BPS, t.MIN_T, t.MAX_DD, t.MARKS) == (30.0, 3.0, 0.45, ("highs", "closes"))
    assert t.TRIAL["id"] == "hand:stinkbid_hedge:rule" and t.TRIAL["n"] == 1 and t.TRIAL["sharpe"] is None
    assert [s1._day(a) for a, _ in t.PARTS] == ["2022-12-01", "2023-10-24", "2024-09-15", "2025-08-08"] and s1._day(t.END) == "2026-07-01"


def test_the_short_runs_from_the_minute_after_the_fill_to_the_one_after_the_exit():
    s = one(flat(closes={70: 1.0, 71: 98.0, 72: 1.0, 80: 1.0, 81: 99.0, 82: 1.0}))["short"]
    assert (s["ha"], s["hb"], s["p0"], s["p1"]) == (71, 81, 98.0, 99.0) and len(s["highs"]) == len(s["closes"]) == 11
    assert s["gross"] == pytest.approx(1 - 99 / 98) and s["fee_in"] == t.SIDE and s["fee_out"] == pytest.approx(t.SIDE * 99 / 98)


def test_btcs_own_bids_stay_unhedged():
    fs = ready({"BTC": flat(lows={70: 95.0}), "ETH": flat(lows={70: 95.0})})
    assert [(f["coin"], "short" in f) for f in fs] == [("BTC", False), ("ETH", True)]
    free, hedged = (t.nets(fs, h) for h in (False, True))
    assert free[0]["net"] == hedged[0]["net"] == pytest.approx(fs[0]["gross"] - 0.002)
    assert hedged[1]["net"] == pytest.approx(free[1]["net"] - 2 * t.SIDE)          # BTC flat: only the fees


def test_a_minute_btc_lacks_takes_its_last_close():
    btc = flat(closes={70: 97.0, 80: 96.0}, highs={71: 500.0})
    keep = np.ones(len(btc["t"]), dtype=bool)
    keep[[71, 81]] = False
    s = one({x: v[keep] for x, v in btc.items()})["short"]
    assert (s["p0"], s["p1"]) == (97.0, 96.0) and s["highs"][0] == 1.0


def test_the_cut_closes_the_short_with_the_bid():
    ms = {"BTC": flat(3, closes={176: 90.0, 179: 99.0}), "ETH": flat(3, lows={175: 95.0}), "SOL": flat(3, lows={179: 95.0})}
    eth, sol = ready(ms)
    assert eth["how"] == "end" and (eth["short"]["ha"], eth["short"]["hb"], eth["short"]["p1"]) == (176, 179, 99.0)
    assert (sol["short"]["ha"], sol["short"]["hb"], sol["short"]["gross"]) == (179, 179, 0.0)


def test_funding_is_received_at_the_settlements_of_the_hold_only():
    h = s1.HOUR_US
    late = s1._us("2024-01-10") - LO                                               # hourly settlements
    ms = {c: {**m, "t": m["t"] + late} for c, m in (("BTC", flat(closes={179: 110.0})), ("ETH", flat(lows={118: 95.0}, highs={200: 105.0})))}
    fs = s1.run_all(ms)
    r = {LO + late + i * h: 0.001 * 10 ** (i % 2) for i in range(24)}               # 1 h: 0.01, 2 h: 0.001, 3 h: 0.01, 4 h: 0.001
    t.hedge(fs, ms["BTC"], r, int(ms["BTC"]["t"][-1]))
    s = fs[0]["short"]                                                              # open 119 to 201: 02:00 and 03:00
    assert s["fund"] == pytest.approx(0.001 * 1.0 + 0.01 * 1.1) and s["known"]
    f = one(flat())
    assert f["short"]["fund"] == 0.0 and not f["short"]["known"]
    net = t.short_net(fs[0])
    assert net == pytest.approx(s["gross"] + s["fund"] - s["fee_in"] - s["fee_out"])


def test_saving_counts_only_shorts_that_open_and_close_in_one_minute():
    a = {"short": {"open_t": 0, "close_t": 5 * M, "p0": 100.0, "p1": 110.0}}
    b = {"short": {"open_t": 5 * M, "close_t": 9 * M, "p0": 100.0, "p1": 100.0}}
    assert t.saving([a, b, {}]) == pytest.approx(t.SIDE * 2) and t.saving([a]) == 0.0


def test_leak_check_passes_and_a_short_at_the_next_minutes_close_is_red(monkeypatch):
    start = t.cap.LEAK[0]
    r = np.random.default_rng(3)
    ms = {c: flat(72, lows={600 + i: 85.0, 3480 + i: 85.0}, start=start) for i, c in enumerate(k.COINS[:4])}
    ms["BTC"]["c"] = 100 + r.random(len(ms["BTC"]["c"]))
    ok = t.leak(ms)
    assert ok["ok"] and ok["decisions"]["short"] == ok["decisions"]["cover"] > 6 and ok["runs"] > 20
    real = t.close_at
    monkeypatch.setattr(t, "close_at", lambda btc, at: real(btc, np.asarray(at) + M))
    assert not t.leak(ms)["ok"]
    with pytest.raises(SystemExit, match="no short"):
        t.leak({c: flat(48, start=start) for c in k.COINS[:3]})


def test_the_account_without_a_short_is_stinkbid_capitals():
    n = 24 * 60 * 40
    ms = {c: wild(i, n) for i, c in enumerate(k.COINS[:12])}
    for m in ms.values():
        m["l"][20_000:20_003] *= 0.5                                                # a crash that liquidates
    fs = ready(ms)
    liq = 0
    for lev in (1, 3, 40):
        mine, theirs = t.account(fs, lev, n, False), k.account(fs, lev, t.COST, n, lo=LO)
        assert t.same_account(mine, theirs) == 0.0
        liq += mine["liquidations"]
    assert liq > 0 and t.account(fs, 3, n, True)["net_year"] != t.account(fs, 3, n, False)["net_year"]
    with pytest.raises(SystemExit):
        t.same_account(t.account(fs, 1, n, True), k.account(fs, 1, t.COST, n, lo=LO))


def test_an_account_by_hand():
    # ETH falls to 93.5 in minute 75 while BTC, sold at 100, trades between 85 (close) and 90 (high); BTC is bought back at 95
    btc = flat(closes={75: 85.0, 81: 95.0}, highs={i: 100.0 for i in range(72, 82) if i != 75} | {75: 90.0})
    fs = ready({"BTC": btc, "ETH": flat(lows={70: 95.0, 75: 93.5}, highs={80: 105.0}, closes={i: 96.0 for i in range(70, 81)})})
    assert len(fs) == 1
    n, q = 24 * 60, 2 * 100 / 60
    free, hedged, soft = t.account(fs, 2, n, False), t.account(fs, 2, n, True), t.account(fs, 2, n, True, "closes")
    low = 1 - 93.5 / 96
    assert free["dd_low"] == pytest.approx(q * (0.002 + low) / 100)
    # the short is worth 10 % at the high and 15 % at the close there, so the worst minute is the fill's: no short yet
    fill = 1 - 95 / 96
    assert hedged["dd_low"] == pytest.approx(q * (0.002 + fill) / 100)
    assert soft["dd_low"] == hedged["dd_low"]
    short = 0.05 - t.SIDE - t.SIDE * 0.95
    years = n / 1440 / 365.25
    assert free["net_year"] * years == pytest.approx(q * (0.03 - 0.002) / 100)
    assert hedged["net_year"] * years == pytest.approx(q * (0.03 - 0.002 + short) / 100)


def test_the_short_is_marked_at_btcs_high_and_counts_in_the_ratio():
    btc = flat(highs={i: 100.0 for i in range(72, 82)} | {75: 120.0})
    fs = ready({"BTC": btc, "ETH": flat(lows={70: 95.0}, highs={80: 105.0}, closes={i: 96.0 for i in range(70, 81)})})
    n, q = 24 * 60, 2 * 100 / 60
    at_high, at_close = t.account(fs, 2, n, True), t.account(fs, 2, n, True, "closes")
    eq = 100 - q * (0.002 + t.SIDE) - q * 0.2 + q * (100 / 96 - 1)                  # flat()'s other lows are 100
    assert at_high["dd_low"] == pytest.approx(1 - eq / 100)
    assert at_high["lowest_ratio"] == pytest.approx(eq / (q * (1.2 + 100 / 96))) and at_high["lowest_at"].endswith("01:15")
    assert at_close["dd_low"] < at_high["dd_low"]


def test_a_short_that_closes_in_the_next_hour_is_booked_there():
    fs = ready({"BTC": flat(closes={120: 90.0}), "ETH": flat(lows={70: 95.0}, highs={119: 105.0})})
    assert (fs[0]["b"], fs[0]["short"]["hb"]) == (119, 120)
    a = t.account(fs, 2, 24 * 60, True)
    assert a["net_year"] / 365.25 == pytest.approx(2 / 60 * (0.03 - 0.002 + 0.1 - t.SIDE * 1.9))


def test_split_adds_up():
    ms = {c: wild(i + 60) for i, c in enumerate(("BTC", "ETH", "SOL"))}
    fs = ready(ms)
    sp = t.split(fs)
    assert sum(sp[x]["fills"] for x in ("4%", "7%", "10%")) == sp["all"]["fills"] == sum(f["coin"] != "BTC" for f in fs) > 50
    for x in sp.values():
        if x["fills"]:
            assert x["btc"] + x["coin"] == pytest.approx(x["gross"])
            assert x["hedged"] == pytest.approx(x["coin"] - 20 - x["fees"] + x["fund"]) and x["free"] == pytest.approx(x["gross"] - 20)


def test_the_unhedged_depth_is_concurrencys():
    n = 24 * 60 * 3
    fs = ready({c: wild(i + 10, n) for i, c in enumerate(k.COINS[:5])})
    worst = k.concurrency(fs, n, t.COST, LO)["worst"]
    rows = t.cascades(fs, n)
    assert len(rows) == len(worst) > 1
    for r, w in zip(rows, worst):
        assert r["free"] == pytest.approx({x: w[x] for x in ("depth_usd", "net_usd")}) and r["fills"] == w["fills"]
        assert r["shorts"] == 0 or r["hedged"] != r["free"]


def _side(net=30.0, tt=3.1, dd=0.45, eur=20_000.0, parts=(1, 1, 1, 1)):
    acc = [{"leverage": v, "dd_low": dd if v == 2 else 9.0, "lower": eur and {"eur": eur if v == 2 else 1.0}} for v in (1, 2, 3)]
    return {"pooled": {"net_bps": net}, "t": tt, "accounts": acc, "parts": [{"fills": 1, "pnl_usd": p} for p in parts]}


def test_each_bar_at_its_edge():
    free = _side(eur=20_001.0)

    def bars(other=free, **kw):
        return [r["pass"] for r in t.judge(_side(**kw), other)["rules"]]
    assert bars() == [True] * 5 and t.judge(_side(), free)["pass"]
    assert not bars(net=29.99)[0] and not bars(tt=3.0)[1] and not bars(tt=None)[1] and not bars(dd=0.4501)[2]
    assert not bars(parts=(1, 1, 1, 0))[3] and not bars(eur=20_001.0)[4] and not bars(eur=None)[4]
    assert bars(_side(eur=None))[4] and not bars(_side(eur=None), eur=None)[4]
    assert not t.judge(_side(dd=0.46), free)["pass"]


def _rates(n: int) -> dict[int, float]:
    r = np.random.default_rng(9)
    return {LO + i * s1.HOUR_US: float(v) for i, v in enumerate(r.normal(0, 1e-4, n // 60)) if i > 30}


def _study(ms: dict, n: int, rates: dict) -> dict:
    fs = ready(ms, rates, LO + (n - 1) * M)
    o = t.study(fs, n, 1.07)
    rows = [[f["coin"], f["level"], f["fill_t"] // M, f["exit_t"] // M, f["how"], round(f["gross"] * 1e4, 4),
             *((f["short"][x] for x in ("p0", "p1")) if "short" in f else (None, None)),
             round(f["short"]["fund"] * 1e4, 5) if "short" in f and f["short"]["known"] else None] for f in fs]
    return o | {"fills": rows}


def test_the_second_program_gives_the_same_fills_shorts_and_accounts(tmp_path):
    n = 24 * 60 * 31                                                                # December 2022
    n2 = n + 24 * 60 * 5                                                            # and five days of January, so a month begins
    ms = {c: wild(i + 30, n2, 0.004) for i, c in enumerate(k.COINS[:6])}
    split = LO + n * M
    for c, m in ms.items():
        d = tmp_path / f"symbol={c}USDT"
        d.mkdir()
        for name, on in (("2022-12", m["t"] < split), ("2023-01", m["t"] >= split)):
            pl.DataFrame({"open_time_us": m["t"][on], "high": m["h"][on], "low": m["l"][on], "close": m["c"][on]}).write_parquet(d / f"{name}.parquet")
    rates = _rates(n2)
    o = _study(ms, n2, rates)
    mine = {t_ // M: r for t_, r in rates.items()}
    done, books = second.walk(tmp_path, mine, LO // M, LO // M + n2)
    assert len(done) > 100 and o["shorts"]["no_funding"] < o["shorts"]["fills"]
    assert second.compare(done, books, o, min(mine)) == 0
    o["fills"][5][-1] = 7.0
    assert second.compare(done, books, o, min(mine)) == 1


def test_the_page_from_a_small_run():
    n = 24 * 60 * 12
    o = _study({c: wild(i + 50) for i, c in enumerate(k.COINS[:6])}, n, _rates(n))
    o |= {"generated": "now", "trial": t.TRIAL["id"], "pool": 1, "eurusd": 1.07,
          "again": {"fills": {"stinkbid_s1": {"fills": 346, "stored": 346}}, "accounts": 6, "accounts_off": 0.0},
          "leak": {"ok": True, "runs": 4, "cuts": ["a"], "decisions": {"short": 1, "entry": 2}}}
    text = t.markdown(json.loads(t.cap.dump(o)))
    assert "**Verdict:" in text and "## What the edge is made of" in text and "\u2014" not in text
    good = o | {"verdict": {"pass": True, "rules": []}}
    assert t.markdown(json.loads(t.cap.dump(good))).count("proposed to the owner, nothing more") == 1
