"""FOMC drift: SPY around scheduled Fed announcements (results/fomc_drift_prereg.md).

Reads SPY's daily open and close from Yahoo through lab.experiments.overnight's cache (adjusted by the day's factor
AdjClose / Close) and the FOMC days from lab/collect/fomc_history.json (1994 to 2016) and macro_calendar.json (2017
on). Four windows around each scheduled announcement day t (W1 close t-1 to close t, W2 close t-2 to close t, W3 close
t-1 to open t, W4 open t to close t) against the same window on every other day, the one with the highest Welch t in
1994-09-27 to 2015 judged from 2016 on three rules. Writes results/fomc_drift.json and .md and registers its four
trials before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.fomc_drift            (Yahoo, refreshed)
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
COLLECT = Path(__file__).resolve().parents[1] / "collect"
PREREG = "research/lab/results/fomc_drift_prereg.md"
WINDOWS = ("W1", "W2", "W3", "W4")
TRIALS = [{"id": f"hand:fomc_drift:{w}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for w in WINDOWS]

# the pre-registered numbers
SELECT = (np.datetime64("1994-09-27"), np.datetime64("2015-12-31"))
OOS_FROM = np.datetime64("2016-01-01")
HALVES = ((np.datetime64("2016-01-01"), np.datetime64("2020-12-31")), (np.datetime64("2021-01-01"), None))
COST, COST_STRESS = 0.0010, 0.0020        # a round trip per event: 5 bps a side, stress 10
MIN_T, MIN_WELCH = 2.0, 2.0
YEAR = 252


def load_fomc() -> list[dict]:
    """Every FOMC row (date as datetime64[D], kind, projections or None), history first."""
    h = json.loads((COLLECT / "fomc_history.json").read_text(encoding="utf-8"))["fomc"]
    m = json.loads((COLLECT / "macro_calendar.json").read_text(encoding="utf-8"))["fomc"]
    rows = [{"date": np.datetime64(r["date"]), "kind": r["kind"], "projections": None} for r in h]
    rows += [{"date": np.datetime64(r["date"]), "kind": r["kind"], "projections": r.get("projections")} for r in m]
    return sorted(rows, key=lambda r: r["date"])


def window_returns(aopen: np.ndarray, aclose: np.ndarray) -> dict[str, np.ndarray]:
    """Each window's return ending on day i (NaN where it reaches before the data)."""
    T = len(aclose)
    out = {w: np.full(T, np.nan) for w in WINDOWS}
    out["W1"][1:] = aclose[1:] / aclose[:-1] - 1
    out["W2"][2:] = aclose[2:] / aclose[:-2] - 1
    out["W3"][1:] = aopen[1:] / aclose[:-1] - 1
    out["W4"] = aclose / aopen - 1
    return out


def event_index(dates: np.ndarray, days: list[np.datetime64]) -> tuple[np.ndarray, list[str]]:
    """Indices of the days that are sessions, and the days that are not (reported)."""
    pos = np.searchsorted(dates, np.array(days, dtype="datetime64[D]"))
    ok, missing = [], []
    for d, p in zip(days, pos):
        if p < len(dates) and dates[p] == d:
            ok.append(int(p))
        else:
            missing.append(str(d))
    return np.array(ok, int), missing


def others_mask(T: int, events: np.ndarray, window: str) -> np.ndarray:
    """Days whose window touches no event session (W2 covers the day and the one before)."""
    touched = np.zeros(T, bool)
    touched[events] = True
    if window == "W2":
        touched[np.minimum(events + 1, T - 1)] = True
    return ~touched


def tstat(x: np.ndarray) -> float:
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 1 and x.std(ddof=1) > 0 else float("nan")


def welch(a: np.ndarray, b: np.ndarray) -> float:
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    return float((a.mean() - b.mean()) / math.sqrt(va + vb))


def in_span(dates: np.ndarray, lo, hi) -> np.ndarray:
    m = dates >= lo
    return m if hi is None else m & (dates <= hi)


def window_stats(dates, rets, events, w, lo, hi, cost=COST) -> dict:
    r = rets[w]
    span = in_span(dates, lo, hi) & np.isfinite(r)
    ev = np.zeros(len(dates), bool)
    ev[events] = True
    e = r[span & ev]
    o = r[span & others_mask(len(dates), events, w) & ~ev]
    net = e - cost
    return {"events": int(len(e)), "mean": float(e.mean()), "median": float(np.median(e)),
            "share_pos": float((e > 0).mean()), "mean_net": float(net.mean()), "t_net": tstat(net),
            "others": int(len(o)), "others_mean": float(o.mean()), "welch": welch(e, o)}


def sleeve(dates, aopen, aclose, events, w, lo, hi, cost=COST) -> dict:
    """SPY held only in the window, cash at 0 % otherwise; the cost charged on the window's last day."""
    T = len(dates)
    d = np.zeros(T)
    inv = np.zeros(T, bool)
    rets = window_returns(aopen, aclose)
    for i in events:
        if w == "W2":
            if i < 2:
                continue
            d[i - 1] += aclose[i - 1] / aclose[i - 2] - 1
            d[i] += aclose[i] / aclose[i - 1] - 1
            inv[i - 1] = inv[i] = True
        elif np.isfinite(rets[w][i]):
            d[i] += rets[w][i]
            inv[i] = True
        d[i] -= cost
    span = in_span(dates, lo, hi)
    x = d[span]
    spy = (aclose[1:] / aclose[:-1] - 1)
    s = np.r_[np.nan, spy][span]
    s = s[np.isfinite(s)]

    def perf(r):
        v = np.cumprod(1 + r)
        years = len(r) / YEAR
        sd = r.std(ddof=1)
        return {"cagr": float(v[-1] ** (1 / years) - 1), "vol": float(sd * math.sqrt(YEAR)),
                "sharpe": float(r.mean() / sd * math.sqrt(YEAR)) if sd > 0 else None,
                "max_dd": float((1 - v / np.maximum.accumulate(v)).max())}
    return {"sleeve": perf(x), "spy": perf(s), "invested": float(inv[span].mean())}


def study(dates, aopen, aclose, fomc: list[dict]) -> dict:
    rets = window_returns(aopen, aclose)
    sched = [r for r in fomc if r["kind"] == "scheduled" and SELECT[0] <= r["date"] <= dates[-1]]
    events, missing = event_index(dates, [r["date"] for r in sched])
    windows = {w: {"select": window_stats(dates, rets, events, w, *SELECT),
                   "oos": window_stats(dates, rets, events, w, OOS_FROM, None),
                   "oos_stress": window_stats(dates, rets, events, w, OOS_FROM, None, COST_STRESS)} for w in WINDOWS}
    pick = max(WINDOWS, key=lambda w: windows[w]["select"]["welch"])
    o = windows[pick]["oos"]
    halves = [window_stats(dates, rets, events, pick, lo, hi) for lo, hi in HALVES]
    rules = [{"rule": f"mean event return after 10 bps above 0 with t at least {MIN_T:.1f}",
              "value": f"{o['mean_net']:+.3%}, t {o['t_net']:+.2f}", "pass": o["mean_net"] > 0 and o["t_net"] >= MIN_T},
             {"rule": f"Welch t of events against other days at least {MIN_WELCH:.1f}", "value": f"{o['welch']:+.2f}",
              "pass": o["welch"] >= MIN_WELCH},
             {"rule": "mean event return after 10 bps above 0 in 2016 to 2020 and from 2021",
              "value": f"{halves[0]['mean_net']:+.3%} and {halves[1]['mean_net']:+.3%}",
              "pass": halves[0]["mean_net"] > 0 and halves[1]["mean_net"] > 0}]
    # reported: projections (the SEP meetings: March, June, September, December from 2012; the calendar's flag from
    # 2017), each year, the unscheduled and conference call days out of sample (W1 and the pick)
    ev_dates = dates[events]
    r = rets[pick]
    oos_ev = events[ev_dates >= OOS_FROM]
    proj_flag = {str(x["date"]): x["projections"] for x in sched}
    proj = np.array([proj_flag[str(dates[i])] if proj_flag[str(dates[i])] is not None
                     else int(str(dates[i])[5:7]) in (3, 6, 9, 12) for i in oos_ev], bool)
    pr = {"with": {"events": int(proj.sum()), "mean": float(r[oos_ev[proj]].mean())},
          "without": {"events": int((~proj).sum()), "mean": float(r[oos_ev[~proj]].mean())}}
    years = []
    for y in sorted({str(dates[i])[:4] for i in oos_ev}):
        x = r[[i for i in oos_ev if str(dates[i])[:4] == y]]
        years.append({"year": y, "events": int(len(x)), "mean": float(x.mean()), "net": float(x.mean() - COST)})
    other = []
    for row in fomc:
        if row["kind"] in ("scheduled", "cancelled") or row["date"] < OOS_FROM:
            continue
        p = int(np.searchsorted(dates, row["date"]))
        if p >= len(dates):
            continue
        other.append({"date": str(row["date"]), "kind": row["kind"], "session": str(dates[p]),
                      "W1": float(rets["W1"][p]), pick: float(r[p])})
    stale = float(np.mean(np.isclose(aopen[oos_ev], aclose[oos_ev - 1], rtol=0, atol=1e-9)))
    return {"pass": all(x["pass"] for x in rules), "pick": pick, "rules": rules, "windows": windows,
            "halves": halves, "projections": pr, "years": years, "unscheduled": other,
            "sleeve": {"select": sleeve(dates, aopen, aclose, events, pick, *SELECT),
                       "oos": sleeve(dates, aopen, aclose, events, pick, OOS_FROM, None)},
            "not_sessions": missing, "stale_open_share_oos": stale, "data": [str(dates[0]), str(dates[-1])],
            "scheduled_events": int(len(events))}


def _p(x, f="{:+.3%}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    p = j["pick"]
    out = ["# FOMC drift: SPY around scheduled Fed announcements (result)", "",
           "Pre-registered in `results/fomc_drift_prereg.md`. Code: `python -m lab.experiments.fomc_drift`. SPY's daily "
           f"open and close from Yahoo ({j['data'][0]} to {j['data'][1]}), adjusted by AdjClose / Close; "
           f"{j['scheduled_events']} scheduled FOMC days from 1994-09-27 (`lab/collect/fomc_history.json` to 2016, "
           "`macro_calendar.json` from 2017). Costs 10 bps a round trip per event.", "",
           f"Pick (highest Welch t 1994-09-27 to 2015): **{p}**. Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "",
           "## The rules (out of sample from 2016, the pick)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    names = {"W1": "close t-1 to close t", "W2": "close t-2 to close t", "W3": "close t-1 to open t",
             "W4": "open t to close t"}
    for key, title in (("select", "Selection window 1994-09-27 to 2015 (picks the window)"),
                       ("oos", "Out of sample from 2016"), ("oos_stress", "Out of sample from 2016, 20 bps")):
        out += ["", f"## {title}", "", "| window | events | mean | median | share up | mean net | t net | "
                "other days | their mean | Welch t |", "|---|---|---|---|---|---|---|---|---|---|"]
        for w in WINDOWS:
            s = j["windows"][w][key]
            out.append(f"| {w} {names[w]}{' (pick)' if w == p else ''} | {s['events']} | {_p(s['mean'])} | "
                       f"{_p(s['median'])} | {s['share_pos']:.0%} | {_p(s['mean_net'])} | {_p(s['t_net'], '{:+.2f}')} | "
                       f"{s['others']} | {_p(s['others_mean'])} | {_p(s['welch'], '{:+.2f}')} |")
    h = j["halves"]
    out += ["", "## Out of sample halves (the pick)", "", "| half | events | mean | mean net | t net | Welch t |",
            "|---|---|---|---|---|---|"]
    out += [f"| {n} | {s['events']} | {_p(s['mean'])} | {_p(s['mean_net'])} | {_p(s['t_net'], '{:+.2f}')} | "
            f"{_p(s['welch'], '{:+.2f}')} |" for n, s in zip(("2016 to 2020", "2021 on"), h)]
    pr = j["projections"]
    out += ["", f"Meetings with projections: {pr['with']['events']} events, mean {_p(pr['with']['mean'])}; without: "
            f"{pr['without']['events']}, mean {_p(pr['without']['mean'])} (the pick, before costs).", "",
            "## Out of sample years (the pick)", "", "| year | events | mean | mean net |", "|---|---|---|---|"]
    out += [f"| {y['year']} | {y['events']} | {_p(y['mean'])} | {_p(y['net'])} |" for y in j["years"]]
    out += ["", "## Sleeve: SPY only in the pick's window, cash at 0 % otherwise", "",
            "| period | sleeve CAGR | vol | Sharpe | max DD | days invested | SPY CAGR | SPY Sharpe | SPY max DD |",
            "|---|---|---|---|---|---|---|---|---|"]
    for k, n in (("select", "1994-09-27 to 2015"), ("oos", "from 2016")):
        s = j["sleeve"][k]
        out.append(f"| {n} | {_p(s['sleeve']['cagr'], '{:+.2%}')} | {_p(s['sleeve']['vol'], '{:.1%}')} | "
                   f"{_p(s['sleeve']['sharpe'], '{:.2f}')} | {_p(s['sleeve']['max_dd'], '{:.1%}')} | "
                   f"{s['invested']:.1%} | {_p(s['spy']['cagr'], '{:+.2%}')} | {_p(s['spy']['sharpe'], '{:.2f}')} | "
                   f"{_p(s['spy']['max_dd'], '{:.1%}')} |")
    if j["unscheduled"]:
        out += ["", "Unscheduled meetings and calls from 2016 (reported, not judged): "
                + "; ".join(f"{u['date']} ({u['kind']}, session {u['session']}) W1 {_p(u['W1'], '{:+.2%}')}"
                            for u in j["unscheduled"]) + "."]
    if j["not_sessions"]:
        out += ["", "Scheduled days without a SPY session (left out): " + ", ".join(j["not_sessions"]) + "."]
    out += ["", f"Event days out of sample whose open equals the day before's close (a stale open): "
            f"{j['stale_open_share_oos']:.0%}.", "",
            "For a German retail investor SPY is not buyable; a UCITS S&P fund on Xetra closes at 17:30 CET, before "
            "the 14:00 New York statement, so a real version would hold a different window.", "",
            "Four trials (`hand:fomc_drift:*`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import overnight as on
    m.register(TRIALS)                                          # before any number
    s = on.parse_ohlc(on.load_csv("SPY", refresh=True))
    f = s["adj"] / s["close"]
    j = study(s["dates"], s["open"] * f, s["adj"], load_fomc())
    (RESULTS / "fomc_drift.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "fomc_drift.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
