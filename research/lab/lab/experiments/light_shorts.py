"""Lightly shorted stocks: S&P 500 members few bet against (results/light_shorts_prereg.md).

FINRA's daily short sale volume files (FNSQ and FNYX) on M9's point-in-time S&P 500 set. Decided on the session before
each month's last one, filled at the month's last close, held to the next: D holds at equal weight the tenth of the
members with the lowest share of volume sold short over the last five sessions, A every member found, 5 bps a side in
both. One trial, judged from 2010 on three rules. Writes results/light_shorts.json and .md and registers its trial
before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.light_shorts [--fetch]     (--fetch: only the files, into PYTHIA_FINRA_DATA)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .dividend_month import TAX, _mt, mean_t, month_ends, perf, taxed_yearly
from .long_reversal import LOSS, ended, equal, last_closes, with_loss
from .split_drift import run

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/light_shorts_prereg.md"
TRIALS = [{"id": "hand:light_shorts:D", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
URL = "https://cdn.finra.org/equity/regsho/daily/{}shvol{}.txt"
FILES = ("FNSQ", "FNYX")
AGENT = {"User-Agent": "data-script/1.0"}                     # FINRA refuses urllib's default name, not scripts

# the pre-registered numbers
PANEL_FROM = np.datetime64("2009-08-03")                      # the first file
JUDGED_FROM = np.datetime64("2010-01")
SECOND_HALF = np.datetime64("2018-01")
DAYS, TENTH = 5, 10
SHARE_MIN, SHARE_MAX = 0.05, 1.0                              # of the name's whole volume, or it is another company
COST, COST_STRESS = 0.0005, 0.0010
MIN_T = 2.0
MAX_GONE = 0.02                                               # more days without files than this is a fault, not a gap

# today's ticker: the older ones in order, each with the last day it can have been this company's
_OLD = """AABA YHOO 2017-06-30|ANDV TSO 2017-08-15|AON AOC 2012-12-31|ATGE DV 2017-06-30|BALL BLL 2022-05-31
BBWI LTD 2014-01-31 LB 2021-08-15|BEAM FO 2011-10-15|BTUUQ BTU 2017-04-30|CBRE CBG 2018-03-31|CTRA COG 2021-10-15
DOC HCP 2019-11-15 PEAK 2024-03-05|DXC CSC 2017-04-05|EA ERTS 2011-12-31|EKDKQ EK 2012-01-31|FOXA NWSA 2013-07-01
GEN SYMC 2019-11-10 NLOK 2022-11-10|GHC WPO 2013-12-05|GL TMK 2019-08-15|GOOGL GOOG 2014-04-02|HSH SLE 2012-07-05
HWM AA 2016-10-31 ARNC 2020-03-31|J JEC 2019-12-15|KDP DPS 2018-07-10|LHX HRS 2019-07-05|LIN PX 2018-10-31
LUMN CTL 2020-09-20|MDLZ KFT 2012-10-05|MRSH MMC 2026-12-31|MSI MOT 2011-01-05|NEE FPL 2010-12-31|RSHCQ RSH 2015-02-28
RTX UTX 2020-04-05|RVTY PKI 2023-05-20|SPGI MHP 2013-05-20 MHFI 2016-04-30|SUNEQ WFR 2013-06-05 SUNE 2016-04-30
TGNA GCI 2015-06-29|TMUS PCS 2013-05-01|TPR COH 2017-11-05|VIAV JDSU 2015-08-05|VTRS MYL 2020-11-20|WBA WAG 2015-01-05
WELL HCN 2018-02-28|WFM WFMI 2012-12-31|WM WMI 2009-12-31|WYND WYN 2018-06-05|ZBH ZMH 2015-06-30|BKNG PCLN 2018-02-28
COR ABC 2023-08-31|LDOS SAI 2013-10-05|ELV WLP 2014-12-05 ANTM 2022-06-30|GAP GPS 2024-08-25|TT IR 2020-03-02
ANRZQ ANR 2015-08-31|TFC BBT 2019-12-10|WBD DISCA 2022-04-11|APTV DLPH 2017-12-05|BFH ADS 2022-04-05
BKR BHI 2017-07-05 BHGE 2019-10-20|CPRI KORS 2019-01-05|ES NU 2015-02-20|JEF LUK 2018-05-24|META FB 2022-06-09
UAA UA 2016-12-07|FBIN FBHS 2022-12-20|DD DWDP 2019-06-03|EG RE 2023-07-12|CPAY FLT 2024-03-26|DINO HFC 2022-03-16
WTW WSH 2016-01-05 WLTW 2022-01-11|DAY CDAY 2024-02-01|FISV FI 2025-12-31|BNY BK 2026-12-31|VMRK EQR 2026-12-31
SKYD CBS 2019-12-05 VIAC 2022-02-17 PARA 2025-08-08 PSKY 2026-12-31"""
OLD = {w[0]: [(w[i], np.datetime64(w[i + 1])) for i in range(1, len(w), 2)]
       for w in (x.split() for x in re.split(r"[|\n]", _OLD))}


# ---------------------------------------------------------------------------
# names and files
# ---------------------------------------------------------------------------

def base(name: str) -> str:
    """The set's name without the month a dead one ended."""
    return re.sub(r"-\d{6}$", "", name)


def tickers(name: str, day=None) -> list[str]:
    """The tickers to try for a name on a day (all of them without a day): the old ones still possible, then its own."""
    b = base(name)
    return [s for s, last in OLD.get(b, []) if day is None or day <= last] + [b]


def key(symbol: str) -> str:
    """One spelling for share classes: BRK.B, BRK/B and BRK-B."""
    return symbol.replace("/", "-").replace(".", "-")


def parse(text: str, col: dict[str, int]) -> np.ndarray:
    """(tickers, 2): shares sold short and all shares of one file: date, ticker, short, (exempt, from 2011-03,)
    total, market. The header is skipped by its first field; FNSQ of 2010-11-22 has none."""
    out = np.zeros((len(col), 2))
    for x in text.splitlines():
        f = x.split("|")
        if len(f) in (5, 6) and f[0].isdigit() and (j := col.get(key(f[1]))) is not None:
            out[j] += float(f[2]), float(f[-2])
    return out


def _get(url: str, tries: int = 4) -> str | None:
    """The file, or None where FINRA has none (it answers 403)."""
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            err = e
        except OSError as e:
            err = e
        time.sleep(2 ** k)
    raise err


def fetch(days: np.ndarray, symbols: list[str], get=_get) -> np.ndarray:
    """(days, tickers, 2) summed over both files; a day without both files stays NaN."""
    col = {s: j for j, s in enumerate(symbols)}

    def one(d):
        t = [get(URL.format(f, str(d).replace("-", ""))) for f in FILES]
        return np.full((len(col), 2), np.nan) if None in t else sum(parse(x, col) for x in t)

    out = np.empty((len(days), len(col), 2))
    with ThreadPoolExecutor(4) as pool:
        for i, x in enumerate(pool.map(one, days)):
            out[i] = x
    gone = int(np.isnan(out[:, 0, 0]).sum())
    if gone > MAX_GONE * len(days):
        raise RuntimeError(f"{gone} of {len(days)} days without both files: refused, not missing")
    return out


def short_volume(days: np.ndarray, symbols: list[str]) -> np.ndarray:
    """The same through one small file in PYTHIA_FINRA_DATA, so a second run asks FINRA for nothing."""
    p = Path(os.environ.get("PYTHIA_FINRA_DATA", ".")) / "finra_short_volume.npz"
    if p.exists():
        z = np.load(p)
        if np.array_equal(z["days"], days) and z["symbols"].tolist() == symbols:
            return z["v"]
    v = fetch(days, symbols)
    np.savez_compressed(p, days=days, symbols=np.array(symbols), v=v)
    return v


def shares(frame, days: np.ndarray, names: list[str]) -> np.ndarray:
    """(days, N) shares traded as on the day, from (date, ticker, volume, stock_splits, source): Yahoo's volumes carry
    every later split and are put back."""
    import polars as pl
    col = {s: j for j, s in enumerate(names)}
    out, yahoo = np.full((len(days), len(names)), np.nan), np.zeros((len(days), len(names)), bool)
    d = frame.filter(pl.col("ticker").is_in(names))
    at = d["date"].to_numpy().astype("datetime64[D]")
    i = np.searchsorted(days, at)
    ok = (i < len(days)) & (days[np.minimum(i, len(days) - 1)] == at)
    d, i = d.filter(pl.Series(ok)), i[ok]
    j = np.array([col[s] for s in d["ticker"].to_list()], int)
    out[i, j], yahoo[i, j] = d["volume"].to_numpy(), (d["source"] == "yahoo").to_numpy()
    s = frame.filter((pl.col("stock_splits") > 0) & (pl.col("stock_splits") != 1) & (pl.col("source") == "yahoo")
                     & pl.col("ticker").is_in(names))
    for when, t, r in zip(s["date"].to_numpy().astype("datetime64[D]"), s["ticker"].to_list(), s["stock_splits"].to_list()):
        k = (days < when) & yahoo[:, col[t]]
        out[k, col[t]] /= r
    return np.where(out > 0, out, np.nan)


def signal(names: list[str], day, sv: np.ndarray, vol: np.ndarray, col: dict[str, int]) -> np.ndarray:
    """(N,) the share sold short over the window's days (sv: days, tickers, 2; vol: days, N), NaN without a match."""
    got = np.isfinite(sv[:, 0, 0])
    out = np.full(len(names), np.nan)
    if not got.any():
        return out
    s, v = sv[got].sum(axis=0), vol[got].sum(axis=0)
    for j, n in enumerate(names):
        cand = tickers(n, day)
        for c in cand if np.isfinite(v[j]) else cand[-1:]:
            short, total = s[col[key(c)]]
            if total > 0 and (not np.isfinite(v[j]) or SHARE_MIN <= total / v[j] <= SHARE_MAX):
                out[j] = short / total
                break
    return out


def groups(P, sig: np.ndarray, t: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """(lightly shorted, every name found, heavily shorted) as indices and the members, at the close of t - 1."""
    d = t - 1
    m = P.member[d] & P.alive[d - DAYS + 1:d + 1].all(axis=0)
    al = np.nonzero(m & np.isfinite(sig))[0]
    by = al[np.argsort(sig[al], kind="stable")]
    k = len(al) // TENTH
    return by[:k], al, by[len(by) - k:], int(m.sum())


# ---------------------------------------------------------------------------
# study
# ---------------------------------------------------------------------------

def decisions(dates: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(the fills: each month's last session with five before it, (months, 5) the sessions each decision reads)."""
    ends = month_ends(dates)
    ends = ends[ends >= DAYS]
    return ends, ends[:-1, None] - np.arange(DAYS, 0, -1)


def study(raw_panel, raw: np.ndarray, sig: np.ndarray) -> dict:
    """sig: (months, N), one row for every fill but the last."""
    P = with_loss(raw_panel, *ended(raw_panel, raw), LOSS)
    ends, _ = decisions(P.dates)
    lo_, al_, hi_, n_mem = zip(*(groups(P, s, t) for s, t in zip(sig, ends[:-1])))
    hold = P.dates[ends[:-1]].astype("datetime64[M]") + np.timedelta64(1, "M")
    WD, WA, WW = ([equal(i, P.N) for i in g] for g in (lo_, al_, hi_))
    D, A = run(P, WD, ends, COST), run(P, WA, ends, COST)
    D0, A0, W0 = (run(P, w, ends, 0.0) for w in (WD, WA, WW))
    D2, A2 = run(P, WD, ends, COST_STRESS), run(P, WA, ends, COST_STRESS)
    DL = run(P, WD, np.minimum(ends + 1, P.T - 1), COST)
    spy = P.spy[ends[0] + 1:ends[-1] + 1] / P.spy[ends[0]:ends[-1]] - 1
    spy_m = P.spy[ends[1:]] / P.spy[ends[:-1]] - 1
    day_m = P.dates[ends[0] + 1:ends[-1] + 1].astype("datetime64[M]")
    part, moves = np.zeros((len(hold), P.N)), []
    for i, idx in enumerate(lo_):
        if len(idx):
            x = P.close[ends[i + 1], idx] / P.close[ends[i], idx] - 1
            part[i, idx] = (x - A0["m"][i]) / len(idx)
            k = int(np.argmax(np.abs(x)))
            moves.append((abs(float(x[k])), P.names[idx[k]], str(hold[i]), float(x[k])))
    in_j = hold >= JUDGED_FROM
    total = part[in_j].sum(axis=0)
    order = np.argsort(-total)
    DX = run(P, [equal(i[i != order[0]], P.N) for i in lo_], ends, COST)

    def span(a, b=None) -> dict:
        m = (hold >= a) & (True if b is None else hold < b)
        d = (day_m >= a) & (True if b is None else day_m < b)
        y = m.sum() / 12
        pick = lambda g: float(np.mean([len(x) for x, q in zip(g, m) if q]))
        med = lambda g: float(np.mean([np.median(s[x]) for s, x, q in zip(sig, g, m) if q]))
        return {"from": str(hold[m][0]), "to": str(hold[m][-1]), "net": mean_t((D["m"] - A["m"])[m]),
                "gross": mean_t((D0["m"] - A0["m"])[m]), "stress": mean_t((D2["m"] - A2["m"])[m]),
                "late": mean_t((DL["m"] - A["m"])[m]), "without_best": mean_t((DX["m"] - A["m"])[m]),
                "high": mean_t((W0["m"] - A0["m"])[m]), "low_high": mean_t((D0["m"] - W0["m"])[m]),
                "vs_spy": mean_t((D["m"] - spy_m)[m]), "D": perf(D["r"][d]), "A": perf(A["r"][d]), "SPY": perf(spy[d]),
                "names": pick(lo_), "found": pick(al_), "members": float(np.mean(np.array(n_mem)[m])),
                "found_least": int(min(len(x) for x, q in zip(al_, m) if q)),
                "short_low": med(lo_), "short_all": med(al_), "short_high": med(hi_),
                "turnover": float(D["turn"][m].sum() / y), "turnover_A": float(A["turn"][m].sum() / y),
                "cost": float(COST * D["turn"][m].sum() / y)}

    j, halves = span(JUDGED_FROM), [span(JUDGED_FROM, SECOND_HALF), span(SECOND_HALF)]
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
             {"rule": "above 0 in 2010 to 2017 and from 2018",
              "value": f"{halves[0]['net']['mean']:+.3%} and {halves[1]['net']['mean']:+.3%}",
              "pass": all(h["net"]["mean"] > 0 for h in halves)},
             {"rule": "D's Sharpe at least SPY's", "value": f"{j['D']['sharpe']:.2f} against {j['SPY']['sharpe']:.2f}",
              "pass": j["D"]["sharpe"] >= j["SPY"]["sharpe"]}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "judged": j, "halves": halves, "years": years,
            "after_tax": tax, "best": P.names[order[0]],
            "helped": [{"name": P.names[k], "sum": float(total[k])} for k in order[:5]],
            "hurt": [{"name": P.names[k], "sum": float(total[k])} for k in order[::-1][:5]],
            "largest_moves": [{"name": b[1], "month": b[2], "ret": b[3]} for b in sorted(moves, reverse=True)
                              if b[2] >= str(JUDGED_FROM)][:6], "data": [str(P.dates[0]), str(P.dates[-1])]}


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def markdown(j: dict) -> str:
    cols = [j["judged"], *j["halves"]]
    head = [f"{s['from']} to {s['to']}" for s in cols]
    out = ["# Lightly shorted stocks: S&P 500 members few bet against (result)", "",
           "Pre-registered in `results/light_shorts_prereg.md`. Code: `python -m lab.experiments.light_shorts`. FINRA's daily "
           f"short sale volume (FNSQ and FNYX) on M9's point-in-time S&P 500 set ({j['data'][0]} to {j['data'][1]}). D: the "
           "tenth of the members with the lowest share of volume sold short over five sessions, equal weight, reset at each "
           "month's last close; A: every member found at equal weight; 5 bps a side in both.", "",
           f"Verdict: **{'PASS' if j['pass'] else 'FAIL'}**.", "", "## The rules", "", "| rule | value | pass |", "|---|---|---|"]
    out += [f"| {r['rule']} | {r['value']} | {'yes' if r['pass'] else 'no'} |" for r in j["rules"]]
    out += ["", "## The premium, a month (the judged span is the first column)", "", "| | " + " | ".join(head) + " |",
            "|---|" + "---|" * len(cols)]
    for k, name in (("net", "D minus A, both after 5 bps a side"), ("gross", "D minus A, before costs"),
                    ("stress", "D minus A, both after 10 bps a side"), ("late", "D a session late minus A, after 5 bps"),
                    ("without_best", f"D without {j['best']} (the name that helped most) minus A, after 5 bps"),
                    ("high", "highest tenth minus A, before costs"), ("low_high", "lowest minus highest tenth, before costs"),
                    ("vs_spy", "D minus SPY, after 5 bps")):
        out.append(f"| {name} | " + " | ".join(_mt(s[k]) for s in cols) + " |")
    for name, f in (("names in D / found / members", lambda s: f"{s['names']:.0f} / {s['found']:.0f} / {s['members']:.0f}"),
                    ("fewest found in a month", lambda s: f"{s['found_least']}"),
                    ("share sold short, median of D / all / highest tenth",
                     lambda s: f"{s['short_low']:.0%} / {s['short_all']:.0%} / {s['short_high']:.0%}"),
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
    out += ["", f"What single names added to D over A (sum of months, before costs): most {lst(j['helped'])}; least "
            f"{lst(j['hurt'])}.", "", "Largest monthly moves held in D (a look for bad prints): "
            + "; ".join(f"{b['name']} {b['month']} {b['ret']:+.0%}" for b in j["largest_moves"]) + ".", "",
            "One trial (`hand:light_shorts:D`) registered before the numbers.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics as m
    from . import equities_ranking as er
    import polars as pl
    only_files = "--fetch" in (sys.argv[1:] if argv is None else argv)
    if not only_files:
        m.register(TRIALS)                                      # before any number
    files = er.load_files()
    px = (pl.scan_parquet(files["prices.parquet"]).filter(pl.col("date") >= PANEL_FROM.astype(object))
          .select("date", "ticker", "close", "volume", "adj_close", "stock_splits", "source").collect())
    P = er.build_panel(px, pl.read_parquet(files["membership_intervals.parquet"]), start=PANEL_FROM)
    ends, win = decisions(P.dates)
    days = P.dates[np.unique(win)]
    symbols = sorted({key(s) for n in P.names for s in tickers(n)})
    sv = short_volume(days, symbols)
    if only_files:
        print(f"{len(days)} sessions, {int(np.isnan(sv[:, 0, 0]).sum())} without both files, {len(symbols)} tickers")
        return 0
    vol = shares(px.select("date", "ticker", "volume", "stock_splits", "source"), days, P.names)
    raw = last_closes(px.filter(pl.col("adj_close") > 0).select("date", "ticker", "close"), P.names)
    del px
    col = {s: j for j, s in enumerate(symbols)}
    at = np.searchsorted(days, P.dates[win])
    sig = np.array([signal(P.names, P.dates[w[-1]], sv[a], vol[a], col) for w, a in zip(win, at)])
    del sv, vol
    j = study(P, raw, sig)
    (RESULTS / "light_shorts.json").write_text(json.dumps(j, indent=1), encoding="utf-8", newline="\n")
    md = markdown(j)
    (RESULTS / "light_shorts.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
