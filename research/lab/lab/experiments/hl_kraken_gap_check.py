"""Second program for hl_kraken_gap: every round trip again from the raw files, without importing the study.

    python -m lab.experiments.hl_kraken_gap_check

Goes through each coin's slots once, in order, knowing only the books so far: a position's exit is decided when its slot
comes. Walks the stored lists in plain Python and compares trades, nets, both means and the clustered t with the study's
.json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import bisect
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

RESULTS = Path(__file__).resolve().parents[2] / "results"
FIRST, DAYS = datetime(2026, 11, 24, tzinfo=timezone.utc), 32
SLOT, HOUR = 300, 3600                                    # seconds
FEES = {"hyperliquid": 0.00045, "kraken_futures": 0.0005}
SAME = 1e-6                                               # bps


def day(s: float) -> str:
    return datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%d")


def fill(levels: list[tuple[float, float]], q: float) -> float | None:
    """The average price of q coins, None when the levels do not hold them."""
    left, usd = q, 0.0
    for p, s in levels:
        if s >= left:
            return (usd + left * p) / q
        usd, left = usd + s * p, left - s
    return None if left > 1e-12 * q else usd / q


def load(root: Path, venue: str, coin: str) -> dict[int, tuple]:
    """{slot: (book time, bids, asks)} in seconds, prices and sizes in single coins."""
    k = 1000.0 if venue == "hyperliquid" and coin.startswith("k") and coin[1:].isupper() else 1.0
    out = {}
    for i in range(DAYS):
        f = root / "perps_books" / venue / f"{(FIRST + timedelta(days=i)):%Y-%m-%d}.parquet"
        if not f.exists():
            continue
        df = pl.scan_parquet(f).filter(pl.col("coin") == coin).select("slot_us", "ts_us", "bid_px", "bid_sz", "ask_px", "ask_sz").collect()
        for s, t, bp, bs, ap, az in df.iter_rows():
            out[s // 1_000_000] = (t / 1e6, [(p / k, z * k) for p, z in zip(bp or [], bs or [])],
                                   [(p / k, z * k) for p, z in zip(ap or [], az or [])])
    return out


class Funding:
    def __init__(self, root: Path, venue: str, name: str):
        df = pl.read_parquet(root / "free/perps_all" / venue / "funding" / f"{name}.parquet")
        self.rate = {t // 1_000_000: r for t, r in df.select("ts_us", "funding_rate").iter_rows() if r is not None}
        self.hours = sorted(self.rate)

    def at(self, h: int) -> float:
        return self.rate[self.hours[bisect.bisect_right(self.hours, h) - 1]]


def trips(a: dict[int, tuple], b: dict[int, tuple], fa, fb) -> list[dict]:
    """The rule slot by slot; a: Hyperliquid, b: Kraken; fa and fb make the coin's funding when the first position opens."""
    end = int(FIRST.timestamp()) + DAYS * 86400
    slots = [s for s in sorted(a.keys() & b.keys()) if s < end and abs(a[s][0] - b[s][0]) <= 120
             and all(x[s][1] and x[s][2] and x[s][1][0][0] < x[s][2][0][0] for x in (a, b))]
    done, pos, before, fund = [], None, None, None                    # before: (slot, dear side) of the last signal slot
    signal = None                                                     # the slot at which an entry is due, and the dear side

    def shut(s: int, how: str) -> bool:
        x = close(pos, s)
        if x is not None:
            done.append({**x, "how": how})
        return x is not None

    def close(p: dict, s: int) -> dict | None:
        dear, other = (a, b) if p["dear"] == "h" else (b, a)
        back, gone = fill(dear[s][2], p["q"]), fill(other[s][1], p["q"])
        if back is None or gone is None:
            return None
        f_dear, f_other = (FEES["hyperliquid"], FEES["kraken_futures"]) if p["dear"] == "h" else (FEES["kraken_futures"], FEES["hyperliquid"])
        usd = p["q"] * (p["sold"] - back + gone - p["bought"] - f_dear * (p["sold"] + back) - f_other * (p["bought"] + gone)) + p["q"] * p["got"]
        return {"dear": p["dear"], "entry": p["slot"], "exit": s, "net": usd * 100.0}                  # bps of 100 USD

    def settle(p: dict, s: int) -> None:
        """Every full hour each venue's book time has passed since its last book, at that book's mid."""
        for v, x in (("h", a), ("k", b)):
            t0, t1 = p["ts"][v], x[s][0]
            h = (math.floor(t0) // HOUR + 1) * HOUR
            while h <= t1:
                sign = 1.0 if p["dear"] == v else -1.0
                p["got"] += sign * fund[v].at(h) * p["mid"][v]
                h += HOUR
            p["ts"][v], p["mid"][v] = t1, (x[s][1][0][0] + x[s][2][0][0]) / 2

    good = None                                                       # the last slot of the stretch that could close, as a trade
    for n, s in enumerate(slots):
        ma, mb = ((x[s][1][0][0] + x[s][2][0][0]) / 2 for x in (a, b))
        if pos and s - pos["last"] > HOUR:                            # the recording ended an hour or more ago
            done.append({**good, "how": "end"})
            pos, before, signal = None, None, None
        closed = False
        if pos:
            settle(pos, s)
            if (pos["due"] or s >= pos["slot"] + 72 * HOUR) and shut(s, "gap" if pos["due"] else "time"):
                pos, closed = None, True
            else:
                good, pos["last"] = close(pos, s) or good, s
                g = ma / mb if pos["dear"] == "h" else mb / ma
                pos["due"] = pos["due"] or (g - 1) * 1e4 <= 10.0
        elif signal and signal[0] == s:
            dear, other = (a, b) if signal[1] == "h" else (b, a)
            q = 100.0 / ((ma + mb) / 2)
            sold, bought = fill(dear[s][1], q), fill(other[s][2], q)
            if sold is not None and bought is not None:
                fund = fund or {"h": fa(), "k": fb()}
                g = ma / mb if signal[1] == "h" else mb / ma
                pos = {"dear": signal[1], "slot": s, "q": q, "sold": sold, "bought": bought, "got": 0.0, "last": s,
                       "ts": {"h": a[s][0], "k": b[s][0]}, "mid": {"h": ma, "k": mb}, "due": (g - 1) * 1e4 <= 10.0}
                good = close(pos, s)
        signal = None
        if pos or closed:
            before = None
            continue
        q, side = 100.0 / ((ma + mb) / 2), None
        for d, x, y in (("h", a, b), ("k", b, a)):
            sell, buy = fill(x[s][1], q), fill(y[s][2], q)
            if sell is not None and buy is not None and (sell / buy - 1) * 1e4 >= 60.0:
                side = d
        if side and before == (s - SLOT, side):
            signal = (s + SLOT, side)
        before = (s, side) if side else None
    if pos:
        done.append({**good, "how": "end"})
    return done


def clustered(rows: list[dict]) -> tuple[float, float]:
    m, by = math.fsum(r["net"] for r in rows) / len(rows), defaultdict(float)
    for r in rows:
        by[day(r["entry"])] += r["net"] - m
    g = len(by)
    return m, m / (math.sqrt(g / (g - 1) * math.fsum(v * v for v in by.values())) / len(rows)) if g > 1 else math.nan


def check(root: Path, o: dict) -> dict:
    mine = []
    for c, v in o["coins"].items():
        if v["other"]:
            continue
        hl = "k" + c if c in ("PEPE", "BONK", "SHIB") else c
        sym = f"PF_{'XBT' if c == 'BTC' else c}USD"
        got = trips(load(root, "hyperliquid", hl), load(root, "kraken_futures", c), lambda hl=hl: Funding(root, "hyperliquid", hl),
                    lambda sym=sym: Funding(root, "kraken_futures", sym))
        mine += [{"coin": c, **t} for t in got]
    mine.sort(key=lambda r: (r["entry"], r["coin"]))

    def key(r: dict, unit: int) -> tuple:
        return r["coin"], r["dear"], r["how"], r["entry"] // unit, r["exit"] // unit
    a, b = {key(r, 1): r["net"] for r in mine}, {key(r, 1_000_000): r["net"] for r in o["rows"]}
    worst = max((abs(a[k] - b[k]) for k in a.keys() & b.keys()), default=0.0)
    m, t = clustered(mine) if mine else (math.nan, math.nan)
    s = o["summary"]
    same = a.keys() == b.keys() and worst <= SAME and (not mine or abs(m - s["mean"]) <= SAME and (
        s["t"] is None and math.isnan(t) or s["t"] is not None and abs(t - s["t"]) <= 1e-6))
    return {"trips": len(mine), "only_one": sorted(map(str, a.keys() ^ b.keys())), "worst": worst, "mean": m, "t": t, "same": same}


def main() -> int:
    o = json.loads((RESULTS / "hl_kraken_gap.json").read_text(encoding="utf-8"))
    c = check(Path(os.environ.get("PYTHIA_DATA", "/data")), o)
    print(f"{c['trips']} round trips, largest difference {c['worst']:.2g} bps; mean {c['mean']:+.2f}, clustered t {c['t']:.3f}; in one program "
          f"only: {', '.join(c['only_one']) or 'none'}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
