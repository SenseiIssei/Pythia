"""The stink bids on Hyperliquid's own hourly candles: the fills the venue denies and the fills only it gives.

Pre-registered in results/stinkbid_hl_hours_prereg.md; results in results/stinkbid_hl_hours.md and .json. The window's 416
stored fills of S1 and X17 come back first, then the same rule runs on hours, each fill with a low and a high bound, since an
hour cannot order what happens inside it. The method's error, Binance's hours against its minutes, is measured before a price
of Hyperliquid is read; over 10 bps a fill the study stops there with "cannot be told". Otherwise both venues' hours are
compared: shared and one-sided fills, income a month, bands by UTC day. A measurement on a known window: 0 trials, no key,
order or book, nothing after 2026-11-30.

    python -m lab.experiments.stinkbid_hl_hours              the run, then
    python -m lab.experiments.stinkbid_hl_hours_check        the second program, which must agree
    python -m lab.experiments.stinkbid_hl_hours --report     the tables of results/stinkbid_hl_hours.md again from the .json
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from . import director_common as dc
from . import stinkbid_capital as k
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17

NAME = "stinkbid_hl_hours"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
HOUR_US, DAY_US = s1.HOUR_US, 24 * s1.HOUR_US

# the pre-registered numbers
LO, HI = s1._us("2026-06-02"), s1.VALID[1]       # fills of the window; nothing is read from HI on
STORED = 416
HOLD = s1.HOLD_MIN // 60                         # the exit minute lies in hour H + HOLD
MAX_ERROR = 10.0                                 # bps a fill, Binance's hours less its minutes
SHARE = 0.10                                     # of Binance's hours' income
OLD = -11.2                                      # stinkbid_hl_lows' change, bps a covered fill
DRAWS, SEED = 10_000, 20261229
MONTH = 30.4375
DAYS = (HI - LO) // DAY_US
COSTS = k.COSTS
SOURCES = {"minutes": "Binance, minutes", "binance": "Binance, hours", "hl": "Hyperliquid, hours"}


def hl(coin: str) -> str:
    return x17.HL_NAME.get(coin, coin)


# ---------------------------------------------------------------- the rule on hours

def to_hours(m: dict, t0: int) -> dict:
    """A coin's minutes put together to hours from t0 on: start, high, low, last close."""
    hr = s1.hours(m)
    on = hr["start"] >= t0
    return {"t": hr["start"][on], "h": np.maximum.reduceat(m["h"], hr["first"])[on], "l": hr["low"][on],
            "c": m["c"][hr["end"] - 1][on]}


def whole(x: dict, t0: int, hi: int, name: str) -> dict:
    """The hours as they are when none is missing from t0 up to hi; else no result."""
    if not np.array_equal(x["t"], np.arange(t0, hi, HOUR_US)):
        raise SystemExit(f"{NAME}: {name} lacks an hour, no result")
    return x


def simulate(x: dict, d: float) -> list[dict]:
    """Every fill of one coin's level d on hours without a gap, the slot freed by the low bound. low, high: the gross of both
    bounds; high_after: the high bound when the target is not reached inside the fill's hour; how, k: the low bound's exit."""
    t, h, lows, c = x["t"], x["h"], x["l"], x["c"]
    bid = np.r_[np.nan, c[:-1]] * (1 - d)
    out, free, last = [], 0, len(t) - 1
    for i in np.flatnonzero(lows <= bid * (1 - s1.THROUGH)):
        if i < free:
            continue
        entry = float(bid[i])
        tp = entry * (1 + s1.TP)
        at = tp * (1 + s1.THROUGH)
        hit = np.flatnonzero(h[i + 1:i + HOLD] >= at)            # hours wholly inside the hold
        if len(hit):
            n, how, low, after = int(hit[0]) + 1, "tp", tp, tp
        else:
            n, how = HOLD, "time" if i + HOLD <= last else "end"
            ends = [float(c[min(i + j, last)]) for j in (HOLD - 1, HOLD)]
            low, after = min(tp, *ends), min(tp, max(ends))
            if i + HOLD <= last and h[i + HOLD] >= at:
                after = tp
        out.append({"level": d, "t": int(t[i]), "entry": entry, "low": low / entry - 1, "high_after": after / entry - 1,
                    "high": (tp if h[i] >= at else after) / entry - 1, "how": how, "k": n})
        free = i + n + 1
    return out


def on_hours(xs: dict[str, dict]) -> list[dict]:
    """The window's fills of all coins and levels on one venue's hours."""
    out = [{"coin": c, **f} for c, x in xs.items() for d in s1.LEVELS for f in simulate(x, d) if LO <= f["t"] < HI]
    return sorted(out, key=lambda f: (f["t"], f["coin"], f["level"]))


def key(f: dict) -> tuple:
    return f["coin"], f["level"], f["t"]


# ---------------------------------------------------------------- numbers by UTC day

def by_day(fills: list[dict], v: str = "low") -> tuple[np.ndarray, np.ndarray]:
    """(sum of the gross, number of fills) per day of the window."""
    d = np.array([(f["t"] - LO) // DAY_US for f in fills], dtype=np.int64)
    return np.bincount(d, [f[v] for f in fills], DAYS) if len(d) else np.zeros(DAYS), np.bincount(d, minlength=DAYS)


def draws() -> np.ndarray:
    return np.random.default_rng(SEED).integers(0, DAYS, (DRAWS, DAYS))


def band(v: np.ndarray) -> list[float]:
    return [float(q) for q in np.quantile(v, [0.025, 0.975])]


def t_of(value: float, u: np.ndarray) -> float | None:
    """value over the clustered error of the day sums u of its residuals."""
    g = len(u)
    se = math.sqrt(g / (g - 1) * float(u @ u)) if g > 1 else 0.0
    return value / se if se > 1e-15 else None


def mean(fills: list[dict], cost: float, v: str = "low") -> dict:
    """Count, net bps a fill, its t by day, days and coins of a group of fills."""
    if not fills:
        return {"fills": 0, "net": None, "t": None, "days": 0, "coins": 0}
    s, n = by_day(fills, v)
    m, on = float(s.sum() / n.sum()) - cost, n > 0
    return {"fills": len(fills), "net": m * 1e4, "t": t_of(m, (s - n * (m + cost))[on] / n.sum()), "days": int(on.sum()),
            "coins": len({f["coin"] for f in fills})}


def less(a: list[dict], b: list[dict], idx: np.ndarray, va: str = "low", vb: str = "low") -> dict:
    """Mean net a fill of a less b's in bps (a cost drops out), each over its own fills, with the band and t by day."""
    (sa, na), (sb, nb) = by_day(a, va), by_day(b, vb)
    ma, mb = sa.sum() / na.sum(), sb.sum() / nb.sum()
    on = (na > 0) | (nb > 0)
    u = ((sa - na * ma) / na.sum() - (sb - nb * mb) / nb.sum())[on]
    with np.errstate(invalid="ignore"):
        each = sa[idx].sum(1) / na[idx].sum(1) - sb[idx].sum(1) / nb[idx].sum(1)
    return {"bps": float(ma - mb) * 1e4, "t": t_of(float(ma - mb), u), "band": band(each[np.isfinite(each)] * 1e4), "days": int(on.sum())}


def income(fills: list[dict], cost: float, v: str = "low") -> float:
    """USD a month on the 510 plus 90 USD book: 10 USD an order, full cash behind every bid."""
    return s1.ORDER_USD * math.fsum(f[v] - cost for f in fills) * MONTH / DAYS


def income_change(a: list[dict], b: list[dict], cost: float, idx: np.ndarray, v: str = "low") -> dict:
    """a's income a month less b's, its band and t over all days of the window, and its share of b's absolute income."""
    (sa, na), (sb, nb) = by_day(a, v), by_day(b, v)
    d = ((sa - na * cost) - (sb - nb * cost)) * s1.ORDER_USD * MONTH / DAYS
    base = abs(income(b, cost, v))
    return {"usd": float(d.sum()), "share": float(d.sum()) / base if base else None, "band": band(d[idx].sum(1)),
            "t": t_of(float(d.sum()), d - d.mean())}


# ---------------------------------------------------------------- the method's error, Binance alone

def method(hours: list[dict], minutes: list[dict], idx: np.ndarray) -> dict:
    """Binance's hours, low bound, less its minutes, and where the difference comes from. minutes: S1's fills with t (the
    fill's hour) and low (the gross), so that both sets read alike."""
    mine, real = {key(f): f for f in hours}, {key(f): f for f in minutes}
    both = [(mine[x], f) for x, f in real.items() if x in mine]

    def part(f):
        if f["how"] != "tp":
            return "no target in the minutes"
        n = (f["exit_t"] - f["t"]) // HOUR_US
        return "target in the fill's hour" if n == 0 else "target in the sixth hour after" if n == HOLD else "target in between"
    rows = []
    for p in ("target in the fill's hour", "target in between", "target in the sixth hour after", "no target in the minutes"):
        sel = [(a, b) for a, b in both if part(b) == p]
        rows.append({"part": p, "fills": len(sel), "minutes": float(np.mean([b["low"] for _, b in sel]) - s1.COST) * 1e4 if sel else None,
                     "hours": float(np.mean([a["low"] for a, _ in sel]) - s1.COST) * 1e4 if sel else None,
                     "adds": math.fsum(a["low"] - b["low"] for a, b in sel) / len(real) * 1e4})
    e = less(hours, minutes, idx)
    return {**e, "stop": abs(e["bps"]) > MAX_ERROR, "minutes": mean(minutes, s1.COST), "hours_low": mean(hours, s1.COST),
            "hours_high": mean(hours, s1.COST, "high"), "shared": len(both), "rows": rows,
            "only_hours": mean([f for x, f in mine.items() if x not in real], s1.COST),
            "only_minutes": mean([f for x, f in real.items() if x not in mine], s1.COST),
            "inside": sum(a["low"] - 1e-12 <= b["low"] <= a["high"] + 1e-12 for a, b in both),
            "under": sum(b["low"] < a["low"] - 1e-12 for a, b in both),
            "target_over_high": sum(f["high"] >= s1.TP - 1e-12 for f in hours)}


# ---------------------------------------------------------------- the two venues

def fell(xs: dict[str, dict], f: dict) -> tuple[float, bool]:
    """(the venue's low of the fill's hour under its own reference close, whether it reached its own bid)."""
    x = xs[f["coin"]]
    i = (f["t"] - int(x["t"][0])) // HOUR_US
    ref, low = float(x["c"][i - 1]), float(x["l"][i])
    return low / ref - 1, bool(low <= ref * (1 - f["level"]) * (1 - s1.THROUGH))


def followed(f: dict) -> str:
    return "the bounce" if f["low"] - s1.COST > 0 else "the loss" if f["high_after"] - s1.COST <= 0 else "not told by hours"


def venues(a: list[dict], b: list[dict], minutes: list[dict], xa: dict, xb: dict, idx: np.ndarray) -> dict:
    """Steps 5 to 7. a: Hyperliquid's fills on its hours xa; b: Binance's on xb."""
    ka, kb = {key(f): f for f in a}, {key(f): f for f in b}
    groups = {"shared, at Hyperliquid": [f for x, f in ka.items() if x in kb], "shared, at Binance": [f for x, f in kb.items() if x in ka],
              "only Binance": [f for x, f in kb.items() if x not in ka], "only Hyperliquid": [f for x, f in ka.items() if x not in kb]}
    table = [{"group": g, "why": None if g.startswith("shared") else sum(not fell(xb if g == "only Hyperliquid" else xa, f)[1] for f in fs),
              **{f"{q} {v}": mean(fs, c, v) for q, c in COSTS.items() for v in ("low", "high")}} for g, fs in groups.items()]
    named = [{**{x: f[x] for x in ("coin", "level", "t", "how", "k")}, "hl_fell": fell(xa, f)[0], "bn_fell": fell(xb, f)[0],
              "low": (f["low"] - s1.COST) * 1e4, "high_after": (f["high_after"] - s1.COST) * 1e4, "then": followed(f)}
             for f in groups["only Hyperliquid"] if not fell(xb, f)[1]]
    # per Binance fill, as stinkbid_hl_lows counts it
    n, c = len(b), s1.COST
    (sa, na), (sb, nb) = by_day(a), by_day(b)
    d = (sa - na * c) - (sb - nb * c)
    with np.errstate(invalid="ignore", divide="ignore"):
        each = d[idx].sum(1) / nb[idx].sum(1) * 1e4
    parts = {"only Binance's, lost": -math.fsum(f["low"] - c for f in groups["only Binance"]) / n * 1e4,
             "only Hyperliquid's, gained": math.fsum(f["low"] - c for f in groups["only Hyperliquid"]) / n * 1e4,
             "shared, changed": (math.fsum(f["low"] for f in groups["shared, at Hyperliquid"])
                                 - math.fsum(f["low"] for f in groups["shared, at Binance"])) / n * 1e4}
    return {"table": table, "named": named, "change": less(a, b, idx), "change_high": less(a, b, idx, "high", "high"),
            "per_fill": {"bps": float(d.sum()) / n * 1e4, "band": band(each[np.isfinite(each)]), "parts": parts},
            "income": {q: {"minutes": income(minutes, x), **{f"{s} {v}": income(fs, x, v) for s, fs in (("binance", b), ("hl", a)) for v in ("low", "high")},
                           "change": income_change(a, b, x, idx)} for q, x in COSTS.items()}}


def reading(error: dict, v: dict | None) -> dict:
    """The registered reading and whether stinkbid_hl_lows' number still stands."""
    if error["stop"] or v is None:
        return {"label": "cannot be told", "old": "stands unchecked"}
    x = v["income"]["9"]["change"]
    share, (lo, hi) = x["share"], x["band"]
    label = ("the venue costs" if share is not None and share < -SHARE and hi < 0 else
             "the venue pays" if share is not None and share > SHARE and lo > 0 else "no difference shown")
    lo, hi = v["per_fill"]["band"]
    return {"label": label, "old": "stands" if lo <= OLD <= hi else "replaced"}


# ---------------------------------------------------------------- the run

def venue_hours(root: Path, coin: str, hi: int) -> dict:
    d = (pl.scan_parquet(root / "free" / "hl_perps_1h" / "candles.parquet").filter((pl.col("coin") == hl(coin)) & (pl.col("ts_us") < hi))
         .sort("ts_us").select("ts_us", "high", "low", "close").collect())
    return {"t": d["ts_us"].to_numpy(), **{x[0]: d[x].to_numpy().astype(float) for x in ("high", "low", "close")}}


def first_hours(root: Path) -> dict[str, int]:
    """The coins' first stored Hyperliquid hour; times only, no price."""
    d = (pl.scan_parquet(root / "free" / "hl_perps_1h" / "candles.parquet").filter(pl.col("coin").is_in([hl(c) for c in k.COINS]))
         .group_by("coin").agg(pl.col("ts_us").min()).collect())
    at = dict(d.iter_rows())
    return {c: at[hl(c)] for c in k.COINS}


def rebuild(hist: Path, first: dict[str, int]) -> tuple[list[dict], dict[str, dict]]:
    """The window's stored fills again on Binance's minutes, and every coin's Binance hours; stops when a field differs."""
    fills, xs = [], {}
    for c in k.COINS:
        m = s1.load(c, hist, HI)
        fills += [f for f in s1.run_all({c: m}) if LO <= f["fill_t"] < HI]
        xs[c] = whole(to_hours(m, first[c]), first[c], HI, f"Binance's {c}")
        del m
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    old = [{x: v for x, v in f.items() if x != "vol"} for n, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", x17.COINS))
           for f in json.loads((RESULTS / f"{n}.json").read_text(encoding="utf-8"))["fills"] if LO <= f["fill_t"] < HI and f["coin"] in cs]
    old.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    if len(old) != STORED or json.loads(json.dumps(fills, default=float)) != old:
        raise SystemExit(f"{NAME}: {len(fills)} rebuilt fills are not the {len(old)} stored ones, no number computed")
    return [{**f, "t": f["fill_t"] - f["fill_t"] % HOUR_US, "low": f["gross"]} for f in fills], xs


COLS = ["coin", "level", "t", "entry", "low", "high", "high_after", "how", "k"]


def run(root: Path, hist: Path) -> dict:
    first = first_hours(root)
    minutes, xb = rebuild(hist, first)
    print(f"the window's {len(minutes)} stored fills come back in every field", flush=True)
    idx, b = draws(), on_hours(xb)
    e = method(b, minutes, idx)
    print(f"the method's error: {e['bps']:+.2f} bps a fill, {'stop' if e['stop'] else 'go on'}", flush=True)
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": 0, "days": DAYS,
           "stored": len(minutes), "warm_up": {c: k.stamp(t) for c, t in first.items()}, "error": e,
           "income_minutes": {q: income(minutes, c) for q, c in COSTS.items()}, "venues": None, "cols": COLS,
           "fills": {"binance": [[f[x] for x in COLS] for f in b]}}
    if not e["stop"]:                                            # from here on Hyperliquid's prices
        xa = {c: whole(venue_hours(root, c, HI), first[c], HI, f"Hyperliquid's {c}") for c in k.COINS}
        a = on_hours(xa)
        out["venues"] = venues(a, b, minutes, xa, xb, idx)
        out["fills"]["hl"] = [[f[x] for x in COLS] for f in a]
    return out | {"reading": reading(e, out["venues"])}


# ---------------------------------------------------------------- the results file

HEAD = f"""# The stink bids on Hyperliquid's own hours

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, a second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _b(x, f="{:+.1f}") -> str:
    return "n/a" if x is None else f.format(x)


def _band(x) -> str:
    return f"{x[0]:+.1f} to {x[1]:+.1f}"


def markdown(o: dict) -> str:
    e, r, v, tab = o["error"], o["reading"], o["venues"], k._tab
    out = [f"Generated {o['generated']}. 0 trials. Fills from 2026-06-02 to 2026-11-30, {o['days']} days; the {o['stored']} stored ones came back equal "
           "in every field first.", "", f"## Reading: {r['label']}", "", f"`stinkbid_hl_lows`' {OLD} bps: {r['old']}.", "",
           "## The method's error, Binance alone", "",
           f"Hours, low bound, less minutes: **{e['bps']:+.1f} bps a fill** (band by day {_band(e['band'])}, t {_b(e['t'], '{:.1f}')}, {e['days']} days); "
           f"the limit is {MAX_ERROR:.0f}: {'stop, no price of Hyperliquid was read' if e['stop'] else 'the comparison goes on'}.", ""]
    out += tab(["Binance", "fills", "net bps at 9", "t by day", "days", "coins"],
               [[n, s["fills"], _b(s["net"]), _b(s["t"], "{:.2f}"), s["days"], s["coins"]] for n, s in
                (("minutes, the stored fills", e["minutes"]), ("hours, low bound", e["hours_low"]), ("hours, high bound", e["hours_high"]),
                 ("only on hours, low bound", e["only_hours"]), ("only on minutes", e["only_minutes"]))])
    out += ["", f"Where it comes from, the {e['shared']} fills both have (adds: summed difference over the {o['stored']} fills):", ""]
    out += tab(["in the minutes", "fills", "minutes, net bps", "hours, net bps", "adds bps"],
               [[x["part"], x["fills"], _b(x["minutes"]), _b(x["hours"]), _b(x["adds"], "{:+.2f}")] for x in e["rows"]])
    out += ["", f"The minutes' result lies between the bounds on {e['inside']} of the {e['shared']}, under the low one on {e['under']}. The high bound is the "
            f"full target on {e['target_over_high']} of {e['hours_low']['fills']} fills.", "",
            "Income a month on the 510 plus 90 USD book from the minutes: " + ", ".join(f"{x:.2f} USD at {q} bps" for q, x in o["income_minutes"].items()) + "."]
    if v is None:
        return "\n".join(out)
    c, p = v["change"], v["per_fill"]
    out += ["", "## Hyperliquid's hours less Binance's hours, low bound", "",
            f"Net a fill, each venue over its own fills: {c['bps']:+.1f} bps (band {_band(c['band'])}, t {_b(c['t'], '{:.1f}')}); high bound "
            f"{v['change_high']['bps']:+.1f} ({_band(v['change_high']['band'])}).", "",
            f"Per Binance fill, as `stinkbid_hl_lows` counts: {p['bps']:+.1f} bps (band {_band(p['band'])}): "
            + ", ".join(f"{n} {x:+.1f}" for n, x in p["parts"].items()) + ".", ""]
    out += tab(["fills", "number", "not reached at the other", "days", "coins", *(f"net at {q}, {w} bound" for q in COSTS for w in ("low", "high")), "t by day (9, low)"],
               [[g["group"], g["9 low"]["fills"], _b(g["why"], "{}"), g["9 low"]["days"], g["9 low"]["coins"],
                 *(_b(g[f"{q} {w}"]["net"]) for q in COSTS for w in ("low", "high")), _b(g["9 low"]["t"], "{:.2f}")] for g in v["table"]])
    out += ["", "Income, USD a month on the 510 plus 90 USD book:", ""]
    out += tab(["cost bps", "Binance, minutes", *(f"{SOURCES[s]}, {w}" for s in ("binance", "hl") for w in ("low", "high")), "change, low", "share", "band by day", "t"],
               [[q, f"{x['minutes']:.2f}", *(f"{x[f'{s} {w}']:.2f}" for s in ("binance", "hl") for w in ("low", "high")), f"{x['change']['usd']:+.2f}",
                 _b(x["change"]["share"], "{:+.0%}"), f"{x['change']['band'][0]:+.2f} to {x['change']['band'][1]:+.2f}", _b(x["change"]["t"], "{:.1f}")]
                for q, x in v["income"].items()])
    out += ["", "## The hours in which only Hyperliquid fell", "", "Lows under each venue's own last close; net at 9 bps, low bound, and the high one without a "
            "target inside the fill's hour.", ""]
    out += tab(["hour (UTC)", "coin", "level", "Hyperliquid", "Binance", "low", "high", "what followed"],
               [[k.stamp(x["t"]), x["coin"], f"{x['level']:.0%}", f"{x['hl_fell']:.1%}", f"{x['bn_fell']:.1%}", _b(x["low"], "{:+.0f}"),
                 _b(x["high_after"], "{:+.0f}"), x["then"]] for x in v["named"]]) if v["named"] else ["None."]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(json.dumps(run(data.ROOT, data.ROOT / "hist" / "binance_spot" / "klines_1m"), indent=1, default=float) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
