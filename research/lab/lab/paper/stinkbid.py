"""F1: stink bids forward on Hyperliquid's own minutes, paper (results/stinkbid_f1_prereg.md). No real money.

    python -m lab.paper.stinkbid              one run (the job paper-stinkbid: daily 01:10 UTC)
    python -m lab.paper.stinkbid --dry-run    print today's row, write nothing

S1's rule unchanged (lab.experiments.stinkbid_s1), replayed every day on every stored Hyperliquid minute
(free/hl_candles/m1.parquet, job free-hl-candles) from 2026-12-02 00:00 UTC to the last full hour. A fill whose exit
the data has not reached is open, marked at the last close. The twin: the same replay on the live Binance minutes
(lab.candles.store, binance_rest), reported, never judged.

Book: <data>/paper/stinkbid/ (fills.csv, journal.csv with equity_usd of the Hyperliquid book, latest.json).
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..experiments import stinkbid_s1 as s1

NAME = "stinkbid"
PREREG = "research/lab/results/stinkbid_f1_prereg.md"
START_US = 1_796_169_600_000_000        # 2026-12-02 00:00 UTC
JUDGE_DAY = "2027-12-01"
FILL_COLS = ["venue", "coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "net", "open"]
COLS = ["day", "last_hour_us", "equity_usd", "dd", "closed", "open", "net_bps", "twin_equity_usd", "twin_closed",
        "twin_open", "twin_net_bps", "both", "hl_only", "twin_only", "minutes_hl", "minutes_twin"]


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def frame_to_m(df) -> dict:
    df = df.sort("ts_us")
    return {"t": df["ts_us"].to_numpy().astype(np.int64), "h": df["high"].to_numpy().astype(float),
            "l": df["low"].to_numpy().astype(float), "c": df["close"].to_numpy().astype(float)}


def hl_minutes(hi: int) -> dict[str, dict]:
    from ..collect import pit
    df = pit.read("hl_candles", "m1")
    out = {}
    for c in s1.COINS:
        if df is None:
            break
        d = df.filter((df["coin"] == c) & (df["ts_us"] >= START_US - s1.HOUR_US) & (df["ts_us"] < hi))
        if d.height:
            out[c] = frame_to_m(d)
    return out


def twin_minutes(hi: int) -> dict[str, dict]:
    from ..candles import store
    out = {}
    for c in s1.COINS:
        try:
            d = store.read_store("binance_rest", c, "1m", START_US - s1.HOUR_US, hi)
        except Exception:  # noqa: BLE001 - the twin is reported only; a missing store leaves it out
            continue
        if d is not None and d.height:
            out[c] = frame_to_m(d.rename({"open_time_us": "ts_us"}))
    return out


def replay(ms: dict[str, dict], hi: int) -> tuple[list[dict], dict]:
    """Fills from START_US on (open when the data ended first) and the book's equity and drawdown."""
    fills = [dict(f, open=f["how"] == "end") for f in s1.run_all(ms) if f["fill_t"] >= START_US]
    if not fills:
        return [], {"equity": s1.CASH, "dd": 0.0}
    bk = s1.book(fills, ms, START_US, hi)
    closed = sum(s1.ORDER_USD * f["net"] for f in fills if not f["open"])
    opened = 0.0
    for f in fills:
        if f["open"]:
            last = float(ms[f["coin"]]["c"][-1])
            opened += s1.ORDER_USD * (last / f["entry"] - 1)
    return fills, {"equity": s1.CASH + closed + opened, "dd": bk["dd"]}


def compare(a: list[dict], b: list[dict]) -> dict:
    key = lambda f: (f["coin"], f["level"], f["fill_t"] - f["fill_t"] % s1.HOUR_US)  # noqa: E731
    ka, kb = {key(f) for f in a}, {key(f) for f in b}
    return {"both": len(ka & kb), "hl_only": len(ka - kb), "twin_only": len(kb - ka)}


def net_bps(fills: list[dict]) -> float | None:
    c = [f["net"] for f in fills if not f["open"]]
    return round(float(np.mean(c)) * 1e4, 1) if c else None


def run(root: Path | None = None, now: int | None = None, hl: dict | None = None, twin: dict | None = None,
        write: bool = True) -> dict:
    from ..ops import notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    hi = now - now % s1.HOUR_US
    hl = hl_minutes(hi) if hl is None else hl
    twin = twin_minutes(hi) if twin is None else twin
    fa, ba = replay(hl, hi)
    fb, bb = replay(twin, hi)
    row = {"day": _day(now), "last_hour_us": hi, "equity_usd": round(ba["equity"], 4), "dd": round(ba["dd"], 6),
           "closed": sum(not f["open"] for f in fa), "open": sum(f["open"] for f in fa), "net_bps": net_bps(fa),
           "twin_equity_usd": round(bb["equity"], 4), "twin_closed": sum(not f["open"] for f in fb),
           "twin_open": sum(f["open"] for f in fb), "twin_net_bps": net_bps(fb), **compare(fa, fb),
           "minutes_hl": sum(len(m["t"]) for m in hl.values()), "minutes_twin": sum(len(m["t"]) for m in twin.values())}
    fills = [{"venue": "hyperliquid", **f} for f in fa] + [{"venue": "binance_twin", **f} for f in fb]
    if write:
        d = root / "paper" / NAME
        d.mkdir(parents=True, exist_ok=True)
        with (d / "fills.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FILL_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(fills)
        j = d / "journal.csv"
        rows = []
        if j.exists():
            with j.open(encoding="utf-8", newline="") as fh:
                rows = [r for r in csv.DictReader(fh) if r.get("day") != row["day"]]
        rows.append(row)
        with j.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
        (d / "latest.json").write_text(json.dumps({"prereg": PREREG, "judged": JUDGE_DAY, "row": row}, indent=1),
                                       encoding="utf-8")
    return {"row": row, "fills": fills}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    r = run(write="--dry-run" not in argv)["row"]
    print(f"{NAME}: Hyperliquid {r['equity_usd']:.2f} USD, {r['closed']} closed, {r['open']} open, dd {r['dd']:.2%}; "
          f"twin {r['twin_equity_usd']:.2f} USD, {r['twin_closed']} closed; both {r['both']}, only HL "
          f"{r['hl_only']}, only twin {r['twin_only']}; minutes {r['minutes_hl']} / {r['minutes_twin']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
