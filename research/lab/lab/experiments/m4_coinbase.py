"""m4_coinbase: M4's reg7n ranking on Coinbase spot, long only, changed at most once a month.

Pre-registered in results/m4_coinbase_prereg.md; results in results/m4_coinbase.md and .json. History only.

    python -m lab.experiments.m4_coinbase fetch OUT     Coinbase's list and daily candles (public, no key) into OUT
    flock <heavy lock> python -m lab.experiments.m4_coinbase refit OUT
                                                        reg7n's walk-forward scores on the panel of today, the frozen
                                                        panel's hash checked; PYTHIA_CACHE is the jobs' cache, only read
    python -m lab.experiments.m4_coinbase run OUT       both builds, once; writes the results

The last day of a month decides, the fill is the panel's 01:00 price of the 1st (P, so nothing after the decision day is
in a decision). Equal weights, ten coins kept while they are in the better half of M4's list, all USDC while BTC is below
its 200 day average. Row d of every matrix is decision day d and R[d] the return from its fill to the next day's.
Registers nothing: the two trials are printed into the result as a proposal.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import data as labdata
from . import cb_listing_t7 as t7
from . import director_common as dc

NAME = "m4_coinbase"
PREREG = "research/lab/results/m4_coinbase_prereg.md"
DAY_US = 86_400_000_000
CUT = "2026-06-30"                          # the panel's last day; its last return used ends 2026-06-30 01:00 UTC
LAST_ROW = "2026-06-28"
K, K2, N_LIQUID, KEEP = 10, 5, 100, 0.5
MA = 200
TAKER, MAKER = 0.0050, 0.0025
SLIP, SLIP_OTHER = {"BTC": 5e-4, "ETH": 5e-4}, 20e-4
CASH, MIN_ORDER = 100.0, 1.0
WINDOWS = {"judged": ("2023-12-31", LAST_ROW), "before": ("2022-01-31", "2023-12-30")}      # rows: the fill is a day later
HALF = "2025-04-01"                                                                         # the second half's first fill day
LOOK, NEED, GAP = 30, 28, 0.03
DRAWS, SEED, DSR_PASS = 1000, 7, 0.95
API = "https://api.coinbase.com/api/v3/brokerage/market/products?product_type=SPOT&limit=2000"
EXCEPT = t7.NOT_A_COIN | {"BNB", "LDO", "MORPHO", "AUDD", "TGBP", "XSGD", "USDE"}
BINANCE = {"CGLD": "CELO", "COSMOSDYDX": "DYDX", "JUPITER": "JUP"}
FIRST = date(2021, 12, 1)
FROZEN = "36774aa37afa"


# ---------------------------------------------------------------- the data

def fetch(out: Path, bases: set[str], get) -> dict:
    """Coinbase's public USDC pairs and the daily candles of every USD product whose coin the panel knows."""
    usdc = sorted({p["base_currency_id"] for p in get(API)["products"] if p.get("quote_currency_id") == "USDC"})
    prods = {p["base_currency"]: p["status"] for p in get(t7.API) if p.get("quote_currency") == "USD"}
    names, rows, failed = [], [], []
    for c in sorted(prods):
        if c in EXCEPT or BINANCE.get(c, c) not in bases:
            continue
        got = []
        try:
            lo, end = FIRST, date.fromisoformat(CUT)
            while lo <= end:
                hi = min(end, lo + timedelta(days=t7.PAGE - 1))
                q = urllib.parse.urlencode({"granularity": t7.DAY, "start": f"{lo}T00:00:00Z", "end": f"{hi}T00:00:00Z"})
                got += [(int(r[0]) // t7.DAY, float(r[4])) for r in get(f"{t7.API}/{c}-USD/candles?{q}")
                        if float(r[5]) > 0 and float(r[4]) > 0]
                lo = hi + timedelta(days=1)
        except (urllib.error.HTTPError, RuntimeError, ValueError):
            failed.append(c)
            continue
        names.append(c)
        rows.append(np.array(sorted(set(got)), dtype=float).reshape(-1, 2))
    if len(failed) > t7.MAX_FAILED * max(len(names), 1):
        raise RuntimeError(f"{len(failed)} products did not answer: nothing is judged")
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "coinbase.npz", n=np.array([len(r) for r in rows]), rows=np.concatenate(rows))
    info = {"fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"), "usdc": usdc, "names": names,
            "status": {c: prods[c] for c in names}, "failed": failed, "usd_products": len(prods)}
    (out / "coinbase.json").write_text(json.dumps(info), encoding="utf-8")
    return info


def candles(out: Path) -> tuple[dict, dict]:
    """{Coinbase coin: (n, 2) day number and close}, the fetch's info."""
    info = json.loads((out / "coinbase.json").read_text(encoding="utf-8"))
    z = np.load(out / "coinbase.npz")
    return dict(zip(info["names"], np.split(z["rows"], np.cumsum(z["n"])[:-1]))), info


COLS = ["day", "symbol", "P", "R1", "close", "perp_adv28", "eligible"]


def refit(out: Path, cache: Path, jobs: int = 2, log=print) -> None:
    """reg7n on the jobs' panel of today cut at CUT, its few columns the run needs and its stamp, into OUT."""
    from . import m4h
    from . import two_leads_t6b as t6b
    from . import xs_daily as xs
    m4h.frozen_panel(cache, log)                            # raises when the frozen file does not match its hash
    src = cache / "xs_daily_panel.parquet"
    P = pl.read_parquet(src).filter(pl.col("day") <= dc.us(CUT))
    out.mkdir(parents=True, exist_ok=True)
    stamp = {"built": datetime.fromtimestamp(src.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d"), "rows": P.height,
             "symbols": P["symbol"].n_unique(), "sha256": m4h.panel_hash(P)}
    P.select(COLS).write_parquet(out / "panel_now.parquet")
    P, _ = xs.add_net_labels(P)
    xs.REG_PARAMS["n_jobs"] = jobs                          # this process only
    t6b.reg7n_scores(P, log).write_parquet(out / "scores_now.parquet")
    (out / "panel_now.json").write_text(json.dumps(stamp), encoding="utf-8")
    log(json.dumps(stamp))


def matrices(panel: Path, scores: Path) -> dict:
    """(T, N) matrices over every day from 2021-06 to LAST_ROW: P, R, close, score, liq (NaN where missing)."""
    f = (pl.scan_parquet(panel).select(COLS)
         .filter((pl.col("day") >= dc.us("2021-06-01")) & (pl.col("day") <= dc.us(LAST_ROW)))
         .join(pl.scan_parquet(scores), on=["day", "symbol"], how="left").collect())
    return frame(f)


def frame(f: pl.DataFrame) -> dict:
    days = np.arange(f["day"].min(), f["day"].max() + DAY_US, DAY_US)
    syms = f["symbol"].unique().sort().to_list()
    r = ((f["day"].to_numpy() - days[0]) // DAY_US).astype(np.int64)
    si = {s: i for i, s in enumerate(syms)}
    c = np.array([si[s] for s in f["symbol"].to_list()])
    M = {"days": days, "syms": syms, "base": [s.split("~")[0].removesuffix("USDT") for s in syms]}
    el = f["eligible"].fill_null(False).to_numpy()
    for k, col in (("R", "R1"), ("close", "close"), ("score", "reg7n"), ("liq", "perp_adv28")):
        m = np.full((len(days), len(syms)), np.nan)
        x = f[col].cast(pl.Float64).fill_null(np.nan).to_numpy()
        m[r, c] = np.where(el, x, np.nan) if k in ("score", "liq") else x
        M[k] = m
    if np.isfinite(M["score"][days < dc.us("2022-01-01")]).any():
        raise ValueError("a score before the first walk-forward quarter")
    return M


def buyable(M: dict, t: int, cb: dict, coins: set[str]) -> np.ndarray:
    """(N,) bool: Coinbase trades the coin on row t's day, as far as was known at its end. cb by Coinbase's names."""
    d = int(M["days"][t] // DAY_US)
    by = M.setdefault("cb_of", {BINANCE.get(c, c): c for c in cb})
    out = np.zeros(len(M["syms"]), dtype=bool)
    for j in np.flatnonzero(np.isfinite(M["score"][t])):
        c = by.get(M["base"][j])
        if c is None or c not in coins or c in EXCEPT:
            continue
        x = cb[c]
        a, b = np.searchsorted(x[:, 0], [d - LOOK + 1, d + 1])
        if b - a < NEED or x[b - 1, 0] != d:
            continue
        mine = M["close"][t - (d - x[a:b, 0].astype(int)), j]
        gap = np.abs(x[a:b, 1] / mine - 1)
        out[j] = np.isfinite(gap).sum() >= NEED and float(np.nanmedian(gap)) <= GAP
    return out


# ---------------------------------------------------------------- the rule

def switch(M: dict, t: int) -> bool:
    """BTC's close of row t at or above the mean of its last MA closes, t's included."""
    c = M["close"][t - MA + 1:t + 1, M["syms"].index("BTCUSDT")]
    return len(c) == MA and bool(c[-1] >= np.nanmean(c))


def month_ends(days: np.ndarray, a: str, b: str) -> list[int]:
    """The rows in [a, b] whose next day is the 1st of a month."""
    return [i for i, d in enumerate(days) if dc.us(a) <= d <= dc.us(b) and dc.day_str(int(d) + DAY_US).endswith("-01")]


def the_list(M: dict, t: int, can: np.ndarray) -> np.ndarray:
    """M4's universe of row t (the N_LIQUID scored coins with the highest perp volume), then only the buyable ones."""
    idx = np.flatnonzero(np.isfinite(M["score"][t]) & np.isfinite(M["liq"][t]))
    idx = idx[np.argsort(-M["liq"][t, idx], kind="stable")][:N_LIQUID]
    return idx[can[idx]]


def pick(score: np.ndarray, lst: np.ndarray, held: list[int], k: int) -> list[int]:
    """The held coins in the better half of the list, filled up to k with the best of the others."""
    order = lst[np.argsort(-score[lst], kind="stable")]
    best = {int(j): n for n, j in enumerate(order)}
    stay = sorted((j for j in held if best.get(j, len(order)) < max(k, int(KEEP * len(order)))), key=best.get)[:k]
    return stay + [int(j) for j in order if int(j) not in stay][:k - len(stay)]


def decide(M: dict, rows: list[int], cb: dict, coins: set[str]) -> list[dict]:
    """Each decision row with its switch and list (empty under 2 K names: USDC)."""
    out = []
    for t in rows:
        lst = the_list(M, t, buyable(M, t, cb, coins))
        on = switch(M, t)
        out.append({"t": t, "on": on and len(lst) >= 2 * K, "btc": on, "list": lst})
    return out


def rule(M: dict, dec: list[dict], k: int) -> dict[int, dict[int, float]]:
    """{decision row: {column: weight}}; what is held is what the month before wanted."""
    out, held = {}, []
    for d in dec:
        held = pick(M["score"][d["t"]], d["list"], held, k) if d["on"] else []
        out[d["t"]] = {j: 1 / k for j in held}
    return out


def without_m4(dec: list[dict]) -> dict[int, dict[int, float]]:
    return {d["t"]: {int(j): 1 / len(d["list"]) for j in d["list"]} if d["on"] else {} for d in dec}


def simulate(M: dict, want: dict[int, dict[int, float]], a: int, b: int, fee: float = TAKER, slip: bool = True,
             min_order: float = 0.0, late: int = 0) -> dict:
    """100 USDC over rows a to b: the weights of `want` at the fill of their row (`late` rows later), costs on every USDC traded."""
    N = len(M["syms"])
    rate = np.array([fee + (SLIP.get(x, SLIP_OTHER) if slip else 0.0) for x in M["base"]])
    R = np.nan_to_num(M["R"][a:b + 1])
    v, cash, eq0 = np.zeros(N), CASH, CASH
    r, money = np.zeros(b - a + 1), np.zeros(b - a + 1)
    pnl, out = np.zeros(N), {"trades": 0, "turnover": 0.0, "cost": 0.0, "paid": 0.0, "changes": []}
    due = {t + late: w for t, w in want.items()}
    for t in range(a, b + 1):
        if t in due:
            E = cash + v.sum()
            w = np.zeros(N)
            for j, x in due[t].items():
                w[j] = x
            E1 = E
            for _ in range(30):                             # the costs come out of what is spread over the coins
                d = w * E1 - v
                d[np.abs(d) < max(min_order, 1e-9)] = 0.0
                E1 = E - float(np.abs(d) @ rate)
            buys = np.where(d > 0, d, 0.0)
            have = cash - float(d[d < 0].sum()) - float(np.abs(d[d < 0]) @ rate[d < 0])
            need = float(buys @ (1 + rate))
            if need > have + 1e-9:                          # small orders left out on the selling side
                d = np.where(d > 0, d * have / need, d)
            c = np.abs(d) * rate
            cash += -float(d.sum()) - float(c.sum())
            v = v + d
            pnl -= c
            out["trades"] += int((d != 0).sum())
            out["turnover"] += float(np.abs(d).sum()) / E
            out["cost"] += float(c.sum()) / E
            out["paid"] += float(c.sum())
            out["changes"].append((t, np.flatnonzero(d > 0)))
        g = v * R[t - a]
        pnl += g
        v = v + g
        eq = cash + float(v.sum())
        r[t - a], money[t - a], eq0 = eq / eq0 - 1, float(v.sum()) / eq, eq
    return {**out, "r": r, "in": money, "pnl": pnl, "end": eq0}


def hold(M: dict, names: tuple[str, ...], a: int) -> dict[int, dict[int, float]]:
    return {a: {M["syms"].index(f"{x}USDT"): 1 / len(names) for x in names}}


# ---------------------------------------------------------------- numbers

def stats(M: dict, s: dict, a: int) -> dict:
    from .m4h import ann_sharpe, cagr, max_dd
    r = s["r"]
    day = M["days"][a:a + len(r)] + DAY_US                  # the fill day a return begins on
    yr = dc.years_of(day)
    y = len(r) / 365
    return {"end": s["end"], "cagr": cagr(r), "sharpe": ann_sharpe(r), "dd": max_dd(r), "trades": s["trades"],
            "turnover_year": s["turnover"] / y, "cost_year": s["cost"] / y, "paid": s["paid"],
            "in_usdc": float((s["in"] < 0.01).mean()), "years": {str(k): float(np.prod(1 + r[yr == k]) - 1) for k in sorted(set(yr.tolist()))},
            "halves": [float(np.prod(1 + r[m]) - 1) for m in (day < dc.us(HALF), day >= dc.us(HALF))]}


def growth(M: dict, dec: list[dict], b: int) -> list[np.ndarray]:
    """Each decision's coins' growth from its fill to the next one's (the last to row b's end)."""
    ends = [d["t"] for d in dec[1:]] + [b + 1]
    return [np.prod(1 + np.nan_to_num(M["R"][d["t"]:e][:, d["list"]]), axis=0) for d, e in zip(dec, ends)]


def chance(dec: list[dict], G: list[np.ndarray], k: int, end: float) -> dict:
    """DRAWS books of k coins drawn anew each month from the same lists, before costs: the share ending above `end`."""
    rng, e = np.random.default_rng(SEED), np.full(DRAWS, CASH)
    for d, g in zip(dec, G):
        if d["on"]:
            e *= g[np.argsort(rng.random((DRAWS, len(g))), axis=1)[:, :k]].mean(1)
    return {"above": float((e > end).mean()), "median": float(np.median(e)), "p95": float(np.quantile(e, 0.95))}


def rank_corr(x: np.ndarray, y: np.ndarray) -> float:
    from scipy import stats as st
    return float(st.spearmanr(x, y).statistic)


def window(M: dict, dec: list[dict], a: int, b: int, pool: dict | None) -> dict:
    """Every book over rows a to b."""
    from .. import metrics
    m, m2, ew = rule(M, dec, K), rule(M, dec, K2), without_m4(dec)
    sims = {"rule": simulate(M, m, a, b, min_order=MIN_ORDER),
            "hold_btc": simulate(M, hold(M, ("BTC",), a), a, b), "hold_5050": simulate(M, hold(M, ("BTC", "ETH"), a), a, b),
            "no_m4": simulate(M, ew, a, b), "variant_k5": simulate(M, m2, a, b, min_order=MIN_ORDER),
            "rule_maker": simulate(M, m, a, b, fee=MAKER, slip=False, min_order=MIN_ORDER),
            "no_m4_maker": simulate(M, ew, a, b, fee=MAKER, slip=False),
            "rule_late": simulate(M, m, a, b, min_order=MIN_ORDER, late=1),
            "rule_gross": simulate(M, m, a, b, fee=0.0, slip=False), "no_m4_gross": simulate(M, ew, a, b, fee=0.0, slip=False),
            "btc_switch": simulate(M, {d["t"]: hold(M, ("BTC",), 0)[0] if d["btc"] else {} for d in dec}, a, b)}
    out = {"books": {n: stats(M, s, a) for n, s in sims.items()}, "from": dc.day_str(int(M["days"][a]) + DAY_US),
           "to": dc.day_str(int(M["days"][b]) + 2 * DAY_US), "days": b - a + 1}
    x = sims["rule"]["r"]
    out["bands"] = {n: dc.boot_band(x, sims[n]["r"])[:2] for n in ("hold_btc", "hold_5050", "no_m4")}
    if pool:
        out["dsr"] = {n: metrics.dsr(sims[n]["r"], pool) for n in ("rule", "variant_k5")}
    G = growth(M, dec, b)
    ic = [rank_corr(M["score"][d["t"]][d["list"]], g) for d, g in zip(dec, G) if len(g) >= 2 * K]
    out["chance"] = chance(dec, G, K, sims["rule_gross"]["end"])
    out["ic"] = {"mean": float(np.mean(ic)), "t": float(np.mean(ic) / np.std(ic, ddof=1) * len(ic) ** 0.5), "months": len(ic),
                 "above0": int(np.sum(np.array(ic) > 0))} if len(ic) > 2 else None
    n = [len(d["list"]) for d in dec]
    out["list"] = {"min": min(n), "mean": float(np.mean(n)), "max": max(n), "months": len(dec), "months_on": sum(d["on"] for d in dec)}
    p = sims["rule"]["pnl"]
    o = np.argsort(-p)
    out["coins"] = [[M["base"][j], float(p[j])] for j in o if p[j] != 0]
    from ..paper.cb_rules import COINS
    bought = [M["base"][j] for _, js in sims["rule"]["changes"] for j in js]
    out["buys"] = {"n": len(bought), "known": sum(c in COINS for c in bought)}
    out["months"] = [{"fill": dc.day_str(int(M["days"][d["t"]]) + DAY_US), "on": d["on"], "n": len(d["list"]),
                      "held": sorted(M["base"][j] for j in m[d["t"]])} for d in dec]
    return out


def verdict(w: dict) -> list[dict]:
    b, o = w["books"], ("hold_btc", "hold_5050", "no_m4")
    return [{"rule": "ends above all three", "value": f"{b['rule']['end']:.1f} against " + ", ".join(f"{b[n]['end']:.1f}" for n in o),
             "pass": all(b["rule"]["end"] > b[n]["end"] for n in o)},
            {"rule": "Sharpe above all three", "value": f"{b['rule']['sharpe']:.2f} against " + ", ".join(f"{b[n]['sharpe']:.2f}" for n in o),
             "pass": all(b["rule"]["sharpe"] > b[n]["sharpe"] for n in o)},
            {"rule": "makes money in both halves", "value": " and ".join(f"{h * 100:+.1f} %" for h in b["rule"]["halves"]),
             "pass": all(h > 0 for h in b["rule"]["halves"])}]


def study(M: dict, cb: dict, coins: set[str], pool_of=None, only: str | None = None) -> dict:
    """Both windows, the years before first (their Sharpes go with the trials into the pool)."""
    out, pool = {}, None
    for w in ("before", "judged"):
        if only and w != only:
            continue
        a, b = (int(np.searchsorted(M["days"], dc.us(x))) for x in WINDOWS[w])
        out[w] = window(M, decide(M, month_ends(M["days"], *WINDOWS[w]), cb, coins), a, b, pool)
        if w == "before" and pool_of:
            pool = pool_of([{"id": f"hand:{NAME}:k{k}", "family": "hand", "n": 1, "sharpe": round(out[w]["books"][n]["sharpe"], 4),
                             "var": None, "source": PREREG} for k, n in ((K, "rule"), (K2, "variant_k5"))])
    out["rules"] = verdict(out["judged"])
    out["pass"] = all(r["pass"] for r in out["rules"])
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# m4_coinbase: M4's ranking on Coinbase spot, long only and once a month

Pre-registered in `results/m4_coinbase_prereg.md` (committed before the code). Code: `lab.experiments.m4_coinbase`, tests
`tests/test_m4_coinbase.py`. History only, no order, nothing registered by the run. The part below the marker is generated.
"""
LABEL = {"rule": "**M4 rule, 10 coins**", "hold_btc": "1. BTC held", "hold_5050": "2. BTC and ETH held", "no_m4": "3. the same list without M4",
         "variant_k5": "variant, 5 coins", "rule_maker": "M4 rule, maker 0.25 %", "no_m4_maker": "list without M4, maker 0.25 %",
         "rule_late": "M4 rule, a day late", "rule_gross": "M4 rule before costs", "no_m4_gross": "list without M4 before costs",
         "btc_switch": "BTC alone with the switch"}


def peak_mb() -> float:
    import resource                                         # not on Windows
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def _p(x: float) -> str:
    return f"{x * 100:+.1f} %"


def book_table(w: dict, names=tuple(LABEL)) -> str:
    ys = sorted(w["books"]["rule"]["years"])
    rows = [{"book": LABEL[n], "100 USDC became": f"{s['end']:.1f}", "a year": _p(s["cagr"]), "Sharpe": f"{s['sharpe']:.2f}",
             "largest fall": f"{s['dd'] * 100:.1f} %", **{y: _p(s["years"][y]) for y in ys}, "turnover a year": f"{s['turnover_year']:.1f}",
             "costs a year": f"{s['cost_year'] * 100:.1f} %", "trades": s["trades"], "days in USDC": f"{s['in_usdc'] * 100:.0f} %"}
            for n, s in ((n, w["books"][n]) for n in names)]
    return dc.table(rows, list(rows[0]))


def window_text(w: dict) -> list[str]:
    c, b, i, x = w["list"], w["bands"], w["ic"], w["chance"]
    md = [book_table(w), f"\nTurnover counts buys and sells. The list had {c['min']} to {c['max']} coins (mean {c['mean']:.0f}); invested in "
          f"{c['months_on']} of {c['months']} months. 90 % band of the Sharpe difference: "
          + ", ".join(f"{b[n][0]:+.2f} to {b[n][1]:+.2f} against {LABEL[n][3:]}" for n in b) + ".",
          f"\nTen coins drawn at random each month from the same lists, before costs: {x['above'] * 100:.0f} % of {DRAWS:,} books end above the "
          f"rule before costs (their median {x['median']:.1f}, 95th percentile {x['p95']:.1f})."]
    if i:
        md.append(f" Rank correlation of the scores with the next month's return on the list: {i['mean']:+.3f} (t {i['t']:+.2f}, above 0 in "
                  f"{i['above0']} of {i['months']} months).")
    if w.get("dsr"):
        md.append(f" DSR {w['dsr']['rule']:.4f} (5 coins {w['dsr']['variant_k5']:.4f}).")
    cs = w["coins"]
    md.append("\nCoins, USDC made out of 100, after costs: " + ", ".join(f"{n} {v:+.1f}" for n, v in cs[:6]) + " ... "
              + ", ".join(f"{n} {v:+.1f}" for n, v in cs[-6:]) + f" ({len(cs)} held). {w['buys']['known']} of {w['buys']['n']} buys "
              "(top-ups included) in coins the Coinbase round names.")
    return md


def markdown(o: dict) -> str:
    j, i = o["builds"]["frozen"], o["coinbase"]
    ok, dsr = j["pass"], j["judged"]["dsr"]["rule"]
    word = "FAILED" if not ok else "PASSED, confirmed" if dsr >= DSR_PASS else "PASSED, not confirmed"
    md = [f"Run {o['generated']}. Coinbase's public list: {len(i['usdc'])} USDC pairs, {i['listed']} of them usable coins of the panel with a USD "
          f"history; {len(i['failed'])} products did not answer. Pool of {o['pool']['n_trials']:,} trials. Peak memory {o['peak_mb']:.0f} MB, "
          f"{o['seconds']:.0f} s.\n", f"**Verdict: {word}** (10 coins, build of 2026-11-02, taker 0.50 % and slippage, fills from "
          f"{j['judged']['from']}, returns to {j['judged']['to']})\n", dc.table(j["rules"], ["rule", "value", "pass"])]
    for b, t in (("frozen", "the judged build, panel of 2026-11-02"), ("now", f"the second build, panel of {o['panel_now']['built']}")):
        s = o["builds"][b]
        md += [f"\n## {t[0].upper() + t[1:]}: {s['judged']['from']} to {s['judged']['to']}\n", *window_text(s["judged"])]
        if b == "now":
            md.append("\nThe three rules on this build (reported): " + "; ".join(f"{r['rule']} {r['value']}: {'yes' if r['pass'] else 'no'}" for r in s["rules"])
                      + f". Mean daily rank correlation of the two builds' scores: {o['builds_corr']:.3f}; the two books share "
                      f"{o['builds_overlap'] * 100:.0f} % of their coins.")
    for b, t in (("frozen", "panel of 2026-11-02"), ("now", f"panel of {o['panel_now']['built']}")):
        s = o["builds"][b]["before"]
        md += [f"\n## The years before (reported), {t}: {s['from']} to {s['to']}\n", *window_text(s)]
    d = o["builds"]["delisted"]["judged"]
    md += [f"\n## The coins that are gone: every USD product Coinbase still names, delisted ones too (reported), {d['from']} to {d['to']}\n",
           book_table(d, ("rule", "no_m4", "variant_k5")), f"\nThe list had {d['list']['min']} to {d['list']['max']} coins (mean {d['list']['mean']:.0f})."]
    md += ["\n## The months of the judged rule\n", dc.table([{"fill": m["fill"], "list": m["n"], "held": ", ".join(m["held"]) or "USDC"}
                                                                for m in j["judged"]["months"]], ["fill", "list", "held"])]
    md += ["\n## Registry lines, proposed\n", "```", *(json.dumps(t) for t in o["trials"]), "```"]
    return "\n".join(md)


def run(out: Path, cache: Path) -> dict:
    from .. import metrics
    t0 = time.time()
    cb, info = candles(out)
    now = {c for c in info["usdc"] if c in cb}
    trials: list[dict] = []
    state: dict = {}

    def pool_of(rows):
        if not trials:                                      # the judged build's two lines, for both builds' DSR
            trials.extend(rows)
            state["pool"] = metrics.trial_pool(None, extra=rows)
            print("before the judged window:", rows, flush=True)
        return state["pool"]
    builds, M = {}, {}
    M["frozen"] = matrices(cache / "m4l_panel.parquet", cache / "m4h" / f"reg7n_scores_{FROZEN}.parquet")
    builds["frozen"] = study(M["frozen"], cb, now, pool_of)
    builds["delisted"] = study(M["frozen"], cb, set(cb), None, "judged")
    M["now"] = matrices(out / "panel_now.parquet", out / "scores_now.parquet")
    builds["now"] = study(M["now"], cb, now, pool_of)
    a, b = (pl.DataFrame({"day": np.repeat(m["days"], len(m["syms"])), "symbol": m["syms"] * len(m["days"]), n: m["score"].ravel()})
            .filter(pl.col(n).is_finite()) for n, m in (("x", M["frozen"]), ("y", M["now"])))
    corr = a.join(b, on=["day", "symbol"]).group_by("day").agg(c=pl.corr("x", "y", method="spearman"))["c"].mean()
    pairs = [(set(x["held"]), set(y["held"])) for x, y in zip(*(builds[k]["judged"]["months"] for k in ("frozen", "now")))]
    both = [len(x & y) / len(x | y) if x | y else None for x, y in pairs]
    info = {k: info[k] for k in ("fetched", "usdc", "failed", "usd_products")} | {"listed": len(now), "with_delisted": len(cb)}
    return {"study": NAME, "prereg": PREREG, "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "builds": builds,
            "coinbase": info, "panel_now": json.loads((out / "panel_now.json").read_text(encoding="utf-8")), "builds_corr": corr,
            "builds_overlap": float(np.mean([x for x in both if x is not None])), "trials": trials,
            "pool": {k: state["pool"][k] for k in ("n_trials", "var", "sr0_annual")}, "seconds": time.time() - t0,
            "peak_mb": peak_mb()}


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["fetch", "refit", "run"])
    a.add_argument("out", type=Path)
    a.add_argument("--cache", type=Path, default=labdata.ROOT / "lab-cache")
    a = a.parse_args()
    if a.what == "fetch":
        from ..collect import pit
        pit.UA = "python-research"                          # this process only: a plain client name
        s = pl.scan_parquet(a.cache / "xs_daily_panel.parquet").select(pl.col("symbol").unique()).collect()["symbol"]
        i = fetch(a.out, {x.split("~")[0].removesuffix("USDT") for x in s}, pit.paced(0.15))
        print(len(i["usdc"]), "USDC pairs,", len(i["names"]), "histories, failed", i["failed"])
    elif a.what == "refit":
        refit(a.out, a.cache)
        print(f"peak {peak_mb():.0f} MB")
    else:
        o = run(a.out, a.cache)
        (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, separators=(",", ":"), default=float), encoding="utf-8")
        dc.write_results(NAME, markdown(o), HEAD)
        print(markdown(o))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
