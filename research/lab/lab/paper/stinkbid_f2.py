"""F2: S1's stink bids forward on Hyperliquid's own minutes of X17's 17 coins, paper (results/stinkbid_f2_prereg.md).
No real money.

    python -m lab.paper.stinkbid_f2              one run (the job paper-stinkbid-f2: daily 01:20 UTC)
    python -m lab.paper.stinkbid_f2 --dry-run    print today's row, write nothing

S1's rule unchanged (lab.experiments.stinkbid_s1) on the 17 coins of lab.collect.hl_candles.X17 in
free/hl_candles/m1.parquet (job free-hl-candles), a 510 USD book of 10 USD orders. The start is 00:00 UTC of the first
day on which every coin has at least 99 % of its 1,440 minutes stored; found once, kept in start.json and never moved.
Until then each run writes a waiting row. Replayed every day from the start to the last full hour; a fill whose exit
the data has not reached is open, marked at the last close. The band: results/stinkbid_f2_band.json
(lab.experiments.stinkbid_f2_band), read by the forward report.

Book: <data>/paper/stinkbid_f2/ (start.json, fills.csv, journal.csv with equity_usd, latest.json).
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..collect.hl_candles import X17
from ..experiments import stinkbid_s1 as s1

NAME = "stinkbid_f2"
PREREG = "research/lab/results/stinkbid_f2_prereg.md"
COINS = tuple(X17)
CASH = s1.ORDER_USD * len(COINS) * len(s1.LEVELS)          # 510 USD
DAY_US = 24 * s1.HOUR_US
FULL = 0.99                                                 # share of a day's 1,440 minutes for the start
JUDGE_DAYS = 365
STRESS_BPS = 20.0 - s1.COST * 1e4                           # 20 bps a round trip beside S1's 9, reported
FILL_COLS = ["coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "net", "open"]
COLS = ["day", "status", "start_day", "last_hour_us", "equity_usd", "dd", "closed", "open", "net_bps", "net_bps_20",
        "cascade_share", "minutes", "low_coverage", "low_coin"]


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def frame_to_m(df) -> dict:
    df = df.sort("ts_us")
    return {"t": df["ts_us"].to_numpy().astype(np.int64), "h": df["high"].to_numpy().astype(float),
            "l": df["low"].to_numpy().astype(float), "c": df["close"].to_numpy().astype(float)}


def hl_minutes(lo: int, hi: int) -> dict[str, dict]:
    """The 17 coins' stored minutes from lo to before hi (lo None: all), one dict of arrays per coin with minutes.
    Scanned lazily: only these coins, rows and columns are read from the shared file."""
    import polars as pl

    from ..collect import pit
    p = pit.path("hl_candles", "m1")
    if not p.exists():
        return {}
    q = pl.scan_parquet(p).select("coin", "ts_us", "high", "low", "close").filter(
        pl.col("coin").is_in(list(COINS)) & (pl.col("ts_us") < hi))
    if lo is not None:
        q = q.filter(pl.col("ts_us") >= lo)
    df = q.collect()
    return {g["coin"][0]: frame_to_m(g) for _, g in df.group_by("coin") if g.height}


def coverage(ms: dict[str, dict], day_us: int) -> dict[str, float]:
    """Per coin of COINS, the share of the day's 1,440 minutes stored (0 for a coin without minutes)."""
    out = {}
    for c in COINS:
        m = ms.get(c)
        if m is None:
            out[c] = 0.0
            continue
        a, b = np.searchsorted(m["t"], [day_us, day_us + DAY_US])
        out[c] = float(b - a) / 1440
    return out


def find_start(ms: dict[str, dict], hi: int) -> int | None:
    """00:00 UTC of the first closed day on which every coin has FULL of its minutes, or None."""
    firsts = [m["t"][0] for m in ms.values() if len(m["t"])]
    if len(ms) < len(COINS) or not firsts:
        return None
    d = max(firsts) - max(firsts) % DAY_US
    while d + DAY_US <= hi:
        if min(coverage(ms, d).values()) >= FULL:
            return int(d)
        d += DAY_US
    return None


def cascade_share(fills: list[dict]) -> float | None:
    """The share of fills whose fill hour holds fills of two or more coins."""
    if not fills:
        return None
    by: dict[int, set] = {}
    for f in fills:
        by.setdefault(f["fill_t"] - f["fill_t"] % s1.HOUR_US, set()).add(f["coin"])
    return float(np.mean([len(by[f["fill_t"] - f["fill_t"] % s1.HOUR_US]) >= 2 for f in fills]))


def replay(ms: dict[str, dict], start: int, hi: int) -> tuple[list[dict], dict]:
    """Fills from start on (open when the data ended first) and the book's equity and drawdown."""
    fills = [dict(f, open=f["how"] == "end") for f in s1.run_all(ms) if f["fill_t"] >= start]
    if not fills:
        return [], {"equity": CASH, "dd": 0.0}
    bk = s1.book(fills, ms, start, hi, cash=CASH)
    closed = sum(s1.ORDER_USD * f["net"] for f in fills if not f["open"])
    opened = sum(s1.ORDER_USD * (float(ms[f["coin"]]["c"][-1]) / f["entry"] - 1) for f in fills if f["open"])
    return fills, {"equity": CASH + closed + opened, "dd": bk["dd"]}


def breakdown(fills: list[dict]) -> dict:
    """Net bps a closed fill per coin and per level, with the counts (reported, not judged)."""
    def agg(key) -> dict:
        g: dict = {}
        for f in fills:
            if not f["open"]:
                g.setdefault(key(f), []).append(f["net"])
        return {str(k): {"fills": len(v), "net_bps": round(float(np.mean(v)) * 1e4, 1)} for k, v in sorted(g.items())}
    return {"coin": agg(lambda f: f["coin"]), "level": agg(lambda f: f["level"])}


def _write_csv(p: Path, cols: list[str], rows: list[dict]) -> None:
    with p.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def run(root: Path | None = None, now: int | None = None, hl: dict | None = None, write: bool = True) -> dict:
    from ..ops import notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    hi = now - now % s1.HOUR_US
    d = root / "paper" / NAME
    st = notify.read_json(d / "start.json") or {}
    start = st.get("start_us")
    if start is None:
        ms = hl_minutes(None, hi) if hl is None else hl
        start = find_start(ms, hi)
        found = start is not None
    else:
        ms = hl_minutes(start - s1.HOUR_US, hi) if hl is None else hl
        found = False
    last_day = hi - hi % DAY_US - DAY_US
    cov = coverage(ms, last_day) if ms else {c: 0.0 for c in COINS}
    low = min(cov, key=cov.get)
    row = {"day": _day(now), "status": "waiting", "start_day": "", "last_hour_us": hi, "equity_usd": CASH, "dd": 0.0,
           "closed": 0, "open": 0, "net_bps": None, "net_bps_20": None, "cascade_share": None,
           "minutes": sum(len(m["t"]) for m in ms.values()), "low_coverage": round(cov[low], 4), "low_coin": low}
    fills: list[dict] = []
    if start is not None:
        fills, bk = replay(ms, start, hi)
        closed = [f for f in fills if not f["open"]]
        nb = round(float(np.mean([f["net"] for f in closed])) * 1e4, 1) if closed else None
        row |= {"status": "running", "start_day": _day(start), "equity_usd": round(bk["equity"], 4),
                "dd": round(bk["dd"], 6), "closed": len(closed), "open": len(fills) - len(closed), "net_bps": nb,
                "net_bps_20": None if nb is None else round(nb - STRESS_BPS, 1), "cascade_share":
                None if not closed else round(cascade_share(closed), 4)}
    if write:
        d.mkdir(parents=True, exist_ok=True)
        if found:
            (d / "start.json").write_text(json.dumps({"start_us": start, "start_day": _day(start), "found_at":
                                                      _day(now), "rule": f"every coin at least {FULL:.0%} of its "
                                                      "minutes"}, indent=1), encoding="utf-8")
        _write_csv(d / "fills.csv", FILL_COLS, fills)
        j = d / "journal.csv"
        rows = []
        if j.exists():
            with j.open(encoding="utf-8", newline="") as fh:
                rows = [r for r in csv.DictReader(fh) if r.get("day") != row["day"]]
        rows.append(row)
        _write_csv(j, COLS, rows)
        judge = None if start is None else _day(start + JUDGE_DAYS * DAY_US)
        (d / "latest.json").write_text(json.dumps({"prereg": PREREG, "judged": judge, "cash_usd": CASH,
                                                   "coins": list(COINS), "row": row, "by": breakdown(fills),
                                                   "coverage_last_day": cov}, indent=1), encoding="utf-8")
    return {"row": row, "fills": fills, "start_us": start}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    r = run(write="--dry-run" not in argv)["row"]
    if r["status"] == "waiting":
        print(f"{NAME}: waiting for every coin at {FULL:.0%} of a day's minutes; lowest yesterday {r['low_coin']} "
              f"{r['low_coverage']:.1%}, {r['minutes']} minutes stored", flush=True)
    else:
        print(f"{NAME}: from {r['start_day']}, {r['equity_usd']:.2f} of {CASH:.0f} USD, {r['closed']} closed, "
              f"{r['open']} open, net {r['net_bps']} bps a fill, dd {r['dd']:.2%}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
