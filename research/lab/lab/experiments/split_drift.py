"""Split drift: S&P 500 stocks in the year after a stock split (results/split_drift_prereg.md).

M9's point-in-time S&P 500 set with its split column. Decided on the session before each month's last one, filled at
the month's last close, held to the next: D holds each member whose split took effect in the last 252 sessions at 10 %
of the book (1/n above ten names) and the rest in A, every member at equal weight, 5 bps a side in both. One trial,
judged from 2003 on three rules. Writes results/split_drift.json and .md and registers its trial before the numbers.
Reads no key, trades nothing.

  python -m lab.experiments.split_drift
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .dividend_month import TAX, _mt, mean_t, month_ends, perf, taxed_yearly

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/split_drift_prereg.md"
TRIALS = [{"id": "hand:split_drift:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the pre-registered numbers
PANEL_FROM = np.datetime64("1996-06-01")
EARLY_FROM = np.datetime64("1998-01")
JUDGED_FROM = np.datetime64("2003-01")
RECENT_FROM = np.datetime64("2013-01")
SECOND_HALF = np.datetime64("2015-01")
HISTORY, AFTER, MIN_RATIO, MAX_WEIGHT, TWINS = 252, 252, 1.5, 0.10, 10
COST, COST_STRESS = 0.0005, 0.0010
MIN_T = 2.0


# ---------------------------------------------------------------------------
# the signal
# ---------------------------------------------------------------------------

def is_split(ratio: np.ndarray) -> np.ndarray:
    """At least 3 for 2 and a multiple of one half; a spin-off entered as a split has an odd ratio."""
    r = np.asarray(ratio, float)
    return (r >= MIN_RATIO - 1e-3) & (np.abs(2 * r - np.round(2 * r)) < 2e-3)


def split_days(frame, dates: np.ndarray, names: list[str]) -> np.ndarray:
    """(T, N) bool, a split takes effect, from a polars frame (date, ticker, stock_splits)."""
    import polars as pl
    col = {s: j for j, s in enumerate(names)}
    out = np.zeros((len(dates), len(names)), bool)
    d = frame.filter((pl.col("stock_splits") > 1) & pl.col("ticker").is_in(names))
    ok = is_split(d["stock_splits"].to_numpy())
    i = np.searchsorted(dates, d["date"].to_numpy().astype("datetime64[D]"))
    j = np.array([col[s] for s in d["ticker"].to_list()], int)
    ok &= i < len(dates)
    out[i[ok], j[ok]] = True
    return out


def groups(P, sp: np.ndarray, t: int) -> tuple[np.ndarray, np.ndarray]:
    """(members with a full history, those with a split in the last 252 sessions), decided at the close of t - 1."""
    d = t - 1
    if d < HISTORY:
        return np.zeros(P.N, bool), np.zeros(P.N, bool)
    ok = P.member[d] & P.alive[d - HISTORY:d + 1].all(axis=0)
    return ok, ok & sp[d - AFTER + 1:d + 1].any(axis=0)


def weights(ok: np.ndarray, hot: np.ndarray) -> np.ndarray:
    """Each split name at 10 % (1/n above ten), the rest over every member at equal weight."""
    n = int(hot.sum())
    each = min(MAX_WEIGHT, 1 / n) if n else 0.0
    return hot * each + ok * ((1 - n * each) / max(int(ok.sum()), 1))


def twins(P, ok: np.ndarray, hot: np.ndarray, t: int) -> list[np.ndarray]:
    """For each split name the ten other members nearest to it in 12-month return at the close of t - 1."""
    d = t - 1
    r = P.close[d] / P.close[d - HISTORY] - 1
    pool = np.nonzero(ok & ~hot)[0]
    return [pool[np.argsort(np.abs(r[pool] - r[j]), kind="stable")[:TWINS]] for j in np.nonzero(hot)[0]]


# ---------------------------------------------------------------------------
# books
# ---------------------------------------------------------------------------

def run(P, W: list[np.ndarray], fills: np.ndarray, cost: float) -> dict:
    """The book with weights W[i] from the close of fills[i] to the close of fills[i + 1]: daily returns of the sessions
    after the first fill (a fill's cost falls on the first session after it), net return and turnover per month."""
    r, net, turn = [], [], []
    old = np.zeros(P.N)
    for i, w in enumerate(W):
        a, b = fills[i], fills[i + 1]
        idx = np.nonzero(w)[0]
        rel = P.close[a:b + 1, idx] / P.close[a, idx]
        path = rel @ w[idx] + (1 - w.sum())
        tr = float(np.abs(w - old).sum())
        v = path * (1 - cost * tr)
        v[0] = 1.0
        r.append(v[1:] / v[:-1] - 1)
        net.append(v[-1] - 1)
        turn.append(tr)
        old = np.zeros(P.N)
        old[idx] = w[idx] * rel[-1] / path[-1]
    return {"r": np.concatenate(r), "m": np.array(net), "turn": np.array(turn)}


def study(P, sp: np.ndarray) -> dict:
    ends = month_ends(P.dates)
    ends = ends[ends - 1 >= HISTORY]
    ok, hot = zip(*(groups(P, sp, t) for t in ends[:-1]))
    hold = P.dates[ends[:-1]].astype("datetime64[M]") + np.timedelta64(1, "M")
    WA = [weights(o, np.zeros(P.N, bool)) for o in ok]
    WD = [weights(o, h) for o, h in zip(ok, hot)]
    D, A = run(P, WD, ends, COST), run(P, WA, ends, COST)
    D0, A0 = run(P, WD, ends, 0.0), run(P, WA, ends, 0.0)
    D2, A2 = run(P, WD, ends, COST_STRESS), run(P, WA, ends, COST_STRESS)
    DL = run(P, WD, np.minimum(ends + 1, P.T - 1), COST)
    spy = P.spy[ends[0] + 1:ends[-1] + 1] / P.spy[ends[0]:ends[-1]] - 1
    day_m = P.dates[ends[0] + 1:ends[-1] + 1].astype("datetime64[M]")
    twin = np.full(len(hold), np.nan)                         # the split names less their twins, before costs
    part = np.zeros((len(hold), P.N))                         # what each split name added to D over A
    moves = []
    for i, h in enumerate(hot):
        x = P.close[ends[i + 1]] / P.close[ends[i]] - 1
        idx = np.nonzero(h)[0]
        if len(idx):
            twin[i] = x[idx].mean() - np.mean([x[k].mean() for k in twins(P, ok[i], h, ends[i])])
            part[i, idx] = min(MAX_WEIGHT, 1 / len(idx)) * (x[idx] - A0["m"][i])
            k = idx[np.argmax(np.abs(x[idx]))]
            moves.append((abs(float(x[k])), P.names[k], str(hold[i]), float(x[k])))
    in_j = hold >= JUDGED_FROM
    best = int(np.argmax(part[in_j].sum(axis=0)))
    without = [h & (np.arange(P.N) != best) for h in hot]
    DX = run(P, [weights(o, h) for o, h in zip(ok, without)], ends, COST)

    def span(lo, hi=None) -> dict:
        m = (hold >= lo) & (True if hi is None else hold < hi)
        d = (day_m >= lo) & (True if hi is None else day_m < hi)
        tw = twin[m & np.isfinite(twin)]
        y = m.sum() / 12
        n = np.array([h.sum() for h in hot])[m]
        return {"from": str(hold[m][0]), "to": str(hold[m][-1]), "net": mean_t((D["m"] - A["m"])[m]),
                "gross": mean_t((D0["m"] - A0["m"])[m]), "stress": mean_t((D2["m"] - A2["m"])[m]),
                "late": mean_t((DL["m"] - A["m"])[m]), "without_best": mean_t((DX["m"] - A["m"])[m]),
                "twins": mean_t(tw), "D": perf(D["r"][d]), "A": perf(A["r"][d]), "SPY": perf(spy[d]),
                "names": float(n.mean()), "names_min": int(n.min()), "names_max": int(n.max()),
                "distinct": int(np.array(hot)[m].any(axis=0).sum()), "members": float(np.mean([o.sum() for o in ok])),
                "share": float(np.mean(np.minimum(n * MAX_WEIGHT, 1))),
                "turnover": float(D["turn"][m].sum() / y), "turnover_A": float(A["turn"][m].sum() / y),
                "cost": float(COST * D["turn"][m].sum() / y)}

    j, early, recent = span(JUDGED_FROM), span(EARLY_FROM, JUDGED_FROM), span(RECENT_FROM)
    halves = [span(JUDGED_FROM, SECOND_HALF), span(SECOND_HALF)]
    yr = day_m.astype("datetime64[Y]")
    years = [{"year": str(y), **{n: float(np.prod(1 + x[yr == y]) - 1) for n, x in
                                 (("D", D["r"]), ("A", A["r"]), ("SPY", spy))}} for y in np.unique(yr[day_m >= JUDGED_FROM])]
    n_years = in_j.sum() / 12
    end_spy = float(np.prod([1 + y["SPY"] for y in years]))
    tax = {"D": taxed_yearly(np.array([y["D"] for y in years])) ** (1 / n_years) - 1,
           "SPY": (end_spy - TAX * max(end_spy - 1, 0)) ** (1 / n_years) - 1}
    total = part[in_j].sum(axis=0)
    order = np.argsort(-total)
    rules = [{"rule": f"D minus A a month after costs above 0 with t at least {MIN_T:.1f}",
              "value": f"{j['net']['mean']:+.3%}, t {j['net']['t']:+.2f} over {j['net']['n']} months",
              "pass": j["net"]["mean"] > 0 and j["net"]["t"] >= MIN_T},
             {"rule": "above 0 in 2003 to 2014 and from 2015",
              "value": f"{halves[0]['net']['mean']:+.3%} and {halves[1]['net']['mean']:+.3%}",
              "pass": all(h["net"]["mean"] > 0 for h in halves)},
             {"rule": "D's Sharpe at least SPY's", "value": f"{j['D']['sharpe']:.2f} against {j['SPY']['sharpe']:.2f}",
              "pass": j["D"]["sharpe"] >= j["SPY"]["sharpe"]}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "judged": j, "early": early, "halves": halves,
            "recent": recent, "years": years, "after_tax": tax, "best": P.names[best],
            "helped": [{"name": P.names[k], "sum": float(total[k])} for k in order[:5]],
            "hurt": [{"name": P.names[k], "sum": float(total[k])} for k in order[::-1][:5]],
            "largest_moves": [{"name": b[1], "month": b[2], "ret": b[3]} for b in sorted(moves, reverse=True)
                              if b[2] >= str(JUDGED_FROM)][:6], "data": [str(P.dates[0]), str(P.dates[-1])]}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def markdown(j: dict) -> str:
    cols = [j["early"], j["judged"], *j["halves"], j["recent"]]
    head = [f"{s['from']} to {s['to']}" for s in cols]
    out = ["# Split drift: S&P 500 stocks in the year after a stock split (result)", "",
           "Pre-registered in `results/split_drift_prereg.md`. Code: `python -m lab.experiments.split_drift`. M9's "
           f"point-in-time S&P 500 set ({j['data'][0]} to {j['data'][1]}). D: each member whose split took effect in the "
           "last 252 sessions at 10 % of the book (1/n above ten names), the rest in A, reset at each month's last close; "
           "A: every member at equal weight; 5 bps a side in both.", "",
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (2003 on)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The drift, a month (the judged span is the second column)", "", "| | " + " | ".join(head) + " |",
            "|---|" + "---|" * len(cols)]
    for k, name in (("net", "D minus A, both after 5 bps a side"), ("gross", "D minus A, before costs"),
                    ("stress", "D minus A, both after 10 bps a side"), ("late", "D a session late minus A, after 5 bps"),
                    ("without_best", f"D without {j['best']} (the name that helped most) minus A, after 5 bps"),
                    ("twins", "split names minus their momentum twins, before costs")):
        out.append(f"| {name} | " + " | ".join(_mt(s[k]) for s in cols) + " |")
    for name, f in (("split names a month, mean (least to most)",
                     lambda s: f"{s['names']:.1f} ({s['names_min']} to {s['names_max']})"),
                    ("different split names", lambda s: f"{s['distinct']}"),
                    ("share of D in split names", lambda s: f"{s['share']:.0%}"),
                    ("turnover a year, D / A (both sides)", lambda s: f"{s['turnover']:.1f}x / {s['turnover_A']:.1f}x"),
                    ("cost a year, D", lambda s: f"{s['cost']:.2%}")):
        out.append(f"| {name} | " + " | ".join(f(s) for s in cols) + " |")
    out += ["", "## The books after costs", "", "| span | book | CAGR | vol | Sharpe | max DD |", "|---|---|---|---|---|---|"]
    for h, s in zip(head, cols):
        out += [f"| {h} | {b} | {s[b]['cagr']:+.2%} | {s[b]['vol']:.1%} | {s[b]['sharpe']:.2f} | {s[b]['max_dd']:.1%} |"
                for b in ("D", "A", "SPY")]
    t = j["after_tax"]
    out += ["", f"After tax, roughly (26.375 %): D {t['D']:+.2%} a year taxed every year, SPY {t['SPY']:+.2%} taxed once at "
            "the end (a UCITS fund's 30 % exemption would add to that).", "",
            "## Years", "", "| year | D | A | SPY |", "|---|---|---|---|"]
    out += [f"| {y['year']} | {y['D']:+.1%} | {y['A']:+.1%} | {y['SPY']:+.1%} |" for y in j["years"]]
    lst = lambda x: "; ".join(f"{b['name']} {b['sum']:+.1%}" for b in x)
    out += ["", f"What single names added to D over A from 2003 (sum of months, before costs): most {lst(j['helped'])}; "
            f"least {lst(j['hurt'])}.", "", "Largest monthly moves of a split name from 2003 (a look for bad prints): "
            + "; ".join(f"{b['name']} {b['month']} {b['ret']:+.0%}" for b in j["largest_moves"]) + ".", "",
            "One trial (`hand:split_drift:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    px = (pl.scan_parquet(files["prices.parquet"]).filter(pl.col("date") >= PANEL_FROM.astype(object))
          .select("date", "ticker", "close", "volume", "adj_close", "stock_splits").collect())
    P = er.build_panel(px, pl.read_parquet(files["membership_intervals.parquet"]), start=PANEL_FROM)
    sp = split_days(px.select("date", "ticker", "stock_splits"), P.dates, P.names)
    del px
    j = study(P, sp)
    (RESULTS / "split_drift.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "split_drift.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
