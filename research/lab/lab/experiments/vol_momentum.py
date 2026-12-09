"""Vol-managed momentum: the 50 strongest S&P 500 stocks with risk control (results/vol_momentum_prereg.md).

M9's point-in-time S&P 500 panel (lab.experiments.equities_ranking). On each month's last trading day the 50 members
with the highest 12-1 momentum, equal or inverse 63-day vol weights, fully invested or scaled to
min(1, 15 % / the book's own 126-day vol) with the rest in cash at 0 %; filled at the next close, 5 bps a side. The
book with the highest Sharpe in 2000 to 2015 is judged from 2016 on three rules. Writes results/vol_momentum.json and
.md and registers its four trials before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.vol_momentum
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from .direct_index import decisions

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/vol_momentum_prereg.md"
BOOKS = ("ew_raw", "ew_vs", "iv_raw", "iv_vs")
TRIALS = [{"id": f"hand:vol_momentum:{b}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for b in BOOKS]

# the pre-registered numbers
PANEL_FROM = np.datetime64("1998-06-01")
SELECT = (np.datetime64("2000-01-01"), np.datetime64("2015-12-31"))
OOS_FROM = np.datetime64("2016-01-01")
HALVES = ((np.datetime64("2016-01-01"), np.datetime64("2020-12-31")), (np.datetime64("2021-01-01"), None))
TOP, HISTORY, SKIP, VOL_DAYS, BOOK_VOL_DAYS, TARGET_VOL = 50, 252, 21, 63, 126, 0.15
COST, COST_STRESS = 0.0005, 0.0010
BOOT_DRAWS, BOOT_BLOCK, BOOT_CHUNK = 2000, 20, 250
YEAR = 252


def target(P, t: int, book: str) -> tuple[np.ndarray, np.ndarray, float]:
    """Names, weights (summing to the exposure) and the exposure decided at the close of t."""
    if t < HISTORY:
        return np.array([], int), np.array([]), 0.0
    c = P.close[t - HISTORY:t + 1]
    elig = P.member[t] & P.alive[t - HISTORY:t + 1].all(axis=0) & np.isfinite(c).all(axis=0) & (c > 0).all(axis=0)
    ok = np.nonzero(elig)[0]
    if len(ok) == 0:
        return ok, np.array([]), 0.0
    mom = c[HISTORY - SKIP, ok] / c[0, ok] - 1
    idx = ok[np.argsort(-mom, kind="stable")[:TOP]]
    R = P.close[t - BOOK_VOL_DAYS:t + 1, idx]
    R = R[1:] / R[:-1] - 1                                   # 126 daily returns of the chosen names
    if book.startswith("iv"):
        sd = R[-VOL_DAYS:].std(axis=0, ddof=1)
        w = 1 / np.maximum(sd, 1e-6)
        w = w / w.sum()
    else:
        w = np.full(len(idx), 1 / len(idx))
    e = 1.0
    if book.endswith("vs"):
        sigma = float((R @ w).std(ddof=1) * math.sqrt(YEAR))
        e = min(1.0, TARGET_VOL / sigma) if sigma > 0 else 1.0
    return idx, w * e, e


def run(P, book: str, lo, hi=None, cost: float = COST, late: int = 0) -> dict:
    """One book over [lo, hi], decided on each month's last trading day and filled 1 + late days later at the close;
    the first decision is the last one before lo. Value 1 before the first fill's cost."""
    d = P.dates
    end = len(d) - 1 if hi is None else int(np.searchsorted(d, hi, side="right")) - 1
    dec = decisions(d)
    first_dec = dec[np.searchsorted(dec, int(np.searchsorted(d, lo)), side="left") - 1]
    fills = {int(t) + 1 + late: int(t) for t in dec if first_dec <= t and t + 1 + late <= end}
    f0 = min(fills)
    h = np.zeros(P.N)
    cash = 1.0
    vals, days, expo = [], [], []
    turnover, drag = 0.0, 0.0
    for t in range(f0, end + 1):
        if t > f0:
            rel = P.close[t] / P.close[t - 1]
            h = h * np.where(np.isfinite(rel), rel, 1.0)
        if t in fills:
            val = h.sum() + cash
            idx, w, e = target(P, fills[t], book)
            tgt = np.zeros(P.N)
            tgt[idx] = w
            net = val
            for _ in range(3):                                  # the target sized after its own cost
                net = val - cost * np.abs(net * tgt - h).sum()
            tr = net * tgt - h
            c = cost * np.abs(tr).sum()
            h = h + tr
            cash = val - c - h.sum()
            turnover += float(np.abs(tr).sum() / val)
            drag += float(c / val)
            expo.append(e)
        days.append(d[t])
        vals.append(h.sum() + cash)
    v = np.array(vals)
    spy = P.spy[f0:end + 1]
    return {"days": np.array(days), "v": v / v[0], "spy": spy / spy[0], "turnover": turnover, "drag": drag,
            "exposure": float(np.mean(expo)) if expo else 0.0, "expo_min": float(np.min(expo)) if expo else 0.0}


def _one(x: np.ndarray, r: np.ndarray, years: float) -> dict:
    sd = r.std(ddof=1)
    return {"cagr": float(x[-1] / x[0]) ** (1 / years) - 1 if years > 0 else None, "vol": float(sd * math.sqrt(YEAR)),
            "sharpe": float(r.mean() / sd * math.sqrt(YEAR)) if sd > 0 else None,
            "max_dd": float((1 - x / np.maximum.accumulate(x)).max())}


def stats(b: dict, lo=None, hi=None) -> dict:
    """The book and SPY over the days of b in [lo, hi] (the first day in the span is the base)."""
    days = b["days"]
    i = np.ones(len(days), bool)
    if lo is not None:
        i &= days >= lo
    if hi is not None:
        i &= days <= hi
    k = np.nonzero(i)[0]
    a = max(k[0] - 1, 0)
    v, s = b["v"][a:k[-1] + 1], b["spy"][a:k[-1] + 1]
    years = float((days[k[-1]] - days[a]).astype(int)) / 365.25
    r, q = v[1:] / v[:-1] - 1, s[1:] / s[:-1] - 1
    x = r - q
    out = {"book": _one(v, r, years), "spy": _one(s, q, years), "from": str(days[a]), "to": str(days[k[-1]]),
           "te": float(x.std(ddof=1) * math.sqrt(YEAR)),
           "ir": float(x.mean() / x.std(ddof=1) * math.sqrt(YEAR)) if x.std(ddof=1) > 0 else None}
    out["sharpe_gap"] = None if out["book"]["sharpe"] is None else out["book"]["sharpe"] - out["spy"]["sharpe"]
    return out


def bootstrap(b: dict, lo, seed: int = 7) -> dict:
    """Block bootstrap of the daily (book, SPY) pairs from lo: the share of draws where the book's Sharpe beats SPY's,
    and the 5th and 50th percentile of the difference."""
    m = b["days"] >= lo
    k = np.nonzero(m)[0]
    a = max(k[0] - 1, 0)
    v, s = b["v"][a:], b["spy"][a:]
    r, q = v[1:] / v[:-1] - 1, s[1:] / s[:-1] - 1
    n = len(r)
    rng = np.random.default_rng(seed)
    nb = -(-n // BOOT_BLOCK)
    diffs = []
    for lo_ in range(0, BOOT_DRAWS, BOOT_CHUNK):
        k_ = min(BOOT_CHUNK, BOOT_DRAWS - lo_)
        starts = rng.integers(0, n - BOOT_BLOCK + 1, size=(k_, nb))
        idx = (starts[:, :, None] + np.arange(BOOT_BLOCK)).reshape(k_, -1)[:, :n]
        rr, qq = r[idx], q[idx]
        sr = rr.mean(1) / rr.std(1, ddof=1)
        sq = qq.mean(1) / qq.std(1, ddof=1)
        diffs.append((sr - sq) * math.sqrt(YEAR))
    d = np.concatenate(diffs)
    return {"share_above": float((d > 0).mean()), "p5": float(np.percentile(d, 5)), "p50": float(np.median(d))}


def periods(b: dict, unit: str, lo) -> list[dict]:
    key = b["days"].astype(f"datetime64[{unit}]")
    out = []
    for k in np.unique(key[b["days"] >= lo]):
        i = np.nonzero(key == k)[0]
        a = max(i[0] - 1, 0)
        x = b["v"][i[-1]] / b["v"][a] - 1
        y = b["spy"][i[-1]] / b["spy"][a] - 1
        out.append({"period": str(k), "book": float(x), "spy": float(y), "diff": float(x - y)})
    return out


def study(P) -> dict:
    runs = {k: {"select": run(P, k, *SELECT), "oos": run(P, k, OOS_FROM)} for k in BOOKS}
    books = {k: {p: {**stats(runs[k][p]), "exposure": runs[k][p]["exposure"], "expo_min": runs[k][p]["expo_min"],
                     "turnover_a_year": runs[k][p]["turnover"] / (len(runs[k][p]["days"]) / YEAR),
                     "cost_a_year": runs[k][p]["drag"] / (len(runs[k][p]["days"]) / YEAR)}
                 for p in ("select", "oos")} for k in BOOKS}
    pick = max(BOOKS, key=lambda k: books[k]["select"]["book"]["sharpe"] or -1e9)
    b = runs[pick]["oos"]
    o = books[pick]["oos"]
    halves = [stats(b, lo, hi) for lo, hi in HALVES]
    rules = [{"rule": "Sharpe at least SPY's", "value": f"{o['book']['sharpe']:.2f} against {o['spy']['sharpe']:.2f}",
              "pass": o["book"]["sharpe"] >= o["spy"]["sharpe"]},
             {"rule": "maximum drawdown at most SPY's",
              "value": f"{o['book']['max_dd']:.1%} against {o['spy']['max_dd']:.1%}",
              "pass": o["book"]["max_dd"] <= o["spy"]["max_dd"]},
             {"rule": "Sharpe at least SPY's in 2016 to 2020 and from 2021",
              "value": "; ".join(f"{h['book']['sharpe']:.2f} against {h['spy']['sharpe']:.2f}" for h in halves),
              "pass": all(h["book"]["sharpe"] >= h["spy"]["sharpe"] for h in halves)}]
    return {"pass": all(r["pass"] for r in rules), "pick": pick, "rules": rules, "books": books, "halves": halves,
            "stress": stats(run(P, pick, OOS_FROM, cost=COST_STRESS)), "late": stats(run(P, pick, OOS_FROM, late=1)),
            "bootstrap": bootstrap(b, OOS_FROM), "years": periods(b, "Y", OOS_FROM),
            "worst_months": sorted(periods(b, "M", OOS_FROM), key=lambda x: x["diff"])[:5],
            "data": [str(P.dates[0]), str(P.dates[-1])], "names": int(P.N)}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None else f.format(x)


NAMES = {"ew_raw": "equal, fully invested", "ew_vs": "equal, vol scaled", "iv_raw": "inverse vol, fully invested",
         "iv_vs": "inverse vol, vol scaled"}
HEAD = ("| book | CAGR | vol | Sharpe | max DD | SPY CAGR | SPY Sharpe | SPY max DD | IR | TE | exposure | "
        "turnover a year |\n|---|---|---|---|---|---|---|---|---|---|---|---|")


def _row(name: str, s: dict) -> str:
    b, q = s["book"], s["spy"]
    return (f"| {name} | {_p(b['cagr'], '{:+.2%}')} | {_p(b['vol'])[1:]} | {_p(b['sharpe'], '{:.2f}')} | "
            f"{_p(b['max_dd'])[1:]} | {_p(q['cagr'], '{:+.2%}')} | {_p(q['sharpe'], '{:.2f}')} | {_p(q['max_dd'])[1:]} | "
            f"{_p(s['ir'], '{:+.2f}')} | {_p(s['te'])[1:]} | {_p(s.get('exposure'), '{:.0%}')} | "
            f"{_p(s.get('turnover_a_year'), '{:.0%}')} |")


def markdown(j: dict) -> str:
    p = j["pick"]
    out = ["# Vol-managed momentum: the 50 strongest S&P 500 stocks with risk control (result)", "",
           "Pre-registered in `results/vol_momentum_prereg.md`. Code: `python -m lab.experiments.vol_momentum`. M9's "
           f"point-in-time S&P 500 panel ({j['data'][0]} to {j['data'][1]}, {j['names']} names). Monthly, the 50 "
           "members with the highest 12-1 momentum, filled at the next close, 5 bps a side; vol scaled: "
           "min(1, 15 % / the book's 126-day vol), the rest in cash at 0 %.", "",
           f"Pick (highest Sharpe 2000 to 2015): **{p}** ({NAMES[p]}). Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.",
           "", "## The rules (out of sample from 2016, the pick)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    for key, title in (("select", "Selection window 2000 to 2015 (picks the book)"), ("oos", "Out of sample from 2016")):
        out += ["", f"## {title}", "", HEAD]
        out += [_row(f"{k} {NAMES[k]}{' (pick)' if k == p else ''}", j["books"][k][key]) for k in BOOKS]
    bs = j["bootstrap"]
    out += ["", "## The pick, reruns", "", HEAD]
    out += [_row(n, s) for n, s in (("2016 to 2020", j["halves"][0]), ("from 2021", j["halves"][1]),
                                    ("from 2016, 10 bps a side", j["stress"]), ("from 2016, a day late", j["late"]))]
    out += ["", f"Bootstrap from 2016 (20-day blocks, {BOOT_DRAWS} draws): the pick's Sharpe above SPY's in "
            f"{bs['share_above']:.0%} of draws, the difference's median {bs['p50']:+.2f} and 5th percentile "
            f"{bs['p5']:+.2f}. Lowest exposure at a rebalance from 2016: {j['books'][p]['oos']['expo_min']:.0%}.", "",
            "## Out of sample years (the pick)", "", "| year | book | SPY | difference |", "|---|---|---|---|"]
    out += [f"| {y['period']} | {y['book']:+.1%} | {y['spy']:+.1%} | {y['diff']:+.1%} |" for y in j["years"]]
    out += ["", "Worst months against SPY: " + "; ".join(f"{m['period']} {m['diff']:+.1%}" for m in j["worst_months"])
            + ".", "", "For a German retail investor single US shares are buyable, but without the partial exemption "
            "funds get, and every monthly sale realises gains.", "",
            "Four trials (`hand:vol_momentum:*`) registered before the numbers.", ""]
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
    (RESULTS / "vol_momentum.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "vol_momentum.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
