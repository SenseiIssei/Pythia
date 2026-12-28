"""F1: Hyperliquid's own 1 minute candles of BTC, ETH and SOL, hourly (results/stinkbid_f1_prereg.md), and of the 17
coins of S1's extension, recording only (results/hl_candles_x17_prereg.md), and of HYPE for the record of Hyperliquid's
daily binaries (results/hip4_inputs_prereg.md).

    python -m lab.collect.hl_candles            one run (the job free-hl-candles: every hour at :50)
    python -m lab.collect.hl_candles --dry-run  fetch and print counts, write nothing

`candleSnapshot` with interval 1m per coin, from the newest stored minute (at most 3 days back, the API keeps about
5,000 candles) to now; only closed minutes. Stored point in time (lab.collect.pit) in free/hl_candles/m1.parquet, key
(coin, ts_us), ts_us the minute's open: open, high, low, close, volume. Health in free/hl_candles/health.json (the
feeds row hl-candles: red when a coin has a closed UTC day of the last 7, from its first full stored day on, under 99 %
of its 1,440 minutes, or the last closed day takes more than 2 MB; the reasons go in as the error of the part
`coverage`, which the feeds row and the overview already read). The paper book lab.paper.stinkbid reads BTC, ETH and
SOL only, lab.paper.stinkbid_f2 the 17. HYPE is no coin of either: it is asked after the 20 are stored, and its
coverage, gaps, age and errors are a note (`notes` in health.json), never red. The newest minute per coin and the
coverage come from one column scan of the file, not a read per coin.
"""

from __future__ import annotations

import argparse
import sys

import polars as pl

from . import pit

SOURCE = "hl_candles"
API = "https://api.hyperliquid.xyz/info"
X17 = ("AAVE", "ADA", "ATOM", "AVAX", "BCH", "DOGE", "DOT", "FIL", "LINK", "LTC", "NEAR", "kPEPE", "SUI", "TRX", "UNI",
       "XLM", "XRP")                                       # S1's extension as Hyperliquid spells it (PEPE per 1,000)
JUDGED = ("BTC", "ETH", "SOL") + X17                        # F1's and F2's coins, the feeds row is theirs
NOTED = ("HYPE",)                                          # recorded beside them, a note and never red
COINS = JUDGED + NOTED
MIN_COVER = 0.99                                           # of a closed UTC day's minutes, per coin
BUDGET_MB = 2.0                                            # a day
MIN_US = 60_000_000
BACK_US = 3 * pit.DAY_US
SCHEMA = {"ts_us": pl.Int64, "coin": pl.Utf8, "open": pl.Float64, "high": pl.Float64, "low": pl.Float64,
          "close": pl.Float64, "volume": pl.Float64}


def rows(coin: str, doc, now: int) -> list[dict]:
    if not isinstance(doc, list):
        raise ValueError(f"candleSnapshot {coin}: unexpected answer")
    out = []
    for c in doc:
        t = int(c["t"]) * 1000
        if t + MIN_US <= now:                                  # closed minutes only
            out.append({"ts_us": t, "coin": coin, "open": float(c["o"]), "high": float(c["h"]), "low": float(c["l"]),
                        "close": float(c["c"]), "volume": float(c["v"])})
    return out


def newest() -> dict[str, int]:
    """The newest stored minute per coin, from one scan of two columns."""
    p = pit.path(SOURCE, "m1")
    if not p.exists():
        return {}
    return dict(pl.scan_parquet(p).group_by("coin").agg(pl.col("ts_us").max()).collect().iter_rows())


def coverage(now: int) -> dict:
    """Per coin the lowest share of a closed UTC day's 1,440 minutes stored, over the last 7 days from the coin's
    first full stored day on (None before one); the last closed day's MB (file bytes times its share of rows); what
    turns the feeds row red and a note naming the coins under 100 %, both of JUDGED only, as are the newest minute (of
    the coin furthest behind) and the hours missing in 7 days (pit.table_health's rule); `own` the same for each coin of
    NOTED in words. Two columns scanned, the file never read whole."""
    p = pit.path(SOURCE, "m1")
    day = pit.DAY_US
    today = now - now % day
    lo = today - 7 * day
    first: dict[str, int] = {}
    got: dict[tuple[str, int], int] = {}
    mb = 0.0
    ends: dict[str, int] = {}
    holes: dict[str, set[int]] = {}
    if p.exists():
        lf = pl.scan_parquet(p).select("coin", "ts_us")
        first = dict(lf.group_by("coin").agg(pl.col("ts_us").min()).collect().iter_rows())
        ends = newest()
        hours = (lf.filter(pl.col("ts_us") >= now - pit.GAP_WINDOW_US)
                 .group_by("coin", (pl.col("ts_us") // pit.HOUR_US).alias("hour")).agg(pl.col("ts_us").min()).collect())
        holes = {g["coin"][0]: pit.missing_steps(g["ts_us"].to_list(), pit.HOUR_US, now) for g in hours.partition_by("coin")}
        n = (lf.filter((pl.col("ts_us") >= lo) & (pl.col("ts_us") < today))
             .group_by("coin", (pl.col("ts_us") // day).alias("day")).agg(pl.len().alias("n")).collect())
        got = {(c, d): k for c, d, k in n.iter_rows()}
        total = lf.select(pl.len()).collect().item()
        last = sum(k for (_, d), k in got.items() if d == today // day - 1)
        mb = p.stat().st_size / 1e6 * last / total if total else 0.0
    low: dict[str, float | None] = {}
    red: list[str] = []
    for coin in COINS:
        if coin not in first:
            low[coin] = None
            if coin in JUDGED:
                red.append(f"{coin} no minutes")
            continue
        full = -(-int(first[coin]) // day)                               # the first full day
        days = range(max(lo // day, full), today // day)
        low[coin] = min((got.get((coin, d), 0) / 1440 for d in days), default=None)
        if coin in JUDGED and low[coin] is not None and low[coin] < MIN_COVER:
            red.append(f"{coin} {low[coin]:.1%} of a day's minutes")
    if mb > BUDGET_MB:
        red.append(f"{mb:.2f} MB a day, budget {BUDGET_MB:g}")
    under = [f"{c} {low[c]:.1%}" for c in JUDGED if low[c] is not None and low[c] < 1]
    note = (f"{len(JUDGED)} coins, lowest closed day: " + (", ".join(under) + ", the others" if under else "all")
            + f" 100 %; {mb:.2f} MB a day")
    young = [c for c in JUDGED if low[c] is None and c in first]
    if young:
        note += f"; no full day yet: {', '.join(young)}"
    return {"coverage": {c: None if v is None else round(v, 4) for c, v in low.items()}, "mb_day": round(mb, 3),
            "red": red, "note": note, "last_ts_us": min((ends[c] for c in JUDGED if c in ends), default=None),
            "gaps": len(set().union(*(holes.get(c, set()) for c in JUDGED))),
            "own": {c: "no minutes stored" if c not in ends else
                    ("no full day yet" if low[c] is None else f"lowest closed day {low[c]:.1%}")
                    + f", {len(holes.get(c, ()))} hours missing in 7 days, newest minute {(now - ends[c]) // MIN_US} min old"
                    for c in NOTED}}


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    errors: dict[str, str] = {}
    failed: dict[str, str] = {}                                # NOTED's errors
    have = newest()
    for coins, errs in ((JUDGED, errors), (NOTED, failed)):
        got: list[dict] = []
        for coin in coins:
            def one(coin=coin) -> None:
                last = have.get(coin)
                lo = max(now - BACK_US, (last + MIN_US) if last is not None else 0)
                doc = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m",
                                                                     "startTime": lo // 1000, "endTime": now // 1000}})
                got.extend(rows(coin, doc, now))
            pit.step(errs, coin, one)
        if got:
            pit.append(SOURCE, "m1", pit.stamp(pl.DataFrame(got, schema=SCHEMA), now), ["coin", "ts_us"], dry)
    cov = coverage(now)
    notes = {c: text + (f"; {failed[c]}" if c in failed else "") for c, text in cov.pop("own").items()}
    if cov["red"]:
        errors["coverage"] = "; ".join(cov["red"])[:300]
    tables = {"m1": pit.table_health(SOURCE, "m1", ["open", "high", "low", "close"], pit.HOUR_US, now, by="coin")
              | cov}
    return pit.write_health(SOURCE, tables, errors, dry, notes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hl_candles -> {pit.FREE / SOURCE}", flush=True)
    errors = run(a.dry_run)["errors"]
    return pit.exit_code({k: v for k, v in errors.items() if k != "coverage"}, len(JUDGED))   # red, not failed


if __name__ == "__main__":
    sys.exit(main())
