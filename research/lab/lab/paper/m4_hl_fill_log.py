"""Why does m4_hl_small book 0 bps on so many paper fills? The quotes behind them, read back from its fill log.

results/m4_fill_c2_r2.md could not decide it: the book's mid comes from one call (metaAndAssetCtxs, before the panel
and the model are loaded), the l2Book it walks from a later one, and a negative slippage is floored at 0. So
lab.paper.m4_hl_small writes fills/<date>.json with both quotes and their times. This report counts, and from
MIN_ORDERS orders on reads the zeros by the rule fixed in results/m4_hl_fill_log_prereg.md. 0 trials; it reads the
paper book's files, writes nothing and proposes no cost model.

  python -m lab.paper.m4_hl_fill_log        print the report (under 60 logged orders only their count)
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

from . import m4_hl_small as hs

MIN_ORDERS = 60
SHARE = 0.75                    # of the zero bookings, for "stale mid" and for "real"
ZERO_BPS = 0.005                # booked below it is a 0 (m4_fill_c2_r2's rule)
TICK_SLACK = 1.001


def load(folder: Path) -> tuple[dict[str, list[dict]], list[str]]:
    """({date: its logged orders}, the files that cannot be read)."""
    days, bad = {}, []
    for f in sorted((folder / "fills").glob("*.json")):
        try:
            days[f.stem] = json.loads(f.read_text())["orders"]
        except (OSError, ValueError, KeyError, TypeError):
            bad.append(f.name)
    return days, bad


def notional(o: dict) -> float:
    return float(o["size"]) * o["mid"]


def is_zero(o: dict) -> bool:
    return o["slip_from"] == "book" and abs(o["slip_bps"]) < ZERO_BPS


def within_half_tick(o: dict) -> bool:
    """The order paid at most half a price step against the book's own mid, the least a book can cost a taker."""
    return abs(o["vwap"] - o["book_mid"]) <= o["tick"] / 2 * TICK_SLACK


def reading(zeros: list[dict]) -> tuple[str, dict]:
    """The registered reading of the zero bookings that have a book of their own."""
    z = [o for o in zeros if o["slip_own_bps"] is not None]
    if not z:
        return "no zero booking to read", {"n": 0}
    real = float(np.mean([within_half_tick(o) for o in z]))
    d = {"n": len(z), "half_tick": real, "above": 1 - real,
         "above_zero": float(np.mean([o["slip_own_bps"] > 0 for o in z]))}
    return "real" if real >= SHARE else "stale mid" if 1 - real >= SHARE else "mixed", d


def cost(orders: list[dict]) -> dict:
    """Median and notional weighted bps against the book's own mid, and as booked, on the same orders."""
    own = [o for o in orders if o["slip_own_bps"] is not None]
    if not own:
        return {"n": 0}
    w = [notional(o) for o in own]
    return {"n": len(own), **{f"{k}_{f}": v for k, c in (("own", "slip_own_bps"), ("booked", "slip_bps"))
                              for f, v in (("median", float(np.median([o[c] for o in own]))),
                                           ("weighted", float(np.average([o[c] for o in own], weights=w))))}}


def returns(rows: list[dict], days: dict[str, list[dict]], start: float) -> dict:
    """The book's return from the first logged day on, as booked and with each order's slippage against its book's own
    mid. A second run on a day replaced the log, so the day's last journal row takes it."""
    first, prev = min(days), start
    booked = own = 1.0
    kept = unlogged = n = 0
    for i, r in enumerate(rows):
        eq = float(r["equity_usd"])
        if r["date"] >= first:
            day = eq / prev - 1
            extra = 0.0
            last = i + 1 == len(rows) or rows[i + 1]["date"] != r["date"]
            if last and r["date"] in days:
                for o in days[r["date"]]:
                    if o["slip_own_bps"] is None:
                        kept += 1
                    else:
                        extra += notional(o) * (o["slip_own_bps"] - o["slip_bps"]) / 1e4
            elif last:
                unlogged += 1
            booked *= 1 + day
            own *= 1 + day - extra / prev
            n += 1
        prev = eq
    return {"rows": n, "booked": booked - 1, "own": own - 1, "orders_kept": kept, "days_unlogged": unlogged}


def report(folder: Path, start: float = hs.START_USD) -> str:
    days, bad = load(folder)
    orders = [o for d in days.values() for o in d]
    head = f"{hs.NAME} fill log: {len(orders)} orders logged on {len(days)} days"
    if bad:
        head += f", {len(bad)} files unreadable ({' '.join(bad)})"
    if len(orders) < MIN_ORDERS:
        return f"{head}; the reading needs {MIN_ORDERS}"
    walked = [o for o in orders if o["slip_from"] == "book"]
    zeros = [o for o in orders if is_zero(o)]
    L = [f"{head} ({min(days)} to {max(days)}), {len(walked)} walked a book"]
    if walked:
        gap = [(o["book_got_ms"] - o["mid_got_ms"]) / 1000 for o in walked]
        L += [f"booked at 0: {len(zeros)} of {len(walked)} ({len(zeros) / len(walked):.0%})",
              f"seconds between mid and book: median {np.median(gap):.1f}, 90th percentile {np.percentile(gap, 90):.1f}"]
    for name, part in (("all orders", orders), ("the zeros", zeros)):
        c = cost(part)
        if c["n"]:
            L.append(f"cost against the book's own mid, {name} ({c['n']}): median {c['own_median']:.2f} bps, weighted "
                     f"{c['own_weighted']:.2f}; booked {c['booked_median']:.2f} and {c['booked_weighted']:.2f}")
    with (folder / "journal.csv").open(newline="") as fh:
        r = returns(list(csv.DictReader(fh)), days, start)
    L.append(f"return over {r['rows']} journal rows: {r['booked']:+.2%} as booked, {r['own']:+.2%} with that cost "
             f"({r['orders_kept']} orders without it and {r['days_unlogged']} days without a log as booked)")
    verdict, d = reading(zeros)
    L.append(f"reading: {verdict}" + (f" ({d['n']} zeros: {d['above']:.0%} cost more than half a tick, "
             f"{d['half_tick']:.0%} at most half a tick, {d['above_zero']:.0%} above zero)" if d["n"] else ""))
    return "\n".join(L)


def main() -> int:
    print(report(hs.DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
