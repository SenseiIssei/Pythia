"""Against stocks or bonds in the last week of a month, after one has run ahead of the other
(results/month_end_rebalance_prereg.md).

At the close of the month's sixth last session SPY's return less IEF's since the last close of the month before; short the
one that is ahead and long the other, equal notional, filled at the fifth last session's close and closed at the month's
last. Which sessions those are comes from the exchange's published calendar, never from the days the file has. The placebo
is the same rule in the middle of the month. All numbers are bps of one leg's notional. Nothing from 2026-07-01 on is read
(R6's lockbox). Trades nothing, reads no key.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.month_end_rebalance     the one run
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

from .. import data as labdata
from .. import leak, metrics
from ..collect.xstocks import us_holidays
from . import director_common as dc

NAME = "month_end_rebalance"
RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = f"results/{NAME}_prereg.md"
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# the registered numbers
FIRST, LAST = (2002, 9), (2026, 6)
END = "2026-07-01"                      # R6's lockbox: no row from here on is read
SIGNAL, FILL = 6, 5                     # the sixth last session decides, the fifth last fills
MID = 15                                # the placebo ends on the last session on or before this day
BACK = 5                                # sessions of the new month, reported
COST, STRESS = 5.0, (2.0, 10.0)         # bps a side and leg
SIDES = 4                               # two legs, in and out
BORROW = 50.0                           # bps a year on the short leg
MIN_MEAN, MIN_T, MIN_T_PLACEBO, BEST = 15.0, 3.0, 2.0, 3
RECENT = "2016-01"
VALIDATION = "2024-01"
JUNETEENTH = 2022                       # the NYSE's first
HEAD = f"""# Against stocks or bonds in the last week of a month, after one has run ahead

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables
below the marker are generated.
"""


# ---------------------------------------------------------------- the calendar

def planned(d: date) -> bool:
    """A session by the NYSE's published rules. A closure nobody could plan (a storm, a day of mourning) stays one."""
    h = us_holidays(d.year).get(d)
    return d.weekday() < 5 and (h is None or h == "Juneteenth" and d.year < JUNETEENTH)


def sessions(a: date, b: date) -> list[date]:
    return [d for d in (a + timedelta(days=i) for i in range((b - a).days + 1)) if planned(d)]


def months(first=FIRST, last=LAST) -> list[tuple[int, int]]:
    return [(k // 12, k % 12 + 1) for k in range(first[0] * 12 + first[1] - 1, last[0] * 12 + last[1])]


def shift(m: tuple[int, int], by: int) -> tuple[int, int]:
    k = m[0] * 12 + m[1] - 1 + by
    return k // 12, k % 12 + 1


def last_session(m: tuple[int, int], mid: bool) -> date:
    """The month's last planned session, or with mid the last one on or before the 15th."""
    end = date(*m, MID) if mid else date(*shift(m, 1), 1) - timedelta(days=1)
    return sessions(end - timedelta(days=10), end)[-1]


@lru_cache(maxsize=None)                # the leak check asks for every month hundreds of times
def plan(m: tuple[int, int], mid: bool = False) -> dict[str, date]:
    """The month's planned days: base (the close the gap starts at), signal, fill, exit."""
    out = last_session(m, mid)
    s = sessions(out - timedelta(days=20), out)
    return {"base": last_session(shift(m, -1), mid), "signal": s[-SIGNAL], "fill": s[-FILL], "exit": out}


# ---------------------------------------------------------------- data

def closes(sym: str, root: Path | None = None) -> tuple[list[str], list[float]]:
    """(days, adjusted closes) before END; the rows from END on are dropped before their price is looked at."""
    f = (root or labdata.ROOT) / "etf" / "daily" / f"{sym}.csv"
    rows = [x.split(",") for x in f.read_text(encoding="utf-8").split("\n")[1:] if x.strip() and x[:10] < END]
    return [r[0] for r in rows], [float(r[1]) for r in rows]


def panel(root: Path | None = None) -> dict[str, np.ndarray]:
    """SPY's and IEF's closes on the days both have, from IEF's first."""
    (ds, s), (di, i) = closes("SPY", root), closes("IEF", root)
    s, i = dict(zip(ds, s)), dict(zip(di, i))
    days = sorted(s.keys() & i.keys())
    if any(d >= di[0] for d in s.keys() ^ i.keys()):
        raise ValueError("SPY and IEF do not hold the same sessions")
    P = {"days": np.array(days, dtype="datetime64[D]"), "SPY": np.array([s[d] for d in days]), "IEF": np.array([i[d] for d in days])}
    if not all(np.isfinite(P[k]).all() and (P[k] > 0).all() for k in ("SPY", "IEF")):
        raise ValueError("a close is missing or not above 0")
    return P


def at(days: np.ndarray, d: date) -> int:
    """The row of a planned day, the next session's when the exchange stayed shut; len(days) when there is none yet."""
    return int(np.searchsorted(days, np.datetime64(d)))


# ---------------------------------------------------------------- the rule

def signal(P: dict, mid: bool = False, ms=None) -> dict[str, np.ndarray]:
    """{gap, side} per row, set on the days that decide (gap NaN and side 0 elsewhere). Side +1: short SPY, long IEF."""
    n = len(P["days"])
    gap, side = np.full(n, np.nan), np.zeros(n)
    for m in ms or months():
        p = plan(m, mid)
        a, t = at(P["days"], p["base"]), at(P["days"], p["signal"])
        if t < n:
            gap[t] = P["SPY"][t] / P["SPY"][a] - P["IEF"][t] / P["IEF"][a]
            side[t] = np.sign(gap[t])
    return {"gap": gap, "side": side}


def trades(P: dict, mid: bool = False, ms=None) -> list[dict]:
    """One row a month; returns in bps of one leg, before costs, borrow apart."""
    ms = ms or months()
    sig, days, rows = signal(P, mid, ms), P["days"], []
    for m in ms:
        p = plan(m, mid)
        t, a, b = (at(days, p[k]) for k in ("signal", "fill", "exit"))
        if b >= len(days):
            raise ValueError(f"{m}: the closes end before the month's exit")
        side = float(sig["side"][t])
        spy, ief = ((P[k][b] / P[k][a] - 1) * 1e4 for k in ("SPY", "IEF"))
        rows.append({"month": f"{m[0]}-{m[1]:02d}", "signal": str(days[t]), "fill": str(days[a]), "exit": str(days[b]), "held": b - a,
                     "gap": float(sig["gap"][t] * 1e4), "side": side, "spy": float(spy), "ief": float(ief),
                     "gross": float(side * (ief - spy)), "borrow": abs(side) * BORROW * int((days[b] - days[a]).astype(int)) / 365})
    return rows


def net(rows: list[dict], cost: float = COST) -> np.ndarray:
    return np.array([r["gross"] - abs(r["side"]) * SIDES * cost - r["borrow"] for r in rows])


def daily(P: dict, rows: list[dict], cost: float = COST) -> np.ndarray:
    """The book's daily returns on one leg's notional from the first month's first session on, 0 without a position. Half the
    fills fall on the first held session and half on the last, the borrow by calendar days; a month's sum is its net."""
    days, x = P["days"], np.zeros(len(P["days"]))
    for r in rows:
        a, b = (int(np.searchsorted(days, np.datetime64(r[k]))) for k in ("fill", "exit"))
        x[a + 1:b + 1] = r["side"] * (np.diff(P["IEF"][a:b + 1]) / P["IEF"][a] - np.diff(P["SPY"][a:b + 1]) / P["SPY"][a])
        x[a + 1:b + 1] -= abs(r["side"]) * BORROW / 1e4 * np.diff(days[a:b + 1]).astype(int) / 365
        for i in (a + 1, b):
            x[i] -= abs(r["side"]) * SIDES / 2 * cost / 1e4
    return x[days >= np.datetime64(rows[0]["month"])]


# ---------------------------------------------------------------- the reading

def stat(x) -> dict:
    x = np.asarray(x, dtype=float)
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return {"n": len(x), "mean": float(x.mean()) if len(x) else None, "t": float(x.mean() / sd * math.sqrt(len(x))) if sd > 0 else None,
            "median": float(np.median(x)) if len(x) else None, "sd": sd, "won": float((x > 0).mean()) if len(x) else None}


def judge(mon: list[str], x: np.ndarray, placebo: np.ndarray) -> dict:
    """The registered conditions on the monthly nets of the rule and of its placebo."""
    h, recent = len(x) // 2, np.array([m >= RECENT for m in mon])
    a, halves, late = stat(x), [stat(x[:h]), stat(x[h:])], stat(x[recent])
    rest, diff = stat(np.sort(x)[:-BEST]), stat(x - placebo)
    f = lambda s: f"{s['mean']:+.1f}"                                             # noqa: E731
    t = lambda s: "n/a" if s["t"] is None else f"{s['t']:.2f}"                    # noqa: E731
    rules = [("mean net above 15 bps a month", f(a), a["mean"] > MIN_MEAN),
             ("t over months above 3", t(a), a["t"] is not None and a["t"] > MIN_T),
             ("both halves and the months from 2016 above 0", f"{f(halves[0])}, {f(halves[1])}, {f(late)}",
              all(s["mean"] > 0 for s in (*halves, late))),
             ("above 0 without the three best months", f(rest), rest["mean"] > 0),
             ("month-end less placebo above 0 with t above 2", f"{f(diff)}, t {t(diff)}",
              diff["mean"] > 0 and diff["t"] is not None and diff["t"] > MIN_T_PLACEBO)]
    return {"all": a, "halves": halves, "recent": late, "without_best": rest, "less_placebo": diff,
            "rules": [{"rule": r, "value": v, "pass": bool(p)} for r, v, p in rules],
            "verdict": "PASS" if all(p for _, _, p in rules) else "FAIL"}


def comes_back(P: dict, rows: list[dict]) -> np.ndarray:
    """Each month's position over the first five planned sessions of the next month, before costs, where the data reach them."""
    out = []
    for r in rows:
        y, m = map(int, r["month"].split("-"))
        n = date(*shift((y, m), 1), 1)
        a, b = at(P["days"], date.fromisoformat(r["exit"])), at(P["days"], sessions(n, n + timedelta(days=20))[BACK - 1])
        if b < len(P["days"]):
            out.append(r["side"] * ((P["IEF"][b] / P["IEF"][a]) - (P["SPY"][b] / P["SPY"][a])) * 1e4)
    return np.array(out)


def beside(P: dict, rows: list[dict], placebo: list[dict]) -> dict:
    """Reported, judging nothing."""
    col = lambda k: np.array([r[k] for r in rows])                                # noqa: E731
    x, mon = net(rows), [r["month"] for r in rows]
    side, spy, ief, held = col("side"), col("spy"), col("ief"), col("held")
    size, q = np.abs(col("gap")), np.array([m[5:] in ("03", "06", "09", "12") for m in mon])
    big, val = size > np.median(size), np.array([m >= VALIDATION for m in mon])
    since = P["days"] >= np.datetime64(mon[0])
    drift = {k: float(np.mean((P[k][1:] / P[k][:-1] - 1)[since[1:]]) * 1e4) for k in ("SPY", "IEF")}
    legs = {"SPY": -side * spy, "IEF": side * ief}
    fee = np.abs(side) * SIDES / 2 * COST
    pay = {"SPY": np.where(side > 0, col("borrow"), 0.0), "IEF": np.where(side < 0, col("borrow"), 0.0)}
    order = np.argsort(x)
    show = lambda i: {k: rows[i][k] for k in ("month", "gap", "side", "spy", "ief")} | {"net": float(x[i])}   # noqa: E731
    return {
        "gross": stat(col("gross")), "costs": {f"{c:g}": stat(net(rows, c)) for c in STRESS}, "borrow": float(col("borrow").mean()),
        "placebo": stat(net(placebo)), "back": stat(comes_back(P, rows)),
        "short_spy": {"share": float((side > 0).mean()), **stat(x[side > 0])}, "long_spy": stat(x[side < 0]),
        "quarter": stat(x[q]), "other": stat(x[~q]), "large": stat(x[big]), "small": stat(x[~big]), "median_gap": float(np.median(size)),
        "legs": {k: {"gross": stat(v), "net": stat(v - fee - pay[k])} for k, v in legs.items()},
        "drift": drift, "windows": {"SPY": float(spy.mean()), "IEF": float(ief.mean())},
        "less_drift": {"SPY": stat(-side * (spy - drift["SPY"] * held)), "IEF": stat(side * (ief - drift["IEF"] * held)),
                       "both": stat(side * ((ief - drift["IEF"] * held) - (spy - drift["SPY"] * held)))},
        "less_windows": {"SPY": stat(-side * (spy - spy.mean())), "IEF": stat(side * (ief - ief.mean())),
                         "both": stat(side * ((ief - ief.mean()) - (spy - spy.mean())))},
        "r6": {"in_sample": stat(x[~val]), "validation": stat(x[val])},
        "years": {y: {"mean": float(np.mean([v for v, m in zip(x, mon) if m[:4] == y])), "n": sum(m[:4] == y for m in mon)}
                  for y in sorted({m[:4] for m in mon})},
        "best": [show(i) for i in order[::-1][:5]], "worst": [show(i) for i in order[:5]]}


def leak_check(P: dict) -> dict:
    """lab.leak on gap and side of the rule and its placebo, cut at every tenth deciding day and at the session before."""
    both = lambda Q: {f"{k}{'_mid' if mid else ''}": v for mid in (False, True) for k, v in signal(Q, mid).items()}  # noqa: E731
    cuts = sorted({t - j for mid in (False, True) for t in np.flatnonzero(np.isfinite(signal(P, mid)["gap"]))[5::10].tolist() for j in (0, 1)})
    r = leak.check(both, P, cuts=cuts, name=NAME)
    return {"ok": r["ok"], "runs": r["runs"], "cuts": len(cuts), "text": leak.reason(r) if not r["ok"] else f"no leak, {r['runs']} runs at {len(cuts)} cuts"}


def run(root: Path | None = None, register: bool = True) -> dict:
    P = panel(root)
    lk = leak_check(P)
    if not lk["ok"]:
        raise SystemExit(f"stopped without a number: {lk['text']}")
    if register:
        metrics.register(TRIALS)                               # before the first number
    rows, plc = trades(P), trades(P, mid=True)
    x, d = net(rows), daily(P, rows)
    pool, hand = metrics.trial_pool(extra=TRIALS), metrics.trial_pool("hand", extra=TRIALS)
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "data": [str(P["days"][0]), str(P["days"][-1])],
            "trials": [t["id"] for t in TRIALS], "leak": lk, "reading": judge([r["month"] for r in rows], x, net(plc)),
            "beside": beside(P, rows, plc),
            "dsr": {"all": metrics.dsr(d, pool), "hand": metrics.dsr(d, hand), "n_trials": pool["n_trials"], "n_hand": hand["n_trials"],
                    "sharpe": float(d.mean() / d.std() * math.sqrt(252)), "days": len(d)},
            "rows": [{**r, "net": float(v)} for r, v in zip(rows, x)], "placebo": [{**r, "net": float(v)} for r, v in zip(plc, net(plc))]}


# ---------------------------------------------------------------- report

def _row(name: str, s: dict) -> dict:
    n = lambda v, f="+.1f": "n/a" if v is None else format(v, f)                  # noqa: E731
    return {"set": name, "months": s["n"], "mean": n(s["mean"]), "t": n(s["t"], ".2f"), "median": n(s["median"]), "won": n(s["won"], ".0%")}


def markdown(o: dict) -> str:
    r, b, d = o["reading"], o["beside"], o["dsr"]
    cols = ["set", "months", "mean", "t", "median", "won"]
    side = lambda s: "short SPY" if s > 0 else "long SPY" if s < 0 else "none"    # noqa: E731
    listed = [{"month": x["month"], "gap": f"{x['gap']:+.0f}", "side": side(x["side"]), "SPY": f"{x['spy']:+.0f}", "IEF": f"{x['ief']:+.0f}",
               "net": f"{x['net']:+.0f}"} for x in b["best"] + b["worst"][::-1]]
    return "\n".join([
        f"Generated {o['generated']}. Adjusted closes of SPY and IEF, {o['data'][0]} to {o['data'][1]}, {r['all']['n']} months. Bps of one leg's notional, "
        f"net at 5 bps a side and 0.5 % a year on the short leg where nothing else is said. Trial: {', '.join(o['trials'])}. Leak check: {o['leak']['text']}.\n",
        f"## Verdict: {r['verdict']}\n", dc.table(r["rules"], ["rule", "value", "pass"]),
        f"\nDSR {d['all']:.3f} over all {d['n_trials']:,} trials ({d['hand']:.3f} over the hand family's {d['n_hand']:,}); the book's Sharpe is {d['sharpe']:.2f} a "
        f"year over {d['days']:,} sessions.\n",
        "## Judged\n",
        dc.table([_row("all", r["all"]), _row("2002-09 to 2014-07", r["halves"][0]), _row("2014-08 to 2026-06", r["halves"][1]),
                  _row("from 2016-01", r["recent"]), _row("without the three best", r["without_best"]), _row("placebo, mid-month", b["placebo"]),
                  _row("month-end less placebo", r["less_placebo"])], cols),
        "\n## Beside, judging nothing\n",
        dc.table([_row("before costs", b["gross"]), *(_row(f"{c} bps a side", s) for c, s in b["costs"].items()),
                  _row("in sample, to 2023-12", b["r6"]["in_sample"]), _row("validation, from 2024-01", b["r6"]["validation"]),
                  _row("short SPY, stocks were ahead", b["short_spy"]), _row("long SPY, bonds were ahead", b["long_spy"]),
                  _row("quarter ends", b["quarter"]), _row("other months", b["other"]),
                  _row(f"gap above its median size ({b['median_gap']:.0f} bps)", b["large"]), _row("gap below", b["small"]),
                  _row("SPY's leg, before costs", b["legs"]["SPY"]["gross"]), _row("SPY's leg, net", b["legs"]["SPY"]["net"]),
                  _row("IEF's leg, before costs", b["legs"]["IEF"]["gross"]), _row("IEF's leg, net", b["legs"]["IEF"]["net"]),
                  _row("same position, next five sessions, before costs", b["back"])], cols),
        f"\nThe borrow costs {b['borrow']:.2f} bps a month.\n",
        "## Without the funds' own drift, before costs\n",
        f"A day earns {b['drift']['SPY']:+.1f} bps in SPY and {b['drift']['IEF']:+.1f} in IEF over all sessions; the held windows "
        f"{b['windows']['SPY']:+.1f} and {b['windows']['IEF']:+.1f}, whatever the side.\n",
        dc.table([_row(f"{w}, {n}", b[k][n]) for w, k in (("less the daily drift", "less_drift"), ("less the windows' mean", "less_windows"))
                  for n in ("SPY", "IEF", "both")], cols),
        "\n## Years\n", dc.table([{"year": y, "months": v["n"], "mean": f"{v['mean']:+.1f}"} for y, v in b["years"].items()], ["year", "months", "mean"]),
        "\n## The five best and the five worst months\n", dc.table(listed, ["month", "gap", "side", "SPY", "IEF", "net"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(register="--no-register" not in argv), indent=1) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
