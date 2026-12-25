"""event_books_capital (results/event_books_capital_prereg.md) on made-up minutes: the margin account with an open short by
hand (a cascade, the 3.2 N set aside, funding, a liquidation), the same account again by a plain loop over minutes, the
stink bids alone against stinkbid_capital, the marks of an event, the checks that stop the run, the depth of a book, the
stand-in and the reading. Nothing read from the lake.

Run from research/lab:  python -m pytest tests/test_event_books_capital.py
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from lab.experiments import event_books_capital as eb
from lab.experiments import stinkbid_capital as k
from lab.experiments import stinkbid_s1 as s1
from lab.experiments import upbit_listing_fade as U

DAY = 1440


@pytest.fixture()
def free(monkeypatch):
    """No costs and two slots, so that a case can be done by hand."""
    monkeypatch.setattr(eb, "COST", {"bids": 0.0, "fade": 0.0})
    monkeypatch.setattr(eb, "SLOTS", 2)


def fill(a, b, lows, end, coin="ETH", closes=None):
    n = b - a + 1
    lows = np.full(n, float(lows)) if np.isscalar(lows) else np.array(lows, dtype=float)
    return {"coin": coin, "level": 0.04, "gross": end - 1, "a": a, "b": b, "lows": lows,
            "closes": np.full(n, 1.0) if closes is None else np.array(closes, dtype=float)}


def fade(a, b, hi, end, short=None, blo=1.0, btc=None, fund=(), market="KRW-X", coin="X"):
    """A short open from minute a to b: marks a number or one per minute, `end` the coin's exit over the entry, BTC flat."""
    n = b - a + 1
    full = lambda v: np.full(n, float(v)) if np.isscalar(v) else np.array(v, dtype=float)  # noqa: E731
    short = full(1.0 if short is None else short)
    own = np.zeros(n)
    for m, v in fund:
        if m <= b:
            own[m - a:] += v
    return {"market": market, "coin": coin, "a": a, "b": b, "hi": full(hi), "short": short, "blo": full(blo),
            "btc": full(1.0 if btc is None else btc), "held": np.maximum(0, eb.SHORT_MARGIN + 1 - short + own),
            "fund": list(fund), "px": 1 - end, "net": 1 - end + sum(v for _, v in fund) - eb.COST["fade"]}


def gain(c, n):
    return c["net_year"] * n / DAY / 365.25


def test_numbers_are_the_preregistered():
    assert (eb.LEVERAGE, eb.SLOTS, eb.E0, eb.MAINT, eb.SHORT_MARGIN, eb.AT_ONCE) == ((1, 2), 60, 100.0, 0.05, 3.2, 4)
    assert eb.SHORT_MAINT == pytest.approx(1 / 6) and eb.COST == {"bids": pytest.approx(0.0009), "fade": 0.004}
    assert (eb.CUT - eb.LO) / eb.DAY_US == 912 and datetime.fromtimestamp(eb.LO / 1e6, timezone.utc).weekday() == 0
    assert (eb.MAX_EUR, eb.DEPTH, eb.MIN_BOOK_DAYS, eb.NEAREST) == (10_000.0, 0.0010, 7, 5)
    assert [t["id"] for t in eb.TRIALS] == ["hand:event_books_capital:L1", "hand:event_books_capital:L2"]
    assert all(t["n"] == 1 and t["sharpe"] is None and t["source"] == eb.PREREG for t in eb.TRIALS)


def test_a_cascade_with_an_open_short_by_hand(free):
    """2x on 100, two bids of 100, N = 10. The short opens at hour 0; at hour 2 both bids fill and run to 0.7."""
    e = fade(0, 599, np.r_[np.full(120, 1.1), np.full(480, 0.9)], 0.8, short=np.r_[np.full(120, 1.0), np.full(480, 0.8)],
             blo=0.9, btc=1.0)
    fs = [fill(130, 170, 0.7, 0.9), fill(135, 170, 0.8, 1.0, "SOL")]
    c = eb.account(fs, [e], 2, 100.0, 10.0, DAY)
    # hour 2: equity 100, the short holds 32, BTC's long 10 / 2 = 5: 63 left for two bids that want 50 each
    assert c["bids"]["least"] == pytest.approx(0.63) and c["fade"]["mean"] == 1.0
    # minute 135: bids of 63 at 0.7 and 0.8, the short at its high of 0.9, BTC at its low of 0.9
    eq = 100 - 63 * 0.3 - 63 * 0.2 + 10 * 0.1 - 10 * 0.1
    need = 0.05 * (63 * 0.7 + 63 * 0.8 + 9) + 9 / 6
    assert c["lowest_ratio"] == pytest.approx(0.05 * eq / need) and c["lowest_at"] == "2024-01-01 02:15"
    w = c["worst"]
    assert w["drop"] == pytest.approx(0.315) and w["at"] == "2024-01-01 02:15" and w["positions"] == 2
    assert (w["fades"], w["bids_pnl"]) == (["KRW-X"], pytest.approx(-0.315))
    assert (w["short_pnl"], w["btc_pnl"]) == (pytest.approx(0.01), pytest.approx(-0.01))
    assert c["liquidations"] == 0 and gain(c, DAY) == pytest.approx((-6.3 + 2) / 100)
    assert c["earned"]["bids"] + c["earned"]["fade"] == pytest.approx(c["net_year"])


def test_the_shorts_gain_is_not_free_and_its_loss_is_not_counted_twice(free):
    for close, k_ in ((0.5, 0.63), (1.5, 0.63)):                            # the P&L stays in the short's own margin
        e = fade(0, 599, 1.0, close, short=close)
        assert eb.account([fill(130, 140, 1, 1)], [e], 2, 100.0, 10.0, DAY)["bids"]["least"] == pytest.approx(k_)
    e = fade(0, 599, 1.0, 1.0, fund=[(60, -0.5)])                              # funding paid comes out of the 3.2 N too
    assert eb.account([fill(130, 140, 1, 1)], [e], 2, 100.0, 10.0, DAY)["bids"]["least"] == pytest.approx(0.63)
    e = fade(0, 599, 1.0, 5.0, short=5.0)                                      # 40 lost, 32 set aside: 8 more gone
    assert eb.account([fill(130, 140, 1, 1)], [e], 2, 100.0, 10.0, DAY)["bids"]["least"] == pytest.approx(0.55)


def test_events_go_first_and_shrink_alike(free):
    es = [fade(60, 599, 1.0, 0.9), fade(60, 599, 1.0, 0.9, market="KRW-Y", coin="Y")]
    c = eb.account([fill(65, 70, 1, 1.1)], es, 1, 50.0, 20.0, DAY)               # 4.2 x 20 each, 168 wanted of 100
    assert c["fade"]["least"] == pytest.approx(100 / 168) and c["fade"]["smaller"] == 1
    assert c["bids"]["least"] == 0 and gain(c, DAY) == pytest.approx(2 * 20 * 100 / 168 * 0.1 / 100)


def test_funding_is_booked_at_its_minute(free):
    e = fade(0, 599, 1.0, 1.0, fund=[(480, -0.1), (600, -0.2)])                   # the last one at the exit itself
    c = eb.account([], [e], 1, 0.0, 10.0, DAY)
    assert gain(c, DAY) == pytest.approx(-0.03)
    assert [c["_wealth"][h] for h in (8, 9, 10, 11)] == pytest.approx([100, 99, 99, 97])


def test_a_squeezed_short_liquidates_everything_and_pays_in_again(free):
    """N = 23.8 at five times the entry: 95.2 of 100 lost, 4.8 left against 23.8 x 5 / 6 of maintenance for the short."""
    e = fade(0, 599, np.r_[np.full(100, 1.0), 5.0, np.full(499, 1.0)], 1.0, fund=[(480, -0.5)])
    c = eb.account([fill(95, 110, 1.0, 1.03)], [e], 1, 0.02, 23.8, DAY)
    x = c["events"][0]
    assert (c["liquidations"], x["at"], x["fades"], x["positions"]) == (1, "2024-01-01 01:40", ["KRW-X"], 1)
    assert x["short_pnl"] == pytest.approx(-0.952) and c["earned"] is None
    assert x["ratio"] == pytest.approx(0.05 * 4.8 / (0.05 * 23.82 + 23.8 * 5 / 6), rel=1e-3)
    assert gain(c, DAY) == pytest.approx(-1.0) and c["worst"]["drop"] == pytest.approx(1.0)       # no later funding
    assert eb.legs(c["_taken"], 200, [100])["fades"] == []                            # gone after its liquidation
    # at 3.2 times the 3.2 N hold: a tripling is survived
    e = fade(0, 599, np.r_[np.full(100, 1.0), 3.2, np.full(499, 1.0)], 1.0)
    assert eb.account([], [e], 1, 0.0, 23.8, DAY)["liquidations"] == 0


def slow(fills, events, lev, q, big, n):
    """The account again, one minute after the other, with nothing booked ahead."""
    cash, out, paid, refill, pos, wealth, low, liqs = 100.0, 0.0, 0.0, False, [], [100.0], math.inf, []
    drop, peak = 0.0, 100.0

    def equity(t, key):                                                          # at the last close before minute t
        return cash + sum(x * (f["closes"][t - 1 - f["a"]] - 1 if z == "b" else
                               f["btc"][t - 1 - f["a"]] - f["short"][t - 1 - f["a"]]) for z, f, x in pos)
    dead_until, least = -1, math.inf
    for t in range(n):
        late = 0.0                                                   # a settlement on the hour counts after its orders
        for p in [p for p in pos if p[1]["b"] == t - 1]:
            pos.remove(p)
            cash += p[2] * (p[1]["gross"] if p[0] == "b" else p[1]["px"])
            late += p[2] * sum(v for m, v in p[1].get("fund", ()) if m == t)
        late += sum(x * v for z, f, x in pos if z == "f" for m, v in f["fund"] if m == t)
        if t % 60 == 0:
            if refill:
                cash, paid, refill = cash + 100, paid + 100, False
            eq = equity(t, "c")
            if datetime.fromtimestamp((eb.LO + t * eb.MIN_US) / 1e6, timezone.utc).strftime("%d%H") == "0100":
                take = max(0.0, min(cash + late, eq) - 100)
                cash, out, eq = cash - take, out + take, eq - take
            free_ = eq
            for z, f, x in pos:
                i = t - 1 - f["a"]
                own = sum(v for m, v in f.get("own", ()) if m <= t - 1)
                free_ -= x * f["closes"][i] / lev if z == "b" else x * (f["btc"][i] / lev + max(0, 4.2 - f["short"][i] + own))
            new = [e for e in events if e["a"] == t]
            for e in new:
                x = big * min(1, max(0, free_) / (len(new) * big * (3.2 + 1 / lev)))
                pos.append(["f", e, x])
                cash -= x * eb.COST["fade"]
            free_ -= sum(p[2] for p in pos if p[1]["a"] == t and p[0] == "f") * (3.2 + 1 / lev)
            slots = eb.SLOTS - sum(p[0] == "b" for p in pos)
            k_ = min(1, max(0, free_) / (slots * q / lev)) if slots > 0 else 0.0
        for f in fills:
            if f["a"] == t and t // 60 != dead_until and k_ > 0:                 # a bid shrunk to nothing takes no slot
                pos.append(["b", f, k_ * q])
                cash -= k_ * q * eb.COST["bids"]
        cash += late
        pnl = need = 0.0
        for z, f, x in pos:
            i = t - f["a"]
            if z == "b":
                pnl, need = pnl + x * (f["lows"][i] - 1), need + 0.05 * x * f["lows"][i]
            else:
                pnl, need = pnl + x * (f["blo"][i] - f["hi"][i]), need + x * (0.05 * f["blo"][i] + f["hi"][i] / 6)
        if need > 1e-9:
            least = min(least, 0.05 * (cash + pnl) / need)
            if cash + pnl < need:
                liqs.append(t)
                pos, cash, refill, dead_until, pnl = [], 0.0, True, t // 60, 0.0
        drop = max(drop, peak - (cash + pnl + out - paid))
        if t % 60 == 59:
            wealth.append(cash + sum(x * ((f["closes"][t - f["a"]] - 1 if t < f["b"] else f["gross"]) if z == "b" else
                                          (f["btc"][t - f["a"]] - f["short"][t - f["a"]] if t < f["b"] else f["px"]))
                                     for z, f, x in pos) + out - paid)
            peak = max(peak, wealth[-1])
    return wealth, least, liqs, drop / 100


@pytest.mark.parametrize("seed", range(12))
def test_the_same_account_by_a_plain_loop(monkeypatch, seed):
    """Random fills and events from 30 January on: income out on 1 February, funding, shrunk orders, liquidations."""
    monkeypatch.setattr(eb, "SLOTS", 4)
    monkeypatch.setattr(eb, "LO", eb.LO + 29 * eb.DAY_US)
    rng, n = np.random.default_rng(seed), 4 * DAY
    fs, es = [], []
    for i in range(14):
        a, m = int(rng.integers(0, n - 400)), int(rng.integers(1, 300))
        c = 1 + np.cumsum(rng.normal(0, 0.004, m))
        fs.append(fill(a, a + m - 1, c - abs(rng.normal(0, 0.05, m)), 1 + rng.normal(0.01, 0.1), closes=c))
    for i in range(5):
        a, m = 60 * int(rng.integers(0, 60)), 60 * int(rng.integers(2, 30))
        s, b = 1 + np.cumsum(rng.normal(0, 0.01, m)), 1 + np.cumsum(rng.normal(0, 0.001, m))
        coin, btc = ([(a + 60 * j + 60, rng.normal(0, 0.02)) for j in range(m // 60)] for _ in range(2))
        e = fade(a, a + m - 1, np.maximum(0.05, s + abs(rng.normal(0, 0.1, m))), 1 + rng.normal(0, 0.2), s, b - 0.01, b, coin)
        if seed >= 6:
            e["hi"][90] *= 12                                                       # a squeeze that no margin holds
        es.append(e | {"own": coin, "fund": coin + btc})
    lev = 1 + seed % 2
    c = eb.account(fs, es, lev, lev * 25.0, 12.0 + 3 * seed, n, eb.LO)
    wealth, least, liqs, drop = slow(fs, es, lev, lev * 25.0, 12.0 + 3 * seed, n)
    assert (len(liqs) > 0) == (seed >= 6)
    assert c["liquidations"] == len(liqs) and c["lowest_ratio"] == pytest.approx(least)
    assert c["_wealth"] == pytest.approx(np.array(wealth)) and c["worst"]["drop"] == pytest.approx(drop)


def test_the_bids_alone_are_stinkbid_capitals_account(monkeypatch):
    rng, n = np.random.default_rng(3), 40 * DAY
    fs = [fill(a := int(rng.integers(0, n - 400)), a + 200, rng.uniform(0.7, 1, 201), 1 + rng.normal(0.01, 0.05)) for _ in range(300)]
    fs = [{**f, "fill_t": 0, "exit_t": 0} for f in fs]
    for lev in (1, 2):
        old = k.account(fs, lev, s1.COST, n, lo=eb.LO)
        new = eb.account(fs, [], lev, lev * 100 / 60, 0.0, n)
        assert np.array(new["weeks"]) == pytest.approx(np.array(old["weeks"]))
        assert (new["lowest_ratio"], new["lowest_at"]) == (pytest.approx(old["lowest_ratio"]), old["lowest_at"])
        assert new["worst"]["drop"] == pytest.approx(old["dd_low"]) and new["bids"]["mean"] == pytest.approx(old["mean_factor"])


def test_check_bids_stops_on_another_account(monkeypatch):
    lo, cut = s1.VALID[0], s1.VALID[0] + 21 * eb.DAY_US
    monkeypatch.setattr(eb, "CUT", cut)
    monkeypatch.setattr(k, "WINDOWS", (("a", lo, lo + 7 * eb.DAY_US), ("b", lo + 7 * eb.DAY_US, cut), ("c", 0, 1)))
    fs = [fill(500, 600, 0.9, 1.03), fill(12 * DAY, 12 * DAY + 60, 0.8, 0.95)]
    s = k.account(fs, 1, s1.COST, 28 * DAY)                                        # the stored one runs longer
    c = {"leverage": 1, "cost": k.JUDGED, **s}
    assert eb.check_bids(fs, {"cells": [c]}, 1) <= 1e-12
    with pytest.raises(SystemExit, match="not the stored account"):
        eb.check_bids([{**fs[0], "gross": 0.031}, fs[1]], {"cells": [c]}, 1)


def test_check_fade_against_the_stored_returns():
    e = fade(0, 599, 1.0, 0.9, fund=[(60, -0.01)])
    c = eb.account([], [e], 1, 0.0, 10.0, DAY)
    assert eb.check_fade(c, {"KRW-X": e["net"]}, DAY) < 1e-12
    with pytest.raises(SystemExit, match="the fade alone"):
        eb.check_fade(c, {"KRW-X": e["net"] + 0.001}, DAY)


def test_same_fills_sees_the_cut_and_one_changed_price(tmp_path):
    f = {"coin": "BTC", "level": 0.04, "fill_t": eb.LO, "exit_t": eb.LO + 60, "entry": 0.1 + 0.2}
    late = {**f, "fill_t": eb.CUT - 60, "exit_t": eb.CUT}
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"fills": [f, late, {**f, "coin": "ADA"}]}), encoding="utf-8")
    assert eb.same_fills([{**f, "a": 1, "lows": np.ones(2)}], p, ("BTC",)) == {"fills": 1, "stored": 1, "equal": True}
    assert not eb.same_fills([{**f, "entry": 0.3}], p, ("BTC",))["equal"] and not eb.same_fills([], p, ("SOL",))["equal"]


# ---------------------------------------------------------------- an event's marks

D = date(2024, 3, 4)


def made(skip=(), spot=True):
    """A coin at 100 on d falling 1 a day, its perp's high 5 above; hourly spot at half the price, BTC flat at 1000."""
    days = [D + timedelta(days=i) for i in range(9)]
    px = [100.0 - i for i in range(9)]
    bars = pl.DataFrame({"day": days, "open": px, "high": [p + 5 for p in px], "close": px, "volume": [1.0] * 9})
    bbar = bars.with_columns(high=pl.lit(1000.0), close=pl.lit(1000.0))
    t0 = U.pit.us_of(D) + eb.DAY_US
    rates = [(t0 + 8 * j * eb.HOUR_US, 0.001) for j in range(23)]                  # the first at the entry, one after the exit
    hs = {t0 + i * eb.HOUR_US: (51.0, 48.0, 50.0 - i * 0.01) for i in range(-1, 168) if i not in skip}
    hs[t0 - eb.HOUR_US] = (51.0, 49.0, 50.0)
    b = {t0 + i * eb.HOUR_US: (1001.0, 990.0, 1000.0) for i in range(-1, 168)}
    ev = {"market": "KRW-X", "day": str(D), "perp": "XUSDT", "hyperliquid": "yes", "kraken": "no"}
    # the spot must be the perp's price, or it is another coin's
    scale = {t: tuple(2 * v for v in x) for t, x in hs.items()}
    return ev, (bars, rates), (bbar, rates), scale if spot else {}, b


def test_an_event_is_marked_at_the_hours_high_and_btc_at_its_low():
    ev, coin, btc, spot, b = made(skip=(30,))
    t = U.trade(ev, coin, btc)
    e = eb.event(ev, t, coin, btc, spot, b)
    a = ((D - date(2024, 1, 1)).days + 1) * DAY
    assert (e["a"], e["b"], e["daily"], e["missing"]) == (a, a + 7 * DAY - 1, None, 1)
    assert e["hi"][:1800] == pytest.approx(1.02) and e["hi"][1800:1860] == pytest.approx(1.03)   # the gap: d + 2's perp high
    assert e["blo"] == pytest.approx(0.99) and len(e["hi"]) == 7 * DAY == len(e["short"]) == len(e["held"])
    assert e["short"][:59] == pytest.approx(1.0) and e["short"][119] == pytest.approx(1 - 0.02 / 100)     # a close from its last minute on
    assert e["short"][118] == pytest.approx(1.0) and e["net"] == t["net"] and e["px"] == pytest.approx(0.07)
    assert sum(v for _, v in e["fund"]) == pytest.approx(t["f_coin"] + t["f_btc"])
    assert len(e["fund"]) == 42 and e["fund"][0][0] == a + 480 and e["fund"][20][0] == e["b"] + 1
    assert e["held"][0] == pytest.approx(3.2) and e["held"][480] == pytest.approx(4.2 - e["short"][480] + 0.001)


def test_without_spot_bars_the_perps_daily_high_counts():
    ev, coin, btc, _, b = made()
    e = eb.event(ev, U.trade(ev, coin, btc), coin, btc, {}, b)
    assert e["daily"] == "no spot bars" and e["missing"] == 0
    assert e["hi"][:DAY] == pytest.approx(1.04) and e["hi"][DAY:2 * DAY] == pytest.approx(1.03)
    assert e["short"][DAY - 2] == 1.0 and e["short"][DAY - 1] == pytest.approx(0.99)
    assert e["peak"] == pytest.approx(0.04) == e["peak_study"]


def test_an_event_that_does_not_fit_stops():
    ev, coin, btc, spot, b = made()
    t = U.trade(ev, coin, btc)
    with pytest.raises(SystemExit, match="do not add up"):
        eb.event(ev, {**t, "f_coin": t["f_coin"] + 0.01}, coin, btc, spot, b)
    with pytest.raises(SystemExit, match="no BTC spot bar"):
        eb.event(ev, t, coin, btc, spot, dict(list(b.items())[:50]))
    with pytest.raises(SystemExit, match="stopped trading"):
        eb.event(ev, {**t, "why": "stopped trading"}, coin, btc, spot, b)


def test_window_counts_from_its_own_start():
    off = (eb.LO - s1.VALID[0]) // eb.MIN_US
    out = eb.window([fill(off - 1, off + 5, 1, 1), fill(off + 7, off + 9, 1, 1)])
    assert [(f["a"], f["b"]) for f in out] == [(7, 9)]


def test_netted_counts_the_same_coin_at_the_same_time():
    e = fade(100, 200, 1, 1, coin="UNI")
    fs = [fill(150, 160, 1, 1, "UNI"), fill(201, 210, 1, 1, "UNI"), fill(150, 160, 1, 1, "SOL"), fill(90, 100, 1, 1, "UNI")]
    assert eb.netted(fs, [e]) == 2


# ---------------------------------------------------------------- the depth

def test_holds_walks_the_book_to_ten_bps_on_average():
    # 1 at the mid's own price for ease, then 100.2: the average may reach 100.1, so one more unit
    usd, ended = eb.holds([100.0, 100.2], [1.0, 50.0], 100.0, True)
    assert usd == pytest.approx(200.2) and not ended
    usd, ended = eb.holds([100.0, 99.8], [1.0, 50.0], 100.0, False)
    assert usd == pytest.approx(199.8) and not ended
    assert eb.holds([100.0, 100.05], [1.0, 2.0], 100.0, True) == (pytest.approx(300.1), True)
    assert eb.holds([100.2], [5.0], 100.0, True) == (0.0, False)                  # a half spread above 10 bps


def test_stand_in_takes_the_nearest_five_and_weighs_events_alike():
    rec = {f"C{i}": {"size": 10.0 ** i, "days": 30, "depth": [float(i)] * (1 + i), "short": 0, "perp": f"C{i}USDT"} for i in range(1, 8)}
    rec |= {"NEW": {"size": 10.0, "days": 6, "depth": [0.0], "short": 0, "perp": "NEWUSDT"},
            "BTC": {"size": 10.0, "days": 30, "depth": [9.0, 9.0], "short": 0, "perp": "BTCUSDT"}}
    z = eb.stand_in([{"market": "A"}, {"market": "B"}], {"A": 1.0, "B": 10.0 ** 7}, rec)
    assert [r["coins"] for r in z["events"]] == [["C1", "C2", "C3", "C4", "C5"], ["C7", "C6", "C5", "C4", "C3"]]
    assert z["coins"] == 7 and z["smaller_than_all"] == 1 and z["btc_p10"] == 9.0
    # A's 20 books weigh 1/20 each (two at 1, three at 2), B's 30 begin at 3: a tenth of the weight is at 1 and 2
    assert z["p10"] == 2.0 and z["p50"] == 4.0
    assert eb.quantile(np.array([3.0, 1.0]), np.array([1.0, 1.0]), 0.5) == 1.0


def test_recorded_reads_the_first_hour_only(tmp_path):
    day = eb.U.pit.us_of(date(2026, 11, 24))
    (tmp_path / "perps_books/hyperliquid").mkdir(parents=True)
    row = lambda slot, sz: {"slot_us": day + slot, "coin": "kPEPE", "bid_px": [99.99], "bid_sz": [sz], "ask_px": [100.01],  # noqa: E731
                            "ask_sz": [sz * 2]}
    pl.DataFrame([row(0, 1.0), row(eb.HOUR_US, 7.0)]).write_parquet(tmp_path / "perps_books/hyperliquid/2026-11-24.parquet")
    p = tmp_path / "hist/binance_um/klines_1d/symbol=1000PEPEUSDT"
    p.mkdir(parents=True)
    t = [eb.U.pit.us_of(date(2026, 11, 24) + timedelta(days=i)) for i in range(31)]
    pl.DataFrame({"open_time_us": t, "quote_volume": [5.0] * 30 + [900.0]}).write_parquet(p / "x.parquet")
    r = eb.recorded(tmp_path)["kPEPE"]
    assert (r["perp"], r["size"], r["days"], r["short"]) == ("1000PEPEUSDT", 5.0, 1, 1) and r["depth"] == [pytest.approx(99.99)]


# ---------------------------------------------------------------- the equity and the reading

def cell(net=0.3, week=0.006, liq=0, lev=1):
    return {"leverage": lev, "liquidations": liq, "net_year": net, "bid_share": 0.02, "fade_share": 0.1, "weeks": [[7, week]] * 4}


def test_needs_and_the_first_limit():
    m = eb.needs(cell(), {"bids": 100.0, "fade": 5000.0}, 1.0)
    assert m["mean"]["equity_eur"] == pytest.approx(7200) and m["mean"]["orders"] == {"bids": pytest.approx(144), "fade": pytest.approx(720)}
    assert m["mean"]["binds"] == ["bids"] and m["first"] == "bids" and m["room_eur"] == {"bids": pytest.approx(5000), "fade": pytest.approx(50000)}
    assert eb.needs({**cell(), "bid_share": 0.0}, {"bids": 100.0, "fade": 50.0}, 1.0)["first"] == "fade"
    m = eb.needs(cell(net=-0.1, week=-0.001), {"bids": 100.0, "fade": 50.0}, 1.0)
    assert m["mean"]["equity_eur"] is None is m["lower"]["equity_eur"]


def test_the_reading_is_the_registered_one():
    def read(*cs):
        for c in cs:
            c["needs"] = eb.needs(c, {"bids": 100.0, "fade": 5000.0}, 1.0)
        return eb.reading(list(cs))
    r = read(cell(week=0.0035), cell(lev=2, week=0.006))                              # 11,800 and 6,900 EUR at the lower end
    assert (r["text"], r["leverages"], r["binds"]) == ("worth following", [2], ["bids"])
    for c in (cell(liq=1), cell(week=0.003), cell(week=-0.001)):
        assert read(c)["text"] == "a side income at most"


def test_weekly_correlates_the_whole_weeks_only():
    a = {"weeks": [[7, 0.1], [7, -0.1], [7, 0.2], [2, 9.0]]}
    b = {"weeks": [[7, -0.1], [7, -0.2], [7, -0.2], [2, 9.0]]}
    w = eb.weekly(a, b)
    assert (w["weeks"], w["both_lost"], w["bids_lost"], w["fade_lost"]) == (3, 1, 1, 3)
    assert w["corr"] == pytest.approx(np.corrcoef([0.1, -0.1, 0.2], [-0.1, -0.2, -0.2])[0, 1])


def test_the_stored_result_is_what_the_report_says():
    o = json.loads((eb.RESULTS / f"{eb.NAME}.json").read_text(encoding="utf-8"))
    assert (eb.RESULTS / f"{eb.NAME}.md").read_text(encoding="utf-8") == eb.markdown(o)
    assert eb.reading([c["pair"] for c in o["cells"]]) == o["reading"] and o["trials"] == [t["id"] for t in eb.TRIALS]
    assert max(*o["bids_apart"].values(), *o["fade_apart"].values(), o["fade_check"]["apart"]) <= eb.SAME
    for c in o["cells"]:                                                            # equal expected euros from each book
        p = c["pair"]
        assert p["bid_share"] * o["total"]["bids"] == pytest.approx(p["fade_share"] * o["total"]["fade"])
        assert p["earned"] is None or sum(p["earned"].values()) == pytest.approx(p["net_year"])


def test_other_fills_stop_before_the_registry(tmp_path, monkeypatch):
    reg = tmp_path / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    monkeypatch.setattr(eb, "fades_of", lambda *_: ([], {}))
    monkeypatch.setattr(eb, "rebuilt", lambda *_: [])
    with pytest.raises(SystemExit, match="not the stored ones"):
        eb.run(tmp_path, tmp_path)
    assert not reg.exists()
