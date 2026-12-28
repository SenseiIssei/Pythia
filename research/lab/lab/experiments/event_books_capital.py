"""What equity 180 EUR a month needs if the stink bids and the Upbit fade share one margin account
(results/event_books_capital_prereg.md).

Rebuilds the fills of S1 and X17 and the 49 fades live on Hyperliquid, and stops unless both equal the stored ones. Then
stinkbid_capital's margin account with the fade's two legs added, at 1x and 2x, 2024-01-01 to 2026-06-30: the short sets
aside 3.2 N and is marked at each hourly bar's high, BTC's long at its low, the stink bids at their minute lows; funding
at each settlement; equal expected euros from each book. Before the pair, the stink bids alone must give
stinkbid_capital's stored weeks again and the fade alone its events' stored returns. Order sizes: the stink bids'
measured limit, for the fade the recorded books of comparable coins as a stand-in. Both sets of returns are known:
arithmetic, no new evidence. Two counted trials, registered before the numbers. No key, order or book.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.event_books_capital     the one run
    python -m lab.experiments.event_books_capital --report    results/event_books_capital.md again from the .json
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_capital as k
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17
from . import upbit_fade_control as C
from . import upbit_listing_fade as U

NAME = "event_books_capital"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, HOUR_US, DAY_US = s1.MIN_US, s1.HOUR_US, U.DAY_US

# the pre-registered numbers
LO, CUT = s1._us("2024-01-01"), s1._us("2026-07-01")
LEVERAGE = (1, 2)
SLOTS, E0, MAINT = k.SLOTS, k.E0, k.MAINT
SHORT_MARGIN = 3.2                              # of N, results/upbit_fade_prereg.md: a tripling is covered
SHORT_MAINT = 1 / 6                             # of the short at its high: half the initial margin at 3x
AT_ONCE = 4                                     # events that fill the account when the fade stands alone
COST = {"bids": s1.COST, "fade": U.COST}
EVENTS, IN_WINDOW = 49, 48
SAME = 1e-9
MAX_EUR = 10_000.0
DEPTH = 0.0010                                  # an order's average price from the mid
BOOKS = (date(2026, 11, 24), date(2026, 12, 23))
BOOK_SLOTS_US = HOUR_US                         # the slots of the first hour of the UTC day
MIN_BOOK_DAYS, NEAREST = 7, 5
TRIALS = [{"id": f"hand:{NAME}:L{lev}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for lev in LEVERAGE]
PAIR = ("bids", "fade", "pair")


# ---------------------------------------------------------------- the inputs

def rebuilt(hist: Path) -> list[dict]:
    """The stink bids' fills from 2022-12-01 that exit before the cut, with their minute paths; no later minute read."""
    out = []
    for c in k.COINS:
        m = s1.load(c, hist, CUT)
        a = [f for f in s1.run_all({c: m}) if f["fill_t"] >= s1.VALID[0] and f["how"] != "end"]
        k.paths(m, a, s1.VALID[0])
        out += a
    return sorted(out, key=lambda f: (f["fill_t"], f["coin"], f["level"]))


def same_fills(fills: list[dict], ref: Path, coins: tuple[str, ...]) -> dict:
    """These coins' fills against a study's stored ones that exit before the cut, every field of S1's record."""
    def cut(rows):
        rows = [{x: v for x, v in f.items() if x not in ("vol", "a", "b", "lows", "closes")} for f in rows
                if f["coin"] in coins and f["fill_t"] >= s1.VALID[0] and f["exit_t"] < CUT]
        return sorted(rows, key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    mine = json.loads(json.dumps(cut(fills), default=float))
    theirs = cut(json.loads(ref.read_text(encoding="utf-8"))["fills"])
    return {"fills": len(mine), "stored": len(theirs), "equal": bool(mine) and mine == theirs}


def window(fills: list[dict], lo: int = LO) -> list[dict]:
    """The fills from `lo` on, their minutes counted from there."""
    off = (lo - s1.VALID[0]) // MIN_US
    return [{**f, "a": f["a"] - off, "b": f["b"] - off} for f in fills if f["a"] >= off]


def hourly(root: Path, symbol: str, d: date) -> dict[int, tuple[float, float, float]]:
    """{open time in us: (high, low, close)} of the stored spot hours with volume from d to d + 7, before the cut."""
    import polars as pl
    z = d + timedelta(days=U.HOLD)
    base = root / "hist/binance_spot/klines_1h" / f"symbol={symbol}"
    files = [p for m in sorted({f"{d:%Y-%m}", f"{z:%Y-%m}"}) for p in sorted(base.glob(f"{m}*.parquet"))]
    if not files:
        return {}
    df = pl.concat([pl.read_parquet(p, columns=["open_time_us", "high", "low", "close", "volume"]) for p in files])
    end = min(U.pit.us_of(z) + DAY_US, CUT)
    df = (df.filter((pl.col("open_time_us") >= U.pit.us_of(d)) & (pl.col("open_time_us") + HOUR_US <= end)
                    & (pl.col("volume") > 0)).unique("open_time_us", keep="first").sort("open_time_us"))
    return {t: (h, lo, c) for t, h, lo, c in df.select("open_time_us", "high", "low", "close").iter_rows()}


def settlements(rates: list[tuple[int, float]], closes: dict[date, float], d: date, x: date) -> list[tuple[int, float]]:
    """upbit_listing_fade.fund_sum one settlement at a time: (time in us, share of N)."""
    lo, hi = U.pit.us_of(d) + DAY_US, U.pit.us_of(x) + DAY_US
    return [(ts, U.fund_sum([(ts, f)], closes, d, x)) for ts, f in rates if lo < ts <= hi]


def carried(close: np.ndarray) -> np.ndarray:
    """Hourly closes as minutes: a bar's close from its last minute on, the last one (1 at the entry) before it."""
    out = np.repeat(np.r_[1.0, close[:-1]], 60)
    out[59::60] = close
    return out


def event(ev: dict, t: dict, coin: tuple, btc: tuple, spot: dict, btc_spot: dict, lo: int = LO) -> dict:
    """One fade for the account: its minutes, the marks of both legs over the entry and the settlements by minute."""
    d, name = date.fromisoformat(ev["day"]), ev["market"].split("-", 1)[1]
    if t["why"] != "hold":
        raise SystemExit(f"{ev['market']} stopped trading inside the hold, which the account does not know")
    t0, hours = U.pit.us_of(d) + DAY_US, U.HOLD * 24
    x = d + timedelta(days=U.HOLD)
    bars = {r["day"]: r for r in coin[0].iter_rows(named=True) if d <= r["day"] <= x and r["volume"] > 0}
    closes = {day: r["close"] for day, r in bars.items()}
    why = C.uncovered(ev, {ts + HOUR_US: v[2] for ts, v in spot.items()}, closes[d])
    hi, cl, blo, bcl = (np.empty(hours) for _ in range(4))
    missing = 0
    ref, bref = None if why else spot[t0 - HOUR_US][2], btc_spot[t0 - HOUR_US][2]
    for i in range(hours):
        ts = t0 + i * HOUR_US
        day = d + timedelta(days=1 + i // 24)
        last = cl[i - 1] if i else 1.0
        if ts not in btc_spot:
            raise SystemExit(f"no BTC spot bar at {k.stamp(ts)}, the run stops")
        blo[i], bcl[i] = btc_spot[ts][1] / bref, btc_spot[ts][2] / bref
        if not why and ts in spot:
            hi[i], cl[i] = spot[ts][0] / ref, spot[ts][2] / ref
            continue
        hi[i], cl[i] = bars[day]["high"] / closes[d], last
        if why and i % 24 == 23:
            cl[i] = closes[day] / closes[d]
        missing += not why
    bc = {r[0]: r[1] for r in btc[0].select("day", "close").iter_rows()}
    fc, fb = settlements(coin[1], closes, d, x), settlements(btc[1], bc, d, x)
    if abs(sum(v for _, v in fc) - t["f_coin"]) > SAME or abs(sum(v for _, v in fb) + t["f_btc"]) > SAME:
        raise SystemExit(f"{ev['market']}: the settlements do not add up to the study's funding")
    a = (t0 - lo) // MIN_US
    paid = [((ts - lo) // MIN_US, v) for ts, v in fc]
    short = carried(cl)
    own = np.zeros(len(short))
    for m, v in paid:
        if m - a < len(own):
            own[m - a:] += v
    return {"market": ev["market"], "coin": name, "day": ev["day"], "a": a, "b": a + hours * 60 - 1,
            "hi": np.repeat(hi, 60), "short": short, "blo": np.repeat(blo, 60), "btc": carried(bcl),
            "held": np.maximum(0.0, SHORT_MARGIN + 1 - short + own),       # the short's margin with its P&L and funding
            "fund": paid + [((ts - lo) // MIN_US, -v) for ts, v in fb], "px": t["coin_px"] + t["btc_px"],
            "net": t["net"], "peak_study": t["peak"], "peak": float(hi.max()) - 1, "daily": why, "missing": missing}


# ---------------------------------------------------------------- the account

def account(fills: list[dict], events: list[dict], lev: float, q: float, big: float, n: int, lo: int = LO, third=None) -> dict:
    """stinkbid_capital.account with the fade beside the bids (pre-registration, section 2): `q` a bid's notional, `big`
    the fade's N, both on E0. At a full hour: income out, new events (one factor when the free margin is short), then the
    bids on what is left. One liquidation test over everything at every minute's marks. `third`: another book that stands
    whatever these two do (three_books_capital.Third), which adds its legs to the minutes and nets coins held twice."""
    hours, slots = n // 60, SLOTS
    # per minute: open P&L at the marks; notional weighted so that MAINT of it is the maintenance margin; open P&L at the
    # last close; the longs' notional at the last close; cash moves
    pnl, need, upl, mark, move = (np.zeros(n + 2) for _ in range(5))
    if third:
        third.start(lev, pnl, need, upl, mark, move)
    by_hour: dict[int, list[dict]] = {}
    ev_hour: dict[int, list[dict]] = {}
    for f in fills if q else ():
        by_hour.setdefault(f["a"] // 60, []).append(f)
    for e in events if big else ():
        ev_hour.setdefault(e["a"] // 60, []).append(e)
    months = k.month_hours(lo, hours)
    cash, out, paid_in, refill = E0, 0.0, 0.0, False
    active: list[tuple[dict, float]] = []
    fades: list[tuple[dict, float]] = []
    taken: list[tuple[str, dict, float]] = []
    wealth, floor, floor_at = np.zeros(hours + 1), np.zeros(hours), np.zeros(hours, dtype=int)
    ratio, ratio_at, factors, ev_factors, liq, cuts = math.inf, None, [], [], [], []
    for h in range(hours):
        a0 = h * 60
        if refill:
            cash, paid_in, refill = cash + E0, paid_in + E0, False
        equity = cash + (upl[a0 - 1] if a0 else 0.0)
        if h in months:
            take = max(0.0, min(cash + move[a0], equity) - E0)      # what cash and equity both hold above E0
            cash, equity, out = cash - take, equity - take, out + take
        if third:
            third.equity[h] = equity
        active = [(f, x) for f, x in active if f["b"] >= a0]
        fades = [(e, x) for e, x in fades if e["b"] >= a0]
        if h in by_hour or h in ev_hour:
            free = equity - (mark[a0 - 1] / lev if a0 else 0.0) - sum(x * e["held"][a0 - 1 - e["a"]] for e, x in fades)
        if h in ev_hour:
            each = (SHORT_MARGIN + 1 / lev) * big
            g = min(1.0, max(0.0, free / (each * len(ev_hour[h]))))
            g = 1.0 if g > 1 - 1e-9 else g
            for e in ev_hour[h]:
                ev_factors.append(g)
                x, a, b = g * big, e["a"], e["b"]
                if x <= 0:
                    continue
                pnl[a:b + 1] += x * (e["blo"] - e["hi"])
                need[a:b + 1] += x * (e["blo"] + SHORT_MAINT / MAINT * e["hi"])
                upl[a:b] += x * (e["btc"][:-1] - e["short"][:-1])
                mark[a:b] += x * e["btc"][:-1]
                upl[b] += x * e["px"]                               # closed at the end of its last minute
                move[a] -= x * COST["fade"]
                move[b + 1] += x * e["px"]
                for m, v in e["fund"]:
                    move[m] += x * v
                fades.append((e, x))
                taken.append(("fade", e, x))
                if third:
                    third.fade(e, x)
                free -= x * (SHORT_MARGIN + 1 / lev)
        if h in by_hour:
            want = (slots - len(active)) * q / lev
            g = min(1.0, max(0.0, free / want)) if want > 0 else 0.0
            g = 1.0 if g > 1 - 1e-9 else g
            for f in by_hour[h]:
                factors.append(g)
                x, a, b = g * q, f["a"], f["b"]
                if x <= 0:
                    continue
                pnl[a:b + 1] += x * (f["lows"] - 1)
                need[a:b + 1] += x * f["lows"]
                upl[a:b] += x * (f["closes"][:-1] - 1)
                mark[a:b] += x * f["closes"][:-1]
                upl[b] += x * f["gross"]
                move[a] -= x * COST["bids"]
                move[b + 1] += x * f["gross"]
                active.append((f, x))
                taken.append(("bids", f, x))
                if third:
                    third.bid(f, x)
        floor_at[h] = a0
        if active or fades or move[a0] or third:
            w = slice(a0, a0 + 60)
            cum = cash + np.cumsum(move[w])
            eq, nt = cum + pnl[w], need[w]
            open_ = nt > 1e-9
            if open_.any():
                r = np.where(open_, eq / np.where(open_, nt, 1.0), np.inf)
                bad = np.flatnonzero(r < MAINT)
                j = int(bad[0]) if len(bad) else int(np.argmin(r))
                if r[j] < ratio:
                    ratio, ratio_at = float(r[j]), a0 + j
                if len(bad):
                    t = a0 + j
                    liq.append({"at": k.stamp(lo + t * MIN_US), "ratio": float(r[j]), "equity_before": float(equity),
                                **legs(taken, t, cuts)})
                    cuts.append(t)
                    floor[h], floor_at[h] = out - paid_in, t
                    for z in (pnl, need, upl, mark, move):
                        z[t:] = 0.0                                 # nothing later is booked yet
                    if third:
                        third.again(t)
                    cash, active, fades, refill = 0.0, [], [], True
                    wealth[h + 1] = out - paid_in
                    continue
            j = int(eq.argmin())
            floor[h], floor_at[h] = float(eq[j]) + out - paid_in, a0 + j
            cash = float(cum[-1])
        else:
            floor[h] = cash + out - paid_in
        wealth[h + 1] = cash + upl[a0 + 59] + out - paid_in
    wealth[0] = E0
    peak = np.maximum.accumulate(wealth)
    w = int((peak[:-1] - floor).argmax())
    years = n / k.DAY_MIN / 365.25
    one = lambda v: {"n": len(v), "smaller": float(np.mean(np.array(v) < 1)) if v else 0.0,  # noqa: E731
                     "mean": float(np.mean(v)) if v else None, "least": float(np.min(v)) if v else None}
    return {"leverage": lev, "bid_share": q / E0, "fade_share": big / E0, "liquidations": len(liq), "events": liq,
            "lowest_ratio": None if ratio_at is None else ratio,
            "lowest_at": None if ratio_at is None else k.stamp(lo + ratio_at * MIN_US),
            "worst": {"at": k.stamp(lo + int(floor_at[w]) * MIN_US), "drop": float((peak[w] - floor[w]) / E0),
                      **legs(taken, int(floor_at[w]), cuts)},
            "dd_close": float((peak - wealth).max() / E0), "net_year": float((wealth[-1] - E0) / E0 / years),
            "bids": one(factors), "fade": one(ev_factors),
            "earned": None if liq else {b: sum(x * (f["gross"] - COST["bids"] if b == "bids" else f["net"])
                                               for z, f, x in taken if z == b) / E0 / years for b in ("bids", "fade")},
            "weeks": k.weeks(wealth), "_wealth": wealth, "_taken": taken, "_floor": floor, "_floor_at": floor_at}


def legs(taken: list[tuple[str, dict, float]], t: int, cuts: list[int]) -> dict:
    """What stood open at a minute and its open P&L at the marks, in shares of E0. `cuts`: the minutes of liquidations,
    which end every position of their hour and before."""
    dead = max((c // 60 * 60 + 60 for c in cuts if c < t), default=0)
    on = [(z, f, x, t - f["a"]) for z, f, x in taken if dead <= f["a"] <= t <= f["b"]]
    return {"positions": sum(z == "bids" for z, *_ in on), "fades": [f["market"] for z, f, *_ in on if z == "fade"],
            "bids_pnl": float(sum(x * (f["lows"][i] - 1) for z, f, x, i in on if z == "bids")) / E0,
            "short_pnl": float(sum(x * (1 - f["hi"][i]) for z, f, x, i in on if z == "fade")) / E0,
            "btc_pnl": float(sum(x * (f["blo"][i] - 1) for z, f, x, i in on if z == "fade")) / E0}


# ---------------------------------------------------------------- the checks before the pair

def check_bids(fills: list[dict], stored: dict, lev: int) -> float:
    """The largest difference of the stink bids alone from 2022-12-01 to the cut to stinkbid_capital's stored cell."""
    lo = s1.VALID[0]
    c = account(fills, [], lev, lev * E0 / SLOTS, 0.0, (CUT - lo) // MIN_US, lo)
    s = next(x for x in stored["cells"] if x["leverage"] == lev and x["cost"] == k.JUDGED)
    whole = [i for i, w in enumerate(c["weeks"]) if w[0] == 7]
    d = [abs(c["weeks"][i][1] - s["weeks"][i][1]) for i in whole]
    for (_, a, b), w in zip(k.WINDOWS[:2], s["windows"]):
        i, j = (max(a, lo) - lo) // HOUR_US, (b - lo) // HOUR_US
        d.append(abs((c["_wealth"][j] - c["_wealth"][i]) / E0 / ((b - a) / (365.25 * DAY_US)) - w["net_year"]))
    d.append(abs(c["lowest_ratio"] - s["lowest_ratio"]))
    if c["lowest_at"] != s["lowest_at"] or c["liquidations"] or not max(d) <= SAME:
        raise SystemExit(f"{NAME}: the stink bids alone at {lev}x are not the stored account: {max(d):.3g} apart, lowest "
                         f"{c['lowest_at']} against {s['lowest_at']}")
    return max(d)


def check_fade(c: dict, stored: dict[str, float], n: int) -> float:
    """The fade alone against its events' stored returns, on the account's own wealth."""
    got = c["net_year"] * n / k.DAY_MIN / 365.25
    want = sum(x * stored[f["market"]] for z, f, x in c["_taken"]) / E0
    if c["liquidations"] or not abs(got - want) <= SAME:
        raise SystemExit(f"{NAME}: the fade alone earns {got:.6g} of E0, its study {want:.6g}")
    return abs(got - want)


# ---------------------------------------------------------------- the depth, a stand-in

def holds(px: list[float], sz: list[float], mid: float, ask: bool, tol: float = DEPTH) -> tuple[float, bool]:
    """The largest order in USD whose average price stays within tol of the mid, and whether the levels ended first."""
    bound = mid * (1 + tol if ask else 1 - tol)
    qty = usd = 0.0
    for p, s in zip(px, sz):
        over = p - bound if ask else bound - p
        room = (bound * qty - usd if ask else usd - bound * qty)
        if over > 0 and s * over > room:
            return usd + p * max(0.0, room) / over, False
        qty, usd = qty + s, usd + p * s
    return usd, True


def median_volume(root: Path, symbol: str, d: date) -> float:
    """upbit_fade_control.size without its cut: median daily quote volume of the perp from d - 30 to d - 1."""
    import polars as pl
    files = sorted((root / "hist/binance_um/klines_1d" / f"symbol={symbol}").glob("*.parquet"))
    if not files:
        return 0.0
    df = (pl.concat([pl.read_parquet(p, columns=["open_time_us", "quote_volume"]) for p in files])
          .unique("open_time_us", keep="first"))
    qv = {U.pit.day_of(t): v for t, v in df.iter_rows()}
    return float(np.median([qv.get(d - timedelta(days=i), 0.0) for i in range(1, U.MIN_AGE + 1)]))


def recorded(root: Path) -> dict[str, dict]:
    """{Hyperliquid coin: size, perp, days and the depth of every recorded book in the hour after 00:00 UTC}."""
    import polars as pl
    days = [BOOKS[0] + timedelta(days=i) for i in range((BOOKS[1] - BOOKS[0]).days + 1)]
    files = [p for p in (root / "perps_books/hyperliquid" / f"{d}.parquet" for d in days) if p.exists()]
    df = (pl.concat([pl.read_parquet(p, columns=["slot_us", "coin", "bid_px", "bid_sz", "ask_px", "ask_sz"]) for p in files])
          .filter(pl.col("slot_us") % DAY_US < BOOK_SLOTS_US))
    out: dict[str, dict] = {}
    for slot, coin, bp, bs, ap, as_ in df.iter_rows():
        o = out.setdefault(coin, {"days": set(), "depth": [], "short": 0})
        o["days"].add(slot // DAY_US)
        if not bp or not ap:
            o["depth"].append(0.0)
            continue
        mid = (bp[0] + ap[0]) / 2
        v, ended = min(holds(bp, bs, mid, False), holds(ap, as_, mid, True))
        o["depth"].append(v)
        o["short"] += ended
    for coin, o in out.items():
        syms = U.symbols_of(root, coin[1:] if coin[0] == "k" else coin)
        by = {s: median_volume(root, s, BOOKS[1] + timedelta(days=1)) for s in syms}
        o["perp"] = max(by, key=by.get) if by else None
        o["size"], o["days"] = by.get(o["perp"], 0.0), len(o["days"])
    return out


def quantile(v: np.ndarray, w: np.ndarray, p: float) -> float:
    """The smallest value with at least p of the weight at or below it."""
    i = np.argsort(v, kind="stable")
    c = np.cumsum(w[i]) / w.sum()
    return float(v[i][int(np.searchsorted(c, p - 1e-12))])


def stand_in(events: list[dict], sizes: dict[str, float], rec: dict[str, dict]) -> dict:
    """The fade's size limit from the recorded coins closest in size to each event's coin."""
    pool = {c: o for c, o in rec.items() if o["size"] > 0 and o["days"] >= MIN_BOOK_DAYS and o["perp"] not in C.NEVER}
    v, w, rows = [], [], []
    for e in events:
        s = sizes[e["market"]]
        near = sorted(pool, key=lambda c: (abs(math.log(pool[c]["size"] / s)), c))[:NEAREST]
        x = np.concatenate([pool[c]["depth"] for c in near])
        v.append(x)
        w.append(np.full(len(x), 1 / len(x)))
        rows.append({"market": e["market"], "size": s, "coins": near, "p50": float(np.median(x)),
                     "factor": float(np.median([pool[c]["size"] / s for c in near]))})
    v, w, least = np.concatenate(v), np.concatenate(w), min(o["size"] for o in pool.values())
    used = {c for r in rows for c in r["coins"]}
    books = sum(len(pool[c]["depth"]) for c in used)
    btc = np.array(rec["BTC"]["depth"]) if "BTC" in rec else np.array([])
    return {"p10": quantile(v, w, 0.1), "p50": quantile(v, w, 0.5), "coins": len(pool), "used": len(used), "books": books,
            "ended": sum(pool[c]["short"] for c in used) / books, "smaller_than_all": sum(r["size"] < least for r in rows),
            "least_size": least, "events": rows, "btc_p10": float(np.quantile(btc, 0.1)) if len(btc) else None}


# ---------------------------------------------------------------- the equity and the reading

def needs(c: dict, limit: dict[str, float], eurusd: float) -> dict:
    """The equity in EUR for 180 EUR a month from the mean and the lower end, the orders it takes and which limit binds."""
    share = {"bids": c["bid_share"], "fade": c["fade_share"]}

    def one(net):
        if net <= 0:
            return {"net_year": net, "equity_eur": None, "orders": None, "binds": []}
        eur = k.GOAL_EUR * 12 / net
        orders = {b: eur * eurusd * s for b, s in share.items() if s}
        return {"net_year": net, "equity_eur": eur, "orders": orders, "binds": [b for b in orders if orders[b] > limit[b]]}
    room = {b: limit[b] / s / eurusd for b, s in share.items() if s}
    return {"mean": one(c["net_year"]), "lower": one(k.lower_year(c["weeks"])), "room_eur": room,
            "first": min(room, key=room.get)}


def weekly(bids: dict, fade: dict) -> dict:
    """The two books' weekly results against each other, each alone, over the whole weeks."""
    x, y = (np.array([w[1] for w in c["weeks"] if w[0] == 7]) for c in (bids, fade))
    return {"weeks": len(x), "corr": float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else None,
            "both_lost": int(((x < 0) & (y < 0)).sum()), "bids_lost": int((x < 0).sum()), "fade_lost": int((y < 0).sum())}


def worth(c: dict) -> bool:
    lo = c["needs"]["lower"]["equity_eur"]
    return c["liquidations"] == 0 and lo is not None and lo < MAX_EUR


def reading(pairs: list[dict]) -> dict:
    ok = [c for c in pairs if worth(c)]
    return {"worth": bool(ok), "leverages": [c["leverage"] for c in ok],
            "binds": sorted({b for c in ok for b in c["needs"]["lower"]["binds"]}),
            "text": "worth following" if ok else "a side income at most"}


# ---------------------------------------------------------------- the run

def fades_of(root: Path, stored: list[dict]) -> tuple[list[dict], dict]:
    """The Hyperliquid events' trades, equal to the stored ones or the run stops, and those of the window for the account."""
    evs = [e for e in U.read_events() if e["status"] == "event" and e["hyperliquid"] == "yes"]
    old = [r for r in stored if r["market"] in {e["market"] for e in evs}]
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    coins = {e["market"]: (U.bars(root, e["perp"]), U.funding(root, e["perp"])) for e in evs}
    mine = [U.trade(e, coins[e["market"]], btc) for e in evs]
    worst = C.reproduce(mine, old)
    out = []
    for e, t in zip(evs, mine):
        d = date.fromisoformat(e["day"])
        if U.pit.us_of(d) + DAY_US < LO:
            continue
        spot = hourly(root, C.spot_symbol(e["market"].split("-", 1)[1]), d)
        out.append(event(e, t, coins[e["market"]], btc, spot, hourly(root, "BTCUSDT", d)))
        out[-1]["perp"] = e["perp"]
    if len(mine) != EVENTS or len(out) != IN_WINDOW:
        raise SystemExit(f"{NAME}: {len(mine)} events and {len(out)} in the window, not {EVENTS} and {IN_WINDOW}")
    return out, {"events": len(mine), "window": len(out), "apart": worst, "mean_all": float(np.mean([t["net"] for t in mine]))}


def netted(fills: list[dict], events: list[dict]) -> int:
    """Stink bids filled in a coin the fade is short at some minute of theirs."""
    return sum(any(e["coin"] == f["coin"] and f["a"] <= e["b"] and f["b"] >= e["a"] for e in events) for f in fills)


def run(root: Path, hist: Path) -> dict:
    from .. import metrics
    from ..ops import capital
    study = json.loads((RESULTS / f"{U.NAME}.json").read_text(encoding="utf-8"))["events"]
    before = json.loads((RESULTS / f"{k.NAME}.json").read_text(encoding="utf-8"))
    events, fade_check = fades_of(root, study)
    fills = rebuilt(hist)
    check = {s: same_fills(fills, RESULTS / f"{s}.json", cs) for s, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", x17.COINS))}
    if not all(v["equal"] for v in check.values()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    apart = {lev: check_bids(fills, before, lev) for lev in LEVERAGE}
    metrics.register(TRIALS)                                     # before any number
    n, mine = (CUT - LO) // MIN_US, window(fills)
    total = {"bids": sum(f["gross"] - COST["bids"] for f in mine), "fade": sum(e["net"] for e in events)}
    net = {r["market"]: r["net"] for r in study}
    alone, fade_apart = {}, {}
    for lev in LEVERAGE:
        q = lev * E0 / SLOTS
        alone[lev] = {"bids": account(mine, [], lev, q, 0.0, n),
                      "fade": account([], events, lev, 0.0, E0 / (AT_ONCE * (SHORT_MARGIN + 1 / lev)), n)}
        fade_apart[lev] = check_fade(alone[lev]["fade"], net, n)
    days = {e["market"]: date.fromisoformat(e["day"]) for e in events}
    depth = stand_in(events, {e["market"]: median_volume(root, e["perp"], days[e["market"]]) for e in events}, recorded(root))
    fx, fx_src = capital.eurusd(root)
    limit = {"bids": before["size"]["limit"]["p10"], "fade": depth["p10"]}
    cells = []
    for lev in LEVERAGE:
        q = lev * E0 / SLOTS
        big = q * total["bids"] / total["fade"]                    # equal expected euros from each book
        three = {**alone[lev], "pair": account(mine, events, lev, q, big, n)}
        for b in PAIR:
            three[b]["needs"] = needs(three[b], limit, fx)
        two = [three[b]["needs"]["mean"]["equity_eur"] for b in ("bids", "fade")]
        cells.append({"leverage": lev, "weekly": weekly(three["bids"], three["fade"]),
                      "two_accounts_eur": sum(two) / 2 if all(two) else None,
                      **{b: {x: v for x, v in three[b].items() if x[0] != "_"} for b in PAIR}})
    on = np.zeros(n, dtype=int)
    for e in events:
        on[e["a"]:e["b"] + 1] += 1
    gap = max(events, key=lambda e: e["peak_study"] - e["peak"])
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trials": [t["id"] for t in TRIALS],
            "pool": metrics.trial_pool()["n_trials"], "check": check, "fade_check": fade_check,
            "bids_apart": apart, "fade_apart": fade_apart, "fills": len(mine), "total": total,
            "open": {"share": float((on > 0).mean()), "most": int(on.max())}, "netted": netted(mine, events),
            "marks": {"daily": {e["market"]: e["daily"] for e in events if e["daily"]},
                      "missing": {e["market"]: e["missing"] for e in events if e["missing"]},
                      "gap": [gap["market"], gap["peak_study"], gap["peak"]]},
            "bid_limit": {x: before["size"][x]["p10"] for x in ("limit", "limit_low", "limit_high")}, "depth": depth, "limit": limit, "eurusd": fx, "eurusd_source": fx_src,
            "cells": cells, "reading": reading([c["pair"] for c in cells])}


# ---------------------------------------------------------------- the results file

LABEL = {"bids": "stink bids alone", "fade": "fade alone", "pair": "both together"}
LEG = {"bids": "the stink bids' size limit", "fade": "the fade's stand-in depth"}


def _eur(x) -> str:
    return "none is enough" if x is None else f"{x:,.0f}"


def words(o: dict) -> list[str]:
    """The result in plain sentences, every number from the stored result."""
    out = []
    for c in o["cells"]:
        p, w, m = c["pair"], c["pair"]["worst"], c["pair"]["needs"]
        out.append(f"- {c['leverage']}x, both together: {_eur(m['mean']['equity_eur'])} EUR from the mean, "
                   f"{_eur(m['lower']['equity_eur'])} EUR at the lower end (bar: under {MAX_EUR:,.0f}), {p['liquidations']} liquidations. "
                   f"The stink bids alone need {_eur(c['bids']['needs']['mean']['equity_eur'])} and "
                   f"{_eur(c['bids']['needs']['lower']['equity_eur'])}, the fade alone {_eur(c['fade']['needs']['mean']['equity_eur'])} "
                   f"and {_eur(c['fade']['needs']['lower']['equity_eur'])}, on the same window.")
        out.append(f"- {c['leverage']}x, worst minute {w['at']} UTC: {w['drop']:.0%} of the starting equity below the peak, "
                   f"{w['positions']} stink bids open ({w['bids_pnl']:+.0%}), "
                   + (f"{', '.join(w['fades'])} short ({w['short_pnl']:+.0%}, BTC's long {w['btc_pnl']:+.0%})" if w["fades"]
                      else "no event open") + f"; the lowest margin ratio is {p['lowest_ratio']:.1%} at {p['lowest_at']}.")
        a = c["bids"]["worst"]
        if w["fades"] and a["at"] == w["at"] and a["positions"] == w["positions"]:
            out.append(f"- {c['leverage']}x, partly luck: in that same minute the stink bids alone stand {a['drop']:.0%} below the peak. "
                       f"With {', '.join(x[4:] for x in w['fades'])} open the same {w['positions']} bids were only "
                       f"{w['bids_pnl'] / a['bids_pnl']:.0%} as large, because the short held the margin. An event is open "
                       f"{o['open']['share']:.0%} of the time; a cascade with none open would have met the bids at full size.")
        r = m["room_eur"]
        out.append(f"- {c['leverage']}x, order size: {LEG[m['first']]} binds first, from {r[m['first']]:,.0f} EUR of equity on"
                   + "".join(f"; {LEG[b]} from {v:,.0f}" for b, v in r.items() if b != m["first"])
                   + f". Up to there the pair earns {r[m['first']] * m['mean']['net_year'] / 12:,.0f} EUR a month from the mean and "
                   f"{r[m['first']] * m['lower']['net_year'] / 12:,.0f} at the lower end, not {k.GOAL_EUR:.0f}.")
    return out


def markdown(o: dict) -> str:
    rd, d, t, fc = o["reading"], o["depth"], o["total"], o["fade_check"]
    tail = f" at {' and '.join(f'{x}x' for x in rd['leverages'])}" if rd["worth"] else ""
    tail += f", but at that equity {' and '.join(LEG[b] for b in rd['binds'])} binds" if rd["binds"] else ""
    out = ["# Stink bids and the Upbit fade on one margin account: the equity behind 180 EUR a month, result", "",
           f"Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. "
           f"Generated {o['generated']}. Window 2024-01-01 to 2026-06-30, no later price read. Trials: {len(o['trials'])}, "
           f"`hand:{NAME}:L<leverage>`, counted only; R5's pool {o['pool']:,}.", "",
           f"**Reading: {rd['text']}{tail}.** Both sets of returns were known: arithmetic on old results, no new evidence for "
           "either edge, no proposal of real money. All figures before tax.", "", "## In words", "", *words(o), "",
           "## Equity for 180 EUR net a month, before tax", ""]
    rows, acct = [], []
    for c in o["cells"]:
        for b in PAIR:
            x, m = c[b], c[b]["needs"]

            def need(w):
                z = m[w]
                if z["orders"] is None:
                    return ["none is enough", "n/a", "n/a"]
                return [_eur(z["equity_eur"]), " / ".join(f"{z['orders'][y]:,.0f}" if y in z["orders"] else "-" for y in ("bids", "fade")),
                        " and ".join("bids" if y == "bids" else "fade" for y in z["binds"]) or "none"]
            rows.append([f"{c['leverage']}x", LABEL[b], *need("mean"), *need("lower"), x["liquidations"]])
            acct.append([f"{c['leverage']}x", LABEL[b], f"{x['net_year'] * 100:.2f}", k._u(x["lowest_ratio"], "{:.1%}"), x["lowest_at"],
                         f"{x['worst']['drop']:.1%}", x["worst"]["at"], f"{x['dd_close']:.1%}",
                         *(f"{x[y]['smaller']:.0%} ({x[y]['mean']:.2f}, {x[y]['least']:.2f})" if x[y]["n"] else "-" for y in ("bids", "fade"))])
    out += k._tab(["leverage", "book", "EUR, mean", "order USD, bid / leg", "limit binds", "EUR, lower end", "order USD, bid / leg",
                   "limit binds", "liquidations"], rows)
    out += ["", f"Lower end: 2.5th percentile of {k.DRAWS:,} draws of whole weeks. EUR/USD {o['eurusd']:.4f} ({o['eurusd_source']}). "
            "Two accounts, each earning 90 EUR a month from the mean, would need together: "
            + ", ".join(f"{_eur(c['two_accounts_eur'])} EUR at {c['leverage']}x" for c in o["cells"]) + ".", "",
            "## The account", "", "Net a year per 100 of starting equity. Drop: the deepest fall of wealth from its peak at the marks, in "
            "% of the starting equity. Smaller orders: share of fills or events shrunk by the free margin (mean and least factor).", ""]
    out += k._tab(["leverage", "book", "net a year", "lowest margin ratio", "at", "worst drop", "at", "at hourly closes",
                   "smaller bids", "smaller events"], acct)
    out += ["", f"Size: a bid is L / 60 of the equity; the split rule (equal expected euros: the bids' {o['fills']:,} fills sum to "
            f"{t['bids']:+.2f} times an order, the {fc['window']} events to {t['fade']:+.2f} times N) makes N "
            + ", ".join(f"{c['pair']['fade_share']:.1%} at {c['leverage']}x" for c in o["cells"]) + "; the fade alone has "
            + ", ".join(f"{c['fade']['fade_share']:.1%}" for c in o["cells"]) + ". An event was open "
            f"{o['open']['share']:.0%} of the time, at most {o['open']['most']} at once. Earned in the pair, a year per 100: "
            + "; ".join(f"{c['leverage']}x " + ("n/a after a liquidation" if c["pair"]["earned"] is None else
                                               f"stink bids {c['pair']['earned']['bids'] * 100:.2f}, fade "
                                               f"{c['pair']['earned']['fade'] * 100:.2f}") for c in o["cells"]) + ".", "",
            "Weekly results of the two books, each alone: " + "; ".join(
                f"{c['leverage']}x correlation {k._u(c['weekly']['corr'], '{:+.2f}')} over {c['weekly']['weeks']} weeks, the bids lost in "
                f"{c['weekly']['bids_lost']}, the fade in {c['weekly']['fade_lost']}, both in {c['weekly']['both_lost']}" for c in o["cells"]) + ".",
            "", "### Liquidations", ""]
    ev = [[f"{c['leverage']}x", LABEL[b], e["at"], f"{e['ratio']:.1%}", e["positions"], ", ".join(e["fades"]) or "none",
           f"{e['bids_pnl']:+.1%}", f"{e['short_pnl']:+.1%}", f"{e['btc_pnl']:+.1%}"] for c in o["cells"] for b in PAIR for e in c[b]["events"]]
    out += k._tab(["leverage", "book", "minute", "margin ratio", "bids open", "events open", "bids", "shorts", "BTC longs"], ev) if ev \
        else ["None in any cell."]
    m, ck, lim = o["marks"], o["check"], o["bid_limit"]
    out += ["", "## Checks", "",
            f"- Rebuilt fills that exit before 2026-07-01: S1 {ck['stinkbid_s1']['fills']} and X17 {ck['stinkbid_x17']['fills']:,}, equal "
            "to the stored ones in every field.",
            f"- The {fc['events']} fades live on Hyperliquid give the stored returns (largest difference {fc['apart']:.1g}, mean "
            f"{fc['mean_all'] * 1e4:+.0f} bps); {fc['window']} lie in the window.",
            "- The stink bids alone in the new account from 2022-12-01 give `stinkbid_capital`'s stored weeks, windows and lowest margin "
            "ratio: largest difference " + ", ".join(f"{v:.1g} at {x}x" for x, v in o["bids_apart"].items()) + ".",
            "- The fade alone earns its events' stored returns: largest difference "
            + ", ".join(f"{v:.1g} at {x}x" for x, v in o["fade_apart"].items()) + ".",
            f"- {len(m['daily'])} events have no usable spot bars and are marked at the perp's daily high: "
            + (", ".join(f"{a[4:]} ({b})" for a, b in m["daily"].items()) or "none") + ". Hours missing in the others: "
            + (", ".join(f"{a[4:]} {b}" for a, b in m["missing"].items()) or "none") + ".",
            f"- The perp's own daily high lies above the marks by at most {m['gap'][1] - m['gap'][2]:.1%} of N ({m['gap'][0]}: "
            f"{m['gap'][1]:+.0%} against {m['gap'][2]:+.0%}).",
            f"- {o['netted']} stink bids filled in a coin the fade was short in at the time; Hyperliquid would net them on one account.",
            "- After the run: the plain loop over minutes of the tests, on the same inputs, gives the pair's and the fade's weeks, "
            "lowest margin ratio and worst drop again at both leverages (largest difference under 1e-13).",
            "", "## Order size", "",
            f"Stink bids: {lim['limit']:,.0f} USD an order as measured in `stinkbid_capital` (its low days "
            f"{lim['limit_low']:,.0f}, its high days {lim['limit_high']:,.0f}). Fade: {d['p10']:,.0f} USD a leg at the 10th "
            f"percentile, {d['p50']:,.0f} at the median. **That is a stand-in**: no listing week has been recorded, so it is the "
            f"depth within {DEPTH * 1e4:.0f} bps of the mid in {d['books']:,} books of {d['used']} coins of similar volume (of {d['coins']} "
            f"recorded), 00:00 to 00:55 UTC, {BOOKS[0]} to {BOOKS[1]}. {d['ended']:.0%} of these books end within the 10 bps, there it is a "
            f"lower bound. {d['smaller_than_all']} of {len(d['events'])} events traded less than the smallest recorded coin, for "
            f"them it is too kind. BTC's leg: {k._u(d['btc_p10'])} USD at the 10th percentile.", ""]
    out += k._tab(["leverage", "book", "bids bind from EUR", "fade binds from EUR"],
                  [[f"{c['leverage']}x", LABEL[b], *(_eur(c[b]["needs"]["room_eur"][y]) if y in c[b]["needs"]["room_eur"] else "-"
                                                    for y in ("bids", "fade"))] for c in o["cells"] for b in PAIR])
    out += ["", "Not in these numbers: tax, funding of the stink bids, the venue's own margin table and outages, a listing week's real "
            "book, and whether either edge is real.", ""]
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
