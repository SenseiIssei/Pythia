"""M4's fill cost per order size on C2's recorded Kraken Futures and Hyperliquid books against the cost model.

Pre-registered in results/m4_fill_c2_prereg.md; results in results/m4_fill_c2.md.

    PYTHIA_REPORTS=<scratch> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.m4_fill_c2 [--no-register]
    ... python -m lab.experiments.m4_fill_c2 --report      results/m4_fill_c2.md again from the report
    ... python -m lab.experiments.m4_fill_c2 --r2 [--no-register] [--report]
        the second look (results/m4_fill_c2_r2_prereg.md): the same study on 2026-11-24 to 2026-12-23, refused before
        2026-12-24 00:10 UTC; old against new, the thin coins, m4_hl_small's 0 bps, W2's line of m4_perps at the
        measured cost; results/m4_fill_c2_r2.md

Reads only <data>: the snapshots lab.collect.perps_books stored (<data>/perps_books/<venue>/<day>.parquet, or
PYTHIA_PERPS_BOOKS), m4_perps' journal and m4_hl_small's dry-run orders. Per order: a market order of N USD (N / mid
coins) walks the recorded 20 levels from the best, its cost the VWAP's distance from the mid in bps per side (half
spread plus impact, no cap, no fee); an order the 20 levels cannot fill is unfilled and left out of the median and
p90. At the rebalance snapshots (rows marked rebalance, else the nearest within 5 minutes of the book's minute): every
symbol of the venue at five sizes; the hour of day profile on every snapshot of the full days; the paper fills against
the book at the same minute. 2 counted trials into the registry it is given. Changes no cost model, book, bot or wallet.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import perps_books as pb
from ..data import ROOT
from ..paper import hl_dryrun as hx
from ..paper import m4_hl_small as hs
from ..paper import m4_ls as m4
from ..paper import m4_perps as mp
from ..paper import review_perps as rp
from . import director_common as dc

NAME = "m4_fill_c2"
PREREG = "results/m4_fill_c2_prereg.md"
VENUES = pb.VENUES
BOOKS = pb.BOOKS
FIRST, LAST = "2026-11-24", "2026-11-30"       # the rebalance days
PROFILE_LAST = "2026-11-29"                    # the last full day for the hour of day profile
DAY_US = pb.pit.DAY_US
NEAR_US = 5 * 60 * 1_000_000                   # a symbol without a marked row: its snapshot nearest the minute within
ENTRY_W = 0.05                                 # m4_perps' entry weight (0.5 / 10): its paper size on the day's equity
SIZES = [("11.5 USD", 11.5), ("m4_perps paper", None), ("150 USD", 150.0), ("500 USD", 500.0),
         ("1,500 USD", 1500.0)]
OWN = {"kraken_futures": "m4_perps paper", "hyperliquid": "11.5 USD"}   # each book's own size
PROFILE_SIZES = {"kraken_futures": ["m4_perps paper", "1,500 USD"], "hyperliquid": ["11.5 USD", "1,500 USD"]}
# The models' slippage part per side (bps) and the venue's taker: Kraken Futures 5 + 3.8 (the band's 8.8,
# results/m4_perps_forward_audit.md), Hyperliquid 4.5 + 4.4 (M4H's judged cell, results/m4l.md).
MODEL = {"kraken_futures": mp.MODEL_SLIP * 1e4, "hyperliquid": hs.MODEL_SLIP * 1e4}
TAKER = {"kraken_futures": (mp.MODEL_COST - mp.MODEL_SLIP) * 1e4, "hyperliquid": hs.TAKER * 1e4}
BAND = 1.5                                     # within M / 1.5 and 1.5 M: fine
DEAR, CHEAP = 1.25, 0.8                        # the rebalance time against the day's median
TRIALS = [{"id": f"hand:{NAME}:{v}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for v in VENUES]
# The second look (results/m4_fill_c2_r2_prereg.md): the window only changes; the same 2 trial ids, first id wins.
R2_NAME = "m4_fill_c2_r2"
R2_PREREG = "results/m4_fill_c2_r2_prereg.md"
R2_FIRST, R2_LAST = "2026-11-24", "2026-12-23"   # 30 full days, rebalances and hour profile alike
R2_NEW = "2026-12-01"                            # the days after the first look's
R2_NOT_BEFORE = "2026-12-24T00:10:00+00:00"      # 2026-12-23's files complete
THIN = ("ACE", "WLFI", "XPL", "TRUMP")           # the first look's named thin coins
ZERO = 0.005                                     # a booked slippage below this (abs, bps) is a 0
PERSIST, CAUSE = 0.25, 0.75                      # persists at 25 % of the new days' orders; a cause at 75 % of zeros
AGREE_EUR = 1.0                                  # W2's line against paper_review's
# The first look's numbers (results/m4_fill_c2.md, 2026-11-30) for old against new.
FIRST_LOOK = {
    "kraken_futures": {"days": "2026-11-24 to 11-30", "rebalances": 7, "median": 4.6, "p90": 11.4,
                       "reading": "tail dearer", "book_wmean": 11.0, "booked_wmean": 1.4, "matched": 111,
                       "rebalance_ratio": 1.02, "thin_share": 0.68},
    "hyperliquid": {"days": "2026-11-24 to 11-30", "rebalances": 7, "median": 1.3, "p90": 4.9,
                    "reading": "model too dear", "book_wmean": 11.6, "booked_wmean": 6.76, "matched": 28,
                    "rebalance_ratio": 0.94, "booked_zero": 14, "walked": 30},
}


def books_root() -> Path:
    return Path(os.environ.get("PYTHIA_PERPS_BOOKS") or ROOT / "perps_books")


def days(first: str, last: str) -> list[str]:
    return [dc.day_str(t) for t in range(dc.us(first), dc.us(last) + 1, DAY_US)]


def load(venue: str, ds: list[str], root: Path | None = None) -> pl.DataFrame:
    """The venue's snapshots of those days (a missing file is skipped), with `day` (UTC day start) and `hour`."""
    root = root or books_root()
    fs = [root / venue / f"{d}.parquet" for d in ds if (root / venue / f"{d}.parquet").exists()]
    if not fs:
        return pl.DataFrame(schema={**pb.SCHEMA, "day": pl.Int64, "hour": pl.Int64})
    df = pl.concat([pl.read_parquet(f, columns=pb.PIT_COLS) for f in fs], how="vertical_relaxed")
    return df.with_columns(day=pl.col("collected_us") // DAY_US * DAY_US,
                           hour=pl.col("slot_us") % DAY_US // 3_600_000_000)


# ---------------------------------------------------------------- walking the book

def levels(df: pl.DataFrame, col: str) -> np.ndarray:
    """A list column as an (n, 20) array, NaN where a book has fewer levels."""
    out = np.full((df.height, pb.LEVELS), np.nan)
    for i, x in enumerate(df[col].to_list()):
        if x:
            k = min(len(x), pb.LEVELS)
            out[i, :k] = x[:k]
    return out


def sides(df: pl.DataFrame) -> dict:
    """{mid, ok, bid: (px, sz), ask: (px, sz)}; ok false for an empty side or a crossed book."""
    bp, bs, ap, az = (levels(df, c) for c in ("bid_px", "bid_sz", "ask_px", "ask_sz"))
    ok = np.isfinite(bp[:, 0]) & np.isfinite(ap[:, 0]) & (bp[:, 0] > 0) & (ap[:, 0] > bp[:, 0])
    mid = np.where(ok, (bp[:, 0] + ap[:, 0]) / 2, np.nan)
    return {"mid": mid, "ok": ok, "bid": (bp, bs), "ask": (ap, az)}


def walk(px: np.ndarray, sz: np.ndarray, mid: np.ndarray, q: np.ndarray, buy: bool) -> np.ndarray:
    """The cost in bps of the mid of q coins walking one side (best first): VWAP above the mid for a buy, below it
    for a sell. NaN where the levels hold less than q or there is no mid."""
    sz = np.nan_to_num(sz, nan=0.0)
    px = np.nan_to_num(px, nan=0.0)
    before = np.cumsum(sz, axis=1) - sz
    take = np.clip(q[:, None] - before, 0.0, sz)
    filled = take.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        vwap = (take * px).sum(axis=1) / filled
        bps = (vwap / mid - 1) * 1e4 * (1 if buy else -1)
    return np.where((filled >= q * (1 - 1e-9)) & (q > 0) & np.isfinite(mid), bps, np.nan)


def cost(S: dict, usd: np.ndarray) -> dict[str, np.ndarray]:
    """{buy, sell} cost in bps of an order of usd (per row) at each row's book."""
    q = np.where(S["ok"], usd / np.where(S["ok"], S["mid"], 1.0), 0.0)
    return {"buy": walk(*S["ask"], S["mid"], q, True), "sell": walk(*S["bid"], S["mid"], q, False)}


# ---------------------------------------------------------------- the rebalance snapshots

def rebalance_rows(df: pl.DataFrame, venue: str) -> pl.DataFrame:
    """One row per (day, coin): the marked rebalance snapshot, else the one nearest the book's minute within NEAR_US."""
    h, m = pb.REBALANCE[venue]
    d = df.with_columns(dist=(pl.col("collected_us") - pl.col("day") - (h * 60 + m) * 60_000_000).abs())
    marked = d.filter(pl.col("rebalance")).sort("dist").unique(["day", "coin"], keep="first")
    near = (d.filter(pl.col("dist") <= NEAR_US).join(marked.select("day", "coin"), on=["day", "coin"], how="anti")
            .sort("dist").unique(["day", "coin"], keep="first"))
    return pl.concat([marked.with_columns(marked_row=pl.lit(True)), near.with_columns(marked_row=pl.lit(False))]
                     ).sort("day", "coin")


def paper_size(journal: list[dict], ds: list[int]) -> dict[int, float]:
    """m4_perps' paper size per day: ENTRY_W of the journal's equity of the day (the last row of a day), else the
    latest before it."""
    eq = {dc.us(r["date"]): float(r["equity"]) for r in journal}
    out, last = {}, None
    for d in sorted(set(ds) | set(eq)):
        last = eq.get(d, last)
        if d in ds and last is not None:
            out[d] = ENTRY_W * last
    return out


def usd_of(df: pl.DataFrame, size: float | None, paper: dict[int, float]) -> np.ndarray:
    if size is not None:
        return np.full(df.height, size)
    return np.array([paper.get(d, np.nan) for d in df["day"].to_list()])


def stats(x: np.ndarray) -> dict:
    """Orders, unfilled (NaN), median and p90 of the filled ones."""
    f = x[np.isfinite(x)]
    return {"orders": int(x.size), "unfilled": int(x.size - f.size),
            "unfilled_share": float((x.size - f.size) / x.size) if x.size else None,
            "median": float(np.median(f)) if f.size else None, "p90": float(np.quantile(f, 0.9)) if f.size else None,
            "mean": float(f.mean()) if f.size else None}


def reading(med: float | None, p90: float | None, model: float) -> str:
    """The pre-registered rule at the book's own size."""
    if med is None:
        return "no data"
    if med < model / BAND:
        return "model too dear"
    if med > model * BAND:
        return "model too cheap"
    if p90 is not None and p90 > model * BAND:
        return "tail dearer"
    return "fine"


def size_table(R: pl.DataFrame, venue: str, paper: dict[int, float]) -> list[dict]:
    S = sides(R)
    out = []
    for label, size in SIZES:
        c = cost(S, usd_of(R, size, paper))
        st = stats(np.concatenate([c["buy"], c["sell"]]))
        M = MODEL[venue]
        out.append({"size": label, **st, "model": M, "taker": TAKER[venue],
                    "median_ratio": st["median"] / M if st["median"] is not None else None,
                    "p90_ratio": st["p90"] / M if st["p90"] is not None else None,
                    "reading": reading(st["median"], st["p90"], M)})
    return out


def dearest(R: pl.DataFrame, venue: str, paper: dict[int, float], n: int = 6) -> list[dict]:
    """The coins whose orders at the book's own size most often cost above 1.5 M (the tail)."""
    size = dict(SIZES)[OWN[venue]]
    c = cost(sides(R), usd_of(R, size, paper))
    x = np.concatenate([c["buy"], c["sell"]])
    coins = R["coin"].to_list() * 2
    t = pl.DataFrame({"coin": coins, "bps": x}).filter(pl.col("bps").is_not_nan())
    g = (t.group_by("coin").agg(orders=pl.len(), median=pl.col("bps").median(),
                                above=(pl.col("bps") > MODEL[venue] * BAND).mean())
         .sort(["above", "median"], descending=True))
    return g.head(n).to_dicts()


def by_day(R: pl.DataFrame, venue: str, paper: dict[int, float]) -> list[dict]:
    """The rebalance snapshots' median and p90 at the book's own size per day: how much a day moves the figure."""
    size = dict(SIZES)[OWN[venue]]
    out = []
    for (d,), g in R.group_by(["day"], maintain_order=True):
        c = cost(sides(g), usd_of(g, size, paper))
        out.append({"day": dc.day_str(d), "symbols": g.height, **stats(np.concatenate([c["buy"], c["sell"]]))})
    return sorted(out, key=lambda r: r["day"])


def profile(D: pl.DataFrame, venue: str, paper: dict[int, float]) -> dict:
    """Per size: the median per UTC hour, its ratio to the day's median, and the rebalance snapshots' median against
    the day's (dear above DEAR, cheap below CHEAP)."""
    S = sides(D)
    hours = D["hour"].to_numpy()
    out = {}
    for label in PROFILE_SIZES[venue]:
        c = cost(S, usd_of(D, dict(SIZES)[label], paper))
        x = np.concatenate([c["buy"], c["sell"]])
        hh = np.concatenate([hours, hours])
        day_med = float(np.nanmedian(x)) if np.isfinite(x).any() else None
        rows = []
        for h in range(24):
            st = stats(x[hh == h])
            rows.append({"hour": h, **st, "ratio": st["median"] / day_med if st["median"] is not None and day_med
                         else None})
        out[label] = {"day_median": day_med, "hours": rows}
    return out


def rebalance_vs_day(prof: dict, size_rows: list[dict]) -> dict:
    """Per profile size: the rebalance snapshots' median (size_rows) against the day's median, and the reading."""
    out = {}
    for label, p in prof.items():
        r = next(x for x in size_rows if x["size"] == label)
        ratio = r["median"] / p["day_median"] if r["median"] is not None and p["day_median"] else None
        out[label] = {"rebalance_median": r["median"], "day_median": p["day_median"], "ratio": ratio,
                      "reading": "no data" if ratio is None else "dear" if ratio > DEAR else "cheap" if ratio < CHEAP
                      else "neither"}
    return out


# ---------------------------------------------------------------- the paper fills against the book

def book_at(R: pl.DataFrame, day: int, coin: str) -> pl.DataFrame:
    return R.filter((pl.col("day") == day) & (pl.col("coin") == coin))


def order_cost(R: pl.DataFrame, day: int, coin: str, buy: bool, coins: float | None = None,
               usd: float | None = None) -> float | None:
    """The book cost (bps) of one order at the day's rebalance snapshot of the coin, by coins or by USD; None without
    a snapshot, NaN when the 20 levels cannot fill it."""
    g = book_at(R, day, coin)
    if g.is_empty():
        return None
    S = sides(g.head(1))
    if not S["ok"][0]:
        return None
    q = np.array([coins if coins is not None else usd / S["mid"][0]])
    return float(walk(*(S["ask"] if buy else S["bid"]), S["mid"], q, buy)[0])


def zero_fields(R: pl.DataFrame, day: int, coin: str, buy: bool, coins: float, limit_px) -> dict:
    """The recorded book against m4_hl_small's own walk (the second look's item 3): whether the spread is one tick (at
    most the smallest gap of adjacent recorded levels, x 1.001), the paper's mid recovered from the limit price (1 %
    through it, hl_dryrun) in bps of the recorded mid toward the order's side and whether it lies at or through the
    recorded touch, and m4_hl_small.walk replayed on the recorded book from the recorded mid and from the paper's mid
    (bps, floored at 0 and capped as it books). {} without a valid snapshot."""
    g = book_at(R, day, coin)
    if g.is_empty():
        return {}
    S = sides(g.head(1))
    if not S["ok"][0]:
        return {}
    (bp, bs), (ap, az) = ((px[0], sz[0]) for px, sz in (S["bid"], S["ask"]))
    gaps = np.concatenate([np.abs(np.diff(bp[np.isfinite(bp)])), np.abs(np.diff(ap[np.isfinite(ap)]))])
    gaps = gaps[gaps > 0]
    mid, spread = S["mid"][0], ap[0] - bp[0]
    lv = [[{"px": float(p), "sz": float(z)} for p, z in zip(px, sz) if np.isfinite(p)]
          for px, sz in ((bp, bs), (ap, az))]

    def replay(m: float) -> float | None:
        x = hs.walk(lv, buy, coins, m)
        return None if x is None else round(x * 1e4, 2)

    out = {"one_tick": bool(gaps.size and spread <= gaps.min() * 1.001), "spread_bps": float(spread / mid * 1e4),
           "replay_book": replay(mid)}
    try:
        pm = float(limit_px) / (1 + hx.LIMIT_THROUGH if buy else 1 - hx.LIMIT_THROUGH)
    except (TypeError, ValueError):
        return out
    if pm > 0:
        out.update(paper_mid_bps=float((pm / mid - 1) * 1e4 * (1 if buy else -1)),
                   through=bool(pm >= ap[0] if buy else pm <= bp[0]), replay_paper=replay(pm))
    return out


def hl_fills(R: pl.DataFrame, orders_dir: Path, ds: list[str]) -> dict:
    """m4_hl_small's dry-run orders of the days against the book at the same minute."""
    rows = []
    for d in ds:
        f = orders_dir / f"{d}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        for x in o.get("orders") or []:
            buy = x["side"] == "buy"
            b = order_cost(R, dc.us(d), x["coin"], buy, coins=float(x["size"]))
            rows.append({"day": d, "coin": x["coin"], "side": x["side"], "usd": float(x["notional_usd"]),
                         "booked": float(x.get("slip_bps") or 0.0), "booked_from": x.get("slip_from"),
                         "booked_raw": x.get("slip_bps"), "book": b,
                         **zero_fields(R, dc.us(d), x["coin"], buy, float(x["size"]), x.get("limit_px"))})
    return {"orders": rows, **fill_summary(rows)}


def fill_summary(rows: list[dict]) -> dict:
    """Booked against book cost on the orders with a book: medians, notional weighted means, the median ratio."""
    m = [r for r in rows if r["book"] is not None and np.isfinite(r["book"])]
    zero = sum(r["booked"] <= 0 for r in rows)                # m4_hl_small's walk floors at 0 and caps at SLIP_CAP
    cap = sum(r["booked"] >= hs.SLIP_CAP * 1e4 for r in rows)
    if not m:
        return {"matched": 0, "no_book": len(rows), "booked_zero": zero, "booked_cap": cap}
    bk, bo, w = (np.array([r[k] for r in m]) for k in ("book", "booked", "usd"))
    ok = bk > 0
    return {"matched": len(m), "no_book": sum(r["book"] is None for r in rows),
            "unfilled": sum(r["book"] is not None and not np.isfinite(r["book"]) for r in rows),
            "booked_median": float(np.median(bo)), "book_median": float(np.median(bk)),
            "booked_wmean": float((bo * w).sum() / w.sum()), "book_wmean": float((bk * w).sum() / w.sum()),
            "median_ratio": float(np.median(bo[ok] / bk[ok])) if ok.any() else None, "usd": float(w.sum()),
            "booked_zero": zero, "booked_cap": cap}


def journal_rows(path: Path) -> list[dict]:
    """The journal's last row per date, by date."""
    if not path.exists():
        return []
    with path.open(newline="") as fh:
        last = {r["date"]: r for r in csv.DictReader(fh)}
    return [last[d] for d in sorted(last)]


def kf_orders(prev: dict[str, float], tgt: dict[str, float], m0: dict[str, float], m1: dict[str, float]
              ) -> tuple[dict[str, float], float]:
    """m4_perps' orders of a day as target less the previous target drifted by the coins' Kraken mids (m4_perps.mark's
    rule; a coin without both mids does not drift), and the share of the previous gross that drifted."""
    rets = {s: m1[mp.coin_of(s)] / m0[mp.coin_of(s)] - 1 for s in prev
            if m0.get(mp.coin_of(s)) and m1.get(mp.coin_of(s))}
    gross = sum(prev[s] * r for s, r in rets.items())
    w = {s: x * (1 + rets.get(s, 0.0)) / (1 + gross) for s, x in prev.items()}
    delta = {s: tgt.get(s, 0.0) - w.get(s, 0.0) for s in set(w) | set(tgt)}
    tot = sum(abs(x) for x in prev.values())
    return {s: x for s, x in delta.items() if abs(x) > 1e-9}, (sum(abs(prev[s]) for s in rets) / tot if tot else 1.0)


def kf_fills(R: pl.DataFrame, journal: list[dict], ds: list[str]) -> dict:
    """m4_perps' rebuilt orders on the days with turnover against the Kraken book at the rebalance snapshot; per day
    the booked half spread per unit traded (paper_cost_bps / turnover less Binance's taker) against the book's
    notional weighted cost."""
    S = sides(R)
    mids = {(d, c): m for d, c, m, ok in zip(R["day"].to_list(), R["coin"].to_list(), S["mid"], S["ok"]) if ok}
    by = {r["date"]: r for r in journal}
    dates = [r["date"] for r in journal]
    days_out, orders = [], []
    for d in ds:
        r = by.get(d)
        if r is None or float(r["turnover"] or 0) <= 0:
            continue
        i = dates.index(d)
        prev = json.loads(journal[i - 1]["weights"]) if i else {}
        tgt = json.loads(r["weights"])
        t1 = dc.us(d)
        t0 = dc.us(journal[i - 1]["date"]) if i else t1 - DAY_US
        m0 = {c: m for (x, c), m in mids.items() if x == t0}
        m1 = {c: m for (x, c), m in mids.items() if x == t1}
        delta, drifted = kf_orders(prev, tgt, m0, m1)
        eq = float(r["equity"])
        rows = []
        for s, x in sorted(delta.items()):
            b = order_cost(R, t1, mp.coin_of(s), x > 0, usd=abs(x) * eq)
            rows.append({"day": d, "perp": s, "coin": mp.coin_of(s), "side": "buy" if x > 0 else "sell",
                         "usd": abs(x) * eq, "book": b})
        orders += rows
        turn = float(r["turnover"])
        booked = float(r["paper_cost_bps"]) / turn - m4.TAKER_UM * 1e4
        m = [o for o in rows if o["book"] is not None and np.isfinite(o["book"])]
        w = sum(o["usd"] for o in m)
        days_out.append({"day": d, "orders": len(rows), "with_book": len(m), "turnover": turn,
                         "rebuilt_turnover": sum(abs(x) for x in delta.values()), "drifted": drifted,
                         "booked": booked, "book": sum(o["book"] * o["usd"] for o in m) / w if w else None,
                         "usd": w})
    m = [o for o in orders if o["book"] is not None and np.isfinite(o["book"])]
    w = sum(o["usd"] for o in m)
    bw = sum(x["booked"] * x["usd"] for x in days_out if x["book"] is not None)
    wd = sum(x["usd"] for x in days_out if x["book"] is not None)
    return {"days": days_out, "orders": orders, "matched": len(m),
            "no_book": sum(o["book"] is None for o in orders),
            "unfilled": sum(o["book"] is not None and not np.isfinite(o["book"]) for o in orders),
            "book_wmean": sum(o["book"] * o["usd"] for o in m) / w if w else None,
            "book_median": float(np.median([o["book"] for o in m])) if m else None,
            "booked_wmean": bw / wd if wd else None}


# ---------------------------------------------------------------- the study

def proposal(venue: str, read: str, fills: dict, sizes: list[dict]) -> dict:
    """The rule's proposed slippage (bps): the book's own paper orders' notional weighted book cost, else the
    universe's mean at the book's size; only when the median is outside the band."""
    own = next(x for x in sizes if x["size"] == OWN[venue])
    v = fills.get("book_wmean")
    src = "the paper orders' notional weighted book cost"
    if v is None:
        v, src = own["mean"], "the universe's mean at the book's size"
    return {"proposed": round(v, 1) if read in ("model too dear", "model too cheap") and v is not None else None,
            "value": v, "from": src}


def run(register: bool = True, root: Path | None = None, paper_root: Path | None = None, first: str = FIRST,
        last: str = LAST, profile_last: str = PROFILE_LAST, log=print) -> dict:
    paper_root = paper_root or ROOT / "paper"
    if register:
        metrics.register(TRIALS)                              # before the first number
    ds = days(first, last)
    journal = journal_rows(paper_root / "m4_perps" / "journal.csv")
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "days": [first, last], "profile_days": [first, profile_last], "trials": [t["id"] for t in TRIALS],
               "venues": {}}
    for v in VENUES:
        D = load(v, ds, root)
        paper = paper_size(journal, sorted(set(D["day"].to_list())))
        R = rebalance_rows(D, v)
        P = D.filter(pl.col("day") <= dc.us(profile_last))
        log(f"{v}: {D.height:,} snapshots, {R.height:,} at the rebalance")
        sizes = size_table(R, v, paper)
        prof = profile(P, v, paper)
        fills = (kf_fills(R, journal, ds) if v == "kraken_futures"
                 else hl_fills(R, paper_root / "m4_hl_small" / "orders", ds))
        own = next(x for x in sizes if x["size"] == OWN[v])
        bad = int((~sides(R)["ok"]).sum()) if R.height else 0
        o["venues"][v] = {
            "book": BOOKS[v], "snapshots": D.height, "symbols": D["coin"].n_unique(),
            "rebalances": R["day"].n_unique(), "rebalance_rows": R.height,
            "rebalance_marked": int(R["marked_row"].sum()) if R.height else 0, "bad_books": bad,
            "paper_size": {dc.day_str(d): x for d, x in sorted(paper.items())},
            "sizes": sizes, "by_day": by_day(R, v, paper), "dearest": dearest(R, v, paper),
            "profile": prof, "rebalance_vs_day": rebalance_vs_day(prof, sizes),
            "fills": fills, "reading": own["reading"], "proposal": proposal(v, own["reading"], fills, sizes)}
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# M4 fill cost per order size on the recorded C2 books

Pre-registered in `results/m4_fill_c2_prereg.md` (committed first). Code: `lab.experiments.m4_fill_c2`, tests
`tests/test_m4_fill_c2.py`. The tables below the marker are generated.
"""


def _b(v, f: str = ".1f") -> str:
    return "n/a" if v is None or not np.isfinite(v) else format(v, f)


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}. Rebalance days {o['days'][0]} to {o['days'][1]}, hour profile "
          f"{o['profile_days'][0]} to {o['profile_days'][1]}. Cost: half spread plus impact walking the recorded 20 "
          f"levels, bps of the mid per side, no fee (with taker: plus the venue's taker). Trials: "
          f"{', '.join(o['trials'])} (counted only); pool {o['pool']:,}.\n"]
    for v, x in o["venues"].items():
        M = MODEL[v]
        md.append(f"## {pb.NAMES[v]} ({x['book']})\n")
        md.append(f"{x['snapshots']:,} snapshots of {x['symbols']} symbols; {x['rebalances']} rebalances, "
                  f"{x['rebalance_rows']:,} rebalance snapshots ({x['rebalance_marked']:,} marked, the rest nearest "
                  f"the minute), {x['bad_books']} without a valid book. m4_perps' paper size per day: "
                  + ", ".join(f"{d[5:]} {s:,.0f}" for d, s in x["paper_size"].items()) + " USD.\n")
        rows = [{"size": r["size"], "orders": r["orders"], "unfilled": f"{(r['unfilled_share'] or 0) * 100:.1f} %",
                 "median": _b(r["median"]), "p90": _b(r["p90"]), "mean": _b(r["mean"]),
                 "median with taker": _b(None if r["median"] is None else r["median"] + r["taker"]),
                 "model": f"{M:.1f} ({M + TAKER[v]:.1f} with taker)",
                 "median / model": _b(r["median_ratio"], ".2f"), "p90 / model": _b(r["p90_ratio"], ".2f"),
                 "reading": r["reading"] + (" (own size)" if r["size"] == OWN[v] else "")} for r in x["sizes"]]
        md.append(dc.table(rows, ["size", "orders", "unfilled", "median", "p90", "mean", "median with taker", "model",
                                  "median / model", "p90 / model", "reading"]))
        p = x["proposal"]
        md.append(f"\nReading at the book's own size ({OWN[v]}): **{x['reading']}**. "
                  + (f"Proposed slippage {p['proposed']:.1f} bps ({p['from']}), not applied."
                     if p["proposed"] is not None else
                     f"No new number; {p['from']}: {_b(p['value'])} bps against the model's {M:.1f}.")
                  + " Coins most often above 1.5x the model at that size: "
                  + ", ".join(f"{r['coin']} {r['above'] * 100:.0f} % (median {r['median']:.1f})"
                              for r in x["dearest"]) + ".\n")
        md.append("Per rebalance day at the book's own size:\n")
        md.append(dc.table([{"day": r["day"], "symbols": r["symbols"], "orders": r["orders"],
                             "median": _b(r["median"]), "p90": _b(r["p90"]), "unfilled": r["unfilled"]}
                            for r in x["by_day"]], ["day", "symbols", "orders", "median", "p90", "unfilled"]))
        md.append("\nHour of day (UTC, every snapshot of the full days), median bps and its ratio to the day's:\n")
        labels = list(x["profile"])
        hrs = []
        for h in range(24):
            r = {"hour": f"{h:02d}"}
            for lb in labels:
                q = x["profile"][lb]["hours"][h]
                r[lb] = f"{_b(q['median'])} ({_b(q['ratio'], '.2f')})"
            hrs.append(r)
        md.append(dc.table(hrs, ["hour"] + labels))
        rb = x["rebalance_vs_day"]
        hh, mm = pb.REBALANCE[v]
        md.append(f"\nThe rebalance snapshots ({hh:02d}:{mm:02d}) against the whole day: "
                  + "; ".join(f"{lb} {_b(q['rebalance_median'])} against {_b(q['day_median'])} bps, "
                              f"{_b(q['ratio'], '.2f')}x, **{q['reading']}**" for lb, q in rb.items()) + ".\n")
        f = x["fills"]
        md.append("The paper fills against the book at the same minute:\n")
        if v == "kraken_futures":
            md.append(dc.table([{"day": r["day"], "orders": r["orders"], "with book": r["with_book"],
                                 "turnover (journal / rebuilt)": f"{r['turnover']:.3f} / {r['rebuilt_turnover']:.3f}",
                                 "drifted": f"{r['drifted'] * 100:.0f} %", "USD": f"{r['usd']:,.0f}",
                                 "booked half spread (Binance)": _b(r["booked"]), "Kraken book": _b(r["book"])}
                                for r in f["days"]],
                               ["day", "orders", "with book", "turnover (journal / rebuilt)", "drifted", "USD",
                                "booked half spread (Binance)", "Kraken book"]))
            md.append(f"\nOver the days: booked {_b(f['booked_wmean'])} bps per unit traded (notional weighted), the "
                      f"Kraken book {_b(f['book_wmean'])} (median order {_b(f['book_median'])}); {f['matched']} orders "
                      f"with a book, {f['no_book']} without, {f['unfilled']} unfilled. Booked: paper_cost_bps / "
                      f"turnover less Binance's 5 bps taker; drifted: the previous gross with both Kraken mids.\n")
        else:
            md.append(f"{f['matched']} orders with a book ({f['no_book']} without, {f.get('unfilled', 0)} unfilled), "
                      f"{f.get('usd', 0):,.0f} USD. Booked slippage median {_b(f.get('booked_median'), '.2f')} bps, "
                      f"notional weighted {_b(f.get('booked_wmean'), '.2f')}; the recorded book at the same minute "
                      f"median {_b(f.get('book_median'), '.2f')}, weighted {_b(f.get('book_wmean'), '.2f')}; median "
                      f"ratio booked / book {_b(f.get('median_ratio'), '.2f')}. Booked 0 bps on "
                      f"{f.get('booked_zero', 0)} of {f['matched'] + f['no_book'] + f.get('unfilled', 0)} orders and "
                      f"at the {hs.SLIP_CAP * 1e4:.0f} bps cap on {f.get('booked_cap', 0)} (m4_hl_small's walk floors "
                      f"at 0 and caps).\n")
    return "\n".join(md)


# ---------------------------------------------------------------- the second look (results/m4_fill_c2_r2_prereg.md)

def r2_ready(now: datetime | None = None) -> bool:
    """The second look runs only once its last day's files are complete."""
    return (now or datetime.now(timezone.utc)) >= datetime.fromisoformat(R2_NOT_BEFORE)


def coin_shares(orders: list[dict], n: int = 6) -> dict:
    """Each coin's share of the paper orders' notional weighted book cost (the n largest) and THIN's together."""
    m = [o for o in orders if o.get("book") is not None and np.isfinite(o["book"])]
    tot = sum(o["book"] * o["usd"] for o in m)
    by: dict[str, float] = {}
    for o in m:
        by[o["coin"]] = by.get(o["coin"], 0.0) + o["book"] * o["usd"]
    if not tot:
        return {"top": [], "thin": None}
    top = sorted(by.items(), key=lambda x: -x[1])[:n]
    return {"top": [{"coin": c, "share": x / tot} for c, x in top], "thin": sum(by.get(c, 0.0) for c in THIN) / tot}


def zero_summary(rows: list[dict]) -> dict:
    """m4_hl_small's booked 0 bps on its book-walked orders: per week, the first look's days against the new ones, the
    sells' exact -0.0 apart, the recorded book's one-tick share and the paper's mid at or through the touch, the
    replays; persists or faded, and the cause, by the pre-registered rule."""
    w = [r for r in rows if r.get("booked_from") == "book"]

    def z(r: dict) -> bool:
        return abs(r["booked"]) < ZERO

    def share(xs: list[dict], f=z) -> float | None:
        return sum(map(f, xs)) / len(xs) if xs else None

    weeks: dict[str, list[int]] = {}
    for r in w:
        d = date.fromisoformat(r["day"])
        k = weeks.setdefault((d - timedelta(days=d.weekday())).isoformat(), [0, 0])
        k[0] += 1
        k[1] += z(r)
    zeros = [r for r in w if z(r)]
    sells = [r for r in zeros if r["side"] == "sell"]
    exact = sum(isinstance(r.get("booked_raw"), (int, float)) and math.copysign(1.0, r["booked_raw"]) < 0
                for r in sells)
    zs = [r for r in zeros if "one_tick" in r]
    nzs = [r for r in w if not z(r) and "one_tick" in r]
    one_z, one_nz = share(zs, lambda r: r["one_tick"]), share(nzs, lambda r: r["one_tick"])
    wide_through = share(zs, lambda r: not r["one_tick"] and bool(r.get("through")))
    new = [r for r in w if r["day"] >= R2_NEW]

    def med(xs: list[dict], k: str) -> float | None:
        v = [r[k] for r in xs if r.get(k) is not None]
        return float(np.median(v)) if v else None

    def repro(xs: list[dict], k: str) -> int:
        return sum(r.get(k) is not None and abs(r[k]) < ZERO for r in xs)

    if not zs:
        cause = "no data"
    elif one_z >= CAUSE and (one_nz is None or one_nz <= one_z / 2):
        cause = "mid rounded to the touch"
    elif wide_through >= CAUSE:
        cause = "mid read before the book"
    else:
        cause = "not decided by the recorded book"
    sn = share(new)
    return {"walked": len(w), "zeros": len(zeros), "share": share(w), "cap": sum(r["booked"] >= hs.SLIP_CAP * 1e4
                                                                                  for r in w),
            "first_look_days": {"walked": len(w) - len(new), "zeros": len(zeros) - sum(map(z, new)),
                                "share": share([r for r in w if r["day"] < R2_NEW])},
            "new_days": {"walked": len(new), "zeros": sum(map(z, new)), "share": sn},
            "weeks": [{"week": k, "walked": a, "zeros": b} for k, (a, b) in sorted(weeks.items())],
            "sells": len(sells), "sells_exact": exact, "with_book": len(zs), "nonzero_with_book": len(nzs),
            "one_tick_zero": one_z, "one_tick_nonzero": one_nz, "wide_through_zero": wide_through,
            "paper_mid_zero": med(zs, "paper_mid_bps"), "paper_mid_nonzero": med(nzs, "paper_mid_bps"),
            "spread_zero": med(zs, "spread_bps"), "spread_nonzero": med(nzs, "spread_bps"),
            "replay_book_zero": repro(zs, "replay_book"), "replay_paper_zero": repro(zs, "replay_paper"),
            "replay_paper_nonzero": repro(nzs, "replay_paper"),
            "persists": "no data" if sn is None else "persists" if sn >= PERSIST else "faded", "cause": cause}


def restated_at(rows: list[dict], bps: float) -> np.ndarray:
    """m4_perps' equity with each row's booked cost swapped for turnover x (Kraken's taker + bps), as
    review_perps.restated does with C2's number."""
    eq = np.array([rp._f(r, "equity") for r in rows])
    step = np.r_[eq[0] / rp.START_EQUITY, eq[1:] / eq[:-1]]
    k = np.array([(1 - rp._f(r, "turnover") * (rp.BOOKS["m4_perps"]["taker"] + bps) / 1e4)
                  / (1 - rp._f(r, "paper_cost_bps") / 1e4) for r in rows])
    return rp.START_EQUITY * np.cumprod(step * k)


def load_review(data_root: Path) -> dict | None:
    """paper_review's m4_perps row (<data>/reports/paper_review/latest.json), None without one."""
    try:
        books = json.loads((data_root / "reports" / "paper_review" / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((b for b in books.get("books") or [] if b.get("book") == "m4_perps"), None)


def same_line(a: dict | None, b: dict | None) -> bool:
    if not a or not b or a.get("kind") != b.get("kind"):
        return False
    return a["kind"] != "cap" or abs(a["eur"] - b["eur"]) <= AGREE_EUR


def w2_line(measured: float | None, data_root: Path, review: dict | None) -> dict:
    """W2's line of m4_perps on its journal as booked and at Kraken's taker plus the measured cost; beside it the same
    arithmetic at C2's first number on the rows up to paper_review's last day, against paper_review's two lines."""
    rows = rp.journal("m4_perps", data_root)
    if not rows:
        return {"rows": 0}
    eq = np.array([rp._f(r, "equity") for r in rows])
    out = {"measured_bps": measured, "rows": len(rows), "since": rows[0]["date"], "last": rows[-1]["date"],
           "booked": rp.capital_line(rows, eq),
           "at_measured": rp.capital_line(rows, restated_at(rows, measured)) if measured is not None else None}
    if review:
        rr = [r for r in rows if r["date"] <= review["last"]]
        c2 = rp.BOOKS["m4_perps"]["c2"]
        b = rp.capital_line(rr, np.array([rp._f(r, "equity") for r in rr])) if rr else None
        c = rp.capital_line(rr, restated_at(rr, c2)) if rr else None
        out["check"] = {"last": review["last"], "rows": len(rr), "review_days": review.get("days"), "c2_bps": c2,
                        "booked": b, "at_c2": c, "review_booked": review.get("capital"),
                        "review_c2": review.get("capital_c2"),
                        "agree": same_line(b, review.get("capital")) and same_line(c, review.get("capital_c2"))}
    return out


def run_r2(register: bool = True, root: Path | None = None, data_root: Path | None = None, first: str = R2_FIRST,
           last: str = R2_LAST, review: dict | None = None, log=print) -> dict:
    """The first look's study on the second look's window, plus its items: the thin coins, the 0 bps, W2's line."""
    data_root = data_root or ROOT
    o = run(register, root, data_root / "paper", first, last, last, log)
    o["prereg"] = R2_PREREG
    br = root or books_root()
    v = o["venues"]
    o["r2"] = {"first_look": FIRST_LOOK, "new_from": R2_NEW,
               "missing": {x: [d for d in days(first, last) if not (br / x / f"{d}.parquet").exists()] for x in VENUES},
               "shares": {x: coin_shares(v[x]["fills"]["orders"]) for x in VENUES},
               "zeros": zero_summary(v["hyperliquid"]["fills"]["orders"]),
               "w2": w2_line(v["kraken_futures"]["fills"].get("book_wmean"), data_root,
                             review if review is not None else load_review(data_root))}
    return o


R2_HEAD = """# M4 fill cost on 30 days of recorded C2 books, the second look

Pre-registered in `results/m4_fill_c2_r2_prereg.md` (committed first). Code: `lab.experiments.m4_fill_c2 --r2`, tests
`tests/test_m4_fill_c2.py`. The tables below the marker are generated. Paper only: no cost model, book, gate, bot or
wallet changed.
"""


def _cap_s(c: dict | None) -> str:
    return "n/a" if not c else rp._cap(c)


def _pct(x: float | None) -> str:
    return _b(None if x is None else x * 100, ".0f")


def markdown_r2(o: dict) -> str:
    r2 = o["r2"]
    md = [f"Second look: rebalance days and hour profile {o['days'][0]} to {o['days'][1]}; the first look's days "
          f"{FIRST_LOOK['kraken_futures']['days']}. Days without a file: "
          + "; ".join(f"{pb.NAMES[x]} {', '.join(d) or 'none'}" for x, d in r2["missing"].items()) + ".\n",
          "## Old against new (each book's own size, at the rebalance snapshots)\n"]
    names = {"rebalances": "rebalances", "median": "median bps", "p90": "p90 bps", "reading": "reading",
             "matched": "paper orders with a book", "book_wmean": "paper orders' weighted book cost bps",
             "booked_wmean": "booked bps (weighted)", "rebalance_ratio": "rebalance time / whole day"}
    rows = []
    for x in VENUES:
        f, v, fl = FIRST_LOOK[x], o["venues"][x], o["venues"][x]["fills"]
        own = next(r for r in v["sizes"] if r["size"] == OWN[x])
        fb = ".2f" if x == "hyperliquid" else ".1f"
        new = {"rebalances": str(v["rebalances"]), "median": _b(own["median"]), "p90": _b(own["p90"]),
               "reading": v["reading"], "matched": str(fl.get("matched", 0)), "book_wmean": _b(fl.get("book_wmean")),
               "booked_wmean": _b(fl.get("booked_wmean"), fb),
               "rebalance_ratio": _b(v["rebalance_vs_day"][OWN[x]]["ratio"], ".2f")}
        old = {k: str(f[k]) if k in ("rebalances", "reading", "matched") else
               _b(f[k], ".2f" if k == "rebalance_ratio" else fb if k == "booked_wmean" else ".1f") for k in names}
        bk = f"{pb.NAMES[x]} ({BOOKS[x]})"
        rows += [{"book": bk, "measure": nm, "first look": old[k], "second look": new[k]} for k, nm in names.items()]
        if x == "kraken_futures":
            rows.append({"book": bk, "measure": "ACE, WLFI, XPL, TRUMP share",
                         "first look": _pct(f["thin_share"]) + " %",
                         "second look": _pct(r2["shares"][x]["thin"]) + " %"})
        else:
            rows.append({"book": bk, "measure": "booked 0 bps", "first look": f"{f['booked_zero']} of {f['walked']}",
                         "second look": f"{r2['zeros']['zeros']} of {r2['zeros']['walked']}"})
    md.append(dc.table(rows, ["book", "measure", "first look", "second look"]))
    md.append("\nThe paper orders' weighted book cost by coin (the six largest shares):\n")
    for x in VENUES:
        s = r2["shares"][x]
        md.append(f"- {pb.NAMES[x]}: "
                  + (", ".join(f"{c['coin']} {c['share'] * 100:.0f} %" for c in s["top"]) or "no orders")
                  + (f"; ACE, WLFI, XPL and TRUMP together {_pct(s['thin'])} %" if s["thin"] is not None else "")
                  + ".")
    z = r2["zeros"]
    md.append("\n## m4_hl_small's 0 bps\n")
    md.append(f"{z['zeros']} of {z['walked']} book-walked orders booked 0 bps ({_pct(z['share'])} %), {z['cap']} at "
              f"the 50 bps cap. The first look's days {z['first_look_days']['zeros']} of "
              f"{z['first_look_days']['walked']}, the new days from {R2_NEW} {z['new_days']['zeros']} of "
              f"{z['new_days']['walked']}: **{z['persists']}** (at {PERSIST * 100:.0f} % or more of the new days' "
              f"orders). Of {z['sells']} zero sells, {z['sells_exact']} booked exactly -0.0 (VWAP exactly at the "
              f"paper's mid), the rest below it, floored.\n")
    md.append(dc.table([{"week from": r["week"], "orders": r["walked"], "booked 0": r["zeros"]} for r in z["weeks"]],
                       ["week from", "orders", "booked 0"]))
    md.append(f"\nAt the recorded rebalance snapshot ({z['with_book']} zero and {z['nonzero_with_book']} other orders "
              f"with a book): a one-tick spread on {_pct(z['one_tick_zero'])} % of the zeros and "
              f"{_pct(z['one_tick_nonzero'])} % of the others; a wider spread and the paper's mid at or through the "
              f"recorded touch on {_pct(z['wide_through_zero'])} % of the zeros. Median spread "
              f"{_b(z['spread_zero'], '.2f')} bps (zeros) against {_b(z['spread_nonzero'], '.2f')}; the paper's mid "
              f"toward the order's side {_b(z['paper_mid_zero'], '.2f')} bps of the recorded mid (zeros) against "
              f"{_b(z['paper_mid_nonzero'], '.2f')}. Replaying m4_hl_small's walk on the recorded book gives 0 on "
              f"{z['replay_book_zero']} of the zeros from the recorded mid and on {z['replay_paper_zero']} from the "
              f"paper's mid ({z['replay_paper_nonzero']} of the others). Cause: **{z['cause']}**. Measure only: no "
              f"walk, book or journal changed.\n")
    w = r2["w2"]
    md.append("## W2's line of m4_perps\n")
    if w.get("rows"):
        md.append(f"Journal {w['since']} to {w['last']} ({w['rows']} rows): as booked {_cap_s(w['booked'])}; at "
                  f"Kraken's 5 bps taker plus the measured {_b(w['measured_bps'])} bps {_cap_s(w['at_measured'])}.")
        c = w.get("check")
        md.append(f"\nAgainst paper_review (journal to {c['last']}, {c['review_days']} days there, {c['rows']} rows "
                  f"here): as booked {_cap_s(c['booked'])} here, {_cap_s(c['review_booked'])} there; at C2's "
                  f"{c['c2_bps']:.1f} bps {_cap_s(c['at_c2'])} here, {_cap_s(c['review_c2'])} there: "
                  f"**{'agree' if c['agree'] else 'differ'}** (within {AGREE_EUR:.0f} EUR)."
                  if c else "\nNo paper_review row of m4_perps to check against.")
    else:
        md.append("No m4_perps journal.")
    md.append("\n## The first look's tables on the 30 days\n")
    return "\n".join(md) + "\n" + markdown(o)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    if "--r2" in argv:
        rep = report.REPORTS / R2_NAME
        if "--report" in argv:
            dc.write_results(R2_NAME, markdown_r2(json.loads((rep / "latest.json").read_text(encoding="utf-8"))),
                             R2_HEAD)
            return 0
        if not r2_ready():
            print(f"the second look runs from {R2_NOT_BEFORE} ({R2_LAST}'s files complete); nothing registered or "
                  f"computed", file=sys.stderr)
            return 2
        o = run_r2("--no-register" not in argv)
        rep.mkdir(parents=True, exist_ok=True)
        (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
        dc.write_results(R2_NAME, markdown_r2(o), R2_HEAD)
        return 0
    rep = report.REPORTS / NAME
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads((rep / "latest.json").read_text(encoding="utf-8"))), HEAD)
        return 0
    o = run("--no-register" not in argv)
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
