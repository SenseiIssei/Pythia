"""Gate 7 gap (results/gate7_gap_prereg.md): why m4_perps, funding_carry and perps_neutral move apart from their
replay, row by row.

Each journal row's paper minus replay is split by swapping one input of the replay for the paper book's own, one
after another, so the parts add up to the difference: (a) fill time (the replay's weights held from the paper run's
time instead of the fill hour, both on the stored Binance bars), (b) target weights (the paper's own, split into
(b1) rows that touch a panel hole and (b2) the rest), (c) marks source (the paper's gross against its weights on the
bars, the replay's gross against its weights on the bars at the fill hour), (d) funding, (e) costs (booked; C2's
recorded books beside), and what is left, unexplained (the journal's own arithmetic).

  flock <heavy lock> python -m lab.paper.gate7_gap
      lab.paper.review_perps' replay on today's panel (its frozen check first) with the weights of every fill kept,
      the decomposition over every paper row it covers; writes results/gate7_gap.json and the generated part of
      results/gate7_gap.md

  flock <heavy lock> python -m lab.paper.gate7_gap --hl
      the same for m4_hl_small alone (results/gate7_gap_hl_prereg.md), over all rows and over the rows from HL_SINCE:
      its positions rebuilt from its orders files, the target weights split into the time after a hole (b2h), the
      signal's age (b2a), the stored fits (b2m) and the rest (b2r), and one more part, (s), for the orders that were
      not sent; writes results/gate7_gap_hl.json and the generated part of results/gate7_gap_hl.md

Reads only (<data> is never written; the replay's scores are cached under <reports>/paper_review as review_perps
does). Nothing a live bot, a wallet or the engine reads changes. Measurement, no trial.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..data import ROOT
from . import review_perps as rp

NAME = "gate7_gap"
PREREG = "results/gate7_gap_prereg.md"
RESULTS = rp.RESULTS
BOOKS = ("m4_perps", "funding_carry", "perps_neutral")
HL = "m4_hl_small"                      # its own run (--hl) and write-up
HL_NAME, HL_PREREG = "gate7_gap_hl", "results/gate7_gap_hl_prereg.md"
HL_SINCE = "2026-12-06"                 # the second reading: the rows whose return days begin here or later
HL_DAYS = ("2026-12-07", "2026-12-18", "2026-12-21")    # the rows the question names
HL_FIT = "m4_hl_small_reg7n"
LABEL_LAG = 8                           # days from the last label a fit knows to its decision day (last_label_day)
JOBS = {"m4_perps": "paper-m4-perps", "funding_carry": "paper-funding-carry", "perps_neutral": "paper-perps-neutral",
        HL: "paper-m4-hl-small", "picks_ls_v2": "paper-ls-v2"}
RUN_HOUR = {HL: 6}                      # the run time without a signal and without a run log, UTC; else 01:00
PARTS = ("a", "b1", "b2", "c", "d", "e", "u")
SPLIT = ("b2h", "b2a", "b2m", "b2r")    # (b2) of m4_hl_small
HL_PARTS = ("a", "b1", *SPLIT, "s", "c", "d", "e", "u")
LABEL = {"a": "fill time", "b1": "panel hole", "b2": "targets", "c": "marks", "d": "funding", "e": "costs",
         "u": "unexplained", "b2h": "after a hole", "b2a": "signal age", "b2m": "model", "b2r": "rest of the targets",
         "s": "orders not sent"}
CAUSE = {"a": "timing", "b1": "a data hole", "b2": "targets", "c": "marks", "d": "funding", "e": "costs",
         "b2h": "the replay's new book after a data hole", "b2a": "the signal's age", "b2m": "the model",
         "b2r": "targets", "s": "orders that were not sent"}
EXPLAIN_CORR, EXPLAIN_SHARE = 0.8, 0.5
LARGEST = 10
DAY_US, HOUR_US, MIN_US = rp.DAY_US, 3_600_000_000, 60_000_000
FILL_H = {"M4": 1, "Carry": 1, "LowVol": 0}     # the replay's fill hour per leg (the sweep panel's close for LowVol)
EPS = 1e-12


def coin_of(sym: str) -> str:
    from .m4_perps import coin_of as c
    return c(sym.split("~")[0])


def parts_of(book: str) -> tuple[str, ...]:
    return HL_PARTS if book == HL else PARTS


def default_hour(book: str) -> str:
    return f"{RUN_HOUR.get(book, 1):02d}:00"


# ---------------------------------------------------------------- the stored bars and funding rows

class Bars:
    """Binance spot closes of a coin at a time: the 1-minute close of the minute holding it where klines_1m has the
    coin, else the 1-hour close nearest it; None without a bar. Funding rows of the coin's USD-M perp."""

    def __init__(self, root: Path | None = None, since: str = "2026-10"):
        self.root = (root or ROOT) / "hist"
        self.since = since
        self._h: dict[str, dict] = {}
        self._m: dict[str, dict] = {}
        self._f: dict[str, tuple] = {}

    def _symbols(self, coin: str) -> list[str]:
        from .m4_perps import ALIASES, MULTIPLIERS
        back = [k for k, v in ALIASES.items() if v == coin]
        return [f"{p}{c}USDT" for c in [coin, *back] for p in ("", *MULTIPLIERS)]

    def _read(self, kind: str, coin: str, cols: list[str]):
        for s in self._symbols(coin):
            d = self.root / kind / f"symbol={s}"
            files = [f for f in sorted(d.glob("*.parquet")) if f.stem >= self.since] if d.exists() else []
            if files:
                import polars as pl
                return pl.concat([pl.read_parquet(f, columns=cols) for f in files], how="vertical_relaxed")
        return None

    def _closes(self, cache: dict, kind: str, coin: str) -> dict:
        if coin not in cache:
            f = self._read(f"binance_spot/{kind}", coin, ["open_time_us", "close"])
            cache[coin] = {} if f is None else dict(zip(f["open_time_us"].to_list(), f["close"].to_list()))
        return cache[coin]

    def price(self, coin: str, t_us: int) -> float | None:
        m = self._closes(self._m, "klines_1m", coin)
        if m:
            p = m.get(int(t_us) // MIN_US * MIN_US)
            if p:
                return float(p)
        h = self._closes(self._h, "klines_1h", coin)
        p = h.get((int(t_us) + HOUR_US // 2) // HOUR_US * HOUR_US - HOUR_US)
        return float(p) if p else None

    def ret(self, coin: str, t0: int, t1: int) -> float | None:
        a, b = self.price(coin, t0), self.price(coin, t1)
        return b / a - 1 if a and b else None

    def funding(self, coin: str, t0: int, t1: int) -> float:
        """The coin's settled funding rates in (t0, t1], summed (0 without rows)."""
        if coin not in self._f:
            f = self._read("binance_um/funding", coin, ["funding_time_us", "funding_rate"])
            self._f[coin] = (np.array([]), np.array([])) if f is None else \
                (f["funding_time_us"].to_numpy(), f["funding_rate"].to_numpy())
        t, r = self._f[coin]
        return float(r[(t > t0) & (t <= t1)].sum()) if len(t) else 0.0


# ---------------------------------------------------------------- the paper side

def signal_of(book: str, date: str, root: Path | None = None) -> dict | None:
    try:
        return json.loads(((root or ROOT) / "signals" / book / f"{date}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_times(book: str, dates: list[str], root: Path | None = None) -> dict[str, tuple[int, str]]:
    """{date: (the run's time in us, where it came from)}: the dated signal's generated_ms, else the job's last ok run
    of that date in <data>/_ops/runs, else 01:00 (m4_hl_small: 06:00)."""
    ops: dict[str, int] = {}
    for m in sorted({d[:7] for d in dates}):
        p = (root or ROOT) / "_ops" / "runs" / f"{m}.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("job") == JOBS.get(book) and r.get("status") == "ok" and r.get("end"):
                    t = int(datetime.fromisoformat(r["end"].replace("Z", "+00:00")).timestamp() * 1e6)
                    ops[r["end"][:10]] = max(ops.get(r["end"][:10], 0), t)
    out = {}
    for d in dates:
        s = signal_of(book, d, root)
        if s and s.get("generated_ms") and datetime.fromtimestamp(s["generated_ms"] / 1000, timezone.utc).strftime(
                "%Y-%m-%d") == d:
            out[d] = (int(s["generated_ms"]) * 1000, "signal")
        elif d in ops:
            out[d] = (ops[d], "run log")
        else:
            out[d] = (rp.dnum(d) * DAY_US + RUN_HOUR.get(book, 1) * HOUR_US, default_hour(book))
    return out


def paper_weights(book: str, r: dict, root: Path | None = None) -> dict[str, float] | None:
    """The targets the run of row r left: its dated signal's weights, else the journal's weights column (by coin)."""
    s = signal_of(book, r["date"], root)
    if s and isinstance(s.get("weights"), dict):
        return {coin_of(c): float(x) for c, x in s["weights"].items()}
    try:
        w = json.loads(r.get("weights") or "")
    except ValueError:
        return None
    out: dict[str, float] = {}
    for c, x in (w or {}).items():
        out[coin_of(c)] = out.get(coin_of(c), 0.0) + float(x)
    return out


# ---------------------------------------------------------------- m4_hl_small's own files

def hl_key(coin: str) -> tuple[str, float]:
    """(the spot coin, spot coins in one unit) of a Hyperliquid coin: kPEPE is 1,000 PEPE."""
    from ..experiments.m4h import unit_mult
    m = unit_mult(coin)
    return coin_of(coin[1:] if m != 1.0 else coin), m


def hl_orders(date: str, root: Path | None = None) -> dict | None:
    try:
        return json.loads(((root or ROOT) / "paper" / HL / "orders" / f"{date}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def hl_units(rows: list[dict], root: Path | None = None) -> tuple[dict, dict]:
    """({date: {"before", "held", "target": units by coin, "px": each coin's last own order price}}, the checks). The
    journal holds no weights: the units are the sum of the orders files, a coin in `gone` dropped; the target is what
    the run's skipped orders would have added. A row whose number of coins is not the journal's `held`, and every row
    after a missing file, is named and left out."""
    units: dict[str, float] = {}
    px: dict[str, float] = {}
    out, bad = {}, []
    for i, r in enumerate(rows):
        o = hl_orders(r["date"], root)
        if o is None:                                       # the sum is broken from here on
            bad += [x["date"] for x in rows[i:]]
            break
        for c in (r.get("gone") or "").split():
            units.pop(c, None)
        before = dict(units)
        for x in o.get("orders", []):
            q = float(x["size"]) * (1 if x["side"] == "buy" else -1)
            u = units.get(x["coin"], 0.0) + q
            units[x["coin"]] = u
            if abs(u) <= 1e-9 * abs(q):
                units.pop(x["coin"])
            if q:
                px[x["coin"]] = float(x["notional_usd"]) / abs(q)
        target = dict(units)
        for x in o.get("skipped", []):
            if x.get("units"):
                target[x["coin"]] = target.get(x["coin"], 0.0) + float(x["units"])
        if len(units) != int(rp._f(r, "held")):
            bad.append(r["date"])
            continue
        out[r["date"]] = {"before": before, "held": dict(units), "target": target, "px": dict(px)}
    checks = {"rows": len(rows), "without_units": bad, "state": None}
    try:
        st = json.loads(((root or ROOT) / "paper" / HL / "state.json").read_text(encoding="utf-8"))["units"]
        checks["state"] = set(st) == set(units) and all(abs(units[c] - float(u)) <= 1e-9 * abs(float(u))
                                                        for c, u in st.items())
    except (OSError, ValueError, KeyError):
        pass
    return out, checks


def hl_weights(units: dict[str, float], px: dict[str, float], equity: float, bars, t: int) -> dict[str, float]:
    """Units as weights of the equity at the bars' price at t (a coin without a bar: its last own order's price)."""
    out: dict[str, float] = {}
    for c, u in units.items():
        k, m = hl_key(c)
        p = bars.price(k, t)
        out[k] = out.get(k, 0.0) + u * (p * m if p else px.get(c, 0.0)) / equity
    return out


def hl_plan(rows: list[dict], root: Path | None = None) -> dict[int, tuple[int, str]]:
    """{run day: (the day it decided on, its fit's decision day)}, day numbers, from the orders files and the
    journal."""
    out = {}
    for r in rows:
        o = hl_orders(r["date"], root)
        if o and o.get("decision_day"):
            out[rp.dnum(r["date"])] = (rp.dnum(o["decision_day"]), r.get("model_trained") or "")
    return out


def stored_fits(root: Path | None = None) -> dict[str, tuple[Path, Path | None]]:
    """{decision day: (the model's file, its metadata's when apart)}: the archive, then the current one."""
    base = root or ROOT
    out = {f.name[len(HL_FIT) + 1:-len(".json.gz")]: (f, None)
           for f in sorted((base / "models" / "m4").glob(f"{HL_FIT}_*.json.gz"))}
    txt, meta = base / "lab-cache" / f"{HL_FIT}.txt", base / "lab-cache" / f"{HL_FIT}.json"
    try:
        out.setdefault(rp.dstr(json.loads(meta.read_text(encoding="utf-8"))["decision_day"] // DAY_US), (txt, meta))
    except (OSError, ValueError, KeyError):
        pass
    return out


# ---------------------------------------------------------------- the decomposition (pure)

def boundaries(span: list[int], t_start: int, t_end: int) -> list[int]:
    """The paper's clock over a row: its run's time, the inner days at the same time of day, the next run's time."""
    tod = t_start - span[0] * DAY_US
    return [t_start] + [(span[0] + k) * DAY_US + tod for k in range(1, len(span))] + [t_end]


def leg_ret(w: dict[str, float], fallback: dict[str, float], bars, a0: int, a1: int, b0: int, b1: int,
            seen: dict) -> tuple[float, float]:
    """(weights over [a0, a1], over [b0, b1]) on the bars; a coin without a bar at any of the four times keeps the
    panel's day return in both (no timing part). seen counts the gross weight priced and not."""
    x = y = 0.0
    for c, v in w.items():
        ra, rb = bars.ret(c, a0, a1), bars.ret(c, b0, b1)
        if ra is None or rb is None:
            f = fallback.get(c)
            ra = rb = f if f is not None and np.isfinite(f) else 0.0
            seen["unpriced"] += abs(v)
        else:
            seen["priced"] += abs(v)
        x += v * ra
        y += v * rb
    return x, y


def fill_shift(span: list[int], b: list[int], legs: list[dict], bars, seen: dict) -> tuple[float, float]:
    """(a)'s two sides over a row: the replay's weights over the paper's clock b (boundaries), and from fill hour to
    fill hour, both on the bars."""
    timed = base = 0.0
    for k, d in enumerate(span):
        for leg in legs:
            h = leg["fill_h"] * HOUR_US
            x, y = leg_ret(leg["W"].get(d, {}), leg["R"].get(d, {}), bars, b[k], b[k + 1],
                           d * DAY_US + h, (d + 1) * DAY_US + h, seen)
            timed, base = timed + x, base + y
    return timed, base


def row_parts(span: list[int], t0: int, t1: int, rb: dict, paper: dict, bars, holes: set[int], seen: dict) -> dict:
    """One row's parts. rb: the replay per return day (ret, fund, cost; legs with their fill hour, weights and the
    panel's returns; the panel's coins). paper: gross, fund, cost, step, weights (or None) of the row."""
    R0 = rp.over(rb["ret"], span)
    fund = sum(rb["fund"][d] for d in span)
    cost = sum(rb["cost"][d] for d in span)
    b = boundaries(span, t0, t1)
    timed, base = fill_shift(span, b, rb["legs"], bars, seen["replay"])
    pw = paper["weights"]

    def held(w: dict[str, float]) -> float:             # the paper's weights over the row on the bars
        fb = {c: float(np.prod([1 + rb["fallback"].get(d, {}).get(c, np.nan) for d in span]) - 1) for c in w}
        return leg_ret(w, fb, bars, t0, t1, t0, t1, seen["paper"])[0]
    pbars = timed if pw is None else held(pw)           # no targets of the paper: (b) cannot be measured, 0
    hole = any(d - 1 in holes for d in span)
    out = {"a": timed - base, "b1": (pbars - timed) if hole else 0.0, "b2": 0.0 if hole else (pbars - timed),
           "c": (paper["gross"] - pbars) + (base - (R0 - fund + cost)), "d": paper["fund"] - fund,
           "e": -(paper["cost"] - cost), "u": paper["step"] - (paper["gross"] + paper["fund"] - paper["cost"])}
    if "variants" in rb:
        out.update(split_targets(span, b, rb, None if pw is None else held(paper["target"]), pbars, timed, hole, bars))
    out["e_c2"] = -(paper["cost_c2"] - cost)
    out.update(replay=R0, paper=paper["step"], diff=paper["step"] - R0, hole=hole,
               missing={c: v for c, v in (pw or {}).items()
                        if any(c not in rb["panel"].get(d, set()) for d in span) and abs(v) > EPS})
    return out


def split_targets(span: list[int], b: list[int], rb: dict, target: float | None, held: float, timed: float,
                  hole: bool, bars) -> dict:
    """(b) and (s) of m4_hl_small: the row at the paper's times under the replay's weights (timed), under each variant
    of the replay (rb["variants"], each with one more input of the paper's), under the paper's target and under what
    it held. A row at a hole keeps the whole step to the target in (b1). `rebuilt` is the model part again with the
    fits built anew, beside the sum."""
    if target is None:
        return {"b1": 0.0, **dict.fromkeys(SPLIT, 0.0), "s": 0.0, "rebuilt": {"b2m": 0.0, "b2r": 0.0}}
    none = {"priced": 0.0, "unpriced": 0.0}
    at = {}
    for name, W in rb["variants"].items():
        at[name] = sum(leg_ret(W.get(d, {}), rb["fallback"].get(d, {}), bars, b[k], b[k + 1], b[k], b[k + 1], none)[0]
                       for k, d in enumerate(span))
    if hole:
        return {"b1": target - timed, **dict.fromkeys(SPLIT, 0.0), "s": held - target,
                "rebuilt": {"b2m": 0.0, "b2r": 0.0}}
    return {"b2": target - timed, "b2h": at["hole"] - timed, "b2a": at["age"] - at["hole"],
            "b2m": at["model"] - at["age"], "b2r": target - at["model"], "s": held - target,
            "rebuilt": {"b2m": at["rebuilt"] - at["age"], "b2r": target - at["rebuilt"]}}


def by_coin(span: list[int], b: list[int], rb: dict, held: dict[str, float], bars, n: int = 6) -> list[dict]:
    """A row's coins that move paper and replay apart the most: the paper's weight and its return over the row at the
    paper's times, the replay's weight of the row's first day and its return from fill to fill."""
    leg, out = rb["legs"][0], []
    h = leg["fill_h"] * HOUR_US
    for c in set(held) | {c for d in span for c in leg["W"].get(d, {})}:
        p = held.get(c, 0.0) * (bars.ret(c, b[0], b[-1]) or 0.0)
        q = sum(leg["W"].get(d, {}).get(c, 0.0) * (bars.ret(c, d * DAY_US + h, (d + 1) * DAY_US + h) or 0.0)
                for d in span)
        out.append({"coin": c, "paper_w": held.get(c, 0.0), "replay_w": leg["W"].get(span[0], {}).get(c, 0.0),
                    "paper": p, "replay": q})
    return sorted(out, key=lambda x: (-abs(x["paper"] - x["replay"]), x["coin"]))[:n]


def shared(a: dict[str, float], b: dict[str, float]) -> int:
    """The coins both hold on the same side."""
    return sum(1 for c, x in a.items() if x * b.get(c, 0.0) > 0)


def paper_rows(book: str, rows: list[dict], times: dict, bars, root: Path | None = None,
               units: dict | None = None) -> list[dict]:
    """Each row after the first: the paper's step, gross, funding and cost as booked and at C2, and the weights it
    held over the row (the targets the run before it left). perps_neutral books price and funding in one ret_pct:
    its funding is the held weights' Binance funding rows over the row, the gross the rest. m4_hl_small's
    weights are its rebuilt units (hl_units) at the bars' price of its run, `target` with the skipped orders in."""
    out = []
    for p, r in zip(rows, rows[1:]):
        step = rp._f(r, "equity") / rp._f(p, "equity") - 1
        tgt = None
        if book == HL:
            u = (units or {}).get(p["date"])
            w, tgt = (None, None) if u is None else (hl_weights(
                u[k], u["px"], rp._f(p, "equity_usd"), bars, times[p["date"]][0]) for k in ("held", "target"))
        else:
            w = paper_weights(book, p, root)
        if "gross_ret_pct" in r:
            g, f = rp._f(r, "gross_ret_pct") / 100, rp._f(r, "funding_pct") / 100
        else:
            t0, t1 = times[p["date"]][0], times[r["date"]][0]
            f = -sum(x * bars.funding(c, t0, t1) for c, x in (w or {}).items())
            g = rp._f(r, "ret_pct") / 100 - f
        out.append({"step": step, "gross": g, "fund": f, "cost": rp._f(r, "paper_cost_bps") / 1e4,
                    "cost_c2": rp.c2_bps(book, r) / 1e4, "weights": w, "target": tgt})
    return out


def removes_half(share: float | None) -> bool:
    """The part removes at least half of the cumulative difference: what is left after it, 1 - share of the
    difference, is at most half of it in size (a part that overshoots the difference by more than half removes
    nothing)."""
    return share is not None and abs(1 - share) <= 1 - EXPLAIN_SHARE


def corr(x, y) -> float | None:
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def decompose(book: str, rows: list[dict], rb: dict, bars, times: dict, holes: set[int],
              root: Path | None = None, units: dict | None = None, since: str | None = None) -> dict | None:
    """One book over every row the replay covers (with `since`: whose return days begin there or later): the parts
    per row, their shares of the cumulative difference and of the tracking variance, the correlation after each swap,
    the verdict by the registered rule."""
    seen = {k: {"priced": 0.0, "unpriced": 0.0} for k in ("replay", "paper")}
    prs = paper_rows(book, rows, times, bars, root, units)
    parts = parts_of(book)
    out_rows = []
    for (p, r), s, pr in zip(zip(rows, rows[1:]), rp.spans(rows), prs):
        if not s or rp.over(rb["ret"], s) is None or any(d not in rb["fund"] for d in s):
            continue
        if since and s[0] < rp.dnum(since):
            continue
        x = row_parts(s, times[p["date"]][0], times[r["date"]][0], rb, pr, bars, holes, seen)
        x.update(date=r["date"], days=f"{rp.dstr(s[0])} to {rp.dstr(s[-1])}", t0=times[p["date"]][1],
                 paper_weights=pr["weights"] is not None)
        if book == HL:
            pw, k = pr["weights"] or {}, times[p["date"]][0]
            x.update(skipped=int(rp._f(p, "orders_skipped")), run=p["date"], held=len(pw),
                     shared={n: shared(pw, W.get(s[0], {})) for n, W in [("replay", rb["legs"][0]["W"]),
                                                                         *rb["variants"].items()]},
                     coins=by_coin(s, boundaries(s, k, times[r["date"]][0]), rb, pw, bars))
        out_rows.append(x)
    if not out_rows:
        return None
    D = np.array([x["diff"] for x in out_rows])
    P = {k: np.array([x[k] for x in out_rows]) for k in parts}
    cum = float(D.sum())
    var = float(D.var())
    chain, level = [("replay", corr([x["replay"] for x in out_rows], [x["paper"] for x in out_rows]))], \
        np.array([x["replay"] for x in out_rows])
    for k in parts[:-1]:
        level = level + P[k]
        chain.append((k, corr(level, [x["paper"] for x in out_rows])))
    share = {k: float(P[k].sum() / cum) if cum else None for k in parts}
    vshare = {k: float(np.mean((P[k] - P[k].mean()) * (D - D.mean())) / var) if var > 0 else None for k in parts}
    explains = []
    for i, k in enumerate(parts[:-1]):
        before, after = chain[i][1], chain[i + 1][1]
        lift = after is not None and after >= EXPLAIN_CORR and (before is None or before < EXPLAIN_CORR)
        if lift or removes_half(share[k]):
            explains.append(k)
    paper_c = float(np.prod(1 + np.array([x["paper"] for x in out_rows])) - 1)
    rep_c = float(np.prod(1 + np.array([x["replay"] for x in out_rows])) - 1)
    after_a = float(np.prod(1 + np.array([x["replay"] + x["a"] for x in out_rows])) - 1)
    largest = sorted(out_rows, key=lambda x: -abs(x["diff"]))[:LARGEST]
    for x in largest:
        x["reason"] = LABEL[max(parts, key=lambda k: abs(x[k]))]
    pct = {k: v["unpriced"] / (v["priced"] + v["unpriced"]) if v["priced"] + v["unpriced"] > 0 else None
           for k, v in seen.items()}
    return {"book": book, "rows": len(out_rows), "first": out_rows[0]["date"], "last": out_rows[-1]["date"],
            "paper_pct": paper_c * 100, "replay_pct": rep_c * 100, "after_a_pct": after_a * 100,
            "cum_diff_pts": cum * 100, "parts_pts": {k: float(P[k].sum() * 100) for k in parts},
            "e_c2_pts": float(sum(x["e_c2"] for x in out_rows) * 100), "share": share, "var_share": vshare,
            "corr": dict(chain), "explains": explains, "lead_survives_a": paper_c > after_a,
            "unpriced_share": pct, "holes_touched": [x["date"] for x in out_rows if x["hole"]],
            "no_paper_weights": [x["date"] for x in out_rows if not x["paper_weights"]],
            "run_time_sources": {s: sum(1 for x in out_rows if x["t0"] == s)
                                 for s in ("signal", "run log", default_hour(book))},
            "largest": largest, "by_row": out_rows}


def sentence(r: dict) -> str:
    """The plain sentence of a book: is its lead (or gap) over the replay timing, a data hole or unexplained."""
    lead = "lead" if r["cum_diff_pts"] > 0 else "shortfall"
    head = (f"**{r['book']}**: paper {r['paper_pct']:+.1f} % against the replay's {r['replay_pct']:+.1f} % over "
            f"{r['rows']} rows ({r['first']} to {r['last']}), {r['cum_diff_pts']:+.1f} points summed row by row. ")
    parts = tuple(r["parts_pts"])
    before = dict(zip(parts, ["replay", *parts]))
    exp = [f"{CAUSE[k]} ({LABEL[k]}, {_p(r['share'][k])} of the difference, correlation "
           f"{_p(r['corr'][before[k]])} to {_p(r['corr'][k])})" for k in r["explains"]]
    left = [k for k in parts if k not in r["explains"]]
    rest = sum(r["parts_pts"][k] for k in left)
    big = max(left, key=lambda k: abs(r["parts_pts"][k]))
    body = ("Its " + lead + " is " + " and ".join(exp) + f"; the rest, {rest:+.1f} points ("
            f"{sum(r['share'][k] for k in left):.2f}), no part explains: unexplained (its largest part "
            f"{LABEL[big]}, {r['parts_pts'][big]:+.1f} points)."
            if exp else f"No part explains its {lead}: unexplained, {r['cum_diff_pts']:+.1f} points "
            f"(largest part {LABEL[big]}, {r['parts_pts'][big]:+.1f} points).")
    if r["cum_diff_pts"] > 0:
        surv = (f" With the fill time aligned the replay makes {r['after_a_pct']:+.1f} %: the paper's lead "
                + ("survives (a)." if r["lead_survives_a"] else "does not survive (a)."))
    else:
        surv = (f" With the fill time aligned the replay makes {r['after_a_pct']:+.1f} %: no lead to survive, the "
                "paper stays " + ("above" if r["lead_survives_a"] else "below") + " it.")
    return head + body + surv


# ---------------------------------------------------------------- the replay with its weights kept (heavy)

def book_kept(M: dict, score: np.ndarray, k: int, hold: int, n_liquid: int, C: np.ndarray,
              still: np.ndarray | None = None):
    """xs_daily.book's long/short tranches (no regime, every short allowed) with the held weights of each day:
    (gross, cost, funding, W). still: the rows on which nothing trades and every tranche is kept."""
    R = np.nan_to_num(M["R"])
    T, N = R.shape
    liq = M["perp_adv28"]
    tl_, ts_ = [np.zeros(N) for _ in range(hold)], [np.zeros(N) for _ in range(hold)]
    w = np.zeros(N)
    gross, turn, fund, W = np.zeros(T), np.zeros(T), np.zeros(T), np.zeros((T, N))
    for t in range(T):
        idx = np.flatnonzero(np.isfinite(score[t]) & np.isfinite(liq[t]))
        idx = idx[np.argsort(-liq[t, idx], kind="stable")][:n_liquid]
        tl, ts = np.zeros(N), np.zeros(N)
        if len(idx) >= 2 * k:
            order = idx[np.argsort(-score[t, idx], kind="stable")]
            tl[order[:k]] = 0.5 / k
            ts[order[::-1][:k]] = -0.5 / k
        if still is None or not still[t]:
            tl_[t % hold], ts_[t % hold] = tl, ts
            tgt = (sum(tl_) + sum(ts_)) / hold
        else:
            tgt = w
        turn[t] = float(np.abs(tgt - w) @ np.nan_to_num(C[t]))
        w = tgt
        W[t] = w
        g = float(np.dot(w, R[t]))
        fund[t] = -float(np.dot(w, M["fund"][t]))
        gross[t] = g
        d = 1 + g
        w = w * (1 + R[t]) / d if d > 0 else w
        tl_ = [x * (1 + R[t]) / d if d > 0 else x for x in tl_]
        ts_ = [x * (1 + R[t]) / d if d > 0 else x for x in ts_]
    return gross, turn, fund, W


def t5_kept(P, W: np.ndarray, C: np.ndarray, start: int, still: np.ndarray | None = None):
    """pit_universe_t5.simulate with perp_both and a rebalance every row, the price part, the funding part, the cost
    and the held weights by return row (t + 1). still: the rows on which nothing trades."""
    T, N = W.shape
    w = np.zeros(N)
    price, fund, cost, H = np.zeros(T), np.zeros(T), np.zeros(T), np.zeros((T, N))
    for t in range(start, T - 1):
        tgt = np.where(np.isnan(W[t]), w, W[t])
        tgt = np.where(P.traded[t] | (tgt == w), tgt, w)
        tgt = np.where((tgt != 0) & ~P.perp_ok[t], 0.0, tgt)
        if still is not None and still[t]:
            tgt = w
        cost[t] += float(np.abs(tgt - w) @ C[t])
        w = tgt
        r, f = np.nan_to_num(P.ret[t + 1]), P.funding[t + 1]
        H[t + 1] = w
        price[t + 1], fund[t + 1] = float(w @ r), -float(w @ f)
        g = price[t + 1] + fund[t + 1]
        w = w * (1 + r) / (1 + g) if 1 + g > 0 else np.zeros(N)
        dead = (w != 0) & ~P.alive[t + 1]
        if dead.any():
            cost[t + 1] += float(np.abs(w[dead]) @ C[t, dead])
            w[dead] = 0.0
    return price, fund, np.r_[0.0, cost[:-1]], H


def neutral_kept(legs: dict[str, np.ndarray], days: list[str]):
    """review_perps.neutral with the book weights of each day and the reweight's cost: (net, weights, cost)."""
    from ..experiments.perps_neutral_step2b import BAND_COST
    from .perps_neutral import START_WEIGHTS
    w0 = np.array([START_WEIGHTS[g] for g in rp.LEGS])
    R = np.column_stack([legs[g] for g in rp.LEGS])
    out, BW, cost = np.full(len(days), np.nan), np.full((len(days), 3), np.nan), np.zeros(len(days))
    w, month = None, None
    for t, d in enumerate(days):
        if not np.isfinite(R[t]).all():
            continue
        reb = 0.0
        if d[:7] != month:
            reb = float(np.abs(w0 - (w if w is not None else 0.0)).sum())
            w, month = w0.copy(), d[:7]
        BW[t] = w
        cost[t] = BAND_COST * reb
        g = float(w @ R[t])
        out[t] = g - cost[t]
        w = w * (1 + R[t]) / (1 + g) if 1 + g > 0 else w
        w = w / w.sum()
    return out, BW, cost


def _same(name: str, x, y, checks: dict):
    d = float(np.nanmax(np.abs(np.asarray(x, float) - np.asarray(y, float)), initial=0.0))
    checks[name] = max(d, checks.get(name, 0.0))
    if not d <= rp.CHECK_TOL:
        raise RuntimeError(f"{name}: the kept-weights run differs from the replay by {d}")


def _rows_of(days_us, W, R, liq, syms, shift: int = 1) -> dict:
    """{return day: weights by coin, the panel's returns by coin, the coins with a perp row} of a leg."""
    coins = [coin_of(s) for s in syms]
    out = {"W": {}, "R": {}, "panel": {}}
    for i, d in enumerate(days_us):
        x = int(d) // DAY_US + shift
        w, r = {}, {}
        for j in np.flatnonzero(np.abs(W[i]) > EPS):
            w[coins[j]] = w.get(coins[j], 0.0) + float(W[i, j])
        for j in np.flatnonzero(np.isfinite(R[i])):
            r.setdefault(coins[j], float(R[i, j]))
        out["W"][x], out["R"][x] = w, r
        if liq is not None:
            out["panel"][x] = {coins[j] for j in np.flatnonzero(np.isfinite(liq[i]))}
    return out


def hl_sources(days: np.ndarray, liq: np.ndarray, t0: int, t1: int, plan: dict[int, tuple[int, str]]):
    """The rows a decision row reads its scores and volumes from: ({row: row}, {row: (row, fit's day)}). The first:
    itself, a day without perp rows the last one before it with some. The second: the day the paper's run of the fill
    day decided on, a fill day without a run the last run's."""
    row = {int(d) // DAY_US: i for i, d in enumerate(days)}
    hole, age, last = {}, {}, None
    for t in range(t0, t1 + 1):
        s = t
        while s > 0 and not np.isfinite(liq[s]).any():
            s -= 1
        hole[t] = s
        x = plan.get(int(days[t]) // DAY_US + 1)
        if x is not None and x[0] in row:
            last = (row[x[0]], x[1])
        age[t] = last if last is not None else (s, "")
    return hole, age


def hl_kept(X: dict, t0: int, t1: int, listed: np.ndarray, run, own: dict) -> tuple[dict, list[dict]]:
    """({variant: weights by return day and coin}, one step of the rule per run) of m4_hl_small. Each variant is
    `run(X)`, the replay's own account from the same first day, with the scores and volumes of other rows: "hole" (a
    day without perp rows keeps the day before), "age" (the paper's decision day), "model" (there the stored fit's
    scores where one exists), "rebuilt" (the fits that are not stored built again).
    own: plan (hl_plan), stored and rebuilt {(decision day, fit's day): {symbol: score}}, units (hl_units)."""
    from ..experiments import m4h
    hole, age = hl_sources(X["days"], X["liq"], t0, t1, own["plan"])
    col = {s: j for j, s in enumerate(X["syms"])}

    def scores(t: int, *books: dict) -> np.ndarray:
        s, fit = age[t]
        for b in books:
            x = b.get((int(X["days"][s]) // DAY_US, fit))
            if x is not None:
                v = np.full(len(col), np.nan)
                for sym, y in x.items():
                    if sym in col:
                        v[col[sym]] = y
                return v
        return X["score"][s]

    def variant(name: str) -> dict:
        S, L = X["score"].copy(), X["liq"].copy()
        for t in range(t0, t1 + 1):
            L[t] = X["liq"][hole[t] if name == "hole" else age[t][0]]
            S[t] = {"hole": lambda: X["score"][hole[t]], "age": lambda: scores(t),        # noqa: B023
                    "model": lambda: scores(t, own["stored"]),                           # noqa: B023
                    "rebuilt": lambda: scores(t, own["stored"], own["rebuilt"])}[name]()  # noqa: B023
        k = run({**X, "score": S, "liq": L})
        return _rows_of(X["days"][t0:t1 + 1], k["W"], X["R"][t0:t1 + 1], None, X["syms"])["W"]
    W = {n: variant(n) for n in ("hole", "age", "model", "rebuilt")}

    coins, steps = [coin_of(p) if p else None for p in X["perp"]], []
    for t in range(t0, t1 + 1):
        day = int(X["days"][t]) // DAY_US + 1
        u = own["units"].get(rp.dstr(day))
        if u is None or day not in own["plan"]:
            continue
        s, fit = age[t]
        sc = scores(t, own["stored"], own["rebuilt"])
        idx = m4h.liquid(sc, X["liq"][s], listed[t])
        side = {hl_key(c)[0]: np.sign(q) for c, q in u["before"].items()}
        w = np.zeros(len(col))
        for j in idx:
            w[j] = 0.05 * side.get(coins[j], 0.0)
        got = {coins[j]: x for j, x in enumerate(m4h.targets(w, sc, idx, 10, 1)) if x}
        want = {hl_key(c)[0]: q for c, q in u["target"].items()}
        steps.append({"run": rp.dstr(day), "decision": rp.dstr(int(X["days"][s]) // DAY_US), "fit": fit,
                      "stored": (int(X["days"][s]) // DAY_US, fit) in own["stored"], "names": len(want),
                      "again": shared(want, got), "age_days": day - int(X["days"][s]) // DAY_US})
    return W, steps


def own_scores(plan: dict[int, tuple[int, str]], root: Path | None = None, log=print) -> dict:
    """The paper's fits on today's panel (heavy): {"stored", "rebuilt": {(decision day, fit's day): {symbol: score}},
    "checks"}. Stored: the archived fits and the current one. Rebuilt: every fit made again with the book's parameters
    on the rows to its day less LABEL_LAG, the stored ones too, to see how near a rebuilt fit comes (checks)."""
    import lightgbm as lgb
    import polars as pl

    from ..experiments import xs_daily as xs
    from .m4_ls import read_archived
    P = pl.read_parquet((root or ROOT) / "lab-cache" / "xs_daily_panel.parquet")
    P = P.filter(pl.col("day") <= rp.last_days(P)["panel"])
    E = xs.ranked(xs.add_net_labels(P)[0])
    del P
    day = E["day"].to_numpy() // DAY_US
    sym = E["symbol"].to_numpy()
    F = E.select(xs.FEATURES).to_numpy().astype(np.float32)
    y = np.asarray(E["y7n"].to_numpy(), dtype=float)
    del E
    files = stored_fits(root)
    out: dict = {"stored": {}, "rebuilt": {}, "checks": []}
    for fit in sorted({f for _, f in plan.values() if f}):
        runs = sorted({d for d, f in plan.values() if f == fit})
        tr = np.isfinite(y) & (day <= rp.dnum(fit) - LABEL_LAG)
        new = lgb.LGBMRegressor(**xs.REG_PARAMS).fit(F[tr], y[tr])
        old, meta = None, {}
        if fit in files:
            f, mf = files[fit]
            old, meta = read_archived(f) if mf is None else (lgb.Booster(model_file=str(f)),
                                                             json.loads(mf.read_text(encoding="utf-8")))
            if meta.get("features") != xs.FEATURES:
                old = None
        c = {"fit": fit, "runs": len([1 for _, f in plan.values() if f == fit]), "stored": old is not None,
             "rows": int(tr.sum()), "stored_rows": meta.get("rows"), "rank_corr": None, "ends_shared": None}
        rho, ends = [], []
        for d in runs:
            m = np.flatnonzero(day == d)
            if not len(m):
                continue
            a = new.predict(F[m])
            out["rebuilt"][(d, fit)] = dict(zip(sym[m].tolist(), a.tolist()))
            if old is not None:
                b = old.predict(F[m])
                out["stored"][(d, fit)] = dict(zip(sym[m].tolist(), b.tolist()))
                ra, rb_ = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
                rho.append(corr(ra, rb_))
                k = min(20, len(m) // 2)
                ends.append((len(set(np.argsort(a)[:k]) & set(np.argsort(b)[:k]))
                             + len(set(np.argsort(a)[-k:]) & set(np.argsort(b)[-k:]))) / (2 * k))
        if rho:
            c.update(rank_corr=float(np.mean(rho)), ends_shared=float(np.mean(ends)))
        out["checks"].append(c)
        log(f"  fit of {fit}: {c['rows']:,} rows, {'stored' if c['stored'] else 'not stored'}")
    return out


def replay_kept(log=print, root: Path | None = None, hl: dict | None = None) -> tuple[dict, dict, dict]:
    """review_perps.replay as the job runs it, its calls wrapped to keep the weights of every fill; each wrapped call
    run both ways and checked equal (5e-11). hl (hl_kept's `own`): m4_hl_small's weights and variants too. Returns (the
    replay, what was kept, the checks)."""
    from ..experiments import funding_carry as fcy
    from ..experiments import funding_carry_step2 as fcs2
    from ..experiments import m4_step2 as s2
    from ..experiments import m4h
    kept: dict = {"m4": {}, "m4_leg": {}, "carry": {}}
    checks: dict = {}
    o_m4, o_run, o_carry, o_lv, o_neutral = rp.m4_replay, s2.m4_run, rp.carry_replay, rp.lowvol_leg, rp.neutral

    def m4_replay(X, t0, t1, book, listed, costs=True):
        r = o_m4(X, t0, t1, book, listed, costs)
        if costs and (book == "m4_perps" or (book == HL and hl is not None)):
            c = m4h.SERIES[book]
            nan = np.full(X["R"].shape, np.nan)
            Xc = {**X, "F": X["F_hl"] if c["venue"] == "hyperliquid" else nan, "F2": nan}

            def run(Z):
                return m4h.simulate(Z, t0, t1, 10, 1, c["capital"], c["fee"], "base", listed, slip=True,
                                    keep_weights=True)
            k = run(Xc)
            _same(book, k["ret"], r["ret"], checks)
            kept["m4"][book] = _rows_of(X["days"][t0:t1 + 1], k["W"], X["R"][t0:t1 + 1], X["liq"][t0:t1 + 1],
                                        X["syms"])
            if book == HL:
                kept["m4"][book]["variants"], kept["m4"][book]["steps"] = hl_kept(Xc, t0, t1, listed, run, hl)
        return r

    def m4_run(X, t0, t1, book, S, listed, late, k=10, hl_funding=False):
        r = o_run(X, t0, t1, book, S, listed, late, k, hl_funding)
        nan = np.full(X["R"].shape, np.nan)
        Xc = {**X, "slip": S, "F": X["F_hl"] if hl_funding else nan, "F2": nan}
        cap = s2.BOOKS[book]["capital"] if book in s2.BOOKS else None
        a = m4h.simulate(Xc, t0, t1, k, 1, cap, 0.0, "base", listed, keep_weights=True)
        z = m4h.simulate({**Xc, "slip": np.zeros_like(S)}, t0, t1, k, 1, cap, 0.0, "base", listed)
        _same("perps_neutral M4", a["ret"], r["ret"], checks)
        leg = _rows_of(X["days"][t0:t1 + 1], a["W"], X["R"][t0:t1 + 1], X["liq"][t0:t1 + 1], X["syms"])
        leg["fund"] = {int(d) // DAY_US + 1: -float(f) for d, f in zip(X["days"][t0:t1 + 1], a["fund"])}
        leg["cost"] = {int(d) // DAY_US + 1: float(c) for d, c in zip(X["days"][t0:t1 + 1], z["ret"] - a["ret"])}
        kept["m4_leg"][int(X["days"][t0]) // DAY_US + 1] = leg
        return r

    def carry_replay(F, rows):
        c = o_carry(F, rows)
        T = len(F["days"])
        G = {k: (v[rows] if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == T else v)
             for k, v in F.items()}
        s = np.where(s2.coin_listed(G["days"], G["syms"], s2.kraken_by_coin()), G["s_F7"], np.nan)
        g, cost, fu, W = book_kept(G, s, 10, 3, fcy.N_LIQUID, np.full(G["R"].shape, fcs2.BAND_COST))
        _same("carry", g + fu - cost, c["net"], checks)
        leg = _rows_of(G["days"], W, G["R"], G["perp_adv28"], G["syms"])
        leg["fund"] = {int(d) // DAY_US + 1: float(f) for d, f in zip(G["days"], fu)}
        leg["cost"] = {int(d) // DAY_US + 1: float(x) for d, x in zip(G["days"], cost)}
        kept["carry"][int(G["days"][0]) // DAY_US + 1] = leg
        return c

    def lowvol_leg(first_decision, last_us, log=print):
        from ..experiments import director_common as dc
        from ..experiments import fam_common as fc
        from ..experiments.perps_neutral_step2b import BAND_COST
        days, net = o_lv(first_decision, last_us, log)
        Pw = dc.cut_panel(fc.load_panel(), dc.day_str(last_us))
        W = s2.lowvol_targets(Pw, s2.coin_listed(Pw.days, Pw.names, s2.kraken_by_coin()))
        t0 = int(np.searchsorted(Pw.days, dc.us(first_decision)))
        last = max(t for t in range(t0 + 1) if np.isfinite(W[t]).any())
        w0 = W[last].copy()
        W = np.where(np.arange(Pw.T)[:, None] < t0, np.nan, W)
        W[t0] = w0
        price, fund, cost, H = t5_kept(Pw, W, np.full(W.shape, BAND_COST), t0)
        _same("perps_neutral LowVol", (price + fund - cost)[t0 + 1:], net, checks)
        leg = _rows_of(Pw.days[t0 + 1:], H[t0 + 1:], Pw.ret[t0 + 1:], None, Pw.names, shift=0)
        leg["fund"] = {int(d) // DAY_US: float(f) for d, f in zip(Pw.days[t0 + 1:], fund[t0 + 1:])}
        leg["cost"] = {int(d) // DAY_US: float(x) for d, x in zip(Pw.days[t0 + 1:], cost[t0 + 1:])}
        kept["lowvol"] = leg
        del Pw
        return days, net

    def neutral(legs, days):
        net = o_neutral(legs, days)
        n2, BW, cost = neutral_kept(legs, days)
        _same("perps_neutral book", np.nan_to_num(n2, nan=9.0), np.nan_to_num(net, nan=9.0), checks)
        kept["neutral"] = {"days": [rp.dnum(d) for d in days], "BW": BW, "cost": cost}
        return net

    with rp.constants(rp, m4_replay=m4_replay, carry_replay=carry_replay, lowvol_leg=lowvol_leg, neutral=neutral), \
            rp.constants(s2, m4_run=m4_run):
        rep = rp.replay(log, root, picks=False)
    return rep, kept, checks


def assemble(rep: dict, kept: dict) -> dict:
    """{book: the replay per return day as row_parts reads it} from the replay and what was kept."""
    out = {}
    for book, b in rep.get("books", {}).items():
        if book not in (*BOOKS, HL):
            continue
        days = [rp.dnum(d) for d in b["days"]]
        ret = {d: v for d, v in zip(days, b["ret"])}
        if book in ("m4_perps", HL) and book in kept["m4"]:
            k = kept["m4"][book]
            legs = [{"fill_h": FILL_H["M4"], "W": k["W"], "R": k["R"]}]
            fund, cost = dict(zip(days, b["fund"])), dict(zip(days, b["cost"]))
            panel, fallback = k["panel"], k["R"]
        elif book == "funding_carry":
            k = kept["carry"].get(rp.dnum(b["first_decision"]) + 1)
            if k is None:
                continue
            legs = [{"fill_h": FILL_H["Carry"], "W": k["W"], "R": k["R"]}]
            fund, cost = dict(zip(days, b["fund"])), dict(zip(days, b["cost"]))
            panel, fallback = k["panel"], k["R"]
        elif book == "perps_neutral" and "neutral" in kept and "lowvol" in kept:
            first = rp.dnum(b["first_decision"]) + 1
            src = {"M4": kept["m4_leg"].get(first), "Carry": kept["carry"].get(first), "LowVol": kept["lowvol"]}
            if any(v is None for v in src.values()):
                continue
            n = kept["neutral"]
            bw = {d: n["BW"][i] for i, d in enumerate(n["days"])}
            fund, cost, legs = {}, {}, []
            for gi, g in enumerate(rp.LEGS):
                W = {d: {c: bw[d][gi] * x for c, x in src[g]["W"].get(d, {}).items()}
                     for d in days if d in bw and np.isfinite(bw[d]).all()}
                legs.append({"fill_h": FILL_H[g], "W": W, "R": src[g]["R"]})
            for i, d in enumerate(n["days"]):
                if not np.isfinite(n["BW"][i]).all():
                    continue
                fund[d] = sum(n["BW"][i][gi] * src[g]["fund"].get(d, 0.0) for gi, g in enumerate(rp.LEGS))
                cost[d] = n["cost"][i] + sum(n["BW"][i][gi] * src[g]["cost"].get(d, 0.0)
                                             for gi, g in enumerate(rp.LEGS))
            panel = src["M4"]["panel"]
            fallback = {d: {**src["LowVol"]["R"].get(d, {}), **src["M4"]["R"].get(d, {})}
                        for d in set(src["M4"]["R"]) | set(src["LowVol"]["R"])}
        else:
            continue
        out[book] = {"ret": ret, "fund": fund, "cost": cost, "legs": legs, "panel": panel, "fallback": fallback}
        if book == HL and "variants" in k:                  # review_perps' second line keeps none
            out[book]["variants"] = k["variants"]
    return out


def stored_diff(rep: dict, stored: dict | None, books: tuple[str, ...] = BOOKS) -> dict:
    """The largest daily difference between this run's replay and the stored one on the days both hold."""
    out = {}
    for book in books:
        a, b = rep.get("books", {}).get(book), (stored or {}).get("books", {}).get(book)
        if not a or not b:
            continue
        x, y = dict(zip(a["days"], a["ret"])), dict(zip(b["days"], b["ret"]))
        both = [d for d in x if d in y and x[d] is not None and y[d] is not None]
        out[book] = {"days": len(both), "max_diff": max((abs(x[d] - y[d]) for d in both), default=None)}
    return out


# ---------------------------------------------------------------- the write-up

def _p(x, f="{:+.2f}"):
    return "" if x is None else f.format(x)


def markdown(res: dict) -> str:
    md = [f"Generated {res['generated']}. Replay generated {res['replay_generated']}, panel's last day "
          f"{res['panel_last']}, decision days without perp rows: {', '.join(res['holes']) or 'none'}.", "",
          "## Checks", "",
          "| check | largest difference | days |", "|---|---|---|"]
    md += [f"| frozen panel: {b} | {c.get('max_diff', c.get('error', ''))} | {c.get('days', '')} |"
           for b, c in res["check"].items()]
    md += [f"| kept weights: {k} | {v:.1e} | |" for k, v in res["kept_checks"].items()]
    md += [f"| stored replay: {b} | {_p(c['max_diff'], '{:.1e}')} | {c['days']} |" for b, c in res["stored"].items()]
    md.append("")
    for r in res["books"]:
        md += [f"## {r['book']}", "", sentence(r), "",
               "| part | points | share of the difference | share of the tracking variance | correlation after |",
               "|---|---|---|---|---|",
               f"| replay | {r['replay_pct']:+.2f} % compounded | | | {_p(r['corr']['replay'])} |"]
        md += [f"| ({k}) {LABEL[k]} | {r['parts_pts'][k]:+.3f} | {_p(r['share'][k])} | {_p(r['var_share'][k])} | "
               f"{_p(r['corr'].get(k)) if k != 'u' else '1.00 (paper)'} |" for k in r["parts_pts"]]
        md += [f"| paper minus replay | {r['cum_diff_pts']:+.3f} | 1.00 | 1.00 | |", "",
               f"Costs at C2's recorded books instead of booked: (e) {r['e_c2_pts']:+.3f} points against "
               f"{r['parts_pts']['e']:+.3f} booked. Weight priced on the panel for want of a bar: replay "
               f"{_p((r['unpriced_share']['replay'] or 0) * 100, '{:.1f}')} %, paper "
               f"{_p((r['unpriced_share']['paper'] or 0) * 100, '{:.1f}')} %. Run times: "
               + ", ".join(f"{v} from the {k}" for k, v in r["run_time_sources"].items() if v)
               + ". Rows touching a panel hole: " + (", ".join(r["holes_touched"]) or "none")
               + (". Rows without the paper's weights: " + ", ".join(r["no_paper_weights"])
                  if r["no_paper_weights"] else "") + ".", "",
               "| row | days | paper | replay | difference | (a) | (b1) | (b2) | (c) | (d) | (e) | (u) | reason | "
               "missing coins |", "|" + "---|" * 14]
        md += [f"| {x['date']} | {x['days']} | {x['paper'] * 100:+.2f} | {x['replay'] * 100:+.2f} | "
               f"{x['diff'] * 100:+.2f} | " + " | ".join(f"{x[k] * 100:+.2f}" for k in PARTS)
               + f" | {x['reason']} | "
               + (", ".join(f"{c} {v:+.3f}" for c, v in sorted(x["missing"].items())) or "none") + " |"
               for x in r["largest"]]
        md.append("")
    return "\n".join(md)


HEAD = """# Gate 7 gap of the perps books

Pre-registered in `results/gate7_gap_prereg.md` (committed first). Code: `lab.paper.gate7_gap` on
`lab.paper.review_perps`' replay; tests `tests/test_gate7_gap.py`. The tables below the marker are generated.
"""
MARKER = "<!-- generated below by lab.paper.gate7_gap; edit above this line only -->"


def hl_table(rows: list[dict]) -> list[str]:
    md = ["| row | days | paper | replay | difference | " + " | ".join(f"({k})" for k in HL_PARTS)
          + " | reason | skipped | same side as the replay |", "|" + "---|" * (len(HL_PARTS) + 8)]
    return md + [f"| {x['date']} | {x['days']} | {x['paper'] * 100:+.2f} | {x['replay'] * 100:+.2f} | "
                 f"{x['diff'] * 100:+.2f} | " + " | ".join(f"{x[k] * 100:+.2f}" for k in HL_PARTS)
                 + f" | {LABEL[max(HL_PARTS, key=lambda k: abs(x[k]))]} | {x['skipped']} | "
                 f"{x['shared']['replay']} of {x['held']} |" for x in rows]


def hl_markdown(res: dict) -> str:
    """m4_hl_small's tables: the checks, its fits, both readings, the rows from HL_SINCE and the named days."""
    u = res["units"]
    md = [f"Generated {res['generated']}. Replay generated {res['replay_generated']}, panel's last day "
          f"{res['panel_last']}, decision days without perp rows: {', '.join(res['holes']) or 'none'}.", "",
          "## Checks", "", "| check | result |", "|---|---|"]
    c, d = res["check"].get(HL, {}), res["stored"].get(HL)
    md += [f"| frozen panel, largest difference | {c.get('max_diff', c.get('error', ''))} over {c.get('days', '')} "
           "days |",
           f"| kept weights, largest difference | {_p(res['kept_checks'].get(HL), '{:.1e}')} |",
           f"| parts against paper minus replay, largest difference of a row | {res['sum_check']:.1e} |",
           f"| units summed from the orders equal state.json's | {'yes' if u['state'] else 'NO'} |",
           f"| rows whose number of coins is not the journal's | {', '.join(u['without_units']) or 'none'} |",
           f"| long and short exposure against the journal's, largest difference | {res['exposure_check']:.4f} |"]
    if d:
        md.append(f"| stored replay, largest daily difference | {_p(d['max_diff'], '{:.1e}')} over {d['days']} days |")
    md += ["", "## The book's fits", "",
           "| fit of | runs | stored | training rows (the stored fit's) | rank correlation, rebuilt against stored | "
           "shared names of both ends |", "|---|---|---|---|---|---|"]
    md += [f"| {f['fit']} | {f['runs']} | {'yes' if f['stored'] else 'no'} | {f['rows']:,}"
           + (f" ({f['stored_rows']:,})" if f["stored_rows"] else "")
           + f" | {_p(f['rank_corr'], '{:.3f}')} | {_p(f['ends_shared'], '{:.2f}')} |" for f in res["fits"]]
    md += ["", "Runs without a stored fit: " + (", ".join(res["no_fit"]) or "none") + "."]
    for title, r in res["readings"].items():
        md += ["", f"## {title}", ""]
        if r is None:
            md.append("No row.")
            continue
        md += [sentence(r), "",
               "| part | points | share of the difference | share of the tracking variance | correlation after |",
               "|---|---|---|---|---|",
               f"| replay | {r['replay_pct']:+.2f} % compounded | | | {_p(r['corr']['replay'])} |"]
        md += [f"| ({k}) {LABEL[k]} | {r['parts_pts'][k]:+.3f} | {_p(r['share'][k])} | {_p(r['var_share'][k])} | "
               f"{_p(r['corr'].get(k)) if k != 'u' else '1.00 (paper)'} |" for k in HL_PARTS]
        b = r["rebuilt"]
        md += [f"| paper minus replay | {r['cum_diff_pts']:+.3f} | 1.00 | 1.00 | |", "",
               f"Beside the sum, with the missing fits rebuilt: (b2m) {b['pts']['b2m']:+.3f} points "
               f"({_p(b['var_share']['b2m'])} of the tracking variance, correlation {_p(b['corr'])} after it), (b2r) "
               f"{b['pts']['b2r']:+.3f} ({_p(b['var_share']['b2r'])}). Coins on the same side as the paper's, mean of "
               f"the rows: replay {r['shared']['replay']:.1f}, after (b2h) {r['shared']['hole']:.1f}, (b2a) "
               f"{r['shared']['age']:.1f}, (b2m) {r['shared']['model']:.1f}, with rebuilt fits "
               f"{r['shared']['rebuilt']:.1f}, of {r['shared']['held']:.1f}.", "",
               f"Costs at C2's recorded books instead of booked: (e) {r['e_c2_pts']:+.3f} points against "
               f"{r['parts_pts']['e']:+.3f} booked. Weight priced on the panel for want of a bar: replay "
               f"{_p((r['unpriced_share']['replay'] or 0) * 100, '{:.1f}')} %, paper "
               f"{_p((r['unpriced_share']['paper'] or 0) * 100, '{:.1f}')} %. Run times: "
               + ", ".join(f"{v} from the {k}" for k, v in r["run_time_sources"].items() if v)
               + ". Rows touching a panel hole: " + (", ".join(r["holes_touched"]) or "none") + ".", "",
               "The ten largest rows:", "", *hl_table(r["largest"])]
    new = [x for x in res["by_row"] if rp.dnum(x["days"][:10]) >= rp.dnum(HL_SINCE)]
    md += ["", f"## Every row from {HL_SINCE}", "", *hl_table(new), "", "## The named days", ""]
    for x in (y for y in res["by_row"] if y["date"] in HL_DAYS):
        md += [f"**{x['date']}** (run of {x['run']}): paper {x['paper'] * 100:+.2f} %, replay {x['replay'] * 100:+.2f} "
               f"%, {x['shared']['replay']} of {x['held']} coins on the same side. With rebuilt fits (b2m) "
               f"{x['rebuilt']['b2m'] * 100:+.2f}, (b2r) {x['rebuilt']['b2r'] * 100:+.2f}.", "",
               "| coin | paper's weight | replay's weight | paper, points | replay, points |", "|---|---|---|---|---|",
               *[f"| {c['coin']} | {c['paper_w']:+.3f} | {c['replay_w']:+.3f} | {c['paper'] * 100:+.2f} | "
                 f"{c['replay'] * 100:+.2f} |" for c in x["coins"]], ""]
    md += ["## One step of the rule from the paper's own holdings", "",
           "| run | decided on | age, days | fit of | stored | target names given again |", "|---|---|---|---|---|---|"]
    md += [f"| {x['run']} | {x['decision']} | {x['age_days']} | {x['fit']} | {'yes' if x['stored'] else 'no'} | "
           f"{x['again']} of {x['names']} |" for x in res["steps"]]
    return "\n".join(md)


HL_HEAD = """# Gate 7 gap of m4_hl_small

Pre-registered in `results/gate7_gap_hl_prereg.md` (committed first). Code: `lab.paper.gate7_gap --hl` on
`lab.paper.review_perps`' replay; tests `tests/test_gate7_gap.py`. The tables below the marker are generated.
"""


def write_results(res: dict, results: Path | None = None) -> Path:
    hl = res.get("prereg") == HL_PREREG
    path = (results or RESULTS) / f"{HL_NAME if hl else NAME}.md"
    above = HL_HEAD if hl else HEAD
    if path.exists() and MARKER in (text := path.read_text(encoding="utf-8")):
        above = text.split(MARKER)[0].rstrip() + "\n"
    path.write_text(above.rstrip() + "\n\n" + MARKER + "\n\n" + (hl_markdown if hl else markdown)(res).rstrip() + "\n",
                    encoding="utf-8")
    return path


def _js(o):
    if isinstance(o, dict):
        return {str(k): _js(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_js(v) for v in o]
    if isinstance(o, set):
        return sorted(o)
    if isinstance(o, (np.floating, float)):
        return round(float(o), 10) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def run(log=print, root: Path | None = None, results: Path | None = None) -> dict:
    rep, kept, checks = replay_kept(log, root)
    rb = assemble(rep, kept)
    holes = {rp.dnum(d) for d in rep.get("holes", [])}
    bars = Bars(root)
    books = []
    for book in BOOKS:
        rows = rp.journal(book, root)
        if book not in rb or len(rows) < 2:
            log(f"{book}: no replay or no rows")
            continue
        times = run_times(book, [r["date"] for r in rows], root)
        r = decompose(book, rows, rb[book], bars, times, holes, root)
        if r is not None:
            books.append(r)
            log(f"{book}: {r['rows']} rows, {r['cum_diff_pts']:+.2f} points, explains {r['explains']}")
    res = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
           "replay_generated": rep["generated"], "panel_last": rep.get("panel_last"), "holes": rep.get("holes", []),
           "check": rep.get("check", {}), "kept_checks": checks, "stored": stored_diff(rep, rp.load_replay(results)),
           "books": books}
    return res


def beside(r: dict) -> dict:
    """What stands beside the sum: the model part again with the rebuilt fits, and the coins on the paper's side."""
    rows = r["by_row"]
    D = np.array([x["diff"] for x in rows])
    P = {k: np.array([x["rebuilt"][k] for x in rows]) for k in ("b2m", "b2r")}
    level = np.array([x["replay"] + x["a"] + x["b1"] + x["b2h"] + x["b2a"] for x in rows]) + P["b2m"]
    var = float(D.var())
    r["rebuilt"] = {"pts": {k: float(v.sum() * 100) for k, v in P.items()},
                    "var_share": {k: float(np.mean((v - v.mean()) * (D - D.mean())) / var) if var > 0 else None
                                  for k, v in P.items()},
                    "corr": corr(level, [x["paper"] for x in rows])}
    r["shared"] = {k: float(np.mean([x["shared"][k] for x in rows])) for k in rows[0]["shared"]}
    r["shared"]["held"] = float(np.mean([x["held"] for x in rows]))
    return r


def run_hl(log=print, root: Path | None = None, results: Path | None = None) -> dict:
    """m4_hl_small over all rows and over the rows from HL_SINCE."""
    rows = rp.journal(HL, root)
    units, uchecks = hl_units(rows, root)
    plan = hl_plan(rows, root)
    log(f"{HL}: {len(rows)} rows, units {uchecks}")
    own = {"plan": plan, "units": units, **own_scores(plan, root, log)}
    rep, kept, checks = replay_kept(log, root, own)
    if HL not in kept["m4"] or HL not in rep["books"]:
        raise RuntimeError(f"no replay of {HL}: {rep.get('errors', {}).get(HL)}")
    rb = assemble(rep, kept)[HL]
    holes = {rp.dnum(d) for d in rep.get("holes", [])}
    bars, times = Bars(root), run_times(HL, [r["date"] for r in rows], root)
    r = {k: decompose(HL, rows, rb, bars, times, holes, root, units, since) for k, since in
         (("All rows", None), (f"The rows from {HL_SINCE}", HL_SINCE))}
    r = {k: beside(v) if v is not None else None for k, v in r.items()}
    every = r["All rows"]["by_row"]
    expo = 0.0
    for x in rows:
        if x["date"] in units:
            w = hl_weights(units[x["date"]]["held"], units[x["date"]]["px"], rp._f(x, "equity_usd"), bars,
                           times[x["date"]][0])
            expo = max(expo, abs(sum(v for v in w.values() if v > 0) - rp._f(x, "long_exposure")),
                       abs(-sum(v for v in w.values() if v < 0) - rp._f(x, "short_exposure")))
    fits = {f["fit"] for f in own["checks"] if f["stored"]}
    for k, v in r.items():
        if v is not None:
            log(f"{k}: {v['rows']} rows, {v['cum_diff_pts']:+.2f} points, explains {v['explains']}")
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": HL_PREREG,
            "replay_generated": rep["generated"], "panel_last": rep.get("panel_last"), "holes": rep.get("holes", []),
            "check": {HL: rep.get("check", {}).get(HL, {})}, "kept_checks": checks, "units": uchecks,
            "sum_check": max(abs(sum(x[k] for k in HL_PARTS) - x["diff"]) for x in every), "exposure_check": expo,
            "stored": stored_diff(rep, rp.load_replay(results), (HL,)), "fits": own["checks"],
            "no_fit": [x["date"] for x in rows if x.get("model_trained") not in fits],
            "steps": kept["m4"][HL]["steps"], "by_row": every,
            "readings": {k: None if v is None else {a: b for a, b in v.items() if a != "by_row"} for k, v in r.items()}}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    out = RESULTS
    if "--hl" in argv:
        res = run_hl(log)
        (out / f"{HL_NAME}.json").write_text(json.dumps(_js(res), indent=1), encoding="utf-8")
        write_results(res, out)
        return 0
    res = run(log)
    for r in res["books"]:
        for x in r["by_row"] + r["largest"]:
            x["missing"] = {c: round(v, 6) for c, v in x["missing"].items()}
    (out / f"{NAME}.json").write_text(json.dumps(_js(res), indent=1), encoding="utf-8")
    write_results(res, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
