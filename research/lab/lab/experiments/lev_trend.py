"""Leverage above the 200-day average: the S&P 500 twice, or cash (results/lev_trend_prereg.md).

A 2x daily reset fund made from SPY (financed at DFF + 0.50 %, 0.60 % fee) while ^GSPC closes above its 200-day average,
cash at DFF - 0.10 % below it, filled a full session after the signal, 10 bps a switch. One trial, judged from 1994 on
four rules against SPY held. Writes results/lev_trend.json and .md and registers its trial before the numbers. Reads no
key, trades nothing.

  python -m lab.experiments.lev_trend
"""

from __future__ import annotations

import json
import math
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .dividend_month import TAX, perf, taxed_yearly
from .etf_reversion import sma

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/lev_trend_prereg.md"
TRIALS = [{"id": "hand:lev_trend:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{}?period1=0&period2={}&interval=1d"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF"

# the pre-registered numbers
JUDGED_FROM = np.datetime64("1994-01")
NEW_FROM = np.datetime64("2016-01")
SSO_FROM = np.datetime64("2007-01")
OLD = (np.datetime64("1971-01"), np.datetime64("1994-01"))
TREND, LEV, SPREAD, FEE, CASH_FEE = 200, 2.0, 0.0050, 0.0060, 0.0010
COST, COST_STRESS = 0.0010, 0.0020                           # of the book at a switch, both orders
MIN_T = 2.0
YEAR = 252


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

def _get(url: str, agent: dict | None = None) -> str:
    req = urllib.request.Request(url, headers=agent or {})       # FRED leaves a browser's name unanswered
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def parse_yahoo(payload: dict) -> tuple[np.ndarray, np.ndarray]:
    """(days, adjusted closes) of Yahoo's chart answer; a day without a price is left out."""
    r = payload["chart"]["result"][0]
    adj = r["indicators"]["adjclose"][0]["adjclose"]
    by = {datetime.fromtimestamp(t, timezone.utc).date().isoformat(): a
          for t, a in zip(r["timestamp"], adj) if a is not None and a > 0}
    d = sorted(by)
    return np.array(d, dtype="datetime64[D]"), np.array([by[k] for k in d], float)


def parse_fred(text: str) -> tuple[np.ndarray, np.ndarray]:
    rows = [x.split(",") for x in text.strip().splitlines()[1:]]
    rows = [x for x in rows if x[1] not in ("", ".")]
    return np.array([x[0] for x in rows], dtype="datetime64[D]"), np.array([float(x[1]) for x in rows]) / 100


def fetch(sym: str) -> tuple[np.ndarray, np.ndarray]:
    return parse_yahoo(json.loads(_get(YAHOO.format(sym, int(datetime.now(timezone.utc).timestamp())),
                                         {"User-Agent": "Mozilla/5.0"})))


# ---------------------------------------------------------------------------
# the parts
# ---------------------------------------------------------------------------

def returns(px: np.ndarray) -> np.ndarray:
    return np.r_[0.0, px[1:] / px[:-1] - 1]


def interest(dates: np.ndarray, rate: tuple[np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(DFF earned since the last session, the same days' share of a year of 360), at the rate of the last session."""
    days = np.r_[0, np.diff(dates).astype(int)] / 360
    k = np.searchsorted(rate[0], dates, side="right") - 1
    known = rate[1][np.maximum(k, 0)]
    return np.r_[0.0, known[:-1]] * days, days


def fund(r: np.ndarray, rf: np.ndarray, days: np.ndarray) -> np.ndarray:
    """The 2x daily reset fund's return: twice the day, less interest on the borrowed half, less the fee."""
    return LEV * r - (LEV - 1) * (rf + SPREAD * days) - FEE / YEAR


def signal(dates: np.ndarray, index: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """For each session: the index closed above its 200-day average that day (the last index day up to it)."""
    on = index[1] > sma(index[1], TREND)                       # False where the average is not defined yet
    k = np.searchsorted(index[0], dates, side="right") - 1
    return np.where(k >= 0, on[np.maximum(k, 0)], False)


def book(on: np.ndarray, up: np.ndarray, cash: np.ndarray, cost: float, lag: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """(daily returns, held): read at the close of t, filled at the close of t + lag, so it earns from t + lag + 1 on.
    A switch costs its share of the book on the first session after the fill."""
    held = np.r_[np.zeros(lag + 1, bool), on[:-(lag + 1)]]
    sw = np.r_[False, held[1:] != held[:-1]]
    return (1 + np.where(held, up, cash)) * (1 - cost * sw) - 1, held


def monthly(r: np.ndarray, month: np.ndarray) -> np.ndarray:
    at = np.nonzero(np.r_[True, month[1:] != month[:-1]])[0]
    return np.multiply.reduceat(1 + r, at) - 1


def alpha(y: np.ndarray, x: np.ndarray) -> dict:
    """y on x by least squares: the intercept (a month), its t statistic and the slope."""
    X = np.c_[np.ones(len(x)), x]
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    se = math.sqrt((e @ e) / (len(y) - 2) * np.linalg.inv(X.T @ X)[0, 0])
    return {"mean": float(b[0]), "t": float(b[0] / se) if se > 1e-15 else None, "beta": float(b[1]), "n": len(y)}


def after_tax(r: np.ndarray, held: np.ndarray) -> float:
    """End value of 1 when every switch realises the gain or loss since the last one."""
    at = np.nonzero(np.r_[True, held[1:] != held[:-1]])[0]
    return taxed_yearly(np.multiply.reduceat(1 + r, at) - 1)


# ---------------------------------------------------------------------------
# study
# ---------------------------------------------------------------------------

def span(dates, rf, d, held, s, lo, hi=None) -> dict:
    m = dates.astype("datetime64[M]")
    k = (m >= lo) & (True if hi is None else m < hi)
    m, rf, d, held, s = m[k], rf[k], d[k], held[k], s[k]
    D, S, F = monthly(d, m), monthly(s, m), monthly(rf, m)
    out = {"from": str(m[0]), "to": str(m[-1]), "alpha": alpha(D - F, S - F)}
    for name, r, mo in (("D", d, D), ("SPY", s, S)):
        p = perf(r)
        x = r - rf
        p["sharpe"] = float(x.mean() / x.std(ddof=1) * math.sqrt(YEAR))
        out[name] = {**p, "worst_day": float(r.min()), "worst_month": float(mo.min())}
    y = len(d) / YEAR
    out.update(switches=float((held[1:] != held[:-1]).sum() / y), invested=float(held.mean()))
    return out


def study(spy, index, rate, sso) -> dict:
    dates, px = spy
    full = np.nonzero(np.diff(dates.astype("datetime64[M]")).astype(int))[0][-1] + 1   # the running month is left out
    dates, px = dates[:full], px[:full]
    r = returns(px)
    rf, days = interest(dates, rate)
    up, cash, on = fund(r, rf, days), rf - CASH_FEE / YEAR, signal(dates, index)
    d, held = book(on, up, cash, COST)
    cut = lambda x, h=held, lo=JUDGED_FROM, hi=None: span(dates, rf, x, h, r, lo, hi)
    j, old, new = cut(d), cut(d, hi=NEW_FROM), cut(d, lo=NEW_FROM)
    d0, h0 = book(on, up, cash, COST, lag=0)
    always = np.ones(len(r), bool)
    alt = {"20 bps a switch": cut(book(on, up, cash, COST_STRESS)[0]), "filled at the signal's close": cut(d0, h0),
           "cash at 0 %": cut(book(on, up, 0 * cash, COST)[0]), "2x fund always held": cut(up, always),
           "SPY above the average, cash below": cut(book(on, r, cash, COST)[0])}

    both, a, b = np.intersect1d(dates, sso[0], return_indices=True)      # the real fund
    real = returns(sso[1][b])
    ok = both.astype("datetime64[M]") >= SSO_FROM
    rs, hs = book(on[a], real, cash[a], COST)
    f_real, f_made = perf(real[ok]), perf(up[a][ok])
    check = {"SSO": f_real["cagr"], "made": f_made["cagr"], "corr": float(np.corrcoef(real[ok], up[a][ok])[0, 1]),
             "rule": span(both, rf[a], rs, hs, r[a], SSO_FROM), "rule_made": cut(d, lo=SSO_FROM)}

    gi, gr = index[0], returns(index[1])                                  # before SPY, without dividends
    grf, gdays = interest(gi, rate)
    gd, gh = book(signal(gi, index), fund(gr, grf, gdays), grf - CASH_FEE / YEAR, COST)
    before = span(gi, grf, gd, gh, gr, *OLD)

    k = dates.astype("datetime64[M]") >= JUDGED_FROM
    yr = dates[k].astype("datetime64[Y]")
    years = [{"year": str(y), "D": float(np.prod(1 + d[k][yr == y]) - 1), "SPY": float(np.prod(1 + r[k][yr == y]) - 1),
              "invested": float(held[k][yr == y].mean())} for y in np.unique(yr)]
    n = k.sum() / YEAR
    end = float(np.prod(1 + r[k]))
    tax = {"D": after_tax(d[k], held[k]) ** (1 / n) - 1, "SPY": (end - TAX * max(end - 1, 0)) ** (1 / n) - 1}
    rules = [{"rule": f"alpha over SPY a month above 0 with t at least {MIN_T:.1f}",
              "value": f"{j['alpha']['mean']:+.2%}, t {j['alpha']['t']:+.2f} over {j['alpha']['n']} months",
              "pass": j["alpha"]["mean"] > 0 and j["alpha"]["t"] >= MIN_T},
             {"rule": "CAGR above SPY's, 1994 to 2015 and from 2016",
              "value": "; ".join(f"{s['D']['cagr']:.1%} against {s['SPY']['cagr']:.1%}" for s in (old, new)),
              "pass": all(s["D"]["cagr"] > s["SPY"]["cagr"] for s in (old, new))},
             {"rule": "Sharpe at least SPY's, judged span and from 2016",
              "value": "; ".join(f"{s['D']['sharpe']:.2f} against {s['SPY']['sharpe']:.2f}" for s in (j, new)),
              "pass": all(s["D"]["sharpe"] >= s["SPY"]["sharpe"] for s in (j, new))},
             {"rule": "maximum drawdown at most SPY's",
              "value": f"{j['D']['max_dd']:.1%} against {j['SPY']['max_dd']:.1%}",
              "pass": j["D"]["max_dd"] <= j["SPY"]["max_dd"]}]
    return {"pass": all(x["pass"] for x in rules), "rules": rules, "judged": j, "old": old, "new": new, "alt": alt,
            "alt_new": {"2x fund always held": cut(up, always, NEW_FROM),
                        "SPY above the average, cash below": cut(book(on, r, cash, COST)[0], lo=NEW_FROM)},
            "check": check, "before": before, "years": years, "after_tax": tax, "data": [str(dates[0]), str(dates[-1])]}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def _row(name: str, s: dict, key: str = "D") -> str:
    p, a = s[key], s["alpha"]
    al = f"{a['mean']:+.2%} (t {a['t']:+.2f})" if key == "D" and a["t"] is not None else ""
    return (f"| {name} | {p['cagr']:+.2%} | {p['vol']:.1%} | {p['sharpe']:.2f} | {p['max_dd']:.1%} | {p['worst_day']:+.1%} | "
            f"{p['worst_month']:+.1%} | {al} |")


def markdown(j: dict) -> str:
    head = ["| book | CAGR | vol | Sharpe | max DD | worst day | worst month | alpha a month |", "|---|" + "---|" * 7]
    s = j["judged"]
    out = ["# Leverage above the 200-day average: the S&P 500 twice, or cash (result)", "",
           f"Pre-registered in `results/lev_trend_prereg.md`. Code: `python -m lab.experiments.lev_trend`. SPY {j['data'][0]} "
           f"to {j['data'][1]}. D: a 2x daily reset fund made from SPY while ^GSPC is above its 200-day average, cash below, "
           "filled a session after the signal, 10 bps a switch. Sharpe and alpha are over the federal funds rate.", "",
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "", "## The rules", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The books", "", *head]
    for x in (s, j["old"], j["new"]):
        out += [_row(f"D, {x['from']} to {x['to']}", x), _row(f"SPY, {x['from']} to {x['to']}", x, "SPY")]
    out += ["", f"D switched {s['switches']:.1f} times a year and was in the fund {s['invested']:.0%} of the time "
            f"({j['new']['switches']:.1f} and {j['new']['invested']:.0%} from 2016); beta to SPY {s['alpha']['beta']:.2f}.", "",
            f"## Reruns, {s['from']} to {s['to']} (not judged)", "", *head]
    out += [_row(k, v) for k, v in j["alt"].items()] + [_row(f"{k}, from 2016", v) for k, v in j["alt_new"].items()]
    c = j["check"]
    out += ["", f"## The real fund, {c['rule']['from']} to {c['rule']['to']}", "", *head, _row("D with SSO", c["rule"]),
            _row("D with the made fund", c["rule_made"]), _row("SPY", c["rule"], "SPY"), "",
            f"Held all the time SSO made {c['SSO']:+.2%} a year and the made fund {c['made']:+.2%} (daily correlation "
            f"{c['corr']:.4f}).", "", f"## Before SPY, {j['before']['from']} to {j['before']['to']} (^GSPC without dividends)", "",
            *head, _row("D", j["before"]), _row("^GSPC", j["before"], "SPY"), ""]
    t = j["after_tax"]
    out += [f"After tax, roughly (26.375 %): D {t['D']:+.2%} a year taxed at every switch, SPY {t['SPY']:+.2%} taxed once at "
            "the end (no partial exemption for either).", "", "## Years", "", "| year | D | SPY | in the fund |", "|---|---|---|---|"]
    out += [f"| {y['year']} | {y['D']:+.1%} | {y['SPY']:+.1%} | {y['invested']:.0%} |" for y in j["years"]]
    out += ["", "One trial (`hand:lev_trend:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    m.register(TRIALS)                                          # before any number
    j = study(fetch("SPY"), fetch("%5EGSPC"), parse_fred(_get(FRED)), fetch("SSO"))
    (RESULTS / "lev_trend.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "lev_trend.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
