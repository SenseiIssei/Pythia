"""cb_listing_t7 (T7): is a coin freshly listed on Coinbase one to leave alone for its first month?

Pre-registered in results/cb_listing_t7_prereg.md; results in results/cb_listing_t7.md and .json.

    python -m lab.experiments.cb_listing_t7                 Binance first bars from <PYTHIA_DATA>/hist/binance_spot/klines_1h
    python -m lab.experiments.cb_listing_t7 --hist DIR      the Binance hourly archive somewhere else

Fetches Coinbase Exchange's public daily candles of every USD product once, delisted ones included (no key, paced, one
preallocated table, nothing written to the lake, nothing at or after 2026-07-01 asked for). An event is a product whose
first traded day L is from 2021-01-01; judged is its return from the close of L + 1 over 30 days minus the mean return
of Coinbase's coins listed a year or more, against five pre-registered rules. A filter question: no order, no account.
One trial, registered before the first candle.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import director_common as dc
from . import listings as w6

NAME = "cb_listing_t7"
PREREG = "research/lab/results/cb_listing_t7_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
TRIAL = {"id": "hand:cb_listing_t7:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

API = "https://api.exchange.coinbase.com/products"
DAY = 86_400
PAGE = 300
LO, HI = date(2019, 6, 1), date(2026, 7, 1)                 # days [LO, HI): the lockbox from HI is never asked for
FIRST_L = date(2021, 1, 1)
RECENT = date(2025, 1, 1)
YEARS = range(2021, 2027)
HOLD, VIEWS, LATER = 30, (1, 7), 90
OLD_DAYS, MIN_OLD, PRIOR_DAYS = 365, 10, 30
MIN_EVENTS, MIN_UNSEEN, MIN_T, MIN_YEARS = 100, 40, -2.0, 4
MAX_FAILED = 0.05
TAKER = 0.0050

NOT_A_COIN = {"BUSD", "CBETH", "DAI", "EURC", "GUSD", "GYEN", "JITOSOL", "LSETH", "MSOL", "MUSD", "PAX", "PAXG",
              "PYUSD", "RAI", "USD1", "USDS", "USDT", "UST", "WBTC"}
RENAMED = {"AXL", "CFG", "G", "GLM", "MANTLE", "NOM", "POL", "RENDER", "RONIN", "SKY", "SYRUP", "T", "WRON", "ZETA"}


def idx(d: date, lo: date = LO) -> int:
    return (d - lo).days


def day(i: int, lo: date = LO) -> date:
    return lo + timedelta(days=int(i))


# ---------------------------------------------------------------- data

def products(doc) -> list[str]:
    """The USD products' coins that can be events or older coins, delisted ones included."""
    if not isinstance(doc, list):
        raise ValueError("products: unexpected answer")
    return sorted({p["base_currency"] for p in doc if p.get("quote_currency") == "USD"} - NOT_A_COIN)


def fill_row(coin: str, fetch, close: np.ndarray, traded: np.ndarray, lo: date = LO) -> None:
    """One product's daily closes into its row: the last price carried on, `traded` where the volume is above 0."""
    n, base = len(close), int(datetime(lo.year, lo.month, lo.day, tzinfo=timezone.utc).timestamp())
    for a in range(0, n, PAGE):
        b = min(n, a + PAGE)
        q = urllib.parse.urlencode({"granularity": DAY, "start": f"{day(a, lo)}T00:00:00Z",
                                    "end": f"{day(b - 1, lo)}T00:00:00Z"})
        rows = fetch(f"{API}/{coin}-USD/candles?{q}")
        if not isinstance(rows, list):
            raise ValueError(f"candles {coin}: unexpected answer")
        for r in rows:
            i = (int(r[0]) - base) // DAY
            if a <= i < b:
                close[i], traded[i] = float(r[4]), float(r[5]) > 0
    last = np.nan
    for i in range(n):
        if traded[i] or (close[i] > 0 and last > 0):
            last = close[i]
        close[i] = last                                     # nan before the first trade


def table_of(coins: list[str], fetch, lo: date = LO, hi: date = HI) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """(close, traded, coins that did not answer); rows in the order of `coins`."""
    n = idx(hi, lo)
    close, traded = np.full((len(coins), n), np.nan), np.zeros((len(coins), n), dtype=bool)
    failed = []
    for k, c in enumerate(coins):
        try:
            fill_row(c, fetch, close[k], traded[k], lo)
        except (urllib.error.HTTPError, RuntimeError, ValueError):
            failed.append(c)
            close[k], traded[k] = np.nan, False
    if len(failed) > MAX_FAILED * len(coins):
        raise RuntimeError(f"{len(failed)} of {len(coins)} products did not answer: nothing is judged")
    return close, traded, failed


def binance_first(coins: list[str], hist: Path) -> dict[str, date]:
    """coin -> the day of its USDT pair's first hourly bar in the lake."""
    import polars as pl
    if not hist.is_dir():
        raise FileNotFoundError(hist)
    out = {}
    for c in coins:
        for f in sorted((hist / f"symbol={c}USDT").glob("*.parquet")):
            t = pl.read_parquet(f, columns=["open_time_us"])["open_time_us"].min()
            if t is not None:
                out[c] = datetime.fromtimestamp(t / 1e6, timezone.utc).date()
                break
    return out


# ---------------------------------------------------------------- events

def excess(k: int, e: int, h: int, close: np.ndarray, traded: np.ndarray, first: np.ndarray) -> dict | None:
    """Row k from the close of day e over h days against the older coins; None when out of range or too few of them."""
    x = e + h
    if x >= close.shape[1] or not close[k, e] > 0:
        return None
    old = np.flatnonzero((first >= 0) & (first <= e - OLD_DAYS) & traded[:, e])
    if len(old) < MIN_OLD:
        return None
    ret = close[k, x] / close[k, e] - 1
    ref = float(np.mean(close[old, x] / close[old, e] - 1))
    return {"ret": float(ret), "old": ref, "excess": float(ret - ref), "n_old": int(len(old))}


def events(coins: list[str], close: np.ndarray, traded: np.ndarray, binance: dict[str, date],
           lo: date = LO) -> tuple[list[dict], dict]:
    first = np.where(traded.any(axis=1), traded.argmax(axis=1), -1)
    btc = close[coins.index("BTC")]
    out, left = [], {"listed before 2021": 0, "never traded": 0, "new ticker": [], "no 30 days by 2026-06-30": 0,
                     "too few older coins": 0}
    for k, c in enumerate(coins):
        i = int(first[k])
        if i < 0:
            left["never traded"] += 1
            continue
        if day(i, lo) < FIRST_L:
            left["listed before 2021"] += 1
            continue
        if c in RENAMED:
            left["new ticker"].append(c)
            continue
        e = i + 1
        if e + HOLD >= close.shape[1]:
            left["no 30 days by 2026-06-30"] += 1
            continue
        r = excess(k, e, HOLD, close, traded, first)
        if r is None:
            left["too few older coins"] += 1
            continue
        L, b = day(i, lo), binance.get(c)
        ev = {"coin": c, "L": L, "unseen": b is None or b > L - timedelta(days=PRIOR_DAYS), **r,
              "btc_excess": r["ret"] - float(btc[e + HOLD] / btc[e] - 1),
              "stopped": bool(not traded[k, e + 1:e + HOLD + 1].all()),
              "buyer": (1 + r["ret"]) * (1 - TAKER) / (1 + TAKER) - 1}
        for h in VIEWS:
            v = excess(k, e, h, close, traded, first)
            ev[f"excess_{h}"] = v["excess"] if v else math.nan
        late = e + LATER
        v = excess(k, late, HOLD, close, traded, first) if late < close.shape[1] and traded[k, late] else None
        ev["later"] = v["excess"] if v else math.nan
        out.append(ev)
    return out, left


def stats(x) -> dict:
    x = np.asarray(list(x), dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return {"n": 0, "mean": None, "median": None, "above": None, "t": None}
    sd = float(x.std(ddof=1)) if n > 1 else 0.0
    return {"n": n, "mean": float(x.mean()), "median": float(np.median(x)), "above": float((x > 0).mean()),
            "t": float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else None}


def _neg(s: dict) -> bool:
    return s["mean"] is not None and s["mean"] < 0


def judge(evs: list[dict]) -> dict:
    allx = np.array([e["excess"] for e in evs], dtype=float)
    p = stats(allx)
    boot = w6.cluster_boot(allx, np.array([e["L"].year * 12 + e["L"].month for e in evs]))
    q95 = float(np.quantile(boot, 0.95)) if len(boot) else None
    years = {y: stats(e["excess"] for e in evs if e["L"].year == y) for y in YEARS}
    recent = stats(e["excess"] for e in evs if e["L"] >= RECENT)
    unseen, seen = (stats(e["excess"] for e in evs if e["unseen"] is u) for u in (True, False))
    pair = stats(e["excess"] - e["later"] for e in evs)
    neg_years = sum(_neg(s) for s in years.values())
    rules = [
        {"rule": f"at least {MIN_EVENTS} events, {MIN_UNSEEN} unseen by W6", "value": f"{p['n']}, {unseen['n']}",
         "pass": p["n"] >= MIN_EVENTS and unseen["n"] >= MIN_UNSEEN},
        {"rule": "mean excess below 0, t below -2, bootstrap 95th percentile below 0",
         "value": f"{_p(p['mean'])}, t {_f(p['t'])}, {_p(q95)}",
         "pass": _neg(p) and p["t"] is not None and p["t"] < MIN_T and q95 is not None and q95 < 0},
        {"rule": "below 0 in 4 of 6 years and from 2025 on", "value": f"{neg_years}, {_p(recent['mean'])}",
         "pass": neg_years >= MIN_YEARS and _neg(recent)},
        {"rule": "below 0 for the events unseen by W6", "value": _p(unseen["mean"]), "pass": _neg(unseen)},
        {"rule": "the first month worse than the same coin's fourth", "value": _p(pair["mean"]), "pass": _neg(pair)}]
    both = [e for e in evs if math.isfinite(e["later"])]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "pooled": p, "boot95": q95, "years": years,
            "recent": recent, "unseen": unseen, "seen": seen, "pair": pair,
            "pair_first": stats(e["excess"] for e in both), "pair_later": stats(e["later"] for e in both),
            "views": {h: stats(e[f"excess_{h}"] for e in evs) for h in VIEWS},
            "btc": stats(e["btc_excess"] for e in evs), "raw": stats(e["ret"] for e in evs),
            "old": stats(e["old"] for e in evs), "buyer": stats(e["buyer"] for e in evs),
            "no_top5": stats(np.sort(allx)[:-5] if len(allx) > 5 else []), "stopped": sum(e["stopped"] for e in evs)}


def study(fetch, register=None, hist: Path | None = None, binance: dict | None = None, lo: date = LO,
          hi: date = HI) -> dict:
    if register is not None:
        register([TRIAL])                                   # before the first candle
    coins = products(fetch(API))
    close, traded, failed = table_of(coins, fetch, lo, hi)
    evs, left = events(coins, close, traded, binance if binance is not None else binance_first(coins, hist), lo)
    return {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "products": len(coins), "failed": failed,
            "left_out": left, "n_old": [min((e["n_old"] for e in evs), default=0),
                                         max((e["n_old"] for e in evs), default=0)], **judge(evs), "events": evs}


# ---------------------------------------------------------------- the results file

HEAD = """# cb_listing_t7 (T7): is a coin freshly listed on Coinbase one to leave alone for a month?

Pre-registered in `results/cb_listing_t7_prereg.md` (committed before the code). Code: `lab.experiments.cb_listing_t7`,
tests `tests/test_cb_listing_t7.py`. Paper only, history only, no order. The part below the marker is generated.
"""


def _f(x, f: str = "{:.2f}") -> str:
    return "n/a" if x is None or not math.isfinite(x) else f.format(x)


def _p(x) -> str:
    return _f(None if x is None else x * 100, "{:+.1f} %")


def _row(label: str, s: dict) -> dict:
    return {"": label, "events": s["n"], "mean": _p(s["mean"]), "median": _p(s["median"]),
            "above 0": _f(None if s["above"] is None else s["above"] * 100, "{:.0f} %"), "t": _f(s["t"])}


def markdown(o: dict) -> str:
    cols = ["", "events", "mean", "median", "above 0", "t"]
    left = ", ".join(f"{k} {len(v) if isinstance(v, list) else v}" for k, v in o["left_out"].items())
    md = [f"Coinbase Exchange's public daily candles of {o['products']} USD products, {LO} to {day(idx(HI) - 1)}, fetched "
          f"once; {len(o['failed'])} did not answer{' (' + ', '.join(o['failed']) + ')' if o['failed'] else ''}. Left "
          f"out: {left}. Older coins per event: {o['n_old'][0]} to {o['n_old'][1]}. One trial, `{o['trial']}`.\n",
          f"**Verdict: {'PASS' if o['pass'] else 'FAIL'}** (30 days from the close of the first full day, against "
          "Coinbase's coins listed a year or more)\n",
          dc.table(o["rules"], ["rule", "value", "pass"]),
          "\n## Excess over the older coins, 30 days\n",
          dc.table([_row("all", o["pooled"])] + [_row(str(y), s) for y, s in o["years"].items()] +
                   [_row("from 2025", o["recent"]), _row("unseen by W6", o["unseen"]), _row("W6 could see", o["seen"]),
                    _row("without the five largest winners", o["no_top5"])], cols),
          "\n## The same coins three months later (events with both windows)\n",
          dc.table([_row("first month", o["pair_first"]), _row("fourth month", o["pair_later"]),
                    _row("difference", o["pair"])], cols),
          "\n## Other views, not judged\n",
          dc.table([_row(f"excess over {h} day{'s' if h > 1 else ''}", s) for h, s in o["views"].items()] +
                   [_row("excess over BTC, 30 days", o["btc"]), _row("the coins' own return, 30 days", o["raw"]),
                    _row("the older coins' return, 30 days", o["old"]),
                    _row("a buyer's return after 0.50 % a side", o["buyer"])], cols),
          f"\n{o['stopped']} events had a day without a trade inside the 30 days.\n",
          "## What follows\n",
          "Pass: a written proposal that books picking coins on Coinbase leave a coin out until 31 days after its first "
          "day there; nothing is switched." if o["pass"] else
          "Fail: the idea ends; no day, age, benchmark, coin list or variant is tried after these numbers."]
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import data, metrics
    from ..collect import pit
    argv = sys.argv[1:] if argv is None else argv
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1h"
    pit.UA = "python-research"                              # this process only: a plain client name
    o = study(pit.paced(0.15), metrics.register, hist)
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=str), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
