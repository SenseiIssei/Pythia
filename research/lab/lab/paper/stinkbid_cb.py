"""C1: stink bids forward on Coinbase's own minutes, paper (results/stinkbid_c1_prereg.md). No real money.

    python -m lab.paper.stinkbid_cb              one run (the job paper-stinkbid-cb: daily 01:15 UTC)
    python -m lab.paper.stinkbid_cb --dry-run    print today's row, write nothing

S1's rule unchanged (lab.experiments.stinkbid_s1), replayed every day on every stored Coinbase minute
(free/cb_candles/m1.parquet, job free-cb-candles) from 2026-12-03 00:00 UTC to the last full hour. Only the costs
are Coinbase's: the maker rate on the entry (a resting bid) and on a take profit (a resting sell), the taker rate on
a time exit (a market sell), under three pre-registered fee schedules, each its own book. A fill whose exit the data
has not reached is open, marked at the last close less the entry's maker fee. The twin: the same replay on the live
Binance minutes (lab.paper.stinkbid.twin_minutes), reported, never judged.

Book: <data>/paper/stinkbid_cb/ (fills.csv, journal.csv, latest.json). The executor lab.paper.cb_live reads the
journal (its record gate) and picks the schedule that fits the owner's account.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

from ..experiments import stinkbid_s1 as s1
from . import stinkbid as f1

NAME = "stinkbid_cb"
PREREG = "research/lab/results/stinkbid_c1_prereg.md"
START_US = 1_796_256_000_000_000        # 2026-12-03 00:00 UTC
JUDGE_DAY = "2027-12-03"
# (maker, taker) per schedule, cheapest first; the judged one fits the account's real rates (cb_live), else intro
SCHEDULES = {"eu_entry": (0.0025, 0.0050), "mid": (0.0040, 0.0060), "intro": (0.0060, 0.0120)}
DEFAULT_SCHEDULE = "intro"
FILL_COLS = ["venue", "coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "gross", "open"] + \
            [f"net_{s}" for s in SCHEDULES]
COLS = (["day", "last_hour_us", "closed", "open", "gross_bps"]
        + [f"{k}_{s}" for s in SCHEDULES for k in ("equity_usd", "net_bps", "dd")]
        + ["twin_closed", "twin_open", "twin_gross_bps", "both", "cb_only", "twin_only", "minutes_cb", "minutes_twin"])


def cost(how: str, schedule: str) -> float:
    """A round trip's fee: maker in, maker out on a take profit, taker out on a time exit (and on the data's end)."""
    maker, taker = SCHEDULES[schedule]
    return maker + (maker if how == "tp" else taker)


def pick(maker: float, taker: float) -> str | None:
    """The cheapest schedule whose rates are both at or above the account's; None when the account pays more than
    every schedule."""
    for name, (m, t) in SCHEDULES.items():
        if maker <= m + 1e-12 and taker <= t + 1e-12:
            return name
    return None


def cb_minutes(hi: int) -> dict[str, dict]:
    from ..collect import pit
    df = pit.read("cb_candles", "m1")
    out = {}
    for c in s1.COINS:
        if df is None:
            break
        d = df.filter((df["coin"] == c) & (df["ts_us"] >= START_US - s1.HOUR_US) & (df["ts_us"] < hi))
        if d.height:
            out[c] = f1.frame_to_m(d)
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
            out[c] = f1.frame_to_m(d.rename({"open_time_us": "ts_us"}))
    return out


def replay(ms: dict[str, dict], hi: int) -> tuple[list[dict], dict[str, dict]]:
    """Fills from START_US on, each with its net under every schedule, and each schedule's book."""
    fills = []
    for f in s1.run_all(ms):
        if f["fill_t"] < START_US:
            continue
        g = dict(f, open=f["how"] == "end")
        for s in SCHEDULES:
            g[f"net_{s}"] = g["gross"] - cost(g["how"], s)
        fills.append(g)
    books = {}
    for s, (maker, _) in SCHEDULES.items():
        if not fills:
            books[s] = {"equity": s1.CASH, "dd": 0.0}
            continue
        bk = s1.book([dict(f, net=f[f"net_{s}"]) for f in fills], ms, START_US, hi)
        closed = sum(s1.ORDER_USD * f[f"net_{s}"] for f in fills if not f["open"])
        opened = sum(s1.ORDER_USD * (float(ms[f["coin"]]["c"][-1]) / f["entry"] - 1 - maker)
                     for f in fills if f["open"])
        books[s] = {"equity": s1.CASH + closed + opened, "dd": bk["dd"]}
    return fills, books


def bps(fills: list[dict], key: str) -> float | None:
    c = [f[key] for f in fills if not f["open"]]
    return round(float(np.mean(c)) * 1e4, 1) if c else None


def compare(a: list[dict], b: list[dict]) -> dict:
    r = f1.compare(a, b)
    return {"both": r["both"], "cb_only": r["hl_only"], "twin_only": r["twin_only"]}


def read_journal(root: Path) -> list[dict]:
    j = Path(root) / "paper" / NAME / "journal.csv"
    if not j.exists():
        return []
    with j.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def run(root: Path | None = None, now: int | None = None, cb: dict | None = None, twin: dict | None = None,
        write: bool = True) -> dict:
    from ..ops import notify
    root = Path(root) if root is not None else notify.data_root()
    now = now or notify.clock_ms() * 1000
    hi = now - now % s1.HOUR_US
    cb = cb_minutes(hi) if cb is None else cb
    twin = twin_minutes(hi) if twin is None else twin
    fa, books = replay(cb, hi)
    fb = [dict(f, open=f["how"] == "end") for f in s1.run_all(twin) if f["fill_t"] >= START_US]
    row = {"day": f1._day(now), "last_hour_us": hi, "closed": sum(not f["open"] for f in fa),
           "open": sum(f["open"] for f in fa), "gross_bps": bps(fa, "gross")}
    for s in SCHEDULES:
        row.update({f"equity_usd_{s}": round(books[s]["equity"], 4), f"net_bps_{s}": bps(fa, f"net_{s}"),
                    f"dd_{s}": round(books[s]["dd"], 6)})
    row.update({"twin_closed": sum(not f["open"] for f in fb), "twin_open": sum(f["open"] for f in fb),
                "twin_gross_bps": bps(fb, "gross"), **compare(fa, fb),
                "minutes_cb": sum(len(m["t"]) for m in cb.values()),
                "minutes_twin": sum(len(m["t"]) for m in twin.values())})
    fills = [{"venue": "coinbase", **f} for f in fa] + [{"venue": "binance_twin", **f} for f in fb]
    if write:
        d = root / "paper" / NAME
        d.mkdir(parents=True, exist_ok=True)
        with (d / "fills.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FILL_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(fills)
        rows = [r for r in read_journal(root) if r.get("day") != row["day"]]
        rows.append(row)
        with (d / "journal.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
        (d / "latest.json").write_text(json.dumps({"prereg": PREREG, "judged": JUDGE_DAY, "schedules": SCHEDULES,
                                                   "default_schedule": DEFAULT_SCHEDULE, "row": row}, indent=1),
                                       encoding="utf-8")
    return {"row": row, "fills": fills}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    r = run(write="--dry-run" not in argv)["row"]
    books = ", ".join(f"{s} {r[f'equity_usd_{s}']:.2f}" for s in SCHEDULES)
    print(f"{NAME}: {r['closed']} closed, {r['open']} open, gross {r['gross_bps']} bps; books (USD of 90) {books}; "
          f"twin {r['twin_closed']} closed; both {r['both']}, only Coinbase {r['cb_only']}, only twin "
          f"{r['twin_only']}; minutes {r['minutes_cb']} / {r['minutes_twin']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
