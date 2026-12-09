"""N3: daily candles of every Hyperliquid perp, live and delisted, public endpoint only
(results/hl_listing_short_n3_prereg.md).

    python -m lab.collect.hl_perps_1d            one run: `meta`, then every perp's candles since its first
    python -m lab.collect.hl_perps_1d --coins PAXG   only these perps (meta.json is then not written)
    python -m lab.collect.hl_perps_1d --dry-run  fetch and print counts, write nothing

`meta` lists the perps (isDelisted marks the delisted ones); written to free/hl_perps_1d/meta.json at each run.
`candleSnapshot` at 1d per perp from START_MS; only closed days. Stored point in time (lab.collect.pit) in
free/hl_perps_1d/candles.parquet, key (coin, ts_us), ts_us the day's 00:00 UTC: open, high, low, close, volume (base
units), known at the day's close (backfilled). One request every PAUSE seconds. Health in free/hl_perps_1d/health.json.
Data only, no job yet: the study lab.experiments.hl_listing_short_n3 reads it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import polars as pl

from . import pit

SOURCE = "hl_perps_1d"
API = "https://api.hyperliquid.xyz/info"
START_MS = 1672531200000                     # 2023-01-01, before Hyperliquid's first perp candle
PAUSE = 0.5
DAY_MS = 86_400_000
SCHEMA = {"coin": pl.Utf8, "ts_us": pl.Int64, "open": pl.Float64, "high": pl.Float64, "low": pl.Float64,
          "close": pl.Float64, "volume": pl.Float64}


def perps(meta: dict) -> list[dict]:
    """[{"coin", "delisted"}] in meta's order."""
    return [{"coin": u["name"], "delisted": bool(u.get("isDelisted"))} for u in (meta or {}).get("universe") or []
            if u.get("name")]


def candle_rows(coin: str, raw: list, now_ms: int) -> list[dict]:
    """The closed days of one candleSnapshot answer."""
    return [{"coin": coin, "ts_us": int(c["t"]) * 1000, "open": float(c["o"]), "high": float(c["h"]),
             "low": float(c["l"]), "close": float(c["c"]), "volume": float(c["v"])}
            for c in raw or [] if int(c["t"]) + DAY_MS <= now_ms]


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None,
        coins: list[str] | None = None) -> dict:
    fetch = fetch or pit.paced(PAUSE)
    now = now or pit.now_us()
    now_ms = now // 1000
    errors: dict[str, str] = {}
    listed: list[dict] = []

    def meta() -> None:
        listed.extend(p for p in perps(fetch(API, {"type": "meta"})) if coins is None or p["coin"] in coins)
        print(f"  {len(listed)} perps ({sum(p['delisted'] for p in listed)} delisted)", flush=True)
        if not dry and coins is None:
            p = pit.FREE / SOURCE / "meta.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"at_us": now, "perps": listed}, indent=1), encoding="utf-8")
            os.replace(tmp, p)

    pit.step(errors, "meta", meta)
    rows: list[dict] = []
    for p in listed:
        def one(coin=p["coin"]) -> None:
            raw = fetch(API, {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1d", "startTime": START_MS,
                                                                "endTime": now_ms}})
            rows.extend(candle_rows(coin, raw, now_ms))
        pit.step(errors, p["coin"], one)
    if rows:
        df = pit.stamp(pl.DataFrame(rows, schema=SCHEMA), now, known=pl.col("ts_us") + pit.DAY_US, backfilled=True)
        pit.append(SOURCE, "candles", df, ["coin", "ts_us"], dry)
    tables = {"candles": pit.table_health(SOURCE, "candles", list(SCHEMA), pit.DAY_US, now, by="coin")}
    doc = pit.write_health(SOURCE, tables, errors, dry)
    return {**doc, "parts": 1 + len(listed)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    ap.add_argument("--coins", help="comma separated perps (meta.json is then not written)")
    a = ap.parse_args(argv)
    print(f"hl_perps_1d -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, coins=a.coins.split(",") if a.coins else None)
    return pit.exit_code(doc["errors"], doc["parts"])


if __name__ == "__main__":
    sys.exit(main())
