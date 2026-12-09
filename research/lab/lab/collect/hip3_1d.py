"""Q1: daily candles and hourly funding of xyz's HIP-3 perps, live and delisted, public endpoint only
(results/hip3_weekend_q1_prereg.md).

    python -m lab.collect.hip3_1d                    one run: xyz's meta, every market's daily candles, the funding
                                                     of the markets lab.experiments.hip3_weekend_q1 can use
    python -m lab.collect.hip3_1d --until 2026-07-01 funding only before that day (fewer requests)
    python -m lab.collect.hip3_1d --coins GOLD       only these markets (names without the dex prefix)
    python -m lab.collect.hip3_1d --hourly-from 2026-05-15   also hourly closes of the funding markets (R1)
    python -m lab.collect.hip3_1d --dry-run          fetch and print counts, write nothing

`meta` of dex xyz (isDelisted marks the delisted) to free/hip3_1d/meta.json. `candleSnapshot` at 1d per market from
START_MS, closed days only, into free/hip3_1d/candles.parquet, key (coin, ts_us): open, high, low, close, volume (base
units), known at the day's close (backfilled). `fundingHistory` per market of funding_coins() (500 rows a page, paged
from START_MS) into free/hip3_1d/funding.parquet, key (coin, ts_us): funding_rate (positive: the longs pay), known at
the settlement. With --hourly-from, `candleSnapshot` at 1h of the same markets from that day (the API keeps about the
last 5,000 hours) into free/hip3_1d/hourly.parquet, key (coin, ts_us): close, known at the hour's end (R1,
results/hip3_carry_r1_prereg.md). One request every PAUSE seconds. Health in free/hip3_1d/health.json. Data only, no job.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

import polars as pl

from . import pit

SOURCE = "hip3_1d"
API = "https://api.hyperliquid.xyz/info"
DEX = "xyz"
START_MS = 1759276800000                     # 2025-10-01, before xyz's first candle
PAUSE = 0.5
DAY_MS = 86_400_000
PAGE = 500
CANDLES = {"coin": pl.Utf8, "ts_us": pl.Int64, "open": pl.Float64, "high": pl.Float64, "low": pl.Float64,
           "close": pl.Float64, "volume": pl.Float64}
FUNDING = {"coin": pl.Utf8, "ts_us": pl.Int64, "funding_rate": pl.Float64}
HOURLY = {"coin": pl.Utf8, "ts_us": pl.Int64, "close": pl.Float64}
HOUR_MS = 3_600_000


def markets(meta: dict) -> list[dict]:
    """[{"coin", "delisted"}] in meta's order (names with the dex prefix, as the API wants them)."""
    return [{"coin": u["name"], "delisted": bool(u.get("isDelisted"))} for u in (meta or {}).get("universe") or []
            if u.get("name")]


def candle_rows(coin: str, raw: list, now_ms: int) -> list[dict]:
    """The closed days of one candleSnapshot answer."""
    return [{"coin": coin, "ts_us": int(c["t"]) * 1000, "open": float(c["o"]), "high": float(c["h"]),
             "low": float(c["l"]), "close": float(c["c"]), "volume": float(c["v"])}
            for c in raw or [] if int(c["t"]) + DAY_MS <= now_ms]


def funding_rows(coin: str, fetch, end_ms: int) -> list[dict]:
    """Every funding settlement of one market from START_MS to before end_ms, paged."""
    out, start = [], START_MS
    while start < end_ms:
        page = fetch(API, {"type": "fundingHistory", "coin": coin, "startTime": start, "endTime": end_ms}) or []
        rows = [{"coin": coin, "ts_us": int(r["time"]) * 1000, "funding_rate": float(r["fundingRate"])}
                for r in page if int(r["time"]) < end_ms]
        out += rows
        if len(page) < PAGE or not rows:
            break
        start = int(page[-1]["time"]) + 1
    return out


def hourly_rows(coin: str, raw: list, end_ms: int) -> list[dict]:
    """Closed hours before end_ms."""
    return [{"coin": coin, "ts_us": int(c["t"]) * 1000, "close": float(c["c"])} for c in raw or []
            if int(c["t"]) + HOUR_MS <= end_ms]


def funding_coins() -> set[str]:
    """Q1's universe, Q3's gold leg and R3's commodities (results/hip3_commodity_r3_prereg.md)."""
    from ..experiments.hip3_commodity_r3 import UNIVERSE as COMMODITIES
    from ..experiments.hip3_gold_q3 import GOLD
    from ..experiments.hip3_weekend_q1 import UNIVERSE
    return {f"{DEX}:{c}" for c in UNIVERSE + COMMODITIES} | {GOLD}


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None, until: date | None = None,
        coins: list[str] | None = None, hourly_from: date | None = None) -> dict:
    fetch = fetch or pit.paced(PAUSE)
    now = now or pit.now_us()
    now_ms = now // 1000
    end_ms = min(now_ms, pit.us_of(until) // 1000) if until else now_ms
    errors: dict[str, str] = {}
    listed: list[dict] = []

    def meta() -> None:
        ms = markets(fetch(API, {"type": "meta", "dex": DEX}))
        listed.extend(m for m in ms if coins is None or m["coin"].split(":", 1)[1] in coins)
        print(f"  {len(listed)} markets ({sum(p['delisted'] for p in listed)} delisted)", flush=True)
        if not dry and coins is None:
            p = pit.FREE / SOURCE / "meta.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"at_us": now, "dex": DEX, "markets": listed}, indent=1), encoding="utf-8")
            os.replace(tmp, p)

    pit.step(errors, "meta", meta)
    cands: list[dict] = []
    funds: list[dict] = []
    hours: list[dict] = []
    want = funding_coins()
    for p in listed:
        def one(coin=p["coin"]) -> None:
            raw = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1d", "startTime": START_MS,
                                                                "endTime": now_ms}})
            cands.extend(candle_rows(coin, raw, now_ms))
            if coin in want:
                funds.extend(funding_rows(coin, fetch, end_ms))
                if hourly_from:
                    raw = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h",
                                                                        "startTime": pit.us_of(hourly_from) // 1000,
                                                                        "endTime": end_ms}})
                    hours.extend(hourly_rows(coin, raw, end_ms))
        pit.step(errors, p["coin"], one)
    if cands:
        df = pit.stamp(pl.DataFrame(cands, schema=CANDLES), now, known=pl.col("ts_us") + pit.DAY_US, backfilled=True)
        pit.append(SOURCE, "candles", df, ["coin", "ts_us"], dry)
    if funds:
        df = pit.stamp(pl.DataFrame(funds, schema=FUNDING), now, known=pl.col("ts_us"), backfilled=True)
        pit.append(SOURCE, "funding", df, ["coin", "ts_us"], dry)
    if hours:
        df = pit.stamp(pl.DataFrame(hours, schema=HOURLY), now, known=pl.col("ts_us") + pit.HOUR_US, backfilled=True)
        pit.append(SOURCE, "hourly", df, ["coin", "ts_us"], dry)
    print(f"  {len(cands)} candles, {len(funds)} funding rows, {len(hours)} hourly closes", flush=True)
    tables = {"candles": pit.table_health(SOURCE, "candles", list(CANDLES), pit.DAY_US, now, by="coin")}
    doc = pit.write_health(SOURCE, tables, errors, dry)
    return {**doc, "parts": 1 + len(listed)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    ap.add_argument("--until", type=date.fromisoformat, help="funding only before this UTC day")
    ap.add_argument("--coins", help="comma separated markets without the dex prefix (meta.json is then not written)")
    ap.add_argument("--hourly-from", type=date.fromisoformat, help="also hourly closes of the funding markets")
    a = ap.parse_args(argv)
    print(f"hip3_1d -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, until=a.until, coins=a.coins.split(",") if a.coins else None, hourly_from=a.hourly_from)
    return pit.exit_code(doc["errors"], doc["parts"])


if __name__ == "__main__":
    sys.exit(main())
