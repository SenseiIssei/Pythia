"""Perp rows of the xs_daily panel per day, as a feeds row: a day the panel lost its perps turns red (results/panel_holes.md).

    python -m lab.collect.panel_perps            one check: <write root>/panel_perps/health.json

results/panel_holes_prereg.md. The panel's perp columns come only from Binance's daily perp bars
(hist/binance_um/klines_1d, the backfill job); a day without bars has no perp row, and the paper books then carry the
day before. Binance's daily archive of day d is there by the backfill of d+2 (03:30 UTC), so the judged days are the
WINDOW_D days up to today - LAG_D. A judged day is red when its perp rows are under MIN_SHARE of the previous day's;
when the previous day has none, the newest earlier day with perp rows is the reference (two holes in a row are both
red). A judged day not in the panel at all is red too (the panel was not rebuilt). Each red day is one `errors` entry
naming the day and the counts, which the feeds row `panel-perps` shows. Reads the cache's day and perp columns only;
writes nothing else. Data only: no book, bot or engine reads it.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from ..data import ROOT, WRITE_ROOT

DAY_US = 86_400_000_000
LAG_D = 2              # Binance's daily perp archive of day d is there by the backfill of d+2
WINDOW_D = 7
MIN_SHARE = 0.9


def root() -> Path:
    return Path(os.environ.get("PYTHIA_PANEL_PERPS") or WRITE_ROOT / "panel_perps")


def panel_path() -> Path:
    return Path(os.environ.get("PYTHIA_CACHE") or ROOT / "lab-cache") / "xs_daily_panel.parquet"


def day_str(ts_us: int) -> str:
    return datetime.fromtimestamp(ts_us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def counts(path: Path) -> dict[int, int]:
    """{day (us): rows with a perp} for every day of the panel, 0 where it has rows but no perp."""
    g = (pl.scan_parquet(path).select("day", "perp").group_by("day")
         .agg(n=pl.col("perp").is_not_null().sum()).collect())
    return {int(d): int(n) for d, n in zip(g["day"].to_list(), g["n"].to_list())}


def judge(cnt: dict[int, int], now_us: int) -> tuple[list[dict], dict[str, str]]:
    """The judged days (day, perp rows, reference day and rows, red) and one error per red day."""
    last = (now_us // DAY_US - LAG_D) * DAY_US
    days, errors = [], {}
    for k in range(WINDOW_D - 1, -1, -1):
        d = last - k * DAY_US
        # The previous day when it has perps, else the newest earlier day that has.
        ref = max((x for x, n in cnt.items() if x < d and n > 0), default=None)
        n, rn = cnt.get(d), (cnt.get(ref) if ref is not None else None)
        row = {"day": day_str(d), "perps": n, "ref_day": None if ref is None else day_str(ref), "ref_perps": rn}
        if n is None:
            end = max(cnt) if cnt else None
            row["red"] = True
            errors[f"perp rows {day_str(d)}"] = (f"{day_str(d)} not in the panel (it ends "
                                                 f"{'nowhere' if end is None else day_str(end)})")
        elif rn is not None and n < MIN_SHARE * rn:
            row["red"] = True
            errors[f"perp rows {day_str(d)}"] = (f"{day_str(d)} {n} perp rows against {rn} on {day_str(ref)} "
                                                 f"(under {MIN_SHARE * 100:.0f} %)")
        else:
            row["red"] = False
        days.append(row)
    return days, errors


def run(now_us: int | None = None, path: Path | None = None) -> dict:
    """One check; writes health.json and returns it."""
    now_us = now_us or int(time.time() * 1e6)
    path = path or panel_path()
    errors: dict[str, str] = {}
    try:
        cnt = counts(path)
    except (OSError, pl.exceptions.PolarsError) as e:
        cnt, errors["panel"] = {}, f"{path.name} unreadable: {e}"[:200]
    days, red = judge(cnt, now_us) if cnt else ([], {})
    errors.update(red)
    full = [d for d, n in cnt.items() if n > 0]
    newest = max(full) if full else None
    judged = [d for d in days if d["perps"] is not None]
    tables = {"xs_daily": {"rows": judged[-1]["perps"] if judged else 0, "last_ts_us": newest,
                           "gaps": sum(d["red"] for d in days), "missing": [], "schema_ok": True}}
    doc = {"at": datetime.fromtimestamp(now_us / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "panel_perps", "tables": tables, "errors": errors, "days": days}
    p = root() / "health.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)
    return doc


def main(argv: list[str]) -> int:
    doc = run()
    for d in doc["days"]:
        print(f"{d['day']}  {d['perps']}  against {d['ref_perps']} on {d['ref_day']}{'  RED' if d['red'] else ''}")
    for k, v in doc["errors"].items():
        print(f"{k}: {v}")
    return 1 if "panel" in doc["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
