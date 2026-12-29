"""Twelve real days on Hyperliquid against their paper twin m4_hl_5x5: live less paper per order and per day, in parts
(results/hl_pilot_gap_prereg.md, results in results/hl_pilot_gap.md).

    python -m lab.experiments.hl_pilot_gap            prints the generated tables
    python -m lab.experiments.hl_pilot_gap --report   writes them below the marker of results/hl_pilot_gap.md

Reads only <data>: the executor's log and costs (paper/m4_hl_5x5/live), the paper's orders and journal, live/flows.jsonl
(time and amount, never the note), C2's recorded Hyperliquid books, the hourly candles and funding. Sends nothing,
changes nothing, 0 trials.

Public repository: whatever leaves run() is a basis point, a point, a share, a date, a coin, a count or a flag. The
sizing base, account values, sizes and prices stay inside; markdown() sees run()'s answer only.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from ..data import ROOT
from ..paper import hl_dryrun as hx
from ..paper import hl_live as hl
from ..paper import m4_hl_small as hs
from . import m4_fill_c2 as fc

BOOK = "m4_hl_5x5"
FIRST, LAST = "2026-12-02", "2026-12-13"          # the first and the last day that starts with a send
PAPER_AT = (6, 15)                                # the paper job (research/ops/jobs.yaml)
NEAR_US = fc.NEAR_US                              # a book further from its moment than this is none
SIZE_TOL = 0.02                                   # an order's size against the plan's
FEE = hs.TAKER                                    # where costs.jsonl has no fee
HOUR_US = 3_600_000_000
PARTS = ("wait", "slippage", "fees", "funding", "size", "stop", "rest")
EXPLAINED, NAMED = 0.05, 1.0                      # points of the base
MIN_ORDERS, MIN_DAYS = 30, 6
MEDIAN_MAX, BAND_MAX = 2.0, 5.0
DRAWS, SEED = 10_000, 7
C2_BPS, MODEL_BPS = 5.5, hs.MODEL_SLIP * 1e4      # results/m4_fill_c2_r2.md's proposal, m4_hl_small's model
RESULT = Path(__file__).resolve().parents[2] / "results" / "hl_pilot_gap.md"
MARK = "<!-- generated below by lab.experiments.hl_pilot_gap; edit above this line only -->"


def us(ts: str) -> int:
    return int(datetime.fromisoformat(ts).timestamp() * 1e6)


def day_at(day: str, hour: int, minute: int) -> int:
    return us(f"{day}T{hour:02d}:{minute:02d}:00+00:00")


def next_day(day: str) -> str:
    return (datetime.fromisoformat(day) + timedelta(days=1)).strftime("%Y-%m-%d")


def signed(o: dict) -> float:
    return float(o["size"]) * (1 if o["side"] == "buy" else -1)


def apply(units: dict[str, float], fills: list[tuple[str, float]]) -> dict[str, float]:
    """Positions after signed fills; what is left under a millionth of the fill is a closed position."""
    out = dict(units)
    for c, q in fills:
        out[c] = out.get(c, 0.0) + q
        if abs(out[c]) < 1e-6 * abs(q):
            out.pop(c)
    return out


def paper_mid(o: dict) -> float:
    """The mid behind a paper order: its limit is hl_dryrun's 1 % through the mid."""
    return float(o["limit_px"]) / (1 + hx.LIMIT_THROUGH * (1 if o["side"] == "buy" else -1))


def slip(px: float, mid: float, buy: bool) -> float:
    """What a fill cost against a mid, bps, positive is paid."""
    return (px / mid - 1) * 1e4 * (1 if buy else -1)


# ---------------------------------------------------------------- the records

class Market:
    """The recorded books, hourly opens and funding rates of the window."""

    def __init__(self, root: Path):
        self.root, self.days, self.hourly = root, {}, {}

    def near(self, coin: str, at: int, after: bool = False) -> dict | None:
        """The coin's book nearest `at` within NEAR_US (from `at` on with after); None without a sane one."""
        out = None
        for t in {at - NEAR_US, at + NEAR_US}:
            day = datetime.fromtimestamp(t / 1e6, timezone.utc).strftime("%Y-%m-%d")
            if day not in self.days:
                self.days[day] = fc.load("hyperliquid", [day], self.root / "perps_books")
            for r in self.days[day].filter((pl.col("coin") == coin)
                                           & ((pl.col("collected_us") - at).abs() <= NEAR_US)).iter_rows(named=True):
                if after and r["collected_us"] < at or not r["bid_px"] or not r["ask_px"] \
                        or not 0 < r["bid_px"][0] < r["ask_px"][0]:
                    continue
                if out is None or abs(r["collected_us"] - at) < abs(out["at"] - at):
                    out = {"at": r["collected_us"], "mid": (r["bid_px"][0] + r["ask_px"][0]) / 2, "row": r}
        return out

    def walk(self, book: dict, q: float) -> float | None:
        """What |q| coins cost walking that book, bps of its own mid; None when its 20 levels do not hold them."""
        s = fc.sides(pl.DataFrame([book["row"]], schema_overrides={c: pl.List(pl.Float64) for c in
                                                                  ("bid_px", "bid_sz", "ask_px", "ask_sz")}))
        x = float(fc.walk(*s["ask" if q > 0 else "bid"], s["mid"], np.array([abs(q)]), q > 0)[0])
        return x if np.isfinite(x) else None

    def funding(self, coin: str, a: int, b: int) -> float:
        """The sum of open x rate over the hours settled in (a, b]: what one coin held long paid. A gap raises."""
        if coin not in self.hourly:
            f = pl.read_parquet(self.root / f"free/perps_all/hyperliquid/funding/{coin}.parquet",
                                columns=["ts_us", "funding_rate"])
            p = (pl.scan_parquet(self.root / "free/hl_perps_1h/candles.parquet").filter(pl.col("coin") == coin)
                 .select("ts_us", "open").collect())
            self.hourly[coin] = dict(f.join(p, on="ts_us").select(
                "ts_us", pl.col("funding_rate") * pl.col("open")).iter_rows())
        hours = range((a // HOUR_US + 1) * HOUR_US, b + 1, HOUR_US)
        return sum(self.hourly[coin][h] for h in hours)


def lines(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def read(root: Path) -> dict:
    b = root / "paper" / BOOK
    with (b / "journal.csv").open(newline="") as fh:
        journal = {r["date"]: {k: float(r[k]) for k in ("equity_usd", "gross_ret_pct", "funding_pct", "paper_cost_bps")}
                   for r in csv.DictReader(fh)}
    return {"log": lines(b / "live" / "log.jsonl"), "costs": lines(b / "live" / "costs.jsonl"), "journal": journal,
            "flows": [(int(r["ts_ms"]) * 1000, float(r["usd"])) for r in lines(root / "live" / "flows.jsonl")],
            "orders": {p.stem: json.loads(p.read_text())["orders"] for p in sorted((b / "orders").glob("*.json"))}}


def paper_units(orders: dict[str, list[dict]], day: str) -> dict[str, float]:
    """The paper's positions after its run of that day."""
    u: dict[str, float] = {}
    for d in sorted(orders):
        if d <= day:
            u = apply(u, [(o["coin"], signed(o)) for o in orders[d]])
    return u


# ---------------------------------------------------------------- the orders

def fills_of(answer: dict) -> list[dict]:
    """[{size, px}] of an answer's statuses in order, None where one did not fill."""
    return [{"size": float(s["filled"]["totalSz"]), "px": float(s["filled"]["avgPx"])}
            if isinstance(s, dict) and s.get("filled") else None for s in answer["response"]["data"]["statuses"]]


def match(R: dict) -> tuple[list[dict], float]:
    """(every sent and closing order with its coin, side, fill and the paper order it answers, the sizing base).

    Before costs.jsonl the log has no coin: order i of a send is order i of the day's orders file, on the first day the
    paper's positions by name. `why` names an order whose size is not the plan's."""
    out, live = [], {}
    first = True
    for r in R["log"]:
        if r["event"] not in ("sent", "closed"):
            if r["event"] == "stop_fired":
                live = {c: q for c, q in live.items() if c not in r["coins"]}
            continue
        day, at, close = r["ts"][:10], us(r["ts"]), r["event"] == "closed"
        fills = [f for a in r["attempts"] for f in fills_of(a["answer"])] if close else fills_of(r["answer"])
        costs = [c for c in R["costs"] if c["day"] == day and c["kind"] == ("close" if close else "send")]
        paper, twin = R["orders"].get(day) or [], day
        if first and not paper:                                   # the paper opened a day earlier what live opens now
            twin = max((d for d in R["orders"] if d < day and R["orders"][d]), default=day)
            paper = sorted(R["orders"][twin], key=lambda o: o["coin"])
        first = False
        plan = [o for a in r["attempts"] for o in a["orders"]] if close else paper
        units = paper_units(R["orders"], day)
        new, n = [], max(len(fills), len(plan))
        for i in range(n):
            f, p = (x[i] if i < len(x) else None for x in (fills, plan))
            c = costs[i] if i < len(costs) else None
            o = {"day": day, "at": at, "kind": "close" if close else "send", "coin": (c or p or {}).get("coin"),
                 "buy": (c or p or {}).get("side") == "buy", "paper": None if close else p, "twin": twin, "why": None,
                 "mid": c and c.get("mid"), "fee": c and c.get("fee_usd"), "ratio": None}
            if f is None or p is None:
                o["why"] = "no fill" if p else "no paper order"
            elif c and ((c["coin"], c["side"]) != (p["coin"], p["side"]) or abs(c["filled"] - f["size"]) > 1e-9):
                o["why"] = "log and costs disagree"
            if f:
                o.update(q=f["size"] * (1 if o["buy"] else -1), px=f["px"])
                held = live.get(o["coin"], 0.0)
                if o["why"] is None and held:
                    o["why"] = None if abs(held + o["q"]) <= SIZE_TOL * abs(held) else "size is not the position's"
                elif o["why"] is None and units.get(o["coin"]):
                    o["ratio"] = o["q"] / units[o["coin"]] * R["journal"][day]["equity_usd"]
                elif o["why"] is None:
                    o["why"] = "no position to close"
                new.append((o["coin"], o["q"]))
            out.append(o)
        live = apply(live, new)
    base = float(np.median([o["ratio"] for o in out if o["ratio"] is not None]))
    for o in out:
        if o["ratio"] is not None and abs(o["ratio"] / base - 1) > SIZE_TOL:
            o["why"] = "size is not the plan's"
    return out, base


def price(orders: list[dict], M: Market) -> None:
    """Each filled order's mid at the send and its slippages in place: `slip` (None: not measured), `walked` (the
    recorded book at its size), `booked` (the paper's), `all_in` (against the paper's fill), `ref` (m40, its source)."""
    for o in orders:
        if "px" not in o:
            continue
        p, b = o["paper"], M.near(o["coin"], o["at"])
        o["booked"] = float(p["slip_bps"]) if p else None
        o["walked"] = M.walk(b, o["q"]) if b else None
        o["from"] = "stored" if o["mid"] else "book" if b else "none"
        o["ref"] = o["mid"] or (b["mid"] if b else o["px"] / (1 + (o["booked"] or 0.0) / 1e4 * (1 if o["buy"] else -1)))
        o["slip"] = None if o["from"] == "none" else slip(o["px"], o["ref"], o["buy"])
        o["all_in"] = None if not p or o["twin"] != o["day"] else slip(
            o["px"], paper_mid(p) * (1 + o["booked"] / 1e4 * (1 if o["buy"] else -1)), o["buy"])


# ---------------------------------------------------------------- the stop

def stop(R: dict, orders: list[dict], M: Market) -> dict | None:
    """The stop that fired: coin, day, position, its estimated time and fill (the trigger plus the book's walk)."""
    r = next((x for x in R["log"] if x["event"] == "stop_fired"), None)
    if r is None:
        return None
    coin, end = r["coins"][0], us(r["ts"])
    o = [x for x in orders if x["coin"] == coin and x["kind"] == "send" and x["at"] < end][-1]
    trig = o["px"] * (1 + hl.COIN_STOP * (1 if o["q"] < 0 else -1))
    at, seen, t = end, None, end - HOUR_US
    while t <= end and seen is None:
        b = M.near(coin, t, after=True)
        if b and b["at"] <= end and (b["mid"] >= trig if o["q"] < 0 else b["mid"] <= trig):
            at, seen = b["at"], b
        t += NEAR_US
    book = seen or M.near(coin, at)
    w = (M.walk(book, -o["q"]) if book else None) or 0.0
    return {"coin": coin, "day": max(d for d in R["starts"] if R["starts"][d][0] <= at), "q": o["q"], "at": at,
            "crossed": seen is not None, "walked": w,
            "px": trig * (1 + min(w / 1e4, hl.STOP_SLIP) * (1 if o["q"] < 0 else -1))}


# ---------------------------------------------------------------- the days

def starts(R: dict) -> dict[str, tuple[int, float]]:
    """{day: (time, account value)} of each day's send or quiet line, and "end" just before the closing orders."""
    out = {r["ts"][:10]: (us(r["ts"]), float(r["value"])) for r in R["log"]
           if r["event"] in ("sent", "nothing to send") and FIRST <= r["ts"][:10] <= LAST}
    out["end"] = next((us(r["ts"]), float(r["value"])) for r in R["log"] if r["event"] == "closed")
    return out


def one_day(day: str, R: dict, orders: list[dict], base: float, st: dict | None, M: Market) -> dict:
    """The day's live and paper return and the seven parts, in points of the base (paper: of its equity)."""
    last = day == LAST
    nxt = "end" if last else next_day(day)
    (t0, v0), (t1, v1) = R["starts"][day], R["starts"][nxt]
    mine = [o for o in orders if o["day"] == day and o["kind"] == "send" and "px" in o]
    after = [o for o in orders if "px" in o and (o["kind"] == "close" if last else o["day"] == nxt)]
    live = apply({}, [(o["coin"], o["q"]) for o in orders if o["at"] <= t0 and "px" in o and o["kind"] == "send"])
    paper = paper_units(R["orders"], day)
    eq, booked = R["journal"][day]["equity_usd"], R["orders"].get(day) or []

    def marks(t: int, run: str | None, sent: list[dict]) -> tuple[dict, dict]:
        """(m40, m15): the mids at the send, and at the paper's run of that day (m40 itself without a run)."""
        ref = {o["coin"]: o["ref"] for o in sent}
        m40 = {c: ref[c] if c in ref else M.near(c, t)["mid"] for c in set(live) | set(paper)}
        if run is None:
            return m40, m40
        own = {o["coin"]: paper_mid(o) for o in R["orders"].get(run) or []}
        return m40, {c: own[c] if c in own else M.near(c, day_at(run, *PAPER_AT))["mid"] for c in paper}
    m40, m15 = marks(t0, day, mine)
    n40, n15 = marks(t1, None if last else nxt, after)

    wl, wp = {c: u / base for c, u in live.items()}, {c: u / eq for c, u in paper.items()}
    hit = st if st and st["day"] == day else None
    if last:
        t_run = day_at(day, *PAPER_AT)
        p_price = sum(w * (n15[c] - m15[c]) for c, w in wp.items())
        p_fund = -sum(w * M.funding(c, t_run, t1) for c, w in wp.items())
    else:
        j = R["journal"][nxt]
        p_price, p_fund = j["gross_ret_pct"] / 100, j["funding_pct"] / 100
    p_slip = sum(abs(signed(o)) * paper_mid(o) * o["slip_bps"] / 1e4 for o in booked) / eq
    p_fee = sum(abs(signed(o)) * paper_mid(o) for o in booked) * hs.TAKER / eq
    prev = max((d for d in R["journal"] if d < day), default=None)
    p_cost = R["journal"][day]["paper_cost_bps"] / 1e4 * R["journal"][prev]["equity_usd"] / eq if prev else 0.0
    flow = sum(x for t, x in R["flows"] if t0 <= t < t1)
    x = {"day": day, "live": (v1 - v0 - flow) / base, "paper": p_price + p_fund - p_cost,
         "wait": sum(w * ((n40[c] - n15[c]) - (m40[c] - m15[c])) for c, w in wp.items()),
         "slippage": p_slip - sum((o["px"] - o["ref"]) * o["q"] for o in mine) / base,
         "fees": p_fee - fees(mine) / base,
         "funding": -sum(w * M.funding(c, t0, hit["at"] if hit and c == hit["coin"] else t1) for c, w in wl.items())
                    - p_fund,
         "size": sum((wl.get(c, 0.0) - wp.get(c, 0.0)) * (n40[c] - m40[c]) for c in set(wl) | set(wp)),
         "stop": (hit["q"] * (hit["px"] - n40[hit["coin"]]) - abs(hit["q"]) * hit["px"] * FEE) / base if hit else 0.0}
    x["gap"] = x["live"] - x["paper"]
    x["rest"] = x["gap"] - sum(x[k] for k in PARTS if k != "rest")
    x = {k: v if k == "day" else v * 100 for k, v in x.items()}
    end = {c for c in live if not (hit and c == hit["coin"])}
    return {**x, "orders": len(mine), "marks": sorted(
                (["fee assumed"] if any(o["fee"] is None for o in mine) else [])
                + (["book mid"] if any(o["from"] == "book" for o in mine) else [])
                + (["no book"] if any(o["from"] == "none" for o in mine) else [])
                + (["stop estimated"] if hit else []) + (["paper end built"] if last else [])),
            "only_live": sorted(set(live) - set(paper)), "only_paper": sorted(set(paper) - set(live)),
            "only_live_end": sorted(end - set(paper)), "only_paper_end": sorted(set(paper) - end),
            "gross_live": sum(abs(w) * m40[c] for c, w in wl.items()),
            "gross_paper": sum(abs(w) * m15[c] for c, w in wp.items())}


def fees(orders: list[dict]) -> float:
    return sum(abs(o["q"]) * o["px"] * FEE if o["fee"] is None else o["fee"] for o in orders)


# ---------------------------------------------------------------- the reading

def wmean(x: np.ndarray, w: np.ndarray) -> float:
    return float((x * w).sum() / w.sum())


def bands(rows: list[dict], draws: int = DRAWS, seed: int = SEED) -> dict:
    """Median and p90 of d (live less booked slippage), the weighted mean of live slippage, each with its 95 % band
    from draws of whole send days."""
    by = {}
    for r in rows:
        by.setdefault(r["day"], []).append((r["slip"] - r["booked"], r["slip"], r["share"]))
    if not by:
        return {"orders": 0, "days": 0}
    A = [np.array(by[d]) for d in sorted(by)]

    def stat(x: np.ndarray) -> list[float]:
        return [float(np.median(x[:, 0])), float(np.quantile(x[:, 0], 0.9)), wmean(x[:, 1], x[:, 2])]
    rng = np.random.default_rng(seed)
    S = np.array([stat(np.concatenate([A[i] for i in rng.integers(0, len(A), len(A))])) for _ in range(draws)])
    lo, hi = np.quantile(S, [0.025, 0.975], axis=0)
    return {"orders": len(rows), "days": len(A), **{k: {"value": v, "lo": float(lo[i]), "hi": float(hi[i])}
            for i, (k, v) in enumerate(zip(("median", "p90", "wmean"), stat(np.concatenate(A))))}}


def reading(b: dict) -> str:
    if b["orders"] < MIN_ORDERS or b["days"] < MIN_DAYS:
        return "too few to tell"
    m = b["median"]
    if m["value"] <= MEDIAN_MAX and m["hi"] < BAND_MAX:
        return "paper costs hold"
    return "paper is too cheap" if m["value"] > MEDIAN_MAX and m["lo"] > 0 else "too few to tell"


def c2_line(b: dict) -> str:
    if b["orders"] < MIN_ORDERS:
        return "too few orders to tell"
    lo, hi = b["wmean"]["lo"], b["wmean"]["hi"]
    if not lo <= C2_BPS <= hi:
        return "contradicts"
    return "too few orders to tell" if lo <= MODEL_BPS <= hi else "supports"


def run(root: Path = ROOT, draws: int = DRAWS) -> dict:
    """The study, with nothing in it that may not be public."""
    R, M = read(root), Market(root)
    R["starts"] = starts(R)
    orders, base = match(R)
    price(orders, M)
    st = stop(R, orders, M)
    days = [one_day(d, R, orders, base, st, M) for d in sorted(k for k in R["starts"] if k != "end")]
    out = [{"day": o["day"], "kind": o["kind"], "coin": o["coin"], "buy": o["buy"], "why": o["why"],
            "share": abs(o["q"]) * o["px"] / base if "px" in o else None, "twin": o["twin"] != o["day"],
            **{k: o.get(k) for k in ("slip", "walked", "booked", "all_in", "from")}, "fee": o["fee"] is not None}
           for o in orders]
    judged = [o for o in out if o["kind"] == "send" and o["why"] is None and None not in (o["slip"], o["booked"])]
    b = bands(judged, draws)
    cl = [o for o in orders if o["kind"] == "close" and "px" in o]
    return {"orders": out, "days": days, "bands": b, "reading": reading(b), "c2": c2_line(b),
            "stored": bands([o for o in judged if o["from"] == "stored"], draws),
            "no_entry": bands([o for o in judged if not o["twin"]], draws),
            "walk": [o["slip"] - o["walked"] for o in judged if o["walked"] is not None],
            "close": {"slippage": -100 * sum((o["px"] - o["ref"]) * o["q"] for o in cl) / base,
                      "fees": -100 * fees(cl) / base},
            "stop": None if st is None else {
                "coin": st["coin"], "day": st["day"], "crossed": st["crossed"], "walked": st["walked"],
                "share": abs(st["q"]) * st["px"] / base}}


# ---------------------------------------------------------------- the page

def _f(x, f: str = "+.1f") -> str:
    return "n/a" if x is None else format(round(x, 1) + 0.0, f)


def _p(x: float) -> str:
    """Points with two decimals, never a minus zero."""
    return f"{round(x, 2) + 0.0:+.2f}"


def _band(b: dict, k: str) -> str:
    return "n/a" if k not in b else f"{b[k]['value']:+.1f} ({b[k]['lo']:+.1f} to {b[k]['hi']:+.1f})"


def markdown(o: dict) -> str:
    b, days = o["bands"], o["days"]
    sends = [x for x in o["orders"] if x["kind"] == "send"]
    named = [x for x in o["orders"] if x["why"]]
    cols = ("live", "paper", "gap", *PARTS)
    md = ["", "## Slippage, live less paper (bps, positive is dearer than paper)", "",
          f"Reading: **{o['reading']}**. m4_hl_small's {C2_BPS} bps: **{o['c2']}**.", "",
          "| orders | n | send days | median d (95 % band) | p90 d (band) | live slippage, notional weighted (band) |",
          "|---|---|---|---|---|---|"]
    for name, x in (("judged", b), ("with a stored mid (12-10 to 12-12)", o["stored"]),
                    ("without the entry of 12-02", o["no_entry"])):
        md.append(f"| {name} | {x['orders']} | {x['days']} | "
                  + " | ".join(_band(x, k) for k in ("median", "p90", "wmean")) + " |")
    if o["walk"]:
        md += ["", f"Live fill less the walked recorded book: median {np.median(o['walk']):+.1f} bps, p90 "
               f"{np.quantile(o['walk'], 0.9):+.1f}, over {len(o['walk'])} orders."]
    md += ["", f"Orders: {len(sends)} sent, {sum(1 for x in sends if x['why'] is None)} matched, "
           f"{sum(1 for x in sends if x['from'] == 'none')} without a recorded book, "
           f"{sum(1 for x in o['orders'] if x['kind'] == 'close')} closing. "
           + ("Unmatched: " + ", ".join(f"{x['day'][5:]} {x['coin']} ({x['why']})" for x in named) if named
              else "None unmatched.")]
    md += ["", "## Per day (points of the sizing base; plus is good for live)", "",
           "| day | " + " | ".join(cols) + " | orders | marks |", "|" + "---|" * (len(cols) + 3)]
    for d in days:
        md.append(f"| {d['day'][5:]} | " + " | ".join(_p(d[k]) for k in cols)
                  + f" | {d['orders']} | {', '.join(d['marks'])} |")
    for name, ds in (("all twelve", days), ("without 12-02", [d for d in days if d["day"] != FIRST])):
        md.append(f"| {name} | " + " | ".join(_p(sum(d[k] for d in ds)) for k in cols)
                  + f" | {sum(d['orders'] for d in ds)} | |")
    c = {**dict.fromkeys(PARTS, 0.0), **o["close"], "paper": 0.0}
    c["live"] = c["gap"] = o["close"]["slippage"] + o["close"]["fees"]
    md.append("| close 12-14 | " + " | ".join("n/a" if k == "rest" else _p(c[k]) for k in cols)
              + f" | {sum(1 for x in o['orders'] if x['kind'] == 'close')} | from the fills, no value after them |")
    ok = [d["day"][5:] for d in days if abs(d["rest"]) <= EXPLAINED]
    big = [d["day"][5:] for d in days if abs(d["rest"]) > NAMED]
    md += ["", f"Explained (rest within {EXPLAINED} points): {len(ok)} of {len(days)} days "
           f"({', '.join(ok) or 'none'}). Largest rest {max((abs(d['rest']) for d in days), default=0):.2f} points; above {NAMED:.0f} point: "
           f"{', '.join(big) or 'none'}.",
           "The rest added up over the days: " + " ".join(_p(x) for x in np.cumsum([d["rest"] for d in days])) + ".",
           "", "## Coins on one side only", ""]
    s, sides = o["stop"], [(f"only_{k}{end}", f"{k} only {at}") for end, at in (("", "after the send"),
                           ("_end", "at the day's end")) for k in ("live", "paper")]
    one = [f"- {d['day'][5:]}, {name}: {' '.join(d[k])}"
           + (f" (the stop at the exchange fired, {s['coin']})" if s and s["day"] == d["day"]
              else " (no reason in the log)")
           for d in days for k, name in sides if d[k]]
    md += one or ["None on any day."]
    md += [f"- The other {len(days) - len({x[2:7] for x in one})} days: the same coins on both sides, after the send "
           "and at the day's end."] if one else []
    if s:
        md += ["", f"The stop: {s['coin']} on {s['day'][5:]} "
               + ("(a recorded book lies past the trigger)" if s["crossed"] else "(no recorded book past the trigger)")
               + f", {100 * s['share']:.1f} % of the base, the book's walk {s['walked']:.1f} bps past the trigger."]
    md += ["", "## Every order (bps, positive is paid)", "",
           "| day | coin | side | share of the base | live against the mid | book walked | paper booked | d | "
           "against the paper's fill | mid from | fee |", "|" + "---|" * 11]
    for x in o["orders"]:
        d = None if x["slip"] is None or x["booked"] is None else x["slip"] - x["booked"]
        share = "n/a" if x["share"] is None else f"{100 * x['share']:.1f} %"
        md.append(f"| {x['day'][5:]}{' close' if x['kind'] == 'close' else ''} | {x['coin']} | "
                  f"{'buy' if x['buy'] else 'sell'} | {share} | {_f(x['slip'])} | {_f(x['walked'])} | "
                  f"{_f(x['booked'])}{' (12-01)' if x['twin'] else ''} | {_f(d)} | {_f(x['all_in'])} | {x['from']} | "
                  f"{'recorded' if x['fee'] else 'assumed'} |")
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    page = markdown(run())
    if "--report" not in argv:
        print(page)
        return 0
    head = RESULT.read_text(encoding="utf-8").split(MARK)[0] if RESULT.exists() else "# hl_pilot_gap\n\n"
    RESULT.write_text(head + MARK + "\n" + page, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
