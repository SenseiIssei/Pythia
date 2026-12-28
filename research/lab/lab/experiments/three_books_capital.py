"""What equity 180 EUR a month needs if the stink bids, the Upbit fade and m4_hl_small share one Hyperliquid account
(results/three_books_capital_prereg.md).

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<scratch with m4h/hl_meta.json> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<the run's copy> OMP_WAIT_POLICY=PASSIVE flock <heavy lock> \
        python -m lab.experiments.m4h_hl_prices --stage repro       the refit, m4_hl_small's stored series or a stop
    ... python -m lab.experiments.three_books_capital --stage targets    its targets with Hyperliquid's prices into <scratch>
    ... python -m lab.experiments.three_books_capital --stage run        the one run
    ... python -m lab.experiments.three_books_capital_check              the second program, which must agree
    python -m lab.experiments.three_books_capital --report               the tables again from the .json

event_books_capital's stored cells come back first. Then its account with M4's legs added: a capital fixed like a bid's
notional, marked at each spot bar's low (longs) and high (shorts), coins held by two books netted. Sizes by equal weekly
volatility on 2024. All three series are known: arithmetic, no new evidence. Two counted trials. No key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from . import event_books_capital as eb
from . import m4h
from . import stinkbid_capital as k
from . import stinkbid_exit_depth as xd
from . import stinkbid_hl_lows as hl
from . import stinkbid_s1 as s1

NAME = "three_books_capital"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
MIN_US, HOUR_US, DAY_US, DAY = s1.MIN_US, s1.HOUR_US, 24 * s1.HOUR_US, 1440

# the pre-registered numbers
LO, CUT, LEVERAGE, E0 = eb.LO, eb.CUT, eb.LEVERAGE, eb.E0
BID_COST = "20"
AT_EUR = 10_000.0                               # the equity the 10 USD minimum is applied at, and the bar
SHARE, CAP = 0.05, 0.10                         # of M4's capital: a new position, the cut
TAKER, OWN = 4.5, 3.15                          # bps: the venue's fee; the book's own orders above the universe's mean
BOOK_COST = ((11.5, 2.3), (150.0, 2.6), (500.0, 3.0), (1500.0, 4.2))       # USD, mean bps, results/m4_fill_c2_r2.md
M4_MAINT = 1 / 6                                # of both sides: half the initial margin at 3x
M4_LIMIT = 1500.0
FULL_BARS = 20
VOL_WEEKS = 52
JUDGED, MAX_DROP = ("halved", 2), 0.50
SAME = 1e-9
CRASH = (s1._us("2025-10-10") - LO) // HOUR_US
BOOKS = ("bids", "fade", "m4")
SETS = (("bids",), ("fade",), ("m4",), ("bids", "fade"), ("bids", "m4"), ("fade", "m4"), BOOKS)
CASES = ("stored", "halved")
TRIALS = [{"id": f"hand:{NAME}:L{lev}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for lev in LEVERAGE]


def rate(usd) -> np.ndarray:
    """What M4 pays per USD traded, by the size of the order in USD."""
    x, y = np.array(BOOK_COST).T
    u = np.asarray(usd, dtype=float)
    return (TAKER + OWN + np.interp(u, x, y) + np.maximum(0.0, u - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2])) / 1e4


# ---------------------------------------------------------------- the third book's legs

def path(T: dict, capital: float, cost=rate, grow: bool = False, least: float = m4h.MIN_ORDER) -> dict:
    """m4h_hl_prices.account on fixed sides with a constant capital in USD (grow: the account's own, as there). Per day, in
    shares of the capital: W (n, N) what is held after the orders, gain the price's and funding's part, cost, and full the
    cost of opening the whole book of that day. cost: a rate by order size, or (n, N) rates a side."""
    sides, px, R, F, dec = T["sides"], T["px"], T["R"], T["F"], T["dec"]
    n, N = sides.shape
    pos, eq, W = np.zeros(N), float(capital), np.zeros((n, N))
    gain, paid, full, sent, small = np.zeros(n), np.zeros(n), np.zeros(n), 0, 0
    fee = (lambda a, j, u: float(cost(u))) if callable(cost) else (lambda a, j, u: cost[a, j])
    for a in range(n):
        w = pos / eq
        aim = np.where(np.sign(w) == sides[a], np.sign(w) * np.minimum(np.abs(w), CAP), SHARE * sides[a])
        for j in np.flatnonzero((aim != 0) | (pos != 0)):
            goal = m4h.round_size(aim[j] * eq, px[a, j], dec[j]) if least else aim[j] * eq
            delta = abs(goal - pos[j])
            if delta < 1e-12 * eq or (goal != 0 and delta < least):
                small += delta >= 1e-12 * eq
                continue
            sent += 1
            paid[a] += delta * fee(a, j, delta) / eq
            pos[j] = goal
        W[a] = pos / eq
        gain[a] = float(pos @ (R[a] - F[a])) / eq
        full[a] = sum(abs(pos[j]) * fee(a, j, abs(pos[j])) for j in np.flatnonzero(pos)) / eq
        pos = pos * (1 + R[a])
        if grow:
            eq *= 1 + gain[a] - paid[a]
    return {"W": W, "gain": gain, "cost": paid, "full": full, "net": gain - paid, "sent": sent, "small": small, "end": eq}


def marks(T: dict, spot, candles: dict) -> dict:
    """(n, 24, N) ratios to the price at the day's fill: "close" after each hour (the last one is Hyperliquid's own move),
    "low" and "high" of it, for every coin day held. spot(symbol): {open time: (high, low, close)}; candles: {coin: {day:
    (high, low, close)}}."""
    n, N = T["sides"].shape
    out = {x: np.ones((n, 24, N)) for x in ("close", "low", "high")}
    out["daily"] = []
    for j in range(N):
        held = np.flatnonzero(T["sides"][:, j])
        bars, hc = spot(T["syms"][j]) if len(held) else {}, candles.get(T["coin"][j], {})
        for a in held:
            t0, end = int(T["fill_us"][a]), 1 + T["R"][a, j]
            got = [bars.get(t0 + i * HOUR_US) for i in range(24)]
            before = [bars[t] for t in range(t0 - 24 * HOUR_US, t0, HOUR_US) if t in bars]
            c, l, h = (out[x][a, :, j] for x in ("close", "low", "high"))
            own = hc.get(t0), hc.get(t0 - DAY_US)
            own = (own[0][0] / own[1][2], own[0][1] / own[1][2]) if T["usable"][a, j] and all(own) else None
            if len(before) and sum(b is not None for b in got) >= FULL_BARS:
                ref, last = before[-1][2], 1.0
                for i, b in enumerate(got):
                    h[i], l[i], c[i] = (last, last, last) if b is None else (b[0] / ref, b[1] / ref, b[2] / ref)
                    last = c[i]
                if own:
                    l[int(l.argmin())] = min(l.min(), own[1])
                    h[int(h.argmax())] = max(h.max(), own[0])
            elif own:
                h[:], l[:] = own
                out["daily"].append([T["syms"][j], k.stamp(t0)[:10]])
            else:
                raise SystemExit(f"{NAME}: {T['syms'][j]} has no price of {k.stamp(t0)} on either venue")
            c[23], l[23], h[23] = end, min(l[23], end), max(h[23], end)
    return out


class Third:
    """The book that stands, M4 (or nothing), for event_books_capital.account, and the netting of coins held twice. `P`: a
    path, `size` its capital in the account's units, `drag` what every day loses besides."""

    def __init__(self, n: int, T: dict | None = None, P: dict | None = None, M: dict | None = None, size: float = 0.0,
                 drag: float = 0.0, net: bool = True, closes: bool = False, lo: int = LO):
        self.n, self.net, self.size, self.base, self.col, self.dead = n, net, size, None, {}, []
        self.freed, self.equity = np.zeros(n), np.zeros(n // 60)
        self.open: dict[str, list[tuple]] = {}
        self.met = {"bids": 0, "bids_fade": 0, "bids_long": 0, "fade": 0, "fade_btc": 0}
        if P is None or not size:
            return
        W, days = P["W"] * size, len(P["W"])
        self.first = int((T["fill_us"][0] - lo) // MIN_US)
        mk = np.where(W[:, None, :] >= 0, M["close" if closes else "low"], M["close" if closes else "high"])
        self.W, self.C, self.K = W, M["close"], mk
        self.col = {s.split("~")[0].removesuffix("USDT"): [] for s in T["syms"]}
        for j, s in enumerate(T["syms"]):
            self.col[s.split("~")[0].removesuffix("USDT")].append(j)
        w = M4_MAINT / k.MAINT
        gross, after = np.abs(W).sum(1), (np.abs(W)[:, None, :] * self.C).sum(2)
        ran = (W[:, None, :] * (self.C - 1)).sum(2)
        day = P["gain"] * size - drag * size
        self.gross, self.full, self.days = gross, P["full"] * size, days
        a, b = self.first, self.first + days * DAY
        base = [np.zeros(n + 2) for _ in range(5)]
        pnl, need, upl, mark, move = base
        pnl[a:b] = np.repeat((W[:, None, :] * (mk - 1)).sum(2).ravel(), 60)
        need[a:b] = np.repeat((np.abs(W)[:, None, :] * mk).sum(2).ravel() * w, 60)
        ran[:, 23] = day                                             # the day's result, booked at the next 00:00
        after[:, 23] = np.r_[gross[1:], 0.0]
        upl[a:b] = self._late(ran, np.zeros(days))
        mark[a:b] = self._late(after, gross)
        if a:
            mark[a - 1] = gross[0]                                   # what stands open after the first orders
        move[a + DAY:b + 1:DAY] += day
        move[a:b:DAY] -= P["cost"] * size
        self.base, self.day, self.cost = base, day, P["cost"] * size

    @staticmethod
    def _late(v: np.ndarray, start: np.ndarray) -> np.ndarray:
        """Hourly closes (days, 24) as minutes: each from its hour's last minute on, the day's start before the first."""
        x = np.repeat(np.c_[start, v[:, :-1]].ravel(), 60)
        x[59::60] = v.ravel()
        return x

    def start(self, lev: float, *arrays) -> None:
        self.lev, self.arrays = lev, arrays
        for z, v in zip(arrays, self.base or ()):
            z += v

    def again(self, t: int) -> None:
        """A liquidation in minute t: everything is gone, M4 opens its book of the next day anew."""
        self.open, self.freed[t:] = {}, 0.0
        t1 = (t // DAY + 1) * DAY
        self.dead.append((t, t1))
        d = (t1 - self.first) // DAY if self.base else -1
        if not self.base or not 0 <= d < self.days:
            return
        for z, v in zip(self.arrays, self.base):
            z[t1:] += v[t1:]
        self.arrays[3][t1 - 1] += self.base[3][t1 - 1]
        self.arrays[4][t1] += -self.full[d] - self.base[4][t1]

    def _m4(self, coin: str, a: int, b: int) -> tuple[np.ndarray, np.ndarray]:
        """M4's signed value in a coin at the last close and at the marks, minutes a to b."""
        close, mark = np.zeros(b - a + 1), np.zeros(b - a + 1)
        for j in self.col.get(coin, ()):
            d0, d1 = max(0, (a - self.first) // DAY), min(self.days, (b - self.first) // DAY + 1)
            if d1 <= d0 or not self.W[d0:min(d1 + 1, self.days), j].any():
                continue
            w = self.W[d0:d1, j]
            v = w[:, None] * self.C[d0:d1, :, j]
            v[:, 23] = np.r_[self.W[d0 + 1:d1 + 1, j], np.zeros(max(0, d1 + 1 - self.days))]
            at = self.first + d0 * DAY
            i, m = max(a, at), min(b + 1, at + (d1 - d0) * DAY)
            close[i - a:m - a] += self._late(v, w)[i - at:m - at]
            mark[i - a:m - a] += np.repeat((w[:, None] * self.K[d0:d1, :, j]).ravel(), 60)[i - at:m - at]
        for t, t1 in self.dead:
            if t <= b and a < t1:
                close[max(0, t - a):max(0, t1 - a)] = mark[max(0, t - a):max(0, t1 - a)] = 0.0
        return close, mark

    def _free(self, coin: str, a: int, b: int, extra=()) -> tuple[np.ndarray, np.ndarray]:
        """What netting takes off the coin's initial margin's notional (last closes) and off `need` (marks)."""
        long, short = np.zeros((2, b - a + 1)), np.zeros((2, b - a + 1))
        for is_long, a1, b1, close, mark in [*self.open.get(coin, ()), *extra]:
            i, m = max(a, a1), min(b, b1) + 1
            if i < m:
                (long if is_long else short)[:, i - a:m - a] += np.stack([close, mark])[:, i - a1:m - a1]
        m4 = np.stack(self._m4(coin, a, b))
        long, own = long + np.maximum(m4, 0), np.maximum(-m4, 0)
        with_m4 = np.minimum(long[0], own[0])
        fade = np.minimum(long[0] - with_m4, short[0])
        return 2 * with_m4 + fade, np.minimum(long[1], own[1] + short[1]) * (1 + eb.SHORT_MAINT / k.MAINT)

    def _add(self, coin: str, is_long: bool, a: int, close: np.ndarray, mark: np.ndarray) -> bool:
        """One more position in a coin; the margin it sets free is taken off the account's minutes. Whether it met another."""
        close = close.copy()
        close[-1] = 0.0                                              # closed at the end of its last minute
        b, p = a + len(close) - 1, (is_long, a, a + len(close) - 1, close, mark)
        old, new = self._free(coin, a, b), self._free(coin, a, b, (p,))
        self.open.setdefault(coin, []).append(p)
        less = new[0] - old[0]
        if self.net:
            self.arrays[3][a:b + 1] -= less
            self.arrays[1][a:b + 1] -= new[1] - old[1]
            self.freed[a:b + 1] += less
        return bool((less > 0).any())

    def bid(self, f: dict, x: float) -> None:
        a, b = f["a"], f["b"]
        own = self._m4(f["coin"], a, b)[0]
        self.met["bids_fade"] += any(not o[0] and o[1] <= b and a <= o[2] for o in self.open.get(f["coin"], ()))
        self.met["bids_long"] += bool((own > 0).any())
        self.met["bids"] += bool((own < 0).any())
        self._add(f["coin"], True, a, x * f["closes"], x * f["lows"])

    def fade(self, e: dict, x: float) -> None:
        self.met["fade"] += self._add(e["coin"], False, e["a"], x * e["short"], x * e["hi"])
        self.met["fade_btc"] += self._add("BTC", True, e["a"], x * e["btc"], x * e["blo"])

    def legs(self, t: int) -> dict:
        """M4's open P&L at the marks of a minute, in shares of E0."""
        d, h = divmod((t - self.first) // 60, 24) if self.base else (-1, 0)
        if not self.base or not 0 <= d < self.days or any(a < t < b for a, b in self.dead):
            return {"m4_long": 0.0, "m4_short": 0.0}
        v = self.W[d] * (self.K[d, h] - 1) / E0
        return {"m4_long": float(v[self.W[d] > 0].sum()), "m4_short": float(v[self.W[d] < 0].sum())}

    def summary(self) -> dict:
        """How often two books met in a coin and the margin that set free, in shares of E0."""
        on = self.freed > 1e-9
        short = 0
        if self.base:
            at = np.arange(self.first, self.first + self.days * DAY, DAY)
            short = int((self.equity[at // 60] < self.gross / self.lev).sum())
        return {**self.met, "hours": float(on.reshape(-1, 60).any(1).mean()), "uncovered_days": short,
                "freed_mean": float(self.freed[on].mean() / self.lev / E0) if on.any() else 0.0,
                "freed_most": float(self.freed.max() / self.lev / E0)}


# ---------------------------------------------------------------- the inputs

def rep_dir() -> Path:
    from .. import report
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def targets(log=print) -> int:
    """m4_hl_small's stored targets with Hyperliquid's prices, funding and decimals into the report folder."""
    from . import lowvol_hl_small as lh
    from . import m4_bagged as mb
    from . import m4h_hl_prices as H
    if not lh.load("repro")["ok"]:
        raise SystemExit("the stored m4_hl_small series was not reproduced")
    Q, st, _, X, I = lh.prepare(log)
    old = json.loads((RESULTS / f"{H.NAME}.json").read_text(encoding="utf-8"))
    stored = json.loads((RESULTS / f"{mb.NAME}.json").read_text(encoding="utf-8"))["books"][H.BOOK]["single"]["clean"]
    if st["sha256"] != old["panel"]:
        raise SystemExit("the panel is not the one of m4h_hl_prices")
    close = m4h.panel_matrix(Q, X["days"], X["syms"], "close")
    t0, t1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    C, usd = H.candles(X["days"], X["coin"])
    F = H.funding_0(X["days"], X["coin"], X["cols"])
    _, r = H.study(X, I["costs"], I["listed"], close, C, usd, F, t0, t1, np.asarray(stored["oos_returns"], dtype=float))
    a, j = np.nonzero(r["sides"])
    V = H.venues(X, close, C, F, (np.r_[t0 + a, t0 + a + 1], np.r_[j, j]))
    rows, use = slice(r["late"], r["late"] + len(r["sides"])), np.flatnonzero((r["sides"] != 0).any(0))
    v = V["hyperliquid"]
    pick = lambda m: m[rows][:, use]                                              # noqa: E731
    T = {"sides": r["sides"][:, use].astype(float), "px": pick(v["px"]), "R": pick(v["R"]), "F": pick(v["F"]),
         "usable": pick(V["usable"]), "S": pick(I["costs"]), "fill_us": X["days"][rows] + m4h.DAY_US,
         "dec": np.array([-1 if X["dec"][q] is None else X["dec"][q] for q in use]),
         "syms": np.array([X["syms"][q] for q in use]), "coin": np.array([X["coin"][q] for q in use])}
    np.savez_compressed(rep_dir() / "m4.npz", **T)
    H.handover(X, I["costs"], r["sides"], r["late"]).write_parquet(rep_dir() / "targets.parquet")
    log(f"targets of {len(r['sides'])} days in {len(use)} coins; series H within {again(load_targets()):.2g} a day")
    return 0


def load_targets() -> dict:
    with np.load(rep_dir() / "m4.npz") as z:
        T = {x: z[x] for x in z.files}
    T |= {"dec": [None if d < 0 else int(d) for d in T["dec"]], "syms": [str(s) for s in T["syms"]], "coin": [str(s) for s in T["coin"]]}
    return T


def again(T: dict) -> float:
    """The largest daily difference of `path` on 230 USD, growing, at m4h_hl_prices' costs, to its stored series H."""
    want = np.array(json.loads((RESULTS / "m4h_hl_prices.json").read_text(encoding="utf-8"))["returns"]["H"])
    got = path(T, 230.0, T["S"], grow=True)["net"]
    d = float(np.abs(got - want).max()) if len(got) == len(want) else math.inf
    if not d <= SAME:
        raise SystemExit(f"{NAME}: m4_hl_small's stored series at Hyperliquid's closes does not come back ({d})")
    return d


def spot_bars(root: Path, symbol: str) -> dict[int, tuple[float, float, float]]:
    """{open time: (high, low, close)} of a coin's stored spot hours from two days before the window to its end."""
    import polars as pl
    d = root / "hist/binance_spot/klines_1h" / f"symbol={symbol.split('~')[0]}"
    files = [p for p in sorted(d.glob("*.parquet")) if "2023-12" <= p.stem[:7] < "2026-07"]
    if not files:
        return {}
    df = (pl.concat([pl.read_parquet(p, columns=["open_time_us", "high", "low", "close"]) for p in files], how="vertical_relaxed")
          .filter((pl.col("open_time_us") >= LO - 2 * DAY_US) & (pl.col("open_time_us") < CUT)).unique("open_time_us", keep="first"))
    return {t: (h, lo, c) for t, h, lo, c in df.select("open_time_us", "high", "low", "close").iter_rows()}


def venue_bars(root: Path) -> dict[str, dict[int, tuple[float, float, float]]]:
    """{coin: {day: (high, low, close)}} of Hyperliquid's daily candles in the window."""
    import polars as pl
    df = (pl.read_parquet(root / "free/hl_perps_1d/candles.parquet", columns=["coin", "ts_us", "high", "low", "close"])
          .filter((pl.col("ts_us") >= LO - 2 * DAY_US) & (pl.col("ts_us") < CUT) & (pl.col("close") > 0)))
    out: dict[str, dict] = {}
    for c, t, h, lo, x in df.iter_rows():
        out.setdefault(c, {})[t] = (h, lo, x)
    return out


def reached(every: list[dict], root: Path, hist: Path) -> tuple[list[dict], dict]:
    """The stink bids as stinkbid_hl_lows leaves them: without the fills surely missed, funding paid, the lows of the day's
    low hour lowered; stops unless misses and mean funding are the stored ones."""
    days, spent = {}, []
    for c in k.COINS:
        spot = hl.day_table(hl.minutes(sorted((hist / f"symbol={c}USDT").glob("*.parquet")), CUT))
        days[c], _ = hl.both(c, spot, hl.venue_days(root, c))
    hl.reach(every, days)
    rates = {c: hl.funding(root, c) for c in k.COINS}
    for f in every:
        f["fund"] = hl.pays(f, rates[f["coin"]])[0] if f["covered"] else None
        spent += [f["fund"]] if f["fund"] is not None else []
    mean = math.fsum(spent) / len(spent)
    old = json.loads((RESULTS / f"{hl.NAME}.json").read_text(encoding="utf-8"))
    gone = sorted([f["coin"], f["level"], k.stamp(f["fill_t"])] for f in every if f["missed"])
    if gone != sorted(x[:3] for x in old["missed_fills"]) or not abs(mean * 1e4 - old["funding"]["mean"]) <= SAME:
        raise SystemExit(f"{NAME}: {len(gone)} missed fills and {mean * 1e4} bps of funding are not {hl.NAME}'s")
    out = [{**hl.lowered(f, days[f["coin"]], True), "gross": f["gross"] - (mean if f["fund"] is None else f["fund"])}
           for f in every if not f["missed"]]
    mine = [f for f in every if f["fill_t"] >= LO]
    return out, {"missed": len(gone), "funding_bps": mean * 1e4, "window": len(mine), "window_missed": sum(f["missed"] for f in mine),
                 "window_uncovered": sum(not f["covered"] for f in mine)}


def stored_again(fills: list[dict], events: list[dict], stored: dict) -> float:
    """event_books_capital's cells again; the largest relative difference, a stop above a double's rounding."""
    n, out = (CUT - LO) // MIN_US, []
    for c in stored["cells"]:
        lev = c["leverage"]
        q, share = lev * E0 / k.SLOTS, {b: c[b]["fade_share"] * E0 for b in eb.PAIR}
        got = {b: eb.account(fills if b != "fade" else [], events if b != "bids" else [], lev, q if b != "fade" else 0.0, share[b], n)
               for b in eb.PAIR}
        for x in got.values():
            x["needs"] = eb.needs(x, stored["limit"], stored["eurusd"])
        got["weekly"] = eb.weekly(got["bids"], got["fade"])
        out.append(xd.apart(xd.plain(got), {x: c[x] for x in got}, f"{eb.NAME}.{lev}x"))
    return max(out)


# ---------------------------------------------------------------- sizes, equity, reading

def vol(weeks: list[list[float]]) -> float:
    """Standard deviation of the weekly results over the whole weeks of 2024."""
    w = weeks[:VOL_WEEKS]
    if len(w) < VOL_WEEKS or any(x[0] != 7 for x in w):
        raise SystemExit(f"{NAME}: 2024 is not {VOL_WEEKS} whole weeks")
    return float(np.std([x[1] for x in w]))


def needs(c: dict, share: dict[str, float], limit: dict[str, float], fx: float) -> dict:
    """The equity in EUR for the goal from the mean and at the lower end, the largest orders, which limit binds. share: a
    book's largest order over the equity."""
    room = {b: limit[b] / s / fx for b, s in share.items()}

    def one(net):
        eur = k.GOAL_EUR * 12 / net if net > 0 else None
        orders = {b: eur * fx * s for b, s in share.items()} if eur else None
        return {"net_year": net, "equity_eur": eur, "orders": orders, "binds": [b for b in orders if orders[b] > limit[b]] if eur else []}
    return {"mean": one(c["net_year"]), "lower": one(k.lower_year(c["weeks"])), "room_eur": room, "first": min(room, key=room.get)}


def lower(c: dict) -> float:
    x = c["needs"]["lower"]["equity_eur"]
    return math.inf if x is None else x


def reading(cells: dict[str, dict]) -> dict:
    """The registered reading of the judged case's cells {set: cell}."""
    a = cells["+".join(BOOKS)]
    best = min(("+".join(s) for s in SETS if len(s) == 2), key=lambda s: lower(cells[s]))
    c = {f"lower end under {AT_EUR:,.0f} EUR": lower(a) < AT_EUR, "no liquidation": a["liquidations"] == 0,
         f"worst drop at most {MAX_DROP:.0%}": a["worst"]["drop"] <= MAX_DROP,
         "needs less than the best pair": lower(a) < lower(cells[best])}
    ok = all(c.values())
    return {"text": "worth a proposal once the ladder allows it" if ok else "side income at most", "ok": ok, "conditions": c,
            "equity_eur": a["needs"]["lower"]["equity_eur"], "best_pair": best,
            "best_pair_eur": cells[best]["needs"]["lower"]["equity_eur"], "binds": a["needs"]["lower"]["binds"]}


# ---------------------------------------------------------------- the run

def cell(books: tuple[str, ...], lev: int, D: dict, Z: dict, case: str, net: bool = True, closes: bool = False) -> dict:
    """One account: the books of `books` at the sizes Z of this leverage."""
    n = D["n"]
    m4 = "m4" in books
    t = Third(n, D["T"], Z["path"], D["M"], Z["m4"] * E0, Z["drag"] if case == "halved" else 0.0, net, closes) if m4 else Third(n, net=net)
    c = eb.account(D["fills"] if "bids" in books else [], D["events"] if "fade" in books else [], lev,
                   Z["bids"] * E0 if "bids" in books else 0.0, Z["fade"] * E0 if "fade" in books else 0.0, n, LO, t)
    at = int((datetime.strptime(c["worst"]["at"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp() * 1e6 - LO) // MIN_US)
    c["worst"] |= t.legs(at)
    peak = np.maximum.accumulate(c["_wealth"])[CRASH:CRASH + 24] - c["_floor"][CRASH:CRASH + 24]
    h = int(peak.argmax())
    c["crash"] = {"drop": float(peak[h] / E0), "at": k.stamp(LO + int(c["_floor_at"][CRASH + h]) * MIN_US)}
    c["net"] = t.summary()
    if c["earned"] is not None:
        c["earned"] = {b: v for b, v in c["earned"].items() if b in books}
        if m4:
            c["earned"]["m4"] = float((t.day - t.cost).sum()) / E0 / (n / DAY / 365.25)
        if not abs(sum(c["earned"].values()) - c["net_year"]) <= SAME:
            raise SystemExit(f"{NAME}: {books} at {lev}x earn {c['net_year']}, their parts {c['earned']}")
    share = {"bids": Z["bids"], "fade": Z["fade"], "m4": CAP * Z["m4"]}
    c["needs"] = needs(c, {b: share[b] for b in books}, D["limit"], D["fx"])
    return c


def sizes(lev: int, D: dict) -> dict:
    """The registered split: every book's weekly volatility of 2024, alone, equals the stink bids'."""
    q, start = lev / k.SLOTS, 1 / (eb.AT_ONCE * (eb.SHORT_MARGIN + 1 / lev))
    b = eb.account(D["fills"], [], lev, q * E0, 0.0, D["n"])
    f = eb.account([], D["events"], lev, 0.0, start * E0, D["n"])
    if f["fade"]["smaller"] or b["liquidations"] or f["liquidations"]:
        raise SystemExit(f"{NAME}: a book alone at {lev}x was cut or liquidated, its volatility is not its own")
    ideal = path(D["T"], 1.0, lambda u: rate(0.0), least=0.0)["net"]
    days = np.zeros(D["n"] // DAY)
    at = int((D["T"]["fill_us"][0] - LO) // DAY_US)
    days[at:at + len(ideal)] = ideal
    v = {"bids": vol(b["weeks"]), "fade": vol(f["weeks"]) / start, "m4": vol([[7, float(days[i:i + 7].sum())] for i in range(0, 7 * VOL_WEEKS, 7)])}
    c = v["bids"] / v["m4"]
    P = path(D["T"], c * AT_EUR * D["fx"])
    return {"bids": q, "fade": v["bids"] / v["fade"], "m4": c, "vol": v, "path": P, "drag": float(P["net"].mean()) / 2}


def weekly(cells: dict[str, dict]) -> dict:
    """The books' weekly results against each other, each alone, over the whole weeks."""
    x = {b: np.array([w[1] for w in cells[b]["weeks"] if w[0] == 7]) for b in BOOKS}
    pairs = [s for s in SETS if len(s) == 2]
    return {"weeks": len(x["bids"]), "lost": {b: int((v < 0).sum()) for b, v in x.items()}, "all_lost": int(np.logical_and.reduce([v < 0 for v in x.values()]).sum()),
            "corr": {"+".join(p): float(np.corrcoef(x[p[0]], x[p[1]])[0, 1]) for p in pairs}}


def handover(D: dict, Z: dict) -> None:
    """What the second program takes over besides the targets: the paths of the fills and the events."""
    cat = lambda rows, x: np.concatenate([r[x] for r in rows])                                                    # noqa: E731
    F, E = D["fills"], D["events"]
    fund = [(i, m, v) for i, e in enumerate(E) for m, v in e["fund"]]
    np.savez(rep_dir() / "legs.npz", **{f"f_{x}": np.array([f[x] for f in F]) for x in ("coin", "a", "b", "gross")},
             f_lows=cat(F, "lows"), f_closes=cat(F, "closes"), **{f"e_{x}": np.array([e[x] for e in E]) for x in ("coin", "a", "b", "px")},
             **{f"e_{x}": cat(E, x) for x in ("hi", "short", "blo", "btc", "held")}, e_fund=np.array(fund, dtype=float))


def run(root: Path, hist: Path, log=print) -> dict:
    from .. import metrics
    read = lambda x: json.loads((RESULTS / f"{x}.json").read_text(encoding="utf-8"))                              # noqa: E731
    stored = read(eb.NAME)
    events, fade_check = eb.fades_of(root, read(eb.U.NAME)["events"])
    every = eb.rebuilt(hist)
    check = {s: eb.same_fills(every, RESULTS / f"{s}.json", cs) for s, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", eb.x17.COINS))}
    if not all(v["equal"] for v in check.values()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    same = stored_again(eb.window(every), events, stored)
    log(f"{eb.NAME}'s cells come back (largest relative difference {same:.2g})")
    fills, lows = reached(every, root, hist)
    del every
    T = load_targets()
    apart = again(T)
    bars = venue_bars(root)
    M = marks(T, lambda s: spot_bars(root, s), bars)
    log(f"m4_hl_small's series H comes back within {apart:.2g} a day, {len(M['daily'])} coin days marked at daily candles")
    metrics.register(TRIALS)                                     # before any number
    D = {"n": (CUT - LO) // MIN_US, "fills": eb.window(fills), "events": events, "T": T, "M": M, "fx": stored["eurusd"],
         "limit": {"bids": read(xd.NAME)["limits"]["new"], "fade": stored["limit"]["fade"], "m4": M4_LIMIT}}
    out, more, split = [], [], []
    with mock.patch.dict(eb.COST, bids=k.COSTS[BID_COST]):
        for lev in LEVERAGE:
            Z = sizes(lev, D)
            if lev == JUDGED[1]:
                handover(D, Z)
            P = Z["path"]
            split.append({"leverage": lev, **{x: Z[x] for x in ("bids", "fade", "m4", "vol", "drag")}, "gross": float(np.abs(P["W"]).sum(1).mean()),
                          "gross_most": float(np.abs(P["W"]).sum(1).max()), "sent": P["sent"], "small": P["small"], "capital_usd": Z["m4"] * AT_EUR * D["fx"],
                          "cost_year": float(P["cost"].mean() * 365), "net_year": float(P["net"].mean() * 365),
                          "sharpe": float(P["net"].mean() / P["net"].std() * math.sqrt(365)),
                          "entry_from_eur": m4h.MIN_ORDER / (SHARE * Z["m4"] * D["fx"])})
            for case in CASES:
                cells = {"+".join(s): cell(s, lev, D, Z, case) for s in SETS if case == "stored" or "m4" in s}
                cells |= {x: c["cells"][x] for c in out if c["leverage"] == lev for x in c["cells"] if x not in cells}
                out.append({"leverage": lev, "case": case, "cells": cells, "weekly": weekly(cells)})
                for what, x in (("gross", {"net": False}), ("closes", {"closes": True})):
                    more.append({"leverage": lev, "case": case, "what": what, **cell(BOOKS, lev, D, Z, case, **x)})
            log(f"{lev}x done")
    judged = next(c for c in out if (c["case"], c["leverage"]) == JUDGED)
    trim = lambda c: {x: v for x, v in c.items() if x[:1] != "_"}                                                 # noqa: E731
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": [t["id"] for t in TRIALS],
            "pool": metrics.trial_pool()["n_trials"], "stored_apart": same, "check": check, "fade_check": fade_check, "bids": lows,
            "fills": len(D["fills"]), "m4_apart": apart, "m4_daily": M["daily"], "limit": D["limit"], "eurusd": D["fx"], "split": split,
            "reading": reading(judged["cells"]), "cells": [{**c, "cells": {x: trim(v) for x, v in c["cells"].items()}} for c in out],
            "beside": [trim(c) for c in more]}


# ---------------------------------------------------------------- the results file

HEAD = f"""# Stink bids, Upbit fade and m4_hl_small on one Hyperliquid account, before tax

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, a second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""
LABEL = {"bids": "stink bids", "fade": "fade", "m4": "M4"}


def write(o: dict) -> None:
    from . import director_common as dc
    dc.write_results(NAME, markdown(o), HEAD)


def _name(s: str) -> str:
    b = s.split("+")
    return "all three" if len(b) == 3 else " and ".join(LABEL[x] for x in b) + (" alone" if len(b) == 1 else "")


def _eur(x) -> str:
    return "none is enough" if x is None else f"{x:,.0f}"


def markdown(o: dict) -> str:
    rd, sp, b, lim = o["reading"], o["split"], o["bids"], o["limit"]
    yes = lambda v: "yes" if v else "no"                                                                          # noqa: E731
    every = "+".join(BOOKS)
    out = [f"Generated {o['generated']}. **All figures before tax.** Window 2024-01-01 to 2026-06-30, no later price read. Trials: "
           f"{len(o['trials'])}, `hand:{NAME}:L<leverage>`, counted only; R5's pool {o['pool']:,}. All three series were known: arithmetic, no new "
           "evidence.", "", f"## Reading: {rd['text']}", "",
           f"All three at {JUDGED[1]}x, M4's mean halved: **{_eur(rd['equity_eur'])} EUR** at the lower end for 180 EUR net a month"
           + (f"; at that equity the size limit of {' and '.join(LABEL[x] for x in rd['binds'])} binds" if rd["binds"] else "") + ".", ""]
    out += k._tab(["condition", "holds"], [[x, yes(v)] for x, v in rd["conditions"].items()])
    out += ["", f"Best pair: {_name(rd['best_pair'])}, {_eur(rd['best_pair_eur'])} EUR.", "", "## Equity for 180 EUR net a month, EUR, before tax", "",
            "Lower end: 2.5th percentile of 10,000 draws of whole weeks. Orders: the largest a book sends at the lower end's equity, USD (bid / "
            "fade's leg / M4). Binds from: the equity from which the first size limit is reached.", ""]
    rows, acct = [], []
    for c in o["cells"]:
        for s, x in c["cells"].items():
            if c["case"] == "halved" and "m4" not in s:
                continue
            case, m = (c["case"] if "m4" in s else "-"), x["needs"]
            od = m["lower"]["orders"]
            rows.append([f"{c['leverage']}x", _name(s), case, f"{x['net_year'] * 100:.1f}", _eur(m["mean"]["equity_eur"]), _eur(m["lower"]["equity_eur"]),
                         " / ".join(f"{od[y]:,.0f}" if y in od else "-" for y in BOOKS) if od else "n/a",
                         ", ".join(LABEL[y] for y in m["lower"]["binds"]) or "none", f"{LABEL[m['first']]}, {m['room_eur'][m['first']]:,.0f}"])
            w = x["worst"]
            acct.append([f"{c['leverage']}x", _name(s), case, x["liquidations"], f"{x['lowest_ratio']:.1%}", x["lowest_at"], f"{w['drop']:.1%}", w["at"],
                         f"{x['crash']['drop']:.1%}", f"{x['dd_close']:.1%}",
                         *(f"{x[y]['smaller']:.0%} ({x[y]['mean']:.2f})" if x[y]["n"] else "-" for y in ("bids", "fade"))])
    out += k._tab(["leverage", "books", "M4", "net a year per 100", "mean", "lower end", "orders", "limit binds", "binds first from"], rows)
    out += ["", "## The account", "", "Drop: the deepest fall of wealth from its peak at the marks, in % of the starting equity. Smaller orders: share "
            "shrunk by the free margin (mean factor). Margin ratio: under 5 % is a liquidation.", ""]
    out += k._tab(["leverage", "books", "M4", "liquidations", "lowest margin ratio", "at", "worst drop", "at", "drop on 2025-10-10",
                   "at hourly closes", "smaller bids", "smaller events"], acct)
    out += ["", "The worst minute of all three, open P&L in % of the starting equity:", ""]
    out += k._tab(["leverage", "M4", "minute (UTC)", "drop", "bids open", "bids", "events", "their shorts", "BTC's longs", "M4's longs", "M4's shorts"],
                  [[f"{c['leverage']}x", c["case"], w["at"], f"{w['drop']:.1%}", w["positions"], f"{w['bids_pnl']:+.1%}", ", ".join(w["fades"]) or "none",
                    *(f"{w[y]:+.1%}" for y in ("short_pnl", "btc_pnl", "m4_long", "m4_short"))] for c in o["cells"] for w in [c["cells"][every]["worst"]]])
    ev = [[f"{c['leverage']}x", _name(s), c["case"], e["at"], f"{e['ratio']:.1%}", e["positions"], ", ".join(e["fades"]) or "none"]
          for c in o["cells"] for s, x in c["cells"].items() if c["case"] == "stored" or "m4" in s for e in x["events"]]
    out += ["", "Liquidations: " + ("none in any cell." if not ev else ""), ""]
    out += (k._tab(["leverage", "books", "M4", "minute", "margin ratio", "bids open", "events open"], ev) + [""]) if ev else []
    out += ["## The split: equal weekly volatility on 2024", "", "A bid is L / 60 of the equity, the anchor. M4's capital and the fade's N follow.", ""]
    out += k._tab(["leverage", "weekly volatility each", "a bid", "fade's N", "M4's capital", "its gross, mean / most", "its USD at 10,000 EUR",
                   "M4 a year on its capital", "Sharpe", "costs a year", "orders sent / under 10 USD", "a new position is 10 USD from"],
                  [[f"{x['leverage']}x", f"{x['vol']['bids']:.2%}", f"{x['bids']:.1%}", f"{x['fade']:.1%}", f"{x['m4']:.1%}",
                    f"{x['gross']:.2f} / {x['gross_most']:.2f}", f"{x['capital_usd']:,.0f}", f"{x['net_year']:.1%}", f"{x['sharpe']:.2f}",
                    f"{x['cost_year']:.1%}", f"{x['sent']:,} / {x['small']:.0f}", f"{x['entry_from_eur']:,.0f} EUR"] for x in sp])
    out += ["", "Earned a year per 100 of equity by book, all three: " + "; ".join(
        f"{c['leverage']}x {c['case']} " + ("n/a after a liquidation" if not c["cells"][every]["earned"] else
                                          ", ".join(f"{LABEL[y]} {v * 100:.1f}" for y, v in c["cells"][every]["earned"].items())) for c in o["cells"]) + ".", "",
            "## The books against each other", "", "Weekly results, each book alone, M4 as stored:", ""]
    first = [c for c in o["cells"] if c["case"] == "stored"]
    out += k._tab(["leverage", "weeks", *(_name(p).replace(" and ", " / ") for p in first[0]["weekly"]["corr"]), "weeks lost: bids / fade / M4", "all three lost"],
                  [[f"{c['leverage']}x", c["weekly"]["weeks"], *(f"{v:+.2f}" for v in c["weekly"]["corr"].values()),
                    " / ".join(str(c["weekly"]["lost"][y]) for y in BOOKS), c["weekly"]["all_lost"]] for c in first])
    out += ["", "## Coins held by two books at once", "", f"Of {o['fills']:,} fills and {o['fade_check']['window']} events. Freed: initial margin in % of the "
            "starting equity, while there is any. In brackets the same account without netting.", ""]
    beside = {(c["leverage"], c["case"], c["what"]): c for c in o["beside"]}
    rows = []
    for c in o["cells"]:
        x, g = c["cells"][every], beside[c["leverage"], c["case"], "gross"]
        z = x["net"]
        rows.append([f"{c['leverage']}x", c["case"], z["bids"], z["bids_fade"], z["fade"], z["fade_btc"], z["bids_long"], f"{z['hours']:.1%}",
                     f"{z['freed_mean']:.2%} / {z['freed_most']:.2%}", f"{x['lowest_ratio']:.1%} ({g['lowest_ratio']:.1%})",
                     f"{x['bids']['mean']:.3f} ({g['bids']['mean']:.3f})", f"{_eur(lower_eur(x))} ({_eur(lower_eur(g))})", z["uncovered_days"]])
    out += k._tab(["leverage", "M4", "bids against M4's short", "bids against the fade's short", "events against an M4 long or a bid", "BTC's long against M4's short",
                   "bids on top of an M4 long", "hours with one", "freed, mean / most", "lowest margin ratio", "mean factor of a bid", "EUR, lower end",
                   "days M4's margin is not covered"], rows)
    out += ["", "Beside, deciding nothing: with M4 marked at the bars' closes instead of its longs' lows and shorts' highs the worst drop of all three is "
            + ", ".join(f"{c['worst']['drop']:.1%} ({c['leverage']}x {c['case']}, {c['worst']['at']})" for c in o["beside"] if c["what"] == "closes") + ".", "",
            "## Checks", "",
            f"- `event_books_capital`'s stored cells at 1x and 2x came back first (largest relative difference {o['stored_apart']:.2g}), its {sum(v['fills'] for v in o['check'].values()):,} "
            "fills equal in every field.",
            f"- `stinkbid_hl_lows`' {b['missed']} missed fills and {b['funding_bps']:.2f} bps of funding a hold came back; {b['window_missed']} of the window's {b['window']:,} "
            f"fills are dropped, {b['window_uncovered']} have no Hyperliquid candle and stay as on spot.",
            f"- m4_hl_small's series at Hyperliquid's closes came back within {o['m4_apart']:.2g} a day. {len(o['m4_daily'])} of its coin days have too few spot bars "
            "and are marked at Hyperliquid's daily low or high" + (": " + ", ".join(f"{s.removesuffix('USDT')} {d}" for s, d in o["m4_daily"][:12]) if o["m4_daily"] else "") + ".",
            "- In every cell without a liquidation the books' own results add up to the account's.", "",
            f"Size limits, USD an order: bids {lim['bids']:,.0f}, fade {lim['fade']:,.0f} (a stand-in), M4 {lim['m4']:,.0f} (the largest measured, a lower bound). EUR/USD "
            f"{o['eurusd']:.4f}, as in `event_books_capital`. Not in these numbers: tax, outages, thinner books in a crash, the venue's own margin table, and whether any of "
            "the three edges is real."]
    return "\n".join(out)


def lower_eur(c: dict) -> float | None:
    return c["needs"]["lower"]["equity_eur"]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        stage = argv[argv.index("--stage") + 1]
        if stage == "targets":
            return targets()
        if stage != "run":
            raise SystemExit("--stage targets|run")
        o = run(data.ROOT, data.ROOT / "hist" / "binance_spot" / "klines_1m")
        out.write_text(json.dumps(o, indent=1, default=float) + "\n", encoding="utf-8")
    write(json.loads(out.read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
