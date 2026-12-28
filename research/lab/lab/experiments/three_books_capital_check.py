"""Second program for three_books_capital: the 2x cell of all three books, as stored and halved, without importing the study or
event_books_capital's account.

    PYTHIA_REPORTS=<the run's reports> python -m lab.experiments.three_books_capital_check

Takes over the run's targets.parquet (names, sides, decimals of m4_hl_small) and legs.npz (the paths of the fills and events), and
the study's .json, which it checks. Builds M4's leg in dollars per coin from the raw hourly bars, candles and settlements, the split
from the books' weeks of 2024, and the account minute by minute with one position a coin. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from . import m4h_hl_prices_check as raw

RESULTS = Path(__file__).resolve().parents[2] / "results"
HOUR_US, DAY_US = raw.HOUR_US, raw.DAY_US
LO = raw.us(datetime(2024, 1, 1, tzinfo=timezone.utc))
DAYS, LEV, SAME = 912, 2, 1e-9
BAR_EUR = 10_000.0
BID_COST, FADE_COST = 0.0020, 0.0040


def fee(usd: float) -> float:
    """Per side: 4.5 bps taker, 3.15 for the book's own names, the universe's mean by size."""
    pts = [(11.5, 2.3), (150.0, 2.6), (500.0, 3.0), (1500.0, 4.2)]
    if usd <= pts[0][0]:
        m = pts[0][1]
    else:
        (x0, y0), (x1, y1) = next(((p, q) for p, q in zip(pts, pts[1:]) if usd <= q[0]), pts[-2:])
        m = y0 + (usd - x0) * (y1 - y0) / (x1 - x0)
    return (4.5 + 3.15 + m) / 1e4


# ---------------------------------------------------------------- M4's leg from the raw files

def hours_of(base: Path, symbol: str) -> dict[int, tuple[float, float, float]]:
    out = {}
    for f in sorted((base / "hist/binance_spot/klines_1h" / f"symbol={symbol.split('~')[0]}").glob("*.parquet")):
        if not "2023-12" <= f.stem[:7] < "2026-07":
            continue
        t = pq.read_table(f, columns=["open_time_us", "high", "low", "close"]).to_pydict()
        for at, h, lo, c in zip(t["open_time_us"], t["high"], t["low"], t["close"]):
            if at < raw.us(raw.LOCKBOX):
                out.setdefault(at, (h, lo, c))
    return out


def shape(at: int, bars: dict, venue: dict, end: float, usable: bool) -> list[tuple[float, float, float]]:
    """24 x (close, low, high) of a coin's day over its price at 00:00; `end` the day's own move at the venue, plus 1."""
    ref = next((bars[t][2] for t in range(at - HOUR_US, at - 25 * HOUR_US, -HOUR_US) if t in bars), None)
    day = [bars.get(at + i * HOUR_US) for i in range(24)]
    own = None
    if usable and at in venue and at - DAY_US in venue:
        own = venue[at][1] / venue[at - DAY_US][2], venue[at][0] / venue[at - DAY_US][2]
    if ref is None or sum(b is not None for b in day) < 20:
        rows = [[1.0, own[0], own[1]] for _ in range(24)]
    else:
        rows, last = [], 1.0
        for b in day:
            rows.append([last] * 3 if b is None else [b[2] / ref, b[1] / ref, b[0] / ref])
            last = rows[-1][0]
        if own:
            deep, top = min(r[1] for r in rows), max(r[2] for r in rows)
            i, j = [r[1] for r in rows].index(deep), [r[2] for r in rows].index(top)
            rows[i][1], rows[j][2] = min(deep, own[0]), max(top, own[1])
    rows[23] = [end, min(rows[23][1], end), max(rows[23][2], end)]
    return [tuple(r) for r in rows]


def book(rows: dict[int, list[dict]], price, move, fund, capital: float, ideal: bool = False) -> list[dict]:
    """Per fill day the positions in USD after the orders, the day's gain, the cost, and what opening it all anew costs."""
    held: dict[str, float] = {}
    out = []
    for at in sorted(rows):
        cost = 0.0
        for r in rows[at]:
            s, have, side = r["symbol"], held.get(r["symbol"], 0.0), r["side"]
            aim = 0.0 if side == 0 else side * min(abs(have), 0.10 * capital) if have * side > 0 else side * 0.05 * capital
            if r["dec"] is not None and not ideal:
                p = price(r, at)
                aim = round(aim / p, r["dec"]) * p
            trade = abs(aim - have)
            if trade < 1e-12 * capital or (aim != 0 and trade < 10 and not ideal):
                continue
            cost += trade * fee(0.0 if ideal else trade)
            held[s] = aim
        by = {r["symbol"]: r for r in rows[at]}
        held = {s: v for s, v in held.items() if v}
        day = {"at": at, "held": dict(held), "cost": cost, "full": math.fsum(abs(v) * fee(abs(v)) for v in held.values()), "gain": 0.0}
        for s, v in list(held.items()):
            m = move(by[s], at)
            day["gain"] += v * (m - fund(by[s], at))
            held[s] = v * (1 + m)
        out.append(day)
    return out


# ---------------------------------------------------------------- the account, one minute after the other

def account(fills: list[dict], events: list[dict], m4: dict[int, dict], lev: float, q: float, big: float, days: int,
            slots: int = 60, bid_cost: float = BID_COST, fade_cost: float = FADE_COST) -> dict:
    """E0 is 100. m4: {day index: {"held": {coin: value}, "path": {coin: 24 x (close, low, high)}, "gain", "cost", "full"}}, all
    in the account's units."""
    cash, out, paid, refill, dead_hour, flat = 100.0, 0.0, 0.0, False, -1, False
    bids, fades, wealth, ratio, liqs, drop, peak = [], [], [100.0], math.inf, [], 0.0, 100.0
    a_bid, a_fade = defaultdict(list), defaultdict(list)
    for f in fills if q else ():
        a_bid[f["a"]].append(f)
    for e in events if big else ():
        a_fade[e["a"]].append(e)
    stand: dict = {}                                                  # M4's day
    none = {"held": {}, "path": {}, "gain": 0.0, "cost": 0.0, "full": 0.0}

    def m4_close(c, t):                                               # M4's value in a coin at the last close before minute t
        h = t % 1440 // 60
        v = stand["held"].get(c, 0.0)
        return v * (stand["path"][c][h - 1][0] if v and h else 1.0)

    def values(t, last):
        """{coin: [longs, M4's short, the fade's short]} of the coins of the open bids and events, at the last closes before t
        or at t's marks; M4's own coins only where another book is in them."""
        i, out_ = t - 1 if last else t, {}
        h = t % 1440 // 60

        def add(c, w, v):
            if c not in out_:
                own = m4_close(c, t) if last else 0.0
                if not last and c in stand["held"]:
                    own = stand["held"][c]
                    own *= stand["path"][c][h][1 if own > 0 else 2]
                out_[c] = [max(own, 0.0), max(-own, 0.0), 0.0]
            out_[c][w] += v
        for f, x in bids:
            add(f["coin"], 0, x * f["closes" if last else "lows"][i - f["a"]])
        for e, x in fades:
            add(e["coin"], 2, x * e["short" if last else "hi"][i - e["a"]])
            add("BTC", 0, x * e["btc" if last else "blo"][i - e["a"]])
        return out_

    for t in range(days * 1440):
        late = 0.0
        for f, x in [z for z in bids if z[0]["b"] == t - 1]:
            cash += x * f["gross"]
        for e, x in [z for z in fades if z[0]["b"] == t - 1]:
            cash += x * e["px"]
            late += x * sum(v for m, v in e["fund"] if m == t)
        bids, fades = [z for z in bids if z[0]["b"] >= t], [z for z in fades if z[0]["b"] >= t]
        for e, x in fades:
            late += x * e["at"].get(t, 0.0)
        if t % 1440 == 0:
            if not flat:
                cash += stand.get("gain", 0.0)
            stand = m4.get(t // 1440, none)
            late -= stand["full" if flat else "cost"]
            flat = False
        if t % 60 == 0:
            if refill:
                cash, paid, refill = cash + 100, paid + 100, False
            h = t % 1440 // 60
            eq = cash + sum(x * (f["closes"][t - 1 - f["a"]] - 1) for f, x in bids) \
                + sum(x * (e["btc"][t - 1 - e["a"]] - e["short"][t - 1 - e["a"]]) for e, x in fades) \
                + (sum(v * (stand["path"][c][h - 1][0] - 1) for c, v in stand["held"].items()) if h else 0.0)
            now = datetime.fromtimestamp(LO // 10**6 + t * 60, timezone.utc)
            if now.day == 1 and now.hour == 0:
                take = max(0.0, min(cash + late, eq) - 100)
                cash, out, eq = cash - take, out + take, eq - take
            if t + 60 > min([x for x in (next_of(a_bid, t), next_of(a_fade, t)) if x is not None], default=math.inf):
                used = sum(abs(m4_close(c, t)) for c in stand["held"])
                for c, (lng, own, sh) in values(t, True).items():
                    already = abs(m4_close(c, t))                     # M4's part of the coin is in `used`
                    a = min(lng, own)
                    used += lng + own - already - 2 * a - min(lng - a, sh)
                free = eq - used / lev - sum(x * e["held"][t - 1 - e["a"]] for e, x in fades)
                new = a_fade.get(t, [])
                if new:
                    g = min(1.0, max(0.0, free) / (len(new) * big * (3.2 + 1 / lev)))
                    g = 1.0 if g > 1 - 1e-9 else g
                    if g > 0:
                        fades += [(e, g * big) for e in new]
                        cash -= len(new) * g * big * fade_cost
                        free -= len(new) * g * big * (3.2 + 1 / lev)
                want = (slots - len(bids)) * q / lev
                part = min(1.0, max(0.0, free / want)) if want > 0 else 0.0
                part = 1.0 if part > 1 - 1e-9 else part
            deep = [(v, stand["path"][c][h][1 if v > 0 else 2]) for c, v in stand["held"].items()]
            m4_pnl, m4_need = sum(v * (p - 1) for v, p in deep), sum(abs(v) * p for v, p in deep) / 6
        for f in a_bid.get(t, ()):
            if t // 60 != dead_hour and part > 0:
                bids.append((f, part * q))
                cash -= part * q * bid_cost
        cash += late
        pnl, need = m4_pnl, m4_need
        if bids or fades:
            for f, x in bids:
                low = f["lows"][t - f["a"]]
                pnl, need = pnl + x * (low - 1), need + 0.05 * x * low
            for e, x in fades:
                hi, lo = e["hi"][t - e["a"]], e["blo"][t - e["a"]]
                pnl, need = pnl + x * (lo - hi), need + x * (0.05 * lo + hi / 6)
            for lng, own, sh in values(t, False).values():
                need -= min(lng, own + sh) * (0.05 + 1 / 6)
        if need > 1e-10:
            ratio = min(ratio, 0.05 * (cash + pnl) / need)
            if cash + pnl < need:
                liqs.append(t)
                bids, fades, cash, pnl, refill, dead_hour, flat, stand = [], [], 0.0, 0.0, True, t // 60, True, none
                m4_pnl = m4_need = 0.0
        drop = max(drop, peak - (cash + pnl + out - paid))
        if t % 60 == 59:
            h = t % 1440 // 60
            v = cash + sum(x * (f["gross"] if t == f["b"] else f["closes"][t - f["a"]] - 1) for f, x in bids) \
                + sum(x * (e["px"] if t == e["b"] else e["btc"][t - e["a"]] - e["short"][t - e["a"]]) for e, x in fades)
            v += stand["gain"] if h == 23 else sum(w * (stand["path"][c][h][0] - 1) for c, w in stand["held"].items())
            wealth.append(v + out - paid)
            peak = max(peak, wealth[-1])
    return {"wealth": wealth, "ratio": ratio, "liqs": liqs, "drop": drop / 100}


def next_of(starts: dict[int, list], t: int) -> int | None:
    """The first start inside the hour from t, if any."""
    return next((m for m in range(t, t + 60) if m in starts), None)


def weeks(wealth: list[float]) -> list[tuple[float, float]]:
    """(days, change over E0) of every week from the start, the last one short."""
    edge = [*range(0, len(wealth) - 1, 168), len(wealth) - 1]
    return [((b - a) / 24, (wealth[b] - wealth[a]) / 100) for a, b in zip(edge, edge[1:])]


def low_end(w: list[tuple[float, float]]) -> float:
    pick = np.random.default_rng(0).integers(0, len(w), (10_000, len(w)))
    d, x = np.array(w).T
    return float(np.percentile(x[pick].sum(1) / d[pick].sum(1) * 365.25, 2.5))


# ---------------------------------------------------------------- the check

def legs(z) -> tuple[list[dict], list[dict]]:
    """The run's fills and events, their minutes cut out of the joined arrays."""
    fills, events, i = [], [], 0
    for c, a, b, g in zip(z["f_coin"].tolist(), z["f_a"].tolist(), z["f_b"].tolist(), z["f_gross"].tolist()):
        m = b - a + 1
        fills.append({"coin": c, "a": a, "b": b, "gross": g, "lows": z["f_lows"][i:i + m].tolist(), "closes": z["f_closes"][i:i + m].tolist()})
        i += m
    i = 0
    for j, (c, a, b, p) in enumerate(zip(z["e_coin"].tolist(), z["e_a"].tolist(), z["e_b"].tolist(), z["e_px"].tolist())):
        m = b - a + 1
        paid = [(int(t), v) for e, t, v in z["e_fund"].tolist() if e == j]
        at: dict[int, float] = defaultdict(float)
        for t, v in paid:
            at[t] += v
        events.append({"coin": c, "a": a, "b": b, "px": p, "fund": paid, "at": dict(at),
                       **{x: z[f"e_{x}"][i:i + m].tolist() for x in ("hi", "short", "blo", "btc", "held")}})
        i += m
    return fills, events


def m4_days(base: Path, table: list[dict]) -> tuple:
    """(rows per fill day, price, move, fund, shape of a coin's day) from the raw files."""
    rows: dict[int, list[dict]] = defaultdict(list)
    for r in table:
        rows[r["fill_us"]].append(r)
    first = min(rows)
    syms = {r["symbol"] for r in table}
    spot, bars = {s: raw.spot_closes(base, s, first) for s in syms}, {s: hours_of(base, s) for s in syms}
    t = pq.read_table(base / "free/hl_perps_1d/candles.parquet", columns=["coin", "ts_us", "high", "low", "close"]).to_pydict()
    ven: dict[str, dict] = defaultdict(dict)
    for c, at, h, lo, x in zip(t["coin"], t["ts_us"], t["high"], t["low"], t["close"]):
        if at < raw.us(raw.LOCKBOX):
            ven[c][at] = (h, lo, x)
    pay = {c: raw.per_day(raw.rates(base, c)) for c in {r["coin"] for r in table}}

    def usable(r, at):
        return at in ven[r["coin"]] and at - DAY_US in ven[r["coin"]]

    def price(r, at):
        got = ven[r["coin"]].get(at - DAY_US)
        return got[2] if got else spot[r["symbol"]][at] * (1000.0 if r["coin"][0] == "k" and r["coin"][1:].isupper() else 1.0)

    def move(r, at):
        v, s = ven[r["coin"]], spot[r["symbol"]]
        return v[at][2] / v[at - DAY_US][2] - 1 if usable(r, at) else s[at + DAY_US] / s[at] - 1

    def fund(r, at):
        got = pay[r["coin"]].get(at)
        return raw.binance_rate(base, r["perp"], at) if got is None else got

    def day(r, at):
        return shape(at, bars[r["symbol"]], ven[r["coin"]], 1 + move(r, at), usable(r, at))
    return rows, price, move, fund, day


def check(base: Path, rep: Path, o: dict) -> dict:
    with np.load(rep / "legs.npz") as z:
        fills, events = legs({x: z[x] for x in z.files})
    rows, price, move, fund, day = m4_days(base, pq.read_table(rep / "targets.parquet").to_pylist())
    split = next(x for x in o["split"] if x["leverage"] == LEV)
    q = LEV * 100 / 60
    sd = lambda w: statistics.pstdev(x for _, x in w[:52])                                                      # noqa: E731
    v_bids = sd(weeks(account(fills, [], {}, LEV, q, 0.0, 364)["wealth"]))
    v_fade = sd(weeks(account([], events, {}, LEV, 0.0, 1.0, 364)["wealth"])) * 100            # per N of 1 on 100
    ideal = {(d["at"] - LO) // DAY_US: d["gain"] - d["cost"] for d in book(rows, price, move, fund, 1.0, True)}
    v_m4 = statistics.pstdev(math.fsum(ideal.get(i + j, 0.0) for j in range(7)) for i in range(0, 364, 7))
    big, c = 100 * v_bids / v_fade, v_bids / v_m4
    usd = c * BAR_EUR * o["eurusd"]
    days = book(rows, price, move, fund, usd)
    size = 100 * c / usd
    mean = statistics.fmean((d["gain"] - d["cost"]) / usd for d in days)
    far = {"split": max(abs(big / 100 - split["fade"]), abs(c - split["m4"]), abs(mean / 2 - split["drag"]))}
    got = {}
    for case, drag in (("stored", 0.0), ("halved", mean / 2)):
        m4 = {}
        for d in days:
            by = {r["symbol"]: r for r in rows[d["at"]]}
            name = {s: s.split("~")[0].removesuffix("USDT") for s in d["held"]}
            m4[(d["at"] - LO) // DAY_US] = {"held": {name[s]: v * size for s, v in d["held"].items()},
                                            "path": {name[s]: day(by[s], d["at"]) for s in d["held"]},
                                            "gain": d["gain"] * size - drag * 100 * c, "cost": d["cost"] * size, "full": d["full"] * size}
        r = account(fills, events, m4, LEV, q, big, DAYS)
        w = weeks(r["wealth"])
        year = (r["wealth"][-1] - 100) / 100 / (DAYS / 365.25)
        low = low_end(w)
        s = next(x for x in o["cells"] if (x["leverage"], x["case"]) == (LEV, case))["cells"]["bids+fade+m4"]
        far[case] = max(max(abs(a[1] - b[1]) for a, b in zip(w, s["weeks"])), abs(year - s["net_year"]), abs(low - s["needs"]["lower"]["net_year"]),
                        abs(r["ratio"] - s["lowest_ratio"]), abs(r["drop"] - s["worst"]["drop"]),
                        0.0 if len(w) == len(s["weeks"]) and len(r["liqs"]) == s["liquidations"] else math.inf)
        got[case] = {"net_year": year, "mean": 2160 / year if year > 0 else None, "lower": 2160 / low if low > 0 else None,
                     "ratio": r["ratio"], "drop": r["drop"], "liquidations": len(r["liqs"])}
    return {"far": far, "cells": got, "same": max(far.values()) <= SAME}


def main() -> int:
    base = Path(os.environ.get("PYTHIA_DATA", "/data"))
    rep = Path(os.environ.get("PYTHIA_REPORTS", str(base / "reports"))) / "three_books_capital"
    c = check(base, rep, json.loads((RESULTS / "three_books_capital.json").read_text(encoding="utf-8")))
    for x, v in c["cells"].items():
        print(f"{LEV}x {x}: {v}")
    print(f"largest differences {c['far']}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
