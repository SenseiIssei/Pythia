"""The Upbit fade's 49 Hyperliquid events at Hyperliquid's own prices and hourly funding, beside their Binance returns.

Pre-registered in results/upbit_fade_hl_prices_prereg.md; results in results/upbit_fade_hl_prices.md and .json. A
measurement of returns already known on Binance, no new evidence: 0 trials, no account, key, order or book.

    python -m lab.experiments.upbit_fade_hl_prices              the run, then
    python -m lab.experiments.upbit_fade_hl_prices_check        the second program, which must agree
    python -m lab.experiments.upbit_fade_hl_prices --report     results/upbit_fade_hl_prices.md again from the .json

Reads the stored files only (<data>/hist/binance_um, free/hl_perps_1d, free/perps_all/hyperliquid/funding), of
Hyperliquid the event coins and BTC, everything cut at 2026-07-01 00:00 UTC (the lockbox is not read).
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from ..collect import pit
from ..paper.upbit_fade import hl_of
from . import director_common as dc
from . import upbit_listing_fade as U

NAME = "upbit_fade_hl_prices"
PREREG = f"results/{NAME}_prereg.md"
HOUR_US = 3_600_000_000
COST, BOOK_COST = U.COST, 0.0026                # of N a round trip of the pair: the study's, the book's measured
SHORT_M, MAINT = 3.2, 1 / 6                     # the short's margin in N; half the initial margin at leverage 3
BAR, NEAR = 0.0150, 0.0200
SAME = 1e-12
PARTS = ("coin_px", "btc_px", "f_coin", "f_btc")
NAMES = dict(zip(PARTS, ("coin price", "BTC price", "coin funding", "BTC funding")))
SIZES = (5, 10, 20, 40)


# ---------------------------------------------------------------- the data

def candles(root: Path) -> pl.LazyFrame:
    return pl.scan_parquet(root / "free/hl_perps_1d/candles.parquet").filter(pl.col("ts_us") + U.DAY_US <= U.CUT_US)


def bars(root: Path, coin: str) -> pl.DataFrame:
    """The perp's stored daily candles before the lockbox, in upbit_listing_fade.bars' shape."""
    return (candles(root).filter(pl.col("coin") == coin).unique("ts_us", keep="first").sort("ts_us")
            .with_columns(day=pl.from_epoch("ts_us", time_unit="us").dt.date())
            .select("day", "open", "high", "close", "volume").collect())


def funding(root: Path, coin: str) -> list[tuple[int, float]]:
    """The perp's hourly settlements before the lockbox as (the full hour in us, rate)."""
    df = (pl.scan_parquet(root / "free/perps_all/hyperliquid/funding" / f"{coin}.parquet")
          .filter((pl.col("ts_us") < U.CUT_US) & pl.col("funding_rate").is_not_null())
          .with_columns(ts=(pl.col("ts_us") + HOUR_US // 2) // HOUR_US * HOUR_US)
          .unique("ts", keep="first").sort("ts").select("ts", "funding_rate").collect())
    return list(df.iter_rows())


def binance(root: Path, events: list[dict], stored: list[dict]) -> dict[str, dict]:
    """{market: the study's trade}, computed again; stops unless every stored field comes back."""
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    old, out = {(r["market"], r["day"]): r for r in stored}, {}
    for e in events:
        t, s = U.trade(e, (U.bars(root, e["perp"]), U.funding(root, e["perp"])), btc), old[e["market"], e["day"]]
        bad = [k for k in s if (abs(t[k] - s[k]) > SAME if isinstance(s[k], float) else t[k] != s[k])]
        if bad:
            raise SystemExit(f"{e['market']} {e['day']}: the stored Binance {', '.join(bad)} does not come back, the run stops")
        out[e["market"]] = t
    return out


# ---------------------------------------------------------------- one event

def why_out(b: pl.DataFrame, e: dict, hl: str, binance_close: float) -> str | None:
    """Why the event is none by the book's rules on Hyperliquid's candles up to d, or None."""
    d, coin = date.fromisoformat(e["day"]), e["market"].split("-", 1)[1]
    why = U.broken(b, d)
    if why:
        return why
    upbit = float(e["price_ratio"]) * binance_close / U.multiple(e["perp"], coin)
    one = float(b.filter(pl.col("day") == d)["close"][0]) / (1000.0 if hl == "k" + coin else 1.0)
    if abs(math.log(upbit / one)) > math.log(U.CLASH):
        return f"ticker clash ({upbit / one:.3g})"
    return None


def settled(rates: list[tuple[int, float]], closes: dict[date, float], d: date, x: date, own_day: bool = False
            ) -> tuple[list[tuple[int, float]], int]:
    """(each settlement after the close of d up to the close of x as (time, what a short of N at the close of d gets),
    how many of the hours have none). Notional: the last daily close before it, or with own_day the close of its day."""
    lo, hi = pit.us_of(d) + U.DAY_US, pit.us_of(x) + U.DAY_US
    out = []
    for ts, f in rates:
        if lo < ts <= hi:
            k = pit.day_of(ts - 1) if own_day else pit.day_of(ts) - timedelta(days=1)
            while k not in closes:
                k -= timedelta(days=1)
            out.append((ts, f * closes[k] / closes[d]))
    return out, (hi - lo) // HOUR_US - len(out)


def total(got: list[tuple[int, float]], miss: int) -> float:
    """The settlements' sum, a missing one at the mean of the ones there (the book's rule)."""
    if not got:
        raise SystemExit("no settlement inside a hold, the run stops")
    s = sum(v for _, v in got)
    return s + miss * s / len(got)


def margin(b: pl.DataFrame, got: list[tuple[int, float]], d: date, x: date, entry: float) -> dict:
    """The most of N the short needed on a day held: its high, the most funding paid net by that day's end, maintenance."""
    worst = {"need": -math.inf}
    for day, h in b.filter((pl.col("day") > d) & (pl.col("day") <= x)).select("day", "high").iter_rows():
        end, run, paid = pit.us_of(day) + U.DAY_US, 0.0, 0.0
        for ts, v in got:
            if ts <= end:
                run -= v
                paid = max(paid, run)
        need = h / entry - 1 + paid + h / entry * MAINT
        if need > worst["need"]:
            worst = {"need": need, "day": str(day), "high": h / entry - 1, "paid": paid}
    return {**worst, "possible": worst["need"] >= SHORT_M}


def venue_trade(e: dict, coin: tuple[pl.DataFrame, list], btc: tuple[pl.DataFrame, list]) -> dict:
    """The study's trade on Hyperliquid's closes, both legs' hourly funding, net at 40 bps and at the book's 26."""
    t = U.trade(e, coin, btc, COST)
    d, x = date.fromisoformat(e["day"]), date.fromisoformat(t["exit"])
    c, b = (dict(zip(p[0]["day"].to_list(), p[0]["close"].to_list())) for p in (coin, btc))
    (gc, mc), (gb, mb) = settled(coin[1], c, d, x), settled(btc[1], b, d, x)
    t |= {"f_coin": total(gc, mc), "f_btc": -total(gb, mb)}
    own = total(*settled(coin[1], c, d, x, True)) - total(*settled(btc[1], b, d, x, True))
    t["net"] = sum(t[k] for k in PARTS) - COST
    return {**{k: t[k] for k in ("market", "day", "exit", "why", *PARTS, "net", "peak")}, "net_book": t["net"] + COST - BOOK_COST,
            "f_own_day": own, "missing_hours": [mc, mb], "margin": margin(coin[0], gc, d, x, c[d])}


# ---------------------------------------------------------------- the statistics

def split(rows: list[dict], gone: list[dict]) -> dict:
    """The used events' mean on Hyperliquid less the Binance mean of all of them, in parts that add up to it."""
    n = len(rows)
    every = [r["binance"]["net"] for r in rows + gone]
    all_mean = math.fsum(every) / len(every)
    p = {k: math.fsum(r["diff"][k] for r in rows) / n for k in PARTS}
    miss = {g["market"]: (all_mean - g["binance"]["net"]) / n for g in gone}
    return {**p, "missing events": math.fsum(miss.values()), "per missing event": miss,
            "total": math.fsum(r["net"] for r in rows) / n - all_mean}


def reference(rows: list[dict], key: str) -> dict:
    """Mean, spread and the 5 to 95 % range of the mean of k events. A draw is a chain: an event drawn at random, the rest
    of its month in order, then whole months drawn at random; every position has the events' own mean."""
    rows = sorted(rows, key=lambda r: (r["day"], r["market"]))
    x, month = np.array([r[key] for r in rows]), [r["day"][:7] for r in rows]
    first = np.array([i for i in range(len(x)) if i == 0 or month[i] != month[i - 1]])
    last = np.array([i + 1 == len(x) or month[i + 1] != month[i] for i in range(len(x))])
    rng = np.random.default_rng(U.SEED)
    at, s, out = rng.integers(0, len(x), U.BOOT), np.zeros(U.BOOT), {}
    for k in range(1, max(SIZES) + 1):
        s += x[at]
        if k in SIZES:
            out[str(k)] = [float(v) for v in np.percentile(s / k, (5, 95))]
        at = np.where(last[at], first[rng.integers(0, len(first), U.BOOT)], at + 1)
    return {"events": len(x), "months": len(first), "mean": float(x.mean()), "sd": float(x.std(ddof=1)), "range_5_95": out}


def reading(mean: float, bn: float) -> dict:
    high, near = mean > BAR, abs(mean - bn) <= NEAR
    label = "does not carry over" if mean <= 0 else "carries over" if high and near else "weaker on the venue"
    return {"label": label, "above 150 bps": high, "within 200 bps of Binance": near, "diff": mean - bn}


# ---------------------------------------------------------------- the run

def run(root: Path | None = None, events: list[dict] | None = None, stored: list[dict] | None = None) -> dict:
    root = root or U.data_root()
    events = [e for e in (U.read_events() if events is None else events)
              if e["status"] == "event" and e["hyperliquid"] == "yes"]
    stored = json.loads((U.RESULTS / f"{U.NAME}.json").read_text(encoding="utf-8"))["events"] if stored is None else stored
    bn = binance(root, events, stored)                                  # before any Hyperliquid price
    U.log(f"{len(bn)} Binance returns come back as stored")
    live = set(candles(root).select("coin").unique().collect()["coin"].to_list())
    btc = (bars(root, "BTC"), funding(root, "BTC"))
    rows, gone = [], []
    for e in events:
        hl, d, b = hl_of(e["market"].split("-", 1)[1], live), date.fromisoformat(e["day"]), None
        if hl:
            b = bars(root, hl)
            close = float(U.bars(root, e["perp"], d)["close"][-1])
        why = why_out(b, e, hl, close) if hl else "no candles"
        base = {"market": e["market"], "day": e["day"], "hl": hl, "binance": {k: bn[e["market"]][k] for k in (*PARTS, "net", "peak")}}
        if why:
            gone.append({**base, "reason": why})
            continue
        t = venue_trade(e, (b, funding(root, hl)), btc)
        rows.append({**base, **t, "diff": {k: t[k] - base["binance"][k] for k in (*PARTS, "net")}})
    here = U.brief(rows)
    there = U.brief([{"net": r["binance"]["net"]} for r in rows])
    big = sorted(rows, key=lambda r: -abs(r["diff"]["net"]))[:5]
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": 0,
         "cost": COST, "book_cost": BOOK_COST, "reading": reading(here["mean"], there["mean"]),
         "summary": {"hyperliquid": here, "at the book's cost": U.brief([{"net": r["net_book"]} for r in rows]),
                     "binance, same events": there, "binance, all": U.brief(list(bn.values()))},
         "parts": {v: {k: float(np.mean([(r if v == "hyperliquid" else r["binance"])[k] for r in rows])) for k in PARTS}
                   for v in ("hyperliquid", "binance")},
         "split": split(rows, gone),
         "largest": [{"market": r["market"], "day": r["day"], "diff": r["diff"]["net"],
                      "part": max(PARTS, key=lambda k: abs(r["diff"][k])), "parts": {k: r["diff"][k] for k in PARTS}} for r in big],
         "abs_diff_median": float(np.median([abs(r["diff"]["net"]) for r in rows])),
         "own_day_mean": float(np.mean([r["f_own_day"] - r["f_coin"] - r["f_btc"] for r in rows])),
         "own_day_worst": max((r["f_own_day"] - r["f_coin"] - r["f_btc"] for r in rows), key=abs),
         "missing_hours": [sum(r["missing_hours"][i] for r in rows) for i in (0, 1)],
         "liquidation_possible": [r["market"] for r in rows if r["margin"]["possible"]],
         "forward_reference": {"note": "for lab.paper.upbit_fade's report; decides nothing. range_5_95: the mean of k events",
                               "at 26 bps (the book's net)": reference(rows, "net_book"),
                               "at 40 bps (the book's net_flat)": reference(rows, "net")},
         "events": rows, "dropped": gone}
    U.log(f"{len(rows)} events, {len(gone)} dropped, mean {here['mean'] * 1e4:+.0f} bps, Binance {there['mean'] * 1e4:+.0f}: "
          f"{o['reading']['label']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# The Upbit fade's Hyperliquid events at the venue's own prices and funding

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, a second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def markdown(o: dict) -> str:
    b, s, r = U._b, o["summary"], o["reading"]
    cols, k = ["set", "events", "mean", "median", "won", "t"], o["split"]
    ref = [{"cost": n, "mean": b(v["mean"]), "sd": f"{v['sd'] * 1e4:.0f}",
            **{f"{m} events": f"{b(v['range_5_95'][str(m)][0])} to {b(v['range_5_95'][str(m)][1])}" for m in SIZES}}
           for n, v in o["forward_reference"].items() if isinstance(v, dict)]
    worst = sorted(o["events"], key=lambda e: -e["margin"]["need"])[:5]
    ev = [{"market": e["market"], "day": e["day"], "Hyperliquid": b(e["net"]), "Binance": b(e["binance"]["net"]),
           "difference": b(e["diff"]["net"]), **{NAMES[p]: b(e["diff"][p]) for p in PARTS},
           "peak": f"{e['peak'] * 100:+.0f} %", "margin needed": f"{e['margin']['need']:.2f} N"} for e in o["events"]]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg. 0 trials.\n",
        f"## Reading: {r['label']}\n",
        dc.table([{"condition": "mean above 150 bps", "holds": r["above 150 bps"]},
                  {"condition": "within 200 bps of Binance on the same events", "holds": r["within 200 bps of Binance"]}],
                 ["condition", "holds"]),
        "\n## Result\n",
        dc.table([U._row("Hyperliquid, 40 bps", s["hyperliquid"]), U._row("Hyperliquid, 26 bps", s["at the book's cost"]),
                  U._row("Binance, the same events, 40 bps", s["binance, same events"]),
                  U._row("Binance, all of them, 40 bps", s["binance, all"])], cols),
        "\n## Events that drop out\n",
        dc.table([{"market": g["market"], "day": g["day"], "reason": g["reason"], "Binance": b(g["binance"]["net"])}
                  for g in o["dropped"]], ["market", "day", "reason", "Binance"]),
        "\n## The difference to Binance\n\nMeans; the parts add up to the total, Hyperliquid's mean less Binance's of all events.\n",
        dc.table([{"part": NAMES[p], "Hyperliquid": b(o["parts"]["hyperliquid"][p]), "Binance": b(o["parts"]["binance"][p]),
                   "difference": f"{k[p] * 1e4:+.1f}"} for p in PARTS]
                 + [{"part": n, "difference": f"{k[n] * 1e4:+.1f}"} for n in ("missing events", "total")],
                 ["part", "Hyperliquid", "Binance", "difference"]),
        f"\nMedian absolute difference of an event {o['abs_diff_median'] * 1e4:.0f} bps. The five largest:\n",
        dc.table([{"market": e["market"], "day": e["day"], "difference": b(e["diff"]), "largest part": NAMES[e["part"]],
                   **{NAMES[p]: b(e["parts"][p]) for p in PARTS}} for e in o["largest"]],
                 ["market", "day", "difference", "largest part", *NAMES.values()]),
        f"\nFunding: {o['missing_hours'][0]} hours of the coins and {o['missing_hours'][1]} of BTC are missing and filled with the "
        f"mean. On the close of the settlement's own day instead of the one before, the mean moves by "
        f"{o['own_day_mean'] * 1e4:+.1f} bps, one event by at most {abs(o['own_day_worst']) * 1e4:.0f}.\n",
        f"## The short's margin of {SHORT_M} N\n\nA liquidation was possible at a daily high in "
        f"{len(o['liquidation_possible'])} events. The five that needed most:\n",
        dc.table([{"market": e["market"], "day": e["day"], "on": e["margin"]["day"], "high": f"{e['margin']['high'] * 100:+.0f} %",
                   "funding paid": f"{e['margin']['paid'] * 100:.1f} %", "needed": f"{e['margin']['need']:.2f} N"} for e in worst],
                 ["market", "day", "on", "high", "funding paid", "needed"]),
        "\n## Reference for the forward report\n\nThe 5 to 95 % range of the mean of so many events, bootstrap over months "
        "(`forward_reference` in the json). It decides nothing.\n",
        dc.table(ref, ["cost", "mean", "sd", *(f"{m} events" for m in SIZES)]),
        "\n## Every event used\n\nNet at 40 bps; the parts are Hyperliquid less Binance.\n",
        dc.table(ev, ["market", "day", "Hyperliquid", "Binance", "difference", *NAMES.values(), "peak", "margin needed"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = U.RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
