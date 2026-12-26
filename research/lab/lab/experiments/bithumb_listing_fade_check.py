"""Second program for bithumb_listing_fade: every trade again from the raw files, without importing the study.

    python -m lab.experiments.bithumb_listing_fade_check

Shares nothing with the study but its committed event table and its .json, which it checks: events and controls (prices,
funding, net, peak), both means, the clustered t, and from the exchanges' first days that each event is Bithumb's first
day and more than 30 days from Upbit's. The trade is coinbase_listing_fade_check's own program. Reads no Bithumb price.
Prints, writes nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path

import polars as pl

from .coinbase_listing_fade_check import RESULTS, SAME, Perp, clustered, trade

ON_UPBIT = {"MET": "MET2", "CLEAR": "CPOOL", "UP": "UP2", "WAXL": "AXL"}


def first_days(root: Path) -> tuple[dict[str, date], dict[str, date]]:
    """{coin: first won day} on Bithumb (Korean date) and on Upbit (UTC date)."""
    b = pl.read_parquet(root / "free/bithumb/candles_1d.parquet", columns=["market", "ts_us"])
    u = pl.read_parquet(root / "flow/upbit_krw_1d.parquet", columns=["market", "day_us"])

    def first(df: pl.DataFrame, plus_s: int) -> dict[str, date]:
        out: dict[str, int] = {}
        for m, t in df.iter_rows():
            out[m] = min(t, out.get(m, t))
        return {m.removeprefix("KRW-"): datetime.fromtimestamp(t // 1_000_000 + plus_s, timezone.utc).date()
                for m, t in out.items()}
    return first(b, 9 * 3600), first(u, 0)


def misplaced(root: Path, use: list[dict]) -> list[str]:
    """The events that are not Bithumb's first day or lie within 30 days of Upbit's."""
    here, there = first_days(root)
    out = []
    for e in use:
        d, u = date.fromisoformat(e["day"]), there.get(ON_UPBIT.get(e["coin"], e["coin"]))
        if here.get(e["coin"]) != d or (u is not None and abs((u - d).days) <= 30) or str(u or "") != e["upbit_day"]:
            out.append(e["coin"])
    return out


def check(root: Path, table: list[dict], o: dict) -> dict:
    base, seen = root / "hist/binance_um", {}

    def perp(s: str) -> Perp:
        if s not in seen:
            seen[s] = Perp(base, s)
        return seen[s]
    btc, use = perp("BTCUSDT"), [e for e in table if e["status"] == "event"]
    if [(e["coin"], e["day"], e["perp"]) for e in use] != [(r["event"]["market"], r["event"]["day"], r["perp"]) for r in o["rows"]]:
        raise SystemExit("the study's events are not the committed table's")
    worst, n, nets, ctl = 0.0, 0, [], []
    for r in o["rows"]:
        e = r["event"]
        t = trade(perp(r["perp"]), btc, e["day"])
        nets.append((e["day"], t["net"]))
        worst = max(worst, *(abs(t[k] - e[k]) for k in t))
        mine = []
        for c in r["a"]:
            u = trade(perp(c["perp"]), btc, e["day"])
            worst, n = max(worst, *(abs(u[k] - c[k]) for k in u if k != "peak")), n + 1
            mine.append(u["net"])
        ctl.append(math.fsum(mine) / len(mine))
    (m, t), cm, odd = clustered(nets), math.fsum(ctl) / len(ctl), misplaced(root, use)
    return {"events": len(nets), "controls": n, "worst": worst, "mean": m, "t": t, "control_mean": cm, "misplaced": odd,
            "same": worst <= SAME and abs(m - o["summary"]["mean"]) <= SAME and abs(t - o["summary"]["t"]) <= 1e-6
            and abs(cm - o["a"]["control"]["mean"]) <= SAME and not odd}


def main() -> int:
    with (RESULTS / "bithumb_listing_fade_events.csv").open(encoding="utf-8", newline="") as fh:
        table = list(csv.DictReader(fh))
    o = json.loads((RESULTS / "bithumb_listing_fade.json").read_text(encoding="utf-8"))
    c = check(Path(os.environ.get("PYTHIA_DATA", "/data")), table, o)
    print(f"{c['events']} events and {c['controls']} control trades, largest difference {c['worst']:.2g}; mean "
          f"{c['mean'] * 1e4:+.1f} bps, clustered t {c['t']:.3f}, controls {c['control_mean'] * 1e4:+.1f}; not independent or "
          f"on another day: {', '.join(c['misplaced']) or 'none'}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
