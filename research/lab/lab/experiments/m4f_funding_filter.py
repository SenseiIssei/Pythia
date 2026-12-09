"""M4F: a funding filter on m4_hl_small's legs, a new trial family (m4f_short, m4f_long, m4f_both).

Pre-registered in results/m4f_funding_filter_prereg.md; results in results/m4f_funding_filter.md and .json.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<a copy of lab-cache's cache/ and m4h/> PYTHIA_REPORTS=<reports> \
        PYTHIA_TRIALS_REGISTRY=<registry> flock <heavy lock> python -m lab.experiments.m4f_funding_filter [--no-register]
    ... python -m lab.experiments.m4f_funding_filter --report      results/m4f_funding_filter.md and .json again

The base rule is m4_hl_small's (M4H's judged cell as M4S2 tested it) and stays untouched: the variants are new names
with their own trials. Each decision day a coin's 3-day summed funding (Hyperliquid's hourly where the lab holds 48 of
the 72 hours, Binance's fund1 over d-2..d elsewhere, Binance's only in sample) blocks a short below -X_short, a long
above +X_long; X from the in-sample candidates' 10th and 90th percentiles. A blocked name is neither entered nor kept
on that side; the side fills up with the next ranked names that pass. Checks first (the band and M4S2's stored late
series, 1e-9), then 6 trials with their in-sample Sharpes, then the validation days (decision days 2024-01-01 to
2026-06-28), late and on time at the era's costs (m4_step2). The lockbox is not read; no book is started.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import data as labdata
from .. import metrics
from . import director_common as dc
from . import m4_step2 as s2
from . import m4h

NAME = "m4f_funding_filter"
PREREG = "results/m4f_funding_filter_prereg.md"
IS_FROM, IS_TO, OOS_FROM, OOS_TO, CUT = m4h.IS_FROM, m4h.IS_TO, m4h.OOS_FROM, m4h.OOS_TO, m4h.CUT
YEARS = m4h.YEARS_OOS
DAY_US, HOUR_US = m4h.DAY_US, m4h.HOUR_US
K, CAPITAL = 10, m4h.ACCOUNTS["230usd"]
WINDOW_H, MIN_HOURS = 72, 48                # the signal's window and the hourly rates it needs from Hyperliquid
Q_SHORT, Q_LONG = 10.0, 90.0                # X's percentiles of the in-sample candidates (fixed in the prereg)
SMALL = (50.0, 100.0)                       # accounts reported for positions only (no return, no trial)
CHECK_TOL = s2.CHECK_TOL
PBO_MAX = s2.PBO_MAX
VARIANTS = {"short": (False, True), "long": (True, False), "both": (True, True)}     # (filter longs, filter shorts)
CASES = ("late", "era")                     # one close late and on time, both at the era's costs


def trial(id_: str, sharpe: float) -> dict:
    return {"id": id_, "family": "small", "n": 1, "sharpe": float(sharpe), "source": PREREG}


def trials_of(ins: dict[str, float]) -> list[dict]:
    """The 6 trials small:m4f:<variant>:<case> with their in-sample Sharpes (the base rule is M4S2's, not counted)."""
    return [trial(f"small:m4f:{v}:{c}", ins[f"{v}:{c}"]) for v in VARIANTS for c in CASES]


# ---------------------------------------------------------------- the signal

def fund3_binance(F1: np.ndarray, days: np.ndarray) -> np.ndarray:
    """(T, N) Binance's funding settled over days d-2, d-1 and d (the panel's fund1, a missing day 0)."""
    cs = np.vstack([np.zeros((1, F1.shape[1])), np.cumsum(np.nan_to_num(F1), axis=0)])
    j = np.searchsorted(days, days - 2 * DAY_US, side="left")
    return cs[np.arange(len(days)) + 1] - cs[j]


def hl_records(coins: list[str | None], free: Path | None = None, perps_all: Path | None = None) -> dict:
    """{coin: (ts, rate)} Hyperliquid's hourly funding before the lockbox: <data>/free/hyperliquid's file where it has
    the coin, else perps_all's per-coin file (the record M4L's band pays)."""
    free = free or labdata.ROOT / "free" / "hyperliquid" / "funding.parquet"
    perps_all = perps_all or labdata.ROOT / "free" / "perps_all" / "hyperliquid" / "funding"
    want = sorted({c for c in coins if c})
    out = {}
    if free.exists():
        f = (pl.read_parquet(free, columns=["ts_us", "coin", "funding_rate"])
             .filter(pl.col("coin").is_in(want) & (pl.col("ts_us") < dc.us(m4h.LOCKBOX))))
        for c, g in f.group_by("coin"):
            g = g.unique("ts_us").sort("ts_us")
            out[c[0]] = (g["ts_us"].to_numpy(), np.nan_to_num(g["funding_rate"].to_numpy().astype(float)))
    for c in want:
        p = perps_all / f"{c}.parquet"
        if c in out or not p.exists():
            continue
        g = (pl.read_parquet(p, columns=["ts_us", "funding_rate"]).unique("ts_us").sort("ts_us")
             .filter(pl.col("ts_us") < dc.us(m4h.LOCKBOX)))
        out[c] = (g["ts_us"].to_numpy(), np.nan_to_num(g["funding_rate"].to_numpy().astype(float)))
    return out


def fund3_hl(days: np.ndarray, coins: list[str | None], rec: dict) -> np.ndarray:
    """(T, N) Hyperliquid's hourly funding settled in (d + 1 00:00 - 72 h, d + 1 00:00], NaN where the window holds
    fewer than MIN_HOURS rates."""
    out = np.full((len(days), len(coins)), np.nan)
    b = np.asarray(days) + DAY_US
    for j, c in enumerate(coins):
        if c not in rec:
            continue
        ts, rate = rec[c]
        s, n = m4h.window_sums(ts, rate, b - WINDOW_H * HOUR_US, b)
        out[:, j] = np.where(n >= MIN_HOURS, s, np.nan)
    return out


def signal(B3: np.ndarray, H3: np.ndarray | None) -> np.ndarray:
    """Hyperliquid's 3-day funding where held, Binance's elsewhere (in sample H3 is None: Binance's only)."""
    return B3 if H3 is None else np.where(np.isfinite(H3), H3, B3)


def thresholds(X: dict, sig: np.ndarray, t0: int, t1: int) -> dict:
    """X_short and X_long from the in-sample candidates (the K lowest and K highest scored of each day's 100 most
    liquid, Binance's universe): max(0, -q10) and max(0, q90), and the share of candidates beyond them."""
    lo, hi = [], []
    for t in range(t0, t1 + 1):
        idx = m4h.liquid(X["score"][t], X["liq"][t], None)
        if len(idx) < 2 * K:
            continue
        order = idx[np.argsort(-X["score"][t][idx])]
        hi.append(sig[t, order[:K]])
        lo.append(sig[t, order[-K:]])
    lo, hi = np.concatenate(lo), np.concatenate(hi)
    lo, hi = lo[np.isfinite(lo)], hi[np.isfinite(hi)]
    q10, q90 = float(np.percentile(lo, Q_SHORT)), float(np.percentile(hi, Q_LONG))
    xs, xl = max(0.0, -q10), max(0.0, q90)
    return {"x_short": xs, "x_long": xl, "q10_short": q10, "q90_long": q90, "n_short": int(len(lo)),
            "n_long": int(len(hi)), "drop_short": float((lo < -xs).mean()), "drop_long": float((hi > xl).mean())}


def blocks(sig: np.ndarray, th: dict, variant: str | None, late: bool) -> tuple[np.ndarray | None, np.ndarray | None]:
    """(no_long, no_short) (T, N) bool of a variant (None: the base rule); late: the signal one row later."""
    if variant is None:
        return None, None
    s = s2.late_score(sig) if late else sig
    fl, fs = VARIANTS[variant]
    with np.errstate(invalid="ignore"):
        return (s > th["x_long"] if fl else None), (s < -th["x_short"] if fs else None)


# ---------------------------------------------------------------- the account (m4h's, with the filter)

def targets(w: np.ndarray, score: np.ndarray, idx: np.ndarray, k: int, gross: float,
            no_long: np.ndarray | None = None, no_short: np.ndarray | None = None) -> np.ndarray:
    """m4h.targets with a side's blocked names neither entered nor kept there; the universe idx and the ranks (the
    buffer's halves) unchanged. Without blocks it is m4h.targets."""
    tgt = np.zeros(len(w))
    if len(idx) < 2 * k:
        return tgt
    nl = np.zeros(len(w), dtype=bool) if no_long is None else no_long
    ns = np.zeros(len(w), dtype=bool) if no_short is None else no_short
    e, cap = gross * 0.5 / k, gross / k
    exit_k = max(k, int(m4h.EXIT_FRAC * len(idx)))
    order = idx[np.argsort(-score[idx])]
    top_keep, bot_keep = set(order[:exit_k]), set(order[-exit_k:])
    longs = [i for i in np.flatnonzero(w > 0) if i in top_keep and not nl[i]]
    shorts = [i for i in np.flatnonzero(w < 0) if i in bot_keep and not ns[i]]
    tgt[longs] = np.minimum(w[longs], cap)
    tgt[shorts] = np.maximum(w[shorts], -cap)
    for i in order:
        if len(longs) >= k:
            break
        if i not in longs and i not in shorts and not nl[i]:
            longs.append(i)
            tgt[i] = e
    for i in order[::-1]:
        if len(shorts) >= k:
            break
        if i not in shorts and i not in longs and not ns[i]:
            shorts.append(i)
            tgt[i] = -e
    return tgt


def simulate(X: dict, t0: int, t1: int, capital: float | None, S: np.ndarray, listed: np.ndarray | None,
             late: bool, hl_funding: bool, no_long: np.ndarray | None = None,
             no_short: np.ndarray | None = None) -> dict:
    """m4h.simulate of the judged cell's account (k 10, 1x, 01:00 fills, the cost matrix S a side with the fee in it,
    as m4_step2.m4_run) with the filter; also the price P&L, funding by leg, the traded and the positions held."""
    R = np.nan_to_num(X["R"])
    F = X["F_hl"] if hl_funding else np.full(R.shape, np.nan)
    score = s2.late_score(X["score"]) if late else X["score"]
    px, dec, mult = X["P"], X["dec"], X["mult"]
    pos = np.zeros(R.shape[1])
    eq = float(capital) if capital else 1.0
    n = t1 - t0 + 1
    out = np.zeros(n)
    c = {"wanted": 0, "sent": 0, "skip_min": 0, "gross": 0.0, "cost": 0.0, "fund_long": 0.0, "fund_short": 0.0,
         "traded": 0.0, "held": 0.0, "eq_days": 0.0, "dead": None}
    for t in range(t0, t1 + 1):
        a = t - t0
        idx = m4h.liquid(score[t], X["liq"][t], listed[t] if listed is not None else None)
        w = pos / eq
        tgt = targets(w, score[t], idx, K, 1, None if no_long is None else no_long[t],
                      None if no_short is None else no_short[t])
        start, cost = eq, 0.0
        for j in np.flatnonzero((tgt != 0) | (pos != 0)):
            goal = tgt[j] * eq
            if capital:
                goal = m4h.round_size(goal, px[t, j] * mult[j], dec[j])
            delta = goal - pos[j]
            if pos[j] == 0 and tgt[j] != 0:
                c["wanted"] += 1
            if abs(delta) < 1e-12:
                if pos[j] == 0 and tgt[j] != 0:
                    c["skip_min"] += 1
                continue
            if capital and goal != 0 and abs(delta) < m4h.MIN_ORDER:
                if pos[j] == 0:
                    c["skip_min"] += 1
                continue
            if pos[j] == 0:
                c["sent"] += 1
            cost += abs(delta) * S[t, j]
            c["traded"] += abs(delta) / start
            pos[j] = goal
        f_t = np.nan_to_num(np.where(np.isfinite(F[t]), F[t], X["Fb"][t]))
        fl, fs = float(np.dot(np.maximum(pos, 0), f_t)), float(np.dot(np.minimum(pos, 0), f_t))
        pnl = float(np.dot(pos, R[t]))
        c["held"] += int((pos != 0).sum())
        pos = pos * (1 + R[t])
        eq = eq + pnl - fl - fs - cost
        c["gross"] += pnl
        c["cost"] += cost
        c["fund_long"] += fl
        c["fund_short"] += fs
        c["eq_days"] += start
        if eq <= 0:
            out[a] = -1.0
            c["dead"] = int(t)
            break
        out[a] = eq / start - 1
    c["days"] = n
    return {"ret": out, **c}


def summary(r: dict, days: np.ndarray) -> dict:
    """A case's numbers: Sharpe, CAGR, drawdown, Sharpe by year; gross, funding (by leg), cost and net a year as a
    share of equity; one-way turnover a day; positions held."""
    x, ed = r["ret"], r["eq_days"] or float("nan")
    yr = dc.years_of(days)
    fund = r["fund_long"] + r["fund_short"]
    return {"sharpe": m4h.ann_sharpe(x), "cagr": m4h.cagr(x), "max_dd": m4h.max_dd(x),
            "by_year": {str(y): m4h.ann_sharpe(x[yr == y]) for y in YEARS if (yr == y).any()},
            "gross_ann": r["gross"] / ed * m4h.YEAR, "funding_ann": fund / ed * m4h.YEAR,
            "funding_long_ann": r["fund_long"] / ed * m4h.YEAR, "funding_short_ann": r["fund_short"] / ed * m4h.YEAR,
            "cost_ann": r["cost"] / ed * m4h.YEAR, "net_ann": (r["gross"] - fund - r["cost"]) / ed * m4h.YEAR,
            "turnover": r["traded"] / r["days"], "held": r["held"] / r["days"], "dead": r["dead"]}


def positions(r: dict) -> dict:
    """What survives on a small account: positions held a day and the share of wanted entries sent."""
    return {"held": r["held"] / r["days"], "sent_share": r["sent"] / r["wanted"] if r["wanted"] else None,
            "wanted": r["wanted"]}


# ---------------------------------------------------------------- judging

def passes(v: dict, base: dict, pbo: float | None) -> dict:
    """The prereg's four conditions of a variant against the base rule on the validation days."""
    c = {"sharpe": all(v[k]["sharpe"] > base[k]["sharpe"] for k in CASES),
         "cagr": all(v[k]["cagr"] > base[k]["cagr"] for k in CASES),
         "funding": v["late"]["funding_ann"] < base["late"]["funding_ann"],
         "pbo": pbo is not None and pbo < PBO_MAX}
    return {**c, "pass": all(c.values())}


def proposal(rows: dict, ins: dict) -> str | None:
    """The passing variant with the highest in-sample late Sharpe, or None."""
    ok = [v for v in VARIANTS if rows[v]["judge"]["pass"]]
    return max(ok, key=lambda v: ins[f"{v}:late"]) if ok else None


def source_shares(H3: np.ndarray, sig: np.ndarray, days: np.ndarray, held: np.ndarray) -> dict:
    """By year, the share of the validation's decisions (coin-days in the 100 most liquid listed) whose signal came
    from Hyperliquid's record."""
    yr = dc.years_of(days)
    out = {}
    for y in sorted(set(yr)):
        m = held[yr == y] & np.isfinite(sig[yr == y])
        out[str(y)] = float(np.isfinite(H3[yr == y])[m].mean()) if m.any() else None
    return out


def universe_mask(X: dict, t0: int, t1: int, listed: np.ndarray | None) -> np.ndarray:
    """(rows, N) the day's 100 most liquid (listed) scored coins."""
    m = np.zeros((t1 - t0 + 1, X["R"].shape[1]), dtype=bool)
    for t in range(t0, t1 + 1):
        m[t - t0, m4h.liquid(X["score"][t], X["liq"][t], listed[t] if listed is not None else None)] = True
    return m


# ---------------------------------------------------------------- the run

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        o = json.loads((rep / "latest.json").read_text(encoding="utf-8"))
        write_json(o)
        dc.write_results(NAME, markdown(o), HEAD)
        return 0
    register = "--no-register" not in argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    from . import two_leads_t6b as t6b

    P, st = m4h.frozen_panel(log=log)
    tag = "_" + st["sha256"][:12]
    X = m4h.build(log, P, tag)
    days = X["days"]
    F1 = m4h.panel_matrix(P, days, X["syms"], "fund1")
    del P
    i0, i1 = m4h.window_rows(days, IS_FROM, IS_TO)
    o0, o1 = m4h.window_rows(days, OOS_FROM, OOS_TO)
    lh = X["listed"]
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st,
           "oos_from": OOS_FROM, "oos_to": OOS_TO}

    # Checks first: the band, then the study's account with no filter against m4h and M4S2's stored late series.
    fh = t6b.fill_hours(CUT)
    Dx, _ = t6b.depth_matrix(days, [t6b.coin_key(s) for s in X["syms"]], fh, s2.DEPTH_USD)
    Sx = s2.era_cost(s2.venue_fee(days, "hyperliquid"), Dx, X["slip"])
    check = check_base(X, Sx, o0, o1)
    out["check"] = check
    log("checks: " + ", ".join(f"{k} {v['max_diff']}" for k, v in check.items()))
    if not all(v["ok"] for v in check.values()):
        out["stopped"] = "a check failed: the base rule does not rebuild its stored series"
        rep.mkdir(parents=True, exist_ok=True)
        (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        dc.write_results(NAME, markdown(out), HEAD)
        log(out["stopped"])
        return 1

    # The signal, X from the in-sample window only, every trial's in-sample Sharpe before any validation number.
    B3 = fund3_binance(F1, days)
    H3 = fund3_hl(days, X["coin"], hl_records(X["coin"]))
    th = thresholds(X, B3, i0, i1)
    log(f"X_short {th['x_short']:.6f}, X_long {th['x_long']:.6f}")
    ins = {}
    for v in (None, *VARIANTS):
        for case in CASES:
            nl, ns = blocks(B3, th, v, case == "late")
            r = simulate(X, i0, i1, CAPITAL, Sx, None, case == "late", False, nl, ns)
            ins[f"{v or 'base'}:{case}"] = m4h.ann_sharpe(r["ret"])
    T = trials_of(ins)
    if register:
        metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f, extra=T) for f in ("all", "small")}
    log(f"{len(T)} trials registered; pool {pools['all']['n_trials']:,}")

    # The validation days.
    od = days[o0:o1 + 1]
    sig = signal(B3, H3)
    rows, late_is, late_oos = {}, {}, {}
    for v in (None, *VARIANTS):
        name = v or "base"
        row = {}
        for case in CASES:
            nl, ns = blocks(sig, th, v, case == "late")
            r = simulate(X, o0, o1, CAPITAL, Sx, lh, case == "late", True, nl, ns)
            row[case] = summary(r, od)
            if case == "late":
                late_oos[name] = r["ret"]
                nl_i, ns_i = blocks(B3, th, v, True)
                late_is[name] = simulate(X, i0, i1, CAPITAL, Sx, None, True, False, nl_i, ns_i)["ret"]
        nl, ns = blocks(sig, th, v, False)
        row["small"] = {f"{int(c)}usd": positions(simulate(X, o0, o1, c, Sx, lh, False, True, nl, ns)) for c in SMALL}
        row["dsr_all"] = metrics.dsr(late_oos[name], pools["all"])
        row["dsr_small"] = metrics.dsr(late_oos[name], pools["small"])
        row["oos_returns"] = [round(float(x), 10) for x in late_oos[name]]
        rows[name] = row
        log(f"{name}: late {row['late']['sharpe']:.2f}, era {row['era']['sharpe']:.2f}")
    pbo = s2.pbo_of({k: np.r_[late_is[k], late_oos[k]] for k in rows})
    for v in VARIANTS:
        rows[v]["judge"] = passes(rows[v], rows["base"], None if pbo is None else pbo["pbo"])
    out.update({"thresholds": th, "in_sample": ins, "rows": rows, "pbo": pbo, "proposal": proposal(rows, ins),
                "sources": source_shares(H3[o0:o1 + 1], sig[o0:o1 + 1], od, universe_mask(X, o0, o1, lh)),
                "trials": [t["id"] for t in T],
                "pool": {f: {"n_trials": p["n_trials"], "sr0_annual": p["sr0_annual"]} for f, p in pools.items()}})
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    write_json(out)
    dc.write_results(NAME, markdown(out), HEAD)
    log("done")
    return 0


def check_base(X: dict, Sx: np.ndarray, o0: int, o1: int, out: Path | None = None,
               stored: Path | None = None) -> dict:
    """The band (m4h.simulate on time at the band's costs against m4h_judged.parquet) and this module's account with
    no filter, late at the era's costs, against m4h.simulate and M4S2's stored late series of m4_hl_small."""
    nan = np.full(X["R"].shape, np.nan)
    res = {}
    c = m4h.SERIES["m4_hl_small"]
    x = m4h.simulate({**X, "F": X["F_hl"], "F2": nan}, o0, o1, K, 1, c["capital"], c["fee"], "base", X["listed"])["ret"]
    p = (out or m4h.series_dir()) / c["file"]
    s = pl.read_parquet(p).sort("day") if p.exists() else None
    ok = s is not None and s.height == len(x) and np.array_equal(s["day"].to_numpy(), X["days"][o0:o1 + 1])
    res["band"] = diff(s["ret"].to_numpy() if ok else None, x)
    mine = simulate(X, o0, o1, CAPITAL, Sx, X["listed"], True, True)["ret"]
    ref = m4h.simulate({**X, "slip": Sx, "F": X["F_hl"], "F2": nan, "score": s2.late_score(X["score"])}, o0, o1, K, 1,
                       CAPITAL, 0.0, "base", X["listed"])["ret"]
    res["m4h"] = diff(ref, mine)
    sp = stored or dc.RESULTS / f"{s2.NAME}.json"
    st = json.loads(sp.read_text(encoding="utf-8"))["books"]["m4_hl_small"]["oos_returns"] if sp.exists() else None
    res["m4s2"] = diff(None if st is None else np.asarray(st, dtype=float), mine)
    return res


def diff(a: np.ndarray | None, b: np.ndarray) -> dict:
    d = None if a is None or len(a) != len(b) else float(np.max(np.abs(np.asarray(a) - b)))
    return {"days": int(len(b)), "max_diff": d, "ok": d is not None and d <= CHECK_TOL}


def write_json(o: dict) -> None:
    """results/m4f_funding_filter.json: X, the rows (each case's numbers, the tested late series), PBO, the proposal."""
    keep = ("generated", "prereg", "check", "thresholds", "in_sample", "rows", "pbo", "proposal", "sources", "trials",
            "pool", "stopped")
    d = {k: o.get(k) for k in keep if k in o}
    d["panel"] = (o.get("panel") or {}).get("sha256")
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(d, indent=1, default=float), encoding="utf-8")


# ---------------------------------------------------------------- the results file

HEAD = """# M4F: a funding filter for M4's legs (m4f_short, m4f_long, m4f_both), a new trial family

Pre-registered in `results/m4f_funding_filter_prereg.md` (committed first). Code: `lab.experiments.m4f_funding_filter`,
tests `tests/test_m4f_funding_filter.py`. The tables below the marker are generated.
"""

LABELS = {"base": "m4_hl_small's rule (base)", "short": "m4f_short", "long": "m4f_long", "both": "m4f_both"}


def _pc(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:.1f} %"


def markdown(o: dict) -> str:
    st = o.get("panel") or {}
    md = [f"Generated {o['generated']}. M4L's frozen panel {(st.get('sha256') or '')[:12]} (built {st.get('built')}), "
          f"cut at {CUT}; validation decision days {OOS_FROM} to {OOS_TO}; in sample {IS_FROM} to {IS_TO} on the "
          "Binance universe; the lockbox (from 2026-07-01) not read.", ""]
    md.append("Checks (largest daily difference, bar 1e-9): " + "; ".join(
        f"{k} {'matches' if v['ok'] else 'DIFFERS'} over {v['days']} days "
        f"({'n/a' if v['max_diff'] is None else format(v['max_diff'], '.1e')})"
        for k, v in (o.get("check") or {}).items()) + " (band: m4h_judged.parquet; m4h: m4h.simulate late at the "
        "era's costs; m4s2: M4S2's stored late series).")
    if o.get("stopped"):
        return "\n".join(md + ["", f"**Stopped**: {o['stopped']}. No trial was registered, no number judged."]) + "\n"
    th, p = o["thresholds"], o["pool"]
    md += ["", f"X from the in-sample candidates (Binance's 3-day funding): X_short {th['x_short'] * 1e4:.2f} bps "
           f"(q10 {th['q10_short'] * 1e4:.2f} bps over {th['n_short']:,} short candidates, {_pc(th['drop_short'])} "
           f"beyond), X_long {th['x_long'] * 1e4:.2f} bps (q90 {th['q90_long'] * 1e4:.2f} bps over "
           f"{th['n_long']:,} long candidates, {_pc(th['drop_long'])} beyond).", "",
           "Signal from Hyperliquid's record on the validation days (share of the 100 most liquid listed coin-days): "
           + ", ".join(f"{y} {_pc(v)}" for y, v in o["sources"].items()) + "; Binance's on the rest.", "",
           f"{len(o['trials'])} trials in R5's registry (small, with their in-sample Sharpes, before any validation "
           f"number); pool {p['all']['n_trials']:,} (small {p['small']['n_trials']:,}), noise bar "
           f"{p['all']['sr0_annual']:.2f} a year.", "", "## Each rule on the validation days, at the era's costs", "",
           "| rule | case | Sharpe | CAGR | max DD | gross | funding | of it long / short | cost | net | turnover a "
           "day | held | 2024 | 2025 | 2026 |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, r in o["rows"].items():
        for case, lab in (("late", "one close late"), ("era", "on time")):
            x = r[case]
            y = x["by_year"]
            md.append(f"| {LABELS[k]} | {lab} | {x['sharpe']:.2f} | {_pc(x['cagr'])} | {_pc(x['max_dd'])} | "
                      f"{_pc(x['gross_ann'])} | {_pc(-x['funding_ann'])} | {_pc(-x['funding_long_ann'])} / "
                      f"{_pc(-x['funding_short_ann'])} | {_pc(-x['cost_ann'])} | {_pc(x['net_ann'])} | "
                      f"{_pc(x['turnover'])} | {x['held']:.1f} | "
                      + " | ".join(f"{y[str(a)]:.2f}" if str(a) in y else "n/a" for a in YEARS) + " |")
    md += ["", "Gross, funding (received positive, paid negative), cost and net are a year as a share of equity "
           "(arithmetic); CAGR compounds the daily net.", "",
           "## Deflation, PBO and the pass rule", "",
           "| rule | in-sample late Sharpe | DSR all | DSR small | Sharpe late > base | ... on time | CAGR both > base "
           "| less funding | PBO < 0.2 | pass |", "|---|---|---|---|---|---|---|---|---|---|"]
    pb = o.get("pbo")
    for k, r in o["rows"].items():
        j = r.get("judge")
        late_up = r["late"]["sharpe"] > o["rows"]["base"]["late"]["sharpe"]
        era_up = r["era"]["sharpe"] > o["rows"]["base"]["era"]["sharpe"]
        yn = lambda b: "yes" if b else "no"         # noqa: E731
        md.append(f"| {LABELS[k]} | {o['in_sample'][f'{k}:late']:.2f} | {r['dsr_all']:.3f} | {r['dsr_small']:.3f} | "
                  + (" | | | | | |" if j is None else
                     f"{yn(late_up)} | {yn(era_up)} | {yn(j['cagr'])} | {yn(j['funding'])} | {yn(j['pbo'])} | "
                     f"**{'pass' if j['pass'] else 'fail'}** |"))
    md += ["", "PBO (CSCV, 16 blocks, every split, in sample and validation days together, the four late series): "
           + ("not measured" if pb is None else f"{pb['pbo']:.2f} over {pb['n']} ({pb['combos']:,} splits, "
                                                 f"{pb['days']} days, median logit {pb['median_logit']:.2f})") + ".", ""]
    md += ["## What survives on a small account (on time, positions only; no return computed for a result)", "",
           "| rule | held at 50 USD | entries sent | held at 100 USD | entries sent | held at 230 USD |",
           "|---|---|---|---|---|---|"]
    for k, r in o["rows"].items():
        s = r["small"]
        md.append(f"| {LABELS[k]} | {s['50usd']['held']:.1f} | {_pc(s['50usd']['sent_share'])} | "
                  f"{s['100usd']['held']:.1f} | {_pc(s['100usd']['sent_share'])} | {r['era']['held']:.1f} |")
    pr = o.get("proposal")
    md += ["", "**Proposal**: " + (f"a separate paper book `m4f_{pr}` next to m4_hl_small (not started; the owner "
                                    "decides)." if pr else "none; no variant passes the pre-registered rule.")]
    return "\n".join(md) + "\n"


if __name__ == "__main__":
    sys.exit(main())
