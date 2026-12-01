"""F1: Hyperliquid's own 1 minute candles of BTC, ETH and SOL, hourly (results/stinkbid_f1_prereg.md).

    python -m lab.collect.hl_candles            one run (the job free-hl-candles: every hour at :50)
    python -m lab.collect.hl_candles --dry-run  fetch and print counts, write nothing

`candleSnapshot` with interval 1m per coin, from the newest stored minute (at most 3 days back, the API keeps about
5,000 candles) to now; only closed minutes. Stored point in time (lab.collect.pit) in free/hl_candles/m1.parquet, key
(coin, ts_us), ts_us the minute's open: open, high, low, close, volume. Health in free/hl_candles/health.json (the
feeds row hl-candles). Read by the paper book lab.paper.stinkbid.
"""

from __future__ import annotations

import argparse
import sys

import polars as pl

from . import pit

SOURCE = "hl_candles"
API = "https://api.hyperliquid.xyz/info"
COINS = ("BTC", "ETH", "SOL")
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


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    errors: dict[str, str] = {}
    got: list[dict] = []
    for coin in COINS:
        def one(coin=coin) -> None:
            last = pit.last_ts(SOURCE, "m1", by="coin", value=coin)
            lo = max(now - BACK_US, (last + MIN_US) if last is not None else 0)
            doc = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m",
                                                                 "startTime": lo // 1000, "endTime": now // 1000}})
            got.extend(rows(coin, doc, now))
        pit.step(errors, coin, one)
    if got:
        pit.append(SOURCE, "m1", pit.stamp(pl.DataFrame(got, schema=SCHEMA), now), ["coin", "ts_us"], dry)
    tables = {"m1": pit.table_health(SOURCE, "m1", ["open", "high", "low", "close"], pit.HOUR_US, now, by="coin")}
    return pit.write_health(SOURCE, tables, errors, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hl_candles -> {pit.FREE / SOURCE}", flush=True)
    return pit.exit_code(run(a.dry_run)["errors"], len(COINS))


if __name__ == "__main__":
    sys.exit(main())
