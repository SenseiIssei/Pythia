"""cb_premium_t3 (T3): BTC on Coinbase spot held only while the Coinbase premium's z score is above 0.

Pre-registered in results/cb_premium_t3_prereg.md; results in results/cb_premium_t3.md and .json.

    flock <heavy lock> python -m lab.experiments.cb_premium_t3

The premium is X6's cb_prem: the mean over a UTC day's hours (12 or more) of Coinbase BTC-USD over Binance BTCUSDT
1 hour closes - 1, its 7 day mean, then a z score against the 365 days before (180 values or more). In when z > 0,
decided at the day's end and traded at the next day's 01:00 close on Coinbase, long or flat, at the owner's taker
0.50 % on every switch. Against BTC held and gated BTC (200 day average) on the same days and costs, R6's windows,
the lockbox shut. One trial, registered before any number. Reads no key, sends no order.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import director_common as dc

NAME = "cb_premium_t3"
PREREG = "research/lab/results/cb_premium_t3_prereg.md"
RESULTS = dc.RESULTS
TRIAL = {"id": "hand:cb_premium_t3:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

HOUR_US = 3_600_000_000
DAY_US = 24 * HOUR_US
MIN_HOURS, M7, M7_MIN, Z_DAYS, Z_MIN = 12, 7, 4, 365, 180
GATE_DAYS, GATE_MIN = 200, 150
FEES = {"taker": 0.005, "maker": 0.0025}
JUDGED_FEE = "taker"


def _us(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1e6)


IN_TO = _us("2024-01-01")                       # in sample: to 2023-12-31
VALID = (_us("2024-01-01"), _us("2026-07-01"))  # judged; the lockbox from 2026-07-01 stays shut
YEARS = [("2024", _us("2024-01-01"), _us("2025-01-01")), ("2025", _us("2025-01-01"), _us("2026-01-01")),
         ("2026 to 06-30", _us("2026-01-01"), _us("2026-07-01"))]
BOOT_DRAWS, BOOT_BLOCK, BOOT_SEED = 1000, 7, 7


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- data

def load() -> dict:
    """Coinbase BTC-USD and Binance BTCUSDT hourly closes, keyed by the hour's open (us)."""
    import polars as pl

    from ..collect import flow as flowsrc
    from .flow_overlays import binance_1h
    cb = pl.read_parquet(flowsrc.FLOW / "coinbase_btcusd_1h.parquet", columns=["ts_us", "close"])
    cb = cb.unique("ts_us", keep="last").sort("ts_us")
    bn = binance_1h("BTCUSDT")
    return {"cb_t": cb["ts_us"].to_numpy().astype(np.int64), "cb_c": cb["close"].to_numpy().astype(float),
            "bn_t": bn["open_time_us"].to_numpy().astype(np.int64), "bn_c": bn["close"].to_numpy().astype(float)}


def grid(d: dict) -> np.ndarray:
    """Every UTC day from Coinbase's first hour to its last."""
    first, last = int(d["cb_t"][0]) // DAY_US, int(d["cb_t"][-1]) // DAY_US
    return np.arange(first, last + 1, dtype=np.int64) * DAY_US


# ---------------------------------------------------------------- the signal

def daily_premium(d: dict, days: np.ndarray) -> np.ndarray:
    """Per day of the grid: the mean of Coinbase / Binance - 1 over the hours present in both, nan under 12 hours."""
    common, ia, ib = np.intersect1d(d["cb_t"], d["bn_t"], return_indices=True)
    prem = d["cb_c"][ia] / d["bn_c"][ib] - 1
    k = (common // DAY_US - days[0] // DAY_US).astype(np.int64)
    ok = (k >= 0) & (k < len(days)) & np.isfinite(prem)
    s = np.bincount(k[ok], weights=prem[ok], minlength=len(days))
    n = np.bincount(k[ok], minlength=len(days))
    out = np.full(len(days), np.nan)
    m = n >= MIN_HOURS
    out[m] = s[m] / n[m]
    return out


def zscore(prem: np.ndarray) -> np.ndarray:
    """z(d): the 7 day mean up to d (4 days or more) less its mean over the 365 days before d, over their std."""
    n = len(prem)
    m7 = np.full(n, np.nan)
    for i in range(n):
        w = prem[max(0, i - M7 + 1):i + 1]
        w = w[np.isfinite(w)]
        if len(w) >= M7_MIN:
            m7[i] = w.mean()
    z = np.full(n, np.nan)
    for i in range(n):
        ref = m7[max(0, i - Z_DAYS):i]
        ref = ref[np.isfinite(ref)]
        if len(ref) >= Z_MIN and np.isfinite(m7[i]):
            sd = ref.std(ddof=1)
            if sd > 0:
                z[i] = (m7[i] - ref.mean()) / sd
    return z


def closes(d: dict, days: np.ndarray, hour: int) -> np.ndarray:
    """Coinbase's close of the candle opening at `hour` UTC on each day, the last earlier close where missing."""
    want = days + hour * HOUR_US
    i = np.searchsorted(d["cb_t"], want, side="right") - 1
    out = d["cb_c"][np.clip(i, 0, None)].astype(float)
    out[i < 0] = np.nan
    return out


def gate(daily_close: np.ndarray) -> np.ndarray:
    """Gated BTC's decision at d: the daily close above the mean of the 200 daily closes up to d (150 or more)."""
    n = len(daily_close)
    out = np.zeros(n)
    for i in range(n):
        w = daily_close[max(0, i - GATE_DAYS + 1):i + 1]
        w = w[np.isfinite(w)]
        if len(w) >= GATE_MIN and np.isfinite(daily_close[i]):
            out[i] = float(daily_close[i] > w.mean())
    return out


# ---------------------------------------------------------------- the book

def book(decision: np.ndarray, px: np.ndarray, lo: int, hi: int, fee: float, lag: int = 1) -> np.ndarray:
    """Daily returns of book days lo..hi-1 (day k runs from px[k] to px[k + 1]); the position of day k is the
    decision of day k - lag, the book starts flat at lo, a switch pays fee on the traded share."""
    out = np.zeros(hi - lo)
    prev = 0.0
    for j, k in enumerate(range(lo, hi)):
        pos = float(decision[k - lag]) if k - lag >= 0 and np.isfinite(decision[k - lag]) else 0.0
        r = px[k + 1] / px[k] - 1 if np.isfinite(px[k]) and np.isfinite(px[k + 1]) else 0.0
        out[j] = pos * r - fee * abs(pos - prev)
        prev = pos
    return out


def summary(r: np.ndarray, pos_days: int | None = None, switches: int | None = None) -> dict:
    n = len(r)
    if n < 2:
        return {"days": n, "sharpe": None, "cagr": None, "dd": None, "total": None}
    eq = np.cumprod(1 + r)
    sd = r.std(ddof=1)
    return {"days": n, "sharpe": float(r.mean() / sd * math.sqrt(365)) if sd > 0 else None,
            "cagr": float(eq[-1] ** (365 / n) - 1), "dd": float(np.max(1 - eq / np.maximum.accumulate(eq))),
            "total": float(eq[-1] - 1), "time_in": None if pos_days is None else pos_days / n,
            "switches_year": None if switches is None else switches * 365 / n}


def band(a: np.ndarray, b: np.ndarray) -> tuple[float, float] | None:
    """90 % band of Sharpe(a) - Sharpe(b) from a moving block bootstrap of 7 day blocks, the same draws for both."""
    n = len(a)
    if n < 2 * BOOT_BLOCK:
        return None
    rng = np.random.default_rng(BOOT_SEED)
    k = math.ceil(n / BOOT_BLOCK)
    out = []
    for _ in range(BOOT_DRAWS):
        starts = rng.integers(0, n - BOOT_BLOCK + 1, k)
        idx = (starts[:, None] + np.arange(BOOT_BLOCK)).ravel()[:n]
        x, y = a[idx], b[idx]
        sx, sy = x.std(ddof=1), y.std(ddof=1)
        if sx > 0 and sy > 0:
            out.append((x.mean() / sx - y.mean() / sy) * math.sqrt(365))
    return (float(np.percentile(out, 5)), float(np.percentile(out, 95))) if out else None


def window(days: np.ndarray, a: int, b: int, last: int) -> tuple[int, int]:
    """Book day indices of [a, b), cut so that day k + 1 exists."""
    lo = int(np.searchsorted(days, a))
    hi = min(int(np.searchsorted(days, b)), last)
    return lo, hi


def study(d: dict, register=None, pool_fn=None) -> dict:
    if register is not None:
        register([TRIAL])                                       # before any number
    days = grid(d)
    prem = daily_premium(d, days)
    z = zscore(prem)
    rule = np.where(np.isfinite(z), (z > 0).astype(float), 0.0)
    px = closes(d, days, 0)                    # the first hour's close, at 01:00 UTC
    gated = gate(closes(d, days, 23))          # the daily close
    hold = np.ones(len(days))
    first_z = int(np.flatnonzero(np.isfinite(z))[0]) if np.isfinite(z).any() else None
    last = len(days) - 1
    out = {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "fees": FEES, "judged_fee": JUDGED_FEE,
           "first_day": _day(int(days[0])), "last_day": _day(int(days[-1])),
           "first_z": None if first_z is None else _day(int(days[first_z])),
           "premium_days": int(np.isfinite(prem).sum()), "z_days": int(np.isfinite(z).sum())}
    wins = {"judged": window(days, *VALID, last),
            "in_sample": window(days, int(days[first_z]) if first_z is not None else IN_TO, IN_TO, last)}
    res = {}
    for wname, (lo, hi) in wins.items():
        res[wname] = {}
        for fname, fee in FEES.items():
            r = book(rule, px, lo, hi, fee)
            r_late = book(rule, px, lo, hi, fee, lag=2)
            r_hold = book(hold, px, lo, hi, fee)
            r_gate = book(gated, px, lo, hi, fee)
            pos = np.array([rule[k - 1] for k in range(lo, hi)])
            sw = int(np.sum(np.abs(np.diff(np.r_[0.0, pos]))))
            years = []
            for yname, a, b in YEARS:
                ylo, yhi = window(days, a, b, last)
                if wname == "judged" and yhi > ylo:
                    years.append({"year": yname, "rule": float(np.prod(1 + r[ylo - lo:yhi - lo]) - 1),
                                  "hold": float(np.prod(1 + r_hold[ylo - lo:yhi - lo]) - 1)})
            res[wname][fname] = {"from": _day(int(days[lo])), "to": _day(int(days[hi - 1])) if hi > lo else None,
                                 "rule": summary(r, int(pos.sum()), sw), "late": summary(r_late),
                                 "hold": summary(r_hold), "gated": summary(r_gate, int(sum(gated[k - 1] for k in
                                                                                         range(lo, hi)))),
                                 "cost": float(sw * fee), "years": years, "band_vs_hold": band(r, r_hold),
                                 "returns": r}
    j = res["judged"][JUDGED_FEE]
    rs, hs, gs, ls = j["rule"], j["hold"], j["gated"], j["late"]

    def gt(a, b):
        return a is not None and b is not None and a > b
    rules = [
        {"rule": "Sharpe above BTC held's and gated BTC's", "value": f"{_f(rs['sharpe'])} against {_f(hs['sharpe'])} "
         f"and {_f(gs['sharpe'])}", "pass": gt(rs["sharpe"], hs["sharpe"]) and gt(rs["sharpe"], gs["sharpe"])},
        {"rule": "CAGR above 0", "value": _p(rs["cagr"]), "pass": gt(rs["cagr"], 0.0)},
        {"rule": "drawdown below BTC held's", "value": f"{_p(rs['dd'])} against {_p(hs['dd'])}",
         "pass": rs["dd"] is not None and hs["dd"] is not None and rs["dd"] < hs["dd"]},
        {"rule": "one day late, Sharpe above BTC held's", "value": f"{_f(ls['sharpe'])} against {_f(hs['sharpe'])}",
         "pass": gt(ls["sharpe"], hs["sharpe"])},
        {"rule": "positive in at least 2 of 2024, 2025, 2026 to 06-30",
         "value": sum(y["rule"] > 0 for y in j["years"]), "pass": sum(y["rule"] > 0 for y in j["years"]) >= 2}]
    pool = pool_fn() if pool_fn is not None else None
    dsr = None
    if pool:
        from .. import metrics
        dsr = {"all": metrics.dsr(j["returns"], pool), "n_trials": pool["n_trials"]}
    for w in res.values():
        for f in w.values():
            f.pop("returns")
    return {**out, "result": {"pass": all(r["pass"] for r in rules), "rules": rules}, "windows": res, "dsr": dsr,
            "z_now": None if not np.isfinite(z[-1]) else float(z[-1])}


# ---------------------------------------------------------------- the results file

HEAD = """# cb_premium_t3 (T3): BTC on Coinbase held only while the Coinbase premium is high

Pre-registered in `results/cb_premium_t3_prereg.md` (committed before the code). Code: `lab.experiments.cb_premium_t3`,
tests `tests/test_cb_premium_t3.py`. Paper only, history only. The part below the marker is generated.
"""


def _f(x, f: str = "{:.2f}") -> str:
    return "n/a" if x is None else f.format(x)


def _p(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f} %"


def markdown(o: dict) -> str:
    md = [f"Coinbase BTC-USD and Binance BTCUSDT 1 hour closes, {o['first_day']} to {o['last_day']}; premium on "
          f"{o['premium_days']:,} days, a z score from {o['first_z']} ({o['z_days']:,} days). Traded at Coinbase's "
          f"01:00 UTC close, judged at the owner's taker 0.50 % a switch. One trial, `{o['trial']}`.\n",
          f"**Verdict: {'PASS' if o['result']['pass'] else 'FAIL'}**\n",
          dc.table([{"rule": r["rule"], "value": str(r["value"]), "pass": r["pass"]} for r in o["result"]["rules"]],
                   ["rule", "value", "pass"])]
    for wname, title in (("judged", "Judged window"), ("in_sample", "In sample (reported, not judged)")):
        for fname in FEES:
            w = o["windows"][wname][fname]
            md.append(f"\n## {title}, {fname} {FEES[fname] * 100:.2f} % ({w['from']} to {w['to']})\n")
            md.append(dc.table([{"book": k, "Sharpe": _f(s["sharpe"]), "CAGR": _p(s["cagr"]), "max DD": _p(s["dd"]),
                                 "total": _p(s["total"]), "time in": _p(s.get("time_in")),
                                 "switches a year": _f(s.get("switches_year"), "{:.1f}")}
                                for k, s in (("premium rule", w["rule"]), ("one day late", w["late"]),
                                             ("BTC held", w["hold"]), ("gated BTC", w["gated"]))],
                               ["book", "Sharpe", "CAGR", "max DD", "total", "time in", "switches a year"]))
            b = w["band_vs_hold"]
            md.append(f"\nCost of the rule's switches: {_p(w['cost'])} over the window. 90 % band of its Sharpe less "
                      f"BTC held's (7 day blocks): {'n/a' if b is None else f'{b[0]:+.2f} to {b[1]:+.2f}'}.")
            if w["years"]:
                md.append("\n" + dc.table([{"year": y["year"], "premium rule": _p(y["rule"]), "BTC held": _p(y["hold"])}
                                           for y in w["years"]], ["year", "premium rule", "BTC held"]))
    if o.get("dsr"):
        md.append(f"\nDSR of the judged daily returns (reported): {o['dsr']['all']:.3f} over "
                  f"{o['dsr']['n_trials']:,} trials.")
    md.append(f"\nThe z score on the last day: {_f(o.get('z_now'))}.")
    md.append("\n## What follows\n")
    md.append("Pass: a pre-registration for a forward paper book on Coinbase's own BTC-USD hours; no money."
              if o["result"]["pass"] else
              "Fail: the idea ends here; no threshold, window, sign, coin or cost is tried after these numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics
    metrics.register([TRIAL])                                   # before loading an hour
    o = study(load(), register=None, pool_fn=metrics.trial_pool)
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
