"""Do price gaps of the same perp between Hyperliquid and Kraken Futures pay four taker fills
(results/hl_kraken_gap_prereg.md)?

The recorded books of both venues (perps_books, 20 levels every 5 minutes, 2026-11-24 to 12-25) of the coins on both. One
rule: 100 USD a leg, sell the dear venue and buy the cheap one when both walked books give 60 bps in two slots in a row, in at
the next slot, out at the slot after the mid gap is 10 bps or less or after 72 hours, both venues' funding between. `decide`
chooses the slots from numbers known in them (checked by lab.leak), `price` walks the books there. One trial, no key, order
or book.

    PYTHIA_TRIALS_REGISTRY=<registry> flock <heavy lock> python -m lab.experiments.hl_kraken_gap [--no-register]
    python -m lab.experiments.hl_kraken_gap --report      results/hl_kraken_gap.md again from the .json
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import leak, metrics
from . import director_common as dc
from .korea_volume_fade import clustered_t
from .upbit_listing_fade import data_root, log

NAME = "hl_kraken_gap"
RESULTS = dc.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIALS = [{"id": "hand:hl_kraken_gap:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
MIN_US = 60_000_000
SLOT_US, HOUR_US, DAY_US = 5 * MIN_US, 60 * MIN_US, 1440 * MIN_US


def _us(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1e6)


# the pre-registered numbers
LO, HI, HALF = _us("2026-11-24"), _us("2026-12-26"), _us("2026-12-10")      # full days, the end left out
VENUES = ("hyperliquid", "kraken_futures")                                    # h and k below
THOUSAND = {"kPEPE": "PEPE", "kBONK": "BONK", "kSHIB": "SHIB"}
APART_US = 120_000_000
OTHER_COIN = 1.5
LEG = 100.0
ENTER, LEAVE = 60.0, 10.0
HOLD_US = 72 * HOUR_US
STRETCH_US = HOUR_US
FEE = {"h": 4.5e-4, "k": 5.0e-4}
STRESS = 10.0
WIDER = 500.0
MIN_TRIPS, MIN_COINS, MIN_NET, MIN_T, MAX_SHARE = 40, 10, 20.0, 2.0, 0.30
SLOTS_1000 = 10                                  # positions of 100 USD a 1,000 USD account holds at 1x
LEVELS = 20
SIDES = ("bid_px", "bid_sz", "ask_px", "ask_sz")


def stamp(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- books

def walk(px: np.ndarray, sz: np.ndarray, q) -> np.ndarray:
    """The average price of taking q coins from the best level down, per book (row); nan where the levels end first."""
    q = np.broadcast_to(np.asarray(q, dtype=float), (len(px),))
    before = np.cumsum(sz, axis=1) - sz
    take = np.clip(q[:, None] - before, 0.0, sz)
    return np.where(sz.sum(1) >= q, (take * px).sum(1) / q, np.nan)


def side(df: pl.DataFrame, c: str) -> np.ndarray:
    """A list column as (books, LEVELS), a short book filled up with zeros."""
    zero = pl.lit([0.0] * LEVELS, dtype=pl.List(pl.Float64))
    return df.select(pl.col(c).list.concat(zero).list.head(LEVELS).explode()).to_series().to_numpy().reshape(-1, LEVELS)


def pairs(h: pl.DataFrame, k: pl.DataFrame, scale: float = 1.0) -> tuple[dict | None, dict]:
    """One coin's usable pairs in order of slot (times and books in Kraken's unit) and what was dropped. scale: the coins in
    one of Hyperliquid's."""
    j = h.join(k, on="slot_us", suffix="_k").sort("slot_us")
    apart = (j["ts_us"] - j["ts_us_k"]).to_numpy()
    n = {"hyperliquid": h.height, "kraken_futures": k.height, "slots": j.height, "late": int((np.abs(apart) > APART_US).sum())}
    ok = pl.Series(np.abs(apart) <= APART_US)
    for x in ("", "_k"):
        b, a = pl.col(f"bid_px{x}"), pl.col(f"ask_px{x}")
        ok &= j.select(((b.list.len() > 0) & (a.list.len() > 0) & (b.list.first() < a.list.first())).fill_null(False)).to_series()
    j = j.filter(ok)
    n |= {"broken": n["slots"] - n["late"] - j.height, "pairs": j.height}
    if not j.height:
        return None, n
    p = {"slot": j["slot_us"].to_numpy(), "known": np.maximum(j["known_us"].to_numpy(), j["known_us_k"].to_numpy()),
         "ts_h": j["ts_us"].to_numpy(), "ts_k": j["ts_us_k"].to_numpy()}
    for v, x in (("h", ""), ("k", "_k")):
        for c in SIDES:
            p[f"{c}_{v}"] = side(j, c + x)
        p[f"mid_{v}"] = (p[f"bid_px_{v}"][:, 0] + p[f"ask_px_{v}"][:, 0]) / 2
    if scale != 1.0:
        for c in ("bid_px_h", "ask_px_h", "mid_h"):
            p[c] = p[c] / scale
        for c in ("bid_sz_h", "ask_sz_h"):
            p[c] = p[c] * scale
    return p, n


def flat(coin: str, p: dict) -> pl.DataFrame:
    """What the rule reads of each pair: the mids, 100 USD sold and bought on each venue, what each side holds."""
    q = LEG / ((p["mid_h"] + p["mid_k"]) / 2)
    out = {"coin": [coin] * len(q), "slot_us": p["slot"], "known_us": p["known"], "q": q}
    for v in "hk":
        out |= {f"mid_{v}": p[f"mid_{v}"], f"sell_{v}": walk(p[f"bid_px_{v}"], p[f"bid_sz_{v}"], q),
                f"buy_{v}": walk(p[f"ask_px_{v}"], p[f"ask_sz_{v}"], q),
                f"bids_{v}": p[f"bid_sz_{v}"].sum(1), f"asks_{v}": p[f"ask_sz_{v}"].sum(1)}
    return pl.DataFrame(out)


# ---------------------------------------------------------------- the rule

def edges(x: dict) -> dict[str, np.ndarray]:
    """Bps of selling on the dear venue over buying on the other, by the dear one."""
    return {d: (x[f"sell_{d}"] / x[f"buy_{c}"] - 1) * 1e4 for d, c in (("h", "k"), ("k", "h"))}


def gap(x: dict, dear: str) -> np.ndarray:
    return (x[f"mid_{dear}"] / x[f"mid_{'k' if dear == 'h' else 'h'}"] - 1) * 1e4


def decide_coin(x: dict) -> tuple[list[dict], int]:
    """The rule on one coin's pairs in order of slot: [{dear, signal, entry, exit, how}] as row numbers, and the signals without
    an entry. how: gap, time or end (the last pair of the recording's stretch)."""
    slot, n = x["slot_us"], len(x["slot_us"])
    e = edges(x)
    dear = np.where(e["h"] >= ENTER, 1, np.where(e["k"] >= ENTER, -1, 0))        # nan compares False
    two = np.zeros(n, dtype=bool)
    two[1:] = (np.diff(slot) == SLOT_US) & (dear[1:] != 0) & (dear[1:] == dear[:-1])
    stops = np.r_[np.flatnonzero(np.diff(slot) > STRETCH_US), n - 1]              # each stretch's last row
    out, missed, free = [], 0, 0
    for i in np.flatnonzero(two):
        if i - 1 < free:                                                       # both signal slots after the last exit
            continue
        d, c = ("h", "k") if dear[i] > 0 else ("k", "h")
        j = i + 1
        if j >= n or slot[j] != slot[i] + SLOT_US or not math.isfinite(x[f"sell_{d}"][j] + x[f"buy_{c}"][j]):
            missed += 1
            continue
        last, q = int(stops[np.searchsorted(stops, j)]), x["q"][j]
        shut = np.flatnonzero(gap({m: x[m][j:last + 1] for m in ("mid_h", "mid_k")}, d) <= LEAVE)
        by_gap = j + int(shut[0]) + 1 if len(shut) else n
        by_time = int(np.searchsorted(slot, slot[j] + HOLD_US))
        holds = np.flatnonzero((x[f"asks_{d}"][j:last + 1] >= q) & (x[f"bids_{c}"][j:last + 1] >= q)) + j
        later = holds[holds >= min(by_gap, by_time)]
        if len(later):
            t, how = int(later[0]), "gap" if by_gap <= by_time else "time"
        elif len(holds):
            t, how = int(holds[-1]), "end"
        else:
            raise SystemExit(f"{NAME}: no book after {stamp(int(slot[j]))} holds a position's exit, no result")
        out.append({"dear": d, "signal": int(i), "entry": int(j), "exit": t, "how": how})
        free = t + 1
    return out, missed


def columns(df: pl.DataFrame) -> dict[str, np.ndarray]:
    return {c: df[c].to_numpy() for c in df.columns if c != "coin"}


def decisions(df: pl.DataFrame) -> pl.DataFrame:
    """decide_coin on every coin as the leak check compares it: a row an entry and a row an exit, at the time its pair is known.
    Exits at the end of a recording are left out: that a recording ends is no decision of the rule."""
    rows = []
    for (coin,), part in df.sort("coin", "slot_us").group_by("coin", maintain_order=True):
        x = columns(part)
        for t in decide_coin(x)[0]:
            for what in ("entry", "exit"):
                if what == "entry" or t["how"] != "end":
                    i = t[what]
                    rows.append((int(x["known_us"][i]), int(x["slot_us"][i]), coin, what, t["dear"], float(x["q"][t["entry"]])))
    return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "slot_us": pl.Int64, "coin": pl.Utf8, "what": pl.Utf8,
                                                    "dear": pl.Utf8, "q": pl.Float64})


def leak_check(df: pl.DataFrame, entries: list[int], n: int = 3, fn=decisions) -> dict:
    """lab.leak.check cut at n entries spread over the window and between each and its signal's second slot."""
    pick = sorted({entries[int(i)] for i in np.linspace(0, len(entries) - 1, min(n, len(entries)))}) if entries else []
    return leak.check(fn, df, keys=("coin", "slot_us"), cuts=sorted({t - d for t in pick for d in (0, SLOT_US - MIN_US)}), name=NAME)


# ---------------------------------------------------------------- the money

def funding(rates: dict[int, float], hours: np.ndarray, ts: np.ndarray, mid: np.ndarray) -> tuple[np.ndarray, int]:
    """USD a coin long pays at each full hour (rate times the venue's last recorded mid) and the hours without a stored rate."""
    known, out, missing = np.array(sorted(rates)), [], 0
    for h in hours:
        r = rates.get(int(h))
        if r is None:
            missing += 1
            i = int(np.searchsorted(known, h)) - 1
            if i < 0:
                raise SystemExit(f"{NAME}: no funding stored before {stamp(int(h))}, no result")
            r = rates[int(known[i])]
        out.append(r * mid[int(np.searchsorted(ts, h, side="right")) - 1])
    return np.array(out, dtype=float), missing


def price(coin: str, p: dict, t: dict, rates: dict[str, dict[int, float]]) -> dict:
    """A decided trade in bps of one leg: its net and parts, and the way there (each pair's close-out, the gap)."""
    d, j, x = t["dear"], t["entry"], t["exit"]
    c = "k" if d == "h" else "h"
    s = slice(j, x + 1)
    q = LEG / ((p["mid_h"][j] + p["mid_k"][j]) / 2)
    sold = float(walk(p[f"bid_px_{d}"][j:j + 1], p[f"bid_sz_{d}"][j:j + 1], q)[0])
    bought = float(walk(p[f"ask_px_{c}"][j:j + 1], p[f"ask_sz_{c}"][j:j + 1], q)[0])
    back = walk(p[f"ask_px_{d}"][s], p[f"ask_sz_{d}"][s], q)                      # closing at every pair on the way
    gone = walk(p[f"bid_px_{c}"][s], p[f"bid_sz_{c}"][s], q)
    fees = FEE[d] * (sold + back) + FEE[c] * (bought + gone)
    paid, missing, n_hours = np.zeros(x + 1 - j), 0, {}
    for v, sign in ((d, -1.0), (c, 1.0)):                                         # a short is paid a positive rate
        ts = p[f"ts_{v}"]
        hours = np.arange(-(-(int(ts[j]) + 1) // HOUR_US), int(ts[x]) // HOUR_US + 1) * HOUR_US
        usd, m = funding(rates[v], hours, ts, p[f"mid_{v}"])
        paid += sign * np.r_[0.0, np.cumsum(usd)][np.searchsorted(hours, ts[s], side="right")]
        missing, n_hours[v] = missing + m, len(hours)
    move = (sold - back) + (gone - bought)
    net = q * (move - fees - paid) / LEG * 1e4
    g = gap(p, d)[s]
    return {"coin": coin, "dear": d, "how": t["how"], "entry": int(p["slot"][j]), "exit": int(p["slot"][x]),
            "day": stamp(int(p["slot"][j]))[:10], "hours": (int(p["slot"][x]) - int(p["slot"][j])) / HOUR_US,
            "q": q, "net": float(net[-1]), "price": float(q * move[-1] / LEG * 1e4), "fees": float(-q * fees[-1] / LEG * 1e4),
            "funding": float(-q * paid[-1] / LEG * 1e4), "missing": missing, "settlements": n_hours,
            "gap_in": float(g[0]), "gap_out": float(g[-1]), "gap_max": float(g.max()), "worst": float(np.nanmin(net))}


# ---------------------------------------------------------------- the reading

def brief(rows: list[dict]) -> dict:
    x = [r["net"] for r in rows]
    return {"trips": len(x), "coins": len({r["coin"] for r in rows}), "days": len({r["day"] for r in rows}),
            "mean": float(np.mean(x)) if x else None, "median": float(np.median(x)) if x else None,
            "won": float(np.mean(np.array(x) > 0)) if x else None, "t": clustered_t(rows) if x else None}


def top_share(rows: list[dict]) -> tuple[str | None, float | None]:
    """The coin with the largest summed net and its share of the whole; no share when the whole is 0 or less."""
    by: dict[str, float] = {}
    for r in rows:
        by[r["coin"]] = by.get(r["coin"], 0.0) + r["net"]
    if not by:
        return None, None
    c, whole = max(by, key=lambda k: by[k]), math.fsum(by.values())
    return c, by[c] / whole if whole > 0 else None


def reading(rows: list[dict]) -> dict:
    a = brief(rows)
    h = [brief([r for r in rows if (r["entry"] < HALF) == first]) for first in (True, False)]
    share = top_share(rows)[1]
    above = lambda v, m: v is not None and v > m  # noqa: E731
    rules = [("at least 40 round trips in at least 10 coins", a["trips"] >= MIN_TRIPS and a["coins"] >= MIN_COINS),
             ("mean net above 20 bps", above(a["mean"], MIN_NET)), ("t with days clustered above 2", above(a["t"], MIN_T)),
             ("mean under stress above 0", above(a["mean"], STRESS)),
             ("both halves above 0", all(above(x["mean"], 0) for x in h)),
             ("no coin above 30 % of the net profit", share is not None and share <= MAX_SHARE)]
    v = "too few" if not rules[0][1] else "pass" if all(ok for _, ok in rules) else "fail"
    return {"verdict": v, "rules": [{"rule": r, "pass": bool(ok)} for r, ok in rules], "halves": h}


def account(rows: list[dict]) -> dict:
    """The trips an account of 1,000 USD on each venue could have held: 10 at a time, by time, the larger signal first."""
    open_, took = [], []
    for r in sorted(rows, key=lambda r: (r["entry"], -r["edge"], r["coin"])):
        open_ = [x for x in open_ if x >= r["entry"]]
        if len(open_) < SLOTS_1000:
            open_.append(r["exit"])
            took.append(r)
    days = (HI - LO) / DAY_US
    return {**brief(took), "a_month": len(took) / days * 30, "left_out": len(rows) - len(took)}


def carries(slot: np.ndarray, g: np.ndarray) -> float | None:
    """The correlation of the gap with the next slot's, where there is one."""
    on = np.flatnonzero(np.diff(slot) == SLOT_US)
    return float(np.corrcoef(g[on], g[on + 1])[0, 1]) if len(on) > 2 else None


def spread(g: np.ndarray, edge: np.ndarray) -> dict:
    a = np.abs(g)
    return {"pairs": len(g), "median": float(np.median(g)), "abs50": float(np.median(a)), "abs90": float(np.quantile(a, 0.9)),
            "abs99": float(np.quantile(a, 0.99)), "max": float(a.max()), "over": float(np.mean(edge >= ENTER))}


# ---------------------------------------------------------------- the run

def books(root: Path, venue: str, coins: list[str] | None = None) -> pl.LazyFrame:
    files = [root / "perps_books" / venue / f"{stamp(t)[:10]}.parquet" for t in range(LO, HI, DAY_US)]
    lf = pl.concat([pl.scan_parquet(f) for f in files if f.exists()]).filter((pl.col("slot_us") >= LO) & (pl.col("slot_us") < HI))
    return lf if coins is None else lf.filter(pl.col("coin").is_in(coins))


def names(root: Path) -> dict[str, tuple[str, str]]:
    """{coin: (Hyperliquid's coin, Kraken's symbol)} of the coins recorded on both."""
    h = {THOUSAND.get(c, c): c for c in books(root, "hyperliquid").select(pl.col("coin").unique()).collect()["coin"]}
    k = dict(books(root, "kraken_futures").select("coin", "symbol").unique().collect().iter_rows())
    return {c: (h[c], k[c]) for c in sorted(h.keys() & k.keys())}


def rates_of(root: Path, venue: str, name: str) -> dict[int, float]:
    df = pl.read_parquet(root / "free/perps_all" / venue / "funding" / f"{name}.parquet", columns=["ts_us", "funding_rate"])
    return dict(df.filter((pl.col("ts_us") < HI) & pl.col("funding_rate").is_not_null()).iter_rows())


def run(root: Path, register: bool = True) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    use = ["coin", "slot_us", "ts_us", "known_us", *SIDES]
    who, rows, coins, flats, g_all, e_all, hour, apart = names(root), [], {}, [], [], [], [], []
    beside = []                                     # the rule on the coins left out by name, never judged (added after the first run)
    todo = list(who)
    for a in range(0, len(todo), 10):                                    # ten coins' books at a time in memory
        part = todo[a:a + 10]
        raw = {v: books(root, v, [who[c][0] if v == "hyperliquid" else c for c in part]).select(use).collect() for v in VENUES}
        for c in part:
            hl, sym = who[c]
            p, n = pairs(raw["hyperliquid"].filter(pl.col("coin") == hl).drop("coin"),
                         raw["kraken_futures"].filter(pl.col("coin") == c).drop("coin"), 1000.0 if hl in THOUSAND else 1.0)
            ratio = float(np.median(p["mid_h"] / p["mid_k"])) if p else None
            coins[c] = {**n, "ratio": ratio, "other": not p or not 1 / OTHER_COIN <= ratio <= OTHER_COIN}
            if not p:
                continue
            f = flat(c, p)
            x = columns(f)
            e, g = edges(x), gap(x, "h")
            edge = np.fmax(e["h"], e["k"])
            got, missed = decide_coin(x)
            if not coins[c]["other"]:
                coins[c] |= {**spread(g, edge), "unfilled": int(np.isnan(e["h"] + e["k"]).sum()), "missed": missed,
                             "carries": carries(x["slot_us"], g)}
                g_all.append(g)
                e_all.append(edge)
                hour.append(p["slot"] // HOUR_US % 24)
                apart.append((p["ts_h"] - p["ts_k"]) / 1e6)
            if got:
                rates = {"h": rates_of(root, "hyperliquid", hl), "k": rates_of(root, "kraken_futures", sym)}
                to = beside if coins[c]["other"] else rows
                to += [price(c, p, t, rates) | {"edge": float(e[t["dear"]][t["signal"]]), "known": int(p["known"][t["entry"]])}
                       for t in got]
                if to is rows:
                    flats.append(f)
    rows.sort(key=lambda r: (r["entry"], r["coin"]))
    lk = leak_check(pl.concat(flats), sorted({r["known"] for r in rows})) if rows else None
    if lk and not lk["ok"]:
        raise SystemExit(f"{NAME}: the leak check is red ({leak.reason(lk)}), no result")
    g, e, h, s = (np.concatenate(v) for v in (g_all, e_all, hour, apart))
    shut = [r["hours"] for r in rows if r["how"] == "gap"]
    top, share = top_share(rows)
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": [t["id"] for t in TRIALS],
         "pool": metrics.trial_pool(None)["n_trials"], "coins": coins, "all": spread(g, e),
         "by_hour": [spread(g[h == i], e[h == i]) for i in range(24)],
         "apart": {"median": float(np.median(s)), "p1": float(np.quantile(s, 0.01)), "p99": float(np.quantile(s, 0.99)), "max": float(np.abs(s).max())},
         "summary": brief(rows), "reading": reading(rows), "top": {"coin": top, "share": share},
         "how": {k: brief([r for r in rows if r["how"] == k]) for k in ("gap", "time", "end")},
         "not_end": brief([r for r in rows if r["how"] != "end"]), "account": account(rows),
         "parts": {k: float(np.mean([r[k] for r in rows])) if rows else None for k in ("price", "fees", "funding")},
         "hours": {k: float(np.quantile(shut, x)) if shut else None for k, x in (("p50", 0.5), ("p90", 0.9), ("max", 1.0))},
         "wider": [r["coin"] + " " + stamp(r["entry"]) for r in rows if r["gap_max"] - r["gap_in"] > WIDER],
         "missing": sum(r["missing"] for r in rows), "missed": sum(v.get("missed", 0) for v in coins.values()),
         "leak": {"ok": lk["ok"], "runs": lk["runs"], "cuts": lk["cuts"]} if lk else None, "rows": rows,
         "beside": beside, "carries": float(np.median([v["carries"] for v in coins.values() if v.get("carries") is not None])),
         "gone": brief([r for r in rows if r["gap_in"] <= LEAVE]), "still": brief([r for r in rows if r["gap_in"] > LEAVE])}
    log(f"{len(rows)} round trips in {o['summary']['coins']} coins, mean {o['summary']['mean'] or 0:+.1f} bps: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Price gaps of the same perp between Hyperliquid and Kraken Futures

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables
below the marker are generated.
"""
DEAR = {"h": "Hyperliquid", "k": "Kraken"}


def _n(v, f: str = "+.1f") -> str:
    return "n/a" if v is None else format(v, f)


def _set(name: str, b: dict) -> dict:
    return {"set": name, "trips": b["trips"], "coins": b["coins"], "days": b["days"], "mean": _n(b["mean"]), "median": _n(b["median"]),
            "won": _n(b["won"] and b["won"] * 100, ".0f") + (" %" if b["won"] is not None else ""), "t": _n(b["t"], ".2f")}


def _gap(name: str, b: dict) -> dict:
    return {"": name, "pairs": b["pairs"], "median": _n(b["median"]), "size p50": _n(b["abs50"], ".1f"), "p90": _n(b["abs90"], ".1f"),
            "p99": _n(b["abs99"], ".1f"), "largest": _n(b["max"], ".0f"), "60 bps to have": f"{b['over'] * 100:.3f} %"}


def markdown(o: dict) -> str:
    s, ac, hr, c, rd = o["summary"], o["account"], o["hours"], o["coins"], o["reading"]
    out = [k for k, v in c.items() if v["other"]]
    use = {k: v for k, v in c.items() if not v["other"]}
    total = lambda k: sum(v[k] for v in c.values())  # noqa: E731
    cols = ["set", "trips", "coins", "days", "mean", "median", "won", "t"]
    gcols = ["", "pairs", "median", "size p50", "p90", "p99", "largest", "60 bps to have"]
    worst = min(o["rows"], key=lambda r: r["worst"], default=None)
    stress = {**s, "mean": s["mean"] - STRESS, "median": s["median"] - STRESS} if s["trips"] else s
    sets = [_set("all", s), *(_set(n, b) for n, b in zip(("first half (to 2026-12-09)", "second half (from 2026-12-10)"), rd["halves"])),
            *(_set(n, o["how"][k]) for n, k in (("closed by the gap", "gap"), ("closed after 72 hours", "time"), ("closed at the end of a recording", "end"))),
            _set("without those", o["not_end"]), _set("mid gap at the entry already 10 bps or less", o["gone"]),
            _set("mid gap at the entry above 10 bps", o["still"]), _set("an account of 1,000 USD on each venue", ac)]
    listed = lambda rows: [{"coin": r["coin"], "entry": stamp(r["entry"]), "dear": DEAR[r["dear"]], "hours": f"{r['hours']:.1f}", "how": r["how"],
               "signal": _n(r["edge"], ".0f"), "gap in": _n(r["gap_in"], ".0f"), "largest": _n(r["gap_max"], ".0f"), "gap out": _n(r["gap_out"], ".0f"),
               "price": _n(r["price"]), "funding": _n(r["funding"]), "net": _n(r["net"]), "worst": _n(r["worst"], "+.0f")} for r in rows]  # noqa: E731
    tcols = ["coin", "entry", "dear", "hours", "how", "signal", "gap in", "largest", "gap out", "price", "funding", "net", "worst"]
    lines = [
        f"Generated {o['generated']}. Books of 2026-11-24 to 2026-12-25, wholly in R6's lockbox. Bps of one leg of {LEG:.0f} USD; every t with the "
        f"round trips that start on one UTC day as one cluster. Trials: {', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        f"## Verdict: {rd['verdict']} ({s['trips']} round trips in {s['coins']} coins)\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in rd["rules"]], ["rule", "holds"]),
        "\n## Result\n", dc.table(sets, cols),
        f"\nUnder stress (10 bps more a round trip): mean {_n(stress['mean'])}. The mean split: price {_n(o['parts']['price'])}, fees "
        f"{_n(o['parts']['fees'])}, funding {_n(o['parts']['funding'])}. Largest coin: {o['top']['coin'] or 'none'}, "
        + (f"{o['top']['share'] * 100:.0f} % of the net profit" if o["top"]["share"] is not None else "no share, the sum is not above 0")
        + f". {o['missed']} signals had no entry (the next slot was missing or did not hold the quantity). {o['missing']} funding "
        "hours took the last stored rate.\n",
        f"Closed by the gap after a median of {_n(hr['p50'], '.1f')} hours, 90th percentile {_n(hr['p90'], '.1f')}, longest {_n(hr['max'], '.1f')}. "
        + (f"Worst loss while open: {worst['coin']} of {stamp(worst['entry'])}, {worst['worst']:+.0f} bps (closed at {worst['net']:+.0f}). " if worst else "")
        + f"The gap widened by more than {WIDER:.0f} bps over the entry's in {len(o['wider'])} round trips"
        + (f": {', '.join(o['wider'])}" if o["wider"] else "") + ".\n",
        f"A 1,000 USD account on each venue (10 positions at a time) could have held {ac['a_month']:.1f} round trips in 30 days; "
        f"{ac['left_out']} found it full.\n",
        "## The books\n",
        f"{len(c)} coins are recorded on both venues, {total('slots'):,} slots with both books. Dropped: {total('late')} more than 120 s apart, "
        f"{total('broken')} with an empty or crossed book. {total('pairs'):,} pairs are left. Hyperliquid's book is {o['apart']['median']:.1f} s after "
        f"Kraken's in the median ({o['apart']['p1']:.1f} to {o['apart']['p99']:.1f} from the 1st to the 99th percentile, at most {o['apart']['max']:.0f} s "
        f"apart). Left out as another coin or unit: {', '.join(out) or 'none'}. The gap's correlation with the "
        f"next slot's: {o['carries']:.2f} in the median over the coins.\n",
        "Leak check: " + (f"{'green' if o['leak']['ok'] else 'RED'}, {o['leak']['runs']} runs, cut at {', '.join(o['leak']['cuts'])}." if o["leak"] else "no entry to cut at.") + "\n",
        "## Gaps per coin\n\nMid gap, Hyperliquid over Kraken; its size without the sign. The last column: the share of pairs at which 100 USD a leg had 60 bps or more "
        "after walking both books, before fees.\n",
        dc.table([_gap("all", o["all"]), *(_gap(k, v) for k, v in sorted(use.items(), key=lambda kv: -kv[1]["abs99"]))], gcols),
        "\n## Gaps per UTC hour\n", dc.table([_gap(f"{i:02d}", b) for i, b in enumerate(o["by_hour"])], gcols),
        "\n## Every round trip\n\nWorst: the lowest result of closing at a pair on the way, all fees and the funding so far included.\n",
        dc.table(listed(o["rows"]), tcols)]
    if o["beside"]:
        n = [r["net"] for r in o["rows"] + o["beside"]]
        lines += ["\n## The rule on the coins left out by name, not judged (added after the first run)\n",
                  "Median ratio Hyperliquid over Kraken: " + ", ".join(f"{k} {c[k]['ratio']:.2f}" for k in out) + f". With these round trips the mean "
                  f"of all {len(n)} would be {np.mean(n):+.1f}.\n", dc.table(listed(o["beside"]), tcols)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(data_root(), "--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
