"""Second program for upbit_fade_hl_prices: the events, returns and margins again from the raw files, without importing
the study or anything it uses.

    python -m lab.experiments.upbit_fade_hl_prices_check

Shares only the committed event table and the study's .json, which it checks: which events drop out, each part, net, peak
and margin, and the mean. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
LOCKBOX = datetime(2026, 7, 1, tzinfo=timezone.utc)
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
SAME = 1e-9
PERP = {"PEPE": "kPEPE", "MET2": "MET"}         # the other coins carry their own name


def when(us: int) -> datetime:
    return datetime.fromtimestamp(us // 1_000_000, timezone.utc)


def load(base: Path, coin: str) -> tuple[dict, dict]:
    """({candle's end: (open, high, close, volume)}, {settlement: rate}) before the lockbox."""
    t = pq.read_table(base / "hl_perps_1d/candles.parquet", columns=["ts_us", "open", "high", "close", "volume"],
                      filters=[("coin", "=", coin)]).to_pylist()
    f = pq.read_table(base / "perps_all/hyperliquid/funding" / f"{coin}.parquet", columns=["ts_us", "funding_rate"]).to_pylist()
    bar = {when(r["ts_us"]) + DAY: (r["open"], r["high"], r["close"], r["volume"]) for r in t}
    rate = {when(r["ts_us"] + 1_800_000_000).replace(minute=0, second=0): r["funding_rate"] for r in f}
    return {k: v for k, v in bar.items() if k <= LOCKBOX}, {k: v for k, v in rate.items() if k < LOCKBOX}


def alive(bar: dict, a: datetime) -> bool:
    ends = [a - i * DAY for i in range(30, -1, -1)]
    return (all(e in bar and bar[e][3] > 0 for e in ends)
            and all(2 / 3 <= bar[y][0] / bar[x][2] <= 1.5 for x, y in zip(ends, ends[1:])))


def paid(bar: dict, rate: dict, a: datetime, z: datetime) -> tuple[float, list[float]]:
    """(what a long of 1 at a pays to z, the running sum after each hour), a missing hour at the mean of the others."""
    run, there, hours = [0.0], 0, int((z - a) / HOUR)
    for i in range(1, hours + 1):
        at = a + i * HOUR
        mark = a + ((at - a) // DAY) * DAY                              # the last candle's end at or before the hour
        there += at in rate
        run.append(run[-1] + rate.get(at, 0.0) * bar[mark][2] / bar[a][2])
    return run[-1] * hours / there, run


def trade(coin: tuple[dict, dict], btc: tuple[dict, dict], a: datetime) -> dict:
    (bar, rate), z = coin, a + 7 * DAY
    p, q = bar[a][2], btc[0][a][2]
    got, run = paid(bar, rate, a, z)
    cost = paid(*btc, a, z)[0]
    need = max(bar[a + i * DAY][1] / p * 7 / 6 - 1 + max(-v for v in run[: 24 * i + 1]) for i in range(1, 8))
    out = {"coin_px": 1 - bar[z][2] / p, "btc_px": btc[0][z][2] / q - 1, "f_coin": got, "f_btc": -cost}
    return {**out, "net": math.fsum(out.values()) - 0.0040, "peak": max(bar[a + i * DAY][1] for i in range(1, 8)) / p - 1,
            "need": need}


def check(root: Path, table: list[dict], o: dict) -> dict:
    base = root / "free"
    btc, used, gone, worst, nets = load(base, "BTC"), [], [], 0.0, []
    mine = {r["market"]: r for r in o["events"]}
    for e in table:
        if e["status"] != "event" or e["hyperliquid"] != "yes":
            continue
        name = e["market"].removeprefix("KRW-")
        a = datetime.fromisoformat(e["day"]).replace(tzinfo=timezone.utc) + DAY
        coin = load(base, PERP.get(name, name))
        if not alive(coin[0], a):
            gone.append(e["market"])
            continue
        used.append(e["market"])
        t, r = trade(coin, btc, a), mine.get(e["market"])
        nets.append(t["net"])
        if r:
            worst = max(worst, abs(t["need"] - r["margin"]["need"]), *(abs(t[k] - r[k]) for k in t if k != "need"))
    mean = math.fsum(nets) / len(nets)
    return {"events": len(used), "dropped": gone, "worst": worst, "mean": mean,
            "same": used == [r["market"] for r in o["events"]] and gone == [g["market"] for g in o["dropped"]]
            and worst <= SAME and abs(mean - o["summary"]["hyperliquid"]["mean"]) <= SAME}


def main() -> int:
    with (RESULTS / "upbit_listing_fade_events.csv").open(encoding="utf-8", newline="") as fh:
        table = list(csv.DictReader(fh))
    c = check(Path(os.environ.get("PYTHIA_DATA", "/data")), table,
              json.loads((RESULTS / "upbit_fade_hl_prices.json").read_text(encoding="utf-8")))
    print(f"{c['events']} events, dropped {', '.join(c['dropped']) or 'none'}, largest difference {c['worst']:.2g}, mean "
          f"{c['mean'] * 1e4:+.1f} bps: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
