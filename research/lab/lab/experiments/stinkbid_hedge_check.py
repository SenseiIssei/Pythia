"""Second program for stinkbid_hedge: every judged fill, its BTC short with funding, the means and the 2x accounts again from the
raw files, without importing the study or anything it uses.

    python -m lab.experiments.stinkbid_hedge_check

Walks the 20 coins' minutes once, in time order, knowing only the minutes so far, from 2022-11-15 with no position open (the study
starts with the first stored minute), and keeps both 2x accounts as cash and open positions while it walks. Plain Python, numpy
only for the bootstrap's draws. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
COINS = "BTC ETH SOL AAVE ADA ATOM AVAX BCH DOGE DOT FIL LINK LTC NEAR PEPE SUI TRX UNI XLM XRP".split()
DROPS = (0.04, 0.07, 0.10)
BID_COST, FEE = 0.0020, 0.00065
START_USD, TIMES, SLOTS = 100.0, 2, 60


def minute(*day: int) -> int:
    return int(datetime(*day, tzinfo=timezone.utc).timestamp()) // 60


WARM, START, STOP = minute(2022, 11, 15), minute(2022, 12, 1), minute(2026, 7, 1)
EVERY_HOUR = minute(2023, 6, 7) + 17 * 60       # Hyperliquid settles every hour from here on


class Bid:
    """A filled bid and its short: t, px the fill; out, how, gross the exit; opened, p0, p1 the short; usd its size per account."""

    def __init__(self, coin: str, drop: float, t: int, px: float):
        self.coin, self.drop, self.t, self.px, self.out, self.how, self.gross = coin, drop, t, px, None, None, None
        self.opened, self.p0, self.p1, self.paid, self.gaps, self.usd = None, None, None, [], 0, {}

    def funding(self, first: int) -> float | None:
        if self.opened < first or (self.gaps and not self.paid):
            return None
        s = math.fsum(self.paid)
        return s * (1 + self.gaps / len(self.paid)) if self.paid else 0.0


class Account:
    """Cash, what was taken out, the hourly wealth; bids sized to a 60th of twice the start, smaller when the free margin is."""

    def __init__(self, hedged: bool):
        self.hedged, self.cash, self.taken, self.part = hedged, START_USD, 0.0, 1.0
        self.hours, self.peak, self.drop, self.ratio, self.floor = [START_USD], START_USD, 0.0, math.inf, math.inf

    def open_value(self, held: list, shorts: list, last: dict) -> tuple[float, float]:
        up = sum(b.usd[self] * (last[b.coin] / b.px - 1) for b in held)
        size = sum(b.usd[self] * last[b.coin] / b.px for b in held)
        if self.hedged:
            up += sum(b.usd[self] * (1 - last["BTC"] / b.p0) for b in shorts)
        return up, size

    def hour(self, t: int, held: list, shorts: list, fresh: list, last: dict) -> None:
        up, size = self.open_value(held, shorts, last)
        if datetime.fromtimestamp(t * 60, timezone.utc).strftime("%d%H") == "0100":
            fee = sum(b.usd[self] * FEE for b in fresh) if self.hedged else 0.0      # shorts about to open pay from the cash
            take = max(0.0, min(self.cash - fee, self.cash + up) - START_USD)
            self.cash -= take
            self.taken += take
        one = START_USD * TIMES / SLOTS
        want = (SLOTS - len(held)) * one / TIMES
        self.part = min(1.0, max(0.0, (self.cash + up - size / TIMES) / want)) if want > 0 else 0.0
        self.part = 1.0 if self.part > 1 - 1e-9 else self.part

    def fill(self, b: Bid) -> None:
        b.usd[self] = START_USD * TIMES / SLOTS * self.part
        self.cash -= b.usd[self] * BID_COST

    def worst(self, held: list, shorts: list, lows: dict, high: float) -> None:
        e = self.cash + sum(b.usd[self] * (lows[b.coin] / b.px - 1) for b in held)
        size = sum(b.usd[self] * lows[b.coin] / b.px for b in held)
        if self.hedged:
            e += sum(b.usd[self] * (1 - high / b.p0) for b in shorts)
            size += sum(b.usd[self] * high / b.p0 for b in shorts)
        if size > 0:
            self.ratio = min(self.ratio, e / size)
            if e / size < 0.05:
                raise SystemExit("a liquidation at 2x, which this program does not book")
        self.floor = min(self.floor, e + self.taken)

    def hour_end(self, held: list, shorts: list, last: dict) -> None:
        self.drop = max(self.drop, self.peak - self.floor)
        w = self.cash + self.open_value(held, shorts, last)[0] + self.taken
        self.hours.append(w)
        self.peak, self.floor = max(self.peak, w), math.inf

    def numbers(self) -> dict:
        w, n = self.hours, len(self.hours) - 1
        edge = [*range(0, n, 168), n]
        days, gain = (np.array(x) for x in ([(b - a) / 24 for a, b in zip(edge, edge[1:])], [(w[b] - w[a]) / START_USD for a, b in zip(edge, edge[1:])]))
        i = np.random.default_rng(0).integers(0, len(days), (10_000, len(days)))
        return {"dd_low": self.drop / START_USD, "net_year": (w[-1] - w[0]) / START_USD / (n / 24 / 365.25), "lowest_ratio": self.ratio,
                "lower_year": float(np.quantile(gain[i].sum(axis=1) / days[i].sum(axis=1) * 365.25, 0.025))}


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


def rates_of(path: Path) -> dict[int, float]:
    x = pq.read_table(path, columns=["ts_us", "funding_rate"]).to_pydict()
    out = {}
    for t, r in zip(x["ts_us"], x["funding_rate"]):
        if r is not None and t < STOP * 60_000_000:
            out.setdefault(round(t / 3_600_000_000) * 60, r)
    return out


def leaves(b: Bid, bar: tuple | None, t: int) -> bool:
    if bar is None:
        return False
    hi, _, cl = bar
    goal, late = b.px * 1.03, t >= b.t + 360
    there = hi >= goal * 1.002
    if there or late:
        b.out, b.how = t, "tp" if there and (not late or goal <= cl) else "time"
        b.gross = (goal if b.how == "tp" else cl) / b.px - 1
    return b.out is not None


def walk(store: Path, rates: dict[int, float], begin: int = WARM, stop: int = STOP) -> tuple[list[Bid], dict[bool, Account]]:
    held: dict[tuple, Bid] = {}
    bids, seen, last, done, shorts = {}, {}, {}, [], []        # shorts: standing at BTC's price; seen: a coin's last minute
    fresh, going = [], []                                         # filled, and gone, in the minute before
    first = min(rates, default=1 << 60)
    books = {h: Account(h) for h in (False, True)}
    y, m = (datetime.fromtimestamp(begin * 60, timezone.utc).timetuple()[i] for i in (0, 1))
    while minute(y, m, 1) < stop:
        rows = month(store, y, m)
        ny, nm = y + m // 12, m % 12 + 1
        for t in range(max(minute(y, m, 1), begin), min(minute(ny, nm, 1), stop)):
            on = t >= START
            if t % 60 == 0:
                bids = {(c, d): last[c] * (1 - d) for c in last if seen[c] >= t - 60 for d in DROPS if (c, d) not in held}
                if on:
                    mine = [b for b in held.values() if b.usd]
                    for a in books.values():
                        a.hour(t, mine, shorts, [b for b in fresh if b.usd and b.coin != "BTC"], last)
            bars = {c: r[t] for c, r in rows.items() if t in r}
            new = []
            for x, px in list(bids.items()):
                bar = bars.get(x[0])
                if bar is not None and bar[1] <= px * 0.998:
                    b = held[x] = Bid(*x, t, px)
                    del bids[x]
                    new.append(b)
                    if on:
                        for a in books.values():
                            a.fill(b)
            opening, closing = [b for b in fresh if b.coin != "BTC"], [b for b in going if b.coin != "BTC"]
            if on:
                for b in opening:
                    if b.usd:
                        books[True].cash -= b.usd[books[True]] * FEE
                mine = [b for b in held.values() if b.usd]
                if mine or shorts or opening:
                    lows = {c: bars[c][1] if c in bars else last[c] for c in {b.coin for b in mine}}
                    high = bars["BTC"][0] if "BTC" in bars else last.get("BTC", 0.0)
                    for a in books.values():
                        a.worst(mine, shorts, lows, high)
                else:
                    for a in books.values():
                        a.floor = min(a.floor, a.cash + a.taken)
            for c, bar in bars.items():
                last[c], seen[c] = bar[2], t
            going = [b for b in held.values() if b not in new and leaves(b, bars.get(b.coin), t)]
            end = t == stop - 1
            if end:                                                # the data ends: everything out at the last close
                for b in held.values():
                    if b.out is None:
                        b.out, b.how, b.gross = seen[b.coin], "end", last[b.coin] / b.px - 1
                        going.append(b)
                closing += [b for b in going if b.coin != "BTC"]
                opening += [b for b in new if b.coin != "BTC"]
            for b in opening:
                b.opened, b.p0 = t, last["BTC"]
                if b.usd:
                    shorts.append(b)
                    if b in new:
                        books[True].cash -= b.usd[books[True]] * FEE
            if (t + 1) % 60 == 0 and t + 1 < stop:
                for b in shorts:
                    if t + 1 in rates:
                        b.paid.append(rates[t + 1] * last["BTC"] / b.p0)
                    elif t + 1 >= EVERY_HOUR:
                        b.gaps += 1
            for b in closing:
                b.p1 = last["BTC"]
                if b.usd:
                    shorts.remove(b)
                    books[True].cash += b.usd[books[True]] * (1 - b.p1 / b.p0 * (1 + FEE) + (b.funding(first) or 0.0))
            for b in going:
                del held[b.coin, b.drop]
                done.append(b)
                for a in b.usd:
                    a.cash += b.usd[a] * b.gross
            fresh = new
            if on and (t + 1) % 60 == 0:
                mine = [b for b in held.values() if b.usd]
                for a in books.values():
                    a.hour_end(mine, shorts, last)
        y, m = ny, nm
    return [b for b in done if b.t >= START], books


def compare(done: list[Bid], books: dict, o: dict, first: int) -> int:
    def row(b):
        g = None if b.coin == "BTC" else b.funding(first)
        return b.out, b.how, b.gross * 1e4, b.p0, b.p1, None if g is None else g * 1e4
    mine, theirs = {(b.coin, b.drop, b.t): row(b) for b in done}, {tuple(x[:3]): tuple(x[3:]) for x in o["fills"]}

    def same(p, q):
        return p[:2] == q[:2] and all((u is None) == (v is None) and (u is None or abs(u - v) <= 1e-3 * (i == 0 or i == 3) + 1e-9 * abs(v))
                                      for i, (u, v) in enumerate(zip(p[2:], q[2:])))
    off = sorted(x for x in mine.keys() | theirs.keys() if x not in mine or x not in theirs or not same(mine[x], theirs[x]))
    print(f"{len(mine):,} fills here, {len(theirs):,} in the study, {len(off)} differ {off[:5]}; shorts: {sum(v[3] is not None for v in mine.values()):,}")
    bad = bool(off)
    for hedged, name in ((False, "free"), (True, "hedged")):
        net, by_day = [], {}
        for b in done:
            x = b.gross - BID_COST
            if hedged and b.coin != "BTC":
                x += 1 - b.p1 / b.p0 + (b.funding(first) or 0.0) - FEE * (1 + b.p1 / b.p0)
            net.append(x)
            by_day[b.t // 1440] = by_day.get(b.t // 1440, 0.0) + x
        d, side = list(by_day.values()), o["sides"][name]
        mean = math.fsum(d) / len(d)
        t = mean / math.sqrt(math.fsum((v - mean) ** 2 for v in d) / (len(d) - 1) / len(d))
        got = {"net a fill bps": (math.fsum(net) / len(net) * 1e4, side["pooled"]["net_bps"]), "t by day": (t, side["t"])}
        acc = next(a for a in side["accounts"] if a["leverage"] == TIMES)
        got |= {f"2x {x}": (v, acc[x]) for x, v in books[hedged].numbers().items()}
        for x, (u, v) in got.items():
            ok = abs(u - v) <= 1e-6 * max(1.0, abs(v))
            bad |= not ok
            print(f"{name:7} {x:18} {u:12.6f} here {v:12.6f} in the study {'equal' if ok else 'DIFFERENT'}")
    return int(bad)


def main() -> int:
    root = Path(os.environ.get("PYTHIA_DATA", "/data"))
    o = json.loads((RESULTS / "stinkbid_hedge.json").read_text(encoding="utf-8"))
    rates = rates_of(root / "free" / "perps_all" / "hyperliquid" / "funding" / "BTC.parquet")
    done, books = walk(root / "hist" / "binance_spot" / "klines_1m", rates)
    return compare(done, books, o, min(rates))


if __name__ == "__main__":
    raise SystemExit(main())
