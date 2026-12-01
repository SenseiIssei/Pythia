"""C3: every HIP-3 dex's markets on Hyperliquid, hourly, public endpoint only (results/hip3_leaders_prereg.md).

    python -m lab.collect.hip3            one run: a row per market of every builder dex
    python -m lab.collect.hip3 --dry-run  fetch and print counts, write nothing

`perpDexs` lists the dexes (the first entry, null, is the main dex, which free-hyperliquid records). Per dex one
`meta` and one `metaAndAssetCtxs` call with `dex`. Stored point in time (lab.collect.pit) in free/hip3/ctx.parquet,
key (coin, ts_us), ts_us the run's hour: dex, coin, funding (hourly rate), premium, oracle, mark, mid, impact_bid,
impact_ask, open_interest, day_ntl_vlm, growth_mode, fee_scale, max_leverage, delisted. Health in
free/hip3/health.json (the feeds row hip3). Data only: nothing reads it until C3 is judged after 30 days.
"""

from __future__ import annotations

import argparse
import sys

import polars as pl

from . import pit

SOURCE = "hip3"
API = "https://api.hyperliquid.xyz/info"
COLS = ["dex", "coin", "funding", "premium", "oracle", "mark", "mid", "impact_bid", "impact_ask", "open_interest",
        "day_ntl_vlm", "growth_mode", "fee_scale", "max_leverage", "delisted"]
SCHEMA = {"ts_us": pl.Int64, "dex": pl.Utf8, "coin": pl.Utf8, "funding": pl.Float64, "premium": pl.Float64,
          "oracle": pl.Float64, "mark": pl.Float64, "mid": pl.Float64, "impact_bid": pl.Float64,
          "impact_ask": pl.Float64, "open_interest": pl.Float64, "day_ntl_vlm": pl.Float64, "growth_mode": pl.Utf8,
          "fee_scale": pl.Float64, "max_leverage": pl.Float64, "delisted": pl.Boolean}


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def dexes(doc) -> list[str]:
    """The builder dexes' names (the main dex, null, left out)."""
    if not isinstance(doc, list):
        raise ValueError("perpDexs: unexpected answer")
    return [d["name"] for d in doc if isinstance(d, dict) and d.get("name")]


def rows(dex: str, meta: dict, ctx_doc, hour_us: int) -> list[dict]:
    if not isinstance(ctx_doc, list) or len(ctx_doc) != 2:
        raise ValueError(f"metaAndAssetCtxs {dex}: unexpected answer")
    uni = (meta or {}).get("universe") or ctx_doc[0].get("universe") or []
    out = []
    for u, c in zip(uni, ctx_doc[1]):
        imp = c.get("impactPxs") or [None, None]
        out.append({"ts_us": hour_us, "dex": dex, "coin": u.get("name"), "funding": _f(c.get("funding")),
                    "premium": _f(c.get("premium")), "oracle": _f(c.get("oraclePx")), "mark": _f(c.get("markPx")),
                    "mid": _f(c.get("midPx")), "impact_bid": _f(imp[0]), "impact_ask": _f(imp[1] if len(imp) > 1
                                                                                       else None),
                    "open_interest": _f(c.get("openInterest")), "day_ntl_vlm": _f(c.get("dayNtlVlm")),
                    "growth_mode": u.get("growthMode"), "fee_scale": _f(u.get("deployerFeeScale")),
                    "max_leverage": _f(u.get("maxLeverage")), "delisted": bool(u.get("isDelisted"))})
    return out


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    hour = now - now % pit.HOUR_US
    errors: dict[str, str] = {}
    names: list[str] = []
    got: list[dict] = []

    def do_dexes() -> None:
        names.extend(dexes(fetch(API, {"type": "perpDexs"})))

    pit.step(errors, "dexes", do_dexes)
    for d in names:
        pit.step(errors, f"dex:{d}", lambda d=d: got.extend(rows(d, fetch(API, {"type": "meta", "dex": d}),
                                                                 fetch(API, {"type": "metaAndAssetCtxs", "dex": d}),
                                                                 hour)))
    if got:
        df = pit.stamp(pl.DataFrame(got, schema=SCHEMA), now)
        pit.append(SOURCE, "ctx", df, ["coin", "ts_us"], dry)
    elif not errors:
        errors["ctx"] = "no market in any dex"
    tables = {"ctx": pit.table_health(SOURCE, "ctx", COLS, pit.HOUR_US, now, by="coin")}
    return pit.write_health(SOURCE, tables, errors, dry, notes={"dexes": ", ".join(names)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hip3 -> {pit.FREE / SOURCE}", flush=True)
    res = run(a.dry_run)
    return 1 if "dexes" in res["errors"] or "ctx" in res["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
