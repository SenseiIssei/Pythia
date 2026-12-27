"""Second program for perp_age: every pair, its net and the judged mean again from the raw files, without importing the study
or its functions; only the list of names left out (upbit_fade_control.NEVER) is shared.

    python -m lab.experiments.perp_age_check

Plain Python on dicts by day number, compared with results/perp_age.json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
DAY = 86_400_000_000
EPOCH = date(1970, 1, 1).toordinal()


def num(y: int, m: int, d: int) -> int:
    return date(y, m, d).toordinal() - EPOCH


END = num(2026, 7, 1)
HOLE = (num(2022, 2, 25), num(2022, 3, 1))


def columns(folder: Path, cols: list[str]) -> list[tuple]:
    rows = []
    for p in sorted(folder.glob("*.parquet")):
        x = pq.ParquetFile(p).read(columns=cols).to_pydict()
        rows += zip(*(x[c] for c in cols))
    return rows


class Perp:
    """One ticker: its lives, each a dict of day -> (close, turnover), and its settlements."""

    def __init__(self, root: Path, name: str):
        self.name, self.lives, self.rates = name, [], {}
        bars = {}
        for t, o, c, v, q in columns(root / "klines_1d" / f"symbol={name}", ["open_time_us", "open", "close", "volume", "quote_volume"]):
            if v > 0 and num(2020, 1, 1) <= t // DAY < END:
                bars.setdefault(t // DAY, (o, c, q))
        before = None
        for d in sorted(bars):
            o, c, q = bars[d]
            if before is None or (d - before[0] > 3 and (before[0], d) != HOLE) or not 0.1 <= o / before[1] <= 10:
                self.lives.append({})
            self.lives[-1][d] = (c, q)
            before = (d, c)
        for t, r in columns(root / "funding" / f"symbol={name}", ["funding_time_us", "funding_rate"]):
            if r is not None:
                self.rates.setdefault(round(t / 60_000_000), r)     # minutes
        self.paid = {(m - 1) // 1440 for m in self.rates}

    def life(self, d: int) -> dict | None:
        return next((x for x in self.lives if d in x), None)

    def row(self, d: int) -> tuple | None:
        """(turnover, volatility, age) on day d when the perp may be chosen."""
        x = self.life(d)
        if x is None or d not in self.paid or any(k not in x for k in range(d - 28, d + 1)):
            return None
        turn = statistics.median(x[k][1] for k in range(d - 27, d + 1))
        vol = statistics.stdev(math.log(x[k][0] / x[k - 1][0]) for k in range(d - 27, d + 1))
        return (turn, vol, d - min(x)) if turn >= 5e6 and vol > 0 else None

    def long(self, e: int, x: int) -> float:
        """Price and funding of a long from the close of e to the close of x, over the entry."""
        life = self.life(e)

        def close(d: int) -> float:
            while d not in life:
                d -= 1
            return life[d][0]
        paid = math.fsum(r * close(m // 1440 - 1) for m, r in self.rates.items() if (e + 1) * 1440 < m <= (x + 1) * 1440)
        return (close(x) - close(e) - paid) / close(e)


def left_out() -> set[str]:
    from .upbit_fade_control import NEVER
    return set(NEVER)


def month(perps: list[Perp], y: int, m: int) -> list[tuple[Perp, Perp, float]]:
    """(short, long, net at 40 bps) of a month's pairs, [] when there are fewer than 5."""
    t = num(y, m, 1)
    e, x = t + 1, num(y + m // 12, m % 12 + 1, 2)
    top = sorted(((r, p) for p in perps if (r := p.row(t))), key=lambda z: (-z[0][0], z[1].name))[:100]
    free, chosen = [z for z in top if z[0][2] > 1080], []
    for (turn, vol, age), p in top:
        if not 90 <= age <= 540 or len(chosen) == 10:
            continue
        far = [(((math.log(vol / b) / math.log(1.35)) ** 2 + (math.log(turn / a) / math.log(3)) ** 2) ** 0.5, q.name, i)
               for i, ((a, b, _), q) in enumerate(free)]
        if far and min(far)[0] <= 1:
            chosen.append((p, free.pop(min(far)[2])[1]))
    if len(chosen) < 5:
        return []
    out = []
    for s, q in chosen:
        if s.life(e) and q.life(e):
            z = min(x, max(s.life(e)), max(q.life(e)))
            out.append((s, q, q.long(e, z) - s.long(e, z) - 0.004))
    return out


def main() -> int:
    root = Path(os.environ.get("PYTHIA_DATA", "/data")) / "hist" / "binance_um"
    out = left_out()
    names = [n for p in sorted((root / "klines_1d").glob("symbol=*USDT")) if (n := p.name[7:]) not in out]
    with ProcessPoolExecutor(4) as ex:
        perps = [p for p in ex.map(Perp, [root] * len(names), names, chunksize=20) if p.lives]
    o = json.loads((RESULTS / "perp_age.json").read_text(encoding="utf-8"))
    got = {f"{y}-{m:02d}": month(perps, y, m) for y in range(2022, 2027) for m in range(1, 13) if (y, m) <= (2026, 5)}
    got = {k: v for k, v in got.items() if v}
    mine = {(k, s.name, q.name): r for k, v in got.items() for s, q, r in v}
    if "stopped" in o:
        print(f"{len(got)} months with at least 5 pairs here; the study: {o['stopped']}")
        return int(len(got) != sum(c["pairs"] >= 5 for c in o["counts"]))
    theirs = {(p["month"], p["young"], p["old"]): p["net"] for p in o["pairs"]}
    off = sorted(k for k in mine.keys() | theirs.keys() if k not in mine or k not in theirs or abs(mine[k] - theirs[k]) > 1e-9)
    mean = statistics.fmean(statistics.fmean(r for *_, r in v) for v in got.values())
    print(f"{len(mine)} pairs in {len(got)} months here, {len(theirs)} in the study, {len(off)} differ {off[:5]}")
    print(f"mean net {mean * 1e4:.6f} bps a month against {o['verdict']['mean'] * 1e4:.6f}")
    return int(bool(off) or abs(mean - o["verdict"]["mean"]) > 1e-9)


if __name__ == "__main__":
    raise SystemExit(main())
