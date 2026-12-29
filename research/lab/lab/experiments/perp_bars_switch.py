"""What the switch of the two perps panels to the filled daily bars changed, cell by cell
(results/perp_bars_switch_prereg.md).

    python -m lab.experiments.perp_bars_switch <old folder> <new folder> [<csv>]

Each folder holds the two panels of one build: xs_daily_panel.parquet (xs_daily.build_panel), sweep.parquet and
sweep_exact.parquet (picks_ls.perp_panel, and with exact=True). Every cell that moved is counted per column and day and
held against the registered windows; one outside them stops the switch (exit 1), and so do 2026-10-28 or 10-31 with perp
rows for under MIN_ROWS of the perps of the day before. A difference within TOL (the funding columns: FUND_TOL absolute) is
the residue of a rolling float sum: counted, not a change. Care, 0 trials: no return, score or book here.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import polars as pl

from ..collect.pit import DAY_US, day_of, us_of
from .xs_daily import add_net_labels

TOL, FUND_TOL, MIN_ROWS = 1e-9, 1e-12, 0.95
GRT = "GRTUSDT"                         # its one single day, 2026-10-05, was filled as well
HOLES = (date(2026, 10, 28), date(2026, 10, 31))
O, N = 10, 11


def d(month: int, day: int) -> int:
    return us_of(date(2026, month, day))


BOTH, G5 = [(d(O, 28), d(O, 28)), (d(O, 31), d(O, 31))], [(d(O, 5), d(O, 5))]
# {column: (the days on which any perp's cell may change, GRT's days besides)}, as registered.
XS = {**{c: (BOTH, G5) for c in ("perp", "perp_qv", "basis", "perp_share", "fund1", "fund_hold", "oi_chg1", "oi_chg7",
                                 "ls_top")},
      "fund7": ([(d(O, 28), d(N, 6))], [(d(O, 5), d(O, 11))]),
      "perp_adv28": ([(d(O, 28), d(N, 27))], [(d(O, 5), d(N, 1))]),
      **{f"{c}{h}": ([(d(O, a), d(O, 31))], [(g, d(O, 5))]) for c in ("fundh", "net")
         for h, a, g in ((3, 26, d(O, 3)), (5, 24, d(O, 1)), (7, 22, d(9, 29)))}}
SWEEP = {**{c: (BOTH, G5) for c in ("close", "qv", "funding", "base")},
         "fund_past": ([(d(O, 28), d(N, 2))], [(d(O, 5), d(O, 7))]),
         "adv28": ([(d(O, 28), d(N, 27))], [(d(O, 5), d(N, 1))]),
         "fund_fwd": ([(d(O, 21), d(O, 30)), (d(O, 31), d(O, 31))], [(d(9, 28), d(O, 5))]),
         "fwd": ([(d(O, 21), d(O, 21)), (d(O, 24), d(O, 24)), *BOTH], [(d(9, 28), d(9, 28)), *G5])}
FUNDING = ("fund1", "fund7", "fund_hold", "fundh3", "fundh5", "fundh7", "funding", "fund_past", "fund_fwd")


def changes(old: pl.DataFrame, new: pl.DataFrame, keys: list[str], windows: dict, coin: str, grt: str) -> dict:
    """Every cell of new against old: `cells` (column, day, n changed, n outside the windows) and `residue` per column;
    `added`, `gone`: the days of the rows only one of the two has. A new row's cells count as changed where not null."""
    cols = [c for c in old.columns if c not in keys]
    if set(old.columns) != set(new.columns):
        raise ValueError(f"other columns: {sorted(set(old.columns) ^ set(new.columns))}")
    for f in (old, new):
        if f.select(keys).is_duplicated().any():
            raise ValueError(f"a {'/'.join(keys)} twice")
    j = old.with_columns(_a=pl.lit(True)).join(new.with_columns(_b=pl.lit(True)), on=keys, how="full", coalesce=True,
                                               suffix="_new")
    count = lambda only: dict(j.filter(only).group_by("day").len().sort("day").iter_rows())     # noqa: E731
    out = {"rows": (old.height, new.height), "added": count(pl.col("_a").is_null()),
           "gone": count(pl.col("_b").is_null()), "cells": [], "residue": {}}
    is_grt = pl.col(coin) == grt
    for c in cols:
        a, b = pl.col(c), pl.col(f"{c}_new")
        if old[c].dtype.is_float():
            a, b = a.fill_nan(None), b.fill_nan(None)
            tol = pl.lit(FUND_TOL) if c in FUNDING else TOL * pl.max_horizontal(a.abs(), b.abs())
            near = ((a - b).abs() <= tol).fill_null(False)
        else:
            near = pl.lit(False)
        differ = a.ne_missing(b)
        every, one = windows.get(c, ([], []))
        inside = pl.any_horizontal([pl.lit(False)] + [pl.col("day").is_between(*w) for w in every]
                                   + [is_grt.fill_null(False) & pl.col("day").is_between(*w) for w in one])
        got = j.select("day", *([coin] if coin != "day" else []), _d=differ & ~near, _r=differ & near, _in=inside)
        if n := int(got["_r"].sum()):
            out["residue"][c] = n
        g = (got.filter("_d").group_by("day").agg(n=pl.len(), outside=(~pl.col("_in")).sum()).sort("day"))
        out["cells"] += [{"column": c, "day": t, "n": n, "outside": o} for t, n, o in g.iter_rows()]
    return out


def perp_share(panel: pl.DataFrame) -> dict[date, float]:
    """Per hole the share of the perps of the day before that have a perp row on it."""
    p = panel.filter(pl.col("perp").is_not_null()).select("day", "perp").unique()
    on = lambda t: set(p.filter(pl.col("day") == t)["perp"].to_list())                          # noqa: E731
    return {h: len(on(us_of(h)) & on(us_of(h) - DAY_US)) / max(1, len(on(us_of(h) - DAY_US))) for h in HOLES}


def spans(days: list[int]) -> str:
    """Days as ranges, 10-28 to 11-06."""
    out = []
    for t in sorted(days):
        if out and t - out[-1][1] == DAY_US:
            out[-1][1] = t
        else:
            out.append([t, t])
    f = lambda t: day_of(t).strftime("%m-%d")                                                    # noqa: E731
    return ", ".join(f(a) if a == b else f"{f(a)} to {f(b)}" for a, b in out)


def compare(old: Path, new: Path) -> dict[str, dict]:
    """The registered comparison of two builds: the xs_daily panel with its net labels, and both readings of the sweep."""
    a, b = (add_net_labels(pl.read_parquet(p / "xs_daily_panel.parquet")) for p in (old, new))
    if a[1] != b[1]:
        raise ValueError("the last day with complete funding moved")
    res = {"xs_daily": changes(a[0], b[0], ["day", "symbol"], XS, "symbol", GRT)}
    res["xs_daily"]["share"] = perp_share(b[0])
    for f in ("sweep", "sweep_exact"):
        res[f] = changes(*(pl.read_parquet(p / f"{f}.parquet") for p in (old, new)), ["day", "perp"], SWEEP, "perp", GRT)
    return res


def bad(res: dict[str, dict]) -> list[str]:
    """What stops the switch: a cell outside the windows, a row where none may come or go, too few perp rows on a hole."""
    out = []
    for k, r in res.items():
        out += [f"{k} {c['column']} {day_of(c['day'])}: {c['outside']} cells outside the windows" for c in r["cells"]
                if c["outside"]]
        may = {t for w in (*SWEEP["close"][0], *SWEEP["close"][1]) for t in w} if k != "xs_daily" else set()
        out += [f"{k} {day_of(t)}: {n} rows more" for t, n in r["added"].items() if t not in may]
        out += [f"{k} {day_of(t)}: {n} rows gone" for t, n in r["gone"].items()]
        out += [f"{k} {h}: perp rows for {s:.1%} of the day before" for h, s in r.get("share", {}).items() if s < MIN_ROWS]
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    res = compare(Path(argv[0]), Path(argv[1]))
    for k, r in res.items():
        print(f"\n{k}: {r['rows'][0]:,} rows, then {r['rows'][1]:,}; added "
              f"{ {str(day_of(t)): n for t, n in r['added'].items()} }, residue only {r['residue']}")
        for c in dict.fromkeys(x["column"] for x in r["cells"]):
            x = [y for y in r["cells"] if y["column"] == c]
            print(f"  {c}: {sum(y['n'] for y in x):,} cells, {spans([y['day'] for y in x])}")
    for h, s in res["xs_daily"]["share"].items():
        print(f"{h}: perp rows for {s:.1%} of the perps of the day before")
    if len(argv) > 2:
        pl.DataFrame([{"panel": k, "column": c["column"], "day": str(day_of(c["day"])), "cells": c["n"],
                       "outside": c["outside"]} for k, r in res.items() for c in r["cells"]]).write_csv(argv[2])
    no = bad(res)
    print("\n" + ("STOP:\n" + "\n".join(no) if no else "every changed cell lies in the registered windows"))
    return 1 if no else 0


if __name__ == "__main__":
    sys.exit(main())
