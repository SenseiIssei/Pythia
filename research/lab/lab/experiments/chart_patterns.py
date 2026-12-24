"""CP1: do classic chart patterns reach their target more often than chance, and do they pay after costs?
As pre-registered in results/chart_patterns_prereg.md.

    python -m lab.experiments.chart_patterns --set C1       # one set (C1, C4, CD, EF, SP): trades to <out>/cp1/
    python -m lab.experiments.chart_patterns --minutes      # the cost share of 5 and 15 minute bars, no outcome
    python -m lab.experiments.chart_patterns --report       # every test over the five sets, results/chart_patterns.md

Every trigger of lab.chartpatterns on an eligible bar becomes a trade at the next open with the pattern's own target,
invalidation and length; ten other eligible instruments enter on the same bar with the same distances in their own
average range. PYTHIA_AGENT_OUT holds the panel cache and the trade tables, PYTHIA_RESULTS the markdown.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl
from scipy import stats

from .. import chartpatterns as cp
from ..chartpatterns import shapes
from ..metrics import dsr, trial_pool
from . import fam_common as fc

NAME = "chart_patterns"
SETS = ("C1", "C4", "CD", "EF", "SP")
CRYPTO = ("C1", "C4", "CD")
MARKET = {"C1": ("crypto", "1h"), "C4": ("crypto", "4h"), "CD": ("crypto", "1d"), "EF": ("etf", "1d"), "SP": ("stocks", "1d")}
HOUR_US, DAY_US = fc.HOUR_US, fc.DAY_US
BAR_US = {"C1": HOUR_US, "C4": 4 * HOUR_US, "CD": DAY_US}
NEED_HOURS = {"C1": 1, "C4": 3, "CD": 20}
TOP, TWIN = 50, 120
LOCKBOX = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp() * 1e6)       # nothing from here on is read
CRYPTO_COST = 0.0006
CONTROLS, MIN_CONTROLS, SEED = 10, 5, 7
MIN_DIST = 0.5
MIN_IS, SCREEN_T, MIN_OOS, ALPHA = 100, 2.0, 50, 0.05
SLOTS = 20
MAX_COST_SHARE = 0.10
YEARS_OK = {"crypto": 2, "eq": 7}
RESULTS = Path(os.environ.get("PYTHIA_RESULTS", Path(__file__).resolve().parents[2] / "results"))
OUT = fc.OUT / "cp1"
SIG = [f"{n}:{d}" for n, d in cp.SIGNALS]


@dataclass
class Grid:
    name: str
    ts: np.ndarray           # (T,) bar start, us
    names: list[str]
    o: np.ndarray            # (T, N)
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    elig: np.ndarray         # a signal on this bar may be traded
    twin: np.ndarray | None
    prio: np.ndarray         # liquidity, for the book's slots
    cost: np.ndarray         # (N,) a side
    sell_fee: float
    fund: np.ndarray | None  # (T + 1, N) funding paid by a long from the first bar's start to bar t's start
    start: int               # first in-sample bar's time
    split: int
    atr: np.ndarray | None = None
    v: np.ndarray | None = None        # dollar volume, only when asked for (CV1)

    def finish(self) -> "Grid":
        c = self.c
        fin = np.isfinite(c)
        T = len(self.ts)
        idx = np.arange(T)[:, None]
        self.last = np.where(fin.any(0), T - 1 - np.argmax(fin[::-1], 0), -1)
        f = np.maximum.accumulate(np.where(fin, idx, 0), axis=0)
        self.px = np.where(idx >= np.where(fin.any(0), np.argmax(fin, 0), T)[None, :], np.take_along_axis(c, f, 0), np.nan)
        return self


# ---------------------------------------------------------------- data

def ranks(P: fc.Panel) -> np.ndarray:
    ok = P.eligible & P.perp_ok
    score = np.where(ok, P.adv28, -np.inf)
    r = np.argsort(np.argsort(-score, axis=1, kind="stable"), axis=1, kind="stable")
    return np.where(ok, r, 1 << 20)


def crypto_bars(ticker: str, wanted: set, bar_us: int, need: int) -> list[tuple[str, pl.DataFrame]]:
    from .picks import hourly_segments
    out = []
    segs = hourly_segments(ticker)
    for k, seg in enumerate(segs):
        name = ticker if k == len(segs) - 1 else f"{ticker}~{k}"
        if name not in wanted:
            continue
        b = (seg.filter(pl.col("open_time_us") < LOCKBOX).with_columns(ts=(pl.col("open_time_us") // bar_us) * bar_us)
             .group_by("ts", maintain_order=True)
             .agg(o=pl.col("open").first(), h=pl.col("high").max(), l=pl.col("low").min(), c=pl.col("close").last(),
                  v=pl.col("quote_volume").sum(), n=pl.len())
             .filter(pl.col("n") >= need))
        out.append((name, b))
    return out


def crypto(which: str, volume: bool = False) -> Grid:
    P = fc.panel_from(fc.build_daily_panel().filter(pl.col("day") < LOCKBOX))
    r = ranks(P)
    cols = np.flatnonzero((r < TWIN).any(0))
    names = [P.names[j] for j in cols]
    pos = {n: i for i, n in enumerate(names)}
    bar = BAR_US[which]
    t0 = int(P.days[0])
    ts = np.arange(t0, min(int(P.days[-1]) + DAY_US, LOCKBOX), bar, dtype=np.int64)
    m = {k: np.full((len(ts), len(names)), np.nan) for k in ("ohlcv" if volume else "ohlc")}
    tick = sorted({n.split("~")[0] for n in names})
    with ThreadPoolExecutor(4) as ex:
        for got in ex.map(lambda s: crypto_bars(s, set(names), bar, NEED_HOURS[which]), tick):
            for n, b in got:
                x = (b["ts"].to_numpy() - t0) // bar
                ok = (x >= 0) & (x < len(ts))
                for k in m:
                    m[k][x[ok], pos[n]] = b[k].to_numpy()[ok]
    d = (ts + bar - t0) // DAY_US - 1                       # the last complete UTC day at the bar's close
    dc = np.clip(d, 0, P.T - 1)
    rr = np.where((d >= 0)[:, None], r[dc][:, cols], 1 << 20)
    live = np.isfinite(m["c"])
    # Funding by the hour, a day's sum spread evenly over it.
    f = P.funding[:, cols]
    cum = np.concatenate([np.zeros((1, len(cols))), np.cumsum(f, 0)])
    edge = np.append(ts, ts[-1] + bar) - t0
    day, part = np.minimum(edge // DAY_US, P.T), (edge % DAY_US) / DAY_US
    fund = cum[day] + part[:, None] * np.concatenate([f, np.zeros((1, len(cols)))])[day]
    return Grid(which, ts, names, m["o"], m["h"], m["l"], m["c"], live & (rr < TOP), live & (rr >= TOP) & (rr < TWIN),
                np.nan_to_num(P.adv28[dc][:, cols]), np.full(len(cols), CRYPTO_COST), 0.0, fund, fc.IS_START, fc.SPLIT, v=m.get("v")).finish()


def equities(which: str) -> Grid:
    from . import candles_data as cd
    B = cd.equities(which)[which]
    ts = B.ts.astype("datetime64[us]").astype(np.int64)
    n = int(np.searchsorted(ts, LOCKBOX))
    us = lambda d: int(d.astype("datetime64[us]").astype(np.int64))                # noqa: E731
    c = np.where(np.isfinite(B.o[:n]), B.c[:n], np.nan)
    g = Grid(which, ts[:n], B.names, B.o[:n], B.h[:n], B.l[:n], c, B.elig[:n], None, B.prio[:n], B.cost, B.sell_fee, None,
             us(cd.EQ_IS_FROM), us(cd.EQ_SPLIT), v=B.v[:n] * B.c[:n])
    return g.finish()


# ---------------------------------------------------------------- signals

def one_column(a: tuple) -> tuple[np.ndarray, list]:
    """The average range on every valid bar and the triggers of one instrument."""
    o, h, l, c = a
    idx, hh, ll, cc = cp._clean(o, h, l, c)
    atr = np.full(len(c), np.nan)
    x = 0.0
    for t in range(len(idx)):
        tr = hh[t] - ll[t] if t == 0 else max(hh[t], cc[t - 1]) - min(ll[t], cc[t - 1])
        if t < shapes.ATR_N:
            x += tr
            if t < shapes.ATR_N - 1:
                continue
            x /= shapes.ATR_N
        else:
            x += (tr - x) / shapes.ATR_N
        atr[idx[t]] = x
    k = {s: i for i, s in enumerate(cp.SIGNALS)}
    return atr, [(k[(n, d)], t, target, inv, life) for n, d, t, target, inv, life, _ in cp.triggers(o, h, l, c)]


def find(G: Grid, workers: int = 4) -> pl.DataFrame:
    """Every trigger on an eligible (or twin) bar: sig, t, j, d, target, inv, life, twin."""
    N, step = len(G.names), 8 * workers                        # a few columns at a time: map() copies all it is given
    G.atr = np.full(G.c.shape, np.nan)
    rows = []
    with ProcessPoolExecutor(workers) if workers > 1 else nullcontext() as ex:
        for j0 in range(0, N, step):
            cols = range(j0, min(N, j0 + step))
            jobs = [(G.o[:, j], G.h[:, j], G.l[:, j], G.c[:, j]) for j in cols]
            for j, (atr, ev) in zip(cols, (ex.map if ex else map)(one_column, jobs)):
                G.atr[:, j] = atr
                for k, t, target, inv, life in ev:
                    if G.elig[t, j] or (G.twin is not None and G.twin[t, j]):
                        rows.append((k, t, j, cp.SIGNALS[k][1], target, inv, life, not G.elig[t, j]))
    return pl.DataFrame(rows, schema={"sig": pl.Int16, "t": pl.Int32, "j": pl.Int32, "d": pl.Int8, "target": pl.Float64,
                                      "inv": pl.Float64, "life": pl.Int16, "twin": pl.Boolean}, orient="row")


# ---------------------------------------------------------------- trades

def trade(G: Grid, e: np.ndarray, j: np.ndarray, d: np.ndarray, entry: np.ndarray, target: np.ndarray, stop: np.ndarray,
          life: np.ndarray) -> dict:
    """Trades opened at the open of bar e at `entry`: exit price, exit bar, hit; ok False when the outcome lies beyond
    the data. The invalidation comes first on a bar that holds both; a bar opening beyond it fills at its open."""
    n, T = len(e), len(G.ts)
    end = e + life - 1
    last = G.last[j]
    gone = last < T - 1                                       # the series stopped before the data did
    ok = (e < T) & np.isfinite(entry) & ((end < T) | gone)
    stopat = np.where(gone, np.minimum(end, last), end)
    ok &= stopat >= e
    out = np.full(n, np.nan)
    bar = np.full(n, -1, dtype=np.int64)
    hit = np.zeros(n, dtype=bool)
    act = np.flatnonzero(ok)
    k = 0
    while len(act):
        x, jj, dd = e[act] + k, j[act], d[act]
        o, h, l = G.o[x, jj], G.h[x, jj], G.l[x, jj]
        far, near = np.where(dd > 0, l, h), np.where(dd > 0, h, l)
        s, g = stop[act], target[act]
        with np.errstate(invalid="ignore"):
            st = dd * (far - s) <= 0
            tg = ~st & (dd * (near - g) >= 0)
            worse = np.where(dd * (o - s) < 0, o, s)
        lastbar = ~st & ~tg & (x >= stopat[act])
        for m, price in ((st, worse), (tg, g), (lastbar, G.px[x, jj])):
            out[act[m]], bar[act[m]] = price[m], x[m]
        hit[act[tg]] = True
        act = act[~(st | tg | lastbar)]
        k += 1
    return {"ok": ok & np.isfinite(out), "exit": out, "bar": bar, "hit": hit}


def controls(rng: np.random.Generator, t: np.ndarray, j: np.ndarray, usable: np.ndarray) -> np.ndarray:
    """(n, CONTROLS) other usable instruments of each event's bar, drawn without replacement; -1 where there are fewer."""
    out = np.full((len(t), CONTROLS), -1, dtype=np.int64)
    order = np.argsort(t, kind="stable")
    cuts = np.flatnonzero(np.diff(t[order])) + 1
    for g in np.split(order, cuts):
        if not len(g):
            continue
        pool = np.flatnonzero(usable[t[g[0]]])
        u = rng.random((len(g), len(pool)))
        u[pool[None, :] == j[g][:, None]] = 2.0
        k = min(CONTROLS, len(pool))
        best = np.argsort(u, axis=1)[:, :k]
        pick = pool[best]
        pick[np.take_along_axis(u, best, 1) >= 2.0] = -1
        out[g[:, None], np.arange(k)[None, :]] = pick
    return out


def costs(G: Grid, e, bar, j, d) -> tuple[np.ndarray, np.ndarray]:
    """(fees and slippage, funding) of a round trip as fractions of the entry price."""
    fee = 2 * G.cost[j] + G.sell_fee
    fund = np.zeros(len(e)) if G.fund is None else d * (G.fund[bar + 1, j] - G.fund[e, j])
    return fee, fund


def outcomes(G: Grid, ev: pl.DataFrame, twin: bool, late: int = 0) -> pl.DataFrame:
    """One row a trade with its result and the random entries' (late: entered that many bars later, no random ones)."""
    ev = ev.filter(pl.col("twin") == twin)
    t, j, d, life = (ev[k].to_numpy().astype(np.int64) for k in ("t", "j", "d", "life"))
    keep = t + 1 + late < len(G.ts)
    t, j, d, life = t[keep], j[keep], d[keep], life[keep]
    sig, target, inv = (ev[k].to_numpy()[keep] for k in ("sig", "target", "inv"))
    e = t + 1 + late
    entry, A = G.o[e, j], G.atr[t, j]
    with np.errstate(invalid="ignore", divide="ignore"):
        a, b = d * (target - entry) / A, d * (entry - inv) / A
        take = (a >= MIN_DIST) & (b >= MIN_DIST)
    skipped = int((~take).sum())
    t, j, d, life, sig, target, inv, e, entry, a, b = (x[take] for x in (t, j, d, life, sig, target, inv, e, entry, a, b))
    r = trade(G, e, j, d, entry, target, inv, life)
    risk = d * (entry - inv) / entry
    gross = d * (r["exit"] - entry) / entry
    fee, fund = costs(G, e, r["bar"], j, d)
    cols = {"sig": sig, "t": t, "j": j, "d": d, "life": life, "e": e, "bar": r["bar"], "ok": r["ok"], "hit": r["hit"],
            "entry": entry, "exit": r["exit"], "gross": gross, "risk": risk, "fee": fee, "fund": fund}
    if not late:
        n = len(t)
        base = G.twin if twin else G.elig
        nxt = np.zeros_like(base)
        nxt[:-1] = np.isfinite(G.o[1:])
        q = controls(np.random.default_rng(SEED), t, j, base & nxt & np.isfinite(G.atr) & (G.atr > 0))
        jj = np.where(q >= 0, q, 0).ravel()
        rep = lambda x: np.repeat(x, CONTROLS)                                     # noqa: E731
        ce = G.o[rep(e), jj]
        cA, cd, ca, cb = G.atr[rep(t), jj], rep(d), rep(a), rep(b)
        s = trade(G, rep(e), jj, cd, ce, ce + cd * ca * cA, ce - cd * cb * cA, rep(life))
        good = (s["ok"] & (q.ravel() >= 0)).reshape(n, CONTROLS)
        H = np.where(good, s["hit"].reshape(n, CONTROLS), 0.0)
        R = np.where(good, (cd * (s["exit"] - ce) / (cb * cA)).reshape(n, CONTROLS), 0.0)
        m = good.sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            cols |= {"nc": m, "c_hit": H.sum(1) / m, "c_R": R.sum(1) / m,
                     "p_ok": good[:, 0] & (m > MIN_CONTROLS), "p_hit": H[:, 0] - (H.sum(1) - H[:, 0]) / (m - 1),
                     "p_R": R[:, 0] - (R.sum(1) - R[:, 0]) / (m - 1)}
    f = pl.DataFrame(cols).with_columns(ts=pl.Series(G.ts[t]), end=pl.Series(G.ts[np.minimum(t + life, len(G.ts) - 1)]))
    f = f.filter(pl.col("ok") & (pl.col("ts") >= G.start))
    # A trade whose holding limit crosses the split belongs to neither window.
    f = f.with_columns(oos=pl.col("ts") >= G.split).filter(pl.col("oos") | (pl.col("end") < G.split))
    return f.with_columns(skipped=pl.lit(skipped))


# ---------------------------------------------------------------- statistics

def cluster(ts: np.ndarray, how: str) -> np.ndarray:
    d = ts.astype("datetime64[us]")
    if how == "week":
        return d.astype("datetime64[D]").astype(np.int64) // 7
    m = d.astype("datetime64[M]").astype(np.int64)
    return m // 3 if how == "quarter" else m


def cluster_t(x: np.ndarray, g: np.ndarray) -> tuple[float, float, int]:
    """(mean, t, clusters) of trades with the error clustered in calendar time."""
    if len(x) < 3:
        return float("nan"), float("nan"), 0
    m = float(x.mean())
    _, k = np.unique(g, return_inverse=True)
    n = int(k.max()) + 1
    if n < 3:
        return m, float("nan"), n
    u = np.bincount(k, x - m)
    se = math.sqrt(n / (n - 1) * float(u @ u)) / len(x)
    return m, (m / se if se > 0 else float("nan")), n


def p_of(t: float, clusters: int) -> float:
    return float(stats.t.sf(t, clusters - 1)) if clusters > 2 and math.isfinite(t) else 1.0


def holm(p: list[float], alpha: float = ALPHA) -> list[bool]:
    order, ok = np.argsort(p, kind="stable"), [False] * len(p)
    for i, k in enumerate(order):
        if p[k] > alpha / (len(p) - i):
            break
        ok[k] = True
    return ok


def cell(f: pl.DataFrame, which: str) -> dict:
    """The numbers of one signal in one window."""
    n = f.height
    if not n:
        return {"n": 0}
    x = {k: f[k].to_numpy() for k in ("hit", "gross", "risk", "fee", "fund", "ts")}
    net = x["gross"] - x["fee"] - x["fund"]
    daily = which not in ("C1", "C4")
    _, nt, _ = cluster_t(net, cluster(x["ts"], "quarter" if daily else "month"))
    r = {"n": n, "hit": float(x["hit"].mean()), "gross_bps": float(x["gross"].mean() * 1e4), "net_bps": float(net.mean() * 1e4),
         "net_t": nt, "breakeven_bps": float((x["gross"] - x["fund"]).mean() / 2 * 1e4), "win": float((net > 0).mean()),
         "risk_bps": float(np.median(x["risk"]) * 1e4), "double_bps": float((net - x["fee"]).mean() * 1e4)}
    if "nc" in f.columns:
        ok = f["nc"].to_numpy() >= MIN_CONTROLS
        g = cluster(x["ts"][ok], "month" if daily else "week")
        r["random"] = float(f["c_hit"].to_numpy()[ok].mean()) if ok.any() else float("nan")
        for key, y in (("dhit", x["hit"][ok] - f["c_hit"].to_numpy()[ok]),
                       ("dR", (x["gross"] / x["risk"])[ok] - f["c_R"].to_numpy()[ok])):
            r[key], r[f"{key}_t"], c = cluster_t(y, g)
            r[f"{key}_p"] = p_of(r[f"{key}_t"], c)
        q = f["p_ok"].to_numpy()
        gp = cluster(x["ts"][q], "month" if daily else "week")
        for key in ("p_hit", "p_R"):
            r[f"{key}_t"] = cluster_t(f[key].to_numpy()[q], gp)[1]
    return r


def book(f: pl.DataFrame, G: Grid, lo: int, hi: int) -> np.ndarray:
    """Daily returns from lo to hi (us) of 20 equal slots filled in time order, the more liquid first."""
    d0 = lo // DAY_US
    out = np.zeros(int((hi - 1) // DAY_US - d0 + 1))
    if not f.height:
        return out
    e, b, j, d = (f[k].to_numpy().astype(np.int64) for k in ("e", "bar", "j", "d"))
    entry, ex = f["entry"].to_numpy(), f["exit"].to_numpy()
    cost = f["fee"].to_numpy() + f["fund"].to_numpy()
    free = np.full(SLOTS, -1, dtype=np.int64)                      # the bar until which each slot is taken
    day = G.ts // DAY_US - d0
    for i in np.lexsort((-G.prio[f["t"].to_numpy(), j], e)):
        s = int(np.argmin(free))
        if free[s] >= e[i]:
            continue
        free[s] = b[i]
        path = np.concatenate([[entry[i]], G.px[e[i]:b[i], j[i]], [ex[i]]])
        inc = d[i] * np.diff(path) / entry[i]
        inc[-1] -= cost[i]
        np.add.at(out, np.clip(day[e[i]:b[i] + 1], 0, len(out) - 1), inc / SLOTS)
    return out


def sharpe(x: np.ndarray, year: float) -> float:
    return float(x.mean() / x.std() * math.sqrt(year)) if len(x) and x.std() > 0 else 0.0


# ---------------------------------------------------------------- runs

def load(which: str) -> Grid:
    return crypto(which) if which in CRYPTO else equities(which)


def tradedays(G: Grid, x: np.ndarray, lo: int) -> np.ndarray:
    """The book's days on which the market traded (stock markets close, crypto does not)."""
    if G.fund is not None:
        return x
    d = np.unique(G.ts // DAY_US) - lo // DAY_US
    return x[d[(d >= 0) & (d < len(x))]]


def run_set(which: str, workers: int) -> None:
    t0 = time.time()
    G = load(which)
    print(f"{which}: {len(G.ts)} bars, {len(G.names)} instruments, {int(G.elig.sum())} eligible bars, "
          f"{int(np.isfinite(G.c).sum())} bars in all, {time.time() - t0:.0f}s", flush=True)
    ev = find(G, workers)
    print(f"{which}: {ev.height} triggers, {time.time() - t0:.0f}s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    f = outcomes(G, ev, twin=False)
    f.write_parquet(OUT / f"{which}.parquet")
    outcomes(G, ev, twin=False, late=1).write_parquet(OUT / f"{which}_late.parquet")
    if G.twin is not None:
        outcomes(G, ev, twin=True).write_parquet(OUT / f"{which}_twin.parquet")
    end = int(G.ts[-1]) + 1
    year = 365.0 if which in CRYPTO else 252.0
    books = {}
    for k, s in enumerate(SIG):
        g = f.filter(pl.col("sig") == k)
        if not g.height:
            continue
        i, o = g.filter(~pl.col("oos")), g.filter(pl.col("oos"))
        bi = tradedays(G, book(i, G, G.start, G.split), G.start)
        bo = tradedays(G, book(o, G, G.split, end), G.split)
        books[s] = {"is_sharpe": sharpe(bi, year), "oos_sharpe": sharpe(bo, year), "oos": bo.tolist()}
    elig = {w: int(G.elig[m].sum()) for w, m in (("is", (G.ts >= G.start) & (G.ts < G.split)), ("oos", G.ts >= G.split))}
    (OUT / f"{which}.json").write_text(json.dumps({"books": books, "elig": elig, "skipped": int(f["skipped"][0]) if f.height else 0,
                                                   "triggers": ev.filter(~pl.col("twin")).height,
                                                   "instruments": int(G.elig.any(0).sum())}))
    print(f"{which}: {f.height} trades, {time.time() - t0:.0f}s", flush=True)


def minutes() -> None:
    """Round trip cost over the distance to the invalidation for BTC, ETH and SOL by bar size; no outcome."""
    from ..data import ROOT
    rows = []
    for tf, src, k in (("5m", "klines_5m", 1), ("15m", "klines_5m", 3), ("1h", "klines_1h", 1)):
        shares = []
        for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            files = sorted((ROOT / "hist" / "binance_spot" / src / f"symbol={s}").glob("*.parquet"))
            files = [p for p in files if "2025-07" <= p.stem[:7] <= "2026-06"]
            if not files:
                continue
            b = pl.concat([pl.read_parquet(p, columns=["open_time_us", "open", "high", "low", "close"]) for p in files])
            bar = {"5m": 300, "15m": 900, "1h": 3600}[tf] * 1_000_000
            b = (b.filter(pl.col("open_time_us") < LOCKBOX).unique("open_time_us").sort("open_time_us")
                 .group_by((pl.col("open_time_us") // bar).alias("x"), maintain_order=True)
                 .agg(pl.col("open").first(), pl.col("high").max(), pl.col("low").min(), pl.col("close").last(), n=pl.len())
                 .filter(pl.col("n") == k))
            o, h, l, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
            for _, d, t, target, inv, _, _ in cp.triggers(o, h, l, c):
                shares.append(2 * CRYPTO_COST / (d * (c[t] - inv) / c[t]))
        rows.append({"tf": tf, "n": len(shares), "share": float(np.median(shares)) if shares else None})
        print(rows[-1], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "minutes.json").write_text(json.dumps(rows))


# ---------------------------------------------------------------- the report

def evaluate() -> dict:
    cells, meta, trials = {}, {}, []
    for w in SETS:
        f = pl.read_parquet(OUT / f"{w}.parquet")
        meta[w] = json.loads((OUT / f"{w}.json").read_text())
        for k, s in enumerate(SIG):
            g = f.filter(pl.col("sig") == k)
            if not g.height:
                continue
            cells[(w, s)] = {"is": cell(g.filter(~pl.col("oos")), w), "oos": cell(g.filter(pl.col("oos")), w)}
            trials.append({"id": f"hand:cp1:{w}:{s}", "family": "hand", "n": 1, "source": "results/chart_patterns_prereg.md",
                           "sharpe": round(meta[w]["books"][s]["is_sharpe"], 4)})
    cand = [(key, m) for key, c in cells.items() for m in ("dhit", "dR")
            if c["is"].get("n", 0) >= MIN_IS and c["is"].get(f"{m}_t", float("nan")) >= SCREEN_T]
    ps = [cells[key]["oos"].get(f"{m}_p", 1.0) if cells[key]["oos"].get("n", 0) >= MIN_OOS else 1.0 for key, m in cand]
    rejected = holm(ps)
    rows = []
    twin_done: dict = {}
    for ((w, s), m), p, r in zip(cand, ps, rejected):
        row = {"set": w, "signal": s, "test": m, "p": p, "holm": r, "twin": None, "holds": False}
        if w in CRYPTO:
            if (w, s) not in twin_done:
                g = pl.read_parquet(OUT / f"{w}_twin.parquet").filter((pl.col("sig") == SIG.index(s)) & pl.col("oos"))
                twin_done[(w, s)] = cell(g, w)
                trials.append({"id": f"hand:cp1:{w}:{s}:twin", "family": "hand", "n": 1, "sharpe": None,
                               "source": "results/chart_patterns_prereg.md"})
            row["twin"] = twin_done[(w, s)].get(m)
        row["holds"] = bool(r and (w not in CRYPTO or (row["twin"] or 0.0) > 0))
        rows.append(row)
    held = sorted({(r["set"], r["signal"]) for r in rows if r["holds"]})
    late = {}
    for w, s in held:
        g = pl.read_parquet(OUT / f"{w}_late.parquet").filter((pl.col("sig") == SIG.index(s)) & pl.col("oos"))
        late[(w, s)] = cell(g, w).get("net_bps")
        trials += [{"id": f"hand:cp1:{w}:{s}:{x}", "family": "hand", "n": 1, "sharpe": None,
                    "source": "results/chart_patterns_prereg.md"} for x in ("late", "double")]
    pool = trial_pool(extra=trials)
    final = []
    for w, s in held:
        o = cells[(w, s)]["oos"]
        g = pl.read_parquet(OUT / f"{w}.parquet").filter((pl.col("sig") == SIG.index(s)) & pl.col("oos"))
        yr = (g.with_columns(net=pl.col("gross") - pl.col("fee") - pl.col("fund"), y=pl.col("ts").cast(pl.Datetime("us")).dt.year())
              .group_by("y").agg(pl.col("net").mean()).sort("y"))
        good = int((yr["net"] > 0).sum())
        z = dsr(np.array(meta[w]["books"][s]["oos"]), pool)
        gates = {"net": o["net_bps"] > 0 and o["net_t"] >= 2, "late": (late[(w, s)] or -1) > 0, "double": o["double_bps"] > 0,
                 "years": good >= YEARS_OK["crypto" if w in CRYPTO else "eq"], "dsr": z >= 0.95}
        final.append({"set": w, "signal": s, "late_bps": late[(w, s)], "double_bps": o["double_bps"], "years": f"{good} of {yr.height}",
                      "dsr": z, "gates": gates, "tradeable": all(gates.values())})
    return {"cells": cells, "meta": meta, "candidates": rows, "final": final, "trials": trials, "pool": pool}


def _f(v, nd=1) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v:.{nd}f}"


def _pc(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.1f} %"


MARKER = "<!-- generated below by lab.experiments.chart_patterns; edit above this line only -->"


def markdown(E: dict) -> str:
    C, L = E["cells"], []
    p = E["pool"]
    L += [f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. {len(C)} cells, {len(E['trials'])} trials (family hand); "
          f"pool with them {p['n_trials']:,}, noise bar {p['sr0_annual']:.2f} a year. No bar after 2026-06-30 read.", "",
          "## Coverage", "", "| set | instruments | eligible bars in sample | out of sample | triggers | left out (too close at the open) |",
          "|---|---|---|---|---|---|"]
    for w in SETS:
        m = E["meta"][w]
        L.append(f"| {w} | {m['instruments']} | {m['elig']['is']:,} | {m['elig']['oos']:,} | {m['triggers']:,} | {m['skipped']:,} |")
    mi = OUT / "minutes.json"
    if mi.exists():
        L += ["", "Cost share (round trip of 12 bps over the median distance to the invalidation; BTC, ETH, SOL, 2025-07 to 2026-06): "
              + ", ".join(f"{r['tf']} {_pc(r['share'])} ({r['n']:,} triggers)" for r in json.loads(mi.read_text()))
              + f"; the limit is {100 * MAX_COST_SHARE:.0f} %."]
    L += ["", "## All signals together, out of sample", "",
          "Trades of every signal with at least 50 trades out of sample, each signal weighted by its trades.", "",
          "| set | signals | trades | hit | random hit | gross bps | net bps | signals with net above 0 | net t of 2 or more |",
          "|---|---|---|---|---|---|---|---|---|"]
    for w in SETS:
        o = [c["oos"] for (x, _), c in C.items() if x == w and c["oos"].get("n", 0) >= MIN_OOS]
        n = sum(x["n"] for x in o)
        av = lambda k: sum(x["n"] * x[k] for x in o) / n                                # noqa: E731,B023
        L.append(f"| {w} | {len(o)} | {n:,} | {_pc(av('hit'))} | {_pc(av('random'))} | {av('gross_bps'):.1f} | {av('net_bps'):.1f} | "
                 f"{sum(x['net_bps'] > 0 for x in o)} | {sum(x['net_t'] >= 2 for x in o)} |")
    big = [c[x] for c in C.values() for x in ("is", "oos") if c[x].get("n", 0) >= (MIN_IS if x == "is" else MIN_OOS)]
    pt = [c[k] for c in big for k in ("p_hit_t", "p_R_t") if math.isfinite(c.get(k, float("nan")))]
    rt = [c["oos"][k] for c in C.values() for k in ("dhit_t", "dR_t") if c["oos"].get("n", 0) >= MIN_OOS]
    L += ["", f"Machinery check: a random entry in the pattern's place gives t of 2 or more in {sum(t >= 2 for t in pt)} of {len(pt)} tests "
          f"({100 * sum(t >= 2 for t in pt) / max(len(pt), 1):.1f} %, about 2.5 % expected) and t of -2 or less in {sum(t <= -2 for t in pt)}. "
          f"The patterns out of sample: {sum(t >= 2 for t in rt)} of {len(rt)} at 2 or more, {sum(t <= -2 for t in rt)} at -2 or less.",
          "", "## Candidates of the in-sample screen", "",
          f"{len(E['candidates'])} tests passed the screen; {sum(r['holds'] for r in E['candidates'])} hold out of sample.", "",
          "| set | signal | test | IS trades | IS diff | IS t | OOS trades | OOS hit | random | OOS diff | OOS t | p | twin diff | OOS net bps | net t | holds |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(E["candidates"], key=lambda r: r["p"]):
        c = C[(r["set"], r["signal"])]
        i, o, m = c["is"], c["oos"], r["test"]
        u = (lambda v: _pc(v)) if m == "dhit" else (lambda v: _f(v, 3))
        L.append(f"| {r['set']} | {r['signal']} | {'hit' if m == 'dhit' else 'money'} | {i['n']:,} | {u(i[m])} | {_f(i[m + '_t'])} | "
                 f"{o.get('n', 0):,} | {_pc(o.get('hit'))} | {_pc(o.get('random'))} | {u(o.get(m))} | {_f(o.get(m + '_t'))} | {r['p']:.4f} | "
                 f"{u(r['twin'])} | {_f(o.get('net_bps'))} | {_f(o.get('net_t'))} | {'yes' if r['holds'] else 'no'} |")
    L += ["", "## Those that hold: the money gates", ""]
    if E["final"]:
        L += ["| set | signal | net above 0, t 2 | one bar late bps | costs doubled bps | years | DSR | tradeable |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {r['set']} | {r['signal']} | {'yes' if r['gates']['net'] else 'no'} | {_f(r['late_bps'])} | {_f(r['double_bps'])} | {r['years']} | "
              f"{r['dsr']:.3f} | {'yes' if r['tradeable'] else 'no'} |" for r in E["final"]]
    else:
        L.append("None holds, so none is put to them.")
    for w in SETS:
        L += ["", f"## {w}: every signal", "",
              "| signal | IS n | IS hit | IS random | IS hit t | IS money t | OOS n | OOS hit | OOS random | OOS hit t | OOS money t | OOS gross bps | OOS net bps | net t | break-even bps a side |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for s in SIG:
            c = C.get((w, s))
            if c:
                i, o = c["is"], c["oos"]
                L.append(f"| {s} | {i['n']:,} | {_pc(i.get('hit'))} | {_pc(i.get('random'))} | {_f(i.get('dhit_t'))} | {_f(i.get('dR_t'))} | {o['n']:,} | "
                         f"{_pc(o.get('hit'))} | {_pc(o.get('random'))} | {_f(o.get('dhit_t'))} | {_f(o.get('dR_t'))} | {_f(o.get('gross_bps'))} | "
                         f"{_f(o.get('net_bps'))} | {_f(o.get('net_t'))} | {_f(o.get('breakeven_bps'))} |")
    return "\n".join(L) + "\n"


def stats_rows(E: dict) -> list[dict]:
    """The numbers the app shows next to a pattern (chart_pattern_stats.json)."""
    out = []
    for (w, s), c in E["cells"].items():
        o = c["oos"]
        if o.get("n", 0) >= MIN_OOS and math.isfinite(o["random"]):
            n, d = s.split(":")
            out.append({"market": MARKET[w][0], "tf": MARKET[w][1], "name": n, "dir": int(d), "n": o["n"], "hit": round(o["hit"], 3),
                        "random": round(o["random"], 3), "net_bps": round(o["net_bps"], 1)})
    return out


def report() -> None:
    E = evaluate()
    RESULTS.mkdir(parents=True, exist_ok=True)
    f = RESULTS / f"{NAME}.md"
    head = f.read_text(encoding="utf-8").split(MARKER)[0].rstrip() if f.exists() else "# CP1 chart patterns"
    f.write_text(f"{head}\n\n{MARKER}\n\n{markdown(E)}", encoding="utf-8", newline="\n")
    rows = stats_rows(E)
    (OUT / "chart_pattern_stats.json").write_text("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]\n", newline="\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in E["trials"]), newline="\n")
    print(f"{len(E['cells'])} cells, {len(E['candidates'])} candidate tests, {sum(r['holds'] for r in E['candidates'])} hold, "
          f"{sum(r['tradeable'] for r in E['final'])} tradeable, {len(E['trials'])} trials")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--set", choices=SETS)
    a.add_argument("--minutes", action="store_true")
    a.add_argument("--report", action="store_true")
    a.add_argument("--workers", type=int, default=4)
    x = a.parse_args()
    if x.set:
        run_set(x.set, x.workers)
    if x.minutes:
        minutes()
    if x.report:
        report()


if __name__ == "__main__":
    main()
