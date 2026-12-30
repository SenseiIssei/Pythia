"""Second program for upbit_fade_depth: the sampled books walked again and every coin's limit, without importing the study.

    python -m lab.experiments.upbit_fade_depth_check

Takes over the study's .json, which it checks, and the coins stored in event_books_capital's. A book is walked through its cumulated
sizes with numpy instead of level by level, the stressed set comes from a join of the days in polars. Prints, writes nothing, no
trial.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
USD = np.array([250, 500, 1000, 2000, 3500, 5000, 10_000], dtype=float)
MINUTE, DAY = 60_000_000, 86_400_000_000
FROM, TO = date(2026, 11, 24), date(2026, 12, 29)
SAME = 1e-9


def us(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()) * 1_000_000


def costs(bid_px, bid_sz, ask_px, ask_sz) -> tuple[np.ndarray, np.ndarray]:
    """Bps of selling and of buying each size: the money at the wanted quantity, interpolated on the cumulated levels."""
    mid = (bid_px[0] + ask_px[0]) / 2
    out = []
    for px, sz, sign in ((bid_px, bid_sz, -1), (ask_px, ask_sz, 1)):
        q, usd = np.r_[0.0, np.cumsum(sz)], np.r_[0.0, np.cumsum(np.multiply(px, sz))]
        want = USD / mid
        got = np.interp(want, q, usd)
        out.append(np.where(want <= q[-1], sign * (got / USD - 1) * 1e4, np.inf))
    return out[0], out[1]


def frame(root: Path):
    """Every usable book from the day before the window on, with the mid of the same slot a day earlier."""
    import polars as pl
    files = [root / "perps_books/hyperliquid" / f"{FROM + timedelta(days=i)}.parquet" for i in range(-1, (TO - FROM).days + 1)]
    df = pl.concat([pl.read_parquet(p, columns=["coin", "slot_us", "bid_px", "bid_sz", "ask_px", "ask_sz"]) for p in files])
    df = (df.filter((pl.col("bid_px").list.len() > 0) & (pl.col("ask_px").list.len() > 0))
          .with_columns(b=pl.col("bid_px").list.first(), a=pl.col("ask_px").list.first()).filter(pl.col("b") < pl.col("a"))
          .with_columns(mid=(pl.col("a") + pl.col("b")) / 2))
    before = df.select("coin", (pl.col("slot_us") + DAY).alias("slot_us"), pl.col("mid").alias("old"))
    return df.join(before, on=["coin", "slot_us"], how="left").filter(pl.col("slot_us") >= us(FROM))


def limits(df, coins: list[str], weeks: dict[str, tuple[int, int]]) -> dict[str, float | None]:
    import polars as pl
    tod = pl.col("slot_us") % DAY
    df = df.with_columns(hours=tod.is_between(30 * MINUTE, 210 * MINUTE), hot=(pl.col("mid") / pl.col("old") >= 1.1 - 1e-12).fill_null(False))
    for c, (lo, hi) in weeks.items():
        df = df.filter(~((pl.col("coin") == c) & pl.col("slot_us").is_between(lo, hi, closed="left")))
    cols = ("bid_px", "bid_sz", "ask_px", "ask_sz")
    need = df.filter(pl.col("coin").is_in(coins) & (pl.col("hours") | pl.col("hot")))
    slots = need["slot_us"].unique()
    btc = {r["slot_us"]: costs(*(r[x] for x in cols)) for r in df.filter((pl.col("coin") == "BTC") & pl.col("slot_us").is_in(slots.implode())).iter_rows(named=True)}
    into, out, days = {c: [] for c in coins}, {c: [] for c in coins}, {c: set() for c in coins}
    for r in need.iter_rows(named=True):
        if r["slot_us"] not in btc:
            continue
        (sell, buy), (bsell, bbuy) = costs(*(r[x] for x in cols)), btc[r["slot_us"]]
        if r["hours"]:
            into[r["coin"]].append(sell + bbuy)
            days[r["coin"]].add(r["slot_us"] // DAY)
        if r["hot"]:
            out[r["coin"]].append(buy + bsell)
    res = {}
    for c in coins:
        if len(out[c]) < 30 or len(days[c]) < 7:
            res[c] = None
            continue
        trip = 18 + np.mean(into[c], axis=0) + np.mean(out[c], axis=0)
        res[c] = float(USD[trip <= 40].max()) if (trip <= 40).any() else 0.0
    return res


def main() -> int:
    from .. import data
    o = json.loads((RESULTS / "upbit_fade_depth.json").read_text(encoding="utf-8"))
    events = json.loads((RESULTS / "event_books_capital.json").read_text(encoding="utf-8"))["depth"]["events"]
    df = frame(data.ROOT)
    keep = {(s["coin"], s["slot"]): s for s in o["sample"]}
    worst, seen = 0.0, 0
    for c, t, *b in df.select("coin", "slot_us", "bid_px", "bid_sz", "ask_px", "ask_sz").iter_rows():
        if (s := keep.get((c, t))) is None:
            continue
        seen += 1
        for mine, his in zip(costs(*b), (s["sell"], s["buy"])):
            for v, w in zip(mine, his):
                worst = max(worst, 0.0 if math.isinf(v) and w is None else math.inf if w is None or math.isinf(v) else abs(v - w))
    with (RESULTS / "upbit_fade_unread_events.csv").open(encoding="utf-8", newline="") as fh:
        weeks = {r["market"][4:]: (us(d := date.fromisoformat(r["day"])) + DAY, us(d) + 9 * DAY) for r in csv.DictReader(fh)
                 if r["status"] in ("event", "waits")}
    mine = limits(df, sorted({c for e in events for c in e["coins"]}), weeks)
    other = {c: [v["limit"], mine[c]] for c, v in o["coins"].items() if v["limit"] != mine[c]}
    pool = sorted((mine[c], 1 / sum(mine[y] is not None for y in e["coins"])) for e in events for c in e["coins"] if mine[c] is not None)
    run, tenth = 0.0, None
    for v, w in pool:
        run += w
        if run >= 0.1 * len(events) - 1e-9:
            tenth = v
            break
    ok = seen == len(keep) and worst <= SAME and not other and tenth == o["new"]
    print(f"{seen} of {len(keep)} sampled books, both sides, {len(USD)} sizes: largest difference {worst:.2g} bps; coins with another limit: "
          f"{other or 'none'}; 10th percentile {tenth} against {o['new']}: {'agrees' if ok else 'DOES NOT AGREE'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
