"""Second program for coinbase_listing_fade: every trade again from the raw files, without importing the study.

    python -m lab.experiments.coinbase_listing_fade_check

Shares nothing with the study but its committed event table and its .json, which it checks: events and controls (prices,
funding, net, peak), the mean and the clustered t. Then the perp's return from the close of L + 1 to L + 31 against the
coin's own on Coinbase as T7 stored it: a large gap would show a perp of another coin. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

RESULTS = Path(__file__).resolve().parents[2] / "results"
LOCKBOX = datetime(2026, 7, 1, tzinfo=timezone.utc)
HOLD, COST = 7, 0.0040
SAME, FAR = 1e-9, 0.05


def close_of(day: str, plus: int = 0) -> datetime:
    """24:00 UTC of a day, so many days later."""
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc) + timedelta(days=1 + plus)


class Perp:
    def __init__(self, base: Path, symbol: str):
        k = pl.read_parquet(sorted((base / "klines_1d" / f"symbol={symbol}").glob("*.parquet")),
                            columns=["open_time_us", "high", "close", "volume"])
        self.bar = {}                                                    # close time -> (high, close, volume)
        for t, h, c, v in k.iter_rows():
            end = datetime.fromtimestamp(t // 1_000_000, timezone.utc) + timedelta(days=1)
            if end <= LOCKBOX:
                self.bar.setdefault(end, (h, c, v))
        f = pl.read_parquet(sorted((base / "funding" / f"symbol={symbol}").glob("*.parquet")),
                            columns=["funding_time_us", "funding_rate"])
        self.rate = {}                                                   # settlement to the minute -> rate
        for t, r in f.iter_rows():
            at = datetime.fromtimestamp(round(t / 60e6) * 60, timezone.utc)
            if r is not None and t < LOCKBOX.timestamp() * 1e6:
                self.rate.setdefault(at, r)

    def paid(self, a: datetime, z: datetime) -> float:
        """Funding a long pays from a to z, on the last daily close before each settlement over the entry's."""
        out = 0.0
        for at, r in self.rate.items():
            if a < at <= z:
                mark = max(e for e in self.bar if e <= at)          # at 24:00 the close of that moment
                out += r * self.bar[mark][1] / self.bar[a][1]
        return out


def trade(coin: Perp, btc: Perp, day: str) -> dict:
    a = close_of(day)
    z = max(e for e, b in coin.bar.items() if a <= e <= close_of(day, HOLD) and b[2] > 0)
    px = 1 - coin.bar[z][1] / coin.bar[a][1]
    bpx = btc.bar[z][1] / btc.bar[a][1] - 1
    f, bf = coin.paid(a, z), -btc.paid(a, z)
    return {"coin_px": px, "btc_px": bpx, "f_coin": f, "f_btc": bf, "net": px + bpx + f + bf - COST,
            "peak": max((b[0] for e, b in coin.bar.items() if a < e <= z), default=coin.bar[a][1]) / coin.bar[a][1] - 1}


def clustered(nets: list[tuple[str, float]]) -> tuple[float, float]:
    m = math.fsum(x for _, x in nets) / len(nets)
    day = defaultdict(float)
    for d, x in nets:
        day[d] += x - m
    g = len(day)
    return m, m / (math.sqrt(sum(v * v for v in day.values()) * g / (g - 1)) / len(nets))


def check(base: Path, table: list[dict], o: dict, t7: list[dict]) -> dict:
    """Largest difference to the study's trades, its mean and t again, and the perps far from the coin's Coinbase return."""
    seen: dict[str, Perp] = {}

    def perp(s: str) -> Perp:
        if s not in seen:
            seen[s] = Perp(base, s)
        return seen[s]
    btc, use = perp("BTCUSDT"), [e for e in table if e["status"] == "event"]
    if [(e["coin"], e["day"], e["perp"]) for e in use] != [(r["event"]["market"], r["event"]["day"], r["perp"]) for r in o["rows"]]:
        raise SystemExit("the study's events are not the committed table's")
    worst, n, nets, far, compared = 0.0, 0, [], [], 0
    own = {(e["coin"], e["L"]): e["ret"] for e in t7}
    for r in o["rows"]:
        e = r["event"]
        t = trade(perp(r["perp"]), btc, e["day"])
        nets.append((e["day"], t["net"]))
        worst = max(worst, *(abs(t[k] - e[k]) for k in t))
        for c in r["a"] + r["b"]:
            u = trade(perp(c["perp"]), btc, e["day"])
            worst, n = max(worst, *(abs(u[k] - c[k]) for k in u if k != "peak")), n + 1
        b, i, j = perp(r["perp"]).bar, close_of(e["day"], 1), close_of(e["day"], 31)
        if i in b and j in b:
            compared += 1
            here, there = b[j][1] / b[i][1] - 1, own[e["market"], e["day"]]
            if abs(here - there) > FAR:
                far.append((e["market"], e["day"], here, there))
    m, t = clustered(nets)
    return {"events": len(nets), "controls": n, "worst": worst, "mean": m, "t": t, "compared": compared, "far": far,
            "same": worst <= SAME and abs(m - o["summary"]["mean"]) <= SAME and abs(t - o["summary"]["t"]) <= 1e-6}


def main() -> int:
    read = lambda n: json.loads((RESULTS / n).read_text(encoding="utf-8"))  # noqa: E731
    with (RESULTS / "coinbase_listing_fade_events.csv").open(encoding="utf-8", newline="") as fh:
        table = list(csv.DictReader(fh))
    base = Path(os.environ.get("PYTHIA_DATA", "/data")) / "hist/binance_um"
    c = check(base, table, read("coinbase_listing_fade.json"), read("cb_listing_t7.json")["events"])
    print(f"{c['events']} events and {c['controls']} control trades, largest difference {c['worst']:.2g}; mean "
          f"{c['mean'] * 1e4:+.1f} bps, clustered t {c['t']:.3f}: {'the same' if c['same'] else 'DIFFERENT'}")
    print(f"30 days on Coinbase against the perp: {c['compared']} compared, {len(c['far'])} more than {FAR:.0%} apart")
    for coin, day, here, there in c["far"]:
        print(f"  {coin} {day}: perp {here:+.1%}, Coinbase {there:+.1%}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
