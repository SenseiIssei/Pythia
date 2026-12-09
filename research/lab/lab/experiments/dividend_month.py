"""Dividend month premium: S&P 500 stocks in the months their dividend is due (results/dividend_month_prereg.md).

M9's point-in-time S&P 500 set with its ex-dividend days. Decided on the session before each month's last one, filled
at the month's last close, held to the next: D holds at equal weight the members whose own last twelve months predict
an ex-day in the month to come, A every dividend payer at equal weight, 5 bps a side in both. One trial, judged from
2013 on three rules. Writes results/dividend_month.json and .md and registers its trial before the numbers. Reads no
key, trades nothing.

  python -m lab.experiments.dividend_month
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/dividend_month_prereg.md"
TRIALS = [{"id": "hand:dividend_month:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the pre-registered numbers
PANEL_FROM = np.datetime64("1997-01-01")
JUDGED_FROM = np.datetime64("2013-01")
SECOND_HALF = np.datetime64("2020-01")
HISTORY, MAX_MONTHS = 252, 6
COST, COST_STRESS = 0.0005, 0.0010
MIN_T = 2.0
TAX = 0.26375
YEAR = 252


# ---------------------------------------------------------------------------
# the signal
# ---------------------------------------------------------------------------

def ex_days(div, dates: np.ndarray, names: list[str]) -> np.ndarray:
    """(T, N) bool, an ex-dividend day, from a polars frame (date, ticker, dividends)."""
    import polars as pl
    col = {s: j for j, s in enumerate(names)}
    out = np.zeros((len(dates), len(names)), bool)
    d = div.filter((pl.col("dividends") > 0) & pl.col("ticker").is_in(names))
    i = np.searchsorted(dates, d["date"].to_numpy().astype("datetime64[D]"))
    j = np.array([col[s] for s in d["ticker"].to_list()], int)
    ok = i < len(dates)
    out[i[ok], j[ok]] = True
    return out


def month_ends(dates: np.ndarray) -> np.ndarray:
    """Indices of each complete month's last session (the data's last month is never complete)."""
    m = dates.astype("datetime64[M]")
    return np.nonzero(m[1:] != m[:-1])[0]


def groups(P, ex: np.ndarray, t: int) -> tuple[np.ndarray, np.ndarray]:
    """(payers, predicted) as bool (N,), decided at the close of t - 1 for the month after t's."""
    d = t - 1
    none = np.zeros(P.N, bool)
    if d < HISTORY:
        return none, none
    ok = P.member[d] & P.alive[d - HISTORY:d + 1].all(axis=0)
    mon = P.dates.astype("datetime64[M]")
    held = mon[t] + np.timedelta64(1, "M")
    had = np.zeros((13, P.N), bool)                           # had[k]: an ex-day in month held - k, known at d
    for k in range(1, 13):
        m = held - np.timedelta64(k, "M")
        a, b = np.searchsorted(mon, m), min(np.searchsorted(mon, m, side="right"), d + 1)
        had[k] = ex[a:b].any(axis=0)
    n = had.sum(axis=0)
    payer = ok & (n >= 1) & (n <= MAX_MONTHS)
    pred = np.where(n >= 3, had[3] | had[6] | had[9] | had[12], np.where(n == 2, had[6] | had[12], had[12]))
    return payer, payer & pred


# ---------------------------------------------------------------------------
# books
# ---------------------------------------------------------------------------

def run(P, picks: list[np.ndarray], fills: np.ndarray, cost: float) -> dict:
    """An equal-weight book of picks[i] from the close of fills[i] to the close of fills[i + 1]: daily returns of the
    sessions after the first fill (a fill's cost falls on the first session after it), net return, turnover per month."""
    r, net, turn = [], [], []
    old = np.zeros(P.N)
    for i, sel in enumerate(picks):
        a, b = fills[i], fills[i + 1]
        idx = np.nonzero(sel)[0]
        w = np.zeros(P.N)
        if len(idx):
            w[idx] = 1 / len(idx)
            path = (P.close[a:b + 1, idx] / P.close[a, idx]).mean(axis=1)
            old_next = np.zeros(P.N)
            old_next[idx] = P.close[b, idx] / P.close[a, idx] / len(idx) / path[-1]
        else:
            path, old_next = np.ones(b - a + 1), np.zeros(P.N)
        tr = float(np.abs(w - old).sum())
        v = path * (1 - cost * tr)
        v[0] = 1.0
        r.append(v[1:] / v[:-1] - 1)
        net.append(v[-1] - 1)
        turn.append(tr)
        old = old_next
    return {"r": np.concatenate(r), "m": np.array(net), "turn": np.array(turn)}


def mean_t(x: np.ndarray) -> dict:
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return {"n": int(len(x)), "mean": float(x.mean()), "t": float(x.mean() / sd * math.sqrt(len(x))) if sd > 0 else None}


def perf(r: np.ndarray) -> dict:
    v = np.r_[1.0, np.cumprod(1 + r)]
    sd = r.std(ddof=1)
    return {"cagr": float(v[-1] ** (YEAR / len(r)) - 1), "vol": float(sd * math.sqrt(YEAR)),
            "sharpe": float(r.mean() / sd * math.sqrt(YEAR)) if sd > 0 else None,
            "max_dd": float((1 - v / np.maximum.accumulate(v)).max())}


def taxed_yearly(yearly: np.ndarray) -> float:
    """End value of 1 when each year's gain is taxed at its end and losses carry forward."""
    v, loss = 1.0, 0.0
    for y in yearly:
        g = v * y
        use = min(max(g, 0.0), loss)
        loss += max(-g, 0.0) - use
        v += g - TAX * (max(g, 0.0) - use)
    return v


def study(P, ex: np.ndarray) -> dict:
    ends = month_ends(P.dates)
    ends = ends[ends - 1 >= HISTORY]
    g = [groups(P, ex, t) for t in ends[:-1]]
    payers, pred = [x[0] for x in g], [x[1] for x in g]
    hold = P.dates[ends[:-1]].astype("datetime64[M]") + np.timedelta64(1, "M")  # the month each book is held in
    later = np.minimum(ends + 1, P.T - 1)
    D, A = run(P, pred, ends, COST), run(P, payers, ends, COST)
    D0, A0 = run(P, pred, ends, 0.0), run(P, payers, ends, 0.0)
    D2, A2 = run(P, pred, ends, COST_STRESS), run(P, payers, ends, COST_STRESS)
    DL = run(P, pred, later, COST)
    N0 = run(P, [a & ~b for a, b in zip(payers, pred)], ends, 0.0)
    spy = P.spy[ends[0] + 1:ends[-1] + 1] / P.spy[ends[0]:ends[-1]] - 1
    day_m = P.dates[ends[0] + 1:ends[-1] + 1].astype("datetime64[M]")
    mon = P.dates.astype("datetime64[M]")
    hit = np.array([ex[mon == h][:, p].any(axis=0).mean() if p.any() else np.nan for h, p in zip(hold, pred)])

    def span(lo, hi=None) -> dict:
        m = (hold >= lo) & (True if hi is None else hold < hi)
        d = (day_m >= lo) & (True if hi is None else day_m < hi)
        k = m.sum() / 12
        return {"from": str(hold[m][0]), "to": str(hold[m][-1]), "net": mean_t((D["m"] - A["m"])[m]),
                "gross": mean_t((D0["m"] - A0["m"])[m]), "stress": mean_t((D2["m"] - A2["m"])[m]),
                "late": mean_t((DL["m"] - A["m"])[m]), "pred_vs_not": mean_t((D0["m"] - N0["m"])[m]),
                "D": perf(D["r"][d]), "A": perf(A["r"][d]), "SPY": perf(spy[d]),
                "names": float(np.mean([p.sum() for p, q in zip(pred, m) if q])),
                "payers": float(np.mean([p.sum() for p, q in zip(payers, m) if q])),
                "turnover": float(D["turn"][m].sum() / k), "turnover_A": float(A["turn"][m].sum() / k),
                "cost": float(COST * D["turn"][m].sum() / k), "hit": float(np.nanmean(hit[m]))}

    j, early = span(JUDGED_FROM), span(hold[0], JUDGED_FROM)
    halves = [span(JUDGED_FROM, SECOND_HALF), span(SECOND_HALF)]
    years = []
    yr = day_m.astype("datetime64[Y]")
    for y in np.unique(yr[day_m >= JUDGED_FROM]):
        k = yr == y
        years.append({"year": str(y), **{n: float(np.prod(1 + x[k]) - 1) for n, x in
                                         (("D", D["r"]), ("A", A["r"]), ("SPY", spy))}})
    n_years = (hold >= JUDGED_FROM).sum() / 12
    end_spy = float(np.prod([1 + y["SPY"] for y in years]))
    tax = {"D": taxed_yearly(np.array([y["D"] for y in years])) ** (1 / n_years) - 1,
           "SPY": (end_spy - TAX * max(end_spy - 1, 0)) ** (1 / n_years) - 1}
    big = []                                                  # the largest moves held: a look for bad prints
    for i in np.nonzero(hold >= JUDGED_FROM)[0]:
        idx = np.nonzero(pred[i])[0]
        x = P.close[ends[i + 1], idx] / P.close[ends[i], idx] - 1
        big += [(abs(float(x[k])), str(hold[i]), P.names[idx[k]], float(x[k])) for k in np.argsort(-np.abs(x))[:2]]
    big = [{"month": b[1], "name": b[2], "ret": b[3]} for b in sorted(big, reverse=True)[:6]]
    rules = [{"rule": f"D minus A a month after costs above 0 with t at least {MIN_T:.1f}",
              "value": f"{j['net']['mean']:+.3%}, t {j['net']['t']:+.2f} over {j['net']['n']} months",
              "pass": j["net"]["mean"] > 0 and j["net"]["t"] >= MIN_T},
             {"rule": "above 0 in 2013 to 2019 and from 2020",
              "value": f"{halves[0]['net']['mean']:+.3%} and {halves[1]['net']['mean']:+.3%}",
              "pass": all(h["net"]["mean"] > 0 for h in halves)},
             {"rule": "D's Sharpe at least SPY's", "value": f"{j['D']['sharpe']:.2f} against {j['SPY']['sharpe']:.2f}",
              "pass": j["D"]["sharpe"] >= j["SPY"]["sharpe"]}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "judged": j, "early": early, "halves": halves,
            "years": years, "after_tax": tax, "largest_moves": big, "data": [str(P.dates[0]), str(P.dates[-1])]}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def _mt(x: dict) -> str:
    return f"{x['mean']:+.3%} (t {x['t']:+.2f})" if x["t"] is not None else f"{x['mean']:+.3%}"


def markdown(j: dict) -> str:
    cols = [("early", j["early"]), ("judged", j["judged"]), ("2013 to 2019", j["halves"][0]), ("from 2020", j["halves"][1])]
    head = [f"{s['from']} to {s['to']}" for _, s in cols]
    out = ["# Dividend month premium: S&P 500 stocks in the months their dividend is due (result)", "",
           "Pre-registered in `results/dividend_month_prereg.md`. Code: `python -m lab.experiments.dividend_month`. M9's "
           f"point-in-time S&P 500 set ({j['data'][0]} to {j['data'][1]}). D: the members whose own last twelve months "
           "predict an ex-dividend day in the month to come, equal weight, reset at each month's last close; A: every "
           "payer at equal weight; 5 bps a side in both.", "", f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (2013 on)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The premium, a month (the judged span is the second column)", "", "| | " + " | ".join(head) + " |",
            "|---|" + "---|" * len(cols)]
    for k, name in (("net", "D minus A, both after 5 bps a side"), ("gross", "D minus A, before costs"),
                    ("stress", "D minus A, both after 10 bps a side"), ("late", "D a day late minus A, after 5 bps"),
                    ("pred_vs_not", "predicted minus not predicted payers, before costs")):
        out.append(f"| {name} | " + " | ".join(_mt(s[k]) for _, s in cols) + " |")
    out.append("| predictions with an ex-day in the month | " + " | ".join(f"{s['hit']:.0%}" for _, s in cols) + " |")
    out.append("| names in D / payers | " + " | ".join(f"{s['names']:.0f} / {s['payers']:.0f}" for _, s in cols) + " |")
    out.append("| turnover a year, D / A (both sides) | "
               + " | ".join(f"{s['turnover']:.1f}x / {s['turnover_A']:.1f}x" for _, s in cols) + " |")
    out.append("| cost a year, D | " + " | ".join(f"{s['cost']:.2%}" for _, s in cols) + " |")
    out += ["", "## The books after costs", "", "| span | book | CAGR | vol | Sharpe | max DD |", "|---|---|---|---|---|---|"]
    for h, (_, s) in zip(head, cols):
        out += [f"| {h} | {b} | {s[b]['cagr']:+.2%} | {s[b]['vol']:.1%} | {s[b]['sharpe']:.2f} | {s[b]['max_dd']:.1%} |"
                for b in ("D", "A", "SPY")]
    t = j["after_tax"]
    out += ["", f"After tax, roughly (26.375 %): D {t['D']:+.2%} a year taxed every year, SPY {t['SPY']:+.2%} taxed once at "
            "the end (a UCITS fund's 30 % exemption would add to that).", "",
            "## Years", "", "| year | D | A | SPY |", "|---|---|---|---|"]
    out += [f"| {y['year']} | {y['D']:+.1%} | {y['A']:+.1%} | {y['SPY']:+.1%} |" for y in j["years"]]
    out += ["", "Largest monthly moves held in D from 2013 (a look for bad prints): "
            + "; ".join(f"{b['name']} {b['month']} {b['ret']:+.0%}" for b in j["largest_moves"]) + ".", "",
            "One trial (`hand:dividend_month:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    px = (pl.scan_parquet(files["prices.parquet"]).filter(pl.col("date") >= PANEL_FROM.astype(object))
          .select("date", "ticker", "close", "volume", "adj_close", "dividends").collect())
    P = er.build_panel(px, pl.read_parquet(files["membership_intervals.parquet"]), start=PANEL_FROM)
    ex = ex_days(px.select("date", "ticker", "dividends"), P.dates, P.names)
    del px
    j = study(P, ex)
    (RESULTS / "dividend_month.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "dividend_month.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
