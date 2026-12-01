"""H2: HLP's forward record, hourly, public endpoint only (results/hlp_h2_prereg.md).

    python -m lab.collect.hlp            one run (the job free-hlp: every hour at :35)
    python -m lab.collect.hlp --dry-run  fetch and print counts, write nothing

One `vaultDetails` call for HLP. Stored point in time (lab.collect.pit) in free/hlp/:
  snap.parquet    key ts_us (the run's hour): t_ms of the newest point, value, pnl_all (allTime window's newest P&L),
                  apr, max_distributable, closed, allow_deposits
  points.parquet  key ts_us (the point's own time): the day window's points, value and the step return from the point
                  before in the same answer, (pnl - pnl before) / value before (none when that value is at or below 0)
Health in free/hlp/health.json (the feeds row hlp). Read by the paper book lab.paper.hlp.
"""

from __future__ import annotations

import argparse
import sys

import polars as pl

from . import pit

SOURCE = "hlp"
API = "https://api.hyperliquid.xyz/info"
HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"
SNAP_SCHEMA = {"ts_us": pl.Int64, "t_ms": pl.Int64, "value": pl.Float64, "pnl_all": pl.Float64, "apr": pl.Float64,
               "max_distributable": pl.Float64, "closed": pl.Boolean, "allow_deposits": pl.Boolean}
POINT_SCHEMA = {"ts_us": pl.Int64, "value": pl.Float64, "ret": pl.Float64}


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def window(doc: dict, name: str) -> list[tuple[int, float, float]]:
    """(t_ms, value, pnl) of one portfolio window, by time."""
    port = dict((doc or {}).get("portfolio") or [])
    w = port.get(name) or {}
    val = {int(t): _f(x) for t, x in w.get("accountValueHistory") or []}
    pnl = {int(t): _f(x) for t, x in w.get("pnlHistory") or []}
    return [(t, val[t], pnl[t]) for t in sorted(set(val) & set(pnl)) if val[t] is not None and pnl[t] is not None]


def snap_row(doc: dict, hour_us: int) -> dict:
    allt = window(doc, "allTime")
    if not allt:
        raise ValueError("vaultDetails: no allTime window")
    t, v, p = allt[-1]
    return {"ts_us": hour_us, "t_ms": t, "value": v, "pnl_all": p, "apr": _f(doc.get("apr")),
            "max_distributable": _f(doc.get("maxDistributable")), "closed": bool(doc.get("isClosed")),
            "allow_deposits": bool(doc.get("allowDeposits", True))}


def point_rows(doc: dict) -> list[dict]:
    day = window(doc, "day")
    return [{"ts_us": c[0] * 1000, "value": c[1], "ret": (c[2] - a[2]) / a[1] if a[1] > 0 else None}
            for a, c in zip(day, day[1:])]


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(0.0)
    now = now or pit.now_us()
    hour = now - now % pit.HOUR_US
    errors: dict[str, str] = {}

    def do() -> None:
        doc = fetch(API, {"type": "vaultDetails", "vaultAddress": HLP})
        snap = pl.DataFrame([snap_row(doc, hour)], schema=SNAP_SCHEMA)
        pit.append(SOURCE, "snap", pit.stamp(snap, now), ["ts_us"], dry)
        pts = point_rows(doc)
        if pts:
            pit.append(SOURCE, "points", pit.stamp(pl.DataFrame(pts, schema=POINT_SCHEMA), now), ["ts_us"], dry)

    pit.step(errors, "vault", do)
    tables = {"snap": pit.table_health(SOURCE, "snap", ["value", "pnl_all"], pit.HOUR_US, now)}
    return pit.write_health(SOURCE, tables, errors, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hlp -> {pit.FREE / SOURCE}", flush=True)
    return pit.exit_code(run(a.dry_run)["errors"], 1)


if __name__ == "__main__":
    sys.exit(main())
