"""Volume shock: S&P 500 stocks after a week of unusually high volume (results/volume_shock_prereg.md).

M9's point-in-time S&P 500 set. At each week's last session the members' mean daily dollar volume of the week over the
mean of the 45 sessions before; D holds the tenth with the highest ratio, A every name with one, both at equal weight,
filled at the next session's close and held four weeks in four overlapping quarters, 5 bps a side. One trial, judged
from 2013 on three rules. Writes results/volume_shock.json and .md and registers its trial before the numbers. Reads
no key, trades nothing.

  python -m lab.experiments.volume_shock
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .dividend_month import TAX, _mt, mean_t, month_ends, perf, taxed_yearly

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/volume_shock_prereg.md"
TRIALS = [{"id": "hand:volume_shock:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the pre-registered numbers
PANEL_FROM = np.datetime64("2006-01-01")
EARLY_FROM = np.datetime64("2008-01")
JUDGED_FROM = np.datetime64("2013-01")
SECOND_HALF = np.datetime64("2020-01")
HISTORY, BASE, BASE_MIN, TENTH, WEEKS = 252, 45, 40, 10, 4
COST, COST_STRESS = 0.0005, 0.0010
MIN_T = 2.0


# ---------------------------------------------------------------------------
# the signal
# ---------------------------------------------------------------------------

def weeks(dates: np.ndarray) -> list[tuple[int, int]]:
    """(first, last) session of every complete calendar week, Monday to Sunday; the data's last week is left out."""
    w = (dates.astype("datetime64[D]").astype(int) + 3) // 7                  # 1970-01-01 was a Thursday
    cut = np.nonzero(w[1:] != w[:-1])[0]
    return list(zip(np.r_[0, cut[:-1] + 1].tolist(), cut.tolist()))


def shock(P, a: int, t: int) -> np.ndarray:
    """(N,) the week's mean dollar volume over the 45 sessions' before it; NaN where a name does not count."""
    out = np.full(P.N, np.nan)
    if t < HISTORY or a < BASE:
        return out
    wk, base = P.dv[a:t + 1], P.dv[a - BASE:a]
    good = np.isfinite(base) & (base > 0)
    n = good.sum(axis=0)
    ok = (P.member[t] & P.alive[t - HISTORY:t + 1].all(axis=0) & (np.isfinite(wk) & (wk > 0)).all(axis=0)
          & (n >= BASE_MIN))
    out[ok] = wk[:, ok].mean(axis=0) / (np.where(good, base, 0.0)[:, ok].sum(axis=0) / n[ok])
    return out


def picks(s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(highest tenth, every name with a shock, lowest tenth) as indices."""
    idx = np.nonzero(np.isfinite(s))[0]
    idx = idx[np.argsort(-s[idx], kind="stable")]
    k = len(idx) // TENTH
    return idx[:k], np.sort(idx), idx[len(idx) - k:]


# ---------------------------------------------------------------------------
# books
# ---------------------------------------------------------------------------

def run(P, sets: list[np.ndarray], fills: np.ndarray, end: int, cost: float) -> dict:
    """Four quarters of the money: quarter q buys sets[q], sets[q + 4], ... at the closes of those fills and holds each
    until the next of its fills. Values from fills[0] to end; turn[t] is the traded share of the book that session."""
    T = end - fills[0] + 1
    v, turn = np.zeros(T), np.zeros(T)
    for q in range(WEEKS):
        x, old, pos = 1 / WEEKS, np.zeros(P.N), 0
        for k in range(q, len(fills), WEEKS):
            a = fills[k]
            if a > end:
                break
            last = k + WEEKS >= len(fills) or fills[k + WEEKS] > end
            b = end if last else fills[k + WEEKS]
            v[pos:a - fills[0]] += x                                          # only before the quarter's first fill
            w = np.zeros(P.N)
            idx = sets[k]
            if len(idx):
                w[idx] = 1 / len(idx)
            tr = float(np.abs(w - old).sum())
            turn[a - fills[0]] += tr * x
            x *= 1 - cost * tr
            c = P.close[a:b + 1, idx]
            path = (c / c[0]).mean(axis=1) if len(idx) else np.ones(b - a + 1)
            v[a - fills[0]:b - fills[0] + last] += x * path[:len(path) - (not last)]   # session b is the next fill's
            old = np.zeros(P.N)
            if len(idx):
                old[idx] = c[-1] / c[0] / len(idx) / path[-1]
            x *= path[-1]
            pos = b - fills[0]
            if last:
                break
    return {"v": v, "turn": turn / v}


def study(P) -> dict:
    end = int(month_ends(P.dates)[-1])
    wk = [(a, t) for a, t in weeks(P.dates) if t >= HISTORY and t + 1 <= end]
    S = [shock(P, a, t) for a, t in wk]
    hi, al, lo = zip(*(picks(s) for s in S))
    fills = np.array([t + 1 for _, t in wk])
    f0 = fills[0]
    D, A = run(P, hi, fills, end, COST), run(P, al, fills, end, COST)
    D0, A0, L0 = (run(P, x, fills, end, 0.0)["v"] for x in (hi, al, lo))
    D2, A2 = (run(P, x, fills, end, COST_STRESS)["v"] for x in (hi, al))
    late = run(P, hi, fills + 1, end, COST)["v"]
    late = np.r_[np.full(len(D0) - len(late), late[0]), late]
    r = {k: v[1:] / v[:-1] - 1 for k, v in (("D", D["v"]), ("A", A["v"]), ("D0", D0), ("A0", A0), ("L0", L0),
                                            ("D2", D2), ("A2", A2), ("late", late), ("SPY", P.spy[f0:end + 1]))}
    day_m = P.dates[f0 + 1:end + 1].astype("datetime64[M]")
    months, first = np.unique(day_m, return_index=True)
    mr = {k: np.multiply.reduceat(1 + x, first) - 1 for k, x in r.items()}
    fill_m = P.dates[fills].astype("datetime64[M]")

    def span(lo_, hi_=None) -> dict:
        m = (months >= lo_) & (True if hi_ is None else months < hi_)
        d = (day_m >= lo_) & (True if hi_ is None else day_m < hi_)
        f = np.nonzero((fill_m >= lo_) & (True if hi_ is None else fill_m < hi_))[0]
        y = m.sum() / 12
        turn = float(D["turn"][1:][d].sum() / y)
        return {"from": str(months[m][0]), "to": str(months[m][-1]), "net": mean_t((mr["D"] - mr["A"])[m]),
                "gross": mean_t((mr["D0"] - mr["A0"])[m]), "stress": mean_t((mr["D2"] - mr["A2"])[m]),
                "late": mean_t((mr["late"] - mr["A"])[m]), "high_low": mean_t((mr["D0"] - mr["L0"])[m]),
                "D": perf(r["D"][d]), "A": perf(r["A"][d]), "SPY": perf(r["SPY"][d]),
                "names": float(np.mean([len(hi[k]) for k in f])), "pool": float(np.mean([len(al[k]) for k in f])),
                "shock": float(np.median(np.concatenate([S[k][hi[k]] for k in f]))),
                "turnover": turn, "turnover_A": float(A["turn"][1:][d].sum() / y), "cost": COST * turn}

    j, early = span(JUDGED_FROM), span(EARLY_FROM, JUDGED_FROM)
    halves = [span(JUDGED_FROM, SECOND_HALF), span(SECOND_HALF)]
    yr = day_m.astype("datetime64[Y]")
    years = [{"year": str(y), **{n: float(np.prod(1 + r[n][yr == y]) - 1) for n in ("D", "A", "SPY")}}
             for y in np.unique(yr[day_m >= JUDGED_FROM])]
    n_years = (months >= JUDGED_FROM).sum() / 12
    end_spy = float(np.prod([1 + y["SPY"] for y in years]))
    tax = {"D": taxed_yearly(np.array([y["D"] for y in years])) ** (1 / n_years) - 1,
           "SPY": (end_spy - TAX * max(end_spy - 1, 0)) ** (1 / n_years) - 1}
    big = []
    for k in np.nonzero(fill_m >= JUDGED_FROM)[0]:
        b = min(fills[k + WEEKS] if k + WEEKS < len(fills) else end, end)
        x = P.close[b, hi[k]] / P.close[fills[k], hi[k]] - 1
        i = int(np.argmax(np.abs(x)))
        big.append((abs(float(x[i])), P.names[hi[k][i]], str(P.dates[fills[k]]), float(x[i])))
    seen, top = set(), []
    for b in sorted(big, reverse=True):
        if b[1] not in seen:
            seen.add(b[1])
            top.append({"name": b[1], "filled": b[2], "ret": b[3]})
    rules = [{"rule": f"D minus A a month after costs above 0 with t at least {MIN_T:.1f}",
              "value": f"{j['net']['mean']:+.3%}, t {j['net']['t']:+.2f} over {j['net']['n']} months",
              "pass": j["net"]["mean"] > 0 and j["net"]["t"] >= MIN_T},
             {"rule": "above 0 in 2013 to 2019 and from 2020",
              "value": f"{halves[0]['net']['mean']:+.3%} and {halves[1]['net']['mean']:+.3%}",
              "pass": all(h["net"]["mean"] > 0 for h in halves)},
             {"rule": "D's Sharpe at least SPY's", "value": f"{j['D']['sharpe']:.2f} against {j['SPY']['sharpe']:.2f}",
              "pass": j["D"]["sharpe"] >= j["SPY"]["sharpe"]}]
    return {"pass": all(x["pass"] for x in rules), "rules": rules, "judged": j, "early": early, "halves": halves,
            "years": years, "after_tax": tax, "largest_moves": top[:6], "data": [str(P.dates[0]), str(P.dates[-1])]}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def markdown(j: dict) -> str:
    cols = [j["early"], j["judged"], *j["halves"]]
    head = [f"{s['from']} to {s['to']}" for s in cols]
    out = ["# Volume shock: S&P 500 stocks after a week of unusually high volume (result)", "",
           "Pre-registered in `results/volume_shock_prereg.md`. Code: `python -m lab.experiments.volume_shock`. M9's "
           f"point-in-time S&P 500 set ({j['data'][0]} to {j['data'][1]}). D: the tenth of the members with the largest "
           "weekly dollar volume against their 45 sessions before, equal weight, bought at the next session's close and "
           "held four weeks in four overlapping quarters; A: every member with a volume at equal weight; 5 bps a side in "
           "both.", "", f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (2013 on)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The premium, a month (the judged span is the second column; the first misses the volume of many names "
            "that later left the index)", "", "| | " + " | ".join(head) + " |", "|---|" + "---|" * len(cols)]
    for k, name in (("net", "D minus A, both after 5 bps a side"), ("gross", "D minus A, before costs"),
                    ("stress", "D minus A, both after 10 bps a side"), ("late", "D a session late minus A, after 5 bps"),
                    ("high_low", "highest minus lowest tenth, before costs")):
        out.append(f"| {name} | " + " | ".join(_mt(s[k]) for s in cols) + " |")
    for name, f in (("names bought a week / names with a volume", lambda s: f"{s['names']:.0f} / {s['pool']:.0f}"),
                    ("median volume shock of the names bought", lambda s: f"{s['shock']:.2f}x"),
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
    out += ["", "Largest four-week moves held in D from 2013, one a name (a look for bad prints): "
            + "; ".join(f"{b['name']} from {b['filled']} {b['ret']:+.0%}" for b in j["largest_moves"]) + ".", "",
            "One trial (`hand:volume_shock:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    m.register(TRIALS)                                          # before any number
    files = er.load_files()
    P = er.build_panel(pl.scan_parquet(files["prices.parquet"]).filter(pl.col("date") >= PANEL_FROM.astype(object))
                       .select("date", "ticker", "close", "volume", "adj_close").collect(),
                       pl.read_parquet(files["membership_intervals.parquet"]), start=PANEL_FROM)
    j = study(P)
    (RESULTS / "volume_shock.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "volume_shock.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
