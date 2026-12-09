"""Long-term reversal: the S&P 500's five-year losers (results/long_reversal_prereg.md).

M9's point-in-time S&P 500 set. Decided on the session before each month's last one, filled at the month's last close,
held to the next: D holds at equal weight the tenth of the members with the lowest return from 1,260 to 252 sessions
ago, A every member with one, 5 bps a side in both; a name whose series ends under 5 USD loses another 30 %. One
trial, judged from 2003 on three rules. Writes results/long_reversal.json and .md and registers its trial before the
numbers. Reads no key, trades nothing.

  python -m lab.experiments.long_reversal
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from .dividend_month import TAX, _mt, mean_t, month_ends, perf, taxed_yearly
from .split_drift import run

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/long_reversal_prereg.md"
TRIALS = [{"id": "hand:long_reversal:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the pre-registered numbers
PANEL_FROM = np.datetime64("1997-01-01")
JUDGED_FROM = np.datetime64("2003-01")
RECENT_FROM = np.datetime64("2013-01")
SECOND_HALF = np.datetime64("2015-01")
LOOK, SKIP, TENTH = 1260, 252, 10
COST, COST_STRESS = 0.0005, 0.0010
LOW_PRICE, LOSS, TOTAL = 5.0, 0.30, 1 - 1e-6                  # a total loss keeps a crumb, so no price is 0
STILL_TRADING = 5                                             # a series within a week of the data's end has not ended
MIN_T = 2.0


# ---------------------------------------------------------------------------
# data and signal
# ---------------------------------------------------------------------------

def last_closes(frame, names: list[str]) -> np.ndarray:
    """(N,) each name's last unadjusted close, from a polars frame (date, ticker, close)."""
    import polars as pl
    d = (frame.filter(pl.col("ticker").is_in(names) & pl.col("close").is_finite()).sort("date")
         .group_by("ticker").agg(pl.col("close").last()))
    by = dict(d.iter_rows())
    return np.array([by.get(s, np.nan) for s in names], float)


def ended(P, raw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(each name's last session, whether its series ended there at a close under 5 USD)."""
    last = P.T - 1 - P.alive[::-1].argmax(axis=0)
    return last, P.alive.any(axis=0) & (last < P.T - 1 - STILL_TRADING) & (raw < LOW_PRICE)


def with_loss(P, last: np.ndarray, low: np.ndarray, loss: float):
    """The panel with a further loss on the session after such a last close."""
    c = P.close.copy()
    for j in np.nonzero(low)[0]:
        c[last[j] + 1:, j] *= 1 - loss
    return replace(P, close=c)


def groups(P, t: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(losers, every name with a signal, winners) as indices, decided at the close of t - 1."""
    d = t - 1
    none = np.array([], int)
    if d < LOOK:
        return none, none, none
    al = np.nonzero(P.member[d] & P.alive[d - LOOK:d + 1].all(axis=0))[0]
    s = P.close[d - SKIP, al] / P.close[d - LOOK, al] - 1
    by = al[np.argsort(s, kind="stable")]
    k = len(al) // TENTH
    return by[:k], al, by[len(by) - k:]


def equal(idx: np.ndarray, N: int) -> np.ndarray:
    w = np.zeros(N)
    w[idx] = 1 / max(len(idx), 1)
    return w


# ---------------------------------------------------------------------------
# study
# ---------------------------------------------------------------------------

def study(raw_panel, raw: np.ndarray) -> dict:
    last, low = ended(raw_panel, raw)
    P = with_loss(raw_panel, last, low, LOSS)
    ends = month_ends(P.dates)
    ends = ends[ends - 1 >= LOOK]
    lo_, al_, hi_ = zip(*(groups(P, t) for t in ends[:-1]))
    hold = P.dates[ends[:-1]].astype("datetime64[M]") + np.timedelta64(1, "M")
    WD, WA, WW = ([equal(i, P.N) for i in g] for g in (lo_, al_, hi_))
    D, A = run(P, WD, ends, COST), run(P, WA, ends, COST)
    D0, A0, W0 = (run(P, w, ends, 0.0) for w in (WD, WA, WW))
    D2, A2 = run(P, WD, ends, COST_STRESS), run(P, WA, ends, COST_STRESS)
    DL = run(P, WD, np.minimum(ends + 1, P.T - 1), COST)
    DN, AN = run(raw_panel, WD, ends, COST), run(raw_panel, WA, ends, COST)
    PT = with_loss(raw_panel, last, low, TOTAL)
    DT, AT = run(PT, WD, ends, COST), run(PT, WA, ends, COST)
    del PT
    spy = P.spy[ends[0] + 1:ends[-1] + 1] / P.spy[ends[0]:ends[-1]] - 1
    day_m = P.dates[ends[0] + 1:ends[-1] + 1].astype("datetime64[M]")
    spy_m = P.spy[ends[1:]] / P.spy[ends[:-1]] - 1
    part, moves, gone = np.zeros((len(hold), P.N)), [], []
    for i, idx in enumerate(lo_):
        x = P.close[ends[i + 1], idx] / P.close[ends[i], idx] - 1
        part[i, idx] = (x - A0["m"][i]) / max(len(idx), 1)
        if len(idx):
            k = int(np.argmax(np.abs(x)))
            moves.append((abs(float(x[k])), P.names[idx[k]], str(hold[i]), float(x[k])))
        gone += [(i, P.names[j]) for j in idx if low[j] and ends[i] <= last[j] < ends[i + 1]]
    in_j = hold >= JUDGED_FROM
    total = part[in_j].sum(axis=0)
    order = np.argsort(-total)
    DX = run(P, [equal(i[i != order[0]], P.N) for i in lo_], ends, COST)

    def span(a, b=None) -> dict:
        m = (hold >= a) & (True if b is None else hold < b)
        d = (day_m >= a) & (True if b is None else day_m < b)
        y = m.sum() / 12
        n = np.array([len(x) for x in lo_])[m]
        return {"from": str(hold[m][0]), "to": str(hold[m][-1]), "net": mean_t((D["m"] - A["m"])[m]),
                "gross": mean_t((D0["m"] - A0["m"])[m]), "stress": mean_t((D2["m"] - A2["m"])[m]),
                "late": mean_t((DL["m"] - A["m"])[m]), "no_loss": mean_t((DN["m"] - AN["m"])[m]),
                "total_loss": mean_t((DT["m"] - AT["m"])[m]), "without_best": mean_t((DX["m"] - A["m"])[m]),
                "low_high": mean_t((D0["m"] - W0["m"])[m]), "vs_spy": mean_t((D["m"] - spy_m)[m]),
                "D": perf(D["r"][d]), "A": perf(A["r"][d]), "SPY": perf(spy[d]),
                "names": float(n.mean()), "pool": float(np.mean([len(x) for x, q in zip(al_, m) if q])),
                "gone": [s for i, s in gone if m[i]],
                "turnover": float(D["turn"][m].sum() / y), "turnover_A": float(A["turn"][m].sum() / y),
                "cost": float(COST * D["turn"][m].sum() / y)}

    j, early, recent = span(JUDGED_FROM), span(hold[0], JUDGED_FROM), span(RECENT_FROM)
    halves = [span(JUDGED_FROM, SECOND_HALF), span(SECOND_HALF)]
    yr = day_m.astype("datetime64[Y]")
    years = [{"year": str(y), **{n: float(np.prod(1 + x[yr == y]) - 1) for n, x in
                                 (("D", D["r"]), ("A", A["r"]), ("SPY", spy))}} for y in np.unique(yr[day_m >= JUDGED_FROM])]
    n_years = in_j.sum() / 12
    end_spy = float(np.prod([1 + y["SPY"] for y in years]))
    tax = {"D": taxed_yearly(np.array([y["D"] for y in years])) ** (1 / n_years) - 1,
           "SPY": (end_spy - TAX * max(end_spy - 1, 0)) ** (1 / n_years) - 1}
    rules = [{"rule": f"D minus A a month after costs above 0 with t at least {MIN_T:.1f}",
              "value": f"{j['net']['mean']:+.3%}, t {j['net']['t']:+.2f} over {j['net']['n']} months",
              "pass": j["net"]["mean"] > 0 and j["net"]["t"] >= MIN_T},
             {"rule": "above 0 in 2003 to 2014 and from 2015",
              "value": f"{halves[0]['net']['mean']:+.3%} and {halves[1]['net']['mean']:+.3%}",
              "pass": all(h["net"]["mean"] > 0 for h in halves)},
             {"rule": "D's Sharpe at least SPY's", "value": f"{j['D']['sharpe']:.2f} against {j['SPY']['sharpe']:.2f}",
              "pass": j["D"]["sharpe"] >= j["SPY"]["sharpe"]}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "judged": j, "early": early, "halves": halves,
            "recent": recent, "years": years, "after_tax": tax, "best": P.names[order[0]],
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
    out = ["# Long-term reversal: the S&P 500's five-year losers (result)", "",
           "Pre-registered in `results/long_reversal_prereg.md`. Code: `python -m lab.experiments.long_reversal`. M9's "
           f"point-in-time S&P 500 set ({j['data'][0]} to {j['data'][1]}). D: the tenth of the members with the lowest "
           "return from 1,260 to 252 sessions ago, equal weight, reset at each month's last close; A: every member with "
           "five years of prices at equal weight; 5 bps a side in both. Failed companies are in to their last price; one "
           "under 5 USD loses another 30 %.", "", f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (2003 on)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The reversal, a month (the judged span is the second column)", "", "| | " + " | ".join(head) + " |",
            "|---|" + "---|" * len(cols)]
    for k, name in (("net", "D minus A, both after 5 bps a side"), ("gross", "D minus A, before costs"),
                    ("stress", "D minus A, both after 10 bps a side"), ("late", "D a session late minus A, after 5 bps"),
                    ("no_loss", "D minus A, no loss after the last price"),
                    ("total_loss", "D minus A, total loss after a last price under 5 USD"),
                    ("without_best", f"D without {j['best']} (the name that helped most) minus A, after 5 bps"),
                    ("low_high", "lowest minus highest tenth, before costs"), ("vs_spy", "D minus SPY, after 5 bps")):
        out.append(f"| {name} | " + " | ".join(_mt(s[k]) for s in cols) + " |")
    for name, f in (("names in D / names with five years", lambda s: f"{s['names']:.0f} / {s['pool']:.0f}"),
                    ("held names that ended under 5 USD", lambda s: f"{len(s['gone'])}"),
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
            f"least {lst(j['hurt'])}.", "", "Held when their series ended under 5 USD, from 2003: "
            + (", ".join(j["judged"]["gone"]) or "none") + ".", "",
            "Largest monthly moves held in D from 2003 (a look for bad prints): "
            + "; ".join(f"{b['name']} {b['month']} {b['ret']:+.0%}" for b in j["largest_moves"]) + ".", "",
            "One trial (`hand:long_reversal:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    px = (pl.scan_parquet(files["prices.parquet"]).filter(pl.col("date") >= PANEL_FROM.astype(object))
          .select("date", "ticker", "close", "volume", "adj_close").collect())
    P = er.build_panel(px, pl.read_parquet(files["membership_intervals.parquet"]), start=PANEL_FROM)
    raw = last_closes(px.filter(pl.col("adj_close") > 0).select("date", "ticker", "close"), P.names)
    del px
    j = study(P, raw)
    (RESULTS / "long_reversal.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "long_reversal.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
