"""Second program for gate7_refit_ceiling: the 45 pair correlations of m4_perps again, without importing the study,
review_perps, gate7_gap or m4h. From the study it takes only the copies' scores (<reports>/gate7_refit_ceiling/copy1 to
copy10) and the frozen panel, journal and signals beside them.

    PYTHIA_REPORTS=<the study's scratch> python -m lab.paper.gate7_refit_ceiling_check

Plain dicts by coin. Its own shortcuts: every trade costs 6 bps (the study: 5 bps and a slippage by coin), and a row is
priced from run to run on the hourly bars at once (the study: the panel's day plus the shift to the run's hour). Prints,
writes nothing, no trial.
"""

from __future__ import annotations

import csv
import json
import os
import statistics
import sys
from datetime import date
from pathlib import Path

import polars as pl

DAY, HOUR = 86_400_000_000, 3_600_000_000
RESULTS = Path(__file__).resolve().parents[2] / "results"
DATA = Path(os.environ.get("PYTHIA_DATA", "/data"))
COST, K, LIQUID, TOL = 0.0006, 10, 100, 0.01


def num(day: str) -> int:
    return date.fromisoformat(day).toordinal() - date(1970, 1, 1).toordinal()


def kraken() -> dict[str, int]:
    """{Binance perp: the first whole day it trades on Kraken Futures}."""
    raw = json.loads((DATA / "free" / "perps_all" / "kraken_futures" / "listings.json").read_text(encoding="utf-8"))
    out = {}
    for name, v in raw.items():
        if name.startswith("PF_") and v.get("opening_us"):
            base = v.get("base") or name[3:-3]
            out[("1000" if base in ("PEPE", "SHIB", "BONK", "FLOKI") else "") + base + "USDT"] = v["opening_us"] // DAY + 1
    return out


def step(held: dict[str, float], ranked: list[str]) -> dict[str, float]:
    """The rank buffer: a held coin stays while it is in its side's better half (cut back to 1/K), free places go to the
    best (long) and the worst (short) at 0.5/K."""
    if len(ranked) < 2 * K:
        return {}
    half = max(K, len(ranked) // 2)
    top, low = set(ranked[:half]), set(ranked[-half:])
    long = {c: min(w, 1 / K) for c, w in held.items() if w > 0 and c in top}
    short = {c: max(w, -1 / K) for c, w in held.items() if w < 0 and c in low}
    for c in ranked:
        if len(long) >= K:
            break
        if c not in long and c not in short:
            long[c] = 0.5 / K
    for c in reversed(ranked):
        if len(short) >= K:
            break
        if c not in long and c not in short:
            short[c] = -0.5 / K
    return {**long, **short}


class Prices:
    def __init__(self, root: Path):
        self.root, self.seen = root / "hist" / "binance_spot", {}

    def closes(self, kind: str, coin: str) -> dict[int, float]:
        if (kind, coin) not in self.seen:
            files = [f for f in sorted((self.root / kind / f"symbol={coin}").glob("*.parquet")) if f.stem >= "2026-10"]
            f = pl.concat([pl.read_parquet(x, columns=["open_time_us", "close"]) for x in files]) if files else None
            self.seen[kind, coin] = {} if f is None else dict(f.iter_rows())
        return self.seen[kind, coin]

    def at(self, coin: str, t: int) -> float | None:
        """The minute's close where there are minute bars, else the close of the hour that ends nearest to t."""
        p = self.closes("klines_1m", coin).get(t // 60_000_000 * 60_000_000)
        return p or self.closes("klines_1h", coin).get((t + HOUR // 2) // HOUR * HOUR - HOUR)


def book(scores: dict, panel: dict, first: int, last: int, runs: dict[int, int], px: Prices, listed: dict[str, int]) -> dict:
    """{fill day: the return from its run to the next run} of one copy, decision days first to last."""
    held, out, known = {}, {}, None
    for d in range(first, last + 1):
        row = panel[d]
        ok = [c for c in scores.get(d, {}) if c in row and row[c]["liq"] is not None]
        if ok:                                              # else the last day with perps decides once more
            ok = sorted(ok, key=lambda c: -row[c]["liq"])[:LIQUID]
            known = sorted((c for c in ok if listed.get(row[c]["perp"], 10**9) <= d + 1), key=lambda c: -scores[d][c])
        want = step(held, known)
        cost = COST * sum(abs(want.get(c, 0.0) - held.get(c, 0.0)) for c in want.keys() | held.keys())
        t0, t1 = runs.get(d + 1), runs.get(d + 2)
        timed = day = 0.0
        moved = {}
        for c, w in want.items():
            r = row.get(c, {}).get("r") or 0.0
            fund = row.get(c, {}).get("fund") or 0.0
            a, b = (px.at(c.split("~")[0], t) if t else None for t in (t0, t1))
            timed += w * ((b / a - 1 if a and b else r) - fund)
            day += w * (r - fund)
            moved[c] = w * (1 + r)
        out[d + 1] = timed - cost
        held = {c: w / (1 + day - cost) for c, w in moved.items()}
    return out


def pearson(a: list[float], b: list[float]) -> float:
    return statistics.correlation(a, b)


def percentile(x: list[float], q: float) -> float:
    x = sorted(x)
    k = (len(x) - 1) * q
    i = int(k)
    return x[i] + (k - i) * (x[min(i + 1, len(x) - 1)] - x[i])


def main() -> int:
    base = Path(os.environ.get("PYTHIA_REPORTS", DATA / "reports")) / "gate7_refit_ceiling"
    root = base / "root"
    study = json.loads((RESULTS / "gate7_refit_ceiling.json").read_text(encoding="utf-8"))
    theirs = study["books"]["m4_perps"]
    with (root / "paper" / "m4_perps" / "journal.csv").open(newline="", encoding="utf-8") as fh:
        dates = sorted({r["date"] for r in csv.DictReader(fh) if r["equity"]})
    first, last = num(dates[0]) - 1, num(study["last_decision"])
    panel: dict[int, dict] = {d: {} for d in range(first, last + 1)}
    P = pl.scan_parquet(root / "lab-cache" / "xs_daily_panel.parquet").filter(
        pl.col("day").is_between(first * DAY, last * DAY)).select("day", "symbol", "perp", "perp_adv28", "R1", "fund_hold")
    for d, s, p, liq, r, f in P.collect().iter_rows():
        panel[d // DAY][s] = {"perp": p, "liq": liq, "r": r, "fund": f}
    names = {}                                              # a coin's perp is its last known one, as a listing goes by coin
    for d in sorted(panel):
        names.update({s: x["perp"] for s, x in panel[d].items() if x["perp"]})
    for x in panel.values():
        for s, v in x.items():
            v["perp"] = names.get(s)
    runs = {}
    for d in dates:
        f = root / "signals" / "m4_perps" / f"{d}.json"
        if f.exists():
            runs[num(d)] = json.loads(f.read_text(encoding="utf-8"))["generated_ms"] * 1000
    # A day without a run: the run before it, 24 hours on (the row's inner days keep the clock of its start).
    for d in range(num(dates[0]), num(dates[-1]) + 1):
        if d not in runs:
            runs[d] = runs[d - 1] + DAY
    px, listed, copies = Prices(root), kraken(), []
    for p in range(1, study["copies"] + 1):
        f = next((base / f"copy{p}").glob("paper_review/replay_cache/reg7n_scores_paper_*.parquet"))
        scores: dict[int, dict] = {}
        for d, s, x in pl.read_parquet(f).filter(pl.col("day").is_between(first * DAY, last * DAY)).iter_rows():
            if x is not None and x == x:
                scores.setdefault(d // DAY, {})[s] = x
        daily = book(scores, panel, first, last, runs, px, listed)
        rows = []
        for a, b in zip(dates, dates[1:]):
            if b in theirs["returns"]["dates"]:
                g = 1.0
                for d in range(num(a), num(b)):
                    g *= 1 + daily[d]
                rows.append(g - 1)
        copies.append(rows)
    mine = [pearson(copies[i], copies[j]) for i in range(len(copies)) for j in range(i + 1, len(copies))]
    got = {"p5": percentile(mine, 0.05), "median": percentile(mine, 0.5), "p95": percentile(mine, 0.95)}
    off = {k: abs(got[k] - theirs["refit"][k]) for k in got}
    print(f"m4_perps, {len(mine)} pairs over {len(copies[0])} rows")
    for k, v in got.items():
        print(f"  {k}: {v:.4f} here, {theirs['refit'][k]:.4f} in the study")
    print(f"  largest difference of one pair {max(abs(a - b) for a, b in zip(mine, theirs['pairs'])):.4f}, of one row "
          f"{max(abs(a - b) for x, y in zip(copies, theirs['returns']['copies']) for a, b in zip(x, y)) * 100:.3f} points")
    return int(max(off.values()) > TOL)


if __name__ == "__main__":
    sys.exit(main())
