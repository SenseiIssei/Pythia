"""Young against old perps of equal volatility: does steady new supply pull young coins down?

Pre-registered in results/perp_age_prereg.md; results in results/perp_age.md and .json.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.perp_age     the one run
    python -m lab.experiments.perp_age --pairs      the count of pairs a month alone, no return
    python -m lab.experiments.perp_age --report     results/perp_age.md again from the .json

At the close of the first day of a month t: short perps listed 90 to 540 days, long perps older than 1,080, matched one to one by
28-day volatility and turnover, entered at the close of t + 1 and held to the close of the next month's second day. Order of the run:
the pairs, the stop at fewer than 36 months with 5 pairs, the leak check on the choice, the trial, the returns. Reads the stored files
only (<data>/hist/binance_um, xs_daily's panel for the low-volatility book); no row from 2026-07-01 on is kept. One counted
trial. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import upbit_listing_fade as U
from .m4_residual import ols, ols_se
from .picks_ls import perp_base
from .upbit_fade_control import NEVER

NAME = "perp_age"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
DAY_US = pit.DAY_US
START, CUT = date(2020, 1, 1), date(2026, 7, 1)     # the archive's first day; nothing from CUT on is kept
FIRST, LAST = date(2022, 1, 1), date(2026, 5, 1)    # the decisions
LV_LAST = date(2026, 6, 2)                          # the last exit; the low-volatility book reads no later row
GAP, JUMP = 3, math.log(10)                         # xs_daily's break: more than 3 days, or tenfold
HOLE = (date(2022, 2, 25), date(2022, 3, 1))        # the store lacks the days between for 48 perps: no break
YOUNG, OLD = (90, 540), 1080
WIN, TOP, MIN_USD = 28, 100, 5e6
VOL_X, TURN_X, FAR = math.log(1.35), math.log(3), 1.0
MOST, LEAST, MONTHS = 10, 5, 36
COST, STRESS = 0.0040, 0.0080
LV_COST = 0.0010                                    # per unit of turnover: a pair's four fills make 40 bps
BAR = {"mean": 0.0100, "t": 2.5, "alpha_t": 1.5, "fall": 0.25}
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the data

def panel(root: Path) -> dict:
    """Day x perp arrays of every USDT perp's bars with volume and its funding: open, close, qv (NaN without a bar), f_in the
    rates settled inside a day, f_end the one at its end, n_f how many. The days from START to CUT - 1, the perps by name."""
    lo, hi = pit.us_of(START), pit.us_of(CUT)
    base = root / "hist/binance_um"
    k = (pl.scan_parquet(str(base / "klines_1d/symbol=*USDT/*.parquet"), hive_partitioning=True)
         .select("symbol", "open_time_us", "open", "close", "volume", "quote_volume")
         .filter((pl.col("open_time_us") >= lo) & (pl.col("open_time_us") + DAY_US <= hi)).collect()
         .unique(["symbol", "open_time_us"], keep="first").filter(pl.col("volume") > 0))
    names = sorted(k["symbol"].unique().to_list())
    col = {s: j for j, s in enumerate(names)}
    T = (CUT - START).days
    r = ((k["open_time_us"] - lo) // DAY_US).to_numpy()
    c = k["symbol"].replace_strict(col, return_dtype=pl.Int64).to_numpy()
    out = {"days": lo + np.arange(T, dtype=np.int64) * DAY_US, "names": names}
    for a, b in (("open", "open"), ("close", "close"), ("qv", "quote_volume")):
        out[a] = np.full((T, len(names)), np.nan)
        out[a][r, c] = k[b].to_numpy()
    for a in ("f_in", "f_end", "n_f"):
        out[a] = np.zeros((T, len(names)))
    with ThreadPoolExecutor(4) as ex:
        rates = list(ex.map(lambda s: U.funding(root, s, hi), names))
    for j, paid in enumerate(rates):
        for ts, rate in paid:                       # a settlement at 24:00 belongs to its day
            d, rest = divmod(ts - 1 - lo, DAY_US)
            if 0 <= d < T:
                out["f_end" if rest == DAY_US - 1 else "f_in"][d, j] += rate
                out["n_f"][d, j] += 1
    return out


def first_bars(days: np.ndarray, open_: np.ndarray, close: np.ndarray) -> np.ndarray:
    """(T, N) the row of the perp's first bar, as known on each day it has one (-1 without a bar): a reused ticker starts again."""
    T, N = close.shape
    hole = tuple(pit.us_of(d) for d in HOLE)
    out = np.full((T, N), -1, dtype=np.int64)
    last, start = np.full(N, -1), np.full(N, -1)
    for t in range(T):
        on = np.isfinite(close[t])
        prev = np.where(last >= 0, close[last, np.arange(N)], np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            jump = np.abs(np.log(open_[t] / prev)) > JUMP
        gap = t - last > GAP
        if days[t] == hole[1]:
            gap &= days[last] != hole[0]
        start = np.where(on & ((last < 0) | gap | jump), t, start)
        last = np.where(on, t, last)
        out[t] = np.where(on, start, -1)
    return out


# ---------------------------------------------------------------- the pairs (no return)

def decisions(days: np.ndarray) -> list[int]:
    """The rows of the first day of every month in the study's span."""
    ds = [pit.day_of(int(x)) for x in days]
    return [t for t, d in enumerate(ds) if d.day == 1 and FIRST <= d <= LAST]


def eligible(D: dict, first: np.ndarray, t: int, names: list[str]) -> list[dict]:
    """The TOP perps by median turnover at the close of row t, with volatility and age; reads rows t - 28 to t."""
    if t < WIN:
        return []
    c, q = D["close"][t - WIN: t + 1], D["qv"][t - WIN + 1: t + 1]
    ok = np.isfinite(c).all(0) & np.isfinite(q).all(0) & (first[t] >= 0) & (first[t] <= t - WIN) & (D["n_f"][t] > 0)
    out = []
    for j in np.flatnonzero(ok):
        turn = float(np.median(q[:, j]))
        vol = float(np.diff(np.log(c[:, j])).std(ddof=1))
        if names[j] not in NEVER and turn >= MIN_USD and vol > 0:
            out.append({"j": int(j), "perp": names[j], "turn": turn, "vol": vol, "age": int(t - first[t, j])})
    return sorted(out, key=lambda r: (-r["turn"], r["perp"]))[:TOP]


def distance(y: dict, o: dict) -> float:
    return math.hypot(math.log(y["vol"] / o["vol"]) / VOL_X, math.log(y["turn"] / o["turn"]) / TURN_X)


def match(rows: list[dict]) -> list[dict]:
    """Young coins from the highest turnover down, each with the nearest unused old one within FAR; at most MOST pairs."""
    old = [r for r in rows if r["age"] > OLD]
    out = []
    for y in (r for r in rows if YOUNG[0] <= r["age"] <= YOUNG[1]):
        near = min(((distance(y, o), o["perp"], i) for i, o in enumerate(old)), default=None)
        if near and near[0] <= FAR:
            out.append({"young": y, "old": old.pop(near[2]), "distance": near[0]})
            if len(out) == MOST:
                break
    return out


def choose(D: dict, names: list[str]) -> dict[int, dict]:
    """{decision row: the counts and pairs of that month}."""
    first = first_bars(D["days"], D["open"], D["close"])
    out = {}
    for t in decisions(D["days"]):
        rows = eligible(D, first, t, names)
        out[t] = {"eligible": len(rows), "young": sum(YOUNG[0] <= r["age"] <= YOUNG[1] for r in rows),
                  "old": sum(r["age"] > OLD for r in rows), "pairs": match(rows)}
    return out


def book(D: dict, names: list[str]) -> np.ndarray:
    """The choice as an array for the leak check: -k for the short of pair k on the decision day, +k for its long."""
    W = np.zeros(D["close"].shape)
    for t, m in choose(D, names).items():
        for k, p in enumerate(m["pairs"], 1):
            W[t, p["young"]["j"]], W[t, p["old"]["j"]] = -k, k
    return W


def leak(P: dict, traded: list[int], fn=book) -> dict:
    """lab.leak on the choice from the raw arrays."""
    from ..leak import _cuts, check
    D = {x: P[x] for x in ("days", "open", "close", "qv", "n_f")}
    key = [traded[0], traded[len(traded) // 2], traded[-1]]
    cuts = sorted({*_cuts(np.arange(len(P["days"])), 4), *key, *(t - 1 for t in key)})
    return check(lambda x: fn(x, P["names"]), D, cuts=cuts, name=NAME)


# ---------------------------------------------------------------- the returns

def exit_row(days: np.ndarray, t: int) -> int:
    """The row of the second day of the next month."""
    d = pit.day_of(int(days[t]))
    return t + ((d.replace(day=28) + timedelta(days=4)).replace(day=2) - d).days


def leg(P: dict, first: np.ndarray, j: int, e: int, x: int) -> dict | None:
    """One perp from the close of row e to that of x: price and funding a long would have, as a share of the entry, at every close
    (cumulated), and the row of its last bar if the perp ends before x. None without a bar on e."""
    if first[e, j] < 0:
        return None
    seg = np.flatnonzero(first[:, j] == first[e, j])
    end = int(min(x, seg[-1]))
    c = np.empty(end - e + 1)
    for i, t in enumerate(range(e, end + 1)):
        c[i] = P["close"][t, j] if first[t, j] >= 0 else c[i - 1]
    f = P["f_in"][e + 1: end + 1, j] * c[:-1] + P["f_end"][e + 1: end + 1, j] * c[1:]
    return {"end": end, "px": c / c[0] - 1, "fund": np.concatenate([[0.0], -np.cumsum(f)]) / c[0],
            "unpaid": int((P["n_f"][e + 1: end + 1, j] == 0).sum())}


def trade(P: dict, first: np.ndarray, p: dict, e: int, x: int) -> dict | None:
    """One pair: short the young, long the old, both closed at the earlier end. Shares of one leg's notional, before costs."""
    y, o = (leg(P, first, p[s]["j"], e, x) for s in ("young", "old"))
    if y is None or o is None:
        return None
    n = min(y["end"], o["end"]) - e
    path = -y["px"][: n + 1] - y["fund"][: n + 1] + o["px"][: n + 1] + o["fund"][: n + 1]
    return {"short_px": -float(y["px"][n]), "long_px": float(o["px"][n]), "short_fund": -float(y["fund"][n]), "long_fund": float(o["fund"][n]),
            "gross": float(path[-1]), "early": n < x - e, "exit": e + n, "unpaid": y["unpaid"] + o["unpaid"],
            "path": np.concatenate([path, np.full(x - e - n, path[-1])])}


def lowvol(root_days: tuple[date, date] = (FIRST, LV_LAST)) -> tuple[np.ndarray, dict]:
    """(decision days, m4_residual's low-volatility book) from xs_daily's stored panel, only the rows of root_days. The return of
    day d runs from 01:00 of d + 1 to 01:00 of d + 2."""
    from . import xs_daily as xs
    lo, hi = (pit.us_of(d) for d in root_days)
    P = (pl.scan_parquet(xs.CACHE / "xs_daily_panel.parquet").filter((pl.col("day") >= lo) & (pl.col("day") < hi))
         .select("day", "symbol", "eligible", "R1", "fund_hold", "perp_adv28", "adv28", "r1", "r28", "fund7", "vol28").collect())
    E = (P.filter("eligible").filter(pl.len().over("day") >= 20).sort("day", "symbol")
         .with_columns(lowvol=-pl.col("vol28"), **{f"{c}_raw": pl.col(c) for c in ("adv28", "r1", "r28", "fund7")}))
    M = xs.matrices(E, P, ["lowvol"])
    g, tu, fu, _ = xs.book_buffer(M, M["lowvol"], 10, 0.5, 100)
    return M["days"], {"gross": g, "turnover": tu, "funding": fu}


def between(days: np.ndarray, r: np.ndarray, a: int, b: int) -> float:
    """The compounded return of the days a <= day < b (us)."""
    return float(np.prod(1 + r[(days >= a) & (days < b)]) - 1)


# ---------------------------------------------------------------- the reading

def t_stat(x: np.ndarray) -> float:
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 1 and x.std() > 0 else 0.0


def fall(eq: np.ndarray) -> float:
    return float((1 - eq / np.maximum.accumulate(eq)).max())


def equity(paths: list[np.ndarray], cost: float) -> np.ndarray:
    """Daily closes of a book with N = the equity at each month's start, costs paid at the entry; cash months are flat."""
    eq = [1.0]
    for p in paths:
        eq += list(eq[-1] * (1 + p - cost))
    return np.array(eq)


def judge(gross: np.ndarray, btc: np.ndarray, lv: np.ndarray, paths: list[np.ndarray]) -> dict:
    net = gross - COST
    n = len(net)
    X = np.column_stack([btc, lv])
    coef, r2 = ols(net, X)
    se = ols_se(net, X)
    rest = np.sort(net)[:-3]
    halves = [float(net[: n // 2].mean()), float(net[n // 2:].mean())]
    v = {"months": n, "mean": float(net.mean()), "t": t_stat(net), "halves": halves, "stress": float((gross - STRESS).mean()),
         "alpha": float(coef[0]), "alpha_t": float(coef[0] / se[0]), "b_btc": float(coef[1]), "b_lowvol": float(coef[2]), "r2": r2,
         "se_btc": float(se[1]), "se_lowvol": float(se[2]), "fall": fall(equity(paths, COST)), "without3": float(rest.mean())}
    b = lambda x: f"{x * 1e4:+.0f} bps"     # noqa: E731
    v["rules"] = [{"rule": r, "value": s, "pass": bool(ok)} for r, s, ok in (
        ("(a) mean net above 100 bps a month", b(v["mean"]), v["mean"] > BAR["mean"]),
        ("(b) t over the months above 2.5", f"{v['t']:.2f}", v["t"] > BAR["t"]),
        ("(c) both halves above 0", " / ".join(b(h) for h in halves), min(halves) > 0),
        ("(d) mean above 0 at 80 bps", b(v["stress"]), v["stress"] > 0),
        ("(e) left after BTC and low volatility above 0, t above 1.5", f"{b(v['alpha'])}, t {v['alpha_t']:.2f}",
         v["alpha"] > 0 and v["alpha_t"] > BAR["alpha_t"]),
        ("(f) largest fall under 25 %", f"{v['fall']:.1%}", v["fall"] < BAR["fall"]),
        ("(g) mean above 0 without the three best months", b(v["without3"]), v["without3"] > 0))]
    v["pass"] = all(r["pass"] for r in v["rules"])
    return v


# ---------------------------------------------------------------- the run

def counts(P: dict, M: dict[int, dict]) -> list[dict]:
    return [{"month": str(pit.day_of(int(P["days"][t])))[:7], "eligible": m["eligible"], "young": m["young"], "old": m["old"],
             "pairs": len(m["pairs"])} for t, m in M.items()]


def coin_of(perp: str) -> str:
    b = perp_base(perp)
    return next((c for c, a in U.ALIAS.items() if a == b and c != "MET2"), b)


def run(root: Path) -> dict:
    from ..leak import reason
    P = panel(root)
    M = choose(P, P["names"])
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIALS[0]["id"], "counts": counts(P, M)}
    traded = [t for t, m in M.items() if len(m["pairs"]) >= LEAST]
    if len(traded) < MONTHS:
        return out | {"stopped": f"{len(traded)} months with at least {LEAST} pairs, {MONTHS} needed: no return computed"}
    lk = leak(P, traded)
    if not lk["ok"]:
        raise SystemExit(f"{NAME}: {reason(lk)}, no number computed")
    metrics.register(TRIALS)                                            # before any number
    first, us = first_bars(P["days"], P["open"], P["close"]), P["days"]
    raw = {j: int(np.flatnonzero(first[:, j] >= 0)[0]) for j in range(len(P["names"])) if (first[:, j] >= 0).any()}
    hl, bj = U.venue_days(root)["hyperliquid"], P["names"].index("BTCUSDT")
    lv_days, lv = lowvol()
    lv_net = lv["gross"] + lv["funding"] - lv["turnover"] * LV_COST
    pairs, months, paths = [], [], []
    for t in traded:
        e, x, d = t + 1, exit_row(us, t), pit.day_of(int(us[t]))
        got = [(p, r) for p in M[t]["pairs"] if (r := trade(P, first, p, e, x))]
        path = np.mean([r["path"] for _, r in got], axis=0)
        paths.append(path)
        months.append({"month": str(d)[:7], "pairs": len(got), "unopened": len(M[t]["pairs"]) - len(got), "gross": float(path[-1]),
                       "net": float(path[-1]) - COST, **{k: float(np.mean([r[k] for _, r in got])) for k in
                                                         ("short_px", "long_px", "short_fund", "long_fund")},
                       "btc": float(P["close"][x, bj] / P["close"][e, bj] - 1), "lowvol": between(lv_days, lv_net, int(us[e]), int(us[x]))})
        for p, r in got:
            y, o = p["young"], p["old"]
            pairs.append({"month": str(d)[:7], "young": y["perp"], "old": o["perp"], "age_young": y["age"], "age_old": o["age"],
                          "vol_young": y["vol"], "vol_old": o["vol"], "turn_young": y["turn"], "turn_old": o["turn"], "distance": p["distance"],
                          "hl_young": U.live_on(hl, coin_of(y["perp"]), d), "hl_old": U.live_on(hl, coin_of(o["perp"]), d),
                          "restarted": [s["perp"] for s in (y, o) if raw[s["j"]] < t - s["age"]],
                          "exit": str(pit.day_of(int(us[r["exit"]]))), "early": r["early"], "unpaid": r["unpaid"],
                          **{k: r[k] for k in ("short_px", "long_px", "short_fund", "long_fund")}, "net": r["gross"] - COST})
    a = {k: np.array([m[k] for m in months]) for k in ("gross", "net", "btc", "lowvol")}
    v = judge(a["gross"], a["btc"], a["lowvol"], paths)
    eq = equity(paths, COST)
    pool = metrics.trial_pool()
    days_of = [np.concatenate([[1.0], 1 + p[1:] - COST]) for p in paths]                # the entry's costs on the first day
    daily = np.concatenate([np.diff(z) / z[:-1] for z in days_of])
    return out | {"verdict": v, "pool": pool["n_trials"], "dsr": metrics.dsr(daily, pool), "leak": {k: lk[k] for k in ("ok", "runs", "cuts")},
                  "end": float(eq[-1]), "with_cash": float(a["net"].sum() / len(M)), "months": months, "pairs": pairs,
                  "years": [{"year": yr, "months": len(z), "mean": float(z.mean()), "sum": float(z.sum()), "won": int((z > 0).sum())}
                            for yr in sorted({m["month"][:4] for m in months})
                            for z in [np.array([m["net"] for m in months if m["month"][:4] == yr])]],
                  "alone": {k: dict(zip(("alpha", "beta", "r2"), (float(c[0]), float(c[1]), r2)))
                            for k in ("btc", "lowvol") for c, r2 in [ols(a["net"], a[k][:, None])]}}


# ---------------------------------------------------------------- the results file

HEAD = f"""# Young against old perps of equal volatility: result

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, the second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _b(x: float) -> str:
    return f"{x * 1e4:+,.0f}"


def _tab(cols: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def markdown(o: dict) -> str:
    out = [f"Generated {o['generated']}. Binance USDT perps, daily bars and funding before 2026-07-01; decisions 2022-01 to 2026-05.", ""]
    if "stopped" in o:
        out += [f"**Stopped at the count: {o['stopped']}.**", ""]
    else:
        v, ps = o["verdict"], o["pairs"]
        n = len(ps)
        out += [f"One trial, `{o['trial']}`; R5's pool {o['pool']:,}.", "",
                f"**Verdict: {'PASS' if v['pass'] else 'FAIL'}** (40 bps a pair and month, bps of one leg's notional, {v['months']} months, {n} pairs).", ""]
        out += _tab(["bar", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"] for r in v["rules"]])
        out += ["", f"`lab.leak` on the choice of pairs: clean, {o['leak']['runs']} runs at {len(o['leak']['cuts'])} cuts. The equity ends at "
                f"{o['end']:.3f} of its start. With the cash months as 0 the mean is {_b(o['with_cash'])} bps. DSR of the daily series over the pool "
                f"{o['dsr']:.3f} (higher is better, pass at 0.95).", "", "## What it is made of (not judged, means a month in bps)", ""]
        m = o["months"]
        out += _tab(["short leg, price", "long leg, price", "short leg, funding", "long leg, funding", "costs", "net"],
                    [[_b(np.mean([z[k] for z in m])) for k in ("short_px", "long_px", "short_fund", "long_fund")] + [_b(-COST), _b(v["mean"])]])
        out += ["", "## BTC and the low-volatility book (monthly OLS)", ""]
        out += _tab(["on", "left, bps a month", "beta BTC", "beta low vol", "R2"], [
            ["both (judged)", f"{_b(v['alpha'])} (t {v['alpha_t']:.2f})", f"{v['b_btc']:+.2f} (se {v['se_btc']:.2f})",
             f"{v['b_lowvol']:+.2f} (se {v['se_lowvol']:.2f})", f"{v['r2']:.2f}"],
            ["BTC alone", _b(o["alone"]["btc"]["alpha"]), f"{o['alone']['btc']['beta']:+.2f}", "", f"{o['alone']['btc']['r2']:.2f}"],
            ["low volatility alone", _b(o["alone"]["lowvol"]["alpha"]), "", f"{o['alone']['lowvol']['beta']:+.2f}", f"{o['alone']['lowvol']['r2']:.2f}"]])
        out += ["", "## Years", ""] + _tab(["year", "months", "won", "mean net bps", "sum, bps"], [
            [y["year"], y["months"], y["won"], _b(y["mean"]), _b(y["sum"])] for y in o["years"]])
        ratio = np.array([p["vol_young"] / p["vol_old"] for p in ps])
        legs = [p[f"hl_{s}"] for p in ps for s in ("young", "old")]
        again = [p for p in ps if p["restarted"]]
        out += ["", "## The pairs", "", f"Median distance {np.median([p['distance'] for p in ps]):.2f}; the young coin's volatility over the old one's: median "
                f"{np.median(ratio):.3f}, from {ratio.min():.2f} to {ratio.max():.2f}. Hyperliquid listed {np.mean(legs):.0%} of the chosen legs on the decision "
                f"day (young {np.mean([p['hl_young'] for p in ps]):.0%}, old {np.mean([p['hl_old'] for p in ps]):.0%}) and both legs of "
                f"{np.mean([p['hl_young'] and p['hl_old'] for p in ps]):.0%} of the pairs.", "",
                f"{len(again)} pairs hold a restarted ticker ({', '.join(sorted({s[:-4] for p in again for s in p['restarted']})) or 'none'}), "
                f"{sum(p['early'] for p in ps)} ended early, {sum(z['unopened'] for z in m)} were not opened; {sum(p['unpaid'] for p in ps)} held leg days have no "
                "stored settlement.", ""]
        order = sorted(ps, key=lambda p: p["net"])
        out += _tab(["", "month", "short", "long", "short leg", "long leg", "funding", "net bps", "closed"], [
            [w, p["month"], f"{p['young'][:-4]} ({p['age_young']} d)", f"{p['old'][:-4]} ({p['age_old']:,} d)", f"{p['short_px']:+.1%}", f"{p['long_px']:+.1%}",
             f"{p['short_fund'] + p['long_fund']:+.1%}", _b(p["net"]), p["exit"]] for w, q in (("worst", order[:5]), ("best", order[-3:][::-1])) for p in q])
        out += ["", "## Months", ""] + _tab(["month", "pairs", "short leg", "long leg", "funding", "net bps", "BTC", "low vol"], [
            [z["month"], z["pairs"], f"{z['short_px']:+.1%}", f"{z['long_px']:+.1%}", f"{z['short_fund'] + z['long_fund']:+.2%}", _b(z["net"]),
             f"{z['btc']:+.1%}", f"{z['lowvol']:+.1%}"] for z in m])
    have = sum(c["pairs"] >= LEAST for c in o["counts"])
    out += ["", "## The count", "", f"{have} of {len(o['counts'])} decision months have at least {LEAST} pairs ({MONTHS} needed).", ""]
    out += _tab(["month", "eligible", "young", "old", "pairs"], [[c[k] for k in ("month", "eligible", "young", "old", "pairs")] for c in o["counts"]])
    if "stopped" not in o:
        out += ["", "## What follows", "", "All bars hold: a paper book is proposed under its own registration, no money." if o["verdict"]["pass"] else
                "A bar fails: the idea ends here. No second age limit, distance or hold is tried."]
    return "\n".join(out) + "\n"


def dump(o: dict) -> str:
    """The .json, a month and a pair a line."""
    rows = {k: o[k] for k in ("counts", "months", "pairs") if k in o}
    head = json.dumps({k: v for k, v in o.items() if k not in rows}, indent=1, default=float)
    return head[:-2] + "".join(f',\n "{k}": [\n' + ",\n".join(json.dumps(r, default=float) for r in v) + "\n]" for k, v in rows.items()) + "\n}\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--pairs" in argv:
        P = panel(U.data_root())
        c = counts(P, choose(P, P["names"]))
        print("\n".join(f"{r['month']} eligible {r['eligible']} young {r['young']} old {r['old']} pairs {r['pairs']}" for r in c))
        print(f"{sum(r['pairs'] >= LEAST for r in c)} months with at least {LEAST} pairs, {MONTHS} needed")
        return 0
    if "--report" not in argv:
        out.write_text(dump(run(U.data_root())), encoding="utf-8")
    print(dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD).read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
