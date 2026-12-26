"""Second program for stinkbid_breadth: every fill of the new coins again from the raw files, without importing the study.

    python -m lab.experiments.stinkbid_breadth_check

Walks each coin's 5 minute bars once, in order, knowing only the bars so far: which days count is decided at midnight, the
three bids at each full hour, an exit when its bar comes. Plain Python, compares every fill, the mean and the clustered t with
the study's .json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

os.environ.setdefault("POLARS_MAX_THREADS", "1")               # four coins at a time instead

import polars as pl  # noqa: E402

RESULTS = Path(__file__).resolve().parents[2] / "results"
KNOWN = set("BTC ETH SOL AAVE ADA ATOM AVAX BCH DOGE DOT FIL LINK LTC NEAR PEPE SUI TRX UNI XLM XRP PAXG".split())
DROPS = (0.04, 0.07, 0.10)
BAR, HOUR, DAY = 300, 3600, 86400                         # seconds
START, STOP = 1696118400, 1782864000                      # 2023-10-01 and 2026-07-01
COST = 0.0020


def ts(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def walk(rows, born: int, dead: int) -> list[tuple]:
    """rows of (open second, high, low, close, quote volume) in order; bids on days in [born, dead)."""
    done: list[tuple] = []
    volumes: deque = deque(maxlen=30)                      # (day, volume) of the last closed days with bars
    day = hour = None
    traded, last_t, last_c, on = 0.0, None, None, False
    bid: list = [None] * 3
    held: list = [None] * 3                                # (fill second, entry)
    for t, hi, lo, cl, qv in rows:
        if t // DAY != day:
            if day is not None:
                volumes.append((day, traded))
            day, traded = t // DAY, 0.0
            on = (born <= day * DAY < dead and day * DAY >= START and len(volumes) == 30 and volumes[0][0] == day - 30
                  and median(v for _, v in volumes) >= 10_000_000)
        traded += qv
        if t // HOUR != hour:
            hour = t // HOUR
            fresh = on and last_t is not None and last_t >= hour * HOUR - HOUR
            bid = [last_c * (1 - d) if fresh and held[k] is None else None for k, d in enumerate(DROPS)]
        for k in range(3):
            if held[k] is not None:
                t0, px = held[k]
                goal = px * 1.03
                there = hi >= goal * 1.002
                if t >= t0 + 6 * HOUR:
                    out = min(goal, cl) if there else cl
                    done.append((DROPS[k], t0, t, "tp" if there and goal <= cl else "time", out / px - 1))
                    held[k] = None
                elif there:
                    done.append((DROPS[k], t0, t, "tp", goal / px - 1))
                    held[k] = None
            elif bid[k] is not None and lo <= bid[k] * 0.998:
                held[k], bid[k] = (t, bid[k]), None
        last_t, last_c = t, cl
    done += [(DROPS[k], h[0], last_t, "end", last_c / h[1] - 1) for k, h in enumerate(held) if h is not None]
    return done


def clustered(rows: list[tuple[int, float]]) -> tuple[float, float]:
    m, by = math.fsum(x for _, x in rows) / len(rows), defaultdict(float)
    for d, x in rows:
        by[d] += x - m
    g = len(by)
    return m, m / (math.sqrt(math.fsum(v * v for v in by.values()) * g / (g - 1)) / len(rows))


def coin(job: tuple[str, dict]) -> list[tuple]:
    store, r = job
    files = sorted(f for f in Path(store, f"symbol={r['base']}USDT").glob("*.parquet") if "2023-09" <= f.stem[:7] < "2026-07")
    if r["base"] in KNOWN or not files:
        return []
    d = pl.concat([pl.read_parquet(f) for f in files]).sort("open_time_us")
    rows = zip((x // 1_000_000 for x in d["open_time_us"].to_list()), *(d[k].to_list() for k in ("high", "low", "close", "quote_volume")))
    return [(r["base"], *x) for x in walk(rows, ts(r["first_day"]) + 30 * DAY, ts(r["last_day"]) if r["delisted"] else STOP)]


def main() -> int:
    root = Path(os.environ.get("PYTHIA_DATA", "/data"))
    listed = json.loads((root / "free" / "perps_all" / "hyperliquid" / "listings.json").read_text()).values()
    with ProcessPoolExecutor(4) as ex:
        done = [x for xs in ex.map(coin, [(str(root / "hist" / "binance_spot" / "klines_5m"), r) for r in listed]) for x in xs]
    mine = {(c, lv, a // 60): (b // 60, how, g * 1e4) for c, lv, a, b, how, g in done}
    o = json.loads((RESULTS / "stinkbid_breadth.json").read_text())
    theirs = {(c, lv, a): (b, how, g) for c, lv, a, b, how, g in o["fills"]}
    off = [k for k in mine.keys() | theirs.keys()
           if k not in mine or k not in theirs or mine[k][:2] != theirs[k][:2] or abs(mine[k][2] - theirs[k][2]) > 1e-3]
    m, t = clustered([(k[2] // 1440, v[2] / 1e4 - COST) for k, v in mine.items()])
    p = o["result"]["pooled"]
    print(f"{len(mine)} fills here, {len(theirs)} in the study, {len(off)} differ {sorted(off)[:5]}")
    print(f"mean {m * 1e4:.4f} against {p['net_bps']:.4f} bps, t {t:.4f} against {p['t']:.4f}")
    return int(bool(off) or abs(m * 1e4 - p["net_bps"]) > 1e-3 or abs(t - p["t"]) > 1e-3)


if __name__ == "__main__":
    raise SystemExit(main())
