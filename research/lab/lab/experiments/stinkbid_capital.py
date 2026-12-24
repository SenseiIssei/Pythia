"""What equity, margin and order size the unchanged stink bids need for 180 EUR a month
(results/stinkbid_capital_prereg.md).

Rebuilds the judged fills of S1 (346) and X17 (4,261) with lab.experiments.stinkbid_s1 and stops unless they equal the
stored ones. Then: how many positions stand open at once and the deepest cascades; one margin account over the 20
coins at 1x, 2x and 3x of the resting notional, marked every minute at the low, at 9 and 20 bps; the largest order
under 5 % of a minute's volume, Binance spot scaled to Hyperliquid; the equity 180 EUR a month would take, from the
mean and from the lower end of a bootstrap by week. Six counted trials, registered before the numbers. Measures only:
no rule, coin, level or leverage is chosen; no key, order or book.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkbid_capital     the one run
    python -m lab.experiments.stinkbid_capital --report       results/stinkbid_capital.md again from the .json
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17

NAME = "stinkbid_capital"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, HOUR_US = s1.MIN_US, s1.HOUR_US
DAY_MIN = 1440

# the pre-registered numbers
COINS = s1.COINS + x17.COINS
SLOTS = len(COINS) * len(s1.LEVELS)
EXPECT = {"stinkbid_s1": 346, "stinkbid_x17": 4261}
LEVERAGE = (1, 2, 3)
COSTS = {"9": s1.COST, "20": x17.COST_THIN}
JUDGED = "9"
E0 = 100.0                                      # the account's starting equity; every result is a share of it
MAINT = 0.05                                    # a stand-in: no venue margin table is stored
PART = 0.05                                     # of a minute's traded USD, all the rule's orders in it together
VOL_END = s1._us("2026-12-24")
FULL_DAY = 0.99
GOAL_EUR = 180.0
MAX_EUR = 10_000.0
DRAWS, SEED = 10_000, 0
BUCKETS = ((0, 0), (1, 5), (6, 10), (11, 20), (21, 40), (41, 60))
WINDOWS = (("in sample, to 2023-12-31", s1._us("2022-12-01"), s1._us("2024-01-01")),
           ("validation, 2024-01-01 to 2026-06-30", s1._us("2024-01-01"), s1._us("2026-07-01")),
           ("lockbox, 2026-07-01 to 2026-11-30", s1._us("2026-07-01"), s1._us("2026-12-01")))
TRIALS = [{"id": f"hand:{NAME}:L{lev}_{c}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for c in COSTS for lev in LEVERAGE]


def stamp(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- the fills

def paths(m: dict, fills: list[dict], lo: int) -> None:
    """Per fill, from its fill minute to its exit minute: the grid index of both and every minute's low and close over
    the entry (a missing minute carries the last close)."""
    for f in fills:
        a, b = (f["fill_t"] - lo) // MIN_US, (f["exit_t"] - lo) // MIN_US
        t = lo + np.arange(a, b + 1, dtype=np.int64) * MIN_US
        i = np.searchsorted(m["t"], t, side="right") - 1
        c = m["c"][i]
        f |= {"a": int(a), "b": int(b), "lows": np.where(m["t"][i] == t, m["l"][i], c) / f["entry"],
              "closes": c / f["entry"]}


def same_as_stored(fills: list[dict], ref: Path, coins: tuple[str, ...]) -> dict:
    """The judged fills of these coins against a study's stored ones, every field of S1's record."""
    def judged(rows):
        rows = [{k: v for k, v in f.items() if k != "vol"} for f in rows
                if s1.VALID[0] <= f["fill_t"] < s1.VALID[1] and f["coin"] in coins]
        return sorted(rows, key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    mine = json.loads(json.dumps(judged(fills), default=float))
    theirs = judged(json.loads(ref.read_text(encoding="utf-8"))["fills"])
    return {"fills": len(mine), "stored": len(theirs), "equal": mine == theirs}


# ---------------------------------------------------------------- how many at once

def concurrency(fills: list[dict], n: int, cost: float = s1.COST, lo: int = s1.VALID[0]) -> dict:
    """Open positions per minute, the cascades (unbroken runs of minutes with a position) and the busiest days, with
    10 USD orders and no margin."""
    q = s1.ORDER_USD
    k, u, r = np.zeros(n + 1, dtype=int), np.zeros(n + 1), np.zeros(n + 2)
    for f in fills:
        a, b = f["a"], f["b"]
        k[a:b + 1] += 1
        u[a:b + 1] += q * (f["lows"] - 1)
        r[a] -= q * cost
        r[b + 1] += q * f["gross"]
    cash = np.cumsum(r)
    on = np.r_[False, k > 0]
    start = np.flatnonzero(on[1:] & ~on[:-1])
    end = np.flatnonzero(~on[1:] & on[:-1])                      # the first minute after the run
    at = np.searchsorted(start, [f["a"] for f in fills], side="right") - 1
    own: dict[int, list[dict]] = {}
    for i, f in zip(at, fills):
        own.setdefault(int(i), []).append(f)
    runs = []
    for i, (a, e) in enumerate(zip(start, end)):
        base = cash[a - 1] if a else 0.0
        fs = own[i]
        runs.append({"start": stamp(lo + int(a) * MIN_US), "minutes": int(e - a), "fills": len(fs),
                     "coins": len({f["coin"] for f in fs}), "most": int(k[a:e].max()),
                     "depth_usd": float((cash[a:e] - base + u[a:e]).min()),
                     "net_usd": float(q * sum(f["gross"] - cost for f in fs))})
    k = k[:n]
    held = k[k > 0]
    days = Counter(f["a"] // DAY_MIN for f in fills)
    top = sorted(days, key=lambda d: (-days[d], d))[:10]
    net = sum(f["gross"] - cost for f in fills)
    return {"minutes": n, "share": {f"{x} to {y}" if y else "0": float(((k >= x) & (k <= y)).mean()) for x, y in BUCKETS},
            "held_q": {p: float(np.quantile(held, int(p) / 100)) for p in ("50", "90", "99")} if len(held) else {},
            "most": int(k.max()), "most_usd": float(q * k.max()), "most_at": stamp(lo + int(k.argmax()) * MIN_US),
            "cascades": len(runs), "worst": sorted(runs, key=lambda x: x["depth_usd"])[:20],
            "busy": [{"day": stamp(lo + d * DAY_MIN * MIN_US)[:10], "fills": days[d]} for d in top],
            "busy_fills": sum(days[d] for d in top) / len(fills) if fills else 0.0,
            "busy_net": sum(f["gross"] - cost for f in fills if f["a"] // DAY_MIN in top) / net if net else None}


# ---------------------------------------------------------------- the margin account

def month_hours(lo: int, hours: int) -> set[int]:
    """The grid's hours that open a month."""
    out = set()
    for d in range(0, hours, 24):
        if datetime.fromtimestamp((lo + d * HOUR_US) / 1e6, timezone.utc).day == 1:
            out.add(d)
    return out


def account(fills: list[dict], lev: float, cost: float, n: int, slots: int = SLOTS, lo: int = s1.VALID[0]) -> dict:
    """One cross margin account of E0 over all slots (pre-registration, section 3): orders of lev x E0 / slots, all
    bids of an hour shrunk alike when the free margin does not cover them, marked at every minute's low, income above
    E0 out on the first of the month, a liquidation costs the account and E0 is paid in again."""
    q, hours = lev * E0 / slots, n // 60
    # per minute: notional at the low and at entry; open P&L at the close; margin notional at the close; cash moves
    low, size, upl, mark, move = (np.zeros(n + 2) for _ in range(5))
    by_hour: dict[int, list[dict]] = {}
    for f in fills:
        by_hour.setdefault(f["a"] // 60, []).append(f)
    months = month_hours(lo, hours)
    cash, out, paid_in, refill = E0, 0.0, 0.0, False
    active: list[tuple[dict, float]] = []
    wealth, floor = np.zeros(hours + 1), np.zeros(hours)
    ratio, ratio_at, factors, liq = math.inf, None, [], []
    for h in range(hours):
        a0 = h * 60
        if refill:
            cash, paid_in, refill = cash + E0, paid_in + E0, False
        equity = cash + (upl[a0 - 1] if a0 else 0.0)
        if h in months:
            take = max(0.0, min(cash + move[a0], equity) - E0)      # what cash and equity both hold above E0
            cash, equity, out = cash - take, equity - take, out + take
        active = [(f, x) for f, x in active if f["b"] >= a0]
        if h in by_hour:
            free = equity - (mark[a0 - 1] / lev if a0 else 0.0)
            want = (slots - len(active)) * q / lev
            k = min(1.0, max(0.0, free / want)) if want > 0 else 0.0
            k = 1.0 if k > 1 - 1e-9 else k
            for f in by_hour[h]:
                factors.append(k)
                x, a, b = k * q, f["a"], f["b"]
                if x <= 0:
                    continue
                low[a:b + 1] += x * f["lows"]
                size[a:b + 1] += x
                upl[a:b] += x * (f["closes"][:-1] - 1)
                mark[a:b] += x * f["closes"][:-1]
                upl[b] += x * f["gross"]                            # closed at the end of its exit minute
                move[a] -= x * cost
                move[b + 1] += x * f["gross"]
                active.append((f, x))
        if active or move[a0]:
            w = slice(a0, a0 + 60)
            cum = cash + np.cumsum(move[w])
            eq, nt = cum + low[w] - size[w], low[w]
            open_ = size[w] > 1e-9
            if open_.any():
                r = np.where(open_, eq / np.where(open_, np.maximum(nt, 1e-12), 1.0), np.inf)
                bad = np.flatnonzero(r < MAINT)
                j = int(bad[0]) if len(bad) else int(np.argmin(r))
                if r[j] < ratio:
                    ratio, ratio_at = float(r[j]), stamp(lo + (a0 + j) * MIN_US)
                if len(bad):
                    t = a0 + j
                    hit = sorted(((float(x * (f["lows"][t - f["a"]] - 1)), f["coin"]) for f, x in active
                                  if f["a"] <= t <= f["b"]))
                    loss = Counter()
                    for v, c in hit:
                        loss[c] += v
                    at_close = sum(x * f["closes"][t - f["a"]] for f, x in active if f["a"] <= t <= f["b"])
                    eq_close = float(cum[j]) + at_close - size[t]
                    liq.append({"at": stamp(lo + t * MIN_US), "positions": len(hit), "ratio": float(r[j]),
                                "ratio_closes": float(eq_close / at_close), "equity_before": float(equity),
                                "worst": [[c, v] for c, v in sorted(loss.items(), key=lambda z: z[1])[:5]]})
                    floor[h] = out - paid_in
                    for z in (low, size, upl, mark, move):
                        z[t:] = 0.0                                 # nothing later is booked yet
                    cash, active, refill = 0.0, [], True
                    wealth[h + 1] = out - paid_in
                    continue
            floor[h] = float(eq.min()) + out - paid_in
            cash = float(cum[-1])
        else:
            floor[h] = cash + out - paid_in
        wealth[h + 1] = cash + upl[a0 + 59] + out - paid_in
    wealth[0] = E0
    peak = np.maximum.accumulate(wealth)
    daily = np.diff(wealth[::24]) / E0
    sd = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    years = n / DAY_MIN / 365.25

    def at(us):
        return float(wealth[min(max((us - lo) // HOUR_US, 0), hours)])
    return {"leverage": lev, "cost_bps": cost * 1e4, "order_share": q / E0, "liquidations": len(liq), "events": liq,
            "lowest_ratio": None if ratio == math.inf else ratio, "lowest_at": ratio_at,
            "dd_low": float((peak[:-1] - floor).max() / E0), "dd_close": float((peak - wealth).max() / E0),
            "net_year": float((wealth[-1] - E0) / E0 / years), "sharpe": float(daily.mean() / sd * math.sqrt(365)) if sd else None,
            "smaller": float(np.mean(np.array(factors) < 1)) if factors else 0.0,
            "mean_factor": float(np.mean(factors)) if factors else None,
            "least_factor": float(np.min(factors)) if factors else None,
            "windows": [{"window": w, "net_year": (at(b) - at(a)) / E0 / ((b - a) / (365.25 * 86_400e6))}
                        for w, a, b in WINDOWS],
            "weeks": weeks(wealth)}


def weeks(wealth: np.ndarray) -> list[list[float]]:
    """[days, change of wealth over E0] in blocks of 7 days from the start, the rest as a last short one."""
    edge = list(range(0, len(wealth) - 1, 168)) + [len(wealth) - 1]
    return [[(b - a) / 24, float(wealth[b] - wealth[a]) / E0] for a, b in zip(edge, edge[1:])]


def lower_year(blocks: list[list[float]], draws: int = DRAWS, seed: int = SEED) -> float:
    """2.5th percentile of the net a year per unit of E0, weeks drawn with replacement."""
    x = np.array(blocks)
    i = np.random.default_rng(seed).integers(0, len(x), (draws, len(x)))
    return float(np.quantile(x[i, 1].sum(axis=1) / x[i, 0].sum(axis=1) * 365.25, 0.025))


# ---------------------------------------------------------------- the order size

def volumes(coin: str, hist: Path, until: int) -> tuple[np.ndarray, np.ndarray]:
    """Binance spot's minutes of one coin (open time, traded USD), one row a minute as s1.load keeps them."""
    import polars as pl
    files = sorted((hist / f"symbol={coin}USDT").glob("*.parquet"))
    d = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "quote_volume"]) for f in files])
         .unique("open_time_us", keep="first").sort("open_time_us").filter(pl.col("open_time_us") < until))
    return d["open_time_us"].to_numpy().astype(np.int64), d["quote_volume"].to_numpy().astype(float)


def ratio(hl: tuple[np.ndarray, np.ndarray], bn: tuple[np.ndarray, np.ndarray]) -> dict:
    """Hyperliquid's traded USD over Binance spot's on the minutes both hold, and its spread over the full UTC days."""
    _, i, j = np.intersect1d(hl[0], bn[0], assume_unique=True, return_indices=True)
    t, x, y = hl[0][i], hl[1][i], bn[1][j]
    day = t // (DAY_MIN * MIN_US)
    each = [x[day == d].sum() / y[day == d].sum() for d in np.unique(day)
            if (day == d).sum() >= FULL_DAY * DAY_MIN and y[day == d].sum() > 0]
    q = [float(v) for v in np.quantile(each, [0.1, 0.5, 0.9])] if each else [None] * 3
    return {"minutes": len(t), "days": len(each), "ratio": float(x.sum() / y.sum()), "p10": q[0], "p50": q[1], "p90": q[2]}


def limits(fills: list[dict], vol: dict[str, tuple[np.ndarray, np.ndarray]]) -> None:
    """Per fill the largest order in Binance spot USD: 5 % of the fill minute's traded USD, and of the exit minute's
    for an exit by time, shared by the rule's own orders in that coin and minute."""
    n = Counter((f["coin"], f["fill_t"]) for f in fills) + Counter(
        (f["coin"], f["exit_t"]) for f in fills if f["how"] == "time")

    def one(c, t):
        ts, v = vol[c]
        i = int(np.searchsorted(ts, t))
        return PART * float(v[i]) / n[c, t] if i < len(ts) and ts[i] == t else 0.0
    for f in fills:
        f["lim_in"] = one(f["coin"], f["fill_t"])
        f["lim_out"] = one(f["coin"], f["exit_t"]) if f["how"] == "time" else None


def tightest(f: dict) -> float:
    return f["lim_in"] if f["lim_out"] is None else min(f["lim_in"], f["lim_out"])


def size(fills: list[dict], ratios: dict[str, dict]) -> dict:
    """The limits on Hyperliquid's scale, per coin and level and over all fills (the study's size limit: the 10th
    percentile), and that limit with every coin's ratio at its low and its high day."""
    def q(v):
        return {"n": len(v), "p50": float(np.median(v)), "p10": float(np.quantile(v, 0.1))} if v else {"n": 0}

    def pooled(k):
        return q([tightest(f) * ratios[f["coin"]][k] for f in fills]) if all(r[k] for r in ratios.values()) else None
    cells = []
    for c in ratios:
        for d in s1.LEVELS:
            sel, r = [f for f in fills if f["coin"] == c and f["level"] == d], ratios[c]["ratio"]
            cells.append({"coin": c, "level": d, "fill": q([f["lim_in"] * r for f in sel]),
                          "time_exit": q([f["lim_out"] * r for f in sel if f["lim_out"] is not None]),
                          "both": q([tightest(f) * r for f in sel])})
    return {"limit": pooled("ratio"), "limit_low": pooled("p10"), "limit_high": pooled("p90"), "cells": cells,
            "_all": np.array([tightest(f) * ratios[f["coin"]]["ratio"] for f in fills])}


# ---------------------------------------------------------------- the equity and the reading

def needs(cell: dict, sz: dict, eurusd: float) -> dict:
    """The equity in EUR for 180 EUR a month, from the mean and the lower end, the order each needs and whether the
    size limit binds there."""
    def one(net):
        if net <= 0:
            return {"net_year": net, "equity_eur": None, "order_usd": None, "binds": None}
        eur = GOAL_EUR * 12 / net
        q = eur * eurusd * cell["order_share"]
        med = [c["both"]["p50"] for c in sz["cells"] if c["both"]["n"]]
        return {"net_year": net, "equity_eur": eur, "order_usd": q, "binds": q > sz["limit"]["p10"],
                "too_big": float((sz["_all"] < q).mean()), "cells_above_median": sum(q > m for m in med), "cells": len(med)}
    return {"mean": one(cell["net_year"]), "lower": one(lower_year(cell["weeks"]))}


def carries(c: dict) -> bool:
    lo = c["needs"]["lower"]
    return c["liquidations"] == 0 and lo["equity_eur"] is not None and lo["equity_eur"] < MAX_EUR and not lo["binds"]


def reading(cells: list[dict]) -> dict:
    ok = {k: [c["leverage"] for c in cells if c["cost"] == k and carries(c)] for k in COSTS}
    return {"carries": bool(ok[JUDGED]), "leverages": ok,
            "text": "could carry the goal" if ok[JUDGED] else "too small for the goal, a side income at most"}


def forward(root: Path) -> list[dict]:
    """F1's and F2's own journals, last row, read and never mixed in."""
    out = []
    for name, book, start in (("F1", "stinkbid", "2026-12-02"), ("F2", "stinkbid_f2", None)):
        p = root / "paper" / book / "journal.csv"
        rows = list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []
        if rows:
            r = rows[-1]
            out.append({"book": name, "from": start or r.get("start_day"), "to": r["day"], "closed": int(r["closed"]),
                        "net_bps": float(r["net_bps"]) if r["net_bps"] else None, "dd": float(r["dd"]),
                        "equity_usd": float(r["equity_usd"])})
    return out


# ---------------------------------------------------------------- the run

def hl_minutes(root: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    import polars as pl
    d = (pl.read_parquet(root / "free" / "hl_candles" / "m1.parquet", columns=["ts_us", "coin", "close", "volume"])
         .filter(pl.col("ts_us") < VOL_END).unique(["coin", "ts_us"], keep="first").sort("coin", "ts_us")
         .with_columns((pl.col("close") * pl.col("volume")).alias("usd")))
    return {k[0]: (g["ts_us"].to_numpy().astype(np.int64), g["usd"].to_numpy().astype(float))
            for k, g in d.group_by("coin")}


def run(root: Path, hist: Path) -> dict:
    from .. import metrics
    from ..ops import capital
    lo, n = s1.VALID[0], (s1.VALID[1] - s1.VALID[0]) // MIN_US
    raw, fills = [], []
    for c in COINS:
        m = s1.load(c, hist, s1.VALID[1])
        a = [f for f in s1.run_all({c: m}) if f["fill_t"] >= lo]
        raw += [dict(f) for f in a]
        paths(m, a, lo)
        fills += a
        del m
    check = {k: same_as_stored(raw, RESULTS / f"{k}.json", cs) for k, cs in (("stinkbid_s1", s1.COINS),
                                                                         ("stinkbid_x17", x17.COINS))}
    if not all(v["equal"] and v["fills"] == EXPECT[k] for k, v in check.items()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    metrics.register(TRIALS)                                     # before any number
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    hl, vol, ratios = hl_minutes(root), {}, {}
    for c in COINS:
        vol[c] = volumes(c, hist, VOL_END)
        ratios[c] = ratio(hl[x17.HL_NAME.get(c, c)], vol[c])
    limits(fills, vol)
    sz = size(fills, ratios)
    fx, fx_src = capital.eurusd(root)
    cells = []
    for k, cost in COSTS.items():
        for lev in LEVERAGE:
            c = {"cost": k, **account(fills, lev, cost, n)}
            cells.append(c | {"needs": needs(c, sz, fx)})
    sz.pop("_all")
    flat = {k: sum(f["gross"] - cost for f in fills) / SLOTS / (n / DAY_MIN / 365.25) for k, cost in COSTS.items()}
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trials": [t["id"] for t in TRIALS],
            "pool": metrics.trial_pool()["n_trials"], "check": check, "concurrency": concurrency(fills, n),
            "cells": cells, "flat_net_year": flat, "ratios": ratios, "size": sz, "eurusd": fx, "eurusd_source": fx_src,
            "forward": forward(root), "reading": reading(cells)}


# ---------------------------------------------------------------- the results file

def _tab(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + [
        "| " + " | ".join(str(x) for x in r) + " |" for r in rows]


def _u(x, f="{:,.0f}") -> str:
    return "n/a" if x is None else f.format(x)


def words(o: dict) -> list[str]:
    """The result in plain sentences, every number from the stored result."""
    j, sz, out = [c for c in o["cells"] if c["cost"] == JUDGED], o["size"], []
    alive = [c for c in j if not c["liquidations"] and c["needs"]["lower"]["equity_eur"]]
    if alive:
        b = min(alive, key=lambda c: c["needs"]["lower"]["equity_eur"])
        lo, me = b["needs"]["lower"], b["needs"]["mean"]
        out.append(f"- The least equity without a liquidation is {b['leverage']}x: {me['equity_eur']:,.0f} EUR from the mean, "
                   f"{lo['equity_eur']:,.0f} EUR at the lower end, against the {MAX_EUR:,.0f} EUR registered. "
                   + ("Even without a size limit it would miss the bar." if lo["equity_eur"] >= MAX_EUR else
                      "The size limit binds there." if lo["binds"] else "The size limit does not bind there."))
        out.append(f"- On that account the worst minutes ({b['lowest_at']} UTC) cost {b['dd_low']:.0%} of the starting equity, with "
                   f"a margin ratio of {b['lowest_ratio']:.1%}; at hourly closes the same account shows {b['dd_close']:.0%}.")
    for c in j:
        for e in c["events"]:
            out.append(f"- {c['leverage']}x is liquidated at {e['at']} UTC with {e['positions']} positions open. At that minute's "
                       f"closes the ratio is {e['ratio_closes']:.1%}, "
                       + ("under the 5 % too, so not the lows alone." if e["ratio_closes"] < MAINT else
                          "above the 5 %: the wicks decided."))
    f = min((c for c in sz["cells"] if c["fill"]["n"]), key=lambda c: c["fill"]["p10"])
    out.append(f"- What binds the size is mostly the way out, not the fill: in the fill minutes the thinnest cell ({f['coin']} "
               f"{f['level']:.0%}) still takes {f['fill']['p10']:,.0f} USD at its 10th percentile, while six hours later a single "
               "minute is often thin. An exit spread over several minutes was not tested; it would be another rule.")
    return ["## In words", "", *out, "- Not in these numbers: funding, tax, the venue's own margin rates and outages, and "
            "whether the edge is real (the ladder's step 2 failed on deflation)."]


def markdown(o: dict) -> str:
    j, k, sz, rd = [c for c in o["cells"] if c["cost"] == JUDGED], o["concurrency"], o["size"], o["reading"]
    only9 = rd["carries"] and not rd["leverages"]["20"]
    out = ["# Stink bids: capital, margin and order size behind 180 EUR a month, result", "",
           f"Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests "
           f"`tests/test_{NAME}.py`. Generated {o['generated']}. The rule is S1's and X17's, unchanged; nothing is "
           f"chosen. Trials: {len(o['trials'])}, `hand:{NAME}:L<leverage>_<bps>`, counted only; R5's pool {o['pool']:,}.",
           "", f"**Reading: {rd['text']}**" + (" (at 9 bps only, not at 20)" if only9 else "") + ". No pass or fail for "
           "an edge, no proposal of real money.", "",
           f"Rebuilt fills: S1 {o['check']['stinkbid_s1']['fills']} and X17 {o['check']['stinkbid_x17']['fills']:,}, equal "
           "to the stored ones in every field.", "", *words(o), "", "## Equity for 180 EUR net a month", ""]

    def need(c, w):
        x = c["needs"][w]
        return [_u(x["equity_eur"]) if x["equity_eur"] else "none is enough", _u(x["order_usd"]),
                "n/a" if x["binds"] is None else f"{'yes' if x['binds'] else 'no'} ({x['too_big']:.0%})"]
    out += _tab(["leverage", "cost bps", "liquidations", "EUR, mean", "order USD", "limit binds",
                 "EUR, lower end", "order USD", "limit binds", "counted"],
                [[f"{c['leverage']}x", c["cost"], c["liquidations"], *need(c, "mean"), *need(c, "lower"),
                  ("out" if c["liquidations"] else "yes") + ("" if c["cost"] == JUDGED else ", beside")]
                 for c in o["cells"]])
    lim = sz["limit"]["p10"]
    out += ["", f"Lower end: 2.5th percentile of {DRAWS:,} draws of whole weeks. Limit binds: the order is above the size limit "
            f"of {lim:,.0f} USD, in brackets the share of fills too thin for it; with every coin's volume ratio at its "
            f"low day the limit is {_u(sz['limit_low'] and sz['limit_low']['p10'])} USD, at its high day "
            f"{_u(sz['limit_high'] and sz['limit_high']['p10'])}. EUR/USD {o['eurusd']:.4f} ({o['eurusd_source']}). "
            "Before tax and without funding.", "", "Beside it, F1's and F2's forward records on Hyperliquid's own minutes, "
            "not in any number above:", ""]
    out += _tab(["book", "days", "closed fills", "net bps a fill", "drawdown", "equity USD"],
                [[f["book"], f"{f['from']} to {f['to']}", f["closed"], _u(f["net_bps"], "{:.1f}"), f"{f['dd']:.1%}",
                  f"{f['equity_usd']:.2f}"] for f in o["forward"]])
    out += ["", "## The margin account", "", "Per 100 USD of starting equity; 5 % maintenance is a stand-in, no venue table is "
            "stored. Drawdown in % of the starting equity, from the peak to a minute's low (at hourly closes in brackets).", ""]
    out += _tab(["leverage", "cost bps", "liquidations", "lowest margin ratio", "at", "drawdown", "net a year", "Sharpe",
                 "smaller orders", "mean factor"],
                [[f"{c['leverage']}x", c["cost"], c["liquidations"], _u(c["lowest_ratio"], "{:.1%}"), c["lowest_at"],
                  f"{c['dd_low']:.1%} ({c['dd_close']:.1%})", f"{c['net_year'] * 100:.2f}", _u(c["sharpe"], "{:.2f}"),
                  f"{c['smaller']:.0%}", _u(c["mean_factor"], "{:.3f}")] for c in o["cells"]])
    out += ["", f"Without a margin account (every order full, nothing taken out) 1x would give "
            f"{o['flat_net_year']['9'] * 100:.2f} at 9 bps and {o['flat_net_year']['20'] * 100:.2f} at 20. Smaller orders: share of "
            "fills whose order shrank because the free margin did not cover every bid.", "",
            "Net a year per 100 USD by R6's windows (read before by S1 and X17, a description):", ""]
    out += _tab(["leverage", "cost bps", *(w[0] for w in WINDOWS)],
                [[f"{c['leverage']}x", c["cost"], *(f"{w['net_year'] * 100:.2f}" for w in c["windows"])] for c in o["cells"]])
    ev = [[f"{c['leverage']}x", c["cost"], e["at"], e["positions"], f"{e['ratio']:.1%}", f"{e['ratio_closes']:.1%}",
           ", ".join(f"{a} {v:.1f}" for a, v in e["worst"])] for c in o["cells"] for e in c["events"]]
    out += ["", "### Liquidations", ""]
    out += _tab(["leverage", "cost bps", "minute", "positions", "margin ratio at the lows", "at the same minute's closes",
                 "largest losses, USD per 100"], ev) if ev else ["None in any cell."]
    q = k["held_q"]
    out += ["", "## How many at once", "", "10 USD an order, 60 slots. Share of minutes by open positions:", ""]
    out += _tab(list(k["share"]), [[f"{v:.2%}" for v in k["share"].values()]])
    out += ["", f"With at least one open: median {q['50']:.0f}, 90th percentile {q['90']:.0f}, 99th {q['99']:.0f}; the most is "
            f"{k['most']} of {SLOTS} ({k['most_usd']:.0f} USD of 600) on {k['most_at']}. {k['cascades']:,} cascades. The 10 "
            f"busiest days hold {k['busy_fills']:.0%} of all fills and {k['busy_net']:.0%} of the net: "
            + ", ".join(f"{b['day']} ({b['fills']})" for b in k["busy"]) + ".", "",
            "The 20 deepest cascades, marked at the lows, 9 bps:", ""]
    out += _tab(["start (UTC)", "hours", "fills", "coins", "most open", "depth USD", "net at the end USD"],
                [[w["start"], f"{w['minutes'] / 60:.1f}", w["fills"], w["coins"], w["most"], f"{w['depth_usd']:.2f}",
                  f"{w['net_usd']:.2f}"] for w in k["worst"]])
    out += ["", "## Order size", "", "Hyperliquid's traded USD over Binance spot's, on the minutes both stores hold before "
            "2026-12-24, and its spread by UTC day:", ""]
    out += _tab(["coin", "minutes", "ratio", "days", "10th", "50th", "90th percentile"],
                [[c, f"{r['minutes']:,}", f"{r['ratio']:.3f}", r["days"], *(_u(r[p], "{:.3f}") for p in ("p10", "p50", "p90"))]
                 for c, r in o["ratios"].items()])
    out += ["", "Largest order in USD under 5 % of the minute's volume on Hyperliquid's scale, median / 10th percentile "
            "(number):", ""]

    def cell(x):
        return f"{x['p50']:,.0f} / {x['p10']:,.0f} ({x['n']})" if x["n"] else "none"
    out += _tab(["coin", *(f"{w}, {d:.0%}" for d in s1.LEVELS for w in ("fill", "time exit"))],
                [[c, *(cell(x[w]) for x in sz["cells"] if x["coin"] == c for w in ("fill", "time_exit"))]
                 for c in o["ratios"]])
    out += ["", f"Over all fills (the smaller of entry and time exit): median {sz['limit']['p50']:,.0f} USD, 10th percentile "
            f"{lim:,.0f} USD, the study's size limit. At the lower end's order, the coin and level cells whose own "
            "median is too small: " + ", ".join(
                f"{c['leverage']}x {c['needs']['lower']['cells_above_median']} of {c['needs']['lower']['cells']}"
                for c in j if c["needs"]["lower"]["equity_eur"]) + " (9 bps).", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        hist = data.ROOT / "hist" / "binance_spot" / "klines_1m"
        out.write_text(json.dumps(run(data.ROOT, hist), indent=1, default=float), encoding="utf-8")
    md = markdown(json.loads(out.read_text(encoding="utf-8")))
    (RESULTS / f"{NAME}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
