"""F1: Hyperliquid's own 1 minute candles of BTC, ETH and SOL, hourly (results/stinkbid_f1_prereg.md), and of the 17
coins of S1's extension, recording only (results/hl_candles_x17_prereg.md).

    python -m lab.collect.hl_candles            one run (the job free-hl-candles: every hour at :50)
    python -m lab.collect.hl_candles --dry-run  fetch and print counts, write nothing

`candleSnapshot` with interval 1m per coin, from the newest stored minute (at most 3 days back, the API keeps about
5,000 candles) to now; only closed minutes. Stored point in time (lab.collect.pit) in free/hl_candles/m1.parquet, key
(coin, ts_us), ts_us the minute's open: open, high, low, close, volume. Health in free/hl_candles/health.json (the
feeds row hl-candles: red when a coin has a closed UTC day of the last 7, from its first full stored day on, under 99 %
of its 1,440 minutes, or the last closed day takes more than 2 MB; the reasons go in as the error of the part
`coverage`, which the feeds row and the overview already read). The paper book lab.paper.stinkbid reads BTC, ETH and
SOL only. The newest minute per coin and the coverage come from one column scan of the file, not a read per coin.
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
COINS = ("BTC", "ETH", "SOL") + X17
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
    turns the feeds row red; a note naming the coins under 100 %. Two columns scanned, the file never read whole."""
    p = pit.path(SOURCE, "m1")
    day = pit.DAY_US
    today = now - now % day
    lo = today - 7 * day
    first: dict[str, int] = {}
    got: dict[tuple[str, int], int] = {}
    mb = 0.0
    if p.exists():
        lf = pl.scan_parquet(p).select("coin", "ts_us")
        first = dict(lf.group_by("coin").agg(pl.col("ts_us").min()).collect().iter_rows())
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
            red.append(f"{coin} no minutes")
            continue
        full = -(-int(first[coin]) // day)                               # the first full day
        days = range(max(lo // day, full), today // day)
        low[coin] = min((got.get((coin, d), 0) / 1440 for d in days), default=None)
        if low[coin] is not None and low[coin] < MIN_COVER:
            red.append(f"{coin} {low[coin]:.1%} of a day's minutes")
    if mb > BUDGET_MB:
        red.append(f"{mb:.2f} MB a day, budget {BUDGET_MB:g}")
    under = [f"{c} {v:.1%}" for c, v in low.items() if v is not None and v < 1]
    note = (f"{len(COINS)} coins, lowest closed day: " + (", ".join(under) + ", the others" if under else "all")
            + f" 100 %; {mb:.2f} MB a day")
    young = [c for c in COINS if low[c] is None and c in first]
    if young:
        note += f"; no full day yet: {', '.join(young)}"
    return {"coverage": {c: None if v is None else round(v, 4) for c, v in low.items()}, "mb_day": round(mb, 3),
            "red": red, "note": note}


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    errors: dict[str, str] = {}
    got: list[dict] = []
    have = newest()
    for coin in COINS:
        def one(coin=coin) -> None:
            last = have.get(coin)
            lo = max(now - BACK_US, (last + MIN_US) if last is not None else 0)
            doc = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m",
                                                                 "startTime": lo // 1000, "endTime": now // 1000}})
            got.extend(rows(coin, doc, now))
        pit.step(errors, coin, one)
    if got:
        pit.append(SOURCE, "m1", pit.stamp(pl.DataFrame(got, schema=SCHEMA), now), ["coin", "ts_us"], dry)
    cov = coverage(now)
    if cov["red"]:
        errors["coverage"] = "; ".join(cov["red"])[:300]
    tables = {"m1": pit.table_health(SOURCE, "m1", ["open", "high", "low", "close"], pit.HOUR_US, now, by="coin")
              | cov}
    return pit.write_health(SOURCE, tables, errors, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hl_candles -> {pit.FREE / SOURCE}", flush=True)
    errors = run(a.dry_run)["errors"]
    return pit.exit_code({k: v for k, v in errors.items() if k != "coverage"}, len(COINS))   # red, not failed


if __name__ == "__main__":
    sys.exit(main())
