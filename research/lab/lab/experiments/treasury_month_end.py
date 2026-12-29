"""Long Treasuries in the last three sessions of a month (results/treasury_month_end_prereg.md).

Buy TLT at the close of the month's fourth last session, sell at the close of its last, cash at 0 % otherwise: bond index
funds must buy duration on the month's last days. Which sessions those are comes from the exchange's published calendar
(month_end_rebalance's), never from the days the file has. Numbers are bps of the money put in. Nothing from 2026-07-01 on
is read (R6's lockbox). Trades nothing, reads no key.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.treasury_month_end     the one run
    ... --no-register     the same without registering its trial (a repeat)
    ... --report          the report again from the stored .json
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import stats

from .. import leak, metrics
from . import director_common as dc
from . import month_end_rebalance as mer

NAME = "treasury_month_end"
RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = f"results/{NAME}_prereg.md"
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the registered numbers
FIRST, LAST = (2002, 8), (2026, 6)
FILL = 4                                # the fourth last session's close buys
LATER = "2019-07"                       # the block after the paper
COST, STRESS = 5.0, (2.0, 10.0)         # bps a side
MIN_MEAN, MIN_WELCH, KEEPS, BEST = 15.0, 2.5, 0.5, 3
BEFORE, AFTER = 8, 3                    # sessions around the turn, reported
YEAR = 252                              # sessions
VALIDATION = "2024-01"
EUR = 1000
HEAD = f"""# Long Treasuries in the last three sessions of a month

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables
below the marker are generated.
"""


# ---------------------------------------------------------------- days and data

def months() -> list[tuple[int, int]]:
    return mer.months(FIRST, LAST)


@lru_cache(maxsize=None)                # the leak check asks for every month hundreds of times
def plan(m: tuple[int, int]) -> dict[str, date]:
    """The month's planned days: fill and exit."""
    out = mer.last_session(m, False)
    return {"fill": mer.sessions(out - timedelta(days=20), out)[-FILL], "exit": out}


def around(m: tuple[int, int]) -> dict[int, date]:
    """{-8 .. -1, 1 .. 3: planned day}: the month's last sessions and the first of the next."""
    out = mer.last_session(m, False)
    old, new = mer.sessions(out - timedelta(days=25), out)[-BEFORE:], mer.sessions(out + timedelta(days=1), out + timedelta(days=15))[:AFTER]
    return {k: d for k, d in zip([*range(-BEFORE, 0), *range(1, AFTER + 1)], old + new)}


def panel(root: Path | None = None) -> dict[str, np.ndarray]:
    """TLT's closes beside month_end_rebalance's panel of SPY and IEF, all three on the same sessions."""
    P, (d, c) = mer.panel(root), mer.closes("TLT", root)
    if d != [str(x) for x in P["days"]]:
        raise ValueError("TLT does not hold the same sessions as SPY and IEF")
    P["TLT"] = np.array(c)
    if not (np.isfinite(P["TLT"]).all() and (P["TLT"] > 0).all()):
        raise ValueError("a close is missing or not above 0")
    return P


# ---------------------------------------------------------------- the rule

def orders(P: dict) -> dict[str, np.ndarray]:
    """{buy, sell} per row: 1 on the sessions whose close buys or sells."""
    n = len(P["days"])
    out = {"buy": np.zeros(n), "sell": np.zeros(n)}
    for m in months():
        p = plan(m)
        for k, d in (("buy", p["fill"]), ("sell", p["exit"])):
            if (i := mer.at(P["days"], d)) < n:
                out[k][i] = 1
    return out


def trades(P: dict, ms=None) -> list[dict]:
    """One row a month, returns in bps before costs."""
    days, rows = P["days"], []
    for m in ms or months():
        p = plan(m)
        a, b = mer.at(days, p["fill"]), mer.at(days, p["exit"])
        if b >= len(days):
            raise ValueError(f"{m}: the closes end before the month's exit")
        rows.append({"month": f"{m[0]}-{m[1]:02d}", "fill": str(days[a]), "exit": str(days[b]), "held": b - a}
                    | {k.lower(): float((P[k][b] / P[k][a] - 1) * 1e4) for k in ("TLT", "IEF")})
    return rows


def net(rows: list[dict], cost: float = COST, sym: str = "tlt") -> np.ndarray:
    return np.array([r[sym] for r in rows]) - 2 * cost


def held(P: dict, rows: list[dict]) -> np.ndarray:
    """True on the sessions whose return the rule earns."""
    x = np.zeros(len(P["days"]), dtype=bool)
    for r in rows:
        a, b = (int(np.searchsorted(P["days"], np.datetime64(r[k]))) for k in ("fill", "exit"))
        x[a + 1:b + 1] = True
    return x


def returns(P: dict) -> np.ndarray:
    """TLT's daily returns in bps, the first row NaN."""
    return np.concatenate([[np.nan], (P["TLT"][1:] / P["TLT"][:-1] - 1) * 1e4])


def daily(P: dict, rows: list[dict], cost: float = COST) -> np.ndarray:
    """The book's daily returns on the money put in, from the first month's first session on, 0 without a position. The buy's cost
    falls on the first held session, the sale's on the last; a month's sum is its net."""
    days, x = P["days"], np.zeros(len(P["days"]))
    for r in rows:
        a, b = (int(np.searchsorted(days, np.datetime64(r[k]))) for k in ("fill", "exit"))
        x[a + 1:b + 1] = np.diff(P["TLT"][a:b + 1]) / P["TLT"][a]
        for i in (a + 1, b):
            x[i] -= cost / 1e4
    return x[days >= np.datetime64(rows[0]["month"])]


# ---------------------------------------------------------------- the reading

def welch(P: dict, rows: list[dict]) -> dict:
    """TLT's daily returns before costs on the held sessions against all others from the first month on."""
    r, h, since = returns(P), held(P, rows), P["days"] >= np.datetime64(rows[0]["month"])
    a, b = r[since & h], r[since & ~h]
    return {"held": mer.stat(a), "other": mer.stat(b), "t": float(stats.ttest_ind(a, b, equal_var=False).statistic)}


def judge(mon: list[str], x: np.ndarray, ief: np.ndarray, w: float) -> dict:
    """The registered conditions on the monthly nets of TLT and IEF and the Welch t of the held sessions."""
    late = np.array([m >= LATER for m in mon])
    a, old, new, rest, i = mer.stat(x), mer.stat(x[~late]), mer.stat(x[late]), mer.stat(np.sort(x)[:-BEST]), mer.stat(ief)
    f = lambda s: f"{s['mean']:+.1f}"                                             # noqa: E731
    rules = [("mean net above 15 bps a month", f(a), a["mean"] > MIN_MEAN),
             ("held sessions beat all others, Welch t above 2.5", f"{w:.2f}", w > MIN_WELCH),
             ("from 2019-07 above 0 and at least half of the block before", f"{f(new)} against {f(old)}",
              new["mean"] > 0 and new["mean"] >= KEEPS * old["mean"]),
             ("above 0 without the three best months", f(rest), rest["mean"] > 0),
             ("IEF above 0 net on the same days", f(i), i["mean"] > 0)]
    return {"all": a, "early": old, "late": new, "without_best": rest, "ief": i,
            "rules": [{"rule": r, "value": v, "pass": bool(p)} for r, v, p in rules],
            "verdict": "PASS" if all(p for _, _, p in rules) else "FAIL"}


def by_session(P: dict) -> dict[str, dict]:
    """TLT's daily return on each planned session around the turn; a session the exchange stayed shut on, or one in the lockbox, is left out."""
    r, row = returns(P), {str(d): i for i, d in enumerate(P["days"])}
    got = {}
    for m in months():
        for k, d in around(m).items():
            if (i := row.get(str(d))) is not None:
                got.setdefault(f"{k:+d}", []).append(r[i])
    return {k: mer.stat(v) for k, v in got.items()}


def comes_back(P: dict, rows: list[dict]) -> np.ndarray:
    """TLT from each month's last close to the close of the new month's third planned session, before costs, where the data reach it."""
    out = []
    for m, r in zip(months(), rows):
        a, b = mer.at(P["days"], date.fromisoformat(r["exit"])), mer.at(P["days"], around(m)[AFTER])
        if b < len(P["days"]):
            out.append((P["TLT"][b] / P["TLT"][a] - 1) * 1e4)
    return np.array(out)


def beside(P: dict, rows: list[dict]) -> dict:
    """Reported, judging nothing."""
    x, mon = net(rows), [r["month"] for r in rows]
    q, val = np.array([m[5:] in ("03", "06", "09", "12") for m in mon]), np.array([m >= VALIDATION for m in mon])
    late = np.array([m >= LATER for m in mon])
    a = np.searchsorted(P["days"], np.array([r["fill"] for r in rows], dtype="datetime64[D]"))
    year = np.array([P["TLT"][i] / P["TLT"][i - YEAR] - 1 if i >= YEAR else np.nan for i in a])
    gap = mer.signal(P, ms=months())["gap"]
    gap = gap[np.isfinite(gap)]                                                   # one a month, in order
    order = np.argsort(x)
    show = lambda i: {k: rows[i][k] for k in ("month", "tlt", "ief")} | {"net": float(x[i])}   # noqa: E731
    ief = net(rows, sym="ief")
    return {
        "gross": mer.stat(net(rows, 0)), "costs": {f"{c:g}": mer.stat(net(rows, c)) for c in STRESS}, "ief_gross": mer.stat(net(rows, 0, "ief")),
        "ief_early": mer.stat(ief[~late]), "ief_late": mer.stat(ief[late]), "sessions": by_session(P), "back": mer.stat(comes_back(P, rows)),
        "quarter": mer.stat(x[q]), "other": mer.stat(x[~q]), "down": mer.stat(x[year < 0]), "up": mer.stat(x[year >= 0]),
        "funds_buy": mer.stat(x[gap > 0]), "funds_sell": mer.stat(x[gap <= 0]),
        "r6": {"in_sample": mer.stat(x[~val]), "validation": mer.stat(x[val])},
        "years": {y: {"mean": float(np.mean([v for v, m in zip(x, mon) if m[:4] == y])), "n": sum(m[:4] == y for m in mon)}
                  for y in sorted({m[:4] for m in mon})},
        "best": [show(i) for i in order[::-1][:5]], "worst": [show(i) for i in order[:5]]}


def leak_check(P: dict) -> dict:
    """lab.leak on the days bought and sold, cut at every tenth of them and at the session before."""
    o = orders(P)
    cuts = sorted({t - j for k in ("buy", "sell") for t in np.flatnonzero(o[k])[5::10].tolist() for j in (0, 1)})
    r = leak.check(orders, P, cuts=cuts, name=NAME)
    return {"ok": r["ok"], "runs": r["runs"], "cuts": len(cuts), "text": leak.reason(r) if not r["ok"] else f"no leak, {r['runs']} runs at {len(cuts)} cuts"}


def run(root: Path | None = None, register: bool = True) -> dict:
    P = panel(root)
    lk = leak_check(P)
    if not lk["ok"]:
        raise SystemExit(f"stopped without a number: {lk['text']}")
    if register:
        metrics.register(TRIALS)                               # before the first number
    rows = trades(P)
    x, d, w = net(rows), daily(P, rows), welch(P, rows)
    pool, hand = metrics.trial_pool(extra=TRIALS), metrics.trial_pool("hand", extra=TRIALS)
    r = judge([r["month"] for r in rows], x, net(rows, sym="ief"), w["t"])
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "data": [str(P["days"][0]), str(P["days"][-1])],
            "trials": [t["id"] for t in TRIALS], "leak": lk, "reading": r, "welch": w, "eur_a_year": r["all"]["mean"] / 1e4 * 12 * EUR,
            "beside": beside(P, rows),
            "dsr": {"all": metrics.dsr(d, pool), "hand": metrics.dsr(d, hand), "n_trials": pool["n_trials"], "n_hand": hand["n_trials"],
                    "sharpe": float(d.mean() / d.std() * math.sqrt(252)), "days": len(d)},
            "rows": [{**r, "net": float(v)} for r, v in zip(rows, x)]}


# ---------------------------------------------------------------- report

def markdown(o: dict) -> str:
    r, b, d, w, row = o["reading"], o["beside"], o["dsr"], o["welch"], mer._row
    cols = ["set", "months", "mean", "t", "median", "won"]
    days = lambda s: {**row("", s), "sessions": s["n"]}                           # noqa: E731
    listed = [{"month": x["month"], "TLT": f"{x['tlt']:+.0f}", "IEF": f"{x['ief']:+.0f}", "net": f"{x['net']:+.0f}"} for x in b["best"] + b["worst"][::-1]]
    return "\n".join([
        f"Generated {o['generated']}. Adjusted closes of TLT, {o['data'][0]} to {o['data'][1]}, {r['all']['n']} months. Bps of the money put in, net at "
        f"5 bps a side where nothing else is said. Trial: {', '.join(o['trials'])}. Leak check: {o['leak']['text']}.\n",
        f"## Verdict: {r['verdict']}\n", dc.table(r["rules"], ["rule", "value", "pass"]),
        f"\n**On {EUR:,} EUR this mean is {o['eur_a_year']:+.2f} EUR a year**, before tax and currency, with the money tied up three sessions a month.\n",
        f"DSR {d['all']:.3f} over all {d['n_trials']:,} trials ({d['hand']:.3f} over the hand family's {d['n_hand']:,}); the book's Sharpe is {d['sharpe']:.2f} a "
        f"year over {d['days']:,} sessions.\n",
        "## Judged\n",
        dc.table([row("all", r["all"]), row("to 2019-06", r["early"]), row("from 2019-07", r["late"]), row("without the three best", r["without_best"]),
                  row("IEF, same days", r["ief"])], cols),
        f"\nA held session made {w['held']['mean']:+.1f} bps before costs ({w['held']['n']} sessions), any other {w['other']['mean']:+.1f} ({w['other']['n']:,}), "
        f"Welch t {w['t']:.2f}.\n",
        "## Beside, judging nothing\n",
        dc.table([row("before costs", b["gross"]), *(row(f"{c} bps a side", s) for c, s in b["costs"].items()),
                  row("IEF before costs", b["ief_gross"]), row("IEF to 2019-06", b["ief_early"]), row("IEF from 2019-07", b["ief_late"]),
                  row("in sample, to 2023-12", b["r6"]["in_sample"]), row("validation, from 2024-01", b["r6"]["validation"]),
                  row("quarter ends", b["quarter"]), row("other months", b["other"]),
                  row("TLT down over the year", b["down"]), row("TLT up over the year", b["up"]),
                  row("stocks were ahead, balanced funds buy bonds", b["funds_buy"]), row("bonds were ahead, they sell", b["funds_sell"]),
                  row("the new month's first three sessions, before costs", b["back"])], cols),
        "\n## Session by session, TLT before costs\n",
        "Counted from the turn: -1 is the month's last session, +1 the new month's first. The rule holds -3 to -1.\n",
        dc.table([{**days(s), "session": k} for k, s in b["sessions"].items()], ["session", "sessions", "mean", "t", "median", "won"]),
        "\n## Years\n", dc.table([{"year": y, "months": v["n"], "mean": f"{v['mean']:+.1f}"} for y, v in b["years"].items()], ["year", "months", "mean"]),
        "\n## The five best and the five worst months\n", dc.table(listed, ["month", "TLT", "IEF", "net"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(register="--no-register" not in argv), indent=1) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
