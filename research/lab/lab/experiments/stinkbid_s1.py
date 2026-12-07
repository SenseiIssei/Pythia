"""S1: standing maker bids deep in the book during liquidation cascades (results/stinkbid_s1_prereg.md).

Reads Binance spot 1 minute candles of BTC, ETH and SOL from the lake (the stand-in for Hyperliquid's perps), sets
three bids at 4, 7 and 10 % below the last close before every full UTC hour, fills one only when a minute's low runs
0.2 % through it, exits at +3 % (also 0.2 % through) or after 6 hours, 9 bps a round trip, one position per coin and
level. Judges the four pre-registered rules over 2022-12 to 2026-11 and reports the period before. Writes
results/stinkbid_s1.json (the result and every fill) and results/stinkbid_s1.md. Registers its one trial before the
numbers. Reads no key, trades nothing.

  python -m lab.experiments.stinkbid_s1                 run on <PYTHIA_DATA>/hist/binance_spot/klines_1m
  python -m lab.experiments.stinkbid_s1 --hist DIR      the 1 minute archive somewhere else

Reused by lab.experiments.stinkbid_x17 (other coins, a cut, another cost): the arguments default to S1's numbers.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/stinkbid_s1_prereg.md"
TRIAL = {"id": "hand:stinkbid_s1:grid", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

MIN_US = 60_000_000
HOUR_US = 60 * MIN_US

# the pre-registered numbers
COINS = ("BTC", "ETH", "SOL")
LEVELS = (0.04, 0.07, 0.10)
THROUGH = 0.002
TP = 0.03
HOLD_MIN = 360
COST = (1.5 + 4.5 + 3.0) / 1e4
ORDER_USD = 10.0
CASH = ORDER_USD * len(COINS) * len(LEVELS)


def _us(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1e6)


VALID = (_us("2022-12-01"), _us("2026-12-01"))
YEARS = [("Y1 2022-12 to 2023-11", _us("2022-12-01"), _us("2023-12-01")),
         ("Y2 2023-12 to 2024-11", _us("2023-12-01"), _us("2024-12-01")),
         ("Y3 2024-12 to 2025-11", _us("2024-12-01"), _us("2025-12-01")),
         ("Y4 2025-12 to 2026-11", _us("2025-12-01"), _us("2026-12-01"))]
MIN_FILLS = 50
MIN_NET_BPS = 40.0
MIN_YEARS = 3
MAX_DD = 0.15


def load(sym: str, hist: Path, until: int | None = None) -> dict:
    """One coin's minutes, sorted, one row per minute: t (open, us), high, low, close; open before until if given."""
    import polars as pl
    files = sorted((hist / f"symbol={sym}USDT").glob("*.parquet"))
    df = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "high", "low", "close"]) for f in files])
          .unique("open_time_us", keep="first").sort("open_time_us"))
    if until is not None:
        df = df.filter(pl.col("open_time_us") < until)
    return {"t": df["open_time_us"].to_numpy().astype(np.int64), "h": df["high"].to_numpy().astype(float),
            "l": df["low"].to_numpy().astype(float), "c": df["close"].to_numpy().astype(float)}


def hours(m: dict) -> dict:
    """Per hour with minutes: its start, first and end index, and the reference close (the last minute before the
    hour, when that minute lies within the hour before; else nan, no bid)."""
    t = m["t"]
    key = t - t % HOUR_US
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    end = np.r_[first[1:], len(t)]
    start = key[first]
    ref = np.full(len(first), np.nan)
    ok = first > 0
    prev = first[ok] - 1
    near = t[prev] >= start[ok] - HOUR_US
    ref[np.flatnonzero(ok)[near]] = m["c"][prev[near]]
    low = np.minimum.reduceat(m["l"], first)
    return {"start": start, "first": first, "end": end, "ref": ref, "low": low}


def exit_of(m: dict, f: int, entry: float) -> tuple[int, float, str]:
    """The exit of a fill at minute index f: take profit from the next minute, else the time exit."""
    t, h, c = m["t"], m["h"], m["c"]
    x = int(np.searchsorted(t, t[f] + HOLD_MIN * MIN_US))      # first minute ending 6 h or more after the fill's end
    tp = entry * (1 + TP)
    last = min(x, len(t) - 1)
    hit = np.flatnonzero(h[f + 1:last + 1] >= tp * (1 + THROUGH))
    if x >= len(t):                                              # data ends first
        if len(hit):
            return f + 1 + int(hit[0]), tp, "tp"
        return len(t) - 1, float(c[-1]), "end"
    if len(hit):
        k = f + 1 + int(hit[0])
        if k < x:
            return k, tp, "tp"
        return x, min(tp, float(c[x])), "tp" if tp <= c[x] else "time"
    return x, float(c[x]), "time"


def simulate(m: dict, d: float, hr: dict | None = None, cost: float = COST) -> list[dict]:
    """Every fill of one coin's level d, in time order, one open position at most."""
    hr = hr or hours(m)
    bid = hr["ref"] * (1 - d)
    cand = np.flatnonzero(hr["low"] <= bid * (1 - THROUGH))     # nan compares False: no bid, no fill
    t, out, free_from = m["t"], [], -1
    for i in cand:
        if hr["start"][i] < free_from:
            continue
        a, b = hr["first"][i], hr["end"][i]
        f = a + int(np.argmax(m["l"][a:b] <= bid[i] * (1 - THROUGH)))
        entry = float(bid[i])
        x, px, how = exit_of(m, f, entry)
        gross = px / entry - 1
        out.append({"level": d, "fill_t": int(t[f]), "entry": entry, "exit_t": int(t[x]), "exit": px, "how": how,
                    "gross": gross, "net": gross - cost})
        free_from = t[x] + MIN_US                                # the next bid: the first full hour at or after it
    return out


def marks(m: dict, at: np.ndarray) -> np.ndarray:
    """The close of the last minute before each boundary (nan before the first minute)."""
    i = np.searchsorted(m["t"], at) - 1
    out = m["c"][np.clip(i, 0, None)].astype(float)
    out[i < 0] = np.nan
    return out


def book(fills: list[dict], ms: dict[str, dict], lo: int, hi: int, cash: float = CASH) -> dict:
    """The 90 USD book on an hourly grid: cash, realized net P&L, open positions marked at the hour's last close."""
    grid = np.arange(lo, hi + 1, HOUR_US, dtype=np.int64)
    eq = np.full(len(grid), cash)
    if fills:
        done = np.array(sorted(f["exit_t"] + MIN_US for f in fills))
        pnl = np.array([ORDER_USD * f["net"] for f in sorted(fills, key=lambda f: f["exit_t"])])
        eq += np.r_[0.0, np.cumsum(pnl)][np.searchsorted(done, grid, side="right")]
        px = {c: marks(m, grid) for c, m in ms.items()}
        for f in fills:
            a = np.searchsorted(grid, f["fill_t"] + MIN_US)
            b = np.searchsorted(grid, f["exit_t"] + MIN_US)
            if b > a:
                eq[a:b] += ORDER_USD * (px[f["coin"]][a:b] / f["entry"] - 1)
    peak = np.maximum.accumulate(eq)
    dd = 1 - eq / peak
    k = int(np.argmax(dd))
    return {"dd": float(dd[k]), "dd_at": _day(int(grid[k])), "end_equity": float(eq[-1])}


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def stats(fills: list[dict]) -> dict:
    n = len(fills)
    if not n:
        return {"fills": 0, "net_bps": None, "gross_bps": None, "pnl_usd": 0.0, "tp_share": None, "worst_bps": None,
                "t": None}
    net = np.array([f["net"] for f in fills])
    sd = float(net.std(ddof=1)) if n > 1 else float("nan")
    return {"fills": n, "net_bps": float(net.mean() * 1e4),
            "gross_bps": float(np.mean([f["gross"] for f in fills]) * 1e4),
            "pnl_usd": float(ORDER_USD * net.sum()), "tp_share": float(np.mean([f["how"] == "tp" for f in fills])),
            "worst_bps": float(net.min() * 1e4),
            "t": float(net.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 1e-9 else None}


def judge(fills: list[dict], ms: dict[str, dict]) -> dict:
    """The four rules over the validation years, plus the breakdowns and the period before."""
    val = [f for f in fills if VALID[0] <= f["fill_t"] < VALID[1]]
    pre = [f for f in fills if f["fill_t"] < VALID[0]]
    years = []
    for name, a, b in YEARS:
        s = stats([f for f in val if a <= f["fill_t"] < b])
        years.append({"year": name, **s, "positive": s["fills"] > 0 and s["pnl_usd"] > 0})
    pooled = stats(val)
    bk = book(val, ms, VALID[0], VALID[1])
    rules = [
        {"rule": f"at least {MIN_FILLS} fills", "value": pooled["fills"], "pass": pooled["fills"] >= MIN_FILLS},
        {"rule": f"mean net per fill above {MIN_NET_BPS:.0f} bps", "value": pooled["net_bps"],
         "pass": pooled["net_bps"] is not None and pooled["net_bps"] > MIN_NET_BPS},
        {"rule": f"at least {MIN_YEARS} of 4 years positive", "value": sum(y["positive"] for y in years),
         "pass": sum(y["positive"] for y in years) >= MIN_YEARS},
        {"rule": f"book drawdown below {MAX_DD:.0%}", "value": bk["dd"], "pass": bk["dd"] < MAX_DD}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "pooled": pooled, "book": bk, "years": years,
            "coins": {c: stats([f for f in val if f["coin"] == c]) for c in ms},
            "levels": {f"{d:.0%}": stats([f for f in val if f["level"] == d]) for d in LEVELS},
            "cells": {f"{c} {d:.0%}": stats([f for f in val if f["coin"] == c and f["level"] == d])
                      for c in ms for d in LEVELS},
            "before": {"from": {c: _day(int(m["t"][0])) for c, m in ms.items()}, **stats(pre)}}


def load_all(hist: Path, coins: tuple[str, ...] = COINS, until: int | None = None) -> dict[str, dict]:
    """The coin list's minutes (S1's three by default)."""
    return {c: load(c, hist, until) for c in coins}


def run_all(ms: dict[str, dict], cost: float = COST) -> list[dict]:
    fills = []
    for c, m in ms.items():
        hr = hours(m)
        for d in LEVELS:
            fills += [{"coin": c, **f} for f in simulate(m, d, hr, cost)]
    return sorted(fills, key=lambda f: f["fill_t"])


def _n(x, f="{:.1f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    def row(name, s):
        return (f"| {name} | {s['fills']} | {_n(s['net_bps'])} | {_n(s['gross_bps'])} | {_n(s['pnl_usd'], '{:.2f}')} "
                f"| {_n(s['tp_share'], '{:.0%}')} | {_n(s['worst_bps'], '{:.0f}')} | {_n(s['t'], '{:.2f}')} |")
    head = ["| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |",
            "|---|---|---|---|---|---|---|---|"]
    out = [f"# S1: stink bids on BTC, ETH, SOL, result", "",
           "Pre-registered in `stinkbid_s1_prereg.md` (rules fixed before the code and any fill). Binance spot 1 "
           "minute candles as the stand-in for Hyperliquid's perps; bids at 4, 7 and 10 % below the last close before "
           "every full hour, filled 0.2 % through, out at +3 % (0.2 % through) or after 6 h, 9 bps a round trip, one "
           "position per coin and level, a 90 USD book of 10 USD orders. One trial, `hand:stinkbid_s1:grid`.", "",
           f"**Verdict: {'PASS' if j['pass'] else 'FAIL'}** (validation 2022-12-01 to 2026-11-30, all coins and levels "
           "pooled).", "", "| rule | value | pass |", "|---|---|---|"]
    for r in j["rules"]:
        v = r["value"]
        v = f"{v:.1%}" if "drawdown" in r["rule"] else _n(v, "{:.1f}") if isinstance(v, float) else str(v)
        out.append(f"| {r['rule']} | {v} | {'yes' if r['pass'] else 'no'} |")
    out += ["", f"Book drawdown {j['book']['dd']:.1%} (deepest on {j['book']['dd_at']}), equity at the end "
            f"{j['book']['end_equity']:.2f} USD of 90.", "", "## Years (judged)", ""] + head
    out += [row(y["year"], y) for y in j["years"]] + [row("pooled", j["pooled"])]
    out += ["", "## Coins, levels and cells (reported, not judged)", ""] + head
    out += [row(k, s) for k, s in j["coins"].items()] + [row(k, s) for k, s in j["levels"].items()]
    out += [row(k, s) for k, s in j["cells"].items()]
    b = j["before"]
    out += ["", "## Before the validation (reported, not judged)", "",
            "From " + ", ".join(f"{c} {d}" for c, d in b["from"].items()) + " to 2022-11-30.", ""] + head
    out += [row("before", b), "",
            "## What follows", "",
            ("Pass: a pre-registration for a forward paper record of the same rule on Hyperliquid's own 1 minute "
             "candles; still no money." if j["pass"] else
             "Fail: the idea ends here; the result stays as a record. No level, coin or variant is tried after "
             "seeing these numbers."), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data, metrics
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    metrics.register([TRIAL])                                   # before any number
    ms = load_all(hist)
    fills = run_all(ms)
    j = judge(fills, ms)
    (RESULTS / "stinkbid_s1.json").write_text(json.dumps({"result": j, "fills": fills}, indent=1, default=float))
    (RESULTS / "stinkbid_s1.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
