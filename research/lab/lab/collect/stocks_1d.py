"""R1: daily closes, adjusted closes and split events of US stocks and ETFs from Yahoo's public chart API
(results/hip3_carry_r1_prereg.md). No key, no account.

    python -m lab.collect.stocks_1d                  one run: the symbols lab.experiments.hip3_carry_r1 uses
    python -m lab.collect.stocks_1d --symbols TSLA   only these
    python -m lab.collect.stocks_1d --dry-run        fetch and print counts, write nothing

`v8/finance/chart` at 1d with dividends and splits from START (2025-09-01) to now, one request per symbol, one every
PAUSE seconds. Into free/stocks_1d/closes.parquet, key (coin, ts_us), ts_us the trading day's 00:00 UTC: close (as
traded), adjclose (splits and dividends), known at the next day's 00:00 UTC (the US close is at 20:00 or 21:00 UTC;
backfilled); a day still trading (today) is left out. Split events into free/stocks_1d/splits.parquet, key (coin,
ts_us): numerator, denominator. Health in free/stocks_1d/health.json. Data only, no job.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime, timezone

import polars as pl

from . import pit

SOURCE = "stocks_1d"
URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{}?period1={}&period2={}&interval=1d"
       "&events=div%7Csplit&includeAdjustedClose=true")
START = date(2025, 9, 1)
PAUSE = 0.5
CLOSES = {"coin": pl.Utf8, "ts_us": pl.Int64, "close": pl.Float64, "adjclose": pl.Float64}
SPLITS = {"coin": pl.Utf8, "ts_us": pl.Int64, "numerator": pl.Float64, "denominator": pl.Float64}


def symbols() -> list[str]:
    from ..experiments.hip3_carry_r1 import STOCKS
    return list(STOCKS)


def parse(sym: str, payload: dict, now_us: int) -> tuple[list[dict], list[dict]]:
    """Closed trading days and split events of one chart answer."""
    r = payload["chart"]["result"][0]
    ts = r.get("timestamp") or []
    q = r["indicators"]["quote"][0]["close"]
    adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or [None] * len(ts)
    today = pit.day_of(now_us)
    rows = []
    for t, c, a in zip(ts, q, adj):
        d = datetime.fromtimestamp(t, timezone.utc).date()
        if c is None or a is None or c <= 0 or a <= 0 or d >= today:
            continue
        rows.append({"coin": sym, "ts_us": pit.us_of(d), "close": float(c), "adjclose": float(a)})
    splits = []
    for s in (r.get("events") or {}).get("splits", {}).values():
        d = datetime.fromtimestamp(int(s["date"]), timezone.utc).date()
        splits.append({"coin": sym, "ts_us": pit.us_of(d), "numerator": float(s["numerator"]),
                       "denominator": float(s["denominator"])})
    return rows, splits


def get(url: str) -> dict:
    time.sleep(PAUSE)
    return pit.request(url)


def run(dry: bool = False, fetch=None, now: int | None = None, syms: list[str] | None = None) -> dict:
    fetch = fetch or get
    now = now or pit.now_us()
    errors: dict[str, str] = {}
    closes: list[dict] = []
    splits: list[dict] = []
    syms = syms or symbols()
    for s in syms:
        def one(s=s) -> None:
            a, b = parse(s, fetch(URL.format(s, pit.us_of(START) // 1_000_000, now // 1_000_000)), now)
            closes.extend(a)
            splits.extend(b)
        pit.step(errors, s, one)
    if closes:
        df = pit.stamp(pl.DataFrame(closes, schema=CLOSES), now, known=pl.col("ts_us") + pit.DAY_US, backfilled=True)
        pit.append(SOURCE, "closes", df, ["coin", "ts_us"], dry)
    if splits:
        df = pit.stamp(pl.DataFrame(splits, schema=SPLITS), now, known=pl.col("ts_us"), backfilled=True)
        pit.append(SOURCE, "splits", df, ["coin", "ts_us"], dry)
    print(f"  {len(syms)} symbols, {len(closes)} closes, {len(splits)} splits, {len(errors)} errors", flush=True)
    tables = {"closes": pit.table_health(SOURCE, "closes", list(CLOSES), pit.DAY_US, now, by="coin")}
    doc = pit.write_health(SOURCE, tables, errors, dry)
    return {**doc, "parts": len(syms)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lab.collect.stocks_1d")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--symbols", help="comma separated")
    a = ap.parse_args(argv)
    print(f"stocks_1d -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, syms=a.symbols.split(",") if a.symbols else None)
    return pit.exit_code(doc["errors"], doc["parts"])


if __name__ == "__main__":
    sys.exit(main())
