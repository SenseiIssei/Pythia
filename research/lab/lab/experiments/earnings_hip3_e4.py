"""E4: the earnings announcement premium at HIP-3 costs (results/earnings_hip3_e4_prereg.md).

earnings_premium's events and windows (lab.experiments.survey_equities, used unchanged), one trade per event: long
the name, short SPY (standing in for xyz:SP500) for the same dollars from the open of E - e to the open of E + x.
Costs: the HIP-3 taker fee of today's listing (4.5 bps x 2, x deployerFeeScale, growth mode cut 90 %) plus a 3 bps
half spread on each side of both legs, 10 % a year funding on the long (5 % reported). Registers its 7 trials before
the numbers. Writes results/earnings_hip3_e4.md and .json. Reads no key, trades nothing.

  python -m lab.experiments.earnings_hip3_e4
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

from . import survey_equities as se

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/earnings_hip3_e4_prereg.md"
API = "https://api.hyperliquid.xyz/info"

# the pre-registered numbers
BASE_TAKER_BPS = 4.5
HIP3_MULT = 2.0
GROWTH_CUT = 0.90
HALF_SPREAD_BPS = 3.0
FUNDING = 0.10
FUNDING_LOW = 0.05
HEDGE = "xyz:SP500"
VARIANTS = [(5, 1, False), (5, 3, False), (2, 1, False), (2, 3, False), (5, 1, True), (5, 3, True)]
MAIN = (5, 1, True)
OOS = np.datetime64("2016-01-01")
HALF = np.datetime64("2021-01-01")
SEL = (np.datetime64("2005-01-01"), OOS)
MIN_NET_BPS, MIN_T = 20.0, 2.0


def vname(v: tuple[int, int, bool]) -> str:
    return f"e{v[0]}_x{v[1]}" + ("_vol" if v[2] else "")


TRIALS = [{"id": f"hand:earnings_hip3_e4:{vname(v)}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for v in VARIANTS] + [{"id": "hand:earnings_hip3_e4:full", "family": "hand", "n": 1, "sharpe": None,
                                 "source": PREREG}]


def fee_bps(u: dict) -> float:
    scale = float(u.get("deployerFeeScale") or 1.0)
    cut = GROWTH_CUT if u.get("growthMode") == "enabled" else 0.0
    return BASE_TAKER_BPS * HIP3_MULT * scale * (1 - cut)


def post(body: dict):
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def listing(poster=post, pause: float = 1.1) -> dict[str, dict]:
    """Every market listed and not delisted on a HIP-3 dex: full name -> {fee_bps, growth, scale}."""
    out = {}
    for d in [x["name"] for x in poster({"type": "perpDexs"}) if isinstance(x, dict) and x.get("name")]:
        time.sleep(pause)
        for u in (poster({"type": "meta", "dex": d}) or {}).get("universe") or []:
            if u.get("isDelisted"):
                continue
            out[u["name"]] = {"fee_bps": fee_bps(u), "growth": u.get("growthMode"), "scale": u.get("deployerFeeScale")}
    return out


def ticker_fees(lst: dict[str, dict]) -> dict[str, float]:
    """Ticker (after `dex:`) -> the lowest fee among its listings."""
    out: dict[str, float] = {}
    for full, m in lst.items():
        t = full.split(":", 1)[1] if ":" in full else full
        out[t] = min(out.get(t, math.inf), m["fee_bps"])
    return out


def events(ctx, v: tuple[int, int, bool], ev, vscore, cands) -> list[dict]:
    """One row per event the variant trades: column, entry and exit session, name and SPY return, calendar days."""
    S = ctx.S
    e, x, vf = v
    R = S.r_oo()
    med = None
    if vf:
        with np.errstate(invalid="ignore"):
            med = np.nanmedian(np.where(ctx.ok, vscore, np.nan), axis=1)
    out = []
    for j, iE, t in cands[e]:
        if vf:
            s = vscore[t, j]
            if not (np.isfinite(s) and np.isfinite(med[t]) and s >= med[t]):
                continue
        a, b = iE - e, min(iE + x, S.T)
        if a >= S.T or b <= a:
            continue
        rn, rs = R[a:b, j], ctx.spy[a:b]
        if not (np.isfinite(rn).all() and np.isfinite(rs).all()):
            continue
        end = S.dates[b] if b < S.T else S.dates[S.T - 1] + np.timedelta64(1, "D")
        out.append({"j": int(j), "a": int(a), "day": S.dates[a], "name": float(np.prod(1 + rn) - 1),
                    "spy": float(np.prod(1 + rs) - 1), "days": int((end - S.dates[a]).astype(int))})
    return out


def net(ev: list[dict], names: list[str], fees: dict[str, float], hedge_fee: float, full_fee: float,
        funding: float = FUNDING, cost_mult: float = 1.0) -> np.ndarray:
    out = []
    for r in ev:
        side_name = fees.get(names[r["j"]], full_fee) + HALF_SPREAD_BPS
        side_hedge = hedge_fee + HALF_SPREAD_BPS
        trade = cost_mult * 2 * (side_name + side_hedge) / 1e4
        out.append(r["name"] - r["spy"] - trade - funding * r["days"] / 365)
    return np.array(out)


def summary(x: np.ndarray, days: np.ndarray) -> dict:
    n = len(x)
    if n == 0:
        return {"events": 0}
    sd = float(x.std(ddof=1)) if n > 1 else math.nan
    yrs = max((days.max() - days.min()).astype(int) / 365.25, 1e-9) if n > 1 else math.nan
    return {"events": n, "net_bps": float(x.mean() * 1e4), "t": float(x.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0
            else None, "win": float((x > 0).mean()), "worst_bps": float(x.min() * 1e4), "per_year": n / yrs}


def judge_variant(ev: list[dict], names, fees, hedge_fee, full_fee, last_day) -> dict:
    days = np.array([r["day"] for r in ev], dtype="datetime64[D]")
    x = net(ev, names, fees, hedge_fee, full_fee)
    gross = np.array([r["name"] - r["spy"] for r in ev])
    x2 = net(ev, names, fees, hedge_fee, full_fee, cost_mult=2.0)
    x5 = net(ev, names, fees, hedge_fee, full_fee, funding=FUNDING_LOW)
    oos = days >= OOS
    h1, h2 = oos & (days < HALF), days >= HALF
    l3 = days >= last_day - np.timedelta64(1096, "D")
    sel = (days >= SEL[0]) & (days < SEL[1])
    s = summary(x[oos], days[oos])
    rules = [
        {"rule": f"mean net per event above {MIN_NET_BPS:g} bps", "value": s.get("net_bps"),
         "pass": s.get("net_bps") is not None and s["net_bps"] > MIN_NET_BPS},
        {"rule": f"t above {MIN_T:g}", "value": s.get("t"), "pass": s.get("t") is not None and s["t"] > MIN_T},
        {"rule": "both halves positive", "value": [summary(x[h1], days[h1]).get("net_bps"),
                                                   summary(x[h2], days[h2]).get("net_bps")],
         "pass": bool(h1.any() and h2.any() and x[h1].mean() > 0 and x[h2].mean() > 0)},
        {"rule": "positive with trading costs doubled", "value": float(x2[oos].mean() * 1e4) if oos.any() else None,
         "pass": bool(oos.any() and x2[oos].mean() > 0)}]
    years = {}
    for y in sorted({int(str(d)[:4]) for d in days[oos]}):
        m = oos & (days >= np.datetime64(f"{y}-01-01")) & (days < np.datetime64(f"{y + 1}-01-01"))
        years[y] = {"events": int(m.sum()), "net_bps": float(x[m].mean() * 1e4)}
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "oos": s,
            "oos_gross_bps": float(gross[oos].mean() * 1e4) if oos.any() else None,
            "oos_funding5_bps": float(x5[oos].mean() * 1e4) if oos.any() else None,
            "last3y": summary(x[l3], days[l3]), "sel_2005_15": summary(x[sel], days[sel]), "years": years}


def run(ctx=None, lst: dict | None = None) -> dict:
    ctx = ctx or se.load_ctx()
    lst = lst if lst is not None else listing()
    fees = ticker_fees(lst)
    hedge_fee = lst.get(HEDGE, {}).get("fee_bps", BASE_TAKER_BPS * HIP3_MULT)
    full_fee = BASE_TAKER_BPS * HIP3_MULT
    names = list(ctx.S.names)
    listed = {j for j, n in enumerate(names) if n in fees}
    ev = se.ep_events(ctx)
    vscore = se.ep_volume_score(ctx, ev)
    cands = {e: se.ep_candidates(ctx, ev, e) for e in (5, 2)}
    last_day = ctx.S.dates[-1]
    out = {"listed_markets": len(lst), "panel_names_listed": sorted(names[j] for j in listed),
           "hedge_fee_bps": hedge_fee, "variants": {}}
    for v in VARIANTS:
        allev = events(ctx, v, ev, vscore, cands)
        main = [r for r in allev if r["j"] in listed]
        out["variants"][vname(v)] = judge_variant(main, names, fees, hedge_fee, full_fee, last_day)
        if v == MAIN:
            out["full"] = judge_variant(allev, names, {}, hedge_fee, full_fee, last_day)
    out["pass"] = out["variants"][vname(MAIN)]["pass"]
    out["main"] = vname(MAIN)
    out["data_to"] = str(last_day)
    return out


def _n(x, f="{:+.1f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(r: dict) -> str:
    m = r["variants"][r["main"]]
    o = ["# E4: the earnings announcement premium at HIP-3 costs", "",
         f"Pre-registration: `{PREREG}`. Panel to {r['data_to']}; {r['listed_markets']} HIP-3 markets listed at the "
         f"run, {len(r['panel_names_listed'])} panel names among them (today's listing for past years: look-ahead in "
         f"the universe). Hedge fee {r['hedge_fee_bps']:.2f} bps. 7 trials.", "",
         f"**Verdict: {'pass' if r['pass'] else 'fail'}** (main variant `{r['main']}`, the old selection window's pick)",
         "", "| rule | value | pass |", "|---|---|---|"]
    for x in m["rules"]:
        v = x["value"]
        vs = " / ".join(_n(y) for y in v) if isinstance(v, list) else _n(v, "{:+.2f}" if "t above" in x["rule"]
                                                                            else "{:+.1f}")
        o.append(f"| {x['rule']} | {vs} | {'yes' if x['pass'] else 'no'} |")
    o += ["", "Out of sample from 2016, per event, bps:", "",
          "| variant | events | per year | gross (name - SPY) | net | net at 5 % funding | t | win | worst | last 3 y "
          "| 2005-15 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    rows = list(r["variants"].items()) + [("full universe, main variant", r["full"])]
    for k, v in rows:
        s = v["oos"]
        o.append(f"| {k} | {s.get('events', 0)} | {_n(s.get('per_year'), '{:.0f}')} | {_n(v['oos_gross_bps'])} | "
                 f"{_n(s.get('net_bps'))} | {_n(v['oos_funding5_bps'])} | {_n(s.get('t'), '{:+.2f}')} | "
                 f"{_n(s.get('win'), '{:.0%}')} | {_n(s.get('worst_bps'), '{:+.0f}')} | "
                 f"{_n(v['last3y'].get('net_bps'))} | {_n(v['sel_2005_15'].get('net_bps'))} |")
    o += ["", "Main variant by year (net bps, events):", "",
          " ".join(f"{y}: {_n(d['net_bps'])} ({d['events']})" for y, d in m["years"].items()), "",
          "Events overlap in earnings season, so the t across events overstates the evidence. Capacity (two events at "
          "a time) is not modelled. SPY stands in for the SP500 perp; its funding is not credited.", ""]
    return "\n".join(o)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics
    metrics.register(TRIALS)                                   # before any number
    r = run()
    (RESULTS / "earnings_hip3_e4.json").write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
    (RESULTS / "earnings_hip3_e4.md").write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
