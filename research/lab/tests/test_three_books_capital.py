"""three_books_capital (results/three_books_capital_prereg.md) on made-up minutes: M4's leg with a constant capital against
m4h_hl_prices' account, its cost by order size, its marks, the account with a standing book by hand (a rebalance, a liquidation, a
coin held twice), the same account again by the second program's plain loop, the split, the equity and the reading. Nothing read
from the lake.

Run from research/lab:  python -m pytest tests/test_three_books_capital.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from lab.experiments import event_books_capital as eb
from lab.experiments import m4h_hl_prices as H
from lab.experiments import stinkbid_capital as k
from lab.experiments import three_books_capital as tb
from lab.experiments import three_books_capital_check as ck

DAY = 1440


def fill(a, b, lows, end, coin="ETH", closes=None):
    n = b - a + 1
    lows = np.full(n, float(lows)) if np.isscalar(lows) else np.array(lows, dtype=float)
    return {"coin": coin, "level": 0.04, "gross": end - 1, "a": a, "b": b, "lows": lows,
            "closes": np.full(n, 1.0) if closes is None else np.array(closes, dtype=float)}


def fade(a, b, hi, end, short=None, blo=1.0, btc=None, coin="X", fund=()):
    n = b - a + 1
    full = lambda v: np.full(n, float(v)) if np.isscalar(v) else np.array(v, dtype=float)  # noqa: E731
    short, own, at = full(1.0 if short is None else short), np.zeros(n), {}
    for m, v in fund:
        at[m] = at.get(m, 0.0) + v
        if m <= b:
            own[m - a:] += v
    return {"market": f"KRW-{coin}", "coin": coin, "a": a, "b": b, "hi": full(hi), "short": short, "blo": full(blo),
            "btc": full(1.0 if btc is None else btc), "held": np.maximum(0, eb.SHORT_MARGIN + 1 - short + own), "fund": list(fund), "at": at,
            "px": 1 - end, "net": 1 - end + sum(at.values()) - eb.COST["fade"]}


def leg(W, close, low, high, syms, first=0, cost=0.0, full=0.0):
    """A path and its marks from day weights (n, N) and hourly ratios (n, 24, N) or one number for all."""
    W = np.array(W, dtype=float)
    n, N = W.shape
    M = {x: np.broadcast_to(np.asarray(v, dtype=float), (n, 24, N)).copy() for x, v in (("close", close), ("low", low), ("high", high))}
    T = {"syms": syms, "fill_us": tb.LO + (first + np.arange(n)) * tb.DAY_US}
    return T, {"W": W, "gain": (W * (M["close"][:, 23] - 1)).sum(1), "cost": np.full(n, cost), "full": np.full(n, full)}, M


@pytest.fixture()
def free(monkeypatch):
    monkeypatch.setattr(eb, "COST", {"bids": 0.0, "fade": 0.0})
    monkeypatch.setattr(eb, "SLOTS", 2)


def test_numbers_are_the_preregistered():
    assert (tb.LEVERAGE, tb.AT_EUR, tb.SHARE, tb.CAP, tb.VOL_WEEKS, tb.MAX_DROP) == ((1, 2), 10_000.0, 0.05, 0.10, 52, 0.50)
    assert (tb.JUDGED, tb.M4_LIMIT, tb.M4_MAINT, k.COSTS[tb.BID_COST]) == (("halved", 2), 1500.0, pytest.approx(1 / 6), pytest.approx(0.0020))
    assert [t["id"] for t in tb.TRIALS] == ["hand:three_books_capital:L1", "hand:three_books_capital:L2"]
    assert all(t["n"] == 1 and t["sharpe"] is None and t["family"] == "hand" and t["source"] == tb.PREREG for t in tb.TRIALS)
    assert len(tb.SETS) == 7 and k.stamp(tb.LO + tb.CRASH * tb.HOUR_US) == "2025-10-10 00:00"


def test_the_cost_follows_the_order_size():
    bps = tb.rate([1.0, 11.5, 150.0, 325.0, 1500.0, 2500.0]) * 1e4
    assert bps == pytest.approx([9.95, 9.95, 10.25, 10.45, 11.85, 13.05])
    assert [ck.fee(u) * 1e4 for u in (1.0, 11.5, 150.0, 325.0, 1500.0, 2500.0)] == pytest.approx(bps)


def targets(seed, n=60, N=8):
    rng = np.random.default_rng(seed)
    sides = np.zeros((n, N))
    s = rng.choice([-1, 0, 1], N)
    for a in range(n):
        s = np.where(rng.random(N) < 0.1, rng.choice([-1, 0, 1], N), s)
        sides[a] = s
    return {"sides": sides, "px": np.exp(rng.normal(0, 1, (n, N))), "R": rng.normal(0, 0.06, (n, N)), "F": rng.normal(0, 0.001, (n, N)),
            "dec": [None, 0, 1, 2, 3, 0, 1, 2], "S": rng.uniform(0.0003, 0.002, (n, N)), "syms": [f"C{j}USDT" for j in range(N)]}


@pytest.mark.parametrize("seed", range(4))
def test_the_growing_path_is_m4h_hl_prices_account(monkeypatch, seed):
    T = targets(seed)
    monkeypatch.setattr(H, "CAPITAL", 230.0)
    old = H.account({"dec": T["dec"]}, {"px": T["px"], "R": T["R"], "F": T["F"]}, T["S"], 0, len(T["sides"]), T["sides"])
    new = tb.path(T, 230.0, T["S"], grow=True)
    assert new["net"] == pytest.approx(old["ret"], abs=1e-12) and new["W"] == pytest.approx(old["W"], abs=1e-12)
    assert new["end"] == pytest.approx(old["end"])


def test_a_constant_capital_does_not_compound_and_keeps_the_minimum_order():
    T = {"sides": np.ones((3, 1)), "px": np.ones((3, 1)), "R": np.array([[1.0], [0.3], [0.0]]), "F": np.zeros((3, 1)), "dec": [None]}
    p = tb.path(T, 1000.0, lambda u: 0.001)
    assert p["W"][:, 0] == pytest.approx([0.05, 0.10, 0.10])               # doubled, then cut from 0.13 back to 0.10
    assert p["net"] == pytest.approx([0.05 - 0.00005, 0.03, -0.00003]) and p["full"] == pytest.approx([0.00005, 0.0001, 0.0001])
    small = tb.path(T, 150.0, lambda u: 0.001)                              # 7.50 USD is never sent
    assert not small["W"].any() and small["small"] == 3 and not small["net"].any()
    assert tb.path(T, 150.0, lambda u: 0.001, least=0.0)["W"][0, 0] == pytest.approx(0.05)


def test_the_marks_of_a_coins_day():
    t0 = tb.LO + 2 * tb.DAY_US
    bars = {t0 + i * tb.HOUR_US: (10.5, 9.5, 10.0) for i in range(-24, 24)}
    bars[t0 + 5 * tb.HOUR_US] = (10.2, 8.0, 9.0)
    del bars[t0 + 6 * tb.HOUR_US]
    T = {"sides": np.ones((1, 1)), "R": np.array([[0.02]]), "usable": np.array([[True]]), "syms": ["AUSDT"], "coin": ["A"], "fill_us": np.array([t0])}
    day = {t0 - tb.DAY_US: (1.0, 1.0, 1.0), t0: (1.2, 0.7, 1.02)}
    m = tb.marks(T, lambda s: bars, {"A": day})
    low, high, close = (m[x][0, :, 0] for x in ("low", "high", "close"))
    assert low[5] == pytest.approx(0.7) and low[4] == pytest.approx(0.95)     # Hyperliquid fell deeper: in the hour of spot's low only
    assert high[0] == pytest.approx(1.2) and high[1] == pytest.approx(1.05)
    assert close[5] == pytest.approx(0.9) and (low[6], high[6], close[6]) == (pytest.approx(0.9),) * 3      # no bar: the last close
    assert close[23] == pytest.approx(1.02) and m["daily"] == []
    assert np.array(ck.shape(t0, bars, day, 1.02, True)) == pytest.approx(np.c_[close, low, high])
    day[t0] = (1.01, 0.99, 1.02)                                              # shallower there: spot's marks stay
    m = tb.marks(T, lambda s: bars, {"A": day})
    assert m["low"][0, 5, 0] == pytest.approx(0.8) and m["high"][0, 0, 0] == pytest.approx(1.05)
    m = tb.marks(T, lambda s: {}, {"A": day})                                   # no spot: Hyperliquid's day in every hour
    assert (m["low"][0, 3, 0], m["high"][0, 3, 0], m["close"][0, 3, 0]) == (0.99, 1.01, 1.0) and len(m["daily"]) == 1
    assert np.array(ck.shape(t0, {}, day, 1.02, True))[:, 1] == pytest.approx(m["low"][0, :, 0])
    with pytest.raises(SystemExit):
        tb.marks(T, lambda s: {}, {})


def test_without_a_third_book_the_account_is_the_old_one():
    rng = np.random.default_rng(1)
    n = 6 * DAY
    fs = [fill(a := int(rng.integers(0, n - 400)), a + 200, rng.uniform(0.7, 1, 201), 1 + rng.normal(0.01, 0.05)) for _ in range(40)]
    es = [fade(60 * int(rng.integers(0, 60)), n - 1, 1.1, 0.95)]
    old, new = (eb.account(fs, es, 2, 3.0, 9.0, n, eb.LO, t) for t in (None, tb.Third(n)))
    assert (old["_wealth"] == new["_wealth"]).all() and old["weeks"] == new["weeks"] and old["worst"] == new["worst"]
    assert (old["lowest_ratio"], old["bids"], old["fade"]) == (new["lowest_ratio"], new["bids"], new["fade"])


def test_a_standing_book_takes_its_margin_first(free):
    """M4 on 40 of 100: 10 long in A, 10 short in B, from day 1 on; at 2x it holds 10 of margin, the two bids share the rest."""
    T, P, M = leg([[0.25, -0.25]] * 2, 1.0, 0.9, 1.2, ["AUSDT", "BUSDT"], first=1, cost=0.01)
    M["close"][0, 23] = [1.5, 1.0]
    P["gain"] = (P["W"] * (M["close"][:, 23] - 1)).sum(1)
    n = 3 * DAY
    third = tb.Third(n, T, P, M, 40.0)
    c = eb.account([fill(DAY + 90, DAY + 100, 1.0, 1.0)], [], 2, 100.0, 0.0, n, eb.LO, third)
    # day 1 from 01:00: 100 less the cost of 0.4, less 20 / 2
    assert c["bids"]["least"] == pytest.approx((99.6 - 10) / 100)
    # a long at 0.9 and a short at 1.2 lose 1 + 2; 1/6 of 9 + 12 is what they must keep
    assert third.legs(DAY + 5) == {"m4_long": pytest.approx(-0.01), "m4_short": pytest.approx(-0.02)} and not any(third.legs(5).values())
    assert third.base[0][DAY + 5] == pytest.approx(-3) and third.base[1][DAY + 5] * 0.05 == pytest.approx(21 / 6)
    assert [c["_wealth"][h] for h in (24, 25, 47, 48, 49, 72)] == pytest.approx([100, 99.6, 99.6, 104.6, 104.2, 104.2])
    s = third.summary()
    assert s["uncovered_days"] == 0 and s["hours"] == 0 and s["freed_most"] == 0
    drag = tb.Third(n, T, P, M, 40.0, drag=0.05)                             # 2 a day less, the same steps
    assert np.diff(eb.account([], [], 2, 0, 0, n, eb.LO, drag)["_wealth"][[24, 48, 72]]) == pytest.approx([5 - 0.4 - 2, -0.4 - 2])


def test_a_bid_in_a_coin_m4_is_short_is_netted(free):
    T, P, M = leg([[-0.5]], 1.0, 1.0, 1.1, ["ETHUSDT"])
    fs = [fill(70, 200, 0.8, 1.0), fill(130, 140, 1.0, 1.0, "SOL")]
    got = {}
    for net in (True, False):
        third = tb.Third(DAY, T, P, M, 60.0, net=net)                          # 30 short in ETH
        c = eb.account(fs, [], 1, 20.0, 0.0, DAY, eb.LO, third)
        got[net] = c, third
    c, third = got[True]
    # 20 long against 30 short: 10 short left, 40 of notional gone from the margin
    assert third.arrays[3][100] == pytest.approx(10) and got[False][1].arrays[3][100] == pytest.approx(50)
    assert third.arrays[1][100] * 0.05 == pytest.approx(30 * 1.1 / 6 + 0.05 * 16 - 16 * (0.05 + 1 / 6))
    assert third.arrays[3][200] == pytest.approx(30)                          # the bid is closed at the end of its last minute
    assert third.met["bids"] == 1 and third.summary()["freed_most"] == pytest.approx(0.4) and third.summary()["hours"] == pytest.approx(3 / 24)
    assert got[False][1].met["bids"] == 1 and got[False][1].summary()["hours"] == 0
    assert c["net_year"] == got[False][0]["net_year"] and c["lowest_ratio"] > got[False][0]["lowest_ratio"]


def test_the_fades_short_nets_against_a_bid_and_m4s_long(free):
    T, P, M = leg([[0.1]], 1.0, 1.0, 1.0, ["XUSDT"])
    third = tb.Third(DAY, T, P, M, 50.0)                                       # 5 long in X
    eb.account([fill(70, 80, 1.0, 1.0, "X")], [fade(60, 599, 1.0, 1.0)], 1, 4.0, 8.0, DAY, eb.LO, third)
    # 5 + 8 (BTC) long, 5 of it against the short of 8; the bid's 4 meet the 3 that are left. The 3.2 N stay aside
    assert third.arrays[3][65] == pytest.approx(13 - 5) and third.arrays[3][75] == pytest.approx(13 + 4 - 8)
    assert third.met == {"bids": 0, "bids_fade": 1, "bids_long": 1, "fade": 1, "fade_btc": 0}


def test_after_a_liquidation_m4_opens_the_next_days_book(free):
    T, P, M = leg([[1.0], [0.5], [0.5]], 1.0, 1.0, 1.0, ["AUSDT"], cost=0.001, full=0.01)
    M["low"][0, 5] = 0.05                                                      # 200 long on 100: gone at 05:00
    M["close"][1, 23], P["gain"][1] = 1.1, 0.05
    third = tb.Third(3 * DAY, T, P, M, 200.0)
    c = eb.account([fill(10 * 60 + 5, 10 * 60 + 9, 1.0, 1.0, "A")], [], 2, 10.0, 0.0, 3 * DAY, eb.LO, third)
    assert c["liquidations"] == 1 and c["events"][0]["at"] == "2024-01-01 05:00" and c["bids"]["mean"] == 1.0
    assert c["_wealth"][[6, 7, 24, 25, 48, 49]] == pytest.approx([0, 0, 0, -2, 8, 7.8])                 # -2: the whole book anew
    assert third.legs(6 * 60) == {"m4_long": 0.0, "m4_short": 0.0} and third._m4("A", 600, 605)[0].sum() == 0


@pytest.mark.parametrize("seed", range(12))
def test_the_second_programs_plain_loop_gives_the_same_account(monkeypatch, seed):
    """All three books at random from 30 January on: income out on 1 February, coins held twice and three times, shrunk orders,
    liquidations."""
    monkeypatch.setattr(eb, "SLOTS", 4)
    shift = 29 * tb.DAY_US
    monkeypatch.setattr(ck, "LO", ck.LO + shift)
    rng, days = np.random.default_rng(seed), 5
    n, coins = days * DAY, ["ETH", "SOL", "X0", "X1", "BTC", "Z"]
    W = rng.choice([-0.3, -0.1, 0.0, 0.1, 0.3], (4, 6))
    if seed >= 6:
        W[1] = [0.3, -0.3, 0.3, -0.3, 0.3, -0.3]
    close = 1 + np.cumsum(rng.normal(0, 0.01, (4, 24, 6)), axis=1)
    low, high = close - abs(rng.normal(0, 0.03, close.shape)), close + abs(rng.normal(0, 0.03, close.shape))
    T, P, M = leg(W, close, low, high, [c + "USDT" for c in coins], first=1, cost=0.002, full=0.004)
    P["gain"] = P["gain"] - 0.001
    if seed >= 6:
        M["high"][1, 7], M["low"][1, 7] = M["high"][1, 7] * 9, 0.01            # a squeeze and a crash at once
    fs, es = [], []
    for i in range(16):
        a, m = int(rng.integers(0, n - 400)), int(rng.integers(1, 300))
        c = 1 + np.cumsum(rng.normal(0, 0.004, m))
        fs.append(fill(a, a + m - 1, c - abs(rng.normal(0, 0.05, m)), 1 + rng.normal(0.01, 0.1), coins[i % 5], c))
    for i in range(5):
        a, m = 60 * int(rng.integers(0, 80)), 60 * int(rng.integers(2, 30))
        s, b = 1 + np.cumsum(rng.normal(0, 0.01, m)), 1 + np.cumsum(rng.normal(0, 0.001, m))
        e = fade(a, a + m - 1, np.maximum(0.05, s + abs(rng.normal(0, 0.1, m))), 1 + rng.normal(0, 0.2), s, b - 0.01, b, f"X{i % 2}",
                 [(a + 60 * j + 60, rng.normal(0, 0.02)) for j in range(m // 60)])
        es.append(e)
    fs.sort(key=lambda f: f["a"])
    lev, size, drag = 1 + seed % 2, 60.0 + 10 * seed, 0.002 * (seed % 3)
    q, big = lev * 25.0, 4.0 + seed
    third = tb.Third(n, T, P, M, size, drag, lo=eb.LO)
    c = eb.account(fs, es, lev, q, big, n, eb.LO + shift, third)
    m4 = {d + 1: {"held": {x: W[d, j] * size for j, x in enumerate(coins) if W[d, j]},
                  "path": {x: np.stack([M[y][d, :, j] for y in ("close", "low", "high")], 1).tolist() for j, x in enumerate(coins)},
                  "gain": (P["gain"][d] - drag) * size, "cost": P["cost"][d] * size, "full": P["full"][d] * size} for d in range(4)}
    s = ck.account(fs, es, m4, lev, q, big, days, slots=4, bid_cost=eb.COST["bids"], fade_cost=eb.COST["fade"])
    assert (len(s["liqs"]) > 0) == (c["liquidations"] > 0) and len(s["liqs"]) == c["liquidations"]
    assert seed < 6 or c["liquidations"]
    assert np.array(s["wealth"]) == pytest.approx(c["_wealth"], abs=1e-9)
    assert s["ratio"] == pytest.approx(c["lowest_ratio"], rel=1e-9) and s["drop"] == pytest.approx(c["worst"]["drop"], abs=1e-9)
    assert any(third.met.values())


def test_the_check_pays_and_holds_as_the_study_does():
    T = targets(7, n=40)
    at = [int(tb.LO + a * tb.DAY_US) for a in range(40)]
    rows = {t: [{"symbol": s, "side": int(T["sides"][a, j]), "dec": T["dec"][j], "a": a, "j": j} for j, s in enumerate(T["syms"])]
            for a, t in enumerate(at)}
    for usd, ideal in ((900.0, False), (1.0, True)):
        mine = ck.book(rows, lambda r, t: T["px"][r["a"], r["j"]], lambda r, t: T["R"][r["a"], r["j"]], lambda r, t: T["F"][r["a"], r["j"]],
                       usd, ideal)
        p = tb.path(T, usd, (lambda u: tb.rate(0.0)) if ideal else tb.rate, least=0.0 if ideal else 10.0)
        for x, y in (("gain", "gain"), ("cost", "cost")) + (() if ideal else (("full", "full"),)):
            assert [d[x] / usd for d in mine] == pytest.approx(p[y], abs=1e-12)


def test_the_split_gives_every_book_the_bids_volatility(monkeypatch):
    rng, n = np.random.default_rng(5), 380 * DAY
    fs = [fill(a := int(rng.integers(0, n - 400)), a + 200, 0.95, 1 + rng.normal(0.01, 0.05)) for _ in range(300)]
    es = [fade(DAY * d, DAY * (d + 7) - 1, 1.1, 1 - rng.normal(0.05, 0.1), coin=f"X{d}") for d in range(3, 360, 20)]
    T = targets(3, n=370) | {"fill_us": tb.LO + (2 + np.arange(370)) * tb.DAY_US}
    D = {"n": n, "fills": fs, "events": es, "T": T, "fx": 1.07}
    Z = tb.sizes(2, D)
    v = Z["vol"]
    assert Z["bids"] == pytest.approx(2 / 60) and Z["fade"] * v["fade"] == pytest.approx(v["bids"]) and Z["m4"] * v["m4"] == pytest.approx(v["bids"])
    assert tb.vol(eb.account([], es, 2, 0.0, Z["fade"] * 100, n)["weeks"]) == pytest.approx(v["bids"])
    assert Z["drag"] == pytest.approx(Z["path"]["net"].mean() / 2)
    with pytest.raises(SystemExit):
        tb.vol([[7, 0.1]] * 51 + [[2, 0.0]])


def test_equity_and_limits():
    c = {"net_year": 0.216, "weeks": [[7, 0.216 * 7 / 365.25]] * 10}
    x = tb.needs(c, {"bids": 0.03, "m4": 0.04}, {"bids": 600.0, "m4": 300.0}, 1.0)
    assert x["mean"]["equity_eur"] == pytest.approx(10_000) and x["lower"]["equity_eur"] == pytest.approx(10_000)
    assert x["mean"]["orders"] == {"bids": pytest.approx(300), "m4": pytest.approx(400)} and x["mean"]["binds"] == ["m4"]
    assert x["room_eur"] == {"bids": pytest.approx(20_000), "m4": pytest.approx(7_500)} and x["first"] == "m4"
    none = tb.needs({"net_year": -0.1, "weeks": [[7, -0.01]] * 10}, {"bids": 0.03}, {"bids": 600.0}, 1.0)
    assert none["mean"]["equity_eur"] is None and none["lower"]["binds"] == [] and tb.lower({"needs": none}) == math.inf


def cells(three=9_000.0, best=9_500.0, liq=0, drop=0.4):
    c = lambda e, n=0, d=0.1: {"liquidations": n, "worst": {"drop": d}, "needs": {"lower": {"equity_eur": e, "binds": []}}}   # noqa: E731
    return {"bids+fade": c(12_000.0), "bids+m4": c(None), "fade+m4": c(best), "bids+fade+m4": c(three, liq, drop)}


def test_the_reading_needs_all_four():
    ok = tb.reading(cells())
    assert ok["ok"] and ok["text"] == "worth a proposal once the ladder allows it" and ok["best_pair"] == "fade+m4"
    for bad in ({"three": 10_000.0, "best": 11_000.0}, {"three": None}, {"liq": 1}, {"drop": 0.51}, {"best": 8_999.0}):
        r = tb.reading(cells(**bad))
        assert not r["ok"] and r["text"] == "side income at most"


def test_the_trials_are_declared():
    from lab.ops import trial_audit
    assert [r[1:4] for r in trial_audit.DECLARED if r[0] == tb.NAME] == [("hand", 2, f"{tb.NAME}_prereg.md")]


def test_the_stored_result_writes_its_tables(tmp_path, monkeypatch):
    p = tb.RESULTS / f"{tb.NAME}.json"
    if not p.exists():
        pytest.skip("no result yet")
    o = json.loads(p.read_text(encoding="utf-8"))
    md = tb.markdown(o)
    assert o["reading"]["text"] in md and "before tax" in md.lower() and "\u2014" not in md
    assert o["reading"] == json.loads(json.dumps(tb.reading(next(c for c in o["cells"] if (c["case"], c["leverage"]) == tb.JUDGED)["cells"])))
