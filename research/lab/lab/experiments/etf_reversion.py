"""ETF reversion: buying short dips in SPY and QQQ (results/etf_reversion_prereg.md).

Yahoo's daily open, high, low and close for SPY and QQQ (adjusted by the day's factor AdjClose / Close), four entries
(R1 2-day RSI below 10 above the 200-day average, R2 without it, R3 IBS below 0.2 above the 200-day average, R4 without
it), one exit (the first close above the 5-day average or the fifth close in the position), signals at the close and
orders at the next open, half the book per symbol, cash at 0 %. The rule with the highest Sharpe after 5 bps a side in
2000 to 2015 is judged from 2016 on three rules. Writes results/etf_reversion.json and .md and registers its four trials
before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.etf_reversion
"""

from __future__ import annotations

import json
import math
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/etf_reversion_prereg.md"
RULES = ("R1", "R2", "R3", "R4")
TRIALS = [{"id": f"hand:etf_reversion:{r}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for r in RULES]
SYMS = ("SPY", "QQQ")
YAHOO = ("https://query1.finance.yahoo.com/v8/finance/chart/{}?period1=725846400&period2={}"
         "&interval=1d&events=div%2Csplit")

# the pre-registered numbers
SELECT = (np.datetime64("2000-01-01"), np.datetime64("2015-12-31"))
OOS_FROM = np.datetime64("2016-01-01")
HALVES = ((np.datetime64("2016-01-01"), np.datetime64("2020-12-31")), (np.datetime64("2021-01-01"), None))
COST, COST_STRESS = 0.0005, 0.0010         # a side
RSI_MAX, IBS_MAX, TREND, EXIT_MA, MAX_CLOSES = 10.0, 0.2, 200, 5, 5
MIN_T = 2.0
YEAR = 252


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

def parse_yahoo(payload: dict) -> dict[str, np.ndarray]:
    """Yahoo's chart answer as adjusted open, high, low and close (the day's factor AdjClose / Close on all four)."""
    r = payload["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    adj = r["indicators"]["adjclose"][0]["adjclose"]
    rows = {}
    for t, o, h, lo, c, a in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], adj):
        if None in (o, h, lo, c, a) or min(o, h, lo, c, a) <= 0:
            continue
        f = a / c
        rows[datetime.fromtimestamp(t, timezone.utc).date().isoformat()] = (o * f, h * f, lo * f, a)
    d = sorted(rows)
    x = np.array([rows[k] for k in d])
    return {"dates": np.array(d, dtype="datetime64[D]"), "open": x[:, 0], "high": x[:, 1], "low": x[:, 2],
            "close": x[:, 3]}


def fetch(sym: str) -> dict[str, np.ndarray]:
    url = YAHOO.format(sym, int(datetime.now(timezone.utc).timestamp()))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return parse_yahoo(json.loads(r.read().decode("utf-8", "replace")))


def align(series: dict[str, dict]) -> tuple[np.ndarray, dict[str, dict]]:
    """The days every symbol has."""
    common = None
    for s in series.values():
        common = s["dates"] if common is None else np.intersect1d(common, s["dates"])
    out = {}
    for k, s in series.items():
        idx = np.searchsorted(s["dates"], common)
        out[k] = {f: v[idx] for f, v in s.items()}
    return common, out


# ---------------------------------------------------------------------------
# indicators and rules
# ---------------------------------------------------------------------------

def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.r_[0.0, x])
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def rsi(close: np.ndarray, n: int = 2) -> np.ndarray:
    """Wilder's RSI: the first average a simple mean of n changes, then (prev * (n - 1) + x) / n."""
    out = np.full(len(close), np.nan)
    d = np.diff(close)
    if len(d) < n:
        return out
    g, l = np.maximum(d, 0), np.maximum(-d, 0)
    ag, al = g[:n].mean(), l[:n].mean()
    for i in range(n, len(d) + 1):
        if i > n:
            ag = (ag * (n - 1) + g[i - 1]) / n
            al = (al * (n - 1) + l[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def ibs(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    rng = high - low
    return np.where(rng > 0, (close - low) / np.where(rng > 0, rng, 1.0), 0.5)


def signals(s: dict) -> dict[str, np.ndarray]:
    c = s["close"]
    up = c > sma(c, TREND)                         # False where the average is not defined yet
    r2 = rsi(c, 2) < RSI_MAX                       # NaN compares False
    ib = ibs(s["high"], s["low"], c) < IBS_MAX
    return {"R1": r2 & up, "R2": r2, "R3": ib & up, "R4": ib}


def simulate(s: dict, sig: np.ndarray, cost: float, at_close: bool = False) -> tuple[np.ndarray, np.ndarray, list]:
    """One symbol: the daily return of the position (after costs), the days held at a close, and the trades
    (entry index, exit index, net return, closes held). Next open: buy at open t+1 after a signal at close t; after
    the first close c in the position above its 5-day average, or the fifth close, sell at open c+1. At close: buy at
    the signal's close, sell at the exit close."""
    o, c = s["open"], s["close"]
    T = len(c)
    ma = sma(c, EXIT_MA)
    r = np.zeros(T)
    held = np.zeros(T, bool)
    trades = []
    t = 0
    while t < T - 1:
        if not sig[t]:
            t += 1
            continue
        e = t if at_close else t + 1              # at close: in from close t; next open: in from open t+1
        first = t + 1 if at_close else e          # the first close that can trigger the exit
        x, k = None, 0
        for cl in range(first, T):
            k += 1
            if c[cl] > ma[cl] or k >= MAX_CLOSES:
                x = cl
                break
        last = T - 1 if x is None else x
        if at_close:
            r[e + 1:last + 1] = c[e + 1:last + 1] / c[e:last] - 1
            r[e] -= cost
            held[e + 1:last + 1] = True
            if x is not None:
                r[x] -= cost
                trades.append((e, x, c[x] / c[e] - 1 - 2 * cost, k))
            t = last + 1
        else:
            r[e] = c[e] / o[e] - 1 - cost
            r[e + 1:last + 1] = c[e + 1:last + 1] / c[e:last] - 1
            held[e:last + 1] = True
            if x is not None and x + 1 < T:
                r[x + 1] += o[x + 1] / c[x] - 1 - cost
                trades.append((e, x + 1, o[x + 1] / o[e] - 1 - 2 * cost, k))
            t = last + 1                          # a new signal from the exit close's next day on
    return r, held, trades


# ---------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------

def in_span(dates: np.ndarray, lo, hi) -> np.ndarray:
    m = dates >= lo
    return m if hi is None else m & (dates <= hi)


def perf(r: np.ndarray) -> dict:
    if len(r) < 2:
        return {"cagr": None, "vol": None, "sharpe": None, "max_dd": None, "total": None}
    v = np.cumprod(1 + r)
    sd = r.std(ddof=1)
    return {"cagr": float(v[-1] ** (YEAR / len(r)) - 1), "vol": float(sd * math.sqrt(YEAR)),
            "sharpe": float(r.mean() / sd * math.sqrt(YEAR)) if sd > 0 else None,
            "max_dd": float((1 - v / np.maximum.accumulate(v)).max()), "total": float(v[-1] - 1)}


def trade_stats(tr: list) -> dict:
    x = np.array([t[2] for t in tr])
    if len(x) == 0:
        return {"trades": 0, "mean": None, "median": None, "hit": None, "t": None, "closes": None}
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return {"trades": int(len(x)), "mean": float(x.mean()), "median": float(np.median(x)), "hit": float((x > 0).mean()),
            "t": float(x.mean() / (sd / math.sqrt(len(x)))) if sd > 0 else None,
            "closes": float(np.mean([t[3] for t in tr]))}


def book(dates, data, rule, cost, at_close=False, syms=SYMS) -> dict:
    legs = {s: simulate(data[s], signals(data[s])[rule], cost, at_close) for s in syms}
    r = sum(legs[s][0] for s in syms) / len(syms)
    held = np.mean([legs[s][1] for s in syms], axis=0)
    trades = [(s, *t) for s in syms for t in legs[s][2]]
    return {"r": r, "held": held, "trades": trades, "legs": legs}


def hold_returns(data, syms=SYMS) -> np.ndarray:
    out = []
    for s in syms:
        c = data[s]["close"]
        out.append(np.r_[0.0, c[1:] / c[:-1] - 1])
    return sum(out) / len(out)


def period(dates, b, lo, hi, bh) -> dict:
    m = in_span(dates, lo, hi)
    m[0] = False                                   # the first day has no return
    tr = [t for t in b["trades"] if m[t[1]]]
    return {**perf(b["r"][m]), "invested": float(b["held"][m].mean()), **trade_stats([t[1:] for t in tr]),
            "hold": perf(bh[m])}


def study(dates, data) -> dict:
    bh = hold_returns(data)
    books = {r: book(dates, data, r, COST) for r in RULES}
    rules = {r: {"select": period(dates, books[r], *SELECT, bh), "oos": period(dates, books[r], OOS_FROM, None, bh)}
             for r in RULES}
    pick = max(RULES, key=lambda r: -1e9 if rules[r]["select"]["sharpe"] is None else rules[r]["select"]["sharpe"])
    b = books[pick]
    o = rules[pick]["oos"]
    halves = [period(dates, b, lo, hi, bh) for lo, hi in HALVES]
    checks = [{"rule": f"mean trade after 5 bps a side above 0 with t at least {MIN_T:.1f}",
               "value": f"{_p(o['mean'])}, t {_p(o['t'], '{:+.2f}')} over {o['trades']} trades",
               "pass": bool(o["mean"] is not None and o["mean"] > 0 and o["t"] is not None and o["t"] >= MIN_T)},
              {"rule": "Sharpe at least that of SPY and QQQ half and half",
               "value": f"{_p(o['sharpe'], '{:.2f}')} against {_p(o['hold']['sharpe'], '{:.2f}')}",
               "pass": bool(o["sharpe"] is not None and o["sharpe"] >= o["hold"]["sharpe"])},
              {"rule": "return after costs above 0 in 2016 to 2020 and from 2021",
               "value": f"{_p(halves[0]['total'], '{:+.1%}')} and {_p(halves[1]['total'], '{:+.1%}')}",
               "pass": bool(halves[0]["total"] is not None and halves[0]["total"] > 0
                            and halves[1]["total"] is not None and halves[1]["total"] > 0)}]
    stress = period(dates, book(dates, data, pick, COST_STRESS), OOS_FROM, None, bh)
    close = {k: period(dates, book(dates, data, pick, COST, at_close=True), lo, hi, bh)
             for k, (lo, hi) in (("select", SELECT), ("oos", (OOS_FROM, None)))}
    single = {}
    for s in SYMS:
        bs = book(dates, data, pick, COST, syms=(s,))
        hs = hold_returns(data, (s,))
        m = in_span(dates, OOS_FROM, None)
        hd = bs["held"][m] > 0
        single[s] = {**period(dates, bs, OOS_FROM, None, hs),
                     "per_held_day": float(bs["r"][m][hd].mean()) if hd.any() else None,
                     "hold_mean_day": float(hs[m].mean())}
    years = []
    for y in range(int(str(OOS_FROM)[:4]), int(str(dates[-1])[:4]) + 1):
        m = in_span(dates, np.datetime64(f"{y}-01-01"), np.datetime64(f"{y}-12-31"))
        years.append({"year": y, "book": float(np.prod(1 + b["r"][m]) - 1), "hold": float(np.prod(1 + bh[m]) - 1),
                      "trades": sum(1 for t in b["trades"] if m[t[1]])})
    return {"pass": all(c["pass"] for c in checks), "pick": pick, "checks": checks, "rules": rules, "halves": halves,
            "stress": stress, "at_close": close, "single": single, "years": years,
            "data": [str(dates[0]), str(dates[-1])], "days": int(len(dates))}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def _p(x, f="{:+.3%}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


NAMES = {"R1": "RSI2 < 10, above 200d", "R2": "RSI2 < 10", "R3": "IBS < 0.2, above 200d", "R4": "IBS < 0.2"}


def _row(name, s) -> str:
    return (f"| {name} | {s['trades']} | {_p(s['mean'])} | {_p(s['median'])} | {_p(s['hit'], '{:.0%}')} | "
            f"{_p(s['t'], '{:+.2f}')} | {_p(s['closes'], '{:.1f}')} | {_p(s['cagr'], '{:+.2%}')} | "
            f"{_p(s['vol'], '{:.1%}')} | {_p(s['sharpe'], '{:.2f}')} | {_p(s['max_dd'], '{:.1%}')} | "
            f"{s['invested']:.0%} | {_p(s['hold']['sharpe'], '{:.2f}')} |")


HEAD = ("| rule | trades | mean trade | median | hit | t | closes held | CAGR | vol | Sharpe | max DD | invested | "
        "hold Sharpe |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def markdown(j: dict) -> str:
    p = j["pick"]
    out = ["# ETF reversion: buying short dips in SPY and QQQ (result)", "",
           "Pre-registered in `results/etf_reversion_prereg.md`. Code: `python -m lab.experiments.etf_reversion`. "
           f"Yahoo's daily open, high, low and close for SPY and QQQ ({j['data'][0]} to {j['data'][1]}, the days both "
           "have), adjusted by AdjClose / Close. Signals at the close, orders at the next open, half the book per "
           "symbol, cash at 0 %, 5 bps a side. Exit: the first close above the 5-day average or the fifth close.", "",
           f"Pick (highest Sharpe 2000 to 2015): **{p}** ({NAMES[p]}). Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.",
           "", "## The rules (out of sample from 2016, the pick)", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {c['rule']} | {c['value']} | {'yes' if c['pass'] else 'no'} |" for c in j["checks"]]
    for key, title in (("select", "Selection window 2000 to 2015 (picks the rule)"), ("oos", "Out of sample from 2016")):
        out += ["", f"## {title}", "", HEAD]
        out += [_row(f"{r} {NAMES[r]}{' (pick)' if r == p else ''}", j["rules"][r][key]) for r in RULES]
    out += ["", "## The pick, reruns", "", HEAD]
    out += [_row(n, s) for n, s in (("2016 to 2020", j["halves"][0]), ("from 2021", j["halves"][1]),
                                    ("from 2016, 10 bps a side", j["stress"]),
                                    ("2000 to 2015, filled at the close (best case)", j["at_close"]["select"]),
                                    ("from 2016, filled at the close (best case)", j["at_close"]["oos"]))]
    out += [_row(f"{s} alone from 2016", j["single"][s]) for s in SYMS]
    out += ["", "Return per day held from 2016 against the mean day of holding: "
            + "; ".join(f"{s} {_p(j['single'][s]['per_held_day'])} against {_p(j['single'][s]['hold_mean_day'])}"
                        for s in SYMS) + ".", "",
            "## Out of sample years (the pick)", "", "| year | trades | book | SPY and QQQ half and half |",
            "|---|---|---|---|"]
    out += [f"| {y['year']} | {y['trades']} | {_p(y['book'], '{:+.1%}')} | {_p(y['hold'], '{:+.1%}')} |"
            for y in j["years"]]
    out += ["", "For a German retail investor SPY and QQQ are not buyable (PRIIPs); a version would need UCITS twins or "
            "single shares.", "", "Four trials (`hand:etf_reversion:*`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    m.register(TRIALS)                                          # before any number
    dates, data = align({s: fetch(s) for s in SYMS})
    j = study(dates, data)
    (RESULTS / "etf_reversion.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "etf_reversion.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
