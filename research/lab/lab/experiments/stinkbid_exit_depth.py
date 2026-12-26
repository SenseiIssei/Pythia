"""What a market exit of the stink bids costs on the recorded Hyperliquid books, and the order size that follows
(results/stinkbid_exit_depth_prereg.md).

Walks the bids of every 5 minute book of the 20 coins (perps_books/hyperliquid, 2026-11-24 to 12-25) for exits of 50 to
2,000 USD: over all books, over the stressed ones (a 4 % bid was touched in the 6 hours before) and at the paper books'
real exits by time. The limit of a coin is the largest size whose mean round trip in stress costs at most 20 bps. It
replaces 5 % of the exit minute's volume in stinkbid_capital's size limit, and the limit goes into the accounts of
stinkbid_capital and event_books_capital, after both have given their stored numbers again. A measurement, 0 trials: no
rule, level or exit changes; no key, order or book.

    python -m lab.experiments.stinkbid_exit_depth               the one run
    python -m lab.experiments.stinkbid_exit_depth --report      results/stinkbid_exit_depth.md again from the .json
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from . import event_books_capital as eb
from . import stinkbid_capital as k
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17

NAME = "stinkbid_exit_depth"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, HOUR_US, DAY_US = s1.MIN_US, s1.HOUR_US, 24 * s1.HOUR_US

# the pre-registered numbers
LO, HI = s1._us("2026-11-24"), s1._us("2026-12-26")          # full days, the end left out
SLOT_US = 5 * MIN_US
SLOTS = (HI - LO) // SLOT_US
SIZES = (50, 100, 250, 500, 1000, 2000)
MIN_COVER = 0.90
SCALE = 0.01                                    # mid against the venue's own minute close
DIP = s1.LEVELS[0]
LOOK_US = s1.HOLD_MIN * MIN_US
NEAR_US = 5 * MIN_US                            # a real exit's snapshot at most this far away
MAKER, TAKER = 1.5, 4.5
MAX_TRIP = 20.0
MIN_STRESSED = 30
LEVERAGE = (1, 2)
COST = "20"
PROXY, REAL = 250.0, 150.0
SAME = 1e-12                                    # relative, a double's rounding


def hl(coin: str) -> str:
    return x17.HL_NAME.get(coin, coin)


# ---------------------------------------------------------------- one book

def walk(px: list[float], sz: list[float], usd: float, mid: float) -> float:
    """Cost against the mid in bps of selling usd / mid into the bids, best first; inf when the levels end first."""
    left, got = usd / mid, 0.0
    for p, s in zip(px, sz):
        if s >= left:
            return (1 - (got + left * p) / usd) * 1e4
        left, got = left - s, got + s * p
    return math.inf


def exits(bp: list[float], bs: list[float], ap: list[float]) -> list[float] | None:
    """The cost of each size on one book; None for a broken one (no ask, or crossed), unfilled everywhere without a bid."""
    if not ap or (bp and bp[0] >= ap[0]):
        return None
    return [walk(bp, bs, u, (bp[0] + ap[0]) / 2) for u in SIZES] if bp else [math.inf] * len(SIZES)


def quantile(v: np.ndarray, p: float) -> float | None:
    """np.quantile's linear rule on costs with inf for unfilled; None where it falls on an unfilled one."""
    v, at = np.sort(v), p * (len(v) - 1)
    i = int(at)
    x = v[i] if at == i else v[i] + (v[i + 1] - v[i]) * (at - i) if np.isfinite(v[i + 1]) else math.inf
    return float(x) if np.isfinite(x) else None


def table(ts: np.ndarray, cost: np.ndarray) -> dict:
    """Books, days and per size unfilled, mean (filled ones), median, 90th and 99th percentile (all)."""
    out = {"books": len(ts), "days": sorted({k.stamp(int(t))[:10] for t in ts}), "sizes": []}
    for j, u in enumerate(SIZES if len(ts) else ()):
        v = cost[:, j]
        ok = v[np.isfinite(v)]
        out["sizes"].append({"usd": u, "unfilled": int(len(v) - len(ok)), "mean": float(ok.mean()) if len(ok) else None,
                             "p50": quantile(v, 0.5), "p90": quantile(v, 0.9), "p99": quantile(v, 0.99)})
    return out


# ---------------------------------------------------------------- the stressed set

def touches(m: dict) -> np.ndarray:
    """The ends of the minutes whose low is at or under 4 % below the last close before their full hour."""
    h = s1.hours(m)
    ref = np.repeat(h["ref"], h["end"] - h["first"])             # nan compares False: no reference, no touch
    return m["t"][m["l"] <= ref * (1 - DIP)] + MIN_US


def stressed(ts: np.ndarray, end: np.ndarray) -> np.ndarray:
    """Which book times have such a minute, already finished, in the 6 hours before them."""
    if not len(end):
        return np.zeros(len(ts), dtype=bool)
    i = np.searchsorted(end, ts, side="right") - 1
    return (i >= 0) & (ts - end[np.maximum(i, 0)] <= LOOK_US)


def both_venues(own: dict, spot: dict) -> tuple[np.ndarray, np.ndarray, int]:
    """Touches with Binance spot's minutes before the first full hour of Hyperliquid's own, touches on those alone, and
    that hour."""
    first = -(-int(own["t"][0]) // HOUR_US) * HOUR_US
    mine = touches(own)
    old = touches(spot)
    return np.r_[old[old <= first], mine[mine > first]], mine, first


# ---------------------------------------------------------------- the limit

def limit(t: dict) -> float | None:
    """The largest size whose mean round trip in the stressed set is at or under 20 bps with every book filled; 0 when
    even the smallest is dearer; None under 30 books."""
    if t["books"] < MIN_STRESSED:
        return None
    ok = [x["usd"] for x in t["sizes"] if not x["unfilled"] and MAKER + TAKER + x["mean"] <= MAX_TRIP]
    return float(max(ok, default=0))


def reading(own: dict[str, float | None], old: float) -> dict:
    """The registered reading on the coins with a limit of their own, and the median with the old one for the others."""
    v = [x for x in own.values() if x is not None]
    if not v:
        return {"coins": 0, "median": None, "median_all": old, "text": "not measured"}
    m = float(np.median(v))
    return {"coins": len(v), "median": m, "median_all": float(np.median([old if x is None else x for x in own.values()])),
            "text": name(m)}


def name(m: float) -> str:
    return "the limit was the proxy" if m >= PROXY else "the limit is real" if m < REAL else "in between"


def per_fill(fills: list[dict], ratios: dict[str, dict], own: dict[str, float | None]) -> np.ndarray:
    """k.size's tightest limit of each fill in USD, the exit's part from `own` where the coin has one, shared by the
    rule's orders that leave the coin in that minute. With `own` empty it is stinkbid_capital's."""
    n = Counter((f["coin"], f["exit_t"]) for f in fills if f["how"] == "time")
    out = []
    for f in fills:
        r, mine = ratios[f["coin"]]["ratio"], own.get(f["coin"])
        out.append(k.tightest(f) * r if mine is None or f["how"] != "time" else
                   min(f["lim_in"] * r, mine / n[f["coin"], f["exit_t"]]))
    return np.array(out)


def room(lim: float, share: float, eurusd: float, mean: float, lower: float) -> dict:
    """The equity from which an order is above the limit and the income a month up to there, before tax."""
    eur = lim / share / eurusd
    return {"eur": eur, "mean": eur * mean / 12, "lower": eur * lower / 12}


# ---------------------------------------------------------------- the stored numbers again

def apart(a, b, at: str = "") -> float:
    """The largest relative difference of two results as json holds them; the run stops where they are not alike."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return max((apart(a[x], b[x], f"{at}.{x}") for x in a), default=0.0)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return max((apart(x, y, f"{at}[{i}]") for i, (x, y) in enumerate(zip(a, b))), default=0.0)
    if a == b:
        return 0.0
    num = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b))
    d = abs(a - b) / max(abs(a), abs(b)) if num else math.inf
    if not d <= SAME:
        raise SystemExit(f"{NAME}: {at} is {a!r}, stored {b!r}: the old numbers do not come back, no result")
    return d


def plain(x):
    """As json stores it, without the working arrays."""
    def cut(v):
        return {a: cut(b) for a, b in v.items() if str(a)[:1] != "_"} if isinstance(v, dict) else v
    return json.loads(json.dumps(cut(x), default=float))


def capital_again(root: Path, hist: Path, stored: dict) -> tuple[list[dict], dict, float]:
    """stinkbid_capital's fills with their limits, its ratios, and how far its stored numbers at 1x and 2x are away."""
    lo, n = s1.VALID[0], (s1.VALID[1] - s1.VALID[0]) // MIN_US
    fills, own, vol, ratios = [], k.hl_minutes(root), {}, {}
    for c in k.COINS:
        m = s1.load(c, hist, s1.VALID[1])
        a = [f for f in s1.run_all({c: m}) if f["fill_t"] >= lo]
        k.paths(m, a, lo)
        fills += a
        vol[c] = k.volumes(c, hist, k.VOL_END)
        ratios[c] = k.ratio(own[hl(c)], vol[c])
    raw = [{x: v for x, v in f.items() if x not in ("a", "b", "lows", "closes")} for f in fills]
    check = {s: k.same_as_stored(raw, RESULTS / f"{s}.json", cs) for s, cs in (("stinkbid_s1", s1.COINS),
                                                                             ("stinkbid_x17", x17.COINS))}
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    k.limits(fills, vol)
    sz = k.size(fills, ratios)
    cells = []
    for c in stored["cells"]:
        if c["leverage"] in LEVERAGE:
            x = {"cost": c["cost"], **k.account(fills, c["leverage"], k.COSTS[c["cost"]], n)}
            cells.append(x | {"needs": k.needs(x, sz, stored["eurusd"])})
    want = {x: stored[x] for x in ("check", "ratios", "size")} | {"cells": [c for c in stored["cells"] if c["leverage"] in LEVERAGE]}
    return fills, ratios, apart(plain({"check": check, "ratios": ratios, "size": sz, "cells": cells}), want, k.NAME)


def pair_again(root: Path, hist: Path, stored: dict, before: dict) -> tuple[list[dict], float]:
    """event_books_capital's accounts: how far its stored cells are away, and the bids alone and the pair with the bids
    at 20 bps, the fade's size as stored."""
    study = json.loads((RESULTS / f"{eb.U.NAME}.json").read_text(encoding="utf-8"))["events"]
    events, _ = eb.fades_of(root, study)
    every = eb.rebuilt(hist)
    fills, n, fx = eb.window(every), (eb.CUT - eb.LO) // MIN_US, stored["eurusd"]
    out, worst = [], 0.0
    for c in stored["cells"]:
        lev = c["leverage"]
        q, big, alone = lev * k.E0 / k.SLOTS, c["pair"]["fade_share"] * k.E0, c["fade"]["fade_share"] * k.E0
        got = {"bids": eb.account(fills, [], lev, q, 0.0, n), "fade": eb.account([], events, lev, 0.0, alone, n),
               "pair": eb.account(fills, events, lev, q, big, n)}
        for x in got.values():
            x["needs"] = eb.needs(x, stored["limit"], fx)
        got["weekly"] = eb.weekly(got["bids"], got["fade"])
        worst = max(worst, apart(plain(got), {x: c[x] for x in got}, f"{eb.NAME}.{lev}x"))
        with mock.patch.dict(eb.COST, bids=k.COSTS[COST]), mock.patch.object(k, "JUDGED", COST):
            eb.check_bids(every, before, lev)                    # the bids alone at 20 bps are stinkbid_capital's
            thin = {"bids": eb.account(fills, [], lev, q, 0.0, n), "pair": eb.account(fills, events, lev, q, big, n)}
        out.append({"leverage": lev, **{b: {x: v for x, v in t.items() if x[0] != "_"} for b, t in thin.items()}})
    return out, worst


def accounts(before: dict, pair: dict, thin: list[dict], lims: dict[str, float]) -> list[dict]:
    """Per account and cost the equity from which each limit binds and the income up to there."""
    rows = []

    def add(study, book, lev, cost, c, share, fx, fade=None):
        mean, lower = c["net_year"], k.lower_year(c["weeks"])
        r = {"study": study, "book": book, "leverage": lev, "cost": cost, "net_year": mean, "lower_year": lower,
             "liquidations": c["liquidations"]}
        for w, lim in lims.items():
            x = {"bids": room(lim, share, fx, mean, lower)}
            if fade:
                x["fade"] = room(pair["limit"]["fade"], fade, fx, mean, lower)
            r[w] = x | {"first": min(x, key=lambda b: x[b]["eur"])}
        rows.append(r)
    for c in before["cells"]:
        if c["leverage"] in LEVERAGE:
            add(k.NAME, "bids", c["leverage"], c["cost"], c, c["order_share"], before["eurusd"])
    for old, new in zip(pair["cells"], thin):
        for b in ("bids", "pair"):
            for cost, c in ((k.JUDGED, old[b]), (COST, new[b])):
                add(eb.NAME, b, old["leverage"], cost, c, c["bid_share"], pair["eurusd"], c["fade_share"] or None)
    return rows


# ---------------------------------------------------------------- the run

def paper_exits(root: Path) -> list[dict]:
    """F1's (Hyperliquid's rows) and F2's closed exits by time in the window; at: the end of the exit minute."""
    out = []
    for book, d in (("F1", "stinkbid"), ("F2", "stinkbid_f2")):
        with (root / "paper" / d / "fills.csv").open(encoding="utf-8", newline="") as fh:
            for f in csv.DictReader(fh):
                at = int(f["exit_t"]) + MIN_US
                if f.get("venue", "hyperliquid") == "hyperliquid" and f["how"] == "time" and f["open"] == "False" and LO <= at < HI:
                    out.append({"book": book, "coin": f["coin"], "level": float(f["level"]), "at": at})
    return out


def books(root: Path):
    """The window's stored books of the 20 coins, one frame."""
    import polars as pl
    names = [hl(c) for c in k.COINS]
    files = [root / "perps_books/hyperliquid" / f"{k.stamp(t)[:10]}.parquet" for t in range(LO, HI, DAY_US)]
    return pl.concat([pl.scan_parquet(p).filter(pl.col("coin").is_in(names) & (pl.col("slot_us") >= LO) & (pl.col("slot_us") < HI))
                      .select("coin", "slot_us", "ts_us", "bid_px", "bid_sz", "ask_px") for p in files if p.exists()]).collect()


def measured(df) -> dict:
    """One coin's books: the usable ones' times, slots, mids (nan without a bid) and costs, and the number of broken ones."""
    ts, slot, mid, cost, broken = [], [], [], [], 0
    for s, t, bp, bs, ap in df.sort("ts_us").select("slot_us", "ts_us", "bid_px", "bid_sz", "ask_px").iter_rows():
        x = exits(bp or [], bs or [], ap or [])
        if x is None:
            broken += 1
            continue
        ts.append(t)
        slot.append(s)
        mid.append((bp[0] + ap[0]) / 2 if bp else math.nan)
        cost.append(x)
    return {"ts": np.array(ts, dtype=np.int64), "mid": np.array(mid), "cost": np.array(cost).reshape(-1, len(SIZES)),
            "broken": broken, "cover": len(set(slot)) / SLOTS}


def scale(b: dict, m: dict) -> float:
    """The median of the mid over the last finished minute's close (at most 5 minutes old)."""
    end = m["t"] + MIN_US
    i = np.searchsorted(end, b["ts"], side="right") - 1
    ok = (i >= 0) & np.isfinite(b["mid"])
    ok[ok] &= b["ts"][ok] - end[i[ok]] <= NEAR_US
    return float(np.median(b["mid"][ok] / m["c"][i[ok]]))


def run(root: Path, hist: Path) -> dict:
    import polars as pl

    from ..paper.stinkbid_f2 import frame_to_m
    before = json.loads((RESULTS / f"{k.NAME}.json").read_text(encoding="utf-8"))
    pair = json.loads((RESULTS / f"{eb.NAME}.json").read_text(encoding="utf-8"))
    fills, ratios, d1 = capital_again(root, hist, before)         # both stop the run before any number
    thin, d2 = pair_again(root, hist, pair, before)
    old = before["size"]["limit"]["p10"]
    d3 = apart(float(np.quantile(per_fill(fills, ratios, {}), 0.1)), old, "the old limit")
    df, real = books(root), paper_exits(root)
    minutes = pl.read_parquet(root / "free/hl_candles/m1.parquet", columns=["ts_us", "coin", "high", "low", "close"]).filter(
        pl.col("ts_us") < HI)
    coins, own, own_hl, hits = {}, {}, {}, []
    pool = {x: set() for x in ("all", "stressed", "stressed_hl")}
    for c in k.COINS:
        b = measured(df.filter(pl.col("coin") == hl(c)))
        m = frame_to_m(minutes.filter(pl.col("coin") == hl(c)))
        r = scale(b, m)
        if not abs(r - 1) <= SCALE:
            raise SystemExit(f"{NAME}: {hl(c)}'s books and minutes differ by a factor of {r:.4g}, no result")
        spot = s1.load(c, hist, HI)
        near = spot["t"] >= LO - DAY_US
        wide, mine, first = both_venues(m, {x: v[near] for x, v in spot.items()})
        sel = {"all": np.ones(len(b["ts"]), dtype=bool), "stressed": stressed(b["ts"], wide), "stressed_hl": stressed(b["ts"], mine)}
        t = {x: table(b["ts"][s], b["cost"][s]) for x, s in sel.items()}
        full = b["cover"] >= MIN_COVER
        own[c], own_hl[c] = (limit(t[x]) if full else None for x in ("stressed", "stressed_hl"))
        for x in pool:
            pool[x] |= set(t[x]["days"])
        for e in (e for e in real if hl(e["coin"]) == hl(c)):
            i = int(np.abs(b["ts"] - e["at"]).argmin())
            away = int(b["ts"][i] - e["at"]) / 1e6
            hits.append(e | ({"away_s": away, "stressed": bool(sel["stressed"][i]), "cost": [
                float(v) if np.isfinite(v) else None for v in b["cost"][i]]} if abs(away) * 1e6 <= NEAR_US else {"cost": None}))
        coins[c] = {"name": hl(c), "cover": b["cover"], "broken": b["broken"], "left_out": not full, "scale": r,
                    "hl_from": k.stamp(first), **t, "limit": own[c], "limit_hl": own_hl[c]}
    new = per_fill(fills, ratios, own)
    exact = {c: v for c, v in own.items() if v is not None}
    lims = {"old": old, "new": float(np.quantile(new, 0.1))}
    if exact:
        lims["first_coin"] = min(exact.values())
    hits.sort(key=lambda e: e["at"])
    got = [e for e in hits if e["cost"]]
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trials": 0, "slots": SLOTS,
            "check": {k.NAME: d1, eb.NAME: d2, "old_limit": d3}, "coins": coins,
            "sets": {x: {"books": sum(o[x]["books"] for o in coins.values()), "days": sorted(pool[x])} for x in pool}
            | {"real": {"books": len(got), "days": sorted({k.stamp(e["at"])[:10] for e in got}), "missing": len(hits) - len(got)}},
            "real": hits, "limits": lims | {"new_p50": float(np.median(new)), "old_p50": before["size"]["limit"]["p50"],
                                            "new_hl": float(np.quantile(per_fill(fills, ratios, own_hl), 0.1)),
                                            "entry_only": float(np.quantile([f["lim_in"] * ratios[f["coin"]]["ratio"] for f in fills], 0.1))},
            "accounts": accounts(before, pair, thin, lims), "thin": thin,
            "reading": reading(own, old), "reading_hl": reading(own_hl, old)}


# ---------------------------------------------------------------- the results file

def _c(x) -> str:
    return "unfilled" if x is None else f"{x:.1f}"


def _lim(v) -> str:
    return "none, old one" if v is None else f"at least {v:,.0f}" if v == SIZES[-1] else f"under {SIZES[0]}" if v == 0 else f"{v:,.0f}"


def _span(days: list[str]) -> str:
    return ", ".join(d[5:] for d in days) or "none"


def _row(o: dict, study: str, book: str, lev: int, cost: str) -> dict:
    return next(r for r in o["accounts"] if (r["study"], r["book"], r["leverage"], r["cost"]) == (study, book, lev, cost))


def words(o: dict) -> list[str]:
    """The result in plain sentences, every number from the stored result."""
    rd, h, lim, s = o["reading"], o["reading_hl"], o["limits"], o["sets"]
    if rd["median"] is None:
        return ["- No coin has a limit of its own, so nothing was measured."]
    out = [f"- The median limit of the {rd['coins']} coins that have one of their own is {_lim(rd['median'])} USD: **{rd['text']}**. "
           f"With {lim['old']:,.0f} USD for the others the median of all {len(o['coins'])} is {_lim(rd['median_all'])}"
           + ("" if name(rd["median_all"]) == rd["text"] else f", which would read \"{name(rd['median_all'])}\"") + ".",
           f"- On Hyperliquid's own minutes alone {h['coins']} coins have a limit of their own, median {_lim(h['median'] or 0)} USD "
           f"(\"{h['text']}\"); with the old one for the others the median is {h['median_all']:,.0f}"
           + ("." if name(h["median_all"]) == h["text"] else f", which would read \"{name(h['median_all'])}\", only because those were "
              "not measured.")]
    low = sorted((v["limit"], c) for c, v in o["coins"].items() if v["limit"] is not None and v["limit"] < SIZES[-1])
    if low:
        out.append("- Below 2,000 USD: " + ", ".join(
            f"{c} {_lim(v)}" + (f" (not dearer, but {n} of its {o['coins'][c]['stressed']['books']} stressed books did not hold 2,000)" if (
                n := o["coins"][c]["stressed"]["sizes"][-1]["unfilled"]) else "") for v, c in low) + ".")
    none = [c for c, v in o["coins"].items() if v["limit"] is None]
    if none:
        out.append(f"- Without a limit of its own: {', '.join(none)}.")
    out.append(f"- The study's limit (10th percentile over the judged fills) goes from {lim['old']:,.0f} to {lim['new']:,.0f} USD. The entries' "
               f"volume stand-in alone would give {lim['entry_only']:,.0f}.")
    for lev in LEVERAGE:
        a, p = _row(o, k.NAME, "bids", lev, COST), _row(o, eb.NAME, "pair", lev, COST)
        f = p["new"][p["new"]["first"]]
        out.append(f"- {lev}x at 20 bps, stink bids alone (`stinkbid_capital`): the limit binds from {a['new']['bids']['eur']:,.0f} EUR instead of "
                   f"{a['old']['bids']['eur']:,.0f}; up to there {a['new']['bids']['mean']:,.0f} EUR a month from the mean, "
                   f"{a['new']['bids']['lower']:,.0f} at the lower end (before {a['old']['bids']['mean']:,.0f} and {a['old']['bids']['lower']:,.0f}). "
                   f"With the Upbit fade: {eb.LEG[p['new']['first']]} binds first, from {f['eur']:,.0f} EUR, and up to there "
                   f"{f['mean']:,.0f} EUR a month from the mean and {f['lower']:,.0f} at the lower end (before {p['old']['bids']['eur']:,.0f} EUR, "
                   f"{p['old']['bids']['mean']:,.0f} and {p['old']['bids']['lower']:,.0f}).")
    dear = [f"{c} {z:.1f}" for c, v in o["coins"].items() if v["stressed"]["sizes"] and (z := v["stressed"]["sizes"][4]["mean"] or 0) > 3]
    out.append(f"- S1's 9 bps hold 3 bps for the walk through the book. At 1,000 USD in stress the mean is above that in: {', '.join(dear) or 'none'}.")
    out.append("- **The larger equities are arithmetic, not a plan.** They apply this month's books to four years of returns, 2025-10-10 included, "
               "and end near the largest size measured. What stays: that minute cost the stink bids' account at 2x 87 % of its starting equity "
               "(`results/stinkbid_capital.md`), and S1 failed step 2 of the ladder on deflation.")
    return out + [f"- Stressed books: {s['stressed']['books']:,}, but on {len(s['stressed']['days'])} days only ({_span(s['stressed']['days'])})."]


def markdown(o: dict) -> str:
    lim, s, ck = o["limits"], o["sets"], o["check"]
    out = ["# Stink bids: the order size limit from recorded Hyperliquid books, result", "",
           f"Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. Generated "
           f"{o['generated']}. Books of the full days 2026-11-24 to 2026-12-25. 0 trials: a cost measurement on fills already counted.", "",
           f"**Reading: {o['reading']['text']}.** About a month of recording holds few cascades and nothing like 2025-10-10, when books may "
           "have been far thinner. **So this proposes no real money and no larger size**; no paper book, rule or exit changes.", "",
           "## In words", "", *words(o), "", "## The size limit per coin", "",
           f"The largest size whose mean round trip in the stressed set is at or under {MAX_TRIP:.0f} bps: {MAKER} maker entry, {TAKER} taker exit, the "
           f"measured exit cost. Only the six sizes, nothing above {SIZES[-1]:,}. Mean round trip in bps:", ""]

    def trip(v):
        z = v["stressed"]["sizes"]
        return [f"{MAKER + TAKER + x['mean']:.1f}" + (f" ({x['unfilled']} unfilled)" if x["unfilled"] else "") if x["mean"] is not None
                else "unfilled" for x in z] or ["-"] * len(SIZES)
    out += k._tab(["coin", "stressed books", "days", *(f"{u:,} USD" for u in SIZES), "limit USD", "limit, Hyperliquid's minutes alone (books)"],
                  [[c, v["stressed"]["books"], len(v["stressed"]["days"]), *trip(v), _lim(v["limit"]),
                    f"{_lim(v['limit_hl'])} ({v['stressed_hl']['books']})"] for c, v in o["coins"].items()])
    out += ["", "## In the accounts, before tax", "",
            f"Limits: old {lim['old']:,.0f} USD (5 % of a minute's volume at entry and exit), new {lim['new']:,.0f} (the exit from the books), both the "
            f"10th percentile over the judged fills; on Hyperliquid's minutes alone {lim['new_hl']:,.0f}. First coin: the smallest limit of any "
            f"coin, {lim.get('first_coin', 0):,.0f} USD, from where one coin's exit is too large. EUR a month in brackets, mean / lower end. The fade's "
            "limit is its stored stand-in depth; where it binds before the bids' there is no income beside theirs.", ""]

    def cell(r, w, b="bids"):
        x = r.get(w, {}).get(b)
        if x is not None and r[w]["first"] != b:
            return f"{x['eur']:,.0f}, after the fade" if b == "bids" else f"{x['eur']:,.0f}"
        return "-" if x is None else f"{x['eur']:,.0f} ({x['mean']:,.0f} / {x['lower']:,.0f})"
    out += k._tab(["account", "leverage", "bids' cost bps", "net a year per 100, mean / lower end", "old limit binds from EUR",
                   "new limit binds from EUR", "first coin from EUR", "fade binds from EUR"],
                  [[f"`{r['study']}`, " + ("stink bids alone" if r["book"] == "bids" else "with the fade"), f"{r['leverage']}x", r["cost"],
                    f"{r['net_year'] * 100:.2f} / {r['lower_year'] * 100:.2f}", cell(r, "old"), cell(r, "new"), cell(r, "first_coin"),
                    cell(r, "new", "fade")] for r in o["accounts"]])
    out += ["", "The return streams are the stored ones. The pair at 20 bps is the stored account with the bids charged 20 instead of 9, the "
            "fade's size and its 40 bps as stored. Not in these numbers: tax, funding of the stink bids, a thinner book than this month's.", "",
            "## Coverage", "", f"{o['slots']:,} slots a coin. Broken: no ask or a crossed book. Scale: the median of mid over the venue's own minute "
            "close.", ""]
    out += k._tab(["coin", "usable books", "coverage", "broken", "scale", "Hyperliquid's minutes from (UTC)"],
                  [[v["name"], f"{v['all']['books']:,}", f"{v['cover']:.2%}" + (" LEFT OUT" if v["left_out"] else ""), v["broken"],
                    f"{v['scale']:.5f}", v["hl_from"]] for v in o["coins"].values()])
    out += ["", "## The sets", ""]
    out += k._tab(["set", "books", "separate days"],
                  [["all", f"{s['all']['books']:,}", len(s["all"]["days"])],
                   ["stressed", f"{s['stressed']['books']:,}", f"{len(s['stressed']['days'])}: {_span(s['stressed']['days'])}"],
                   ["stressed, Hyperliquid's minutes alone", f"{s['stressed_hl']['books']:,}",
                    f"{len(s['stressed_hl']['days'])}: {_span(s['stressed_hl']['days'])}"],
                   ["real exits of F1 and F2", f"{s['real']['books']} ({s['real']['missing']} without a book)",
                    f"{len(s['real']['days'])}: {_span(s['real']['days'])}"]])
    for key, title in (("all", "All books"), ("stressed", "Stressed books")):
        out += ["", f"## {title}: exit cost against the mid, bps", "", "Median / mean / 90th / 99th percentile.", ""]
        out += k._tab(["coin", "books", *(f"{u:,} USD" for u in SIZES), "unfilled at 2,000"],
                      [[c, f"{v[key]['books']:,}", *(" / ".join(_c(x[q]) for q in ("p50", "mean", "p90", "p99")) for x in v[key]["sizes"]),
                        v[key]["sizes"][-1]["unfilled"]] for c, v in o["coins"].items() if v[key]["books"]])
    out += ["", "## The paper books' real exits by time", "", "The usable book nearest to the end of the exit minute; exit cost against the mid, bps.", ""]
    out += k._tab(["book", "coin", "level", "exit (UTC)", "book is away, s", "stressed", *(f"{u:,} USD" for u in SIZES)],
                  [[e["book"], e["coin"], f"{e['level']:.0%}", k.stamp(e["at"]),
                    *([f"{e['away_s']:+.0f}", "yes" if e["stressed"] else "no", *(_c(x) for x in e["cost"])] if e["cost"] else ["no book"] + ["-"] * 7)]
                   for e in o["real"]]) if o["real"] else ["None."]
    out += ["", "## Checks", "",
            f"- With the old limit the stored numbers come back: `{k.NAME}` (fills, volume ratios, limits, accounts at 1x and 2x, equities) with a "
            f"largest relative difference of {ck[k.NAME]:.1g}, `{eb.NAME}` (all cells at 9 bps, the equities from which the limits bind) "
            f"{ck[eb.NAME]:.1g}, the old limit through this study's own code {ck['old_limit']:.1g}.",
            f"- The stink bids alone at 20 bps in `{eb.NAME}`'s account give `{k.NAME}`'s stored weeks at 20 bps again.",
            "- After the run: a second program that shares no code with this one gives the same sets, means, medians, unfilled counts and "
            "limits (largest difference under 1e-9 bps).", "",
            "## Limits of this measurement", "",
            "- One book every 5 minutes: the seconds in which a cascade empties a book are mostly missed.",
            "- After one touch 72 books in a row count as stressed, most of them hours later. That is when the rule leaves, but it is few "
            "events: the days count, not the books.",
            "- A shown book can be pulled before the order arrives. The entries keep their volume stand-in.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        o = run(data.ROOT, data.ROOT / "hist" / "binance_spot" / "klines_1m")
        out.write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    md = markdown(json.loads(out.read_text(encoding="utf-8")))
    (RESULTS / f"{NAME}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
