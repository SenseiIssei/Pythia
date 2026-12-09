"""L1: leveraged ETF decay, short both 3x legs on HIP-3 (results/letf_decay_l1_prereg.md).

Fetches Yahoo's daily split-adjusted closes (not dividend-adjusted: a perp tracks the price) of SOXL, SOXS, TQQQ,
QQQ and SOXX once, checks the splits, and runs two books at gross 1x: A short SOXL and short SOXS (50 % each), B short
TQQQ (N) against long QQQ (3N). Monthly rebalance (main) or a 25 % band (counted trial), 2 bps a trade, funding 0, 5,
10 % a year on gross per calendar day, cash earns nothing. Judged 2021-01-01 to 2026-11-30. Registers its four trials
before the numbers. Writes results/letf_decay_l1.md and .json (with the raw closes). Reads no key, trades nothing.

  python -m lab.experiments.letf_decay_l1            fetch, check, judge, write
  python -m lab.experiments.letf_decay_l1 --raw F    judge a saved results/letf_decay_l1.json instead
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/letf_decay_l1_prereg.md"
YAHOO = ("https://query1.finance.yahoo.com/v8/finance/chart/{}?period1=946684800&period2={}&interval=1d"
         "&events=split")
SYMS = ("SOXL", "SOXS", "TQQQ", "QQQ", "SOXX")
TRIALS = [{"id": f"hand:letf_decay_l1:{k}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for k in ("soxl_soxs", "tqqq_qqq", "soxl_soxs_band", "tqqq_qqq_band")]

# the pre-registered numbers
BOOKS = {"A": {"SOXL": -0.5, "SOXS": -0.5}, "B": {"TQQQ": -0.25, "QQQ": 0.75}}
CHECK = {"SOXL": ("SOXX", 3), "SOXS": ("SOXX", -3), "TQQQ": ("QQQ", 3)}
SPLIT_TOL = 0.15
MAX_DAY = 0.70
COST = 0.0002
FUNDING = (0.0, 0.05, 0.10)
BAND = 0.25
IN_SAMPLE = ("2016-01-01", "2020-12-31")
VALID = ("2021-01-01", "2026-11-30")
PASS = {"cagr": 0.08, "sharpe": 0.8, "max_dd": 0.25, "years": 4}


def fetch_one(sym: str) -> dict:
    url = YAHOO.format(sym, int(time.time()))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    day = lambda t: datetime.fromtimestamp(t, timezone.utc).date().isoformat()  # noqa: E731
    close = res["indicators"]["quote"][0]["close"]
    rows = [[day(t), c] for t, c in zip(res["timestamp"], close) if c is not None and c > 0]
    splits = sorted(day(v["date"]) for v in (res.get("events") or {}).get("splits", {}).values())
    return {"rows": rows, "splits": splits}


def fetch() -> dict:
    out = {"fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"), "series": {}}
    for i, s in enumerate(SYMS):
        if i:
            time.sleep(1)
        out["series"][s] = fetch_one(s)
    return out


def panel(raw: dict) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Common trading days and each symbol's close on them."""
    ser = {s: dict(map(tuple, raw["series"][s]["rows"])) for s in SYMS}
    days = sorted(set.intersection(*(set(v) for v in ser.values())))
    return np.array(days), {s: np.array([ser[s][d] for d in days], float) for s in SYMS}


def split_check(raw: dict, days: np.ndarray, px: dict[str, np.ndarray]) -> list[str]:
    """Problems found (empty: the data passes)."""
    probs = []
    ret = {s: px[s][1:] / px[s][:-1] - 1 for s in SYMS}
    for s in SYMS:
        big = np.flatnonzero(np.abs(ret[s]) > MAX_DAY)
        probs += [f"{s} {days[i + 1]}: {ret[s][i]:+.0%} in a day" for i in big]
    pos = {d: i for i, d in enumerate(days)}
    for s, (ix, lev) in CHECK.items():
        for d in raw["series"][s]["splits"]:
            i = pos.get(d)
            for j in ([i, i + 1] if i is not None else []):
                if 1 <= j < len(days):
                    gap = abs(ret[s][j - 1] - lev * ret[ix][j - 1])
                    if gap > SPLIT_TOL:
                        probs.append(f"{s} split {d}: {days[j]} off its index by {gap:.0%}")
    return probs


def simulate(days: np.ndarray, px: dict[str, np.ndarray], target: dict[str, float], funding: float,
             band: bool = False) -> np.ndarray:
    """The book's daily equity (start 1) over days[0..]: notionals drift, rebalance monthly or on the band."""
    syms = list(target)
    eq = np.empty(len(days))
    eq[0] = 1.0
    ntl = {s: target[s] * 1.0 for s in syms}
    eq[0] -= COST * sum(abs(v) for v in ntl.values())
    gross_t = sum(abs(v) for v in target.values())
    d = [date.fromisoformat(x) for x in days]
    for t in range(1, len(days)):
        e = eq[t - 1]
        if e <= 0:
            eq[t] = 0.0
            continue
        cal = (d[t] - d[t - 1]).days
        gross = sum(abs(v) for v in ntl.values())
        pnl = 0.0
        for s in syms:
            r = px[s][t] / px[s][t - 1] - 1
            pnl += ntl[s] * r
            ntl[s] *= 1 + r
        e = e + pnl - funding * gross * cal / 365
        if e <= 0:
            eq[t] = 0.0
            continue
        month_start = d[t].month != d[t - 1].month
        if band:
            due = any(abs(ntl[s] - target[s] * e) > BAND * abs(target[s] * e) for s in syms)
        else:
            due = month_start
        if due:
            new = {s: target[s] * e for s in syms}
            e -= COST * sum(abs(new[s] - ntl[s]) for s in syms)
            ntl = new
        eq[t] = max(e, 0.0)
    assert gross_t > 0
    return eq


def stats(days: np.ndarray, eq: np.ndarray, lo: str, hi: str) -> dict:
    m = (days >= lo) & (days <= hi)
    idx = np.flatnonzero(m)
    if len(idx) < 2:
        return {"days": 0}
    i0 = max(idx[0] - 1, 0)
    e = eq[i0:idx[-1] + 1]
    if e[0] <= 0:
        return {"days": len(idx), "cagr": -1.0, "sharpe": None, "max_dd": 1.0, "years": {}, "worst_month": None}
    r = np.where(e[:-1] > 0, e[1:] / np.where(e[:-1] > 0, e[:-1], 1) - 1, 0.0)
    yrs = (date.fromisoformat(days[idx[-1]]) - date.fromisoformat(days[i0])).days / 365.25
    cagr = (e[-1] / e[0]) ** (1 / yrs) - 1 if e[-1] > 0 else -1.0
    sd = r.std(ddof=1)
    peak = np.maximum.accumulate(e)
    dd = float(np.max(1 - e / peak))
    dsub = days[i0:idx[-1] + 1]
    years, months = {}, {}
    for k in range(1, len(e)):
        y, mo = dsub[k][:4], dsub[k][:7]
        years.setdefault(y, [e[k - 1], e[k]])[1] = e[k]
        months.setdefault(mo, [e[k - 1], e[k]])[1] = e[k]
    yr = {y: (b / a - 1) if a > 0 else -1.0 for y, (a, b) in years.items()}
    mr = {mo: (b / a - 1) if a > 0 else -1.0 for mo, (a, b) in months.items()}
    wm = min(mr, key=mr.get)
    return {"days": len(idx), "from": days[idx[0]], "to": days[idx[-1]], "cagr": float(cagr),
            "sharpe": float(r.mean() / sd * math.sqrt(252)) if sd > 0 else None, "max_dd": dd,
            "years": {y: float(v) for y, v in yr.items()}, "worst_month": [wm, float(mr[wm])]}


def straight_month(target: dict[str, float], move: float) -> float:
    """A month of 21 equal daily steps of `move` in the index applied to the book (no rebalance, no costs)."""
    step = (1 + move) ** (1 / 21) - 1
    lev = {"SOXL": 3, "SOXS": -3, "TQQQ": 3, "QQQ": 1}
    return float(sum(w * ((1 + lev[s] * step) ** 21 - 1) for s, w in target.items()))


def judge(raw: dict) -> dict:
    days, px = panel(raw)
    probs = split_check(raw, days, px)
    if probs:
        return {"pass": False, "data_check": probs, "books": {}}
    books = {}
    for name, tgt in BOOKS.items():
        b = {"target": tgt, "runs": {}}
        for band in (False, True):
            for f in FUNDING:
                eq = simulate(days, px, tgt, f, band)
                key = f"{'band' if band else 'monthly'} {f:.0%}"
                b["runs"][key] = {"in_sample": stats(days, eq, *IN_SAMPLE), "validation": stats(days, eq, *VALID)}
        v5, v10 = b["runs"]["monthly 5%"]["validation"], b["runs"]["monthly 10%"]["validation"]
        pos = sum(1 for x in v5.get("years", {}).values() if x > 0)
        b["rules"] = [
            {"rule": f"CAGR above {PASS['cagr']:.0%} at 5 % funding", "value": v5.get("cagr"),
             "pass": (v5.get("cagr") or -1) > PASS["cagr"]},
            {"rule": f"Sharpe above {PASS['sharpe']} at 5 %", "value": v5.get("sharpe"),
             "pass": (v5.get("sharpe") or -9) > PASS["sharpe"]},
            {"rule": f"max drawdown below {PASS['max_dd']:.0%} at 5 %", "value": v5.get("max_dd"),
             "pass": (v5.get("max_dd") if v5.get("max_dd") is not None else 1) < PASS["max_dd"]},
            {"rule": f"at least {PASS['years']} of 6 years positive at 5 %", "value": pos, "pass": pos >= PASS["years"]},
            {"rule": "CAGR above 0 at 10 % funding", "value": v10.get("cagr"), "pass": (v10.get("cagr") or -1) > 0}]
        b["pass"] = all(r["pass"] for r in b["rules"])
        b["straight_month"] = {"+30%": straight_month(tgt, 0.30), "-30%": straight_month(tgt, -0.30)}
        books[name] = b
    return {"pass": any(b["pass"] for b in books.values()), "data_check": [], "books": books,
            "span": [days[0], days[-1]]}


def reality(data_root: Path | None) -> dict:
    """Funding levels seen on real perps (reported only): Binance SOXLUSDT, HIP-3 xyz:SOXL and xyz:SOXS."""
    out = {}
    if data_root is None:
        return out
    try:
        import polars as pl
        fs = sorted((data_root / "hist" / "binance_um" / "funding" / "symbol=SOXLUSDT").glob("*.parquet"))
        if fs:
            df = pl.concat([pl.read_parquet(f) for f in fs])
            col = next(c for c in df.columns if "rate" in c.lower())
            tcol = next(c for c in df.columns if "time" in c.lower())
            n_day = df.height / max(1.0, (df[tcol].max() - df[tcol].min()) / (86_400_000_000 if df[tcol].max() > 1e14
                                                                               else 86_400_000))
            out["binance_soxlusdt"] = {"rows": df.height, "mean_annual": float(df[col].mean() * n_day * 365)}
        h = data_root / "free" / "hip3" / "ctx.parquet"
        if h.exists():
            df = pl.read_parquet(h)
            for c in ("xyz:SOXL", "xyz:SOXS"):
                s = df.filter(pl.col("coin") == c)
                if s.height:
                    out[c] = {"hours": s.height, "mean_annual": float(s["funding"].mean() * 8760)}
    except Exception as e:  # noqa: BLE001 - reported only; a failure is written down, never stops the study
        out["error"] = str(e)[:200]
    return out


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    out = ["# L1: leveraged ETF decay, short both 3x legs on HIP-3", "",
           f"Pre-registration: `{PREREG}`. Four trials, `hand:letf_decay_l1:*`.", ""]
    if j["data_check"]:
        return "\n".join(out + ["**Stopped: the split check failed.**", ""] + [f"- {p}" for p in j["data_check"]])
    out += [f"**Verdict: {'pass' if j['pass'] else 'fail'}** (each book judged on its own)", ""]
    names = {"A": "A, short SOXL and SOXS (50 % each)", "B": "B, short TQQQ against 3x QQQ long"}
    for k, b in j["books"].items():
        out += [f"## {names[k]}: {'pass' if b['pass'] else 'fail'}", "", "| rule | value | pass |", "|---|---|---|"]
        for r in b["rules"]:
            f = "{:.2f}" if "Sharpe" in r["rule"] else "{:d}" if "years" in r["rule"] else "{:+.1%}"
            out.append(f"| {r['rule']} | {_p(r['value'], f)} | {'yes' if r['pass'] else 'no'} |")
        out += ["", "| run | period | CAGR | Sharpe | max DD | worst month |", "|---|---|---|---|---|---|"]
        for key, rr in b["runs"].items():
            for per in ("validation", "in_sample"):
                s = rr[per]
                if s.get("days"):
                    wm = s.get("worst_month")
                    out.append(f"| {key} | {per} | {_p(s['cagr'])} | {_p(s['sharpe'], '{:.2f}')} | "
                               f"{_p(s['max_dd'], '{:.1%}')} | {wm[0] + ' ' + _p(wm[1]) if wm else 'n/a'} |")
        yrs = b["runs"]["monthly 5%"]["validation"].get("years", {})
        out += ["", "Years at 5 % funding (validation): " + ", ".join(f"{y} {_p(v)}" for y, v in yrs.items()),
                f"A straight month of +30 % / -30 % in the index: {_p(b['straight_month']['+30%'])} / "
                f"{_p(b['straight_month']['-30%'])} on the book.", ""]
    if j.get("reality"):
        out += ["## Funding on real perps (reported, not judged)", ""]
        out += [f"- {k}: {v}" for k, v in j["reality"].items()]
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import metrics
    metrics.register(TRIALS)                                    # before any number
    if "--raw" in argv:
        raw = json.loads(Path(argv[argv.index("--raw") + 1]).read_text())["raw"]
    else:
        raw = fetch()
    j = judge(raw)
    import os
    dr = os.environ.get("L1_DATA_ROOT") or os.environ.get("PYTHIA_DATA")      # read only, for the reality check
    j["reality"] = reality(Path(dr) if dr else None)
    (RESULTS / "letf_decay_l1.json").write_text(json.dumps({"result": j, "raw": raw}, default=float))
    (RESULTS / "letf_decay_l1.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
