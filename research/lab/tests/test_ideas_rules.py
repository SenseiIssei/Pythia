"""The Ideas page's rules as the lab measures them, on made-up bars."""

import json

import numpy as np
import pytest

from lab.experiments import ideas_rules as I
from lab.ops import trial_audit

T0 = I.hour(2025, 2, 3)          # a Monday, 00:00


def bars(n=100, at=None, base=100.0, end=T0 + 14):
    """n quiet closed bars around base, the last one opening at `end`; at = {back: {...}} changes some, 1 is the last."""
    c = np.full(n, base)
    o = np.full(n, base)
    v = np.full(n, 10.0)
    for b, r in (at or {}).items():
        c[n - b], o[n - b], v[n - b] = r.get("c", base), r.get("o", base), r.get("v", 10.0)
    h, l = np.maximum(o, c) + 0.5, np.minimum(o, c) - 0.5
    for b, r in (at or {}).items():
        h[n - b], l[n - b] = r.get("h", h[n - b]), r.get("l", l[n - b])
    return np.arange(end - n + 1, end + 1), o, h, l, c, v


def fits(b, i=-1):
    s = I.signals(*b)
    return [r for r in I.RULES if r != "pattern" and s[r][i]]


def test_each_rule_fits_the_bar_that_did_it():
    assert fits(bars()) == []
    assert fits(bars(at={1: {"c": 101}})) == ["breakout", "level"]
    assert fits(bars(at={2: {"c": 101}, 1: {"o": 101, "c": 101.1}})) == []                       # the second bar above
    assert fits(bars(at={1: {"c": 102.5, "h": 102.5}})) == ["breakout", "level", "move"]          # 2.5 usual bars of 1
    assert "move" not in fits(bars(at={1: {"c": 102.49, "h": 102.5}}))
    assert fits(bars(at={1: {"c": 100.1, "v": 50}})) == ["volume"]
    assert fits(bars(at={1: {"c": 100.1, "v": 49.9}})) == []
    assert fits(bars(at={2: {"v": 50}, 1: {"c": 100.1, "v": 50}})) == []                          # not the first loud one
    assert fits(bars(at={1: {"c": 97, "v": 90}})) == []                                           # down is no idea
    assert fits(bars(n=51, at={1: {"c": 101}})) == [] and fits(bars(n=52, at={1: {"c": 101}})) == ["breakout", "level"]


def test_yesterdays_high_needs_the_whole_day_and_counts_once():
    ts, o, h, l, c, v = bars(at={1: {"c": 101}})
    keep = ts != T0 - 6
    assert fits([x[keep] for x in (ts, o, h, l, c, v)]) == ["breakout"]
    s = I.signals(*bars(at={5: {"c": 101}, 1: {"c": 101}}))["level"]
    assert s[-5] and not s[-1]


def test_the_average_is_the_one_of_the_last_344_bars():
    rng = np.random.default_rng(3)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 900)))

    def slow(x, m):
        k, e = 2 / (m + 1), np.mean(x[:m])
        out = [e]
        for p in x[m:]:
            e = p * k + e * (1 - k)
            out.append(e)
        return out[-1], out[-2]
    got = I.averages_cross(c)
    want = np.zeros(len(c), bool)
    for i in range(249, len(c)):
        x = c[max(0, i + 1 - 344):i + 1]
        (f, f1), (g, g1) = slow(x, 24), slow(x, 96)
        want[i] = f > g and not f1 > g1
    assert want.sum() > 3 and (got == want).all()


def bet(rows, u=1.0):
    ts = np.arange(len(rows) + 1) + T0
    x = np.array([[100, 100.5, 99.5, 100]] + [[r.get("o", 100), r.get("h", 100.5), r.get("l", 99.5), r.get("c", 100)] for r in rows], float).T
    how, ratio, end = I.bets(ts, *x, np.array([0]), np.array([u]))
    return int(how[0]), round(float(ratio[0]), 6), int(end[0] - T0)


def test_how_a_bet_ends():
    assert bet([{}, {"h": 106}]) == (2, 1.0, 2)                       # touched is not through
    assert bet([{}, {"h": 106.1}]) == (1, 1.06, 2)
    assert bet([{}, {"h": 120, "l": 90}]) == (0, 0.96, 2)             # both in one hour is the stop
    assert bet([{}, {"o": 92, "h": 93, "l": 90, "c": 92}]) == (0, 0.92, 2)
    assert bet([{"l": 90}]) == (0, 0.96, 1)
    assert bet([{}] * 71 + [{"c": 100.5}, {"h": 200}]) == (2, 1.005, 72)
    assert bet([{}, {"c": 99}]) == (2, 0.99, 2)                       # a coin that ends: its last close


def rows(*r):
    """(bar, coin, fits, how, end, u, ratio)"""
    a = np.array(r, float).T
    k = {"bar": a[0].astype(int), "coin": a[1].astype(int), "fits": a[2].astype(int), "how": a[3].astype(int), "end": a[4].astype(int), "u": a[5], "ratio": a[6]}
    return k | {"e": np.full(len(r), 100.0)}


def test_the_app_takes_three_an_hour_the_cheapest_first_and_none_twice():
    side = np.full(6, 0.001)
    r = rows(*[(T0, j, 2, 2, T0 + 71, 1 + j / 10, 1) for j in range(5)], (T0 + 1, 4, 2, 2, 0, 9, 1), (T0 + 72, 4, 2, 2, 0, 1, 1))
    assert I.take(r, side, "app").tolist() == [4, 3, 2, 6]
    assert I.take(r, side, "breakout").tolist() == [0, 1, 2, 3, 4, 6]
    assert I.take(r, side, "trend").tolist() == []
    # A stop in the hour T0 + 5 is booked once that hour was looked at: the next idea comes an hour later.
    s = rows((T0, 0, 2, 0, T0 + 5, 1, 1), (T0 + 6, 0, 2, 2, 0, 1, 1), (T0 + 7, 0, 2, 2, 0, 1, 1))
    assert I.take(s, side, "app").tolist() == [0, 2]
    # One in the last hour: the 72 hours are over anyway.
    assert I.take(rows((T0, 0, 2, 0, T0 + 71, 1, 1), (T0 + 72, 0, 2, 2, 0, 1, 1)), side, "app").tolist() == [0, 1]
    # Where the target does not pay the costs there is no idea.
    assert I.take(rows((T0, 0, 2, 2, T0, 0.03, 1)), side, "app").tolist() == []


def test_by_lot_is_the_mean_of_the_others_of_the_hour():
    r = rows((T0, 0, 2, 2, 0, 1, 1), (T0, 1, 0, 2, 0, 1, 1), (T0, 2, 0, 2, 0, 1, 1), (T0 + 1, 0, 2, 2, 0, 1, 1))
    got = I.by_lot(r, np.array([0.5, 0.1, 0.3, 0.2]), np.array([0, 3]))
    assert got[0] == pytest.approx(0.2) and np.isnan(got[1])


def test_the_sixty_busiest_without_the_coins_that_are_a_dollar():
    T, N = 30, 63
    q = np.tile(np.arange(N, dtype=float) + 1, (T, 1))
    c = np.full((T, N), 5.0)
    c[:, 62] = 1.0
    h, l = c + 0.002, c - 0.002
    c[29, 61] = np.nan
    top = I.busiest(q, h, l, c)
    assert not top[:23].any() and not top[25, 62] and top[25].sum() == 60 and top[25, 2:62].all()
    assert not top[29, 61] and top[29, 1]


def test_the_verdict_and_its_bars():
    side = np.zeros(2)
    n = 400
    bar = np.repeat(I.hour(2023, 1, 2) + np.arange(n) * 96, 2)
    good = np.tile([0.02, 0.0], n) + np.random.default_rng(1).normal(0, 0.002, 2 * n)
    r = {"bar": bar, "coin": np.tile([0, 1], n), "fits": np.tile([2, 0], n), "how": np.full(2 * n, 2), "end": bar + 71, "u": np.ones(2 * n), "e": np.full(2 * n, 100.0), "ratio": 1 + good}
    v = I.judge(r, side, "app")
    assert v["pass"] and v["n"] == n and v["lead"] == pytest.approx(0.02, abs=5e-4)
    late = dict(r, ratio=np.where(bar < I.SPLIT, 1 + good, 1 - good))
    assert I.judge(late, side, "app")["bars"][2] is False
    few = dict(r, ratio=np.where((np.arange(2 * n) == 10), 9.0, 1 - np.abs(good)))
    w = I.judge(few, side, "app")
    assert w["net"] > 0 and w["bars"] == [False, False, False, False]


def test_nothing_from_july_2026_on_and_seven_trials():
    assert I.CUT * I.HOUR_US == 1_782_864_000_000_000
    assert [t["id"].split(":")[-1] for t in I.TRIALS] == ["app", "pattern", "breakout", "level", "move", "volume", "trend"]
    line = [r for r in trial_audit.DECLARED if r[0] == I.NAME]
    assert line and line[0][2] == 7 and trial_audit.quote_ok(line[0][3], line[0][4])
    a = dict(zip(("ts", "o", "h", "l", "c", "v"), bars(n=200, end=I.CUT - 1)))
    got = I.one((0, a, np.ones(I.CUT - I.FIRST, bool)))
    assert got["bar"].max() + I.HOLD == I.CUT and got["e"].tolist() == [100.0] * len(got["bar"])


def test_costs_are_the_apps():
    v = json.loads(I.COSTS.read_text(encoding="utf-8"))["venues"]["binance"]
    assert I.side_costs("binance", ["BTC", "NOPE"]) == pytest.approx([(10 + round(v["symbols"]["BTC"]["halfSpreadBps"], 2)) / 1e4, 0.002])


def test_no_signal_moves_with_a_later_bar():
    from lab.leak import check
    rng = np.random.default_rng(5)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (700, 2)), 0))
    P = {"days": np.arange(700) + T0, "o": np.vstack([c[:1], c[:-1]]), "h": c * 1.01, "l": c * 0.985, "c": c, "v": rng.exponential(10, (700, 2))}

    def sig(P, ahead=0):
        out = {}
        for j in range(2):
            s = I.signals(P["days"], *(P[k][:, j] for k in ("o", "h", "l", "c", "v")))
            for r in I.RULES:
                out.setdefault(r, np.zeros((len(P["days"]), 2)))[:, j] = np.roll(s[r], -ahead)
        return out
    assert check(sig, P)["ok"]
    assert not check(lambda P: sig(P, 1), P)["ok"]
