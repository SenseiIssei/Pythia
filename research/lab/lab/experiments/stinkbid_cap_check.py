"""Second program for stinkbid_cap: every fill with and without the cap again from the raw files, without importing the study
or anything it uses.

    python -m lab.experiments.stinkbid_cap_check

Walks the 20 coins' minutes once, in time order, knowing only the minutes so far, from 2022-11-15 with no position open (the
study starts with the first stored minute). Plain Python; compares every judged fill of both rules, every pull with its count,
and the mean net at 20 bps with the study's .json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
COINS = "BTC ETH SOL AAVE ADA ATOM AVAX BCH DOGE DOT FIL LINK LTC NEAR PEPE SUI TRX UNI XLM XRP".split()
DROPS = (0.04, 0.07, 0.10)
FULL = 20


def minute(*day: int) -> int:
    return int(datetime(*day, tzinfo=timezone.utc).timestamp()) // 60


WARM, START, STOP = minute(2022, 11, 15), minute(2022, 12, 1), minute(2026, 7, 1)


class Book:
    """One rule's state: a bid and a position per coin and level."""

    def __init__(self, cap: int | None):
        self.cap, self.bid, self.held, self.done, self.pulls = cap, {}, {}, [], []

    def hour(self, t: int, last: dict) -> None:
        self.bid = {}
        if self.cap is not None and len(self.held) >= self.cap:
            return
        for c, (at, close) in last.items():
            if at >= t - 60:
                levels = {d: close * (1 - d) for d in DROPS if (c, d) not in self.held}
                if levels:
                    self.bid[c] = levels

    def step(self, t: int, bars: dict) -> None:
        """One minute: exits of positions from earlier minutes, then fills; a position that leaves now was open in it."""
        gone = []
        for (c, d), (t0, px) in self.held.items():
            if c not in bars:
                continue
            hi, _, cl = bars[c]
            goal, there = px * 1.03, hi >= px * 1.03 * 1.002
            if t >= t0 + 360:
                gone.append((c, d, t0, t, "tp" if there and goal <= cl else "time", (min(goal, cl) if there else cl) / px - 1))
            elif there:
                gone.append((c, d, t0, t, "tp", goal / px - 1))
        new = 0
        for c in [c for c in self.bid if c in bars]:
            for d, px in list(self.bid[c].items()):
                if bars[c][1] <= px * 0.998:
                    self.held[c, d] = (t, px)
                    del self.bid[c][d]
                    new += 1
        if new and self.cap is not None and len(self.held) >= self.cap:
            self.pulls.append((t, len(self.held), new))
            self.bid = {}
        for g in gone:
            del self.held[g[0], g[1]]
        self.done += gone

    def finish(self, last: dict) -> None:
        self.done += [(c, d, t0, last[c][0], "end", last[c][1] / px - 1) for (c, d), (t0, px) in self.held.items()]


def month(store: Path, y: int, m: int) -> dict[str, dict[int, tuple]]:
    out = {}
    for c in COINS:
        p = store / f"symbol={c}USDT" / f"{y}-{m:02d}.parquet"
        if p.exists():
            x = pq.read_table(p, columns=["open_time_us", "high", "low", "close"]).to_pydict()
            rows = {}
            for t, h, lo, cl in zip(x["open_time_us"], x["high"], x["low"], x["close"]):
                rows.setdefault(t // 60_000_000, (h, lo, cl))
            out[c] = rows
    return out


def walk(store: Path) -> tuple[Book, Book]:
    free, capped, last = Book(None), Book(FULL), {}
    y, m = 2022, 11
    while (y, m) < (2026, 7):
        rows = month(store, y, m)
        ny, nm = (y + m // 12, m % 12 + 1)
        for t in range(max(minute(y, m, 1), WARM), minute(ny, nm, 1)):
            if t % 60 == 0:
                free.hour(t, last)
                capped.hour(t, last)
                # the highest price at which any resting bid of either rule could fill
                top = {c: max((p for b in (free, capped) for p in b.bid.get(c, {}).values()), default=0.0) * 0.998 for c in rows}
            bars, near = {}, False
            for c, r in rows.items():
                b = r.get(t)
                if b is not None:
                    bars[c] = b
                    near = near or b[1] <= top[c]
            if near or free.held or capped.held:
                free.step(t, bars)
                capped.step(t, bars)
            for c, b in bars.items():
                last[c] = (t, b[2])
        y, m = ny, nm
    free.finish(last)
    capped.finish(last)
    return free, capped


def main() -> int:
    store = Path(os.environ.get("PYTHIA_DATA", "/data")) / "hist" / "binance_spot" / "klines_1m"
    o = json.loads((RESULTS / "stinkbid_cap.json").read_text(encoding="utf-8"))
    bad = 0
    for name, b in zip(("free", "capped"), walk(store)):
        mine = {(c, d, a): (e, how, g * 1e4) for c, d, a, e, how, g in b.done if START <= a < STOP}
        theirs = {(c, d, a): (e, how, g) for w, c, d, a, e, how, g in o["fills"] if w == name}
        off = [x for x in mine.keys() | theirs.keys() if x not in mine or x not in theirs or mine[x][:2] != theirs[x][:2]
               or abs(mine[x][2] - theirs[x][2]) > 1e-3]
        net, want = math.fsum(v[2] for v in mine.values()) / len(mine) - 20, o["sides"][name]["pooled"]["20"]["net_bps"]
        print(f"{name}: {len(mine):,} fills here, {len(theirs):,} in the study, {len(off)} differ {sorted(off)[:5]}; mean net at 20 bps "
              f"{net:.4f} against {want:.4f}")
        bad += bool(off) or abs(net - want) > 1e-3
        if name == "capped":
            pulls = [list(p) for p in b.pulls if p[0] >= START]
            print(f"pulls: {len(pulls)} here, {len(o['pulls'])} in the study, {'equal' if pulls == o['pulls'] else 'DIFFERENT'}")
            bad += pulls != o["pulls"]
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())
