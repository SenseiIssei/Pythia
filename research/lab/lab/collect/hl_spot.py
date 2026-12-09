"""P9: Hyperliquid's spot pairs that share an underlying with a perp, and both sides' daily candles, public endpoint only
(results/hl_basis_p9_prereg.md).

    python -m lab.collect.hl_spot            one run: the candidate pairs and every candle since each market's first
    python -m lab.collect.hl_spot --dry-run  fetch and print counts, write nothing

Candidates (the pre-registration's universe rule 1): `spotMeta` pairs quoted in USDC whose base token is named like a
perp in `meta` (delisted perps included), or "U" and a perp's name (Unit's bridged tokens), plus EXTRA (Unit tokens
named otherwise); kilo-priced perps (kPEPE and the like) are left out. Written to free/hl_spot/pairs.json at each run.
Candles: `candleSnapshot` at 1d for each candidate's spot pair (its spot name, @<index> or PURR/USDC) and its perp,
from START_MS; only closed days. Stored point in time (lab.collect.pit) in free/hl_spot/candles.parquet, key
(market, ts_us), ts_us the day's 00:00 UTC: kind (spot or perp), open, high, low, close, volume (base units), known
at the day's close (backfilled). One request a second. Health in free/hl_spot/health.json. Data only, no job yet:
the study lab.experiments.hl_basis_p9 reads it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

import polars as pl

from . import pit

SOURCE = "hl_spot"
API = "https://api.hyperliquid.xyz/info"
START_MS = 1672531200000                     # 2023-01-01, before Hyperliquid's first spot pair
EXTRA = {"UFART": "FARTCOIN", "UUUSPX": "SPX", "UVIRT": "VIRTUAL"}
SCHEMA = {"market": pl.Utf8, "kind": pl.Utf8, "ts_us": pl.Int64, "open": pl.Float64, "high": pl.Float64,
          "low": pl.Float64, "close": pl.Float64, "volume": pl.Float64}
DAY_MS = 86_400_000


def kilo(name: str) -> bool:
    return bool(re.fullmatch(r"k[A-Z0-9]+", name))


def candidates(spot_meta: dict, perp_meta: dict) -> list[dict]:
    """[{"pair", "token", "full_name", "perp", "perp_delisted"}] by the pair's index, as universe rule 1."""
    perps = {u["name"]: bool(u.get("isDelisted")) for u in (perp_meta or {}).get("universe") or []
             if u.get("name") and not kilo(u["name"])}
    tok = {t["index"]: t for t in (spot_meta or {}).get("tokens") or []}
    out = []
    for u in (spot_meta or {}).get("universe") or []:
        b, q = (u.get("tokens") or [None, None])[:2]
        if b not in tok or q not in tok or tok[q].get("name") != "USDC":
            continue
        name = tok[b].get("name") or ""
        perp = (name if name in perps else
                name[1:] if name.startswith("U") and name[1:] in perps else
                EXTRA.get(name) if EXTRA.get(name) in perps else None)
        if perp:
            out.append({"pair": u["name"], "index": u.get("index"), "token": name,
                        "full_name": tok[b].get("fullName"), "perp": perp, "perp_delisted": perps[perp]})
    return sorted(out, key=lambda r: (r["index"] is None, r["index"] or 0))


def candle_rows(market: str, kind: str, raw: list, now_ms: int) -> list[dict]:
    """The closed days of one candleSnapshot answer."""
    out = []
    for c in raw or []:
        t = int(c["t"])
        if t + DAY_MS > now_ms:
            continue
        out.append({"market": market, "kind": kind, "ts_us": t * 1000, "open": float(c["o"]), "high": float(c["h"]),
                    "low": float(c["l"]), "close": float(c["c"]), "volume": float(c["v"])})
    return out


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    now_ms = now // 1000
    errors: dict[str, str] = {}
    cands: list[dict] = []

    def meta() -> None:
        cands.extend(candidates(fetch(API, {"type": "spotMeta"}), fetch(API, {"type": "meta"})))
        print(f"  {len(cands)} candidate pairs", flush=True)
        if not dry:
            p = pit.FREE / SOURCE / "pairs.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"at_us": now, "pairs": cands}, indent=1), encoding="utf-8")
            os.replace(tmp, p)

    pit.step(errors, "meta", meta)
    markets = [(c["pair"], "spot") for c in cands] + [(p, "perp") for p in sorted({c["perp"] for c in cands})]
    rows: list[dict] = []
    for market, kind in markets:
        def one(market=market, kind=kind) -> None:
            raw = fetch(API, {"type": "candleSnapshot", "req": {"coin": market, "interval": "1d",
                                                                "startTime": START_MS, "endTime": now_ms}})
            rows.extend(candle_rows(market, kind, raw, now_ms))
        pit.step(errors, f"{kind}:{market}", one)
    if rows:
        df = pl.DataFrame(rows, schema=SCHEMA)
        df = pit.stamp(df, now, known=pl.col("ts_us") + pit.DAY_US, backfilled=True)
        pit.append(SOURCE, "candles", df, ["market", "ts_us"], dry)
    tables = {"candles": pit.table_health(SOURCE, "candles", list(SCHEMA), pit.DAY_US, now, by="market")}
    doc = pit.write_health(SOURCE, tables, errors, dry)
    return {**doc, "parts": 1 + len(markets)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hl_spot -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run)
    return pit.exit_code(doc["errors"], doc["parts"])


if __name__ == "__main__":
    sys.exit(main())
