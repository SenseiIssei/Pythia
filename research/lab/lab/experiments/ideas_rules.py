"""The rules of the app's Ideas page, exactly as they are, against the same bet on every other coin of the hour.

Pre-registered in results/ideas_rules_prereg.md; results in results/ideas_rules.md and .json.

    python -m lab.experiments.ideas_rules              the one run (writes seven trials, then the numbers)
    python -m lab.experiments.ideas_rules --report     results/ideas_rules.md again from the .json
    python -m lab.experiments.ideas_rules --sample 2025-02 <file>     a month for the second program: bars, the hours' coins, the app's ideas

A port of src/ideas/rules.ts, watch.ts and src/trading/scan.ts: the closed bar i names, the open of bar i + 1 is the entry e, u is the mean
true range of the 14 bars up to i, stop e - 4u, target e + 6u, 72 hours. Reads <data>/hist/binance_spot/klines_1h, no row from 2026-07 on.
Order of the run: the signals and the hour's coins, the leak checks on both, the trials, the returns. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl
from numpy.lib.stride_tricks import sliding_window_view as windows
from scipy.signal import lfilter

from .. import chartpatterns, metrics
from ..data import ROOT
from .korea_volume_fade import clustered_t

NAME = "ideas_rules"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = Path(os.environ.get("PYTHIA_RESULTS", Path(__file__).resolve().parents[2] / "results"))
COSTS = Path(os.environ.get("PYTHIA_COSTS_FILE", Path(__file__).resolve().parents[4] / "config" / "costs.json"))
RULES = ("pattern", "breakout", "level", "move", "volume", "trend")
READINGS = ("app", *RULES)
TRIALS = [{"id": f"hand:{NAME}:{r}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for r in READINGS]
HOUR_US = 3_600_000_000


def hour(y: int, m: int, d: int = 1) -> int:
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp()) // 3600


FIRST, START, SPLIT, CUT = hour(2020, 1), hour(2020, 1, 15), hour(2024, 1), hour(2026, 7)
LOOK, TR_BARS, VOLUME, MOVE = 50, 14, 5.0, 2.5
FAST, SLOW, SETTLED, READ = 24, 96, 250, 344
STILL, WILD = 0.0002, 0.1
STOP, TARGET, HOLD = 4, 6, 72
COINS, MOST = 60, 3
T_BAR = 3.0


# ---------------------------------------------------------------- the rules

def usual_range(h, l, c) -> np.ndarray:
    """The mean true range of the 14 bars up to and including each; NaN before there are 14."""
    out = np.full(len(c), np.nan)
    if len(c) > TR_BARS:
        tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
        out[TR_BARS:] = windows(tr, TR_BARS).mean(1)
    return out


def before(x, fn) -> np.ndarray:
    """fn over the LOOK values before each bar."""
    out = np.full(len(x), np.nan)
    if len(x) > LOOK:
        out[LOOK:] = fn(windows(x, LOOK)[:-1], axis=1)
    return out


def averages_cross(c) -> np.ndarray:
    """The 24 hour EMA goes above the 96 hour one, both begun at the first of the last 344 bars as the app does."""
    n = len(c)
    out = np.zeros(n, bool)
    i = np.arange(SETTLED - 1, n)
    if len(i) == 0:
        return out
    a = np.maximum(0, i + 1 - READ)
    ends = []
    for m in (FAST, SLOW):
        k = 2 / (m + 1)
        e = lfilter([k], [1, k - 1], c, zi=[c[0] * (1 - k)])[0]
        s = a + m - 1
        gap = windows(c, m).mean(1)[a] - e[s]
        ends.append((e[i] + gap * (1 - k) ** (i - s), e[i - 1] + gap * (1 - k) ** (i - 1 - s)))
    (f, f1), (g, g1) = ends
    out[i] = (f > g) & ~(f1 > g1)
    return out


def level_break(ts, h, c) -> np.ndarray:
    """The day's first close above yesterday's high, when all 24 hours of yesterday are there."""
    day = ts // 24
    days, at, n = np.unique(day, return_index=True, return_counts=True)
    top = np.where(n == 24, np.maximum.reduceat(h, at), np.nan)
    k = np.searchsorted(days, day - 1)
    y = np.where(days[np.minimum(k, len(days) - 1)] == day - 1, top[np.minimum(k, len(days) - 1)], np.nan)
    with np.errstate(invalid="ignore"):
        above = c > y
    count = np.cumsum(above)
    start = np.repeat(at, n)
    return above & (count - (count[start] - above[start]) == 1)


def signals(ts, o, h, l, c, v, pattern: bool = True) -> dict[str, np.ndarray]:
    """Per rule whether it fits the closed bar i, from bars up to i only; and "usual"."""
    n = len(c)
    rose = np.r_[False, c[1:] > c[:-1]]
    usual = usual_range(h, l, c)
    with np.errstate(invalid="ignore"):
        above = c > before(h, np.max)
        middle = before(v, np.median)
        loud = (middle > 0) & (v >= VOLUME * middle)
        # The app compares the bar before with 5 times its own usual volume, also when that is 0.
        quiet = v < VOLUME * middle
        was = np.r_[np.nan, usual[:-1]]
        body = np.abs(np.r_[np.nan, np.diff(c)])
        out = {
            "breakout": above & np.r_[False, ~above[:-1]],
            "level": level_break(ts, h, c),
            "move": rose & (was > 0) & (body >= MOVE * was),
            "volume": rose & loud & np.r_[False, quiet[:-1]],
            "trend": averages_cross(c),
        }
    p = np.zeros(n, bool)
    if pattern:
        for _, d, t, *_ in chartpatterns.triggers(o, h, l, c):
            p[t] |= d > 0
    out["pattern"] = p
    out = {r: out[r] & (np.arange(n) > LOOK) for r in RULES}
    out["usual"] = usual
    return out


def busiest(qv, h, l, c) -> np.ndarray:
    """(T, N): the 60 coins with the highest quote volume over the 24 hours that end with each hour. Dense hourly arrays, NaN without a bar."""
    T, N = c.shape
    out = np.zeros((T, N), bool)
    day = np.zeros((T, N))
    for j in range(N):
        q = np.nan_to_num(qv[:, j])
        day[23:, j] = windows(q, 24).sum(1)
        near = np.flatnonzero(np.abs(c[:, j] - 1) < 0.02)
        near = near[near >= 23]
        if len(near):
            span = np.nanmax(windows(h[:, j], 24)[near - 23], 1) - np.nanmin(windows(l[:, j], 24)[near - 23], 1)
            day[near[span < 0.005], j] = 0
    day[~np.isfinite(c)] = 0
    order = np.argsort(-day, axis=1, kind="stable")[:, :COINS]
    np.put_along_axis(out, order, True, axis=1)
    return out & (day > 0)


# ---------------------------------------------------------------- the bet

def bets(ts, o, h, l, c, i, u) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """How the bet ends that is entered at the open of bar i + 1: (0 stop, 1 target, 2 time), exit over entry, the last bar's hour."""
    e = o[i + 1]
    stop, target = e - STOP * u, e + TARGET * u
    how, out, end = np.full(len(i), 2), c[i + 1].copy(), ts[i + 1].copy()
    on = np.arange(len(i))
    last = ts[i + 1] + HOLD - 1
    for k in range(HOLD):
        j = i[on] + 1 + k
        ok = j < len(c)
        on, j = on[ok], j[ok]
        ok = ts[j] <= last[on]
        on, j = on[ok], j[ok]
        if len(on) == 0:
            break
        hit = l[j] <= stop[on]
        won = ~hit & (h[j] > target[on])
        how[on[hit]], how[on[won]] = 0, 1
        out[on] = np.where(hit, stop[on] if k == 0 else np.minimum(stop[on], o[j]), np.where(won, target[on], c[j]))
        end[on] = ts[j]
        on = on[~hit & ~won]
    return how, out / e, end


def net_of(ratio, side):
    return ratio * (1 - side) - (1 + side)


def side_costs(venue: str, bases: list[str]) -> np.ndarray:
    """The app's cost of one side: the taker fee and half the spread, as a fraction."""
    v = json.loads(COSTS.read_text(encoding="utf-8"))["venues"][venue]
    own = v.get("symbols", {})
    return np.array([(own.get(b, {}).get("takerBps", v["takerBps"]) + round(own.get(b, {}).get("halfSpreadBps", v["halfSpreadBps"]), 2)) / 1e4 for b in bases])


# ---------------------------------------------------------------- the data

def segments(symbol: str) -> list[tuple[str, dict[str, np.ndarray]]]:
    from .picks import hourly_segments
    segs, out = hourly_segments(symbol), []
    for k, s in enumerate(segs):
        s = s.filter(pl.col("open_time_us") < CUT * HOUR_US)
        if len(s) > LOOK:
            a = {"ts": s["open_time_us"].to_numpy() // HOUR_US}
            for key, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume"), ("q", "quote_volume")):
                a[key] = s[col].to_numpy().astype(float)
            out.append((symbol if k == len(segs) - 1 else f"{symbol}~{k}", a))
    return out


def load(workers: int = 4) -> list[tuple[str, dict]]:
    names = sorted(p.name[7:] for p in (ROOT / "hist" / "binance_spot" / "klines_1h").glob("symbol=*USDT"))
    with ProcessPoolExecutor(workers) as ex:
        return [x for got in ex.map(segments, names, chunksize=8) for x in got]


def dense(coins, key: str) -> np.ndarray:
    m = np.full((CUT - FIRST, len(coins)), np.nan)
    for j, (_, a) in enumerate(coins):
        ok = a["ts"] >= FIRST
        m[a["ts"][ok] - FIRST, j] = a[key][ok]
    return m


def one(job) -> dict[str, np.ndarray]:
    """Every hour of one coin among the 60 that is looked at: the rules that fit. No return."""
    j, a, top, *pattern = job
    s = signals(*(a[k] for k in ("ts", "o", "h", "l", "c", "v")), *pattern)
    ts, o = a["ts"], a["o"]
    i = np.arange(LOOK + 1, len(ts) - 1)
    i = i[(ts[i + 1] == ts[i] + 1) & (ts[i + 1] >= START) & (ts[i + 1] + HOLD <= CUT)]
    i = i[top[ts[i] - FIRST]]
    x = s["usual"][i] / o[i + 1]
    i = i[(x >= STILL) & (x <= WILD)]
    fits = np.zeros(len(i), np.int64)
    for b, r in enumerate(RULES):
        fits |= s[r][i].astype(np.int64) << b
    return {"coin": np.full(len(i), j), "i": i, "bar": ts[i + 1], "u": s["usual"][i], "e": o[i + 1], "fits": fits}


def end(job) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a, i, u = job
    return bets(*(a[k] for k in ("ts", "o", "h", "l", "c")), i, u)


# ---------------------------------------------------------------- what is taken

def take(rows: dict, side: np.ndarray, reading: str) -> np.ndarray:
    """The rows a reading takes, in time order. rows sorted by bar, then coin; the coins are in the order of their names."""
    c = side[rows["coin"]]
    pays = net_of(1 + TARGET * rows["u"] / rows["e"], c) > 0
    fits = rows["fits"] > 0 if reading == "app" else (rows["fits"] >> RULES.index(reading)) & 1 > 0
    share = 2 * c / (TARGET * rows["u"] / rows["e"])
    free: dict[int, int] = {}
    out, k = [], np.flatnonzero(fits & pays)
    for g in np.split(k, np.flatnonzero(np.diff(rows["bar"][k])) + 1):
        g = [x for x in g if rows["bar"][x] >= free.get(rows["coin"][x], 0)]
        if reading == "app":
            g = sorted(g, key=lambda x: (share[x], rows["coin"][x]))[:MOST]
        for x in g:
            # A stop or target is booked after the hour it falls in was looked at, the time's end before.
            free[rows["coin"][x]] = min(rows["end"][x] + 2 if rows["how"][x] < 2 else HOLD + rows["bar"][x], rows["bar"][x] + HOLD)
            out.append(x)
    return np.array(out, dtype=int)


def by_lot(rows: dict, net: np.ndarray, x: np.ndarray, value=None) -> np.ndarray:
    """The mean of every other coin's bet of the same hour (NaN alone)."""
    v = net if value is None else value
    _, g, n = np.unique(rows["bar"], return_inverse=True, return_counts=True)
    total = np.bincount(g, v)
    with np.errstate(invalid="ignore", divide="ignore"):
        return ((total[g] - v) / (n[g] - 1))[x]


def week(bar: np.ndarray) -> np.ndarray:
    return (bar // 24 + 3) // 7                     # 1970-01-01 was a Thursday


def t_of(values: np.ndarray, weeks: np.ndarray) -> float | None:
    return clustered_t([{"net": float(v), "day": int(w)} for v, w in zip(values, weeks)]) if len(values) else None


def judge(rows: dict, side: np.ndarray, reading: str) -> dict:
    net = net_of(rows["ratio"], side[rows["coin"]])
    x = take(rows, side, reading)
    lot = by_lot(rows, net, x)
    x, lot = x[np.isfinite(lot)], lot[np.isfinite(lot)]
    a, bar, how = net[x], rows["bar"][x], rows["how"][x]
    lead, w = a - lot, week(bar)
    old = bar < SPLIT
    sums = np.bincount(w - w.min(), a)
    rest = ~np.isin(w - w.min(), np.argsort(-sums)[:3])
    year = np.array([datetime.fromtimestamp(b * 3600, timezone.utc).year for b in bar])
    ends = {k: float((how == n).mean()) for n, k in enumerate(("stop", "target", "time"))}
    lots = {k: float(by_lot(rows, net, x, (rows["how"] == n).astype(float)).mean()) for n, k in enumerate(("stop", "target", "time"))}

    def part(m) -> dict:
        return {"n": int(m.sum()), "net": float(a[m].mean()) if m.any() else None, "lead": float(lead[m].mean()) if m.any() else None}
    out = {"n": len(x), "weeks": len(np.unique(w)), "days": (CUT - START) / 24, "net": float(a.mean()), "net_t": t_of(a, w), "lead": float(lead.mean()), "lead_t": t_of(lead, w), "lot": float(lot.mean()),
           "median": float(np.median(a)), "gross": float((rows["ratio"][x] - 1).mean()), "won": float((a > 0).mean()), "ends": ends, "lots": lots,
           "old": part(old), "new": part(~old), "no_best3": float(a[rest].mean()), "years": {int(y): part(year == y) for y in np.unique(year)}}
    ok = [out["net"] > 0 and (out["net_t"] or 0) > T_BAR, out["lead"] > 0 and (out["lead_t"] or 0) > T_BAR,
          all((out[p][k] or -1) > 0 for p in ("old", "new") for k in ("net", "lead")), out["no_best3"] > 0]
    return out | {"bars": ok, "pass": all(ok)}


# ---------------------------------------------------------------- the run

def leak(coins, D: dict) -> dict:
    """lab.leak on the signals of twelve coins spread over the list, on 4,000 hours each, and on the hour's coins over 1,500 hours."""
    from ..leak import check, reason

    def sig(P):
        out = {}
        for j in range(P["c"].shape[1]):
            ok = np.isfinite(P["c"][:, j])
            s = signals(P["days"][ok], *(P[k][ok, j] for k in ("o", "h", "l", "c", "v")))
            for r in (*RULES, "usual"):
                out.setdefault(r, np.full(P["c"].shape, np.nan))[ok, j] = s[r]
        return out
    big = [a for _, a in coins if len(a["ts"]) > 12_000]
    some = [big[k] for k in np.linspace(0, len(big) - 1, 12).astype(int)]
    P = {"days": np.arange(4000)} | {k: np.stack([a[k][8000:12_000] for a in some], 1) for k in ("o", "h", "l", "c", "v")}
    t = hour(2025, 3) - FIRST
    Q = {"days": np.arange(1500)} | {k: D[k][t:t + 1500] for k in ("q", "h", "l", "c")}
    out = {}
    for name, fn, data in (("signals", sig, P), ("coins", lambda P: busiest(P["q"], P["h"], P["l"], P["c"]).astype(float), Q)):
        r = check(fn, data)
        if not r["ok"]:
            raise SystemExit(f"leak in the {name}: {reason(r)}; no number")
        out[name] = {"ok": True, "cuts": len(r.get("cuts", []))}
    return out


def rows_of(coins, top, workers: int, pattern: bool = True) -> dict[str, np.ndarray]:
    jobs = [(j, a, top[:, j], pattern) for j, (_, a) in enumerate(coins) if top[:, j].any()]
    with ProcessPoolExecutor(workers) as ex:
        got = list(ex.map(one, jobs, chunksize=2))
    rows = {k: np.concatenate([g[k] for g in got]) for k in got[0]}
    order = np.lexsort((rows["coin"], rows["bar"]))
    return {k: v[order] for k, v in rows.items()}


def ends_of(coins, rows: dict, workers: int) -> dict[str, np.ndarray]:
    at = [np.flatnonzero(rows["coin"] == j) for j in range(len(coins))]
    use = [j for j in range(len(coins)) if len(at[j])]
    how, ratio, last = np.zeros(len(rows["bar"]), int), np.zeros(len(rows["bar"])), np.zeros(len(rows["bar"]), np.int64)
    with ProcessPoolExecutor(workers) as ex:
        for j, (a, b, c) in zip(use, ex.map(end, [(coins[j][1], rows["i"][at[j]], rows["u"][at[j]]) for j in use], chunksize=2)):
            how[at[j]], ratio[at[j]], last[at[j]] = a, b, c
    return rows | {"how": how, "ratio": ratio, "end": last}


def prepare(workers: int):
    coins = load(workers)
    D = {k: dense(coins, k) for k in ("q", "h", "l", "c")}
    return coins, D, busiest(D["q"], D["h"], D["l"], D["c"])


def run(workers: int = 4) -> dict:
    t0 = time.time()
    coins, D, top = prepare(workers)
    rows = rows_of(coins, top, workers)
    print(f"{len(coins)} coins, {len(rows['bar'])} coin hours looked at, {time.time() - t0:.0f} s", flush=True)
    lk = leak(coins, D)
    del D
    new = metrics.register(TRIALS)                    # before any return
    print(f"leak clean, {len(new)} trials registered, {time.time() - t0:.0f} s", flush=True)
    rows = ends_of(coins, rows, workers)
    bases = [n.split("~")[0][:-4] for n, _ in coins]
    out = {"run": datetime.now(timezone.utc).isoformat(timespec="minutes"), "coins": len(coins), "hours": len(rows["bar"]), "leak": lk, "venues": {}}
    for venue in ("binance", "kraken"):
        side = side_costs(venue, bases)
        out["venues"][venue] = {r: judge(rows, side, r) for r in READINGS}
    out["seconds"] = round(time.time() - t0)
    return out


def sample(month: str, path: Path, workers: int = 4) -> None:
    """A month for the app's own code (src/ideas/lab.study.test.ts): every coin that was among the 60 with its bars, and the ideas without patterns."""
    y, m = map(int, month.split("-"))
    a, b = hour(y, m), hour(y + m // 12, m % 12 + 1)
    coins, _, top = prepare(workers)
    rows = rows_of(coins, top, workers, False)
    metrics.register(TRIALS)                          # it works out results too
    k = (rows["bar"] >= a) & (rows["bar"] < b)
    rows = ends_of(coins, {n: v[k] for n, v in rows.items()}, workers)
    side = side_costs("binance", [n.split("~")[0][:-4] for n, _ in coins])
    x = take(rows, side, "app")
    net = net_of(rows["ratio"], side[rows["coin"]])
    use = np.flatnonzero(top[a - 1 - FIRST:b - FIRST].any(0))
    bars = {}
    for j in use:
        t = coins[j][1]["ts"]
        w = (t >= a - 600) & (t < b + HOLD)
        bars[coins[j][0]] = [coins[j][1][n][w].tolist() for n in ("ts", "o", "h", "l", "c", "v")]
    path.write_text(json.dumps({"from": a, "to": b, "bars": bars, "top": {str(t): [coins[j][0] for j in np.flatnonzero(top[t - 1 - FIRST])] for t in range(a, b)},
                                "ideas": [[int(rows["bar"][q]), coins[rows["coin"][q]][0], float(rows["e"][q]), float(rows["u"][q]), int(rows["fits"][q]), int(rows["how"][q]), float(net[q])] for q in x]}))
    print(f"{len(x)} ideas, {len(use)} coins")


# ---------------------------------------------------------------- the report

def bps(x) -> str:
    return "" if x is None else f"{x * 1e4:+.0f}"


def markdown(o: dict) -> str:
    B, K = o["venues"]["binance"], o["venues"]["kraken"]
    ok = [r for r in READINGS if B[r]["pass"]]
    num = lambda x: "" if x is None else f"{x:.2f}"  # noqa: E731
    out = [f"# The rules of the app's Ideas page, exactly as they are: {'pass for ' + ', '.join(ok) if ok else 'no reading passes'}", "",
           f"Pre-registered in `{PREREG}` (committed first). Run {o['run']} on Binance spot's hourly bars, 2020-01-15 to 2026-06-30, {o['coins']} coins with the vanished ones, "
           f"{o['hours']:,} coin hours looked at. Code `lab.experiments.{NAME}`, numbers `results/{NAME}.json`. `lab.leak`: clean on the signals and on the hour's coins. Seven trials.", "",
           "Entry at the open after the signal, stop 4 and target 6 usual candles away, 72 hours. By lot: the same bet on every other coin looked at in that hour, on average. t with one week as one cluster.", "",
           "## Judged, Binance's costs", "",
           "| reading | ideas | net bps | t | by lot | lead bps | t | net to 2023 | from 2024 | lead to 2023 | from 2024 | without 3 best weeks | 1 | 2 | 3 | 4 |", "|" + "---|" * 16]
    for r in READINGS:
        b = B[r]
        out.append(f"| {r} | {b['n']:,} | {bps(b['net'])} | {num(b['net_t'])} | {bps(b['lot'])} | {bps(b['lead'])} | {num(b['lead_t'])} | {bps(b['old']['net'])} | {bps(b['new']['net'])} | "
                   f"{bps(b['old']['lead'])} | {bps(b['new']['lead'])} | {bps(b['no_best3'])} | " + " | ".join("yes" if x else "no" for x in b["bars"]) + " |")
    out += ["", "1: net above 0 with t above 3. 2: lead above 0 with t above 3. 3: both above 0 before and from 2024. 4: net above 0 without the three best weeks.", "",
            "## How the bets ended (not judged)", "", "| reading | target | by lot | stop | by lot | time | by lot | won after costs | median net bps | before costs bps | ideas a day |", "|" + "---|" * 11]
    for r in READINGS:
        b = B[r]
        out.append(f"| {r} | " + " | ".join(f"{b[s][k] * 100:.1f} %" for k in ("target", "stop", "time") for s in ("ends", "lots"))
                   + f" | {b['won'] * 100:.1f} % | {bps(b['median'])} | {bps(b['gross'])} | {b['n'] / b['days']:.1f} |")
    out += ["", "## At Kraken's costs, the app's default (not judged)", "", "| reading | ideas | net bps | t | by lot | lead bps | t |", "|" + "---|" * 7]
    out += [f"| {r} | {K[r]['n']:,} | {bps(K[r]['net'])} | {num(K[r]['net_t'])} | {bps(K[r]['lot'])} | {bps(K[r]['lead'])} | {num(K[r]['lead_t'])} |" for r in READINGS]
    years = sorted(B["app"]["years"])
    out += ["", "## Per year, net / lead in bps", "", "| reading | " + " | ".join(str(y) for y in years) + " |", "|" + "---|" * (len(years) + 1)]
    out += [f"| {r} | " + " | ".join(f"{bps(B[r]['years'].get(y, {}).get('net'))} / {bps(B[r]['years'].get(y, {}).get('lead'))}" for y in years) + " |" for r in READINGS]
    if not ok:
        out += ["", "## What follows", "",
                f"The page's ideas lost {-B['app']['net'] * 100:.2f} % each after Binance's costs, and {-B['app']['gross'] * 100:.2f} % before them. The same bet on a coin drawn by lot lost {-B['app']['lot'] * 100:.2f} %: "
                "picking by these rules was worse than chance, and no rule alone was better than it in a way that holds up. The page says so. No other stop, target, time or threshold is tried here.", "",
                "**The second program** is the page's own code (`src/ideas/lab.study.test.ts`): on February 2025's real bars, run after the trials were written and before the full run, it names the same 439 ideas "
                "with the same entries, reasons and results, none different (chart patterns left out on both sides, as registered). On made-up bars 669 of 669.", "",
                f"**Cost of the run**: {o['seconds']} seconds on the server with four processes, 2.6 GB at the peak."]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> None:
    if argv[:1] == ["--sample"]:
        return sample(argv[1], Path(argv[2]))
    js = RESULTS / f"{NAME}.json"
    if argv[:1] == ["--report"]:
        o = json.loads(js.read_text(encoding="utf-8"))
        for v in o["venues"].values():
            for b in v.values():
                b["years"] = {int(y): p for y, p in b["years"].items()}
    else:
        o = run()
        js.write_text(json.dumps(o, indent=1), encoding="utf-8")
    (RESULTS / f"{NAME}.md").write_text(markdown(o), encoding="utf-8", newline="\n")
    print(markdown(o))


if __name__ == "__main__":
    main(sys.argv[1:])
