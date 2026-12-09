"""F2's band (results/stinkbid_f2_prereg.md): what X17's history says the 510 USD book of the 17 coins should do.

    python -m lab.experiments.stinkbid_f2_band              on <PYTHIA_DATA>/hist/binance_spot/klines_1m
    python -m lab.experiments.stinkbid_f2_band --hist DIR   the 1 minute archive somewhere else

S1's rule on time at 9 bps (lab.experiments.stinkbid_s1) on X17's 17 Binance coins, minutes open before 2026-12-01,
one coin at a time (its minutes are dropped before the next is read). Checks first that the fills equal the ones
results/stinkbid_x17.json stored. Then the book's equity at each UTC midnight of X17's judged years (2022-12 to
2026-11, open positions marked at the last close before midnight, as SB2 did for F1), and per horizon of 30, 60, 90
and 365 days the forward report's bootstrap in blocks of 7 days with the fills and net bps a fill of the same draws.
Writes results/stinkbid_f2_band.json ("bands": {"stinkbid_f2": ...}), which the forward report reads. No trial: the
band describes X17's judged result, it judges nothing. Reads no key, trades nothing.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17

RESULTS = s1.RESULTS
OUT = "stinkbid_f2_band.json"
PREREG = "research/lab/results/stinkbid_f2_prereg.md"
BOOK = "stinkbid_f2"
CASH = x17.CASH                                     # 510 USD
DAY_US = 24 * s1.HOUR_US
BLOCK_DAYS = 7
HORIZONS = (30, 60, 90, 365)
LO, HI = s1.VALID


def _uday(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def coin_part(m: dict, coin: str, grid: np.ndarray) -> tuple[list[dict], np.ndarray]:
    """One coin's fills (all, on time, 9 bps) and its marks on the grid."""
    hr = s1.hours(m)
    fills = []
    for d in s1.LEVELS:
        fills += [{"coin": coin, **f} for f in s1.simulate(m, d, hr)]
    return fills, s1.marks(m, grid)


def daily(fills: list[dict], marks: dict[str, np.ndarray], grid: np.ndarray) -> dict:
    """The book's equity at each grid point (cash, realized, open positions marked), its returns, and per day the
    fills (by fill minute) and their net sum; fills from grid[0] to before grid[-1]."""
    lo, hi = int(grid[0]), int(grid[-1])
    fl = [f for f in fills if lo <= f["fill_t"] < hi]
    eq = np.full(len(grid), CASH)
    if fl:
        done = np.array(sorted(f["exit_t"] + s1.MIN_US for f in fl))
        pnl = np.array([s1.ORDER_USD * f["net"] for f in sorted(fl, key=lambda f: f["exit_t"])])
        eq += np.r_[0.0, np.cumsum(pnl)][np.searchsorted(done, grid, side="right")]
        for f in fl:
            a = np.searchsorted(grid, f["fill_t"] + s1.MIN_US)
            b = np.searchsorted(grid, f["exit_t"] + s1.MIN_US)
            if b > a:
                eq[a:b] += s1.ORDER_USD * (marks[f["coin"]][a:b] / f["entry"] - 1)
    n = len(grid) - 1
    k = np.array([(f["fill_t"] - lo) // DAY_US for f in fl], dtype=int)
    return {"equity": eq, "returns": eq[1:] / eq[:-1] - 1,
            "fills": np.bincount(k, minlength=n).astype(float) if fl else np.zeros(n),
            "net": np.bincount(k, weights=[f["net"] for f in fl], minlength=n) if fl else np.zeros(n)}


def band(d: dict) -> dict:
    """Per horizon the forward report's block bootstrap of the daily returns, with the fills and net bps a fill of
    the same draws (5 %, median, 95 %)."""
    from ..paper import forward_report as fr
    r, nf, nn = d["returns"], d["fills"], d["net"]
    hz = {}
    for h in HORIZONS:
        b = fr.bootstrap_band(r, h, block_days=BLOCK_DAYS)
        idx, w = fr.block_draws(len(r), h, block_days=BLOCK_DAYS)
        f = (nf[idx] * w).sum(1)
        ns = (nn[idx] * w).sum(1)
        ok = f > 0
        bps = ns[ok] / f[ok] * 1e4

        def q(x):
            return {"low": float(np.quantile(x, fr.BAND[0])), "median": float(np.median(x)),
                    "high": float(np.quantile(x, fr.BAND[1]))} if len(x) else None
        hz[str(h)] = {**b, "equity_usd": {k: CASH * (1 + b[f"{k}_pct"] / 100) for k in ("low", "median", "high")},
                      "fills": q(f), "net_bps": q(bps), "no_fill_share": float(1 - ok.mean())}
    eq = d["equity"]
    return {"book": BOOK, "source": "S1's rule on time at 9 bps on X17's 17 Binance spot coins, judged years "
                                    "2022-12 to 2026-11, a 510 USD book",
            "first": _uday(LO), "last": _uday(HI - DAY_US), "period_days": 1, "block_days": BLOCK_DAYS,
            "returns": [float(x) for x in r], "fills": [int(x) for x in nf], "net": [float(x) for x in nn],
            "max_dd_pct": float((1 - eq / np.maximum.accumulate(eq)).max() * 100), "horizons": hz}


def same_fills(mine: list[dict], ref: list[dict]) -> bool:
    key = lambda f: (f["coin"], f["level"], int(f["fill_t"]), int(f["exit_t"]), round(float(f["net"]), 10))  # noqa: E731
    return sorted(map(key, mine)) == sorted(map(key, ref))


def study(load, ref: list[dict] | None) -> dict:
    """load(coin) gives one coin's minutes (open before X17's cut); ref the fills X17 stored (None: no check)."""
    grid = np.arange(LO, HI + 1, DAY_US, dtype=np.int64)
    fills, marks = [], {}
    for c in x17.COINS:
        f, mk = coin_part(load(c), c, grid)
        fills += f
        marks[c] = mk
    check = None if ref is None else same_fills(fills, ref)
    if check is False:
        return {"check": {"x17_fills": False, "fills": len(fills), "stored": len(ref)},
                "stopped": "the fills do not equal results/stinkbid_x17.json"}
    d = daily(fills, marks, grid)
    judged = [f for f in fills if LO <= f["fill_t"] < HI]
    return {"prereg": PREREG, "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "check": {"x17_fills": check, "fills": len(fills)},
            "judged": {"fills": len(judged), "net_bps": float(np.mean([f["net"] for f in judged]) * 1e4)},
            "bands": {BOOK: band(d)}}


def main(argv: list[str] | None = None) -> int:
    import os
    argv = list(sys.argv[1:] if argv is None else argv)
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else (
        Path(os.environ.get("PYTHIA_DATA", "/data")) / "hist" / "binance_spot" / "klines_1m")
    ref = json.loads((RESULTS / "stinkbid_x17.json").read_text(encoding="utf-8"))["fills"]
    j = study(lambda c: s1.load(c, hist, x17.CUT), ref)
    (RESULTS / OUT).write_text(json.dumps(j, indent=1), encoding="utf-8")
    if "stopped" in j:
        print(j["stopped"], flush=True)
        return 1
    b = j["bands"][BOOK]["horizons"]
    print(f"{BOOK} band: {j['judged']['fills']} judged fills at {j['judged']['net_bps']:+.1f} bps; "
          + "; ".join(f"{h} d {v['equity_usd']['low']:.0f} / {v['equity_usd']['median']:.0f} / "
                      f"{v['equity_usd']['high']:.0f} USD, fills {v['fills']['median']:.0f}" for h, v in b.items()),
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
