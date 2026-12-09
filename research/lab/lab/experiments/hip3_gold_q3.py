"""Q3: gold against gold on Hyperliquid, PAXG's perp against xyz:GOLD.

Pre-registered in results/hip3_gold_q3_prereg.md; results in results/hip3_gold_q3.md and .json.

    PYTHIA_FREE=<lake with hl_perps_1d, hip3_1d and perps_all> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hip3_gold_q3 [--no-register]
    python -m lab.experiments.hip3_gold_q3 --report      results/hip3_gold_q3.md again from the .json

Reads PAXG's daily candles (<free>/hl_perps_1d) and funding (<free>/perps_all/hyperliquid/funding/PAXG.parquet), and
xyz:GOLD's daily candles and funding (<free>/hip3_1d), cut at 2026-07-01 00:00 UTC (the lockbox is not read). A pair
of equal notional N = C / 2 at 1x on each dex, on the days both have a candle: zspread (the log ratio 2 sd from its
30-day mean, out at 0.5 sd, a turned sign or 10 days) and carry (the 168-hour mean funding gap at least 10 % a year,
out under 2 % or a turned sign after 7 days). Funding on both legs, 37 bps of N a round trip. Daily returns on C;
HLP over the same days from results/hlp_history.json. Two counted trials registered before any number. No account,
key, order or book.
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
from . import director_common as dc
from .hl_basis_p9 import hlp_over

NAME = "hip3_gold_q3"
PREREG = "results/hip3_gold_q3_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
PAXG, GOLD = "PAXG", "xyz:GOLD"
CUT_US = pit.us_of(date(2026, 7, 1))
LAST_DAY = date(2026, 6, 30)
DAY_US, HOUR_US = pit.DAY_US, pit.HOUR_US
# costs a fill in bps: (taker, half spread) per leg; judged and beside
COSTS = {"judged": {PAXG: (4.5, 2.0), GOLD: (9.0, 3.0)},
         "gold growth mode": {PAXG: (4.5, 2.0), GOLD: (0.9, 3.0)},
         "spreads doubled": {PAXG: (4.5, 4.0), GOLD: (9.0, 6.0)}}
Z_WIN, Z_IN, Z_OUT, Z_DAYS = 30, 2.0, 0.5, 10
G_HOURS, G_IN, G_OUT, G_MIN_DAYS = 168, 0.10, 0.02, 7
YEAR_H = 8760
BOOT, SEED, BLOCK = 2000, 0, 7
BAR = {"zspread": ("trips", 10), "carry": ("days_held", 60), "a_year": 0.08}
RULES = ("zspread", "carry")
TRIALS = [{"id": f"hand:{NAME}:{k}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for k in RULES]


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def _closes(p: Path, coin: str) -> dict[date, float]:
    df = (pl.read_parquet(p, columns=["coin", "ts_us", "close"])
          .filter((pl.col("coin") == coin) & (pl.col("ts_us") + DAY_US <= CUT_US)).sort("ts_us"))
    return {pit.day_of(t): float(c) for t, c in zip(df["ts_us"].to_list(), df["close"].to_list())}


def _funding(p: Path, coin: str | None) -> dict[int, float]:
    """Settlements at or before the cut, keyed by their hour."""
    df = pl.read_parquet(p, columns=(["coin"] if coin else []) + ["ts_us", "funding_rate"])
    if coin:
        df = df.filter(pl.col("coin") == coin)
    df = df.filter((pl.col("ts_us") <= CUT_US) & pl.col("funding_rate").is_not_null()).sort("ts_us")
    return {int(t) - int(t) % HOUR_US: float(f) for t, f in zip(df["ts_us"].to_list(), df["funding_rate"].to_list())}


def load(free: Path) -> dict:
    px = {PAXG: _closes(free / "hl_perps_1d" / "candles.parquet", PAXG),
          GOLD: _closes(free / "hip3_1d" / "candles.parquet", GOLD)}
    fund = {PAXG: _funding(free / "perps_all" / "hyperliquid" / "funding" / f"{PAXG}.parquet", None),
            GOLD: _funding(free / "hip3_1d" / "funding.parquet", GOLD)}
    days = sorted(set(px[PAXG]) & set(px[GOLD]))
    newest = max([pit.us_of(max(v)) + DAY_US for v in px.values() if v] + [max(v) for v in fund.values() if v] + [0])
    cum = {k: (np.array(sorted(v), dtype=np.int64), np.concatenate([[0.0], np.cumsum([v[t] for t in sorted(v)])]))
           for k, v in fund.items()}
    return {"px": px, "fund": fund, "cum": cum, "days": [d for d in days if d <= LAST_DAY], "max_ts": newest}


def fsum(cum: tuple, lo_us: int, hi_us: int) -> float:
    """The settlements in (lo_us, hi_us], from the sorted hours and their running sum."""
    ts, c = cum
    return float(c[np.searchsorted(ts, hi_us, "right")] - c[np.searchsorted(ts, lo_us, "right")])


def close_us(d: date) -> int:
    return pit.us_of(d) + DAY_US


# ---------------------------------------------------------------- the signals

def zscores(data: dict) -> dict[date, float]:
    """z of the log ratio at each common day's close against the 30 previous common days."""
    days = data["days"]
    s = np.array([math.log(data["px"][PAXG][d] / data["px"][GOLD][d]) for d in days])
    out = {}
    for i in range(Z_WIN, len(days)):
        w = s[i - Z_WIN:i]
        sd = float(w.std(ddof=1))
        if sd > 0:
            out[days[i]] = float((s[i] - w.mean()) / sd)
    return out


def gaps(data: dict) -> dict[date, float]:
    """The 168-hour mean of PAXG's rate minus xyz:GOLD's, a year, at each common day's close with all 168 hours of
    both."""
    fp, fg = data["fund"][PAXG], data["fund"][GOLD]
    out = {}
    for d in data["days"]:
        hi = close_us(d)
        hrs = [hi - k * HOUR_US for k in range(G_HOURS)]
        if all(h in fp and h in fg for h in hrs):
            out[d] = float(np.mean([fp[h] - fg[h] for h in hrs]) * YEAR_H)
    return out


# ---------------------------------------------------------------- the book

def trade_cost(costs: dict) -> float:
    """One side of the pair (both legs filled once), as a fraction of N."""
    return sum(f + h for f, h in costs.values()) / 1e4


def simulate(data: dict, rule: str, sig: dict[date, float], costs: dict | None = None) -> dict:
    """Daily returns on C over the rule's days and its round trips. dir +1: long PAXG, short xyz:GOLD."""
    costs = costs or COSTS["judged"]
    one = trade_cost(costs)
    days = [d for d in data["days"] if d >= min(sig)] if sig else []
    px, fund = data["px"], data["cum"]
    rets, trips, held_days = [], [], 0
    pos = None                                              # {"dir", "day", "sign", "px", "fund", "cost"}
    last_exit = None
    for i, d in enumerate(days):
        r = 0.0
        if pos is not None and i > 0:
            p = days[i - 1]
            lp = px[PAXG][d] / px[PAXG][p] - 1
            lg = px[GOLD][d] / px[GOLD][p] - 1
            f = -pos["dir"] * fsum(fund[PAXG], close_us(p), close_us(d)) + pos["dir"] * fsum(fund[GOLD], close_us(p),
                                                                                             close_us(d))
            price = pos["dir"] * (lp - lg)
            r += 0.5 * (price + f)
            pos["px"] += 0.5 * price
            pos["fund"] += 0.5 * f
            held_days += (d - p).days
        x = sig.get(d)
        if pos is not None:
            age = (d - pos["day"]).days
            if rule == "zspread":
                out = x is not None and (abs(x) <= Z_OUT or np.sign(x) != pos["sign"]) or age >= Z_DAYS
            else:
                out = age >= G_MIN_DAYS and x is not None and (abs(x) < G_OUT or np.sign(x) != pos["sign"])
            if out or d == days[-1]:
                r -= 0.5 * one
                pos["cost"] -= 0.5 * one
                why = "end" if not out else ("time" if rule == "zspread" and age >= Z_DAYS else "signal")
                trips.append({"entry": str(pos["day"]), "exit": str(d), "days": age, "dir": pos["dir"], "why": why,
                              "price": pos["px"], "funding": pos["fund"], "costs": pos["cost"],
                              "net": pos["px"] + pos["fund"] + pos["cost"], "weekday": pos["day"].weekday()})
                pos, last_exit = None, d
        elif x is not None and d != last_exit and d != days[-1]:
            enter = abs(x) >= (Z_IN if rule == "zspread" else G_IN)
            if enter:
                sg = float(np.sign(x))
                pos = {"dir": -int(sg), "day": d, "sign": sg, "px": 0.0, "fund": 0.0, "cost": -0.5 * one}
                r -= 0.5 * one
        rets.append((d, r))
    return {"days": [str(d) for d, _ in rets], "r": [r for _, r in rets], "trips": trips, "days_held": held_days}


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
    if not len(r):
        return {"trips": 0, "days_held": 0}
    d0, d1 = date.fromisoformat(sim["days"][0]), date.fromisoformat(sim["days"][-1])
    span = max((d1 - d0).days + 1, 1)
    idx = np.cumprod(1 + r)
    h = len(r) // 2
    t = sim["trips"]
    return {"trips": len(t), "days_held": sim["days_held"], "first": sim["days"][0], "last": sim["days"][-1],
            "a_year": float(idx[-1] ** (365.25 / span) - 1), "total": float(idx[-1] - 1), "boot5": block_boot(r),
            "halves": [float(np.prod(1 + r[:h]) - 1), float(np.prod(1 + r[h:]) - 1)],
            "max_dd": float((idx / np.maximum.accumulate(np.concatenate([[1.0], idx]))[1:] - 1).min()),
            "parts": {k: float(sum(x[k] for x in t)) for k in ("price", "funding", "costs")},
            "won": float(np.mean([x["net"] > 0 for x in t])) if t else None,
            "weekend_share": float(sum(x["net"] for x in t if x["weekday"] in (5, 6, 0)) / sum(x["net"] for x in t))
            if t and sum(x["net"] for x in t) != 0 else None,
            "dsr_all": metrics.dsr(r), "dsr_hand": metrics.dsr(r, family="hand")}


def reading(rule: str, s: dict, hlp: float | None) -> dict:
    key, n = BAR[rule]
    rules = [(f"at least {n} {'round trips' if key == 'trips' else 'days held'}", s.get(key, 0) >= n),
             ("above 8 % a year and above HLP over the same days",
              s.get("a_year", -1) > BAR["a_year"] and hlp is not None and s.get("a_year", -1) > hlp),
             ("7-day block bootstrap 5th percentile above 0", s.get("boot5", -1) > 0),
             ("both halves positive", all(v > 0 for v in s.get("halves", [-1])))]
    ok = all(v for _, v in rules)
    return {"verdict": "worth a forward paper book" if ok else "not worth it",
            "rules": [{"rule": k, "pass": v} for k, v in rules], "failed": [k for k, v in rules if not v]}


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
    sigs = {"zspread": zscores(data), "carry": gaps(data)}
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "common_days": len(data["days"]),
               "first_common": str(data["days"][0]) if data["days"] else None,
               "funding_hours": {k: len(v) for k, v in data["fund"].items()}, "rules": {}}
    for rule in RULES:
        sim = simulate(data, rule, sigs[rule])
        s = stats(sim)
        hlp = hlp_over(raw_hlp, date.fromisoformat(s["first"]), date.fromisoformat(s["last"])) if "first" in s else None
        beside = {k: {x: stats(simulate(data, rule, sigs[rule], c)).get(x) for x in ("a_year", "trips")}
                  for k, c in COSTS.items() if k != "judged"}
        o["rules"][rule] = {"summary": s, "hlp_year": hlp, "reading": reading(rule, s, hlp), "beside": beside,
                            "signal_days": len(sigs[rule]), "trips": sim["trips"], "series": list(zip(sim["days"],
                                                                                                    sim["r"]))}
        log(f"{rule}: {s.get('trips', 0)} round trips, {s.get('days_held', 0)} days held, "
            f"{(s.get('a_year') or 0) * 100:+.1f} % a year, {o['rules'][rule]['reading']['verdict']}")
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# Q3: gold against gold on Hyperliquid, PAXG's perp against xyz:GOLD

Pre-registered in `results/hip3_gold_q3_prereg.md` (committed first). Code: `lab.experiments.hip3_gold_q3`, data
`lab.collect.hl_perps_1d` (PAXG) and `lab.collect.hip3_1d` (xyz:GOLD), tests `tests/test_hip3_gold_q3.py`. The tables
below the marker are generated.
"""


def _p(v, f="+.1f") -> str:
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v * 100:{f}} %"


def _b(v) -> str:
    return "n/a" if v is None else f"{v * 1e4:+.0f}"


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. {o['common_days']} "
          f"days with both candles from {o['first_common']}; funding hours PAXG {o['funding_hours'][PAXG]:,}, "
          f"xyz:GOLD {o['funding_hours'][GOLD]:,}. Costs a fill: PAXG 4.5 + 2 bps, xyz:GOLD 9 + 3 bps (37 bps of a leg a "
          f"round trip). Returns on C, both legs at 1x. Trials: {', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n",
          "## Rules\n"]
    rows = []
    for k, x in o["rules"].items():
        s = x["summary"]
        rows.append({"rule": k, "days": f"{s.get('first', 'n/a')} to {s.get('last', 'n/a')}",
                     "round trips": s.get("trips", 0), "days held": s.get("days_held", 0),
                     "a year": _p(s.get("a_year")), "HLP": _p(x["hlp_year"]), "boot 5 % (a day)": _b(s.get("boot5")),
                     "halves": " / ".join(_p(h) for h in s.get("halves", [])), "max DD": _p(s.get("max_dd")),
                     "verdict": x["reading"]["verdict"]})
    md.append(dc.table(rows, ["rule", "days", "round trips", "days held", "a year", "HLP", "boot 5 % (a day)",
                              "halves", "max DD", "verdict"]))
    md.append("\nThe sum over round trips on C (price, funding, costs), the trips won, the share of the net from pairs "
              "entered on a Saturday, Sunday or Monday, the costs beside (a year) and the DSR:\n")
    md.append(dc.table([{"rule": k, "price": _p(s.get("parts", {}).get("price"), "+.2f"),
                         "funding": _p(s.get("parts", {}).get("funding"), "+.2f"),
                         "costs": _p(s.get("parts", {}).get("costs"), "+.2f"),
                         "won": _p(s.get("won"), ".0f"), "weekend entries": _p(s.get("weekend_share"), ".0f"),
                         **{c: _p(v.get("a_year")) for c, v in x["beside"].items()},
                         "DSR all / hand": f"{s.get('dsr_all', 0):.3f} / {s.get('dsr_hand', 0):.3f}"}
                        for k, x in o["rules"].items() for s in [x["summary"]]],
                       ["rule", "price", "funding", "costs", "won", "weekend entries"]
                       + [c for c in COSTS if c != "judged"] + ["DSR all / hand"]))
    for k, x in o["rules"].items():
        md.append(f"\n{k}'s round trips (on C):\n")
        md.append(dc.table([{"entry": t["entry"], "exit": t["exit"], "days": t["days"],
                             "side": "long PAXG" if t["dir"] > 0 else "short PAXG", "why": t["why"],
                             "price": _b(t["price"]), "funding": _b(t["funding"]), "costs": _b(t["costs"]),
                             "net bps": _b(t["net"])} for t in x["trips"]],
                           ["entry", "exit", "days", "side", "why", "price", "funding", "costs", "net bps"])
                  if x["trips"] else "none")
    md.append("\n## Reading\n")
    for k, x in o["rules"].items():
        r = x["reading"]
        md.append(f"- **{k}: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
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
