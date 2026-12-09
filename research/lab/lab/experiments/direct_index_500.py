"""Direct index at 500 USD: te 100 with a trade threshold (results/direct_index_500_prereg.md).

The book of `direct_index` (te 100: long-only tracking weights against SPY on the top 100 members by 63-day dollar
volume, decided on each month's last trading day, filled at the next close, 5 bps a side) started with 500 USD in
cash; a leg is traded only when it is at least k % of the book's value away from its target, a name leaving the
target is sold in full, the rest stays as cash at 0 %. k = 0.5 and 1.0 %, the one with the lower tracking error in
2008 to 2015 judged from 2016 on four rules (tracking error, CAGR gap, drawdown, average cash share). Writes
results/direct_index_500.json and .md and registers its two trials before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.direct_index_500
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from . import direct_index as di

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/direct_index_500_prereg.md"
KS = (0.005, 0.010)
TRIALS = [{"id": f"hand:direct_index_500:k{int(round(k * 10000)):03d}", "family": "hand", "n": 1, "sharpe": None,
           "source": PREREG} for k in KS]

# the pre-registered numbers
RULE, N = "te", 100
START_USD, RERUN_USD = 500.0, 1000.0
MAX_TE, MIN_GAP, MAX_DD_WORSE, MAX_CASH = 0.03, -0.01, 0.03, 0.02


def run(P, k: float, lo: np.datetime64, hi: np.datetime64 | None = None, cost: float = di.COST, late: int = 0,
        start_usd: float = START_USD) -> dict:
    """The te 100 book with threshold k over [lo, hi], values in units of the start (1.0 = start_usd)."""
    d = P.dates
    end = len(d) - 1 if hi is None else int(np.searchsorted(d, hi, side="right")) - 1
    dec = di.decisions(d)
    first_dec = dec[np.searchsorted(dec, int(np.searchsorted(d, lo)), side="left") - 1]
    fills = {int(t) + 1 + late: int(t) for t in dec if first_dec <= t and t + 1 + late <= end}
    f0 = min(fills)
    h = np.zeros(P.N)
    cash = 1.0
    vals, days, cash_share, orders, held = [], [], [], [], []
    turnover, drag, tiny, exits_tiny = 0.0, 0.0, 0, 0
    for t in range(f0, end + 1):
        if t > f0:
            rel = P.close[t] / P.close[t - 1]
            h = h * np.where(np.isfinite(rel), rel, 1.0)
        if t in fills:
            val = h.sum() + cash
            idx, w = di.target(P, fills[t], RULE, N)
            tgt = np.zeros(P.N)
            tgt[idx] = val * w
            diff = tgt - h
            exit_ = (tgt == 0) & (h > 1e-15)
            trade = exit_ | ((tgt > 0) & (np.abs(diff) >= k * val))
            tr = np.where(trade, diff, 0.0)
            sells, buys = np.minimum(tr, 0.0), np.maximum(tr, 0.0)
            S, B = sells.sum(), buys.sum()
            left = val - h.sum() - S * (1 - cost)                         # cash after the sells and their cost
            if B * (1 + cost) > left:                                     # never borrow: scale the buys to the cash
                f = max(left, 0.0) / (B * (1 + cost)) if B > 0 else 0.0
                buys = buys * f
                tr = sells + buys
            c = cost * np.abs(tr).sum()
            h = h + tr
            h[exit_] = 0.0
            cash = val - c - h.sum()
            n_ord = int((np.abs(tr) > 1e-15).sum())
            usd = np.abs(tr) * start_usd
            tiny += int(((usd > 0) & (usd < di.MIN_ORDER_USD) & ~exit_).sum())
            exits_tiny += int((exit_ & (usd < di.MIN_ORDER_USD)).sum())
            orders.append(n_ord)
            turnover += float(np.abs(tr).sum() / val)
            drag += float(c / val)
            held.append(int((h > 1e-15).sum()))
        v = h.sum() + cash
        days.append(d[t])
        vals.append(v)
        cash_share.append(cash / v)
    v = np.array(vals)
    spy = P.spy[f0:end + 1]
    cs = np.array(cash_share)
    return {"days": np.array(days), "v": v / v[0], "spy": spy / spy[0], "rebalances": len(orders),
            "turnover": turnover, "drag": drag, "legs": 0, "skipped": 0, "held": float(np.mean(held)),
            "orders_mean": float(np.mean(orders)), "orders_max": int(max(orders)), "orders_first": int(orders[0]),
            "cash_mean": float(cs.mean()), "cash_max": float(cs.max()), "tiny_orders": tiny,
            "tiny_exits": exits_tiny}


def stats(b: dict) -> dict:
    s = di.stats(b)
    s.update({k: b[k] for k in ("orders_mean", "orders_max", "orders_first", "cash_mean", "cash_max", "tiny_orders",
                                "tiny_exits", "rebalances")})
    return s


def study(P) -> dict:
    trials = {}
    for k in KS:
        trials[f"{k:.1%}"] = {"k": k, "before": stats(run(P, k, *di.BEFORE)), "validation": stats(run(P, k, di.VALID_FROM))}
    pick = min(trials, key=lambda x: (trials[x]["before"]["te"], trials[x]["k"]))
    k = trials[pick]["k"]
    v = trials[pick]["validation"]
    vb = run(P, k, di.VALID_FROM)
    rules = [{"rule": f"tracking error against SPY at most {MAX_TE:.1%}", "value": v["te"], "fmt": "{:.2%}",
              "pass": v["te"] <= MAX_TE},
             {"rule": f"CAGR minus SPY's at least {MIN_GAP * 100:+.1f} point a year", "value": v["gap"],
              "fmt": "{:+.2%}", "pass": v["gap"] >= MIN_GAP},
             {"rule": f"maximum drawdown at most {MAX_DD_WORSE * 100:.0f} points deeper than SPY's",
              "value": v["dd_worse"], "fmt": "{:+.1%}", "pass": v["dd_worse"] <= MAX_DD_WORSE},
             {"rule": f"average cash share at most {MAX_CASH:.0%}", "value": v["cash_mean"], "fmt": "{:.2%}",
              "pass": v["cash_mean"] <= MAX_CASH}]
    return {"pass": all(r["pass"] for r in rules), "pick": pick, "rules": rules, "trials": trials,
            "stress": stats(run(P, k, di.VALID_FROM, cost=di.COST_STRESS)),
            "late": stats(run(P, k, di.VALID_FROM, late=1)),
            "usd_1000": stats(run(P, k, di.VALID_FROM, start_usd=RERUN_USD)),
            "years": di.periods(vb, "Y"), "worst_months": sorted(di.periods(vb, "M"), key=lambda x: x["diff"])[:5],
            "data_to": str(P.dates[-1])}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(j: dict) -> str:
    out = ["# Direct index at 500 USD: te 100 with a trade threshold (result)", "",
           "Pre-registered in `results/direct_index_500_prereg.md`. Code: `python -m lab.experiments.direct_index_500`. "
           f"M9's point-in-time S&P 500 panel to {j['data_to']}, SPY from the same file. te 100 as in `direct_index`, "
           "500 USD start, a leg traded only when it is k % of the book's value away from target, exits in full, "
           "5 bps a side, cash at 0 %.", "",
           f"Pick (lower tracking error 2008 to 2015): **k {j['pick']}**. Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.",
           "", "## The rules (validation, the pick, 500 USD, 5 bps)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {_p(r['value'], r['fmt'])} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    head = ("| run | CAGR | SPY CAGR | gap | Sharpe | max DD | SPY max DD | tracking error | turnover a year | "
            "cost a year | names held | orders a month (mean, max, first) | cash share (mean, max) | "
            "buys or trims under 1 USD | exits under 1 USD |")
    sep = "|" + "---|" * 15

    def row(name, s):
        return (f"| {name} | {_p(s['book']['cagr'])} | {_p(s['spy']['cagr'])} | {_p(s['gap'], '{:+.2%}')} | "
                f"{_p(s['book']['sharpe'], '{:.2f}')} | {_p(s['book']['max_dd'], '{:.1%}')} | "
                f"{_p(s['spy']['max_dd'], '{:.1%}')} | {_p(s['te'], '{:.2%}')} | {s['turnover_a_year']:.2f} | "
                f"{_p(s['cost_a_year'], '{:.3%}')} | {s['held']:.0f} | {s['orders_mean']:.1f}, {s['orders_max']}, "
                f"{s['orders_first']} | {_p(s['cash_mean'], '{:.2%}')}, {_p(s['cash_max'], '{:.2%}')} | "
                f"{s['tiny_orders']} | {s['tiny_exits']} |")
    for per in ("validation", "before"):
        any_ = next(iter(j["trials"].values()))[per]
        out += ["", f"## {per.capitalize()} {any_['from']} to {any_['to']}"
                + (" (picks the threshold)" if per == "before" else ""), "", head, sep]
        out += [row(f"k {name}" + (" (pick)" if name == j["pick"] else ""), t[per]) for name, t in j["trials"].items()]
    out += ["", "## The pick, reruns (validation)", "", head, sep,
            row("10 bps a side", j["stress"]), row("filled a day later", j["late"]), row("1,000 USD start", j["usd_1000"])]
    out += ["", "## Validation years (the pick against SPY)", "", "| year | book | SPY | difference |",
            "|---|---|---|---|"]
    out += [f"| {y['period']} | {_p(y['book'])} | {_p(y['spy'])} | {_p(y['diff'], '{:+.2%}')} |" for y in j["years"]]
    out += ["", "Five worst months of the difference: "
            + ", ".join(f"{m['period']} {_p(m['diff'], '{:+.2%}')}" for m in j["worst_months"]) + ".", "",
            "Closing a position worth under 1 USD: Alpaca's fractional trading page names 1 USD only for buying "
            "(\"starting at $1\") and its close position call takes a quantity to 9 decimals without a dollar minimum; "
            "neither page states the rule for a sale under 1 USD. Such exits are counted above and assumed to fill.",
            "", "Two trials (`hand:direct_index_500:*`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    P = er.build_panel(pl.read_parquet(files["prices.parquet"]), pl.read_parquet(files["membership_intervals.parquet"]),
                       start=di.PANEL_FROM)
    j = study(P)
    (RESULTS / "direct_index_500.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "direct_index_500.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
