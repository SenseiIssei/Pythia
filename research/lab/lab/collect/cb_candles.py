"""C1: Coinbase's own 1 minute candles of BTC, ETH and SOL, hourly (results/stinkbid_c1_prereg.md).

    python -m lab.collect.cb_candles            one run (the job free-cb-candles: every hour at :52)
    python -m lab.collect.cb_candles --dry-run  fetch and print counts, write nothing

Coinbase Exchange's public candles (products/{coin}-USD/candles, granularity 60), from the newest stored minute (at
most 3 days back) to now, 300 minutes a request; only closed minutes. Coinbase answers [time s, low, high, open,
close, volume] rows, newest first, and leaves out minutes without a trade. Stored point in time (lab.collect.pit) in
free/cb_candles/m1.parquet, key (coin, ts_us), ts_us the minute's open. Health in free/cb_candles/health.json (the
feeds row cb-candles). Read by the paper book lab.paper.stinkbid_cb. No key.
"""

from __future__ import annotations

import argparse
import sys
import urllib.parse
from datetime import datetime, timezone

import polars as pl

from . import pit

SOURCE = "cb_candles"
API = "https://api.exchange.coinbase.com"
COINS = ("BTC", "ETH", "SOL")
MIN_US = 60_000_000
PAGE = 300                                                     # Coinbase's most candles a request
BACK_US = 3 * pit.DAY_US
SCHEMA = {"ts_us": pl.Int64, "coin": pl.Utf8, "open": pl.Float64, "high": pl.Float64, "low": pl.Float64,
          "close": pl.Float64, "volume": pl.Float64}


def _iso(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def url(coin: str, lo: int, hi: int) -> str:
    """Candles whose open lies in [lo, hi), as Coinbase's inclusive start and end."""
    q = urllib.parse.urlencode({"granularity": 60, "start": _iso(lo), "end": _iso(hi - MIN_US)})
    return f"{API}/products/{coin}-USD/candles?{q}"


def rows(coin: str, doc, now: int) -> list[dict]:
    if not isinstance(doc, list):
        raise ValueError(f"candles {coin}: unexpected answer")
    out = []
    for c in doc:
        t = int(c[0]) * 1_000_000
        if t + MIN_US <= now:                                  # closed minutes only
            out.append({"ts_us": t, "coin": coin, "low": float(c[1]), "high": float(c[2]), "open": float(c[3]),
                        "close": float(c[4]), "volume": float(c[5])})
    return out


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(0.5)
    now = now or pit.now_us()
    end = now - now % MIN_US                                   # the open minute is never asked for
    errors: dict[str, str] = {}
    got: list[dict] = []
    for coin in COINS:
        def one(coin=coin) -> None:
            last = pit.last_ts(SOURCE, "m1", by="coin", value=coin)
            lo = max(end - BACK_US, (last + MIN_US) if last is not None else 0)
            lo -= lo % MIN_US
            while lo < end:
                hi = min(end, lo + PAGE * MIN_US)
                got.extend(rows(coin, fetch(url(coin, lo, hi)), now))
                lo = hi
        pit.step(errors, coin, one)
    if got:
        df = pl.DataFrame(got, schema=SCHEMA).unique(["coin", "ts_us"], keep="first")
        pit.append(SOURCE, "m1", pit.stamp(df, now), ["coin", "ts_us"], dry)
    tables = {"m1": pit.table_health(SOURCE, "m1", ["open", "high", "low", "close"], pit.HOUR_US, now, by="coin")}
    return pit.write_health(SOURCE, tables, errors, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"cb_candles -> {pit.FREE / SOURCE}", flush=True)
    return pit.exit_code(run(a.dry_run)["errors"], len(COINS))


if __name__ == "__main__":
    sys.exit(main())
