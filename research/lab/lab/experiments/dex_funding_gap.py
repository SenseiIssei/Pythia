"""Funding gaps between Hyperliquid and two no-KYC perp DEXes, dYdX v4 and Lighter: how large, how lasting, and how
often a pair entered on the known gap pays a round trip at 50 and 100 USD.

Pre-registered in results/dex_funding_gap_prereg.md; results in results/dex_funding_gap.md.

    PYTHIA_FREE=<the collectors' lake> PYTHIA_REPORTS=<scratch> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.dex_funding_gap [--no-register] [--spreads <saved latest.json>]
    ... python -m lab.experiments.dex_funding_gap --report      results/dex_funding_gap.md again from the report

Reads Hyperliquid's hourly funding of every perp (<free>/perps_all/hyperliquid, T12b) and dYdX's and Lighter's
(<free>/dydx, <free>/lighter, lab.collect.dex_funding), cut at 2026-06-30 23:00 (the lockbox is not read). Per pair
and coin the gap g = f_other - f_HL per hour, its lag-1 half-life hourly and daily, and the capture
K_t(H) = sign(g_t) x (g_{t+1} + ... + g_{t+H}) of a pair entered on the gap known at t and held H hours, against a
round trip of both legs at the venues' base taker fees, the half spreads of three top-of-book snapshots taken at the
run (public endpoints, no key) and 1 USD per collateral move. 8 counted trials into the registry it is given. No
account, key, order or book anywhere.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import dex_funding as dx
from ..collect import perps_all as pa
from ..collect import pit
from . import director_common as dc

NAME = "dex_funding_gap"
PREREG = "results/dex_funding_gap_prereg.md"
VENUES = ("dydx", "lighter")
NAMES = {"hyperliquid": "Hyperliquid", "dydx": "dYdX v4", "lighter": "Lighter"}
H_US = pit.HOUR_US
YEAR_H = 8760
FEES = {"hyperliquid": 4.5, "dydx": 5.0, "lighter": 0.0}      # base taker, bps a side, read 2026-12-01
MOVE_USD = 1.0                                                 # one collateral move per round trip
CAPITAL = (50, 100)                                            # USD; N = C per leg (half each venue at 2x)
HOLDS = (24, 168)
MIN_HOURS = 720
SHARE_BAR = 0.20
CUT_US = pit.us_of(date(2026, 7, 1))                           # rows before 2026-07-01 00:00 only
WINDOWS = {  # (in sample, validation, halves of the validation); dYdX's in sample shown, not judged
    "dydx": {"is": ("2023-10-26", "2024-01-01"), "val": ("2024-01-01", "2026-07-01"),
             "halves": (("2024-01-01", "2025-04-01"), ("2025-04-01", "2026-07-01"))},
    "lighter": {"is": None, "val": ("2025-01-17", "2026-07-01"),
                "halves": (("2025-01-17", "2025-10-01"), ("2025-10-01", "2026-07-01"))},
}
SNAPSHOTS, SNAP_GAP_S = 3, 300
BOOT, SEED = 2000, 0
TRIALS = [{"id": f"hand:dexgap:{v}:c{c}:h{h}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for v in VENUES for c in CAPITAL for h in HOLDS]

# The inventory of 2026-12-01: what each venue's public endpoints answered without a key (the scoping notes of the
# pre-registration). dYdX's and Lighter's overlap with Hyperliquid is counted again at the run from the listings.
INVENTORY = [
    {"venue": "Hyperliquid", "kyc": "no", "history": "yes, `fundingHistory` (POST /info), 500 a request",
     "from": "2023-05-12", "overlap": "(the reference)", "fees": "taker 4.5, maker 1.5 (tier 0)",
     "minimum": "10 USD", "collateral": "USDC on its own chain, bridged from Arbitrum (1 USDC a withdrawal)",
     "studied": "reference (lab: free/perps_all)"},
    {"venue": "dYdX v4", "kyc": "no", "history": "yes, indexer `historicalFunding/<ticker>`, 1,000 a request",
     "from": "2023-10-26 (rates 0 to about 2023-11-24)", "overlap": None,
     "fees": "taker 5.0, maker 1.0 (fee tier 1, chain's perpetual_fee_params)",
     "minimum": "one step (BTC 0.0001, about 6 USD)", "collateral": "USDC on the dYdX chain (Cosmos, via Noble)",
     "studied": "yes"},
    {"venue": "Lighter", "kyc": "no", "history": "yes, `fundings` at resolution 1h, at most 749 a request",
     "from": "2025-01-17", "overlap": None, "fees": "taker 0, maker 0 (standard account, `orderBooks`)",
     "minimum": "10 USD (`min_quote_amount`)", "collateral": "USDC on its ZK rollup on Ethereum",
     "studied": "yes"},
    {"venue": "Aevo", "kyc": "no", "history": "yes, `funding-history`, 50 a request (about 550 requests a coin "
     "for 3 years)", "from": "2023-11 or earlier (BTC answered at 2023-11-13)",
     "overlap": "52 of 55 active crypto perps", "fees": "not on a public endpoint (account fees need a key)",
     "minimum": "10 USD (`min_order_value`)", "collateral": "USDC on its OP stack rollup",
     "studied": "no: 50 rows a request and the thinnest books; a later collector could add it"},
    {"venue": "Paradex", "kyc": "no", "history": "partly: `funding/data` samples an 8-hour rate every 5 s; an hourly "
     "series needs one request per coin and hour", "from": "2023-11 or earlier",
     "overlap": "43 of 66 perps", "fees": "taker 0, maker 0 in the app; API taker 2 bps (`markets` fee_config)",
     "minimum": "10 USD (`min_notional`)", "collateral": "USDC on its Starknet appchain",
     "studied": "no: no hourly history in a usable number of requests"},
    {"venue": "Drift", "kyc": "no", "history": "no answer: `data.api.drift.trade` does not resolve from the lab and "
     "the public archive bucket lists no key", "from": "n/a", "overlap": "n/a", "fees": "n/a", "minimum": "n/a",
     "collateral": "USDC on Solana", "studied": "no: unreachable"},
    {"venue": "Kraken Futures", "kyc": "yes", "history": "yes (lab: free/perps_all, about the last year per answer)",
     "from": "2025-10 (the endpoint's year, stored since)", "overlap": "(KYC venue, not a candidate)",
     "fees": "taker 5.0, maker 2.0", "minimum": "one contract", "collateral": "custodial",
     "studied": "no: needs KYC"},
]


def us(day: str) -> int:
    return pit.us_of(date.fromisoformat(day))


# ---------------------------------------------------------------- the data

def load_hourly(folder: Path, base_of) -> dict[str, pl.DataFrame]:
    """{base: ts_us, f} of every coin under folder/funding with its listings' base; rows before CUT_US only. Two
    coins on one base (a relisting under a new name): the one with more rows."""
    lst = json.loads((folder / "listings.json").read_text(encoding="utf-8")) if (folder / "listings.json").exists() else {}
    out: dict[str, pl.DataFrame] = {}
    for p in sorted((folder / "funding").glob("*.parquet")):
        df = pl.read_parquet(p, columns=["ts_us", "coin", "funding_rate"])
        if df.is_empty():
            continue
        coin = df["coin"][0]
        base = (lst.get(coin) or {}).get("base") or base_of(coin)
        df = (df.filter((pl.col("ts_us") < CUT_US) & pl.col("funding_rate").is_not_null())
              .select("ts_us", pl.col("funding_rate").alias("f")).unique("ts_us").sort("ts_us"))
        if df.height and (base not in out or df.height > out[base].height):
            out[base] = df.with_columns(pl.lit(coin).alias("coin"))
    return out


def joined(hl: pl.DataFrame, other: pl.DataFrame, lo: int, hi: int) -> pl.DataFrame:
    """ts_us, f_hl, f_o, g of the hours both venues settled in [lo, hi)."""
    return (hl.select("ts_us", pl.col("f").alias("f_hl"))
            .join(other.select("ts_us", pl.col("f").alias("f_o")), on="ts_us", how="inner")
            .filter((pl.col("ts_us") >= lo) & (pl.col("ts_us") < hi))
            .with_columns(g=pl.col("f_o") - pl.col("f_hl")).sort("ts_us"))


# ---------------------------------------------------------------- the measures

def gap_stats(g: np.ndarray) -> dict:
    a = np.abs(g)
    y = YEAR_H * 100
    return {"hours": int(g.size), "mean": float(g.mean()) * y, "mean_abs": float(a.mean()) * y,
            "median_abs": float(np.median(a)) * y, "p90_abs": float(np.quantile(a, 0.9)) * y,
            "pos": float((g > 0).mean())}


def lag1(ts: np.ndarray, x: np.ndarray, step: int) -> tuple[np.ndarray, np.ndarray]:
    """The pairs (x_t, x_t+step) of consecutive steps."""
    ok = np.diff(ts) == step
    return x[:-1][ok], x[1:][ok]


def rho_of(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def half_life(rho: float) -> float:
    """ln(0.5) / ln(rho) steps; under one step for rho <= 0 (0), none for rho >= 1 (inf)."""
    if not np.isfinite(rho):
        return float("nan")
    if rho <= 0:
        return 0.0
    return float("inf") if rho >= 1 else math.log(0.5) / math.log(rho)


def daily(ts: np.ndarray, g: np.ndarray, min_hours: int = 20) -> tuple[np.ndarray, np.ndarray]:
    """UTC days (day numbers) with at least min_hours common hours and their mean gap."""
    d = ts // pit.DAY_US
    u, inv, n = np.unique(d, return_inverse=True, return_counts=True)
    m = np.bincount(inv, weights=g) / n
    return u[n >= min_hours], m[n >= min_hours]


def capture(ts: np.ndarray, g: np.ndarray, lo: int, hi: int, hold: int) -> dict:
    """At every settled hour t of [lo, hi) with g_t != 0 and t + hold inside the window: K_t = sign(g_t) x the sum
    of g over the hold hours after t (a missing hour 0). {t, k, a} with a = |g_t|."""
    n = int((hi - lo) // H_US)
    idx = ((ts - lo) // H_US).astype(np.int64)
    grid = np.zeros(n)
    grid[idx] = g
    cs = np.concatenate([[0.0], np.cumsum(grid)])
    ok = (idx + hold <= n - 1) & (g != 0)
    i = idx[ok]
    k = np.sign(g[ok]) * (cs[i + hold + 1] - cs[i + 1])
    return {"t": ts[ok], "k": k, "a": np.abs(g[ok])}


def cost_bps(venue: str, hs_hl: float, hs_o: float, capital: float, move: float = MOVE_USD) -> float:
    """One round trip of both legs at taker, bps of one leg's notional N = capital."""
    return 2 * (FEES["hyperliquid"] + FEES[venue]) + 2 * (hs_hl + hs_o) + move / capital * 1e4


def boot_mean(day: np.ndarray, x: np.ndarray, n: int = BOOT, seed: int = SEED) -> tuple[float, float, float]:
    """The mean of x and its 90 % interval from resampling the UTC days with replacement."""
    if x.size == 0:
        return float("nan"), float("nan"), float("nan")
    u, inv = np.unique(day, return_inverse=True)
    s, c = np.bincount(inv, weights=x), np.bincount(inv).astype(float)
    rng = np.random.default_rng(seed)
    draw = rng.integers(0, u.size, size=(n, u.size))
    m = s[draw].sum(1) / np.maximum(c[draw].sum(1), 1)
    return float(x.mean()), float(np.quantile(m, 0.05)), float(np.quantile(m, 0.95))


# ---------------------------------------------------------------- the checks

def checks(hl: dict, oth: dict, venue: str) -> list[dict]:
    lo, hi = (us(d) for d in WINDOWS[venue]["val"])
    out = []
    for c in ("BTC", "ETH"):
        if c not in hl or c not in oth:
            out.append({"check": f"sign {c}", "ok": False, "value": "missing"})
            continue
        j = joined(hl[c], oth[c], lo, hi)
        r = rho_of(j["f_hl"].to_numpy(), j["f_o"].to_numpy())
        out.append({"check": f"sign {c}", "ok": bool(r > 0), "value": r})
    if "BTC" in oth:
        f = oth["BTC"].filter((pl.col("ts_us") >= lo) & (pl.col("ts_us") < hi))["f"].abs().median()
        bps = (f or 0) * 1e4
        out.append({"check": "units BTC median |f| bps an hour", "ok": bool(0.01 <= bps <= 10), "value": bps})
    late = max((int(d["ts_us"].max()) for d in list(hl.values()) + list(oth.values())), default=0)
    out.append({"check": "no row after 2026-06-30 23:00", "ok": late < CUT_US, "value": late})
    return out


# ---------------------------------------------------------------- spreads at the run

def hl_top(coin: str) -> tuple[float, float]:
    d = pit.request(pa.HL_API, {"type": "l2Book", "coin": coin}, pause=0.3)
    return float(d["levels"][0][0]["px"]), float(d["levels"][1][0]["px"])


def snapshot(books: dict[str, dict[str, object]], fetchers: dict, rounds: int = SNAPSHOTS,
             gap_s: float = SNAP_GAP_S, sleep=time.sleep, log=print) -> dict[str, dict[str, float]]:
    """{venue: {base: median half spread in bps}} over `rounds` top-of-book snapshots `gap_s` apart. books:
    {venue: {base: the venue's key}}; fetchers: {venue: key -> (bid, ask)}. A failed or crossed book is skipped."""
    seen: dict[str, dict[str, list[float]]] = {v: {} for v in books}
    for r in range(rounds):
        if r:
            sleep(gap_s)
        for v, keys in books.items():
            for b, k in keys.items():
                try:
                    bid, ask = fetchers[v](k)
                except Exception:  # noqa: BLE001 - a missing book takes the venue's 90th percentile
                    continue
                if 0 < bid < ask:
                    seen[v].setdefault(b, []).append((ask - bid) / 2 / ((ask + bid) / 2) * 1e4)
        log(f"  spreads: round {r + 1} of {rounds}")
    return {v: {b: float(np.median(x)) for b, x in s.items()} for v, s in seen.items()}


def live_fetchers() -> dict:
    dget, lget = dx.polite(0.2), dx.polite(1.0)

    def dydx(t):
        d = dget(f"{dx.DYDX_API}/orderbooks/perpetualMarket/{t}")
        return float(d["bids"][0]["price"]), float(d["asks"][0]["price"])

    def lighter(m):
        d = lget(f"{dx.LIGHTER_API}/orderBookOrders?market_id={m}&limit=1")
        return float(d["bids"][0]["price"]), float(d["asks"][0]["price"])

    return {"hyperliquid": hl_top, "dydx": dydx, "lighter": lighter}


def spread_of(spreads: dict, venue: str, base: str) -> tuple[float, bool]:
    """The coin's half spread on the venue, else the venue's 90th percentile (True when filled in)."""
    s = spreads.get(venue) or {}
    if base in s:
        return s[base], False
    return (float(np.quantile(list(s.values()), 0.9)) if s else float("nan")), True


# ---------------------------------------------------------------- the study

def pair(hl: dict, oth: dict, venue: str, spreads: dict) -> dict:
    W = WINDOWS[venue]
    lo, hi = (us(d) for d in W["val"])
    halves = [tuple(us(d) for d in h) for h in W["halves"]]
    coins, rows, gs, pr_a, pr_b, d_a, d_b = [], [], [], [], [], [], []
    caps = {h: [] for h in HOLDS}
    for b in sorted(set(hl) & set(oth)):
        j = joined(hl[b], oth[b], lo, hi)
        if j.height < MIN_HOURS:
            continue
        ts, g = j["ts_us"].to_numpy(), j["g"].to_numpy()
        a, c = lag1(ts, g, H_US)
        dd, dm = daily(ts, g)
        da, db = lag1(dd, dm, 1)
        for acc, val in ((pr_a, a), (pr_b, c), (d_a, da), (d_b, db), (gs, g)):
            acc.append(val)
        rh, rd = rho_of(a, c), rho_of(da, db)
        hs_hl, f_hl = spread_of(spreads, "hyperliquid", b)
        hs_o, f_o = spread_of(spreads, venue, b)
        row = {"coin": b, **gap_stats(g), "rho_h": rh, "hl_h": half_life(rh), "rho_d": rd, "hl_d": half_life(rd),
               "hs_hl": hs_hl, "hs_o": hs_o, "hs_filled": f_hl or f_o}
        for h in HOLDS:
            k = capture(ts, g, lo, hi, h)
            for cap in CAPITAL:
                row[f"share_c{cap}_h{h}"] = float((k["k"] * 1e4 > cost_bps(venue, hs_hl, hs_o, cap)).mean()) \
                    if k["k"].size else float("nan")
            caps[h].append({"coin": b, **k, "hs_hl": hs_hl, "hs_o": hs_o})
        rows.append(row)
        coins.append(b)
    if not coins:
        return {"coins": [], "rows": []}
    G = np.concatenate(gs)
    rh = rho_of(np.concatenate(pr_a), np.concatenate(pr_b))
    rd = rho_of(np.concatenate(d_a), np.concatenate(d_b))
    o = {"coins": coins, "rows": rows, "pooled": gap_stats(G),
         "persistence": {"rho_h": rh, "hl_h": half_life(rh), "rho_d": rd, "hl_d": half_life(rd),
                         "median_hl_h": float(np.nanmedian([r["hl_h"] for r in rows])),
                         "median_hl_d": float(np.nanmedian([r["hl_d"] for r in rows]))},
         "by_half_year": by_half_year(hl, oth, coins, lo, hi), "cells": []}
    if W["is"]:
        ilo, ihi = (us(d) for d in W["is"])
        ig = [joined(hl[b], oth[b], ilo, ihi)["g"].to_numpy() for b in sorted(set(hl) & set(oth))]
        ig = [x for x in ig if x.size]
        o["in_sample"] = gap_stats(np.concatenate(ig)) if ig else None
    for h in HOLDS:
        for cap in CAPITAL:
            o["cells"].append(cell(caps[h], venue, cap, h, halves))
    o["reading"] = {cap: reading([c for c in o["cells"] if c["capital"] == cap]) for cap in CAPITAL}
    return o


def cell(caps: list[dict], venue: str, cap: int, hold: int, halves: list[tuple[int, int]]) -> dict:
    """Measures 5 and 6 for one capital and hold, pooled over coins."""
    t, net, net0, pick = [], [], [], []
    for x in caps:
        cost = cost_bps(venue, x["hs_hl"], x["hs_o"], cap)
        cost0 = cost_bps(venue, x["hs_hl"], x["hs_o"], cap, move=0.0)
        t.append(x["t"])
        net.append(x["k"] * 1e4 - cost)
        net0.append(x["k"] * 1e4 - cost0)
        pick.append(x["a"] * hold * 1e4 > cost)
    t, net, net0, pick = (np.concatenate(v) if v else np.zeros(0) for v in (t, net, net0, pick))
    pick = pick.astype(bool)
    day = t // pit.DAY_US
    m, lo5, hi95 = boot_mean(day[pick], net[pick])
    hv = []
    for a, b in halves:
        w = (t >= a) & (t < b)
        hv.append({"share": float((net[w] > 0).mean()) if w.any() else float("nan"),
                   "picks": int((pick & w).sum()),
                   "pick_mean": float(net[pick & w].mean()) if (pick & w).any() else float("nan")})
    return {"capital": cap, "hold": hold, "hours": int(net.size), "share": float((net > 0).mean()) if net.size else
            float("nan"), "share_m0": float((net0 > 0).mean()) if net0.size else float("nan"),
            "picks": int(pick.sum()), "pick_mean": m, "pick_lo": lo5, "pick_hi": hi95, "halves": hv}


def reading(cells: list[dict]) -> dict:
    """The pre-registered rule over the holds of one capital."""
    best, why = None, []
    for c in cells:
        miss = []
        if not c["share"] >= SHARE_BAR:
            miss.append(f"H {c['hold']}: share {c['share'] * 100:.1f} % under {SHARE_BAR * 100:.0f} %")
        if not c["pick_lo"] > 0:
            miss.append(f"H {c['hold']}: the visible pick's 5th percentile {c['pick_lo']:.1f} bps not above 0"
                        if np.isfinite(c["pick_lo"]) else f"H {c['hold']}: no visible pick")
        if not all(h["pick_mean"] > 0 for h in c["halves"]):
            miss.append(f"H {c['hold']}: the pick's mean not above 0 in both halves")
        if not miss:
            best = c["hold"]
        why += miss
    return {"verdict": "worth a forward look" if best is not None else "not worth it at this size",
            "hold": best, "missing": [] if best is not None else why}


def by_half_year(hl: dict, oth: dict, coins: list[str], lo: int, hi: int) -> list[dict]:
    out = []
    y0 = datetime.fromtimestamp(lo / 1e6, timezone.utc).year
    for y in range(y0, 2027):
        for h in (1, 2):
            a = max(lo, us(f"{y}-{'01' if h == 1 else '07'}-01"))
            b = min(hi, us(f"{y + 1}-01-01" if h == 2 else f"{y}-07-01"))
            if a >= b:
                continue
            g = [joined(hl[c], oth[c], a, b)["g"].to_numpy() for c in coins]
            g = np.concatenate([x for x in g if x.size]) if any(x.size for x in g) else np.zeros(0)
            if g.size:
                out.append({"half": f"{y}H{h}", **gap_stats(g)})
    return out


def overlap(free: Path) -> dict:
    """Live markets of dYdX and Lighter and how many of them Hyperliquid lists live (by base)."""
    hl = json.loads((free / "perps_all" / "hyperliquid" / "listings.json").read_text(encoding="utf-8"))
    live = {e.get("base") or pa.hl_base(c) for c, e in hl.items() if not e.get("delisted")}
    out = {}
    for v in VENUES:
        p = free / v / "listings.json"
        lst = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        mine = {e.get("base") or c for c, e in lst.items() if not e.get("delisted")}
        out[v] = {"live": len(mine), "on_hl": len(mine & live), "hl_live": len(live)}
    return out


def run(register: bool = True, free: Path | None = None, spreads: dict | None = None, fetchers: dict | None = None,
        log=print) -> dict:
    free = free or pit.FREE
    if register:
        metrics.register(TRIALS)                              # before the first number
    hl = load_hourly(free / "perps_all" / "hyperliquid", pa.hl_base)
    oth = {v: load_hourly(free / v, dx.base_of) for v in VENUES}
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "fees": FEES, "move_usd": MOVE_USD,
               "windows": WINDOWS, "overlap": overlap(free), "checks": {}, "pairs": {}}
    for v in VENUES:
        o["checks"][v] = checks(hl, oth[v], v)
        bad = [c for c in o["checks"][v] if not c["ok"]]
        if bad:
            raise SystemExit(f"{v}: check failed, the run stops: {bad}")
    if spreads is None:
        books: dict[str, dict] = {"hyperliquid": {}}
        for v in VENUES:
            lo, hi = (us(d) for d in WINDOWS[v]["val"])
            lst = json.loads((free / v / "listings.json").read_text(encoding="utf-8"))
            key = {(e.get("base") or c): (e["symbol"] if v == "dydx" else e.get("market_id"))
                   for c, e in lst.items() if not e.get("delisted")}
            books[v] = {}
            for b in sorted(set(hl) & set(oth[v])):
                if joined(hl[b], oth[v][b], lo, hi).height >= MIN_HOURS:
                    if b in key:
                        books[v][b] = key[b]
                    books["hyperliquid"].setdefault(b, hl[b]["coin"][0])
        hl_lst = json.loads((free / "perps_all" / "hyperliquid" / "listings.json").read_text(encoding="utf-8"))
        books["hyperliquid"] = {b: c for b, c in books["hyperliquid"].items()
                                if not (hl_lst.get(c) or {}).get("delisted")}
        spreads = snapshot(books, fetchers or live_fetchers(), log=log)
        o["spreads_taken"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    o["spreads"] = spreads
    for v in VENUES:
        o["pairs"][v] = pair(hl, oth[v], v, spreads)
        log(f"{v}: {len(o['pairs'][v]['coins'])} coins")
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# Funding gaps between Hyperliquid and two no-KYC perp DEXes (dYdX v4, Lighter)

Pre-registered in `results/dex_funding_gap_prereg.md` (committed first). Code: `lab.experiments.dex_funding_gap`,
data `lab.collect.dex_funding`, tests `tests/test_dex_funding_gap.py` and `tests/test_dex_funding.py`. The tables
below the marker are generated.
"""


def _n(v, f: str = ".1f") -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "inf" if v == float("inf") else "n/a"
    return format(v, f)


def _p(v) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v * 100:.1f} %"


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; rows before 2026-07-01 00:00 only, the lockbox not read. "
          f"Fees taker a side: Hyperliquid {o['fees']['hyperliquid']}, dYdX {o['fees']['dydx']}, Lighter "
          f"{o['fees']['lighter']} bps; {o['move_usd']:.0f} USD per collateral move, one a round trip; N = C per leg. "
          f"Spreads: {SNAPSHOTS} top-of-book snapshots {SNAP_GAP_S // 60} minutes apart"
          + (f", taken {o['spreads_taken']}" if o.get("spreads_taken") else " (saved)")
          + f". Trials: {', '.join(o['trials'])} (counted only); pool {o['pool']:,}.\n"]
    md.append("## The venues (2026-12-01)\n")
    inv = []
    for r in INVENTORY:
        r = dict(r)
        key = {"dYdX v4": "dydx", "Lighter": "lighter"}.get(r["venue"])
        if key:
            ov = o["overlap"][key]
            r["overlap"] = f"{ov['on_hl']} of {ov['live']} live perps (Hyperliquid lists {ov['hl_live']})"
        inv.append(r)
    md.append(dc.table(inv, ["venue", "kyc", "history", "from", "overlap", "fees", "minimum", "collateral",
                             "studied"]))
    md.append("\nFees in bps of the notional a side. Overlap: bases listed live on both, Lighter's 1000PEPE is PEPE, "
              "Hyperliquid's kPEPE is PEPE.\n")
    md.append("## Checks\n")
    md.append(dc.table([{"pair": NAMES[v], "check": c["check"], "value": _n(c["value"], ".3f")
                         if isinstance(c["value"], float) else c["value"], "ok": c["ok"]}
                        for v, cs in o["checks"].items() for c in cs], ["pair", "check", "value", "ok"]))
    for v, x in o["pairs"].items():
        W = o["windows"][v]
        md.append(f"\n## {NAMES[v]} against Hyperliquid\n")
        if not x["coins"]:
            md.append("No coin with enough common hours.\n")
            continue
        p, q = x["pooled"], x["persistence"]
        md.append(f"Validation {W['val'][0]} to {W['val'][1]} (end exclusive), {len(x['coins'])} coins with at least "
                  f"{MIN_HOURS} common hours, {p['hours']:,} coin-hours. g = f_{v} - f_HL, % a year.\n")
        md.append(f"- Pooled gap: mean {p['mean']:+.1f} %, mean |g| {p['mean_abs']:.1f} %, median |g| "
                  f"{p['median_abs']:.1f} %, 90th percentile |g| {p['p90_abs']:.1f} %, {p['pos'] * 100:.0f} % of hours "
                  f"with the {NAMES[v]} longs paying more.")
        md.append(f"- Persistence: hourly lag-1 rho {_n(q['rho_h'], '.2f')} pooled (half-life {_n(q['hl_h'])} h; "
                  f"median over coins {_n(q['median_hl_h'])} h); daily mean gap rho {_n(q['rho_d'], '.2f')} "
                  f"(half-life {_n(q['hl_d'])} days; median over coins {_n(q['median_hl_d'])} days).")
        if x.get("in_sample"):
            s = x["in_sample"]
            md.append(f"- In sample {W['is'][0]} to {W['is'][1]} (shown, not judged): mean {s['mean']:+.1f} %, mean "
                      f"|g| {s['mean_abs']:.1f} %, {s['hours']:,} coin-hours.")
        md.append("\nBy half year (all studied coins):\n")
        md.append(dc.table([{"half": h["half"], "coin-hours": h["hours"], "mean": _n(h["mean"]),
                             "mean |g|": _n(h["mean_abs"]), "median |g|": _n(h["median_abs"]),
                             "p90 |g|": _n(h["p90_abs"])} for h in x["by_half_year"]],
                           ["half", "coin-hours", "mean", "mean |g|", "median |g|", "p90 |g|"]))
        md.append("\nCapture against the round trip (share: coin-hours with K_t(H) above the cost; pick: the hours "
                  "whose known gap pays the cost over H if it stays, mean net bps of N with its day bootstrap 90 % "
                  "interval; halves as registered):\n")
        md.append(dc.table([{"C": f"{c['capital']} USD", "H": c["hold"], "coin-hours": c["hours"],
                             "share": _p(c["share"]), "share, no move": _p(c["share_m0"]), "picks": c["picks"],
                             "pick net [90 %]": f"{_n(c['pick_mean'])} [{_n(c['pick_lo'])}, {_n(c['pick_hi'])}]",
                             "half 1 share / pick": f"{_p(c['halves'][0]['share'])} / {_n(c['halves'][0]['pick_mean'])}",
                             "half 2 share / pick": f"{_p(c['halves'][1]['share'])} / {_n(c['halves'][1]['pick_mean'])}"}
                            for c in x["cells"]],
                           ["C", "H", "coin-hours", "share", "share, no move", "picks", "pick net [90 %]",
                            "half 1 share / pick", "half 2 share / pick"]))
        md.append("")
        for cap, r in x["reading"].items():
            md.append(f"- **{cap} USD: {r['verdict']}**" + (f" (H {r['hold']})." if r["hold"] else
                                                          ": " + "; ".join(r["missing"]) + "."))
        md.append("\nPer coin (validation; % a year; half spreads in bps, * the venue's 90th percentile filled in; "
                  "shares at 100 USD):\n")
        md.append(dc.table([{"coin": r["coin"], "hours": r["hours"], "mean": _n(r["mean"]),
                             "mean |g|": _n(r["mean_abs"]), "p90 |g|": _n(r["p90_abs"]),
                             "half-life h": _n(r["hl_h"]), "half-life d": _n(r["hl_d"]),
                             "half spread HL / other": f"{_n(r['hs_hl'], '.2f')} / {_n(r['hs_o'], '.2f')}"
                                                        + ("*" if r["hs_filled"] else ""),
                             "share H 24": _p(r["share_c100_h24"]), "share H 168": _p(r["share_c100_h168"])}
                            for r in sorted(x["rows"], key=lambda r: -r["mean_abs"])],
                           ["coin", "hours", "mean", "mean |g|", "p90 |g|", "half-life h", "half-life d",
                            "half spread HL / other", "share H 24", "share H 168"]))
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads((rep / "latest.json").read_text(encoding="utf-8"))), HEAD)
        return 0
    spreads = None
    if "--spreads" in argv:
        spreads = json.loads(Path(argv[argv.index("--spreads") + 1]).read_text(encoding="utf-8"))["spreads"]
    o = run("--no-register" not in argv, spreads=spreads)
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
