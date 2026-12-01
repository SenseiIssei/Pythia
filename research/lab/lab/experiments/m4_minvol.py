"""M4MV: a minimum 28-day dollar volume on m4_hl_small's universe, on the short leg only or on both legs: what the
thin names cost against what they earn.

Pre-registered in results/m4_minvol_prereg.md; results in results/m4_minvol.md and results/m4_minvol.json.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<data>/lab-cache PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<the run's copy> flock <heavy lock> python -m lab.experiments.m4_minvol [--no-register]
    ... python -m lab.experiments.m4_minvol --report      results/m4_minvol.md and .json again from the report

The book as M4S2 tested it (reg7n 10/10 of the 100 most liquid perps Hyperliquid lists, rank buffer 50 %, 230 USD
with size decimals and the 10 USD minimum, Hyperliquid's funding) on M4L's frozen panel, one close late, at the costs
of their era (Hyperliquid's taker of the period plus T4's 1k depth, DT1's proxy without a depth file). The filter:
Binance's perp_adv28 of the row the liquid set is taken from at 10, 25 or 50 M USD; both legs: a name under it leaves
the liquid set; short only: it is not entered or held short, the set and the buffer's half unchanged. First the check:
the unfiltered run equals M4S2's stored late series. The 6 trials go into R5's registry with their in-sample Sharpes
(Binance universe, 2022-2023) before any judged number (decision days 2024-01-01 to 2026-06-28). Then the forward
part on m4_hl_small's dry-run orders since 2026-10-30, the removed orders priced on C2's recorded Hyperliquid books.
Nothing from 2026-07-01 is read by the backtest; nothing here changes a book, a gate, the engine or a wallet.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..data import ROOT
from ..paper import m4_hl_small as hs
from . import director_common as dc
from . import m4_fill_c2 as fc2
from . import m4_step2 as s2
from . import m4h

NAME = "m4_minvol"
PREREG = "results/m4_minvol_prereg.md"
THRESHOLDS = (("10m", 10e6), ("25m", 25e6), ("50m", 50e6))      # perp_adv28, USD a day
LEGS = ("short", "both")
CAPITAL = m4h.ACCOUNTS["230usd"]
K = 10
SMALL = ((10, 50.0), (10, 100.0), (5, 50.0), (5, 100.0))      # (k, USD): the positions that remain, counts only
CHECK_TOL = 1e-9
YEAR = 365
FWD_FIRST, FWD_LAST, C2_FIRST = "2026-10-30", "2026-12-01", "2026-11-24"
DEPTH_BPS = 25.0
VARIANTS = [(leg, key, thr) for key, thr in THRESHOLDS for leg in LEGS]


def trial_id(leg: str, key: str) -> str:
    return f"small:{NAME}:{leg}:{key}"


def trials(ins: dict[str, float]) -> list[dict]:
    return [{"id": trial_id(leg, key), "family": "small", "n": 1, "sharpe": float(ins[f"{leg}:{key}"]),
             "source": PREREG} for leg, key, _ in VARIANTS]


# ---------------------------------------------------------------- the book with the filter

def short_targets(w: np.ndarray, score: np.ndarray, idx: np.ndarray, k: int, gross: float,
                  ok: np.ndarray) -> np.ndarray:
    """m4h.targets with the short side only among ok: a short under the threshold is not entered and a held one
    leaves; the liquid set idx and the exit rank (half of it) unchanged, longs as before."""
    tgt = np.zeros(len(w))
    if len(idx) < 2 * k:
        return tgt
    e, cap = gross * 0.5 / k, gross / k
    exit_k = max(k, int(m4h.EXIT_FRAC * len(idx)))
    order = idx[np.argsort(-score[idx])]
    top_keep, bot_keep = set(order[:exit_k]), set(order[-exit_k:])
    longs = [i for i in np.flatnonzero(w > 0) if i in top_keep]
    shorts = [i for i in np.flatnonzero(w < 0) if i in bot_keep and ok[i]]
    tgt[longs] = np.minimum(w[longs], cap)
    tgt[shorts] = np.maximum(w[shorts], -cap)
    for i in order:
        if len(longs) >= k:
            break
        if i not in longs and i not in shorts:
            longs.append(i)
            tgt[i] = e
    for i in order[::-1]:
        if len(shorts) >= k:
            break
        if ok[i] and i not in shorts and i not in longs:
            shorts.append(i)
            tgt[i] = -e
    return tgt


def simulate(X: dict, t0: int, t1: int, k: int, capital: float | None, fee: float, listed: np.ndarray | None,
             short_ok: np.ndarray | None = None) -> dict:
    """m4h.simulate at gross 1 and the 01:00 fill, the short side through short_targets when short_ok (T, N) is
    given; keeps the held weights W. Without short_ok it equals m4h.simulate (tests)."""
    R = np.nan_to_num(X["R"])
    F, px, S = X["F"], X["P"], X["slip"]
    N = R.shape[1]
    pos = np.zeros(N)
    eq = float(capital) if capital else 1.0
    n = t1 - t0 + 1
    out, W = np.zeros(n), np.zeros((n, N))
    c = {"fees": 0.0, "slip": 0.0, "eq_days": 0.0, "dead": None}
    dec, mult = X["dec"], X["mult"]
    for t in range(t0, t1 + 1):
        a = t - t0
        idx = m4h.liquid(X["score"][t], X["liq"][t], listed[t] if listed is not None else None)
        w = pos / eq
        tgt = (m4h.targets(w, X["score"][t], idx, k, 1) if short_ok is None
               else short_targets(w, X["score"][t], idx, k, 1, short_ok[t]))
        start, cost_f, cost_s = eq, 0.0, 0.0
        for j in np.flatnonzero((tgt != 0) | (pos != 0)):
            goal = tgt[j] * eq
            if capital:
                goal = m4h.round_size(goal, px[t, j] * mult[j], dec[j])
            delta = goal - pos[j]
            if abs(delta) < 1e-12:
                continue
            if capital and goal != 0 and abs(delta) < m4h.MIN_ORDER:
                continue
            cost_f += abs(delta) * fee
            cost_s += abs(delta) * S[t, j]
            pos[j] = goal
        W[a] = pos / eq
        f_t = np.where(np.isfinite(F[t]), F[t], X["Fb"][t])
        fund = float(np.dot(pos, np.nan_to_num(f_t)))
        pnl = float(np.dot(pos, R[t]))
        pos = pos * (1 + R[t])
        eq = eq + pnl - fund - cost_f - cost_s
        c["fees"] += cost_f
        c["slip"] += cost_s
        c["eq_days"] += start
        if eq <= 0:
            out[a] = -1.0
            c["dead"] = int(t)
            break
        out[a] = eq / start - 1
    c["end"] = eq
    return {"ret": out, "W": W, **c}


def run(X: dict, t0: int, t1: int, S: np.ndarray, listed: np.ndarray | None, ok: np.ndarray | None,
        leg: str | None, k: int = K, capital: float | None = CAPITAL, hl_funding: bool = True) -> dict:
    """One case one close late at the cost matrix S (fee included): leg None the book, "both" the set cut to ok,
    "short" the short side only among ok. Adds "tr", the weight traded per row and coin."""
    nan = np.full(X["R"].shape, np.nan)
    Xc = {**X, "slip": S, "F": X["F_hl"] if hl_funding else nan, "score": s2.late_score(X["score"])}
    if leg == "both":
        listed = ok if listed is None else listed & ok
    r = simulate(Xc, t0, t1, k, capital, 0.0, listed, ok if leg == "short" else None)
    r["tr"] = s2.traded(r["W"], np.nan_to_num(X["R"][t0:t1 + 1]), r["ret"])
    return r


def eligible(liq: np.ndarray, thr: float) -> np.ndarray:
    """(T, N) bool: perp_adv28 at or above the threshold (a missing volume is under it)."""
    return np.where(np.isfinite(liq), liq, -np.inf) >= thr


def removed_names(X: dict, t0: int, t1: int, listed: np.ndarray, ok: np.ndarray) -> tuple[float, float]:
    """The mean per day of the liquid listed set's names and of those under the threshold (late scores)."""
    sc = s2.late_score(X["score"])
    n, m = [], []
    for t in range(t0, t1 + 1):
        idx = m4h.liquid(sc[t], X["liq"][t], listed[t])
        n.append(len(idx))
        m.append(int((~ok[t, idx]).sum()))
    return float(np.mean(n)), float(np.mean(m))


def held_share(W: np.ndarray, ok: np.ndarray) -> dict:
    """The share of held position days (long, short) in names under the threshold."""
    out = {}
    for side, h in (("long", W > 0), ("short", W < 0)):
        out[side] = float((h & ~ok).sum() / h.sum()) if h.any() else None
    return out


def measures(r: dict) -> dict:
    """Per year of equity: cost (fees plus depth or proxy), net (the mean daily return x 365), gross (net plus
    cost: price and funding); the mean daily turnover; Sharpe, CAGR, drawdown."""
    x = r["ret"]
    cost = (r["fees"] + r["slip"]) / r["eq_days"] * YEAR if r["eq_days"] else 0.0
    net = float(x.mean() * YEAR)
    return {"cost": cost, "net": net, "gross": net + cost, "turnover": float(r["tr"].sum(1).mean()),
            "sharpe": m4h.ann_sharpe(x), "cagr": m4h.cagr(x), "max_dd": m4h.max_dd(x), "dead": r["dead"]}


def reading(net: float, lo: float, hi: float) -> str:
    """The pre-registered rule on the net a year and the bootstrap of the Sharpe difference."""
    if net > 0 and lo > 0:
        return "saves"
    if net < 0 and hi < 0:
        return "costs"
    return "unclear"


def positions(X: dict, t0: int, t1: int, S: np.ndarray, listed: np.ndarray, ok: np.ndarray | None,
              leg: str | None) -> dict:
    """{"k<k>:<usd>": (mean longs held, mean shorts held)} of the small accounts (counts only)."""
    out = {}
    for k, usd in SMALL:
        W = run(X, t0, t1, S, listed, ok, leg, k=k, capital=usd)["W"]
        out[f"k{k}:{usd:.0f}"] = [float((W > 0).sum(1).mean()), float((W < 0).sum(1).mean())]
    return out


# ---------------------------------------------------------------- forward: m4_hl_small's dry-run orders

def order_days(orders_dir: Path, first: str, last: str) -> list[dict]:
    """[{date, decision, orders: [{coin, buy, size, usd}]}] of every orders file in the days, by date."""
    out = []
    for d in fc2.days(first, last):
        f = orders_dir / f"{d}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        out.append({"date": d, "decision": o.get("decision_day") or d,
                    "orders": [{"coin": x["coin"], "buy": x["side"] == "buy", "size": float(x["size"]),
                                "usd": float(x["notional_usd"])} for x in o.get("orders") or []]})
    return out


def binance_of(coin: str) -> str:
    from . import daytrade_dt1 as dt
    return dt.hl_to_binance(coin)


def panel_rows(path: Path, coins: set[str], first: str) -> dict[tuple[str, str], tuple[float | None, float | None]]:
    """{(coin, day): (perp_adv28, P)} from the panel's rows of the coins' Binance perps from `first` on."""
    want = {binance_of(c): c for c in coins}
    P = (pl.scan_parquet(path).select("day", "perp", "perp_adv28", "P")
         .filter(pl.col("perp").is_in(list(want)) & (pl.col("day") >= dc.us(first))).collect())
    out = {}
    for d, p, a, px in P.iter_rows():
        out[(want[p], dc.day_str(int(d)))] = (a, px)
    return out


def depth_usd(g: pl.DataFrame, bps: float = DEPTH_BPS) -> float | None:
    """The USD resting within bps of the mid on both sides of one snapshot."""
    S = fc2.sides(g.head(1))
    if not S["ok"][0]:
        return None
    mid, tot = S["mid"][0], 0.0
    for side, sgn in (("bid", -1), ("ask", 1)):
        px, sz = S[side]
        px, sz = np.nan_to_num(px[0]), np.nan_to_num(sz[0])
        near = (px > 0) & (sgn * (px / mid - 1) * 1e4 <= bps)
        tot += float((px[near] * sz[near]).sum())
    return tot


def forward(days: list[dict], rows: dict, R: pl.DataFrame | None, start_usd: float) -> dict:
    """Per variant on the order days: the removed orders (count, USD, priced on the book with the taker), the
    removed positions' price P&L to the next order day, the net; plus the removed coins and their depth."""
    prev: dict[str, float] = {}
    hold: list[tuple[str, str, dict[str, float]]] = []          # (date, decision, units after the day's orders)
    ords = []
    for d in days:
        units = dict(prev)
        for o in d["orders"]:
            before = units.get(o["coin"], 0.0)
            after = before + (o["size"] if o["buy"] else -o["size"])
            units[o["coin"]] = after
            ords.append({**o, "date": d["date"], "decision": d["decision"], "short": before < 0 or after < 0})
        hold.append((d["date"], d["decision"], units))
        prev = units
    # the price: the panel's P of the day before the order day is the 01:00 price of that day; scaled to
    # Hyperliquid's unit (kPEPE is 1,000) by the median of the coin's order prices over it
    px = {(c, dc.day_str(dc.us(dd) + m4h.DAY_US)): v[1] for (c, dd), v in rows.items() if v[1]}
    scale: dict[str, list[float]] = {}
    for o in ords:
        p = px.get((o["coin"], o["date"]))
        if p and o["size"] > 0:
            scale.setdefault(o["coin"], []).append(o["usd"] / o["size"] / p)
    sc = {c: float(np.median(v)) for c, v in scale.items()}
    taker = hs.TAKER * 1e4
    for o in ords:
        b = None
        if R is not None and o["date"] >= C2_FIRST:
            b = fc2.order_cost(R, dc.us(o["date"]), o["coin"], o["buy"], coins=o["size"])
            g = fc2.book_at(R, dc.us(o["date"]), o["coin"])
            o["depth"] = depth_usd(g) if not g.is_empty() else None
        o["book"] = b if b is not None and np.isfinite(b) else None
    out = {"orders": len(ords), "days": len(days), "first": days[0]["date"] if days else None,
           "last": days[-1]["date"] if days else None, "start_usd": start_usd,
           "no_volume": sorted({o["coin"] for o in ords if rows.get((o["coin"], o["decision"]), (None,))[0] is None}),
           "priced": sum(o["book"] is not None for o in ords), "variants": {}}
    pr = [o["depth"] for o in ords if o.get("depth") is not None]
    out["depth_all_median"] = float(np.median(pr)) if pr else None
    for leg, key, thr in VARIANTS:
        def under(c: str, dd: str) -> bool:
            a = rows.get((c, dd), (None,))[0]
            return a is not None and a < thr
        rm = [o for o in ords if under(o["coin"], o["decision"]) and (leg == "both" or o["short"])]
        pri = [o for o in rm if o["book"] is not None]
        saved = sum(o["usd"] * (o["book"] + taker) / 1e4 for o in pri)
        pnl = 0.0
        for (d0, dd, units), (d1, _, _) in zip(hold, hold[1:]):
            for c, u in units.items():
                if u == 0 or not under(c, dd) or (leg == "short" and u > 0) or c not in sc:
                    continue
                p0, p1 = px.get((c, d0)), px.get((c, d1))
                if p0 and p1:
                    pnl += u * (p1 - p0) * sc[c]
        dep = [o["depth"] for o in rm if o.get("depth") is not None]
        out["variants"][f"{leg}:{key}"] = {
            "orders": len(rm), "usd": float(sum(o["usd"] for o in rm)), "priced": len(pri),
            "priced_usd": float(sum(o["usd"] for o in pri)), "saved_usd": float(saved),
            "cost_bps": float(saved / sum(o["usd"] for o in pri) * 1e4) if pri else None,
            "pnl_usd": float(pnl), "net_usd": float(saved - pnl), "net_pct": float((saved - pnl) / start_usd),
            "coins": sorted({o["coin"] for o in rm}), "depth_median": float(np.median(dep)) if dep else None}
    return out


# ---------------------------------------------------------------- the run

def backtest(X: dict, S: np.ndarray, stored: np.ndarray | None, register: bool, log=print) -> dict:
    days = X["days"]
    i0, i1 = m4h.window_rows(days, s2.IS_FROM, s2.IS_TO)
    o0, o1 = m4h.window_rows(days, s2.OOS_FROM, s2.OOS_TO)
    listed = X["listed"]
    oks = {key: eligible(X["liq"], thr) for key, thr in THRESHOLDS}
    base = run(X, o0, o1, S, listed, None, None)
    x0 = base["ret"]
    ok_days = stored is not None and len(stored) == len(x0)
    diff = float(np.max(np.abs(stored - x0))) if ok_days else None
    check = {"days": int(len(x0)), "max_diff": diff, "ok": diff is not None and diff <= CHECK_TOL}
    log(f"check against M4S2's late series: {diff}")
    o = {"check": check, "first": dc.day_str(int(days[o0])), "last": dc.day_str(int(days[o1]))}
    if not check["ok"]:
        o["stopped"] = "the unfiltered run differs from M4S2's stored late series"
        return o
    ins = {}
    for leg, key, _ in VARIANTS:
        ins[f"{leg}:{key}"] = m4h.ann_sharpe(run(X, i0, i1, S, None, oks[key], leg, hl_funding=False)["ret"])
    T = trials(ins)
    if register:
        metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f, extra=T) for f in ("all", "small")}
    log(f"{len(T)} trials registered; pool {pools['all']['n_trials']:,}")
    b = measures(base)
    o["base"] = {**b, "dsr_all": metrics.dsr(x0, pools["all"]), "dsr_small": metrics.dsr(x0, pools["small"]),
                 "positions": positions(X, o0, o1, S, listed, None, None)}
    o["variants"] = {}
    for leg, key, thr in VARIANTS:
        ok = oks[key]
        r = run(X, o0, o1, S, listed, ok, leg)
        m = measures(r)
        lo, hi, above = dc.boot_band(r["ret"], x0)
        setn, under = removed_names(X, o0, o1, listed, ok)
        net = m["net"] - b["net"]
        o["variants"][f"{leg}:{key}"] = {
            "leg": leg, "key": key, "threshold": thr, "trial": trial_id(leg, key), "is_sharpe": ins[f"{leg}:{key}"],
            **m, "set": setn, "under": under, "held_share": held_share(base["W"], ok[o0:o1 + 1]),
            "cost_saved": b["cost"] - m["cost"], "return_lost": b["gross"] - m["gross"], "net_diff": net,
            "sharpe_diff": m["sharpe"] - b["sharpe"], "boot_p05": lo, "boot_p95": hi, "boot_above0": above,
            "dsr_all": metrics.dsr(r["ret"], pools["all"]), "dsr_small": metrics.dsr(r["ret"], pools["small"]),
            "reading": reading(net, lo, hi), "positions": positions(X, o0, o1, S, listed, ok, leg)}
        log(f"{leg} {key}: net {net * 100:+.2f} % a year, Sharpe {m['sharpe']:.2f}")
    o.update({"trials": [t["id"] for t in T], "in_sample": ins,
              "pool": {f: {"n_trials": p["n_trials"], "sr0_annual": p["sr0_annual"]} for f, p in pools.items()}})
    return o


def proposal(o: dict) -> dict | None:
    """The variant that saves on the backtest and whose forward net is not below 0, the largest backtest net among
    those (the others named); None without one."""
    bt, fw = (o.get("backtest") or {}).get("variants") or {}, (o.get("forward") or {}).get("variants") or {}
    ok = [k for k, v in bt.items() if v["reading"] == "saves" and (fw.get(k) or {}).get("net_usd", 0.0) >= 0]
    if not ok:
        return None
    best = max(ok, key=lambda k: bt[k]["net_diff"])
    return {"variant": best, "others": [k for k in ok if k != best]}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        o = json.loads((rep / "latest.json").read_text(encoding="utf-8"))
        write_json(o)
        dc.write_results(NAME, markdown(o), HEAD)
        return 0
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    from . import two_leads_t6b as t6b
    P, st = m4h.frozen_panel(log=log)
    X = m4h.build(log, P, "_" + st["sha256"][:12])
    del P
    days = X["days"]
    fh = t6b.fill_hours(s2.CUT)
    Dx, _ = t6b.depth_matrix(days, [t6b.coin_key(s) for s in X["syms"]], fh, s2.DEPTH_USD)
    S = s2.era_cost(s2.venue_fee(days, "hyperliquid"), Dx, X["slip"])
    log("inputs ready")
    stored = json.loads((dc.RESULTS / "m4_step2.json").read_text(encoding="utf-8"))["books"]["m4_hl_small"]
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st,
         "backtest": backtest(X, S, np.array(stored["oos_returns"], dtype=float), "--no-register" not in argv, log)}
    del X, S, Dx
    paper = ROOT / "paper" / "m4_hl_small"
    ds = order_days(paper / "orders", FWD_FIRST, FWD_LAST)
    coins = {x["coin"] for d in ds for x in d["orders"]}
    src = ROOT / "lab-cache" / "xs_daily_panel.parquet"
    rows = panel_rows(src, coins, "2026-10-01")
    R = fc2.rebalance_rows(fc2.load("hyperliquid", fc2.days(C2_FIRST, FWD_LAST)), "hyperliquid")
    start = json.loads((paper / "state.json").read_text(encoding="utf-8")).get("start_usd") or CAPITAL
    o["forward"] = {**forward(ds, rows, R, float(start)), "panel_built": datetime.fromtimestamp(
        src.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d") if src.exists() else None}
    o["proposal"] = proposal(o)
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    write_json(o)
    dc.write_results(NAME, markdown(o), HEAD)
    log("done")
    return 0 if not o["backtest"].get("stopped") else 1


def write_json(o: dict) -> None:
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")


# ---------------------------------------------------------------- the results file

HEAD = """# M4MV: a minimum volume filter for M4's thin shorts

Pre-registered in `results/m4_minvol_prereg.md` (committed first). Code: `lab.experiments.m4_minvol`, tests
`tests/test_m4_minvol.py`. The tables below the marker are generated. Paper only: no book, universe, cost model, bot
or wallet changed.
"""


def _f(v, f: str = ".2f") -> str:
    return "n/a" if v is None or not np.isfinite(v) else format(v, f)


def _pc(v, f: str = ".2f") -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v * 100:{f}} %"


def markdown(o: dict) -> str:
    bt = o["backtest"]
    md = [f"Generated {o['generated']}. M4L's frozen panel {o['panel']['sha256'][:12]}; m4_hl_small's rule (reg7n "
          f"10/10, 100 most liquid listed on Hyperliquid, buffer 50 %, 230 USD, 10 USD minimum), one close late, "
          f"costs of their era (Hyperliquid's taker of the period plus T4's 1k depth on Binance's book, DT1's proxy "
          f"without a file). Filter on Binance's perp_adv28 of the decision row.\n"]
    c = bt["check"]
    md.append(f"Check: the unfiltered run against M4S2's stored late series over {c['days']} days, largest "
              f"difference {_f(c['max_diff'], '.1e')}: {'match' if c['ok'] else 'NO MATCH'}.\n")
    if bt.get("stopped"):
        md.append(f"**Stopped**: {bt['stopped']}.\n")
        return "\n".join(md)
    pool = bt["pool"]
    md.append(f"## Backtest, judged decision days {bt['first']} to {bt['last']}\n")
    md.append(f"Trials: {', '.join(bt['trials'])} (small, in-sample Sharpes registered first); pool "
              f"{pool['all']['n_trials']:,}, small {pool['small']['n_trials']:,}. % of equity a year.\n")
    b = bt["base"]
    rows = [{"rule": "unfiltered", "names under / set": "", "held under (long / short)": "",
             "turnover a day": _pc(b["turnover"], ".1f"), "cost": _pc(b["cost"]), "cost saved": "",
             "gross": _pc(b["gross"]), "return lost": "", "net": _pc(b["net"]), "net vs unfiltered": "",
             "Sharpe [diff 5 %, 95 %]": _f(b["sharpe"]), "CAGR": _pc(b["cagr"], ".1f"), "max DD": _pc(b["max_dd"], ".1f"),
             "DSR all / small": f"{_f(b['dsr_all'], '.3f')} / {_f(b['dsr_small'], '.3f')}", "reading": ""}]
    for v in bt["variants"].values():
        h = v["held_share"]
        rows.append({"rule": f"{v['leg']} {v['threshold'] / 1e6:.0f} M", "names under / set": f"{v['under']:.1f} / {v['set']:.1f}",
                     "held under (long / short)": f"{_pc(h['long'], '.0f')} / {_pc(h['short'], '.0f')}",
                     "turnover a day": _pc(v["turnover"], ".1f"), "cost": _pc(v["cost"]),
                     "cost saved": _pc(v["cost_saved"]), "gross": _pc(v["gross"]),
                     "return lost": _pc(v["return_lost"]), "net": _pc(v["net"]),
                     "net vs unfiltered": f"**{_pc(v['net_diff'])}**",
                     "Sharpe [diff 5 %, 95 %]": f"{_f(v['sharpe'])} [{_f(v['boot_p05'])}, {_f(v['boot_p95'])}]",
                     "CAGR": _pc(v["cagr"], ".1f"), "max DD": _pc(v["max_dd"], ".1f"),
                     "DSR all / small": f"{_f(v['dsr_all'], '.3f')} / {_f(v['dsr_small'], '.3f')}",
                     "reading": v["reading"]})
    cols = list(rows[0])
    md.append(dc.table(rows, cols))
    md.append("\nNames under / set: the liquid listed set's names under the threshold and the set, a day. Held under: "
              "the unfiltered book's held position days in those names. Cost saved = unfiltered cost less filtered; "
              "return lost = unfiltered gross (price and funding) less filtered; net vs unfiltered = cost saved less "
              "return lost. The Sharpe's bracket: the stationary bootstrap of the difference to the unfiltered "
              "book.\n")
    md.append("Positions that remain (mean held a day, long / short), size decimals and the 10 USD minimum:\n")
    acc = [f"k{k}:{u:.0f}" for k, u in SMALL]
    rows = [{"rule": "unfiltered", **{a: "{:.1f} / {:.1f}".format(*b["positions"][a]) for a in acc}}]
    rows += [{"rule": f"{v['leg']} {v['threshold'] / 1e6:.0f} M",
              **{a: "{:.1f} / {:.1f}".format(*v["positions"][a]) for a in acc}} for v in bt["variants"].values()]
    md.append(dc.table(rows, ["rule"] + acc))
    md.append("\nk10:50 is k 10 at 50 USD (m4_hl_small's rule), k5 the pilot's (m4_hl_5x5).\n")
    fw = o.get("forward") or {}
    if fw:
        md.append(f"## Forward, m4_hl_small's dry-run orders {fw['first']} to {fw['last']}\n")
        md.append(f"{fw['orders']} orders on {fw['days']} order days, {fw['priced']} priced on C2's Hyperliquid books "
                  f"(from {C2_FIRST}, rebalance snapshot, plus the 4.5 bps taker); volume from the paper jobs' panel "
                  f"built {fw.get('panel_built')}; coins without a volume (kept): "
                  f"{', '.join(fw['no_volume']) or 'none'}. Median depth within {DEPTH_BPS:.0f} bps of the priced "
                  f"orders' books: {_f(fw['depth_all_median'], ',.0f')} USD. Return given up: the removed positions' "
                  f"price P&L (Binance's 01:00 price), funding and the names that would have entered left out.\n")
        rows = []
        for k, v in fw["variants"].items():
            leg, key = k.split(":")
            rows.append({"rule": f"{leg} {key[:-1]} M", "orders removed (USD)": f"{v['orders']} ({v['usd']:,.0f})",
                         "priced (USD)": f"{v['priced']} ({v['priced_usd']:,.0f})",
                         "cost bps": _f(v["cost_bps"], ".1f"), "cost saved USD": _f(v["saved_usd"]),
                         "P&L given up USD": _f(v["pnl_usd"]), "net USD": f"**{_f(v['net_usd'])}**",
                         "net % of start": _pc(v["net_pct"]), "depth 25 bps median": _f(v["depth_median"], ",.0f"),
                         "coins": ", ".join(v["coins"])})
        md.append(dc.table(rows, list(rows[0])))
        md.append("")
    p = o.get("proposal")
    md.append("## Proposal\n")
    md.append(f"{p['variant']} as a new variant for the owner to decide (others that pass: "
              f"{', '.join(p['others']) or 'none'}); nothing applied." if p else
              "No variant saves on the backtest with a forward net not below 0: no variant is proposed.")
    return "\n".join(md) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
