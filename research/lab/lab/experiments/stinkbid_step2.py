"""SB2: step 2 of the readiness ladder for S1's stink bids, and the band of F1 and C1 (results/stinkbid_step2_prereg.md).

Reuses lab.experiments.stinkbid_s1 on its own cut (minutes open before 2026-12-01) and checks first that the rerun
equals results/stinkbid_s1.json. Then, over S1's judged years 2022-12 to 2026-11: one bar late (bids set at the close
one minute later, filled from the minute after it) and on time, both at the costs of their era (Binance spot's base
fees before 2023-05-12, Hyperliquid's base tier after, by the day of each leg); the DSR per fill over R5's whole
registry and the hand family, clustered by UTC day (fill_dsr, which the ladder calls every day on the stored fills);
PBO not measurable (the nine cells are one book); T1's leak check of the rule (lab.leak.checks.stinkbid). The bands:
the 90 USD book's daily returns on time, F1 at S1's 9 bps and C1 per fee schedule, bootstrapped in blocks of 7 days
(lab.paper.forward_report's bootstrap) over 30, 60 and 90 days with the fills and net bps a fill of the same draws.
Writes results/stinkbid_step2.json (the ladder and the forward report read it) and the generated part of
results/stinkbid_step2.md. Registers its five trials before any judged number. Reads no key, trades nothing.

  python -m lab.experiments.stinkbid_step2              run on <PYTHIA_DATA>/hist/binance_spot/klines_1m
  python -m lab.experiments.stinkbid_step2 --hist DIR   the 1 minute archive somewhere else
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_s1 as s1

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/stinkbid_step2_prereg.md"
STUDY = "SB2"
CUT = s1.VALID[1]                                   # S1's last judged minute: nothing later is read
DAY_US = 24 * s1.HOUR_US
MARK = "<!-- generated below by lab.experiments.stinkbid_step2; edit above this line only -->"

# Costs of their era (maker, taker) by the UTC day of a leg: Binance spot's base tier (VIP 0, no BNB discount; the
# lab's taker pit_universe_t5.SPOT_FEE) before Hyperliquid's first funding day the lab holds (hl_funding_t11.FIRST),
# then Hyperliquid's perps base tier: T11's takers (HL_FEES, switch dates assumed to the quarter) and today's tier 0
# maker throughout (read 2026-12-01, results/maker_c2_prereg.md; no dated maker before, a proxy). Plus S1's 3 bps.
HL_FROM = s1._us("2023-05-12")
BN_MAKER, BN_TAKER = 0.0010, 0.0010
HL_MAKER = 0.00015
HL_TAKER = ((s1._us("2024-01-01"), 0.00025), (s1._us("2025-05-01"), 0.00035), (None, 0.00045))   # until (excl.)
ADVERSE = 0.0003
ERA_PROXY = ("Binance spot 10 / 10 bps maker / taker to 2023-05-11, Hyperliquid's base tier after (taker 2.5, 3.5, "
             "4.5 bps, switch dates assumed to the quarter; maker 1.5 bps throughout, today's tier 0 as a proxy), plus "
             "S1's 3 bps adverse selection")

BLOCK_DAYS = 7
HORIZONS = (30, 60, 90)
FAMILY = "hand"
PBO_WHY = ("not measurable: S1's nine coin and level cells are not variants, the book holds all nine at once, one "
           "trial judged once on the pooled grid; no cell was picked over another, and the cells are too sparse to "
           "rank")
C1_BOOK = "stinkbid_cb"


def trials(sharpes: dict[str, float | None]) -> list[dict]:
    """The five trials (results/stinkbid_step2_prereg.md) with their in-sample Sharpes."""
    ids = ["hand:sb2:late", "hand:sb2:era"] + [f"hand:sb2:band:c1:{s}" for s in c1_schedules()]
    return [{"id": i, "family": FAMILY, "n": 1, "sharpe": sharpes.get(i), "source": PREREG} for i in ids]


def c1_schedules() -> dict[str, tuple[float, float]]:
    from ..paper.stinkbid_cb import SCHEDULES
    return SCHEDULES


# ---------------------------------------------------------------- the cases

def maker(t_us: int) -> float:
    return BN_MAKER if t_us < HL_FROM else HL_MAKER


def taker(t_us: int) -> float:
    if t_us < HL_FROM:
        return BN_TAKER
    for until, fee in HL_TAKER:
        if until is None or t_us < until:
            return fee
    return HL_TAKER[-1][1]


def era_cost(f: dict) -> float:
    """A round trip at the era's costs: the maker fee of the fill's day in, the taker fee of the exit's day out (also
    on a take profit, as S1), S1's adverse selection."""
    return maker(f["fill_t"]) + taker(f["exit_t"]) + ADVERSE


def hours_late(m: dict) -> dict:
    """s1.hours one bar late: the reference close is the last minute opening before H + 1 minute (the hour's first
    minute when it is there, else as S1 within the hour before) and the bid fills only from the minute opening at
    H + 1 minute to the hour's end. "first" is that first minute that may fill, as s1.simulate reads it."""
    t = m["t"]
    key = t - t % s1.HOUR_US
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    end = np.r_[first[1:], len(t)]
    start = key[first]
    a = np.minimum(np.searchsorted(t, start + s1.MIN_US), end)
    ref = np.full(len(first), np.nan)
    ok = a > 0
    prev = a[ok] - 1
    near = t[prev] >= start[ok] + s1.MIN_US - s1.HOUR_US
    ref[np.flatnonzero(ok)[near]] = m["c"][prev[near]]
    low = np.where(t - key < s1.MIN_US, np.inf, m["l"])       # the minute the bid is set in cannot fill it
    return {"start": start, "first": a, "end": end, "ref": ref, "low": np.minimum.reduceat(low, first)}


def run_case(ms: dict[str, dict], late: bool) -> list[dict]:
    """Every fill of S1's grid, on time or one bar late, net at the era's costs."""
    fills = []
    for c, m in ms.items():
        hr = hours_late(m) if late else s1.hours(m)
        for d in s1.LEVELS:
            fills += [{"coin": c, **f} for f in s1.simulate(m, d, hr, 0.0)]
    fills = sorted(fills, key=lambda f: f["fill_t"])
    return [{**f, "net": f["gross"] - era_cost(f)} for f in fills]


def with_cost(fills: list[dict], cost) -> list[dict]:
    return [{**f, "net": f["gross"] - cost(f)} for f in fills]


def c1_cost(schedule: str):
    from ..paper import stinkbid_cb as cb
    return lambda f: cb.cost(f["how"], schedule)


# ---------------------------------------------------------------- the book by day

def daily(fills: list[dict], ms: dict[str, dict], lo: int, hi: int, cash: float = s1.CASH) -> dict:
    """s1.book's equity on a daily grid (each UTC midnight from lo to hi): the returns between the marks, and per
    day the fills (by fill minute) and their net sum. Fills from lo to before hi."""
    fl = [f for f in fills if lo <= f["fill_t"] < hi]
    grid = np.arange(lo, hi + 1, DAY_US, dtype=np.int64)
    eq = np.full(len(grid), cash)
    if fl:
        done = np.array(sorted(f["exit_t"] + s1.MIN_US for f in fl))
        pnl = np.array([s1.ORDER_USD * f["net"] for f in sorted(fl, key=lambda f: f["exit_t"])])
        eq += np.r_[0.0, np.cumsum(pnl)][np.searchsorted(done, grid, side="right")]
        px = {c: s1.marks(m, grid) for c, m in ms.items()}
        for f in fl:
            a = np.searchsorted(grid, f["fill_t"] + s1.MIN_US)
            b = np.searchsorted(grid, f["exit_t"] + s1.MIN_US)
            if b > a:
                eq[a:b] += s1.ORDER_USD * (px[f["coin"]][a:b] / f["entry"] - 1)
    n = len(grid) - 1
    k = np.array([(f["fill_t"] - lo) // DAY_US for f in fl], dtype=int)
    return {"equity": eq, "returns": eq[1:] / eq[:-1] - 1,
            "fills": np.bincount(k, minlength=n).astype(float) if fl else np.zeros(n),
            "net": np.bincount(k, weights=[f["net"] for f in fl], minlength=n) if fl else np.zeros(n)}


def sharpe(r: np.ndarray) -> float | None:
    r = np.asarray(r, dtype=float)
    sd = float(r.std(ddof=1)) if len(r) > 1 else 0.0
    return float(r.mean() / sd * math.sqrt(365)) if sd > 1e-12 else None


def summary(fills: list[dict], ms: dict[str, dict]) -> dict:
    """A case over the judged days: CAGR, Sharpe and drawdown of the 90 USD book by day, fills and net bps a fill,
    by S1's years."""
    lo, hi = s1.VALID
    d = daily(fills, ms, lo, hi)
    eq, days = d["equity"], (hi - lo) / DAY_US
    st = s1.stats([f for f in fills if lo <= f["fill_t"] < hi])
    return {"cagr": float((eq[-1] / eq[0]) ** (365 / days) - 1), "sharpe": sharpe(d["returns"]),
            "max_dd": float((1 - eq / np.maximum.accumulate(eq)).max()), "end_usd": float(eq[-1]),
            "fills": st["fills"], "net_bps": st["net_bps"], "t": st["t"],
            "by_year": {name: s1.stats([f for f in fills if a <= f["fill_t"] < b])["net_bps"]
                        for name, a, b in s1.YEARS}}


def in_sample(fills: list[dict], ms: dict[str, dict]) -> float | None:
    """The annual Sharpe of the book's daily returns over S1's before period (the registry's in-sample Sharpe)."""
    lo = min(int(m["t"][0]) for m in ms.values()) // DAY_US * DAY_US
    return sharpe(daily(fills, ms, lo, s1.VALID[0])["returns"])


# ---------------------------------------------------------------- the DSR per fill

def _uday(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def fill_dsr(series: list, n_trials: int, var_day: float, span_days: float) -> dict:
    """The DSR per fill of [(UTC day, net return), ...] as the ladder's pump.fun rules (ladder.pf_record): the Sharpe
    per fill, skew and kurtosis, deflated on the effective fills clustered by UTC day (pumpfun_rt.factory.by_day)
    against n_trials, the per-day noise variance var_day put on the fill's clock (span_days / effective fills)."""
    from ..metrics import deflated_sharpe, expected_max_sharpe
    from ..pumpfun_rt import factory as F
    x = np.array([float(v) for _, v in series], dtype=float)
    n = len(x)
    out = {"dsr": 0.0, "fills": n, "n_eff": 0.0, "days_traded": 0, "sharpe": None, "sr0": None, "n_trials": n_trials}
    if n < 2:
        return out
    days = sorted({str(d) for d, _ in series})
    idx = {d: i for i, d in enumerate(days)}
    r = F.by_day(x, np.array([idx[str(d)] for d, _ in series], dtype=int), len(days))
    sd = float(x.std(ddof=1))
    if sd <= 0 or r["n_eff"] < 2:
        return {**out, "n_eff": r["n_eff"], "days_traded": r["days_traded"]}
    s = float(x.mean() / sd)
    sk, ku = float(((x - x.mean()) ** 3).mean() / sd ** 3), float(((x - x.mean()) ** 4).mean() / sd ** 4)
    var = var_day * span_days / r["n_eff"]
    try:
        v = deflated_sharpe(s, r["n_eff"], n_trials, var, sk, ku)
    except ValueError:
        v = 0.0
    return {**out, "dsr": float(v), "n_eff": r["n_eff"], "days_traded": r["days_traded"], "sharpe": s,
            "skew": sk, "kurt": ku, "var_fill": var, "sr0": expected_max_sharpe(var, n_trials)}


def dsr_pair(series: list, pool: dict, span_days: float, family: str = FAMILY) -> dict:
    """fill_dsr over all of a metrics.trial_pool() and over the family."""
    fam = pool["families"].get(family) or {"n_trials": 0, "var": pool["var"]}
    return {"all": fill_dsr(series, pool["n_trials"], pool["var"], span_days),
            "family": fill_dsr(series, fam["n_trials"], fam["var"], span_days)}


# ---------------------------------------------------------------- the bands

def band(book: str, fills: list[dict], ms: dict[str, dict], source: str) -> dict:
    """The band series (the book's daily returns over the judged days, on time) and per horizon the forward report's
    bootstrap in blocks of BLOCK_DAYS with the fills and the net bps a fill of the same draws."""
    from ..paper import forward_report as fr
    d = daily(fills, ms, s1.VALID[0], s1.VALID[1])
    r, nf, nn = d["returns"], d["fills"], d["net"]
    hz = {}
    for h in HORIZONS:
        b = fr.bootstrap_band(r, h, block_days=BLOCK_DAYS)
        idx, w = fr.block_draws(len(r), h, block_days=BLOCK_DAYS)
        f = (nf[idx] * w).sum(1)
        ns = (nn[idx] * w).sum(1)
        ok = f > 0
        bps = ns[ok] / f[ok] * 1e4

        def q(x):
            return {"low": float(np.quantile(x, fr.BAND[0])), "median": float(np.median(x)),
                    "high": float(np.quantile(x, fr.BAND[1]))} if len(x) else None
        hz[str(h)] = {**b, "equity_usd": {"low": s1.CASH * (1 + b["low_pct"] / 100),
                                          "median": s1.CASH * (1 + b["median_pct"] / 100),
                                          "high": s1.CASH * (1 + b["high_pct"] / 100)},
                      "fills": q(f), "net_bps": q(bps), "no_fill_share": float(1 - ok.mean())}
    eq = d["equity"]
    return {"book": book, "source": source, "first": _uday(s1.VALID[0]), "last": _uday(s1.VALID[1] - DAY_US),
            "period_days": 1, "block_days": BLOCK_DAYS, "returns": [float(x) for x in r],
            "fills": [int(x) for x in nf], "net": [float(x) for x in nn],
            "max_dd_pct": float((1 - eq / np.maximum.accumulate(eq)).max() * 100), "horizons": hz}


# ---------------------------------------------------------------- the study

def study(ms: dict[str, dict], ref: Path, register=None, pool_fn=None, leak=None) -> dict:
    """Everything of the json. register(trials) is called before any judged number; pool_fn() then gives R5's pool
    (metrics.trial_pool), leak() T1's check of the rule (or None)."""
    from . import stinkbid_x17 as x17
    on9 = s1.run_all(ms)
    rep = x17.reproduces(on9, ms, ref)
    if not (rep["result"] and rep["fills"]):
        return {"study": STUDY, "check": rep, "stopped": "the rerun does not equal results/stinkbid_s1.json"}
    late, era = run_case(ms, True), run_case(ms, False)
    c1 = {s: with_cost(on9, c1_cost(s)) for s in c1_schedules()}
    sharpes = {"hand:sb2:late": in_sample(late, ms), "hand:sb2:era": in_sample(era, ms)}
    sharpes |= {f"hand:sb2:band:c1:{s}": in_sample(f, ms) for s, f in c1.items()}
    tr = trials(sharpes)
    if register is not None:
        register(tr)                                            # before any judged number
    la, er = summary(late, ms), summary(era, ms)
    span = (s1.VALID[1] - s1.VALID[0]) / DAY_US
    series = [[_uday(f["fill_t"]), float(f["net"])] for f in late if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]]
    pool = pool_fn() if pool_fn is not None else None
    dsr = dsr_pair(series, pool, span) if pool else None
    lk = leak() if leak is not None else None
    rows = [{"id": "leak", "pass": bool(lk and lk.get("ok")),
             "value": "not run" if lk is None else lk.get("why") or ("pass" if lk.get("ok") else "leak")},
            {"id": "late", "pass": la["cagr"] > 0, "value": la["cagr"]},
            {"id": "era", "pass": er["cagr"] > 0, "value": er["cagr"]},
            {"id": "dsr_all", "pass": bool(dsr and dsr["all"]["dsr"] >= 0.95), "value": dsr and dsr["all"]["dsr"]},
            {"id": "dsr_family", "pass": bool(dsr and dsr["family"]["dsr"] >= 0.95),
             "value": dsr and dsr["family"]["dsr"]},
            {"id": "pbo", "pass": False, "value": PBO_WHY}]
    first, last = _uday(s1.VALID[0]), _uday(s1.VALID[1] - DAY_US)
    book = {"study": STUDY, "first": first, "last": last, "family": FAMILY,
            "late": {**la, "case": "one bar late, era costs"}, "era": {**er, "proxy": ERA_PROXY},
            "dsr": dsr, "pbo": {"value": None, "why": PBO_WHY, "families": {}},
            "oos_fills": series, "span_days": span, "leak": lk}
    src = "SB2: S1's rule on Binance spot minutes, on time, judged years 2022-12 to 2026-11"
    bands = {"stinkbid": band("stinkbid", on9, ms, f"{src}, F1's 9 bps a round trip")}
    for s, f in c1.items():
        bands[f"{C1_BOOK}:{s}"] = band(C1_BOOK, f, ms, f"{src}, C1's {s} fees")
    on_bps = s1.stats([f for f in on9 if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]])["net_bps"]
    return {"study": STUDY, "prereg": PREREG, "check": rep, "trials": tr, "cut": _uday(CUT),
            "pool": None if pool is None else {"n_trials": pool["n_trials"], "var": pool["var"],
                                                FAMILY: pool["families"].get(FAMILY, {}).get("n_trials")},
            "fees": {"hl_from": _uday(HL_FROM), "binance": [BN_MAKER, BN_TAKER], "hl_maker": HL_MAKER,
                     "hl_taker": [[None if u is None else _uday(u), v] for u, v in HL_TAKER], "adverse": ADVERSE},
            "on_time_9bps": {"net_bps": on_bps, **summary(on9, ms)},
            "result": {"pass": all(r["pass"] for r in rows), "rows": rows},
            "books": {"stinkbid": book}, "bands": bands}


# ---------------------------------------------------------------- the page

def _pc(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f} %"


def _f(x, f="{:.2f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict, now: str) -> str:
    out = [MARK, "", f"Generated {now}. S1's rule on Binance spot 1 minute candles of BTC, ETH, SOL, minutes open "
           f"before {j.get('cut', _uday(CUT))}; judged fills 2022-12-01 to 2026-11-30.", ""]
    c = j["check"]
    out += [f"Check (on time at 9 bps against results/stinkbid_s1.json): result {'equal' if c.get('result') else 'NOT equal'}, "
            f"fills {'equal' if c.get('fills') else 'NOT equal'} ({c.get('fills_n')} of {c.get('fills_ref')}).", ""]
    if j.get("stopped"):
        return "\n".join(out + [f"**Stopped: {j['stopped']}.** No trial registered, no number computed.", ""])
    b = j["books"]["stinkbid"]
    la, er, d, p = b["late"], b["era"], b["dsr"] or {}, j["pool"] or {}
    out += [f"5 trials in R5's registry (hand, with their in-sample Sharpes over S1's before period, before any judged "
            f"number); pool {p.get('n_trials') or 0:,} (hand {p.get(FAMILY) or 0:,}).", "",
            f"**Step 2: {'passed' if j['result']['pass'] else 'failed'}.**", "",
            "## Step 2, one row per requirement", "", "| requirement | result | number |", "|---|---|---|"]
    lk = b.get("leak") or {}
    da, df = d.get("all") or {}, d.get("family") or {}

    def dtxt(x, what):
        return (f"{x.get('dsr', 0):.3f} per fill over {x.get('n_trials') or 0:,} {what}, Sharpe per fill "
                f"{_f(x.get('sharpe'), '{:.3f}')} against the bar {_f(x.get('sr0'), '{:.3f}')}, "
                f"{x.get('n_eff', 0):.0f} effective fills of {x.get('fills', 0)} on {x.get('days_traded', 0)} days")
    res = {r["id"]: r["pass"] for r in j["result"]["rows"]}
    yn = lambda k: "pass" if res[k] else "fail"  # noqa: E731
    out += [f"| leak check passed (T1) | {yn('leak')} | {lk.get('why') or 'not run'} (this run; the ladder reads T1's "
            "weekly row `stinkbid`) |",
            f"| one bar late still positive | {yn('late')} | late CAGR {_pc(la['cagr'])} a year, Sharpe "
            f"{_f(la['sharpe'])}, {la['fills']} fills at {_f(la['net_bps'], '{:+.1f}')} bps net, drawdown "
            f"{_pc(la['max_dd'])} |",
            f"| costs of their era | {yn('era')} | on time at the era's costs CAGR {_pc(er['cagr'])}, Sharpe "
            f"{_f(er['sharpe'])}, {er['fills']} fills at {_f(er['net_bps'], '{:+.1f}')} bps net; {ERA_PROXY} |",
            f"| DSR over R5 >= 0.95 | {yn('dsr_all')} | {dtxt(da, 'trials')} |",
            f"| DSR over its family >= 0.95 | {yn('dsr_family')} | {dtxt(df, 'hand trials')} |",
            f"| PBO < 0.2 | fail | {PBO_WHY} |", ""]
    o = j["on_time_9bps"]
    out += ["## The cases (judged years, 90 USD book by day)", "",
            "| case | fills | net bps a fill | CAGR | Sharpe | max DD | end USD | " + " | ".join(
                n.split(" ")[0] for n, _, _ in s1.YEARS) + " |",
            "|---|---|---|---|---|---|---|" + "---|" * len(s1.YEARS)]
    for name, x in (("one bar late, era costs (tested)", la), ("on time, era costs", er),
                    ("on time, S1's 9 bps (S1 itself, F1's band)", o)):
        out.append(f"| {name} | {x['fills']} | {_f(x['net_bps'], '{:+.1f}')} | {_pc(x['cagr'])} | {_f(x['sharpe'])} "
                   f"| {_pc(x['max_dd'])} | {x['end_usd']:.2f} | "
                   + " | ".join(_f(v, "{:+.1f}") for v in x["by_year"].values()) + " |")
    out += ["", "Years in net bps a fill. Fees: Binance spot 10 / 10 bps to 2023-05-11, Hyperliquid's taker "
            + ", ".join(f"{v * 1e4:.1f} bps" + (f" to {u}" if u else " after") for u, v in j["fees"]["hl_taker"])
            + f", maker {j['fees']['hl_maker'] * 1e4:.1f} bps, plus {j['fees']['adverse'] * 1e4:.0f} bps adverse "
            "selection a round trip.", "",
            "## The bands (on time, judged years, 7 day blocks, 4,000 draws, 5 % to 95 %)", "",
            "| book | days | equity USD of 90 | worst dip (95 %) | fills | net bps a fill |", "|---|---|---|---|---|---|"]
    for k, bd in j["bands"].items():
        for h, x in bd["horizons"].items():
            e, fl, nb = x["equity_usd"], x["fills"] or {}, x["net_bps"] or {}
            out.append(f"| {k} | {h} | {e['low']:.2f} / {e['median']:.2f} / {e['high']:.2f} | {x['dd_p95_pct']:.1f} % "
                       f"| {_f(fl.get('low'), '{:.0f}')} / {_f(fl.get('median'), '{:.0f}')} / "
                       f"{_f(fl.get('high'), '{:.0f}')} | {_f(nb.get('low'), '{:+.0f}')} / "
                       f"{_f(nb.get('median'), '{:+.0f}')} / {_f(nb.get('high'), '{:+.0f}')} |")
    out += ["", "Low / median / high. Fills a month: the 30 day rows. The forward report holds F1 against `stinkbid` "
            "and C1 against the band of the schedule its latest.json names default.", ""]
    return "\n".join(out)


def write_md(j: dict, now: str, path: Path | None = None) -> None:
    p = path or RESULTS / "stinkbid_step2.md"
    head = p.read_text(encoding="utf-8").split(MARK)[0] if p.exists() else \
        "# SB2: step 2 of the readiness ladder for S1's stink bids, and the band of F1 and C1\n\n"
    p.write_text(head + markdown(j, now), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data, metrics
    from ..leak import checks, reason
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    ms = s1.load_all(hist, until=CUT)

    def leak():
        r = checks.stinkbid()
        return {"ok": r["ok"], "why": reason(r), "cuts": r["cuts"], "runs": r["runs"]}
    j = study(ms, RESULTS / "stinkbid_s1.json", register=metrics.register, pool_fn=metrics.trial_pool, leak=leak)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    j["generated"] = now
    (RESULTS / "stinkbid_step2.json").write_text(json.dumps(j, indent=1, default=float))
    write_md(j, now)
    print(markdown(j, now))
    return 0 if not j.get("stopped") else 1


if __name__ == "__main__":
    sys.exit(main())
