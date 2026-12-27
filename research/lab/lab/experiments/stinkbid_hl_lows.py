"""The stink bids' stored fills and accounts against Hyperliquid's own daily lows and hourly funding.

Pre-registered in results/stinkbid_hl_lows_prereg.md; results in results/stinkbid_hl_lows.md and .json. S1's and X17's
fills and stinkbid_capital's accounts come back first, then: which bids Hyperliquid's low of the day surely did not reach
(bids scaled by the venues' opens at 00:00 UTC), how deep the lows of both venues were, the 1x and 2x accounts marked at
the venue's lows, funding, and the same on the days whose real minutes are stored. A measurement on known fills, no new
evidence: 0 trials, no key, order or book.

    python -m lab.experiments.stinkbid_hl_lows              the run, then
    python -m lab.experiments.stinkbid_hl_lows_check        the second program, which must agree
    python -m lab.experiments.stinkbid_hl_lows --report     the tables of results/stinkbid_hl_lows.md again from the .json

Hyperliquid's candles and funding are cut at 2026-07-01 00:00 UTC; only the method's check reads December 2026 (opens,
lows and reference closes, no return).
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from . import director_common as dc
from . import stinkbid_capital as k
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17

NAME = "stinkbid_hl_lows"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, HOUR_US, DAY_US = s1.MIN_US, s1.HOUR_US, 24 * s1.HOUR_US

# the pre-registered numbers
CUT = s1._us("2026-07-01")                      # nothing of Hyperliquid's from here on, but for the method's check
SCALE = {"PEPE": 1000.0}                        # kPEPE
OFF = 0.05                                      # the basis at 00:00, more is none
FULL = 1430                                     # spot minutes of a day whose low counts
FALLS = s1.LEVELS
LEVERAGE = (1, 2)
HOURLY = s1._us("2023-06-07") + 17 * HOUR_US    # settled every hour from here on
CHECK_FROM = {**{c: s1._us("2026-12-07") for c in x17.COINS}, **{c: s1._us("2026-11-29") for c in s1.COINS}}
CHECK_END = s1._us("2026-12-27")
WORSE_MISS, WORSE_BPS = 0.10, -10.0
OK_MISS, OK_TESTED, OK_BPS, OK_DENIED, MIN_TOUCH = 0.05, 0.10, -5.0, 0.10, 20
SAME = 1e-12                                    # relative, a double's rounding
VERSIONS = {"stored": "spot's lows, as stored", "day": "whole day", "hour": "low hour"}


def hl(coin: str) -> str:
    return x17.HL_NAME.get(coin, coin)


def day_of(us: int) -> str:
    return s1._day(us)


# ---------------------------------------------------------------- the two venues' days

def minutes(files: list[Path], until: int) -> pl.DataFrame:
    return (pl.concat([pl.read_parquet(f, columns=["open_time_us", "open", "low"]) for f in files])
            .unique("open_time_us", keep="first").filter(pl.col("open_time_us") < until).sort("open_time_us")
            .rename({"open_time_us": "t"}))


def day_table(m: pl.DataFrame) -> dict[int, dict]:
    """Per UTC day of a frame (t, open, low): the 00:00 minute's open (None without it), the low, the start of the clock
    hour of its first minute at the low, the number of minutes."""
    d = (m.with_columns(day=pl.col("t") - pl.col("t") % DAY_US).group_by("day", maintain_order=True)
         .agg(pl.col("t").first().alias("first"), pl.col("open").first(), pl.col("low").min(),
              pl.col("t").get(pl.col("low").arg_min()).alias("at"), pl.len().alias("n")))
    return {r["day"]: {"open": r["open"] if r["first"] == r["day"] else None, "low": r["low"],
                       "hour": r["at"] - r["at"] % HOUR_US, "n": r["n"]} for r in d.iter_rows(named=True)}


def venue_days(root: Path, coin: str, lo: int = 0, hi: int = CUT) -> dict[int, dict]:
    """The coin's Hyperliquid candles with volume, from lo on and before hi: {day: open, low}."""
    d = (pl.scan_parquet(root / "free" / "hl_perps_1d" / "candles.parquet")
         .filter((pl.col("coin") == hl(coin)) & (pl.col("ts_us") >= lo) & (pl.col("ts_us") < hi) & (pl.col("volume") > 0))
         .unique("ts_us", keep="first").sort("ts_us").select("ts_us", "open", "low").collect())
    return {t: {"open": o, "low": low} for t, o, low in d.iter_rows()}


def both(coin: str, spot: dict[int, dict], venue: dict[int, dict]) -> tuple[dict[int, dict], list[dict]]:
    """({day: the basis ratio, both depths and g}, the days Hyperliquid traded that have no basis)."""
    out, gone = {}, []
    for t, h in venue.items():
        s = spot.get(t)
        if s is None or s["open"] is None:
            gone.append({"coin": coin, "day": day_of(t), "why": "no spot minute at 00:00", "off": None})
            continue
        r = h["open"] / s["open"]
        off = r / SCALE.get(coin, 1.0) - 1
        if abs(off) > OFF:
            gone.append({"coin": coin, "day": day_of(t), "why": "basis more than 5 % off", "off": off})
            continue
        sd, hd = s["low"] / s["open"], h["low"] / h["open"]
        out[t] = {"ratio": r, "off": off, "spot": sd - 1, "hl": hd - 1, "g": hd / sd, "hl_low": h["low"], "hour": s["hour"],
                  "full": s["n"] >= FULL}
    return out, gone


# ---------------------------------------------------------------- the fills

def reach(fills: list[dict], days: dict[str, dict[int, dict]]) -> None:
    """Per fill: covered (a basis on its day), missed (the day's low above the scaled bid by S1's rule), tested (spot's
    low of the day in the fill's own clock hour)."""
    for f in fills:
        d = days[f["coin"]].get(f["fill_t"] - f["fill_t"] % DAY_US)
        f["covered"] = d is not None
        f["missed"] = d is not None and not d["hl_low"] <= f["entry"] * d["ratio"] * (1 - s1.THROUGH)
        f["tested"] = d is not None and d["hour"] == f["fill_t"] - f["fill_t"] % HOUR_US


def funding(root: Path, coin: str) -> dict[int, float]:
    """The perp's settlements before the lockbox: {full hour: rate}."""
    d = (pl.scan_parquet(root / "free" / "perps_all" / "hyperliquid" / "funding" / f"{hl(coin)}.parquet")
         .filter((pl.col("ts_us") < CUT) & pl.col("funding_rate").is_not_null())
         .with_columns(t=(pl.col("ts_us") + HOUR_US // 2) // HOUR_US * HOUR_US).unique("t", keep="first").sort("t")
         .select("t", "funding_rate").collect())
    return dict(d.iter_rows())


def pays(f: dict, rates: dict[int, float]) -> tuple[float | None, int, int]:
    """(what the long pays over the hold per unit of entry notional, settlements, hours filled with the hold's mean); None
    when the coin had no settlement yet or none of the hold's hours is there."""
    if not rates or f["fill_t"] < min(rates):
        return None, 0, 0
    first = f["fill_t"] - f["fill_t"] % HOUR_US + HOUR_US
    got, miss = [], 0
    for h in range(first, min(f["exit_t"] + MIN_US, CUT - 1) + 1, HOUR_US):
        if h in rates:
            got.append(rates[h] * float(f["closes"][(h - f["fill_t"]) // MIN_US - 1]))
        elif h >= HOURLY:
            miss += 1
    if miss and not got:
        return None, 0, miss
    s = math.fsum(got)
    return s + (miss * s / len(got) if miss else 0.0), len(got), miss


def lowered(f: dict, days: dict[int, dict], hour_only: bool, lo: int = s1.VALID[0]) -> dict:
    """The fill with its lows multiplied by g where Hyperliquid went deeper: all minutes of the day, or those of the clock
    hour of spot's low of the day."""
    t = lo + np.arange(f["a"], f["b"] + 1, dtype=np.int64) * MIN_US
    lows = f["lows"].copy()
    for d in np.unique(t - t % DAY_US):
        x = days.get(int(d))
        if x and x["g"] < 1:
            sel = t - t % HOUR_US == x["hour"] if hour_only else t - t % DAY_US == d
            lows[sel] *= x["g"]
    return {**f, "lows": lows}


# ---------------------------------------------------------------- the numbers

def spread(rows: list[dict]) -> dict:
    """Depths of coin days, in bps: both venues, Hyperliquid's less spot's (below 0: deeper there)."""
    if not rows:
        return {"days": 0}
    s, h = (np.array([r[v] for r in rows]) * 1e4 for v in ("spot", "hl"))
    d = h - s
    q = np.quantile(d, [0.1, 0.5, 0.9])
    return {"days": len(rows), "spot": float(s.mean()), "hl": float(h.mean()), "diff": float(d.mean()), "p10": float(q[0]),
            "p50": float(q[1]), "p90": float(q[2]), "deeper": float((d < 0).mean()), "deeper_100": float((d < -100).mean()),
            "shallower_100": float((d > 100).mean())}


def only(rows: list[dict]) -> list[dict]:
    """Coin days with a fall of 4, 7 or 10 % below the open on one venue and not on the other."""
    out = []
    for x in FALLS:
        s, h = (np.array([r[v] <= -x for r in rows], dtype=bool) for v in ("spot", "hl"))
        out.append({"fall": x, "both": int((s & h).sum()), "hl_only": int((h & ~s).sum()), "spot_only": int((s & ~h).sum())})
    return out


def share(sel: list[dict]) -> dict:
    n, t = len(sel), [f for f in sel if f["tested"]]
    m, mt = sum(f["missed"] for f in sel), sum(f["missed"] for f in t)
    return {"fills": n, "missed": m, "share": m / n if n else None, "tested": len(t), "tested_missed": mt,
            "tested_share": mt / len(t) if t else None}


def change(sel: list[dict], cost: float) -> dict:
    """The change in net bps a covered fill: funding on the reached ones, the whole net of the missed ones."""
    n = len(sel)
    fund = -math.fsum(f["fund"] for f in sel if not f["missed"]) / n * 1e4
    lost = -math.fsum(f["gross"] - cost for f in sel if f["missed"]) / n * 1e4
    return {"net": math.fsum(f["gross"] - cost for f in sel) / n * 1e4, "funding": fund, "missed": lost, "total": fund + lost}


def later(cov: list[dict], days: dict[str, dict]) -> dict:
    """Added after the run, deciding nothing: the change by year, how far the missed bids were missed (the day's low over the
    fill level, bps), the coin days on which Hyperliquid went deepest below spot's own fall."""
    gap = [(days[f["coin"]][f["fill_t"] - f["fill_t"] % DAY_US], f) for f in cov if f["missed"]]
    gap = [(d["hl_low"] / (f["entry"] * d["ratio"] * (1 - s1.THROUGH)) - 1) * 1e4 for d, f in gap]
    deep = sorted(((d["hl"] - d["spot"], c, t, d) for c, x in days.items() for t, d in x.items() if d["full"]), key=lambda z: z[:3])[:12]
    return {"years": {y: change([f for f in cov if day_of(f["fill_t"])[:4] == y], s1.COST) for y in sorted({day_of(f["fill_t"])[:4] for f in cov})},
            "gap": {"p50": float(np.median(gap)) if gap else None, "within_10": sum(g < 10 for g in gap), "within_25": sum(g < 25 for g in gap),
                    "over_100": sum(g > 100 for g in gap)},
            "deepest": [{"coin": c, "day": day_of(t), "spot": d["spot"], "hl": d["hl"],
                         "fills": sum(f["coin"] == c and f["fill_t"] // DAY_US == t // DAY_US for f in cov)} for _, c, t, d in deep]}


def brief(c: dict) -> dict:
    return {x: c[x] for x in ("leverage", "cost_bps", "liquidations", "lowest_ratio", "lowest_at", "dd_low", "net_year")} | {
        "events": [{"at": e["at"], "positions": e["positions"], "ratio": e["ratio"], "ratio_closes": e["ratio_closes"]}
                   for e in c["events"]]}


def equity(c: dict) -> dict:
    """stinkbid_capital.needs' equities in EUR, without its order sizes."""
    lower = k.lower_year(c["weeks"])
    return {"net_year": c["net_year"], "mean": k.GOAL_EUR * 12 / c["net_year"] if c["net_year"] > 0 else None,
            "lower_year": lower, "lower": k.GOAL_EUR * 12 / lower if lower > 0 else None, "liquidations": c["liquidations"]}


def apart(a, b, at: str = "") -> float:
    """The largest relative distance of two results' numbers; stops at anything more than a double's rounding."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return max([apart(a[x], b[x], f"{at}.{x}") for x in a], default=0.0)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return max([apart(x, y, f"{at}[{i}]") for i, (x, y) in enumerate(zip(a, b))], default=0.0)
    num = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b))
    d = 0.0 if a == b else abs(a - b) / max(abs(a), abs(b)) if num else math.inf
    if d > SAME:
        raise SystemExit(f"{NAME}: {at} is {a!r}, stored {b!r}: the stored numbers do not come back, no result")
    return d


def reading(miss: dict, chg: float, cells: list[dict], denied: float | None, touches: int) -> dict:
    """The registered reading, in its order. cells: the accounts with their version; denied: of the touches the daily low
    calls reached, the share the minutes deny."""
    def liq(v, lev):
        return any(c["liquidations"] for c in cells if c["version"] == v and c["leverage"] in lev)
    decides = touches >= MIN_TOUCH
    worse = {"missed at least 10 %": miss["share"] >= WORSE_MISS, "change at or below -10 bps": chg <= WORSE_BPS,
             "a liquidation at 2x, low hour": liq("hour", (2,))}
    fine = {"missed at most 5 %": miss["share"] <= OK_MISS,
            "missed at most 10 % of the tested": miss["tested_share"] is not None and miss["tested_share"] <= OK_TESTED,
            "change above -5 bps": chg > OK_BPS, "no liquidation in either version": not liq("hour", (1, 2)) and not liq("day", (1, 2)),
            "the minutes deny at most 10 %": not decides or denied <= OK_DENIED}
    label = "worse at the venue" if any(worse.values()) else "carries over" if all(fine.values()) else "cannot be told from daily lows"
    return {"label": label, "worse": worse, "carries": fine, "check_decides": decides}


# ---------------------------------------------------------------- the method's check

def venue_minutes(root: Path, coin: str) -> pl.DataFrame:
    return (pl.scan_parquet(root / "free" / "hl_candles" / "m1.parquet")
            .filter((pl.col("coin") == hl(coin)) & (pl.col("ts_us") < CHECK_END)).unique("ts_us", keep="first").sort("ts_us")
            .select(pl.col("ts_us").alias("t"), "open", "low", "close").collect())


def touches(coin: str, m: dict, own: pl.DataFrame, days: dict[int, dict], lo: int) -> list[dict]:
    """Every hour and level whose bid spot's low reached, on days with a basis: the daily answer, the minutes' answer on the
    scaled bid, the answer on a bid under Hyperliquid's own last close (None without one)."""
    hr, t, low, close = s1.hours(m), own["t"].to_numpy(), own["low"].to_numpy(), own["close"].to_numpy()
    out = []
    for lev in s1.LEVELS:
        taken = {f["fill_t"] - f["fill_t"] % HOUR_US for f in s1.simulate(m, lev, hr)}
        bid = hr["ref"] * (1 - lev)
        for i in np.flatnonzero((hr["low"] <= bid * (1 - s1.THROUGH)) & (hr["start"] >= lo)):
            h = int(hr["start"][i])
            d = days.get(h - h % DAY_US)
            a, b = np.searchsorted(t, [h, h + HOUR_US])
            if d is None or a == b:
                continue
            at = bid[i] * d["ratio"] * (1 - s1.THROUGH)
            ref = close[a - 1] if a and t[a - 1] >= h - HOUR_US else None
            out.append({"coin": coin, "level": lev, "hour": h, "fill": h in taken, "tested": d["hour"] == h,
                        "daily": bool(d["hl_low"] <= at), "minutes": bool(low[a:b].min() <= at),
                        "own": None if ref is None else bool(low[a:b].min() <= ref * (1 - lev) * (1 - s1.THROUGH))})
    return out


def answers(rows: list[dict]) -> dict:
    yes, no = [r for r in rows if r["daily"]], [r for r in rows if not r["daily"]]
    return {"touches": len(rows), "days": len({r["hour"] // DAY_US for r in rows}), "daily_yes": len(yes),
            "denied": sum(not r["minutes"] for r in yes), "denied_own": sum(r["own"] is False for r in yes), "daily_no": len(no),
            "no_but_minutes": sum(r["minutes"] for r in no), "no_but_own": sum(r["own"] is True for r in no),
            "minutes_no": sum(not r["minutes"] for r in rows), "own_no": sum(r["own"] is False for r in rows)}


def method(root: Path, hist: Path, coins: tuple[str, ...]) -> dict:
    rows, day, cell, gone, off = [], [], [], [], []
    for c in coins:
        lo, own = CHECK_FROM[c], venue_minutes(root, c)
        files = sorted((hist / f"symbol={c}USDT").glob("*.parquet"))
        spot = day_table(minutes(files[-3 * 31:], CHECK_END))
        real = {t: x for t, x in day_table(own.select("t", "open", "low")).items() if t >= lo and x["n"] >= FULL}
        venue = {t: x for t, x in venue_days(root, c, lo, CHECK_END).items() if t in real}
        days, g = both(c, spot, venue)
        gone += g
        rows += touches(c, s1.load(c, hist, CHECK_END), own, days, lo)
        for t, d in days.items():
            if not d["full"] or real[t]["open"] is None:
                continue
            x = real[t]["low"] / real[t]["open"] - 1
            day.append({"spot": d["spot"], "hl": x})
            cell.append({"spot": d["spot"], "hl": d["hl"]})
            off.append(max(abs(real[t]["low"] / venue[t]["low"] - 1), abs(real[t]["open"] / venue[t]["open"] - 1)))
    return {"all": answers(rows), "fills": answers([r for r in rows if r["fill"]]),
            "tested": answers([r for r in rows if r["tested"]]), "depth_minutes": spread(day), "depth_candles": spread(cell),
            "only_minutes": only(day), "only_candles": only(cell), "no_basis": gone,
            "candle_off": {"days": len(off), "same": sum(x < 1e-9 for x in off), "largest": max(off, default=None)}}


# ---------------------------------------------------------------- the run

def rebuild(hist: Path) -> tuple[list[dict], dict[str, dict]]:
    """The stored fills again with their minute paths, and every coin's spot days; stops when a field differs."""
    raw, fills, spot = [], [], {}
    for c in k.COINS:
        m = s1.load(c, hist, s1.VALID[1])
        a = [f for f in s1.run_all({c: m}) if f["fill_t"] >= s1.VALID[0]]
        raw += [dict(f) for f in a]
        k.paths(m, a, s1.VALID[0])
        fills += a
        del m
        spot[c] = day_table(minutes(sorted((hist / f"symbol={c}USDT").glob("*.parquet")), CUT))
    check = {n: k.same_as_stored(raw, RESULTS / f"{n}.json", cs) for n, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", x17.COINS))}
    if not all(v["equal"] and v["fills"] == k.EXPECT[n] for n, v in check.items()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    return sorted(fills, key=lambda f: (f["fill_t"], f["coin"], f["level"])), spot


def by_year(fills: list[dict]) -> list[dict]:
    """Fills before the lockbox and the covered ones, per coin and calendar year."""
    n, c = (Counter((f["coin"], day_of(f["fill_t"])[:4]) for f in fills if on(f)) for on in (lambda f: True, lambda f: f["covered"]))
    years = sorted({y for _, y in n})
    return [{"coin": coin, "years": {y: [c[coin, y], n[coin, y]] for y in years}} for coin in k.COINS]


def cascades(fills: list[dict], days: dict[str, dict], worst: list[dict]) -> list[dict]:
    """The stored deepest cascades: the coin days of their own fills on both venues."""
    out = []
    for w in worst:
        a = (int(datetime.strptime(w["start"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()) * 10**6 - s1.VALID[0]) // MIN_US
        fs = [f for f in fills if a <= f["a"] < a + w["minutes"]]
        cov = [f for f in fs if f["covered"]]
        rows = [days[c][d] for c, d in sorted({(f["coin"], f["fill_t"] - f["fill_t"] % DAY_US) for f in cov})]
        out.append({"start": w["start"], "depth_usd": w["depth_usd"], "fills": len(fs), "covered": len(cov),
                    "missed": sum(f["missed"] for f in cov), **spread([d for d in rows if d["full"]])})
    return out


def run(root: Path, hist: Path) -> dict:
    fills, spot = rebuild(hist)
    stored = json.loads((RESULTS / f"{k.NAME}.json").read_text(encoding="utf-8"))
    n = (s1.VALID[1] - s1.VALID[0]) // MIN_US
    plain = lambda x: json.loads(json.dumps(x, default=float))
    base, off = {}, apart(plain(k.concurrency(fills, n)), stored["concurrency"], "concurrency")
    for c in stored["cells"]:
        if c["leverage"] in LEVERAGE:
            x = base[c["cost"], c["leverage"]] = k.account(fills, c["leverage"], k.COSTS[c["cost"]], n)
            off = max(off, apart(plain(x), {y: c[y] for y in x}, f"{c['leverage']}x {c['cost']}"))
    print(f"4,607 fills and 4 accounts come back as stored (largest relative difference {off:.1g})", flush=True)

    # from here on Hyperliquid's prices and rates
    days, gone, missing, unknown = {}, [], 0, 0
    for c in k.COINS:
        days[c], g = both(c, spot[c], venue_days(root, c))
        gone += g
    old = [f for f in fills if f["fill_t"] < CUT]
    reach(old, days)
    cov = [f for f in old if f["covered"]]
    rates, settled = {c: funding(root, c) for c in k.COINS}, 0
    for f in cov:
        f["fund"], s, m = pays(f, rates[f["coin"]])
        settled, missing, unknown = settled + s, missing + m, unknown + (f["fund"] is None)
    known = [f["fund"] for f in cov if f["fund"] is not None]
    mean = math.fsum(known) / len(known)
    for f in fills:
        if f.get("fund") is None:
            f["fund"] = mean

    cells = [{"version": "stored", "cost": q, **brief(c)} for (q, _), c in base.items()]
    for v in ("day", "hour"):
        low = [lowered(f, days[f["coin"]], v == "hour") for f in fills]
        cells += [{"version": v, "cost": q, **brief(k.account(low, lev, k.COSTS[q], n))} for q, lev in base]
    paid = [{**f, "gross": f["gross"] - f["fund"]} for f in fills]
    left = [f for f in paid if not f.get("missed")]
    eq = [{"leverage": lev, "case": w, **equity(c)} for lev in LEVERAGE for w, c in (
        ("as stored", base["20", lev]), ("with funding", k.account(paid, lev, k.COSTS["20"], n)),
        ("with funding, without the missed fills", k.account(left, lev, k.COSTS["20"], n)))]

    every = [d for c in k.COINS for d in days[c].values() if d["full"]]
    pairs = sorted({(f["coin"], f["fill_t"] - f["fill_t"] % DAY_US) for f in cov})
    crash, by = s1._us("2025-10-10"), {c: [f for f in cov if f["coin"] == c] for c in k.COINS}
    chk, miss, chg = method(root, hist, k.COINS), share(cov), {q: change(cov, c) for q, c in k.COSTS.items()}
    a = chk["all"]
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": 0, "same": off,
            "reading": reading(miss, chg["9"]["total"], cells, a["denied"] / a["daily_yes"] if a["daily_yes"] else None, a["daily_yes"]),
            "before_cut": len(old), "coverage": by_year(old), "no_basis": gone, "missed": miss, "change": chg,
            "coins": {c: share(x) | {"fund": math.fsum(f["fund"] for f in x) / len(x) * 1e4 if x else None} for c, x in by.items()},
            "levels": {f"{d:.0%}": share([f for f in cov if f["level"] == d]) for d in s1.LEVELS},
            "years": {y: share([f for f in cov if day_of(f["fill_t"])[:4] == y]) for y in sorted({day_of(f["fill_t"])[:4] for f in cov})},
            "missed_fills": [[f["coin"], f["level"], k.stamp(f["fill_t"]), f["tested"], f["net"] * 1e4] for f in cov if f["missed"]],
            "missed_net": float(np.mean([f["net"] for f in cov if f["missed"]]) * 1e4) if miss["missed"] else None,
            "funding": {"mean": mean * 1e4, "median": float(np.median(known) * 1e4), "p10": float(np.quantile(known, 0.1) * 1e4),
                        "p90": float(np.quantile(known, 0.9) * 1e4), "settlements": settled, "missing": missing, "unknown": unknown},
            "basis": {c: [float(np.quantile([d["off"] for d in days[c].values()], p) * 1e4) for p in (0.1, 0.5, 0.9)] for c in k.COINS if days[c]},
            "depth": {"all coin days": spread(every), "days with a covered fill": spread([days[c][d] for c, d in pairs if days[c][d]["full"]])},
            "only": only(every), "cascades": cascades(old, days, [w for w in stored["concurrency"]["worst"] if w["start"] < "2026-07-01"]),
            "crash": [{"coin": c, "fills": sum(f["fill_t"] // DAY_US == crash // DAY_US for f in by[c]),
                       "missed": sum(f["missed"] for f in by[c] if f["fill_t"] // DAY_US == crash // DAY_US),
                       **{x: days[c][crash][x] for x in ("spot", "hl", "g", "off")}} for c in k.COINS if crash in days[c]],
            "accounts": cells, "equity": eq, "check": chk, "later": later(cov, days)}


# ---------------------------------------------------------------- the results file

HEAD = f"""# The stink bids against Hyperliquid's own daily lows and funding

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, a second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _p(x, f="{:.1%}") -> str:
    return "n/a" if x is None else f.format(x)


def _depth(name: str, d: dict) -> list:
    if not d["days"]:
        return [name, 0] + ["n/a"] * 8
    return [name, f"{d['days']:,}", *(f"{d[x]:+.0f}" for x in ("spot", "hl", "diff", "p10", "p50", "p90")), _p(d["deeper"]), _p(d["deeper_100"])]


DEPTH = ["coin days", "number", "spot", "Hyperliquid", "difference", "10th", "median", "90th percentile", "deeper there", "by over 100 bps"]


def _miss(name: str, s: dict) -> list:
    return [name, f"{s['fills']:,}", s["missed"], _p(s["share"]), f"{s['tested']:,}", s["tested_missed"], _p(s["tested_share"])]


MISS = ["", "covered fills", "surely missed", "share", "tested", "missed of them", "share"]


def markdown(o: dict) -> str:
    r, m, f, c, tab = o["reading"], o["missed"], o["funding"], o["check"], k._tab
    yes = lambda b: "yes" if b else "no"
    years = list(o["coverage"][0]["years"])
    out = [f"Generated {o['generated']}. 0 trials. Before any Hyperliquid price the 4,607 fills came back equal in every field and "
           f"`{k.NAME}`'s cascades and accounts at 1x and 2x within {o['same']:.1g}.", "", f"## Reading: {r['label']}", ""]
    out += tab(["condition", "holds"], [[f"worse: {n}", yes(v)] for n, v in r["worse"].items()]
               + [[f"carries over: {n}", yes(v)] for n, v in r["carries"].items()])
    out += ["", "## Coverage", "", f"{m['fills']:,} of the {o['before_cut']:,} fills before 2026-07-01. Per coin and year covered / all:", ""]
    tot = {y: [sum(x["years"][y][i] for x in o["coverage"]) for i in (0, 1)] for y in years}
    out += tab(["coin", *years], [[x["coin"], *("{} / {}".format(*x["years"][y]) for y in years)] for x in o["coverage"]]
               + [["all", *("{} / {}".format(*tot[y]) for y in years)]])
    out += ["", f"Coin days with volume but no basis: {len(o['no_basis'])}"
            + ("." if not o["no_basis"] else ": " + ", ".join(f"{g['coin']} {g['day']} ({g['why']}" + (f", {g['off']:+.1%}" if g["off"] is not None else "") + ")"
                                                             for g in o["no_basis"]) + ".")]
    out += ["", "## Reached or missed", "", "Tested: spot's low of the day lies in the fill's own hour, so a miss cannot hide behind another hour.", ""]
    out += tab(MISS, [_miss("all", m)] + [_miss(n, s) for g in ("levels", "years", "coins") for n, s in o[g].items()])
    out += ["", f"The missed fills made {_p(o['missed_net'], '{:+.1f}')} bps net each on spot (9 bps)."]
    out += ["", "## The change in net bps a covered fill", ""]
    out += tab(["cost bps", "net as stored", "funding", "missed fills", "change"],
               [[q, f"{x['net']:+.1f}", f"{x['funding']:+.2f}", f"{x['missed']:+.2f}", f"{x['total']:+.2f}"] for q, x in o["change"].items()])
    out += ["", f"Funding a long paid over a hold: mean {f['mean']:+.2f} bps, median {f['median']:+.2f}, 10th to 90th percentile {f['p10']:+.2f} to "
            f"{f['p90']:+.2f}; {f['settlements']:,} settlements, {f['missing']} missing hours filled, {f['unknown']} fills before their coin's "
            "first settlement at the mean. Per coin: " + ", ".join(f"{n} {x['fund']:+.1f}" for n, x in o["coins"].items() if x["fund"] is not None) + "."]
    out += ["", "## Depth of the day's low", "", "In bps of each venue's own open; the difference is Hyperliquid's less spot's, below 0 it went deeper.", ""]
    out += tab(DEPTH, [_depth(n, d) for n, d in o["depth"].items()])
    out += ["", "Coin days that fell so far below their open:", ""]
    out += tab(["fall", "on both", "only on Hyperliquid", "only on spot"], [[f"{x['fall']:.0%}", x["both"], x["hl_only"], x["spot_only"]] for x in o["only"]])
    out += ["", f"The deepest cascades of `{k.NAME}` before 2026-07-01, the coin days of their own covered fills:", ""]
    out += tab(["start (UTC)", "depth USD", "fills", "covered", "missed", *DEPTH[1:]],
               [[w["start"], f"{w['depth_usd']:.2f}", w["fills"], w["covered"], w["missed"], *_depth("", w)[1:]] for w in o["cascades"]])
    out += ["", "2025-10-10 (basis: Hyperliquid's open over spot's at 00:00, bps; g: the factor on the marks, only below 1 used):", ""]
    out += tab(["coin", "covered fills", "missed", "spot's low", "Hyperliquid's low", "difference in points", "g", "basis"],
               [[x["coin"], x["fills"], x["missed"], f"{x['spot']:.1%}", f"{x['hl']:.1%}", f"{(x['hl'] - x['spot']) * 100:+.1f}", f"{x['g']:.3f}",
                 f"{x['off'] * 1e4:+.0f}"] for x in o["crash"]])
    out += ["", "Basis at 00:00 in bps, 10th / 50th / 90th percentile: "
            + ", ".join(f"{n} {a:+.0f} / {b:+.0f} / {d:+.0f}" for n, (a, b, d) in o["basis"].items()) + "."]
    out += ["", "## The accounts at the venue's lows", "", "Every stored fill kept, 5 % maintenance as a stand-in. Worst drop in % of the starting equity.", ""]
    out += tab(["marks", "leverage", "cost bps", "lowest margin ratio", "at", "worst drop", "liquidations"],
               [[VERSIONS[x["version"]], f"{x['leverage']}x", x["cost"], _p(x["lowest_ratio"]), x["lowest_at"], _p(x["dd_low"]), x["liquidations"]]
                for x in o["accounts"]])
    ev = [f"{VERSIONS[x['version']]}, {x['leverage']}x, {x['cost']} bps: {e['at']}, {e['positions']} positions, ratio {e['ratio']:.1%} at the lows, "
          f"{e['ratio_closes']:.1%} at the closes" for x in o["accounts"] for e in x["events"]]
    out += ["", "Liquidations: " + ("; ".join(ev) if ev else "none") + "."]
    out += ["", "## Equity for 180 EUR a month at 20 bps", ""]
    eur = lambda x: "none is enough" if x is None else f"{x:,.0f}"
    out += tab(["leverage", "case", "net a year per 100", "EUR, mean", "EUR, lower end"],
               [[f"{e['leverage']}x", e["case"], f"{e['net_year'] * 100:.2f}", eur(e["mean"]), eur(e["lower"])] for e in o["equity"]])
    out += ["", "## The method's check on Hyperliquid's real minutes", "", "BTC, ETH and SOL 2026-11-29 to 12-26, the others from 12-07. A touch: an hour and "
            "level whose bid spot's low reached. Scaled bid: by the 00:00 basis; own bid: under Hyperliquid's own last close, as F1 sets it.", ""]
    out += tab(["set", "touches", "UTC days", "daily low says yes", "minutes deny it", "own bid denies it", "daily low says no", "minutes say yes", "own bid says yes"],
               [[n, *(c[x][y] for y in ("touches", "days", "daily_yes", "denied", "denied_own", "daily_no", "no_but_minutes", "no_but_own"))]
                for n, x in (("all touches", "all"), ("S1's fills", "fills"), ("tested", "tested"))])
    z = c["candle_off"]
    out += ["", f"Minutes and daily candle give the same open and low on {z['same']} of {z['days']} coin days (largest difference "
            f"{_p(z['largest'], '{:.2%}')}). {'The check decides (20 touches or more).' if r['check_decides'] else 'Under 20 touches with a yes: the check decides nothing.'}", ""]
    out += tab(DEPTH, [_depth("from the minutes", c["depth_minutes"]), _depth("from the candles", c["depth_candles"])])
    out += [""] + tab(["fall", "on both", "only on Hyperliquid", "only on spot"],
                      [[f"{x['fall']:.0%}, {n}", x["both"], x["hl_only"], x["spot_only"]] for n, y in (("minutes", "only_minutes"), ("candles", "only_candles"))
                       for x in c[y]])
    w = o["later"]
    out += ["", "## Added after the run, decides nothing", "", "The change by year at 9 bps:", ""]
    out += tab(["year", "net as stored", "funding", "missed fills", "change"],
               [[y, f"{x['net']:+.1f}", f"{x['funding']:+.2f}", f"{x['missed']:+.2f}", f"{x['total']:+.2f}"] for y, x in w["years"].items()])
    out += ["", f"The day's low stood a median {_p(w['gap']['p50'], '{:.0f}')} bps above the level of the {m['missed']} missed fills; under 10 bps in "
            f"{w['gap']['within_10']}, under 25 in {w['gap']['within_25']}, over 100 in {w['gap']['over_100']}.", "",
            "The coin days on which Hyperliquid fell furthest below spot's own fall:", ""]
    out += tab(["coin", "day", "covered fills", "spot's low", "Hyperliquid's low"],
               [[x["coin"], x["day"], x["fills"], f"{x['spot']:.1%}", f"{x['hl']:.1%}"] for x in w["deepest"]])
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(data.ROOT, data.ROOT / "hist" / "binance_spot" / "klines_1m"), indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
