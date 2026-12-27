"""Second program for stinkask: every judged fill, its funding and the mean net again from the raw files, without importing the
study or anything it uses.

    python -m lab.experiments.stinkask_check

Walks the 20 coins' minutes once, in time order, knowing only the minutes so far, from 2022-11-15 with no position open (the study
starts with the first stored minute). A coin's shorts do not depend on another coin, so WORKERS processes share the coins. Plain
Python. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
COINS = "BTC ETH SOL AAVE ADA ATOM AVAX BCH DOGE DOT FIL LINK LTC NEAR PEPE SUI TRX UNI XLM XRP".split()
RISES = (0.04, 0.07, 0.10)
WORKERS = 5


def minute(*day: int) -> int:
    return int(datetime(*day, tzinfo=timezone.utc).timestamp()) // 60


WARM, START, STOP = minute(2022, 11, 15), minute(2022, 12, 1), minute(2026, 7, 1)
EVERY_HOUR = minute(2023, 6, 7) + 17 * 60       # Hyperliquid settles every hour from here on


class Short:
    __slots__ = ("t", "px", "paid", "seen", "gaps")

    def __init__(self, t: int, px: float):
        self.t, self.px, self.paid, self.seen, self.gaps = t, px, [], 0, 0

    def settle(self, h: int, rates: dict, close: float) -> None:
        if h >= STOP:
            return
        if h in rates:
            self.paid.append(rates[h] * close / self.px)
        elif h >= EVERY_HOUR:
            self.gaps += 1

    def funding(self, rates: dict) -> float | None:
        if not rates or self.t < min(rates) or (self.gaps and not self.paid):
            return None
        s = math.fsum(self.paid)
        return s * (1 + self.gaps / len(self.paid)) if self.paid else 0.0


def month(store: Path, y: int, m: int, coins) -> dict[str, dict[int, tuple]]:
    out = {}
    for c in coins:
        p = store / f"symbol={c}USDT" / f"{y}-{m:02d}.parquet"
        if p.exists():
            x = pq.read_table(p, columns=["open_time_us", "high", "low", "close"]).to_pydict()
            rows = {}
            for t, h, lo, cl in zip(x["open_time_us"], x["high"], x["low"], x["close"]):
                rows.setdefault(t // 60_000_000, (h, lo, cl))
            out[c] = rows
    return out


def rates_of(folder: Path, coin: str) -> dict[int, float]:
    p = folder / f"{'kPEPE' if coin == 'PEPE' else coin}.parquet"
    if not p.exists():
        return {}
    x = pq.read_table(p, columns=["ts_us", "funding_rate"]).to_pydict()
    out = {}
    for t, r in zip(x["ts_us"], x["funding_rate"]):
        h = round(t / 3_600_000_000) * 60
        if r is not None and t < STOP * 60_000_000:
            out.setdefault(h, r)
    return out


def walk(store: Path, rates: dict[str, dict]) -> list[tuple]:
    """(coin, level, fill minute, cover minute, how, gross, funding received or None) of every short in the coins of rates."""
    held, asks, last, done = {}, {}, {}, []
    y, m = 2022, 11
    while (y, m) < (2026, 7):
        rows = month(store, y, m, rates)
        ny, nm = (y + m // 12, m % 12 + 1)
        for t in range(max(minute(y, m, 1), WARM), minute(ny, nm, 1)):
            if t % 60 == 0:
                for (c, _), s in held.items():
                    s.settle(t, rates[c], last[c][1])
                asks = {c: {d: close * (1 + d) for d in RISES if (c, d) not in held} for c, (at, close) in last.items() if at >= t - 60}
            for c, r in rows.items():
                bar = r.get(t)
                if bar is None:
                    continue
                hi, lo, cl = bar
                last[c] = (t, cl)
                for d in RISES:                                  # a short from an earlier minute first, then a new one
                    s = held.get((c, d))
                    if s is not None:
                        goal = s.px * 0.97
                        there, late = lo <= goal * 0.998, t >= s.t + 360
                        if not (there or late):
                            continue
                        px, how = (goal, "tp") if there and (not late or goal >= cl) else (cl, "time")
                        if (t + 1) % 60 == 0:
                            s.settle(t + 1, rates[c], cl)
                        done.append((c, d, s.t, t, how, 1 - px / s.px, s.funding(rates[c])))
                        del held[c, d]
                    elif d in asks.get(c, {}) and hi >= asks[c][d] * 1.002:
                        held[c, d] = Short(t, asks[c].pop(d))
        y, m = ny, nm
    return done + [(c, d, s.t, last[c][0], "end", 1 - last[c][1] / s.px, s.funding(rates[c])) for (c, d), s in held.items()]


def main() -> int:
    root = Path(os.environ.get("PYTHIA_DATA", "/data"))
    o = json.loads((RESULTS / "stinkask.json").read_text(encoding="utf-8"))
    rates = {c: rates_of(root / "free" / "perps_all" / "hyperliquid" / "funding", c) for c in COINS}
    groups = [{c: rates[c] for c in COINS[i::WORKERS]} for i in range(WORKERS)]
    with ProcessPoolExecutor(WORKERS) as pool:
        done = [x for part in pool.map(walk, [root / "hist" / "binance_spot" / "klines_1m"] * WORKERS, groups) for x in part]
    mine = {(c, d, a): (e, how, g * 1e4, None if x is None else x * 1e4) for c, d, a, e, how, g, x in done if START <= a < STOP}
    theirs = {(c, d, a): (e, how, g, x) for c, d, a, e, how, g, x in o["fills"]}

    def same(p, q):
        return p[:2] == q[:2] and abs(p[2] - q[2]) < 1e-3 and (p[3] is None) == (q[3] is None) and abs((p[3] or 0) - (q[3] or 0)) < 1e-3
    off = sorted(x for x in mine.keys() | theirs.keys() if x not in mine or x not in theirs or not same(mine[x], theirs[x]))
    print(f"{len(mine):,} fills here, {len(theirs):,} in the study, {len(off)} differ {off[:5]}")
    bad = bool(off)
    for name, extra, want in (("with", True, o["verdict"]), ("without", False, o["bare"])):
        net = math.fsum(v[2] + ((v[3] or 0.0) if extra else 0.0) for v in mine.values()) / len(mine) - 20
        print(f"mean net at 20 bps {name} funding {net:.4f} against {want['pooled']['net_bps']:.4f}")
        bad |= abs(net - want["pooled"]["net_bps"]) > 1e-3
    return int(bad)


if __name__ == "__main__":
    raise SystemExit(main())
