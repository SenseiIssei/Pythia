"""Second program for cascade_residual: every event, its picks and control, every event's net and the judged means again from the raw
files, without importing the study or its functions; only the list of names left out is shared.

    python -m lab.experiments.cascade_residual_check

Plain Python on dicts by hour number, compared with results/cascade_residual.json. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from multiprocessing import get_context
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
HOUR = 3_600_000_000


def hour(y: int, m: int, d: int) -> int:
    return (date(y, m, d).toordinal() - date(1970, 1, 1).toordinal()) * 24


FIRST, END = hour(2020, 1, 1), hour(2026, 7, 1)


def columns(folder: Path, cols: list[str]) -> list[tuple]:
    rows = []
    for p in sorted(folder.glob("*.parquet")):
        if p.name < "2026-07":
            x = pq.ParquetFile(p).read(columns=cols).to_pydict()
            rows += zip(*(x[c] for c in cols))
    return rows


def coin_of(symbol: str) -> str:
    n = symbol[:-4]
    for m in ("1000000", "1000", "1M"):
        if n.startswith(m) and n != m:
            n = n[len(m):]
            break
    return {"LUNA2": "LUNA", "DODOX": "DODO", "RAYSOL": "RAY"}.get(n, n)


class Coin:
    """One life of a coin: hour -> close, hour -> quote volume, the days its perp traded and its settlements by hour."""

    def __init__(self, name: str, bars: dict, days: set, paid: dict):
        self.name, self.days, self.paid = name, days, paid
        self.close = {h: c for h, (c, _) in bars.items()}
        self.qv = {h: q for h, (_, q) in bars.items()}
        self.ret = {h: c / self.close[h - 1] - 1 for h, c in self.close.items() if h - 1 in self.close}

    def row(self, t: int) -> float | None:
        """The volume of the 28 days before hour t when the coin counts in t."""
        d = t // 24
        if t not in self.ret or not any(d - k in self.days for k in (1, 2, 3, 4)) or not any(h in self.paid for h in range(t - 23, t + 1)):
            return None
        if sum(h in self.ret for h in range(t - 672, t)) < 640:
            return None
        return math.fsum(self.qv.get(h, 0.0) for h in range(t - 672, t))

    def long(self, t: int) -> float | None:
        """Price less funding of a long from the end of hour t + 1 to the end of hour t + 25, over the entry."""
        if t + 1 not in self.close:
            return None
        base = last = self.close[t + 1]
        due, paid = 0.0, 0.0
        for h in range(t + 2, t + 26):
            due += self.paid.get(h + 1, 0.0) * self.close.get(h, last)      # settled at the end of hour h
            if h in self.close:
                last, paid = self.close[h], due                             # an ended coin closes at its last bar
        return (last - paid) / base - 1


def load(job: tuple) -> list[Coin]:
    root, spot, perps, name = job
    bars, before, out = {}, None, []
    seen = {}
    for t, c, v, q in columns(root / "binance_spot/klines_1h" / f"symbol={spot}", ["open_time_us", "close", "volume", "quote_volume"]):
        if v > 0 and FIRST <= t // HOUR < END:
            seen.setdefault(t // HOUR, (c, q))
    for h in sorted(seen):
        if before and name != "BTC" and (h - before[0] > 72 or not 0.1 <= seen[h][0] / before[1] <= 10):
            out.append(bars)
            bars = {}
        bars[h], before = seen[h], (h, seen[h][0])
    if not seen:
        return []
    out.append(bars)
    days, paid = set(), {}
    for s in perps:
        own = {t // (24 * HOUR) for t, v in columns(root / "binance_um/klines_1d" / f"symbol={s}", ["open_time_us", "volume"]) if v > 0}
        days |= own
        for t, r in columns(root / "binance_um/funding" / f"symbol={s}", ["funding_time_us", "funding_rate"]):
            h = round(t / HOUR)
            if r is not None and any((h - 1) // 24 - k in own for k in range(5)):       # a dead perp's settlements go on in the store
                paid.setdefault(h, r)
    return [Coin(name if k == len(out) - 1 else f"{name}~{k}", b, days, paid) for k, b in enumerate(out)]


def left_out() -> set[str]:
    from ..universe import NOT_COINS
    from .upbit_fade_control import NEVER
    return {n[:-4] for n in NEVER} | set(NOT_COINS)


def everything(root: Path) -> tuple[Coin, list[Coin]]:
    perps, out = {}, left_out()
    for p in (root / "binance_um/klines_1d").glob("symbol=*USDT"):
        perps.setdefault(coin_of(p.name[7:]), []).append(p.name[7:])
    jobs = [(root, s, perps[c], c) for p in sorted((root / "binance_spot/klines_1h").glob("symbol=*USDT"))
            if (c := coin_of(s := p.name[7:])) in perps and (c == "BTC" or (c not in out and s[:-4] not in out))]
    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as ex:
        coins = [x for xs in ex.map(load, jobs, chunksize=8) for x in xs]
    return next(c for c in coins if c.name == "BTC"), [c for c in coins if c.name != "BTC"]


def residual(c: Coin, btc: Coin, t: int) -> float:
    hs = [h for h in range(t - 672, t) if h in c.ret and h in btc.ret]
    mx, my = (math.fsum(z.ret[h] for h in hs) / len(hs) for z in (btc, c))
    beta = math.fsum((btc.ret[h] - mx) * (c.ret[h] - my) for h in hs) / math.fsum((btc.ret[h] - mx) ** 2 for h in hs)
    return c.ret[t] - beta * btc.ret[t]


def study(btc: Coin, coins: list[Coin]) -> list[dict]:
    fell: dict[int, int] = {}
    for c in coins:
        for h, r in c.ret.items():
            if r <= -0.0399:
                fell[h] = fell.get(h, 0) + 1
    out, last = [], 0
    for t in sorted(h for h, n in fell.items() if n >= 10):
        if t - last < 24 or t - 672 < FIRST or t not in btc.ret:
            continue
        top = sorted((-v, c.name, c) for c in coins if (v := c.row(t)) is not None)[:100]
        if len(top) < 20 or statistics.median(c.ret[t] for *_, c in top) > -0.04:
            continue
        last = t
        if t + 1 not in btc.close or t + 25 >= END:
            continue
        res = sorted((residual(c, btc, t), c.name, c) for *_, c in top)
        near = sorted((abs(r), n, c) for r, n, c in res[10:])[:10]

        def net(cs: list) -> float:
            return statistics.fmean(x for *_, c in cs if (x := c.long(t)) is not None) - btc.long(t) - 0.004
        out.append({"event": datetime.fromtimestamp(t * 3600, timezone.utc).strftime("%Y-%m-%d %H:%M"), "picks": " ".join(n for _, n, _ in res[:10]),
                    "control": " ".join(n for _, n, _ in near), "net": net(res[:10]), "control_net": net(near)})
    return out


def main() -> int:
    mine = study(*everything(Path(os.environ.get("PYTHIA_DATA", "/data")) / "hist"))
    o = json.loads((RESULTS / "cascade_residual.json").read_text(encoding="utf-8"))
    if "stopped" in o:
        print(f"{len(mine)} events here; the study: {o['stopped']}")
        return int(len(mine) != o["found"])
    a, b = {r["event"]: r for r in mine}, {r["event"]: r for r in o["events"]}
    off = sorted(k for k in a.keys() | b.keys() if k not in a or k not in b or any(a[k][x] != b[k][x] for x in ("picks", "control"))
                 or any(abs(a[k][x] - b[k][x]) > 1e-9 for x in ("net", "control_net")))
    mean, diff = statistics.fmean(r["net"] for r in mine), statistics.fmean(r["net"] - r["control_net"] for r in mine)
    v = o["verdict"]
    print(f"{len(a)} events here, {len(b)} in the study, {len(off)} differ {off[:5]}")
    print(f"mean net {mean * 1e4:.6f} bps an event against {v['mean'] * 1e4:.6f}, over the control {diff * 1e4:.6f} against {v['diff'] * 1e4:.6f}")
    return int(bool(off) or abs(mean - v["mean"]) > 1e-9 or abs(diff - v["diff"]) > 1e-9)


if __name__ == "__main__":
    raise SystemExit(main())
