"""Direct index: the S&P 500 from a few dozen fractional shares (results/direct_index_prereg.md).

Reads M9's point-in-time S&P 500 panel (lab.experiments.equities_ranking: adjusted closes, dollar volume, membership,
SPY from the same file), builds the six books ({dv, te} x {20, 50, 100}: the top N members by 63-day dollar volume,
weighted by that dollar volume or by long-only tracking weights against SPY over 252 days), monthly, filled at the next
close, picks the one with the lowest tracking error in 2008 to 2015, judges it from 2016 on the four pre-registered
rules (the fourth at a 100 USD start with Alpaca's 1 USD minimum), and writes results/direct_index.json and .md.
Registers its six trials before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.direct_index
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/direct_index_prereg.md"
WEIGHTS = ("dv", "te")
NS = (20, 50, 100)
TRIALS = [{"id": f"hand:direct_index:{w}:{n}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for w in WEIGHTS for n in NS]

# the pre-registered numbers
PANEL_FROM = np.datetime64("2006-06-01")           # 252 days of history before the first decision of 2007-12
BEFORE = (np.datetime64("2008-01-01"), np.datetime64("2015-12-31"))
VALID_FROM = np.datetime64("2016-01-01")
DV_DAYS, DV_MIN, HISTORY = 63, 50, 252
TE_PENALTY = 1000.0
COST, COST_STRESS = 0.0005, 0.0010
MAX_TE, MIN_GAP, MAX_DD_WORSE, MAX_SKIPPED = 0.03, -0.01, 0.03, 0.10
SMALL_USD = (100.0, 500.0)
MIN_ORDER_USD = 1.0
YEAR = 252


def decisions(dates: np.ndarray) -> np.ndarray:
    """Indices of each month's last trading day that has a next day to fill on."""
    m = dates.astype("datetime64[M]")
    return np.nonzero(m[:-1] != m[1:])[0]


def candidates(P, t: int, n: int) -> tuple[np.ndarray, np.ndarray | None]:
    """The n eligible members with the highest average dollar volume over the last 63 days, at the close of t, and
    every name's average (NaN where fewer than 50 of the 63 days have a volume)."""
    if t < HISTORY:
        return np.array([], int), None
    elig = P.member[t] & P.alive[t - HISTORY:t + 1].all(axis=0)
    dv = P.dv[t - DV_DAYS + 1:t + 1]
    cnt = np.isfinite(dv).sum(axis=0)
    avg = np.where(cnt >= DV_MIN, np.nansum(dv, axis=0) / np.maximum(cnt, 1), np.nan)
    ok = np.nonzero(elig & np.isfinite(avg) & (avg > 0))[0]
    return ok[np.argsort(-avg[ok], kind="stable")[:n]], avg


def te_weights(R: np.ndarray, s: np.ndarray) -> np.ndarray:
    """Nonnegative weights summing to 1 that track s with the columns of R (least squares, the sum held by a row of
    weight TE_PENALTY), scaled to sum 1."""
    from scipy.optimize import nnls
    A = np.vstack([R, np.full((1, R.shape[1]), TE_PENALTY)])
    b = np.r_[s, TE_PENALTY]
    w, _ = nnls(A, b, maxiter=50 * R.shape[1])
    tot = w.sum()
    return w / tot if tot > 0 else np.full(len(w), 1 / len(w))


def target(P, t: int, rule: str, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Names and weights decided at the close of t."""
    idx, avg = candidates(P, t, n)
    if len(idx) == 0:
        return idx, np.array([])
    if rule == "dv":
        w = avg[idx] / avg[idx].sum()
    else:
        c = P.close[t - HISTORY:t + 1, idx]
        R = c[1:] / c[:-1] - 1
        sp = P.spy[t - HISTORY:t + 1]
        w = te_weights(R, sp[1:] / sp[:-1] - 1)
    return idx, w


def run(P, rule: str, n: int, lo: np.datetime64, hi: np.datetime64 | None = None, cost: float = COST,
        late: int = 0, start_usd: float | None = None) -> dict:
    """One book over [lo, hi]: decided on each month's last trading day, filled `1 + late` days later at the close.
    The first decision is the last one before lo, filled on or after lo; the value is 1 at the first fill's close
    (after its cost). start_usd: trades under 1 USD are not made (the name keeps its drifted value)."""
    d = P.dates
    end = len(d) - 1 if hi is None else int(np.searchsorted(d, hi, side="right")) - 1
    dec = decisions(d)
    first_dec = dec[np.searchsorted(dec, int(np.searchsorted(d, lo)), side="left") - 1]
    fills = {int(t) + 1 + late: int(t) for t in dec if first_dec <= t and t + 1 + late <= end}
    f0 = min(fills)
    h = np.zeros(P.N)
    cash = 1.0
    vals, days = [], []
    reb, legs, skipped, turnover, drag, held = 0, 0, 0, 0.0, 0.0, []
    for t in range(f0, end + 1):
        if t > f0:
            rel = P.close[t] / P.close[t - 1]
            h = h * np.where(np.isfinite(rel), rel, 1.0)
        if t in fills:
            val = h.sum() + cash
            idx, w = target(P, fills[t], rule, n)
            tgt = np.zeros(P.N)
            tgt[idx] = w
            # the target is sized after the trade's own cost: val - c with c = cost x |val' w - h| (fixed point)
            net = val
            for _ in range(3):
                net = val - cost * np.abs(net * tgt - h).sum()
            tr = net * tgt - h
            if start_usd is not None:                # an order under a cent cannot be sent: not a leg
                live = np.abs(tr) * start_usd >= 0.005
                small = live & (np.abs(tr) * start_usd < MIN_ORDER_USD)
                legs += int(live.sum())
                skipped += int(small.sum())
                tr = np.where(live & ~small, tr, 0.0)
            c = cost * np.abs(tr).sum()
            h = h + tr
            cash = val - c - h.sum()                 # skipped legs leave their money (or a shortfall) in cash
            reb += 1
            turnover += float(np.abs(tr).sum() / val)
            drag += float(c / val)
            held.append(int((h > 1e-12).sum()))
        days.append(d[t])
        vals.append(h.sum() + cash)
    v = np.array(vals)
    spy = P.spy[f0:end + 1]
    return {"days": np.array(days), "v": v / v[0], "spy": spy / spy[0], "rebalances": reb, "turnover": turnover,
            "drag": drag, "legs": legs, "skipped": skipped, "held": float(np.mean(held)) if held else 0.0}


def stats(b: dict) -> dict:
    v, s, days = b["v"], b["spy"], b["days"]
    years = float((days[-1] - days[0]).astype(int)) / 365.25
    r, q = v[1:] / v[:-1] - 1, s[1:] / s[:-1] - 1

    def one(x, rr):
        sd = rr.std(ddof=1)
        return {"cagr": float(x[-1] ** (1 / years) - 1), "vol": float(sd * math.sqrt(YEAR)),
                "sharpe": float(rr.mean() / sd * math.sqrt(YEAR)) if sd > 0 else None,
                "max_dd": float((1 - x / np.maximum.accumulate(x)).max())}
    out = {"book": one(v, r), "spy": one(s, q), "from": str(days[0]), "to": str(days[-1]),
           "te": float((r - q).std(ddof=1) * math.sqrt(YEAR)), "corr": float(np.corrcoef(r, q)[0, 1]),
           "turnover_a_year": b["turnover"] / years, "cost_a_year": b["drag"] / years, "held": b["held"],
           "legs": b["legs"], "skipped": b["skipped"]}
    out["gap"] = out["book"]["cagr"] - out["spy"]["cagr"]
    out["dd_worse"] = out["book"]["max_dd"] - out["spy"]["max_dd"]
    return out


def periods(b: dict, unit: str) -> list[dict]:
    """Book minus SPY per calendar year ('Y') or month ('M')."""
    key = b["days"].astype(f"datetime64[{unit}]")
    out = []
    for k in np.unique(key):
        i = np.nonzero(key == k)[0]
        a = i[0] - 1 if i[0] > 0 else 0
        x = b["v"][i[-1]] / b["v"][a] - 1
        y = b["spy"][i[-1]] / b["spy"][a] - 1
        out.append({"period": str(k), "book": float(x), "spy": float(y), "diff": float(x - y)})
    return out


def study(P) -> dict:
    trials = {}
    for w in WEIGHTS:
        for n in NS:
            k = f"{w}:{n}"
            trials[k] = {"before": stats(run(P, w, n, *BEFORE)), "validation": stats(run(P, w, n, VALID_FROM))}
    pick = min(trials, key=lambda k: (trials[k]["before"]["te"], int(k.split(":")[1])))
    w, n = pick.split(":")
    n = int(n)
    vb = run(P, w, n, VALID_FROM)
    v = trials[pick]["validation"]
    small = {str(int(u)): stats(run(P, w, n, VALID_FROM, start_usd=u)) for u in SMALL_USD}
    s100 = small["100"]
    skipped = s100["skipped"] / s100["legs"] if s100["legs"] else 0.0
    rules = [{"rule": f"tracking error against SPY at most {MAX_TE:.1%}", "value": v["te"], "fmt": "{:.2%}",
              "pass": v["te"] <= MAX_TE},
             {"rule": f"CAGR minus SPY's at least {MIN_GAP * 100:+.1f} point a year", "value": v["gap"],
              "fmt": "{:+.2%}", "pass": v["gap"] >= MIN_GAP},
             {"rule": f"maximum drawdown at most {MAX_DD_WORSE * 100:.0f} points deeper than SPY's",
              "value": v["dd_worse"], "fmt": "{:+.1%}", "pass": v["dd_worse"] <= MAX_DD_WORSE},
             {"rule": f"at 100 USD, at most {MAX_SKIPPED:.0%} of the legs skipped for the 1 USD minimum",
              "value": skipped, "fmt": "{:.1%}", "pass": skipped <= MAX_SKIPPED}]
    return {"pass": all(r["pass"] for r in rules), "pick": pick, "rules": rules, "trials": trials,
            "stress": stats(run(P, w, n, VALID_FROM, cost=COST_STRESS)),
            "late": stats(run(P, w, n, VALID_FROM, late=1)), "small": small,
            "years": periods(vb, "Y"), "worst_months": sorted(periods(vb, "M"), key=lambda x: x["diff"])[:5],
            "data_to": str(P.dates[-1])}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(j: dict) -> str:
    w, n = j["pick"].split(":")
    out = ["# Direct index: the S&P 500 from a few dozen fractional shares (result)", "",
           "Pre-registered in `results/direct_index_prereg.md`. Code: `python -m lab.experiments.direct_index`. "
           f"M9's point-in-time S&P 500 panel to {j['data_to']}; SPY is the same file's adjusted close (one calendar "
           "with the members). Monthly decisions, filled at the next close, 5 bps a side.", "",
           f"Pick (lowest tracking error 2008 to 2015): **{w} weights, top {n}**. "
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (validation, the pick, 5 bps)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {_p(r['value'], r['fmt'])} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    for per in ("validation", "before"):
        any_ = next(iter(j["trials"].values()))[per]
        out += ["", f"## {per.capitalize()} {any_['from']} to {any_['to']}"
                + (" (picks the book)" if per == "before" else ""), "",
                "| trial | CAGR | SPY CAGR | gap | vol | Sharpe | max DD | SPY max DD | tracking error | correlation | "
                "turnover a year | cost a year | names held |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for k, t in j["trials"].items():
            s = t[per]
            out.append(f"| {k}{' (pick)' if k == j['pick'] else ''} | {_p(s['book']['cagr'])} | "
                       f"{_p(s['spy']['cagr'])} | {_p(s['gap'], '{:+.2%}')} | {_p(s['book']['vol'], '{:.1%}')} | "
                       f"{_p(s['book']['sharpe'], '{:.2f}')} | {_p(s['book']['max_dd'], '{:.1%}')} | "
                       f"{_p(s['spy']['max_dd'], '{:.1%}')} | {_p(s['te'], '{:.2%}')} | {s['corr']:.4f} | "
                       f"{s['turnover_a_year']:.2f} | {_p(s['cost_a_year'], '{:.3%}')} | {s['held']:.0f} |")
    out += ["", "## The pick, reruns (validation)", "",
            "| run | CAGR | gap | tracking error | max DD | names held | legs skipped |", "|---|---|---|---|---|---|---|"]
    rows = [("10 bps a side", j["stress"]), ("filled a day later", j["late"])]
    rows += [(f"{u} USD start, 1 USD minimum", s) for u, s in j["small"].items()]
    for name, s in rows:
        sk = f"{s['skipped']} of {s['legs']}" if s["legs"] else "-"
        out.append(f"| {name} | {_p(s['book']['cagr'])} | {_p(s['gap'], '{:+.2%}')} | {_p(s['te'], '{:.2%}')} | "
                   f"{_p(s['book']['max_dd'], '{:.1%}')} | {s['held']:.0f} | {sk} |")
    out += ["", "## Validation years (the pick against SPY)", "", "| year | book | SPY | difference |",
            "|---|---|---|---|"]
    out += [f"| {y['period']} | {_p(y['book'])} | {_p(y['spy'])} | {_p(y['diff'], '{:+.2%}')} |" for y in j["years"]]
    out += ["", "Five worst months of the difference: "
            + ", ".join(f"{m['period']} {_p(m['diff'], '{:+.2%}')}" for m in j["worst_months"]) + ".", "",
            "Six trials (`hand:direct_index:*`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    P = er.build_panel(pl.read_parquet(files["prices.parquet"]), pl.read_parquet(files["membership_intervals.parquet"]),
                       start=PANEL_FROM)
    j = study(P)
    (RESULTS / "direct_index.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "direct_index.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
