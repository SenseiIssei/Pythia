"""Second program for stinkbid_hl_lows: the same table again from the raw files, without importing the study or anything
it uses.

    python -m lab.experiments.stinkbid_hl_lows_check

Shares only the committed fills of S1 and X17 and the study's .json, which it checks: coverage, missed and tested fills,
depths, funding, the change in net, the accounts minute by minute, the equity from the mean, the method's touches.
Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
M, H, D = 60_000_000, 3_600_000_000, 86_400_000_000
SAME = 1e-9


def us(y: int, m: int, d: int, h: int = 0) -> int:
    return int(datetime(y, m, d, h, tzinfo=timezone.utc).timestamp()) * 1_000_000


START, END, LOCK = us(2022, 12, 1), us(2026, 12, 1), us(2026, 7, 1)
CHECK_END, EVERY_HOUR = us(2026, 12, 27), us(2023, 6, 7, 17)
MAJORS = ("BTC", "ETH", "SOL")


def perp(coin: str) -> str:
    return "kPEPE" if coin == "PEPE" else coin


class Spot:
    """One coin's spot minutes on a full grid from START to CHECK_END; has[i] False where the store has none."""

    def __init__(self, folder: Path):
        n = (CHECK_END - START) // M
        self.o, self.l, self.c = (np.full(n, np.nan) for _ in range(3))
        for p in sorted(folder.glob("*.parquet"), reverse=True):                # the first file's row wins
            t = pq.read_table(p, columns=["open_time_us", "open", "low", "close"])
            i = (t["open_time_us"].to_numpy() - START) // M
            ok = (i >= 0) & (i < n)
            for to, col in ((self.o, "open"), (self.l, "low"), (self.c, "close")):
                to[i[ok]] = t[col].to_numpy()[ok]
        self.has = ~np.isnan(self.c)

    def day(self, t: int) -> tuple[float, float, int, int] | None:
        """(open at 00:00, low, start of the hour of the first minute at the low, minutes)."""
        a = (t - START) // M
        if a < 0 or not self.has[a]:
            return None
        low = self.l[a:a + 1440]
        j = int(np.nanargmin(low))
        return float(self.o[a]), float(low[j]), t + j // 60 * H, int(self.has[a:a + 1440].sum())


def candles(root: Path) -> dict[str, dict[int, tuple[float, float]]]:
    t = pq.read_table(root / "free/hl_perps_1d/candles.parquet", columns=["coin", "ts_us", "open", "low", "volume"]).to_pydict()
    out: dict[str, dict] = {}
    for c, ts, o, low, v in zip(*t.values()):
        if v > 0:
            out.setdefault(c, {}).setdefault(ts, (o, low))
    return out


def joined(coin: str, spot: Spot, venue: dict, lo: int, hi: int) -> dict[int, dict]:
    """The days with a basis: scale of the bid, Hyperliquid's low, both depths, the hour of spot's low, minutes."""
    out, unit = {}, 1000 if coin == "PEPE" else 1
    for t, (o, low) in venue.items():
        s = spot.day(t) if lo <= t < hi else None
        if s and abs(o / s[0] / unit - 1) <= 0.05:
            out[t] = {"r": o / s[0], "low": low, "spot": s[1] / s[0], "hl": low / o, "hour": s[2], "n": s[3]}
    return out


def depth(rows: list[dict]) -> dict:
    s, h = ([x[v] - 1 for x in rows] for v in ("spot", "hl"))
    n = len(rows)
    return {"days": n, "spot": math.fsum(s) / n * 1e4, "hl": math.fsum(h) / n * 1e4, "p50": float(np.median(np.subtract(h, s))) * 1e4,
            "deeper": sum(b < a for a, b in zip(s, h)) / n, "deeper_100": sum(b - a < -0.01 for a, b in zip(s, h)) / n}


def alone(rows: list[dict]) -> list[list[int]]:
    return [[sum(x["hl"] - 1 <= -f and not x["spot"] - 1 <= -f for x in rows), sum(x["spot"] - 1 <= -f and not x["hl"] - 1 <= -f for x in rows)]
            for f in (0.04, 0.07, 0.10)]


def pay(f: dict, rates: dict[int, float], spot: Spot) -> float | None:
    """What a long of 1 pays from the fill to the end of the exit minute; None when nothing is known."""
    if f["fill_t"] < min(rates):
        return None
    paid, gaps, h = [], 0, (f["fill_t"] // H + 1) * H
    while h <= f["exit_t"] + M and h < LOCK:
        if h in rates:
            i = h // M - START // M - 1
            while not spot.has[i]:
                i -= 1
            paid.append(rates[h] * spot.c[i] / f["entry"])
        elif h >= EVERY_HOUR:
            gaps += 1
        h += H
    if gaps and not paid:
        return None
    return math.fsum(paid) * (1 + gaps / len(paid)) if paid else 0.0


def path(f: dict, spot: Spot) -> tuple[list[float], list[float]]:
    """(low, close) over the entry for each minute held; a minute the store lacks carries the last close."""
    low, close, i = [], [], (f["fill_t"] - START) // M
    last = None
    for j in range(i, i + (f["exit_t"] - f["fill_t"]) // M + 1):
        if spot.has[j]:
            last = spot.c[j] / f["entry"]
            low.append(float(spot.l[j] / f["entry"]))
        else:
            low.append(float(last))
        close.append(float(last))
    return low, close


def account(trades: list[tuple], lev: int, cost: float) -> dict:
    """One margin account of 100, minute by minute. trades: (first minute, last minute, lows, closes, gross), by time."""
    unit, hours = lev * 100 / 60, (END - START) // H
    cash, taken, paid_in, broke = 100.0, 0.0, 0.0, False
    held: list[list] = []                                                       # [size, first, last, lows, closes, gross]
    wealth, peak, drop, worst, dead, at = 100.0, 100.0, 0.0, math.inf, 0, 0
    for h in range(hours):
        a = h * 60
        if broke:
            cash, paid_in, broke = cash + 100, paid_in + 100, False
        shut = [p for p in held if p[2] < a]                                    # closed with the last minute of the hour before
        held = [p for p in held if p[2] >= a]
        for p in shut:
            cash += p[0] * p[5]
        if h % 24 == 0 and (datetime.fromtimestamp(START // 10**6, timezone.utc) + timedelta(hours=h)).day == 1:
            worth = cash + sum(p[0] * (p[4][a - 1 - p[1]] - 1) for p in held)
            out = max(0.0, min(cash, worth) - 100)
            cash, taken = cash - out, taken + out
        new = []
        while at < len(trades) and trades[at][0] < a + 60:
            new.append(trades[at])
            at += 1
        if new:
            marks = [p[0] * p[4][a - 1 - p[1]] for p in held]
            free = cash + sum(marks) - sum(p[0] for p in held) - sum(marks) / lev
            want = (60 - len(held)) * unit / lev
            part = max(0.0, min(1.0, free / want))
            part = 1.0 if part > 1 - 1e-9 else part
            held += [[part * unit, *t] for t in new] if part > 0 else []
        floor = math.inf
        if not held:
            floor = cash
        for j in range(a, a + 60) if held else ():
            run = value = size = 0.0
            for p in held:
                if p[1] <= j <= p[2]:
                    low = p[0] * p[3][j - p[1]]
                    value, size = value + low, size + p[0]
                elif j > p[2]:
                    run += p[0] * p[5]
                if a <= p[1] <= j:                                              # an older one's cost is in the cash
                    run -= p[0] * cost
            if size:
                equity = cash + run + value - size
                worst = min(worst, equity / value)
                if equity / value < 0.05:
                    dead, broke, cash, held, floor = dead + 1, True, 0.0, [], 0.0
                    break
                floor = min(floor, equity)
            else:
                floor = min(floor, cash + run)
        keep = []
        for p in held:                                                          # costs of this hour's fills, exits inside it
            if p[1] >= a:
                cash -= p[0] * cost
            if p[2] < a + 59:
                cash += p[0] * p[5]
            else:
                keep.append(p)
        held = keep
        drop = max(drop, peak - (floor + taken - paid_in))
        open_ = sum(p[0] * (p[5] if p[2] == a + 59 else p[4][a + 59 - p[1]] - 1) for p in held)
        wealth = cash + open_ + taken - paid_in
        peak = max(peak, wealth)
    return {"liquidations": dead, "lowest_ratio": worst, "dd_low": drop / 100, "net_year": (wealth - 100) / 100 / (hours / 24 / 365.25)}


def touched(coin: str, spot: Spot, days: dict, own: dict[int, tuple[float, float]]) -> list[tuple[bool, bool, bool | None]]:
    """(daily answer, minutes' answer, the answer on Hyperliquid's own bid) of every hour and level spot's low reached."""
    out = []
    for t, d in sorted(days.items()):
        for h in range(t, t + D, H):
            i = (h - START) // M
            low = spot.l[i:i + 60]
            j = i - 1
            while not spot.has[j]:
                j -= 1
            seen = [own[x][0] for x in range(h, h + H, M) if x in own]
            if np.isnan(low).all() or j < i - 60 or not seen:
                continue
            ref = next((own[x][1] for x in range(h - M, h - H - M, -M) if x in own), None)
            for lev in (0.04, 0.07, 0.10):
                if np.nanmin(low) <= spot.c[j] * (1 - lev) * 0.998:
                    bar = spot.c[j] * (1 - lev) * d["r"] * 0.998
                    out.append((d["low"] <= bar, min(seen) <= bar, None if ref is None else min(seen) <= ref * (1 - lev) * 0.998))
    return out


def table(root: Path, fills: list[dict]) -> dict:
    hl, trades, covered, days_all, days_fill, touches = candles(root), [], [], [], [], []
    m1 = pq.read_table(root / "free/hl_candles/m1.parquet", columns=["coin", "ts_us", "low", "close"])
    m1 = {c: m1[c].to_numpy(zero_copy_only=False) for c in m1.column_names}
    for coin in sorted({f["coin"] for f in fills}):
        spot = Spot(root / f"hist/binance_spot/klines_1m/symbol={coin}USDT")
        days = joined(coin, spot, hl[perp(coin)], 0, LOCK)
        r = pq.read_table(root / f"free/perps_all/hyperliquid/funding/{perp(coin)}.parquet", columns=["ts_us", "funding_rate"]).to_pydict()
        rates = {round(t / H) * H: v for t, v in zip(*r.values()) if t < LOCK and v is not None}
        with_fill = set()
        for f in (x for x in fills if x["coin"] == coin):
            low, close = path(f, spot)
            marks = {"stored": low, "day": list(low), "hour": list(low)}
            for j in range(len(low)):
                t = f["fill_t"] + j * M
                d = days.get(t // D * D)
                if d and d["hl"] < d["spot"]:
                    marks["day"][j] = low[j] * d["hl"] / d["spot"]
                    if t // H * H == d["hour"]:
                        marks["hour"][j] = marks["day"][j]
            d = days.get(f["fill_t"] // D * D)
            e = {**f, "marks": marks, "close": close, "a": (f["fill_t"] - START) // M, "b": (f["exit_t"] - START) // M, "gone": False, "pay": None}
            if d:
                with_fill.add(f["fill_t"] // D * D)
                e |= {"gone": d["low"] > f["entry"] * d["r"] * 0.998, "gap": (d["low"] / (f["entry"] * d["r"] * 0.998) - 1) * 1e4,
                      "tested": d["hour"] == f["fill_t"] // H * H, "pay": pay(f, rates, spot)}
                covered.append(e)
            trades.append(e)
        days_all += [d for d in days.values() if d["n"] >= 1430]
        days_fill += [d for t, d in days.items() if t in with_fill and d["n"] >= 1430]
        g = (m1["coin"] == perp(coin)) & (m1["ts_us"] < CHECK_END)
        own = {t: (low, c) for t, low, c in zip(*(m1[x][g].tolist() for x in ("ts_us", "low", "close")))}
        full = np.unique(np.fromiter(own, dtype=np.int64) // D, return_counts=True)
        full = {int(x) * D for x, n in zip(*full) if n >= 1430}
        since = us(2026, 11, 29) if coin in MAJORS else us(2026, 12, 7)
        real = {t: d for t, d in joined(coin, spot, hl[perp(coin)], since, CHECK_END).items() if t in full}
        touches += touched(coin, spot, real, own)
        del spot
    known = [e["pay"] for e in covered if e["pay"] is not None]
    mean = math.fsum(known) / len(known)
    for e in trades:
        e["pay"] = mean if e["pay"] is None else e["pay"]
    trades.sort(key=lambda e: (e["fill_t"], e["coin"], e["level"]))
    n, tested = len(covered), [e for e in covered if e["tested"]]

    def cell(kind, lev, cost, sel=trades, paid=False):
        return account([(e["a"], e["b"], e["marks"][kind], e["close"], e["exit"] / e["entry"] - 1 - (e["pay"] if paid else 0)) for e in sel], lev, cost)
    left = [e for e in trades if not e["gone"]]
    yes = [t for t in touches if t[0]]

    def lost(sel):
        return -math.fsum(e["exit"] / e["entry"] - 1 - 0.0009 if e["gone"] else e["pay"] for e in sel) / len(sel) * 1e4
    year = {e["fill_t"]: str(datetime.fromtimestamp(e["fill_t"] // 10**6, timezone.utc).year) for e in covered}
    return {"fills": n, "missed": sum(e["gone"] for e in covered), "tested": len(tested), "tested_missed": sum(e["gone"] for e in tested),
            "funding": mean * 1e4,
            "change": {str(q): -math.fsum(e["exit"] / e["entry"] - 1 - q / 1e4 if e["gone"] else e["pay"] for e in covered) / n * 1e4 for q in (9, 20)},
            "depth": {"all coin days": depth(days_all), "days with a covered fill": depth(days_fill)}, "only": alone(days_all),
            "accounts": {f"{v} {lev} {q}": cell(v, lev, q / 1e4) for v in ("stored", "day", "hour") for lev in (1, 2) for q in (9, 20)},
            "equity": {f"{lev} {w}": 2160 / cell("stored", lev, 0.002, s, p)["net_year"] for lev in (1, 2)
                       for w, s, p in (("as stored", trades, False), ("with funding", trades, True), ("with funding, without the missed fills", left, True))},
            "years": {y: lost([e for e in covered if year[e["fill_t"]] == y]) for y in sorted(set(year.values()))},
            "gap": float(np.median([e["gap"] for e in covered if e["gone"]])),
            "touches": [len(touches), len(yes), sum(not t[1] for t in yes), sum(t[2] is False for t in yes),
                        sum(t[1] for t in touches if not t[0]), sum(t[2] is True for t in touches if not t[0])]}


def stored(o: dict) -> dict:
    """The study's json in the shape of table()."""
    a = o["check"]["all"]
    return {**{x: o["missed"][x] for x in ("fills", "missed", "tested", "tested_missed")}, "funding": o["funding"]["mean"],
            "change": {q: x["total"] for q, x in o["change"].items()},
            "depth": {n: {x: d[x] for x in ("days", "spot", "hl", "p50", "deeper", "deeper_100")} for n, d in o["depth"].items()},
            "only": [[x["hl_only"], x["spot_only"]] for x in o["only"]],
            "accounts": {f"{c['version']} {c['leverage']} {c['cost']}": {x: c[x] for x in ("liquidations", "lowest_ratio", "dd_low", "net_year")}
                         for c in o["accounts"]},
            "equity": {f"{e['leverage']} {e['case']}": e["mean"] for e in o["equity"]},
            "years": {y: x["total"] for y, x in o["later"]["years"].items()}, "gap": o["later"]["gap"]["p50"],
            "touches": [a[x] for x in ("touches", "daily_yes", "denied", "denied_own", "no_but_minutes", "no_but_own")]}


def differ(a, b, at: str = "") -> list[tuple[float, str]]:
    """The relative distance of every number, inf where the shapes differ."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return [x for n in a for x in differ(a[n], b[n], f"{at}/{n}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differ(p, q, f"{at}/{i}")]
    if any(isinstance(x, (dict, list, type(None))) for x in (a, b)):
        return [(0.0 if a == b else math.inf, at)]
    return [(0.0 if a == b else abs(a - b) / max(1.0, abs(a), abs(b)), at)]


def main() -> int:
    fills = [f for n in ("stinkbid_s1", "stinkbid_x17") for f in json.loads((RESULTS / f"{n}.json").read_text(encoding="utf-8"))["fills"]
             if START <= f["fill_t"] < END]
    mine = table(Path(os.environ.get("PYTHIA_DATA", "/data")), fills)
    d = differ(mine, stored(json.loads((RESULTS / "stinkbid_hl_lows.json").read_text(encoding="utf-8"))))
    bad = [x for x in d if not x[0] <= SAME]
    print(f"{len(d)} numbers, largest difference {max(d)[0]:.2g} at {max(d)[1]}: {'the same' if not bad else 'DIFFERENT'}")
    for x in bad:
        print(f"  {x[1]}: {x[0]:.3g}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
