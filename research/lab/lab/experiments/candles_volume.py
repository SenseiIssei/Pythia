"""CV1: candles on 1 hour bars, the inside bar break, and high volume on the breakouts of CP1's chart patterns.
As pre-registered in results/candles_volume_prereg.md; data, trades, random entries and gates are chart_patterns.py's.

    python -m lab.experiments.candles_volume --set C1       # one set (C1, C4, CD, SP): trades to <out>/cv1/
    python -m lab.experiments.candles_volume --report       # the 11 trials, results/candles_volume.md

Writes nothing to the trial registry: --report leaves the lines in <out>/cv1/trials.jsonl.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import chartpatterns as cp
from ..candles.patterns import DEFAULT, PATTERNS, Ctx, rolling_extreme, rolling_mean
from ..metrics import dsr, trial_pool
from . import chart_patterns as S
from . import fam_common as fc

NAME = "candles_volume"
SETS = ("C1", "C4", "CD", "SP")
OUT = fc.OUT / "cv1"
PREREG = "results/candles_volume_prereg.md"
KINDS = ("pin_bar", "engulfing", "star", "three_bars", "inside_break")
SHAPES = {"pin_bar": ("hammer", "shooting_star"), "engulfing": ("engulfing_bull", "engulfing_bear"),
          "star": ("morning_star", "evening_star"), "three_bars": ("three_white_soldiers", "three_black_crows")}
CANDLES = {"C1": KINDS, "C4": ("inside_break",), "CD": ("inside_break",), "SP": ()}
NO_BREAK = {"level_bounce", "trend_bounce", "abcd", "gartley", "bat", "butterfly", "crab", "shark", "cypher", "pop_gun"}
BREAKS = [k for k, (n, _) in enumerate(cp.SIGNALS) if n not in NO_BREAK]
INSIDE_WAIT, LIFE, REWARD = 3, 20, 2.0
TRIALS = [(w, k) for w in SETS for k in (*CANDLES[w], "volume")]


# ---------------------------------------------------------------- signals

def inside_break(X: Ctx, d: int) -> tuple[np.ndarray, np.ndarray]:
    """(fired, invalidation) of the first close beyond a mother bar within INSIDE_WAIT bars after its inside bar."""
    fired = np.zeros(X.shape, dtype=bool)
    inv = np.full(X.shape, np.nan)
    with np.errstate(invalid="ignore"):
        for k in range(1, INSIDE_WAIT + 1):                        # the inside bar k bars ago, the mother bar before it
            hi, lo = X.h(k + 1), X.l(k + 1)
            m = (X.rng(k + 1) >= X.A(k + 2)) & (X.h(k) <= hi) & (X.l(k) >= lo)
            for i in range(1, k):
                m &= (X.c(i) <= hi) & (X.c(i) >= lo)
            m &= (X.c(0) > hi) if d > 0 else (X.c(0) < lo)
            m &= ~fired                                            # the later mother bar counts
            inv = np.where(m, lo if d > 0 else hi, inv)
            fired |= m
    return fired, inv


def candles(o, h, l, c) -> dict[str, np.ndarray]:
    """Per "kind:dir" the bars that fired (1 or 0), target and invalidation, known at the bar's close."""
    X = Ctx(o, h, l, c, params=DEFAULT)
    out = {}
    for kind in KINDS:
        for d in (1, -1):
            if kind == "inside_break":
                f, inv = inside_break(X, d)
            else:
                p = PATTERNS[SHAPES[kind][0 if d > 0 else 1]]
                assert p.direction == d
                with np.errstate(invalid="ignore"):
                    f = np.asarray(p.fn(X), dtype=bool)
                inv = rolling_extreme(X.base["l"], p.bars, "min") if d > 0 else rolling_extreme(X.base["h"], p.bars, "max")
            c0 = X.c(0)
            out[f"{kind}:{d}"] = f.astype(float)
            out[f"{kind}:{d}:target"] = np.where(f, c0 + REWARD * (c0 - inv), np.nan)
            out[f"{kind}:{d}:invalid"] = np.where(f, inv, np.nan)
    return out


def high_volume(v: np.ndarray) -> np.ndarray:
    """1 where the bar's dollar volume is at least 1.5 times the mean of the 20 bars before it, 0 where not, NaN unknown."""
    avg = np.full_like(v, np.nan)
    avg[1:] = rolling_mean(v, DEFAULT.vol_n)[:-1]
    with np.errstate(invalid="ignore"):
        return np.where(np.isfinite(v) & np.isfinite(avg) & (avg > 0), (v >= DEFAULT.vol_mult * avg).astype(float), np.nan)


def one_column(a: tuple) -> tuple[np.ndarray, list, list]:
    """(average range, candle events, breakouts) of one instrument."""
    o, h, l, c, kinds = a
    atr, ev = S.one_column((o, h, l, c))
    out = []
    if kinds:
        x = candles(o[:, None], h[:, None], l[:, None], c[:, None])
        for kind in kinds:
            for d in (1, -1):
                k = f"{kind}:{d}"
                for t in np.flatnonzero(x[k][:, 0]):
                    out.append((KINDS.index(kind), int(t), d, float(x[f"{k}:target"][t, 0]), float(x[f"{k}:invalid"][t, 0]), LIFE))
    b = set(BREAKS)
    return atr, out, [(k, t, cp.SIGNALS[k][1], target, inv, life) for k, t, target, inv, life in ev if k in b]


def find(G: S.Grid, which: str, workers: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    N, step = len(G.names), 8 * workers
    G.atr = np.full(G.c.shape, np.nan)
    rows: tuple[list, list] = ([], [])
    with ProcessPoolExecutor(workers) if workers > 1 else nullcontext() as ex:
        for j0 in range(0, N, step):
            cols = range(j0, min(N, j0 + step))
            jobs = [(G.o[:, j], G.h[:, j], G.l[:, j], G.c[:, j], CANDLES[which]) for j in cols]
            for j, (atr, *found) in zip(cols, (ex.map if ex else map)(one_column, jobs)):
                G.atr[:, j] = atr
                for r, ev in zip(rows, found):
                    r += [(k, t, j, d, target, inv, life, not G.elig[t, j]) for k, t, d, target, inv, life in ev
                          if G.elig[t, j] or (G.twin is not None and G.twin[t, j])]
    schema = {"sig": pl.Int16, "t": pl.Int32, "j": pl.Int32, "d": pl.Int8, "target": pl.Float64, "inv": pl.Float64,
              "life": pl.Int16, "twin": pl.Boolean}
    return tuple(pl.DataFrame(r, schema=schema, orient="row") for r in rows)


# ---------------------------------------------------------------- statistics

def within_t(y: np.ndarray, x: np.ndarray, sig: np.ndarray, g: np.ndarray) -> tuple[float, float, int]:
    """(effect of x on y within the same signal, t clustered by g, clusters)."""
    _, k = np.unique(sig, return_inverse=True)
    n = np.bincount(k)
    y = y - (np.bincount(k, y) / n)[k]
    x = x - (np.bincount(k, x) / n)[k]
    s = float(x @ x)
    if s <= 0:
        return float("nan"), float("nan"), 0
    b = float(x @ y) / s
    _, q = np.unique(g, return_inverse=True)
    m = int(q.max()) + 1
    if m < 3:
        return b, float("nan"), m
    u = np.bincount(q, x * (y - b * x))
    se = math.sqrt(m / (m - 1) * float(u @ u)) / s
    return b, (b / se if se > 0 else float("nan")), m


def cell(f: pl.DataFrame, which: str, kind: str) -> dict:
    """One trial in one window: CP1's cell, for volume of the trades with high volume and the effect of it."""
    if kind != "volume":
        r = S.cell(f, which)
        return {**r, "size": r["n"]}
    f = f.filter(pl.col("hv").is_not_nan())
    hi, lo = f.filter(pl.col("hv") == 1), f.filter(pl.col("hv") == 0)
    r = S.cell(hi, which)
    r = {k: v for k, v in r.items() if not k.startswith(("dhit", "dR"))}
    r |= {"size": min(hi.height, lo.height), "n_low": lo.height, "low": S.cell(lo, which)}
    ok = f.filter(pl.col("nc") >= S.MIN_CONTROLS)
    if ok.height > 3:
        g = S.cluster(ok["ts"].to_numpy(), "week" if which in ("C1", "C4") else "month")
        for key, y in (("dhit", ok["hit"].cast(pl.Float64) - ok["c_hit"]), ("dR", ok["gross"] / ok["risk"] - ok["c_R"])):
            r[key], r[f"{key}_t"], c = within_t(y.to_numpy(), ok["hv"].to_numpy(), ok["sig"].to_numpy(), g)
            r[f"{key}_p"] = S.p_of(r[f"{key}_t"], c)
    return r


# ---------------------------------------------------------------- runs

def load(which: str) -> S.Grid:
    return S.crypto(which, volume=True) if which in S.CRYPTO else S.equities(which)


def trades(f: pl.DataFrame, kind: str) -> pl.DataFrame:
    """A trial's trades in a set's table, for volume with the breakouts of low volume too."""
    return f.filter(pl.col("part") == "B") if kind == "volume" else f.filter((pl.col("part") == "A") & (pl.col("sig") == KINDS.index(kind)))


def run_set(which: str, workers: int) -> None:
    t0 = time.time()
    G = load(which)
    ev, br = find(G, which, workers)
    hv = high_volume(G.v)
    print(f"{which}: {len(G.names)} instruments, {ev.height} candle signals, {br.height} breakouts, {time.time() - t0:.0f}s", flush=True)

    def table(twin: bool, late: int = 0) -> pl.DataFrame:
        parts = []
        for part, e in (("A", ev), ("B", br)):
            if e.height:
                x = S.outcomes(G, e, twin=twin, late=late)
                parts.append(x.with_columns(part=pl.lit(part), hv=pl.Series(hv[x["t"].to_numpy(), x["j"].to_numpy()])))
        return pl.concat(parts)

    OUT.mkdir(parents=True, exist_ok=True)
    f = table(False)
    f.write_parquet(OUT / f"{which}.parquet")
    table(False, late=1).write_parquet(OUT / f"{which}_late.parquet")
    if G.twin is not None:
        table(True).write_parquet(OUT / f"{which}_twin.parquet")
    end, year = int(G.ts[-1]) + 1, 365.0 if which in S.CRYPTO else 252.0
    books = {}
    for w, kind in TRIALS:
        if w != which:
            continue
        g = trades(f, kind)
        g = g.filter(pl.col("hv") == 1) if kind == "volume" else g
        bi = S.tradedays(G, S.book(g.filter(~pl.col("oos")), G, G.start, G.split), G.start)
        bo = S.tradedays(G, S.book(g.filter(pl.col("oos")), G, G.split, end), G.split)
        books[kind] = {"is_sharpe": S.sharpe(bi, year), "oos_sharpe": S.sharpe(bo, year), "oos": bo.tolist()}
    skipped = {p: int(f.filter(pl.col("part") == p)["skipped"].max() or 0) for p in "AB"}
    (OUT / f"{which}.json").write_text(json.dumps({"books": books, "skipped": skipped}))
    print(f"{which}: {f.height} trades, {time.time() - t0:.0f}s", flush=True)


# ---------------------------------------------------------------- the report

def _oos(f: pl.DataFrame) -> pl.DataFrame:
    return f.filter(pl.col("oos"))


def evaluate() -> dict:
    cells, meta, lines = {}, {}, []
    add = lambda i, s=None: lines.append({"id": f"hand:cv1:{i}", "family": "hand", "n": 1, "source": PREREG, "sharpe": s})  # noqa: E731
    for w in SETS:
        f = pl.read_parquet(OUT / f"{w}.parquet")
        meta[w] = json.loads((OUT / f"{w}.json").read_text())
        for ww, kind in TRIALS:
            if ww != w:
                continue
            g = trades(f, kind)
            cells[(w, kind)] = {"is": cell(g.filter(~pl.col("oos")), w, kind), "oos": cell(_oos(g), w, kind)}
            if kind != "volume":
                cells[(w, kind)]["dirs"] = {d: cell(_oos(g).filter(pl.col("d") == d), w, kind) for d in (1, -1)}
            add(f"{w}:{kind}", round(meta[w]["books"][kind]["is_sharpe"], 4))
    cand = [(key, m) for key, c in cells.items() for m in ("dhit", "dR")
            if c["is"].get("size", 0) >= S.MIN_IS and c["is"].get(f"{m}_t", float("nan")) >= S.SCREEN_T]
    ps = [cells[k]["oos"].get(f"{m}_p", 1.0) if cells[k]["oos"].get("size", 0) >= S.MIN_OOS else 1.0 for k, m in cand]
    rows, twins = [], {}
    for ((w, kind), m), p, ok in zip(cand, ps, S.holm(ps)):
        twin = None
        if w in S.CRYPTO:
            if (w, kind) not in twins:
                twins[(w, kind)] = cell(_oos(trades(pl.read_parquet(OUT / f"{w}_twin.parquet"), kind)), w, kind)
                add(f"{w}:{kind}:twin")
            twin = twins[(w, kind)].get(m)
        rows.append({"set": w, "kind": kind, "test": m, "p": p, "holm": ok, "twin": twin,
                     "holds": bool(ok and (w not in S.CRYPTO or (twin is not None and twin > 0)))})
    held = sorted({(r["set"], r["kind"]) for r in rows if r["holds"]})
    late = {}
    for w, kind in held:
        late[(w, kind)] = cell(_oos(trades(pl.read_parquet(OUT / f"{w}_late.parquet"), kind)), w, kind).get("net_bps") if kind != "volume" else \
            S.cell(_oos(trades(pl.read_parquet(OUT / f"{w}_late.parquet"), kind)).filter(pl.col("hv") == 1), w).get("net_bps")
        add(f"{w}:{kind}:late")
        add(f"{w}:{kind}:double")
    pool, final = trial_pool(extra=lines), []
    for w, kind in held:
        o = cells[(w, kind)]["oos"]
        g = _oos(trades(pl.read_parquet(OUT / f"{w}.parquet"), kind))
        g = g.filter(pl.col("hv") == 1) if kind == "volume" else g
        yr = (g.with_columns(net=pl.col("gross") - pl.col("fee") - pl.col("fund"), y=pl.col("ts").cast(pl.Datetime("us")).dt.year())
              .group_by("y").agg(pl.col("net").mean()))
        good, z = int((yr["net"] > 0).sum()), dsr(np.array(meta[w]["books"][kind]["oos"]), pool)
        gates = {"net": o["net_bps"] > 0 and o["net_t"] >= 2, "late": (late[(w, kind)] or -1) > 0, "double": o["double_bps"] > 0,
                 "years": good >= S.YEARS_OK["crypto" if w in S.CRYPTO else "eq"], "dsr": z >= 0.95}
        final.append({"set": w, "kind": kind, "late_bps": late[(w, kind)], "years": f"{good} of {yr.height}", "dsr": z, "gates": gates,
                      "tradeable": all(gates.values())})
    return {"cells": cells, "meta": meta, "candidates": rows, "final": final, "trials": lines, "pool": pool}


MARKER = "<!-- generated below by lab.experiments.candles_volume; edit above this line only -->"


def markdown(E: dict) -> str:
    C, p, f, pc = E["cells"], E["pool"], S._f, S._pc
    L = [f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. {len(C)} trials, {len(E['trials'])} with the twins and gates (family hand); "
         f"pool with them {p['n_trials']:,}, noise bar {p['sr0_annual']:.2f} a year. No bar after 2026-06-30 read.", "",
         "## A. Candles", "",
         "| set | kind | IS n | IS hit | random | hit t | money t | OOS n | OOS hit | random | hit t | money t | gross bps | net bps | net t |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (w, k), c in C.items():
        if k != "volume":
            i, o = c["is"], c["oos"]
            L.append(f"| {w} | {k} | {i['n']:,} | {pc(i.get('hit'))} | {pc(i.get('random'))} | {f(i.get('dhit_t'))} | {f(i.get('dR_t'))} | {o['n']:,} | "
                     f"{pc(o.get('hit'))} | {pc(o.get('random'))} | {f(o.get('dhit_t'))} | {f(o.get('dR_t'))} | {f(o.get('gross_bps'))} | "
                     f"{f(o.get('net_bps'))} | {f(o.get('net_t'))} |")
    L += ["", "By direction, out of sample (shown, not tested):", "", "| set | kind | up n | hit | random | net bps | down n | hit | random | net bps |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for (w, k), c in C.items():
        if k != "volume":
            u, d = c["dirs"][1], c["dirs"][-1]
            L.append(f"| {w} | {k} | " + " | ".join(f"{x['n']:,} | {pc(x.get('hit'))} | {pc(x.get('random'))} | {f(x.get('net_bps'))}" for x in (u, d)) + " |")
    L += ["", "## B. High volume on the breakout", "",
          "The effect is the difference to the random entries with high volume less the one without, within the same signal.", "",
          "| set | window | high n | hit | random | net bps | net t | low n | hit | random | net bps | effect on hit | t | effect on money (R) | t |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (w, k), c in C.items():
        if k == "volume":
            for win in ("is", "oos"):
                x, lo = c[win], c[win]["low"]
                L.append(f"| {w} | {win.upper()} | {x['n']:,} | {pc(x.get('hit'))} | {pc(x.get('random'))} | {f(x.get('net_bps'))} | {f(x.get('net_t'))} | {lo['n']:,} | "
                         f"{pc(lo.get('hit'))} | {pc(lo.get('random'))} | {f(lo.get('net_bps'))} | {pc(x.get('dhit'))} | {f(x.get('dhit_t'))} | "
                         f"{f(x.get('dR'), 3)} | {f(x.get('dR_t'))} |")
    L += ["", "## Candidates of the in-sample screen", ""]
    if E["candidates"]:
        L += ["| set | trial | test | IS t | OOS value | OOS t | p | twin | holds |", "|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(E["candidates"], key=lambda r: r["p"]):
            c, m = C[(r["set"], r["kind"])], r["test"]
            u = pc if m == "dhit" else (lambda v: f(v, 3))
            L.append(f"| {r['set']} | {r['kind']} | {'hit' if m == 'dhit' else 'money'} | {f(c['is'][m + '_t'])} | {u(c['oos'].get(m))} | "
                     f"{f(c['oos'].get(m + '_t'))} | {r['p']:.4f} | {u(r['twin'])} | {'yes' if r['holds'] else 'no'} |")
    else:
        L.append("None.")
    L += ["", "## Those that hold: the money gates", ""]
    if E["final"]:
        L += ["| set | trial | net bps | net t | one bar late bps | costs doubled bps | years | DSR | tradeable |", "|---|---|---|---|---|---|---|---|---|"]
        for r in E["final"]:
            o = C[(r["set"], r["kind"])]["oos"]
            L.append(f"| {r['set']} | {r['kind']} | {f(o['net_bps'])} | {f(o['net_t'])} | {f(r['late_bps'])} | {f(o['double_bps'])} | {r['years']} | "
                     f"{r['dsr']:.3f} | {'yes' if r['tradeable'] else 'no'} |")
    else:
        L.append("None holds, so none is put to them.")
    pt = [c[w].get(k) for c in C.values() for w in ("is", "oos") for k in ("p_hit_t", "p_R_t") if math.isfinite(c[w].get(k, float("nan")))]
    L += ["", f"Machinery check: a random entry in the pattern's place gives t of 2 or more in {sum(t >= 2 for t in pt)} of {len(pt)} tests and -2 or less in "
          f"{sum(t <= -2 for t in pt)} (about 2.5 % each expected)."]
    return "\n".join(L) + "\n"


def report() -> None:
    E = evaluate()
    S.RESULTS.mkdir(parents=True, exist_ok=True)
    f = S.RESULTS / f"{NAME}.md"
    head = f.read_text(encoding="utf-8").split(MARKER)[0].rstrip() if f.exists() else "# CV1 candles on the hour and volume on the breakout"
    f.write_text(f"{head}\n\n{MARKER}\n\n{markdown(E)}", encoding="utf-8", newline="\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in E["trials"]), newline="\n")
    print(f"{len(E['cells'])} trials, {len(E['candidates'])} candidate tests, {sum(r['holds'] for r in E['candidates'])} hold, "
          f"{sum(r['tradeable'] for r in E['final'])} tradeable, {len(E['trials'])} lines")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--set", choices=SETS)
    a.add_argument("--report", action="store_true")
    a.add_argument("--workers", type=int, default=4)
    x = a.parse_args()
    if x.set:
        run_set(x.set, x.workers)
    if x.report:
        report()


if __name__ == "__main__":
    main()
