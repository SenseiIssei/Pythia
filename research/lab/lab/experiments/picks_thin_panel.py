"""Why picks_ls_v2 ranked 89, 95 and 102 coins on three rebalances (results/picks_thin_panel_prereg.md). Reads stored files
only, writes results/picks_thin_panel.json; 0 trials, no return is computed.

  python -m lab.experiments.picks_thin_panel [--out DIR]

A day file under hist/binance_spot/klines_1h is written once, by the backfill of the night it was found in the archive, so
its file time says which morning's book could read it. `as_found` lays out the files older than a moment in a scratch folder
(links, nothing copied) and builds the panel on them with picks.build_raw, the function the book uses. Day files live only
until their month is glued: before 2026-12-01 the names of the recorded ranks and the growth of hist/ have to do.
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl

from ..data import ROOT
from . import picks

NAME, FIRST = "picks_thin_panel", date(2026, 10, 7)
BOOKS = ("picks_ls", "picks_ls_v2")
WORKERS = 6
BEFORE = 7                              # days in the median the last day is set against
TAIL_FROM = "2026-05"                   # hours read for the daily counts: age 60, windows of 56 days, 70 rows, with room
RUN_AT = timedelta(days=1, hours=5, minutes=30)     # the book's run after a day's start


def utc(t: float) -> datetime:
    return datetime.fromtimestamp(t, timezone.utc)


def day_us(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1e6)


def file_times(root: Path) -> dict[str, dict[str, float]]:
    """{symbol: {file stem: file time}} of the hourly bars."""
    d = root / "hist" / "binance_spot" / "klines_1h"
    return {p.name[7:]: {f.stem: f.stat().st_mtime for f in p.glob("*.parquet")} for p in sorted(d.glob("symbol=*"))}


def recorded(root: Path, book: str) -> dict[date, tuple[float, set[str]]]:
    """{day ranked: (moment of the record, coins)} from the book's shadow file."""
    f = root / "paper" / book / "shadow_m2_lowvol.jsonl"
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []
    return {utc(r["day_us"] / 1e6).date(): (r["recorded_ms"] / 1e3, set(r["ranks"])) for r in rows}


def as_found(root: Path, times: dict, moment: float | None, since: str = "") -> pl.DataFrame:
    """(day, symbol) of picks.build_raw on the files that existed at `moment` (None: all), from month `since` on."""
    old = picks.ROOT
    with tempfile.TemporaryDirectory() as tmp:
        hist = Path(tmp) / "hist"
        hist.mkdir()
        (hist / "universe.json").symlink_to(root / "hist" / "universe.json")
        for s, files in times.items():
            d = hist / "binance_spot" / "klines_1h" / f"symbol={s}"
            d.mkdir(parents=True)
            for stem, t in files.items():
                if stem >= since and (moment is None or t <= moment):
                    (d / f"{stem}.parquet").symlink_to(root / "hist" / "binance_spot" / "klines_1h" / d.name / f"{stem}.parquet")
        picks.ROOT = Path(tmp)
        try:
            return picks.build_raw().select("day", "symbol")
        finally:
            picks.ROOT = old


def share(counts: dict[int, int], day: int) -> tuple[int, float | None, float | None]:
    """Coins on `day`, the median of the BEFORE days before it, their ratio."""
    before = [counts[day - k * picks.DAY_US] for k in range(1, BEFORE + 1) if day - k * picks.DAY_US in counts]
    med = float(np.median(before)) if before else None
    n = counts.get(day, 0)
    return n, med, n / med if med else None


def per_day(p: pl.DataFrame) -> dict[int, int]:
    return dict(p.group_by("day").len().iter_rows())


def late(times: dict, d: date) -> tuple[set[str], set[str]]:
    """Coins whose file of day d was there for the next morning's book, and those whose file came the night after."""
    due = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + RUN_AT
    t = {s: utc(f[d.isoformat()]) for s, f in times.items() if d.isoformat() in f}
    return {s for s, x in t.items() if x <= due}, {s for s, x in t.items() if due < x <= due + timedelta(days=1)}


def nested(sets: dict[str, tuple[set[str], set[str]]]) -> dict:
    """Are the late coins of a night with fewer of them all late on every night with more? Random failures would not be.
    Compared on the coins both nights had, "fewer" counted on those."""
    names, bad, pairs = sorted(sets), 0, []
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            both = set.union(*sets[x]) & set.union(*sets[y])
            a, b = sorted((x, y), key=lambda k: len(sets[k][1] & both))
            la, lb = sets[a][1] & both, sets[b][1] & both
            out = len(la - lb)
            bad += out
            pairs.append({"fewer": a, "more": b, "late_fewer": len(la), "late_more": len(lb), "coins": len(both),
                          "outside": out, "expected_if_random": round(len(la) * (1 - len(lb) / len(both)), 1)})
    return {"outside": bad, "pairs": pairs}


def growth(root: Path) -> list[dict]:
    """What hist/ grew by from one night's backfill to the next (the disk job's record): a night that finds fewer files
    grows less, the next one more."""
    out, prev = [], None
    f = root / "_ops" / "disk" / "history.jsonl"
    by_day = {}
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        r = json.loads(line)
        size = r["sizes"].get("history")
        at = datetime.fromisoformat(r["at"].replace("Z", "+00:00"))
        if size and at.hour >= 4:
            by_day[at.date()] = size    # the day's last record after the 03:30 run
    for d, size in sorted(by_day.items()):
        if prev and d - prev[0] == timedelta(days=1):
            out.append({"night": d.isoformat(), "mb": round((size - prev[1]) / 1e6, 2)})
        prev = (d, size)
    return out


def listed(root: Path, books=("funding_carry", "m4_perps", "m4_hl_small")) -> dict:
    """The journals' listed_universe a morning and its median of the BEFORE rows before: xs_daily calls a coin eligible on
    day d only with its entry price, the first hour of d+1, so a book deciding two days back lacks the late coins too."""
    out = {}
    for b in books:
        f = root / "paper" / b / "journal.csv"
        if f.exists():
            r = [(x["date"], int(x["listed_universe"])) for x in csv.DictReader(f.open(encoding="utf-8")) if x["listed_universe"]]
            out[b] = {d: [n, float(np.median([m for _, m in r[max(0, i - BEFORE):i]]))] for i, (d, n) in enumerate(r) if i}
    return out


def breakout(root: Path, times: dict, nights: list[date]) -> dict:
    """breakout_top10's orders of a morning (0: sell, a weight: buy, no entry: keep) on the panel paper-families keeps,
    complete and with the late coins' last day out, where the two differ. Orders only, no return."""
    from ..paper.families import breakout_targets
    from . import fam_common as fc
    p, old, out = pl.read_parquet(root / "lab-cache" / "cache" / "daily_panel.parquet"), fc.OUT, {}
    fc.OUT = root / "lab-cache"         # its perp_daily.parquet, only read
    try:
        for d in nights:
            full = p.filter(pl.col("day") <= day_us(d))
            thin = full.filter((pl.col("day") < day_us(d)) | ~pl.col("symbol").is_in(list(late(times, d)[1])))
            rows = []
            for q in (full, thin):
                P = fc.panel_from(q)
                w = breakout_targets(P)[-1]
                rows.append({P.names[j]: round(float(w[j]), 4) for j in np.flatnonzero(np.isfinite(w) & P.top_liquid(10).any(0))})
            out[d.isoformat()] = {"complete": rows[0], "found": rows[1], "same": rows[0] == rows[1]}
    finally:
        fc.OUT = old
    return out


def study(root: Path) -> dict:
    times = file_times(root)
    ranks = {b: recorded(root, b) for b in BOOKS}
    v2 = ranks["picks_ls_v2"]
    now = as_found(root, times, None)
    names = {d: set(g["symbol"]) for (d,), g in now.filter(pl.col("day") >= day_us(FIRST - timedelta(days=9))).group_by("day")}
    counts = {d: len(s) for d, s in names.items()}
    days = [FIRST - timedelta(days=1) + timedelta(days=k) for k in range((utc(max(counts) / 1e6).date() - FIRST).days + 2)]
    first_file = min(date.fromisoformat(s) for f in times.values() for s in f if len(s) == 10)

    # Each morning's panel from the files of that moment, one process a panel (as_found swaps a module's folder).
    moment = {d: v2[d][0] if d in v2 else (datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + RUN_AT).timestamp()
              for d in days if d >= first_file}
    with ProcessPoolExecutor(WORKERS, mp_context=get_context("spawn")) as ex:    # forked polars threads hang
        jobs = {d: ex.submit(as_found, root, times, t, TAIL_FROM) for d, t in moment.items()}
        found = {d: j.result() for d, j in jobs.items()}

    table = []
    for d in days:
        n, med, r = share(counts, day_us(d))
        row = {"day": d.isoformat(), "today": n, "median_before": med, "ratio": r,
               "rebalance": d in v2 or (d + timedelta(days=1)) in (date(2026, 10, 7), date(2026, 10, 14))}
        if d >= first_file:
            row["found"], row["found_median"], row["found_ratio"] = share(per_day(found[d]), day_us(d))
            row["files_in_time"], row["files_a_night_late"] = map(len, late(times, d))
        if d in v2:
            row["recorded"] = len(v2[d][1])
            row["recorded_ratio"] = len(v2[d][1]) / (row.get("found_median") or med)
        table.append(row)
        print(row, flush=True)

    rebuilt = []
    for d, (t, coins) in sorted(v2.items()):
        missing = names[day_us(d)] - coins
        x = {"day": d.isoformat(), "recorded": len(coins), "today": len(names[day_us(d)]), "missing": sorted(missing),
             "recorded_not_today": sorted(coins - names[day_us(d)]),
             "same_as_picks_ls": ranks["picks_ls"].get(d, (0, None))[1] == coins}
        if d >= first_file:
            p = found[d]
            got = set(p.filter(pl.col("day") == day_us(d))["symbol"])
            x["rebuilt"] = len(got)
            x["rebuilt_is_recorded"] = got == coins
            x["missing_with_late_file"] = sum(times[s].get(d.isoformat(), 0) > t for s in missing)
            x["ranked_with_late_file"] = sum(times[s.split("~")[0]].get(d.isoformat(), 9e18) > t for s in coins)
            # B, C, D: rows in the late files, and what the same coins had from the nights before
            x["rows_in_missing_files"] = sorted({pl.scan_parquet(root / "hist/binance_spot/klines_1h" / f"symbol={s}" / f"{d}.parquet")
                                                 .select(pl.len()).collect().item() for s in missing})
            x["missing_with_older_files"] = sum(any(v <= t for v in times[s].values()) for s in missing)
        rebuilt.append(x)

        # The guard as the book has it, on the panel of that morning (before December: today's, the unranked coins out).
        from ..paper.picks_ls import thin_day
        if d < first_file:
            p = now.filter((pl.col("day") <= day_us(d)) & ((pl.col("day") < day_us(d)) | pl.col("symbol").is_in(list(coins))))
        x["guard"] = thin_day(p["day"].to_numpy())
        print(x["day"], x["guard"], flush=True)

    nights = {d.isoformat(): late(times, d) for d in days if d >= first_file}
    nights = {d: v for d, v in nights.items() if v[1] and len(v[1]) > 20}
    chain = nested(nights)
    # 11-24: day files gone. Its ranked and its missing coins take the place of the coins in time and the late ones.
    d0 = date(2026, 11, 24)
    nov = {}
    if d0 in v2:
        nov = nested(nights | {d0.isoformat(): (v2[d0][1], names[day_us(d0)] - v2[d0][1])})
        nov = {"outside": sum(p["outside"] for p in nov["pairs"] if d0.isoformat() in (p["fewer"], p["more"])),
               "pairs": [p for p in nov["pairs"] if d0.isoformat() in (p["fewer"], p["more"])]}
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "first_day_file": first_file.isoformat(),
            "table": table, "rebalances": rebuilt, "nested": chain, "nested_2026_11_24": nov, "hist_growth": growth(root),
            "listed_universe": listed(root), "breakout_top10": breakout(root, times, [date.fromisoformat(d) for d in sorted(nights)])}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path(__file__).resolve().parents[2] / "results"
    r = study(ROOT)
    (out / f"{NAME}.json").write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
