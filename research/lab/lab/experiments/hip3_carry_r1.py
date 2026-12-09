"""R1: HIP-3 carry with real stocks, short xyz's stock perp and long the stock.

Pre-registered in results/hip3_carry_r1_prereg.md; results in results/hip3_carry_r1.md and .json.

    PYTHIA_FREE=<lake with hip3_1d and stocks_1d> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hip3_carry_r1 [--no-register]
    python -m lab.experiments.hip3_carry_r1 --report      results/hip3_carry_r1.md again from the .json

Reads xyz's daily candles, hourly funding and hourly closes (<free>/hip3_1d) and the stocks' adjusted closes and splits
(<free>/stocks_1d, Yahoo), cut at 2026-07-01 00:00 UTC (the lockbox is not read). At 00:00 UTC of each US market day D
the 168-hour mean funding a year g; 5 slots of a stock leg and a perp leg of C / 10 each; in at g >= 20 % (liquid,
ranked by g), out at g < 0 or g < 5 % after 7 days; the stock filled at D's US close, the perp at 00:00 UTC of D + 1.
Funding on the short, 28 bps of a leg a round trip. Daily returns on C; HLP over the same days from
results/hlp_history.json. One counted trial registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from ..collect.xstocks import us_holidays
from . import director_common as dc
from .hip3_weekend_q1 import INDEX, UNIVERSE
from .hl_basis_p9 import hlp_over

NAME = "hip3_carry_r1"
PREREG = "results/hip3_carry_r1_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
STOCKS = tuple(m for m in UNIVERSE if m not in INDEX)
DEX = "xyz"
CUT_US = pit.us_of(date(2026, 7, 1))
LAST_DAY = date(2026, 6, 30)
DAY_US, HOUR_US = pit.DAY_US, pit.HOUR_US
WIN, YEAR_H = 168, 8760
G_IN, G_OUT, G_MIN_DAYS = 0.20, 0.05, 7
G_IN_BESIDE = (0.10, 0.30)
SLOTS, LEG = 5, 0.1
MIN_NOTIONAL, LIQ_DAYS = 1e6, 7
STALE_H = 2                                        # the last settlement at most 2 hours before the signal
MISMATCH = 0.25
# costs a fill in bps: perp (taker, half spread), stock (commission, half spread)
COSTS = {"judged": ((9.0, 3.0), (0.0, 2.0)),
         "perp growth mode": ((0.9, 3.0), (0.0, 2.0)),
         "spreads doubled": ((9.0, 6.0), (0.0, 4.0))}
BOOT, SEED, BLOCK = 2000, 0, 7
BAR = {"trips": 20, "pair_days": 300, "a_year": 0.08}
ACCOUNT = 150.0
TRIALS = [{"id": f"hand:{NAME}:carry", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def market_day(d: date) -> bool:
    return d.weekday() < 5 and d not in us_holidays(d.year)


def load(free: Path) -> dict:
    h = free / "hip3_1d"
    want = [f"{DEX}:{m}" for m in STOCKS]
    c = (pl.read_parquet(h / "candles.parquet", columns=["coin", "ts_us", "close", "volume"])
         .filter(pl.col("coin").is_in(want) & (pl.col("ts_us") + DAY_US <= CUT_US)).sort("coin", "ts_us"))
    perp: dict[str, dict[date, tuple[float, float]]] = {}
    for g in c.partition_by("coin"):
        perp[g["coin"][0].split(":", 1)[1]] = {pit.day_of(t): (float(x), float(x) * float(v)) for t, x, v in
                                                zip(g["ts_us"].to_list(), g["close"].to_list(), g["volume"].to_list())}
    f = (pl.read_parquet(h / "funding.parquet", columns=["coin", "ts_us", "funding_rate"])
         .filter(pl.col("coin").is_in(want) & (pl.col("ts_us") <= CUT_US) & pl.col("funding_rate").is_not_null())
         .sort("coin", "ts_us"))
    fund = {}
    for g in f.partition_by("coin"):
        ts = g["ts_us"].to_numpy().astype(np.int64)
        fund[g["coin"][0].split(":", 1)[1]] = (ts, np.concatenate([[0.0], np.cumsum(g["funding_rate"].to_numpy())]))
    hourly: dict[str, dict[int, float]] = {}
    hp = h / "hourly.parquet"
    if hp.exists():
        x = (pl.read_parquet(hp, columns=["coin", "ts_us", "close"])
             .filter(pl.col("coin").is_in(want) & (pl.col("ts_us") + HOUR_US <= CUT_US)))
        for g in x.partition_by("coin"):
            hourly[g["coin"][0].split(":", 1)[1]] = dict(zip(g["ts_us"].to_list(), g["close"].to_list()))
    s = free / "stocks_1d"
    sc = (pl.read_parquet(s / "closes.parquet", columns=["coin", "ts_us", "adjclose"])
          .filter(pl.col("ts_us") <= pit.us_of(LAST_DAY)).sort("coin", "ts_us"))
    stock = {g["coin"][0]: {pit.day_of(t): float(a) for t, a in zip(g["ts_us"].to_list(), g["adjclose"].to_list())}
             for g in sc.partition_by("coin")}
    splits: dict[str, list[str]] = {}
    sp = s / "splits.parquet"
    if sp.exists():
        for m, t in pl.read_parquet(sp, columns=["coin", "ts_us"]).iter_rows():
            splits.setdefault(m, []).append(pit.day_of(t))
    newest = max([pit.us_of(max(v)) + DAY_US for v in perp.values() if v]
                 + [int(v[0][-1]) for v in fund.values() if len(v[0])] + [0])
    return {"perp": perp, "fund": fund, "hourly": hourly, "stock": stock, "splits": splits, "max_ts": newest}


def fsum(cum: tuple, lo_us: int, hi_us: int) -> float:
    """The settlements in (lo_us, hi_us]."""
    ts, c = cum
    return float(c[np.searchsorted(ts, hi_us, "right")] - c[np.searchsorted(ts, lo_us, "right")])


def g_at(cum: tuple, t_us: int) -> float | None:
    """The mean of the last 168 settlements at or before t_us, a year; None without 168 or with a stale last one."""
    ts, c = cum
    i = int(np.searchsorted(ts, t_us, "right"))
    if i < WIN or ts[i - 1] < t_us - STALE_H * HOUR_US:
        return None
    return float((c[i] - c[i - WIN]) / WIN * YEAR_H)


def last_close(series: dict[date, float], d: date) -> float | None:
    for k in range(10):
        x = series.get(d - timedelta(days=k))
        if x is not None:
            return x
    return None


def universe(data: dict) -> tuple[list[str], dict]:
    """The markets used and the ones left out with why."""
    left = {}
    used = []
    for m in STOCKS:
        if m not in data["perp"]:
            left[m] = "no perp candles before the cut"
        elif m not in data["stock"]:
            left[m] = "no Yahoo closes"
        elif m not in data["fund"]:
            left[m] = "no funding"
        elif any(min(data["perp"][m]) <= x <= LAST_DAY for x in data["splits"].get(m, [])):
            left[m] = "split " + ", ".join(str(x) for x in data["splits"][m])
        else:
            used.append(m)
    return used, left


def signal_days(data: dict, used: list[str]) -> list[date]:
    first = None
    for m in used:
        ts = data["fund"][m][0]
        if len(ts) >= WIN:
            t = pit.day_of(int(ts[WIN - 1]) + DAY_US - 1)
            first = t if first is None else min(first, t)
    if first is None:
        return []
    out, d = [], first
    while d <= LAST_DAY:
        if market_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


# ---------------------------------------------------------------- the book

def leg_cost(costs: tuple) -> float:
    """One fill of each leg, as a fraction of a leg."""
    (pf, ph), (sf, sh) = costs
    return (pf + ph + sf + sh) / 1e4


def simulate(data: dict, used: list[str], days: list[date], g_in: float = G_IN, costs: tuple | None = None) -> dict:
    """Daily returns on C on the perp's 00:00 UTC grid and the round trips. Grid day d runs from 00:00 UTC of d to
    00:00 UTC of d + 1 and holds d's US close. A signal at 00:00 UTC of a US market day D: an exit sells the stock at
    D's close and buys the perp back at the end of grid day D, so the pair is marked over all of day D first; an entry
    buys the stock at D's close and shorts the perp at the end of grid day D, so day D carries only its costs."""
    costs = costs or COSTS["judged"]
    fill = leg_cost(costs) * LEG
    perp, fund, stock = data["perp"], data["fund"], data["stock"]
    held: dict[str, dict] = {}
    trips: list[dict] = []
    if not days:
        return {"days": [], "r": [], "trips": [], "pair_days": 0, "slot_share": 0.0}
    sigs = set(days)
    cal = [days[0] + timedelta(days=k) for k in range((LAST_DAY - days[0]).days + 1)]
    r_out, pair_days = [], 0
    for d in cal:
        r = 0.0
        lo = pit.us_of(d)
        for m, p in held.items():                                       # mark day d
            s_now, pc = last_close(stock[m], d), perp[m].get(d)
            ds = (s_now - p["s_last"]) / p["s_entry"] if s_now else 0.0
            dp = -(pc[0] - p["p_last"]) / p["p_entry"] if pc else 0.0
            f = fsum(fund[m], lo, lo + DAY_US) * p["p_last"] / p["p_entry"]
            p["s_last"] = s_now or p["s_last"]
            p["p_last"] = pc[0] if pc else p["p_last"]
            p["price"] += LEG * (ds + dp)
            p["funding"] += LEG * f
            r += LEG * (ds + dp + f)
        if d in sigs:
            last = d == days[-1]
            g = {m: g_at(fund[m], lo) for m in used}
            for m in list(held):                                        # exits first
                p, x = held[m], g.get(m)
                age = (d - p["day"]).days
                sig_out = x is not None and (x < 0 or (x < G_OUT and age >= G_MIN_DAYS))
                if last or (sig_out and stock[m].get(d) is not None and perp[m].get(d) is not None):
                    r -= fill
                    p["costs"] -= fill
                    trips.append({"market": m, "entry": str(p["day"]), "exit": str(d), "days": age, "g_in": p["g"],
                                  "g_out": x, "why": "signal" if sig_out else "end", "funding": p["funding"],
                                  "price": p["price"], "costs": p["costs"],
                                  "net": p["funding"] + p["price"] + p["costs"]})
                    pair_days += age
                    del held[m]
            if not last:                                                # then entries into the free slots
                cands = []
                for m in used:
                    x = g.get(m)
                    if m in held or x is None or x < g_in or stock[m].get(d) is None or perp[m].get(d) is None:
                        continue
                    liq = [perp[m].get(d - timedelta(days=k)) for k in range(1, LIQ_DAYS + 1)]
                    if any(v is None for v in liq) or float(np.mean([v[1] for v in liq])) < MIN_NOTIONAL:
                        continue
                    cands.append((x, m))
                for x, m in sorted(cands, reverse=True)[:SLOTS - len(held)]:
                    s0, p0 = stock[m][d], perp[m][d][0]
                    held[m] = {"day": d, "g": x, "s_entry": s0, "s_last": s0, "p_entry": p0, "p_last": p0,
                               "funding": 0.0, "price": 0.0, "costs": -fill}
                    r -= fill
        r_out.append((d, r))
    return {"days": [str(d) for d, _ in r_out], "r": [x for _, x in r_out], "trips": trips, "pair_days": pair_days,
            "slot_share": pair_days / (SLOTS * len(cal))}


def block_boot(r: np.ndarray) -> float:
    n = len(r)
    if n < BLOCK * 2:
        return float("nan")
    rng = np.random.default_rng(SEED)
    k = int(math.ceil(n / BLOCK))
    means = []
    for _ in range(BOOT):
        st = rng.integers(0, n - BLOCK + 1, k)
        means.append(float(np.concatenate([r[s:s + BLOCK] for s in st])[:n].mean()))
    return float(np.percentile(means, 5))


def stats(sim: dict) -> dict:
    r = np.array(sim["r"])
    t = sim["trips"]
    if not len(r):
        return {"trips": 0, "pair_days": 0}
    d0, d1 = date.fromisoformat(sim["days"][0]), date.fromisoformat(sim["days"][-1])
    span = (d1 - d0).days + 1
    idx = np.cumprod(1 + r)
    h = len(r) // 2
    return {"trips": len(t), "pair_days": sim["pair_days"], "slot_share": sim["slot_share"], "first": sim["days"][0],
            "last": sim["days"][-1], "a_year": float(idx[-1] ** (365.25 / span) - 1), "total": float(idx[-1] - 1),
            "boot5": block_boot(r), "halves": [float(np.prod(1 + r[:h]) - 1), float(np.prod(1 + r[h:]) - 1)],
            "max_dd": float((idx / np.maximum.accumulate(np.concatenate([[1.0], idx]))[1:] - 1).min()),
            "parts": {k: float(sum(x[k] for x in t)) for k in ("funding", "price", "costs")},
            "won": float(np.mean([x["net"] > 0 for x in t])) if t else None,
            "dsr_all": metrics.dsr(r), "dsr_hand": metrics.dsr(r, family="hand")}


def reading(s: dict, hlp: float | None) -> dict:
    rules = [("at least 20 round trips and 300 pair-days", s.get("trips", 0) >= BAR["trips"]
              and s.get("pair_days", 0) >= BAR["pair_days"]),
             ("above 8 % a year and above HLP over the same days",
              s.get("a_year", -1) > BAR["a_year"] and hlp is not None and s.get("a_year", -1) > hlp),
             ("7-day block bootstrap 5th percentile above 0", s.get("boot5", -1) > 0),
             ("both halves positive", all(v > 0 for v in s.get("halves", [-1])))]
    ok = all(v for _, v in rules)
    return {"verdict": "worth a forward paper book" if ok else "not worth it",
            "rules": [{"rule": k, "pass": v} for k, v in rules], "failed": [k for k, v in rules if not v]}


# ---------------------------------------------------------------- the checks

def mismatches(data: dict, used: list[str]) -> list[dict]:
    """Market days on which the perp's 00:00-to-00:00 return and the stock's close-to-close return differ by more
    than 25 %."""
    out = []
    for m in used:
        p, s = data["perp"][m], data["stock"][m]
        ds = sorted(s)
        for a, b in zip(ds, ds[1:]):
            if a in p and b in p:
                x = (p[b][0] / p[a][0] - 1) - (s[b] / s[a] - 1)
                if abs(x) > MISMATCH:
                    out.append({"market": m, "day": str(b), "diff": x})
    return out


def post_close(data: dict, used: list[str], trips: list[dict]) -> dict:
    """The perp's move from the US close (the hourly candle that ends at 20:00 or 21:00 UTC) to 00:00 UTC, for a
    short perp (the sign turned), where hourly closes exist."""
    def move(m: str, d: date) -> float | None:
        h = data["hourly"].get(m)
        p = data["perp"][m].get(d)
        if not h or p is None:
            return None
        hour = 20 if date(d.year, 3, 8) <= d < date(d.year, 11, 1) else 21     # DST band, near enough for a check
        x = h.get(pit.us_of(d) + (hour - 1) * HOUR_US)
        return None if not x else -(p[0] / x - 1)
    allm = [v for m in used for d in data["perp"][m] if market_day(d) and (v := move(m, d)) is not None]
    ent = [v for t in trips if (v := move(t["market"], date.fromisoformat(t["entry"]))) is not None]
    ext = [v for t in trips if (v := move(t["market"], date.fromisoformat(t["exit"]))) is not None]
    f = lambda xs: {"n": len(xs), "mean": float(np.mean(xs)) if xs else None,
                    "sd": float(np.std(xs, ddof=1)) if len(xs) > 1 else None}
    return {"all": f(allm), "entry": f(ent), "exit": f(ext)}


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None, raw_hlp: dict | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    data = load(free)
    if data["max_ts"] > CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    if raw_hlp is None:
        raw_hlp = json.loads((RESULTS / "hlp_history.json").read_text(encoding="utf-8"))["raw"]
    used, left = universe(data)
    days = signal_days(data, used)
    sim = simulate(data, used, days)
    s = stats(sim)
    hlp = hlp_over(raw_hlp, date.fromisoformat(s["first"]), date.fromisoformat(s["last"])) if "first" in s else None
    beside_g = {f"{x:.0%}": {k: stats(simulate(data, used, days, g_in=x)).get(k) for k in ("a_year", "trips")}
                for x in G_IN_BESIDE}
    beside_c = {k: {x: stats(simulate(data, used, days, costs=c)).get(x) for x in ("a_year", "trips")}
                for k, c in COSTS.items() if k != "judged"}
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "used": used, "left_out": left,
               "signal_days": len(days), "summary": s, "hlp_year": hlp, "reading": reading(s, hlp),
               "beside_threshold": beside_g, "beside_costs": beside_c, "mismatches": mismatches(data, used),
               "post_close": post_close(data, used, sim["trips"]), "trips": sim["trips"],
               "account": {"start": ACCOUNT, "in_book": ACCOUNT * 2 / 3, "end": ACCOUNT + ACCOUNT * 2 / 3 * s.get(
                   "total", 0.0)},
               "series": list(zip(sim["days"], sim["r"]))}
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    log(f"carry: {s.get('trips', 0)} round trips, {s.get('pair_days', 0)} pair-days, "
        f"{(s.get('a_year') or 0) * 100:+.1f} % a year, {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# R1: HIP-3 carry with real stocks, short xyz's stock perp and long the stock

Pre-registered in `results/hip3_carry_r1_prereg.md` (committed first). Code: `lab.experiments.hip3_carry_r1`, data
`lab.collect.hip3_1d` (xyz) and `lab.collect.stocks_1d` (Yahoo), tests `tests/test_hip3_carry_r1.py`. The tables below
the marker are generated.
"""


def _p(v, f="+.1f") -> str:
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v * 100:{f}} %"


def _b(v) -> str:
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v * 1e4:+.1f}"


def markdown(o: dict) -> str:
    s = o["summary"]
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. "
          f"{len(o['used'])} markets used, {o['signal_days']} signal days. Costs a fill: perp 9 + 3 bps, stock 0 + 2 bps "
          f"(28 bps of a leg a round trip). Returns on C (5 slots, legs of C / 10). Trials: {', '.join(o['trials'])} "
          f"(counted); pool {o['pool']:,}.\n",
          "Left out: " + ("; ".join(f"{k} ({v})" for k, v in o["left_out"].items()) or "none") + ".\n",
          "## The rule\n",
          dc.table([{"days": f"{s.get('first', 'n/a')} to {s.get('last', 'n/a')}", "round trips": s.get("trips", 0),
                     "pair-days": s.get("pair_days", 0), "slots filled": _p(s.get("slot_share"), ".0f"),
                     "a year": _p(s.get("a_year")), "HLP": _p(o["hlp_year"]), "boot 5 % (bps a day)": _b(s.get("boot5")),
                     "halves": " / ".join(_p(h) for h in s.get("halves", [])), "max DD": _p(s.get("max_dd")),
                     "verdict": o["reading"]["verdict"]}],
                   ["days", "round trips", "pair-days", "slots filled", "a year", "HLP", "boot 5 % (bps a day)",
                    "halves", "max DD", "verdict"]),
          "\nThe sums over round trips on C, the trips won, the views beside (a year / round trips) and the DSR:\n",
          dc.table([{"funding": _p(s.get("parts", {}).get("funding"), "+.2f"),
                     "price": _p(s.get("parts", {}).get("price"), "+.2f"),
                     "costs": _p(s.get("parts", {}).get("costs"), "+.2f"), "won": _p(s.get("won"), ".0f"),
                     **{f"in at {k}": f"{_p(v.get('a_year'))} / {v.get('trips')}" for k, v in o["beside_threshold"].items()},
                     **{k: f"{_p(v.get('a_year'))} / {v.get('trips')}" for k, v in o["beside_costs"].items()},
                     "DSR all / hand": f"{s.get('dsr_all', 0):.3f} / {s.get('dsr_hand', 0):.3f}"}],
                   ["funding", "price", "costs", "won"] + [f"in at {k}" for k in o["beside_threshold"]]
                   + list(o["beside_costs"]) + ["DSR all / hand"])]
    pc = o["post_close"]
    md.append("\nThe short perp's move from the US close to 00:00 UTC (hourly closes, from 2026-05-15 only), in bps of "
              "the leg: " + "; ".join(f"{k} {_b(v['mean'])} (sd {_b(v['sd'])}, n {v['n']})" for k, v in pc.items())
              + f". Market days with the perp's and the stock's returns more than 25 % apart: {len(o['mismatches'])}"
              + (" (" + ", ".join(f"{x['market']} {x['day']}" for x in o["mismatches"][:10]) + ")"
                 if o["mismatches"] else "") + ".")
    a = o["account"]
    md.append(f"\nA {a['start']:.0f} USD account with {a['in_book']:.0f} USD in the book (legs of 10 USD): "
              f"{a['end']:.2f} USD at the end.")
    md.append("\nThe round trips (on C, bps):\n")
    md.append(dc.table([{"market": t["market"], "entry": t["entry"], "exit": t["exit"], "days": t["days"],
                         "g in": _p(t["g_in"], ".0f"), "g out": _p(t["g_out"], ".0f"), "why": t["why"],
                         "funding": _b(t["funding"]), "price": _b(t["price"]), "costs": _b(t["costs"]),
                         "net": _b(t["net"])} for t in o["trips"]],
                       ["market", "entry", "exit", "days", "g in", "g out", "why", "funding", "price", "costs", "net"])
              if o["trips"] else "none")
    r = o["reading"]
    md.append("\n## Reading\n")
    md.append(f"- **carry: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
        return 0
    o = run("--no-register" not in argv)
    out.write_text(json.dumps(o, indent=1, default=str), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
