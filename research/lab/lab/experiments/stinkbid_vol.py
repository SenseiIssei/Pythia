"""S1's stink bids at a distance that follows the coin's recent volatility (results/stinkbid_vol_prereg.md).

Rebuilds the judged fills of S1 (346) and X17 (4,261) and stops unless they equal the stored ones, then runs two rules
on the 20 coins' Binance spot minutes before 2026-07-01: the fixed 4, 7 and 10 %, and k1, k2 and k3 times the standard
deviation of the coin's last 168 hourly returns, never closer than 1.5 %. Fills, target, time exit, one position per
coin and level and 9 bps are lab.experiments.stinkbid_s1's own code. The multiples come from the median sigma before
2022-12 and lie in results/stinkbid_vol_k.json, committed before the run. One trial, registered before the numbers.
Reads no key, trades nothing.

    python -m lab.experiments.stinkbid_vol --k            the multiples, no fill counted
    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkbid_vol [--hist DIR]     the one run
    python -m lab.experiments.stinkbid_vol --report       results/stinkbid_vol.md again from the .json
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_capital as cap
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17
from .director_common import write_results

NAME = "stinkbid_vol"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIAL = {"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
HOUR_US, DAY_US = s1.HOUR_US, 24 * s1.HOUR_US

# the pre-registered numbers
COINS = cap.COINS
LEVELS = s1.LEVELS                               # the new rule's levels keep the names of the fixed ones they scale
SIGMA_HOURS = 168
FLOOR = 0.015
LO, END = s1.VALID[0], s1._us("2026-07-01")      # judged; the new rule reads no minute from END on
PARTS = s1.YEARS[:3] + [("last part 2025-12 to 2026-06", s1.YEARS[3][1], END)]
CASH = s1.ORDER_USD * cap.SLOTS
MIN_NET_BPS, MAX_DD, COIN_SHARE, DAYS_X = 40.0, 0.15, 0.60, 1.5
CASCADE_DAY = s1._us("2025-10-10")
CHECK_HOURS = 5
FIELDS = ("coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "gross", "dist")


# ---------------------------------------------------------------- sigma and the distances

def sigma(m: dict, start: np.ndarray) -> np.ndarray:
    """Per full hour in start: the std of the 168 hourly log returns up to it, closes of the last minute before each
    full hour (x17.vol_at with 7 days, not annualised); nan with less history."""
    t0 = int(m["t"][0])
    g0 = t0 - t0 % HOUR_US + HOUR_US
    grid = np.arange(g0, int(m["t"][-1]) + HOUR_US + 1, HOUR_US, dtype=np.int64)
    out = np.full(len(start), np.nan)
    if len(grid) <= SIGMA_HOURS:
        return out
    lr = np.diff(np.log(s1.marks(m, grid)))
    c1, c2 = np.r_[0.0, np.cumsum(lr)], np.r_[0.0, np.cumsum(lr * lr)]
    k = (np.asarray(start) - g0) // HOUR_US
    ok = (k >= SIGMA_HOURS) & (k < len(grid))
    k = k[ok]
    a1, a2 = c1[k] - c1[k - SIGMA_HOURS], c2[k] - c2[k - SIGMA_HOURS]
    out[ok] = np.sqrt(np.maximum(a2 - a1 * a1 / SIGMA_HOURS, 0.0) / (SIGMA_HOURS - 1))
    return out


def multiples(sig: list[np.ndarray]) -> dict:
    """k1 to k3 from the coin-hours before the judged window, pooled."""
    x = np.concatenate(sig)
    med = float(np.median(x))
    return {"coin_hours": len(x), "coins": sum(len(a) > 0 for a in sig), "median_sigma": med,
            "k": [d / med for d in LEVELS]}


def early(hr: dict, sig: np.ndarray) -> np.ndarray:
    """The sigmas the multiples come from: hours before 2022-12-01 with a reference close and a sigma."""
    return sig[(hr["start"] < LO) & np.isfinite(hr["ref"]) & np.isfinite(sig)]


def cut(m: dict, until: int) -> dict:
    n = int(np.searchsorted(m["t"], until))
    return {k: v[:n] for k, v in m.items()}


def scaled(m: dict, hr: dict, sig: np.ndarray, ks: list[float]) -> list[dict]:
    """The new rule's fills of one coin: S1's simulate with one distance per hour (nan: no bid)."""
    out = []
    for name, k in zip(LEVELS, ks):
        d = np.maximum(k * sig, FLOOR)                           # nan stays nan
        for f in s1.simulate(m, d, hr):
            i = int(np.searchsorted(hr["start"], f["fill_t"], side="right")) - 1
            out.append({**f, "level": name, "dist": float(d[i])})
    return out


def leak_free(m: dict, hr: dict, sig: np.ndarray) -> bool:
    """Sigma at five hours with a sigma, spread over the coin's life, again from the minutes before the hour alone."""
    at = np.flatnonzero(np.isfinite(sig))
    if not len(at):
        return True
    for i in at[np.linspace(0, len(at) - 1, CHECK_HOURS).astype(int)]:
        h = hr["start"][i]
        if sigma(cut(m, h), np.array([h]))[0] != sig[i]:
            return False
    return True


# ---------------------------------------------------------------- the judgement

def at_cost(fills: list[dict], cost: float) -> list[dict]:
    return [{**f, "net": f["gross"] - cost} for f in fills]


def fill_days(fills: list[dict]) -> int:
    return len({f["fill_t"] // DAY_US for f in fills})


def describe(fills: list[dict], ms: dict[str, dict]) -> dict:
    """One rule at the cost its fills carry: pooled, by part, coin and level, the book, the days with a fill."""
    parts = [{"part": n, **s1.stats([f for f in fills if a <= f["fill_t"] < b])} for n, a, b in PARTS]
    coins = {c: s1.stats([f for f in fills if f["coin"] == c]) for c in COINS}
    levels = {}
    for d in LEVELS:
        x = [f for f in fills if f["level"] == d]
        dist = np.array([f["dist"] for f in x])
        levels[f"{d:.0%}"] = {**s1.stats(x), "dist": float(np.median(dist)) if len(x) else None,
                              "floor": float(np.mean(dist == FLOOR)) if len(x) else None}
    return {"pooled": s1.stats(fills), "parts": parts, "coins": coins, "levels": levels,
            "positive": sum(s["fills"] > 0 and s["pnl_usd"] > 0 for s in coins.values()),
            "book": s1.book(fills, ms, LO, END, CASH), "days": fill_days(fills)}


def judge(new: dict, fixed_days: int) -> dict:
    """The five conditions on describe()'s numbers."""
    net, dd, n = new["pooled"]["net_bps"], new["book"]["dd"], len(COINS)
    good = sum(p["fills"] > 0 and p["pnl_usd"] > 0 for p in new["parts"])
    x = new["days"] / fixed_days if fixed_days else None
    rules = [
        {"rule": f"mean net a fill above {MIN_NET_BPS:.0f} bps", "value": s1._n(net),
         "pass": net is not None and net > MIN_NET_BPS},
        {"rule": "net above 0 in each full year and in the last part", "value": f"{good} of {len(PARTS)}",
         "pass": good == len(PARTS)},
        {"rule": f"book drawdown under {MAX_DD:.0%}", "value": f"{dd:.1%}", "pass": dd < MAX_DD},
        {"rule": f"at least {COIN_SHARE:.0%} of the coins positive", "value": f"{new['positive']} of {n}",
         "pass": new["positive"] >= COIN_SHARE * n},
        {"rule": f"at least {DAYS_X} times the fixed levels' days with a fill",
         "value": f"{new['days']} against {fixed_days} ({s1._n(x, '{:.2f}')}x)",
         "pass": x is not None and new["days"] >= DAYS_X * fixed_days}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules}


def t8_days(fills: list[dict]) -> dict:
    """T8's fixed sample for a rule: the summed net per UTC day of the window, days without a fill as 0."""
    from ..paper import power
    n_days = (END - LO) // DAY_US
    x, n = np.zeros(n_days), np.zeros(n_days)
    for f in fills:
        i = (f["fill_t"] - LO) // DAY_US
        x[i] += f["net"]
        n[i] += 1
    v = power.fills_val(x, n, NAME)
    if v is None or v["mean"] <= 0:
        return {"days": None, "sharpe": None if v is None else v["mean"] / v["sd"] * 365 ** 0.5,
                "fills_a_day": float(n.mean())}
    return {"days": float(power.fill_rhos(v)[0]), "sharpe": v["mean"] / v["sd"] * 365 ** 0.5,
            "fills_a_day": v["fills_a_day"]}


def cascade(fills: list[dict]) -> dict | None:
    """The deepest unbroken run of open positions that touches 2025-10-10 (None: not among the rule's 20 deepest)."""
    for r in cap.concurrency(fills, (END - LO) // s1.MIN_US, lo=LO)["worst"]:
        a = s1._us(r["start"])
        if a < CASCADE_DAY + DAY_US and a + r["minutes"] * s1.MIN_US > CASCADE_DAY:
            return r
    return None


# ---------------------------------------------------------------- the runs

def find_k(hist: Path) -> dict:
    """The multiples, from minutes before 2022-12-01 alone; no fill is looked for."""
    sig = []
    for c in COINS:
        m = s1.load(c, hist, LO)
        if len(m["t"]):
            hr = s1.hours(m)
            sig.append(early(hr, sigma(m, hr["start"])))
    return multiples(sig)


def run(hist: Path, kfile: Path = RESULTS / f"{NAME}_k.json") -> dict:
    from .. import metrics
    stored = json.loads(kfile.read_text(encoding="utf-8"))
    raw, fixed, sig, ms, hrs = [], [], {}, {}, {}
    for c in COINS:
        m = s1.load(c, hist, s1.VALID[1])
        raw += [f for f in s1.run_all({c: m}) if f["fill_t"] >= LO]
        m = cut(m, END)
        hr = s1.hours(m)
        sig[c], hrs[c], ms[c] = sigma(m, hr["start"]), hr, m
        if not leak_free(m, hr, sig[c]):
            raise SystemExit(f"{NAME}: {c}'s sigma changes without the later minutes, no number computed")
    check = {k: cap.same_as_stored(raw, RESULTS / f"{k}.json", cs) for k, cs in (("stinkbid_s1", s1.COINS),
                                                                                ("stinkbid_x17", x17.COINS))}
    if not all(v["equal"] and v["fills"] == cap.EXPECT[k] for k, v in check.items()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    again = multiples([early(hrs[c], sig[c]) for c in COINS])
    if again != {k: stored[k] for k in again}:
        raise SystemExit(f"{NAME}: the multiples are not the committed ones, no number computed: {again}")
    metrics.register([TRIAL])                                    # before any number
    new, no_sigma = [], 0
    for c in COINS:
        m, hr = ms[c], hrs[c]
        a = [{"coin": c, **f, "dist": f["level"]} for d in LEVELS for f in s1.simulate(m, d, hr) if f["fill_t"] >= LO]
        no_sigma += sum(not np.isfinite(sig[c][np.searchsorted(hr["start"], f["fill_t"], side="right") - 1]) for f in a)
        b = [{"coin": c, **f} for f in scaled(m, hr, sig[c], again["k"]) if f["fill_t"] >= LO]
        for x in (a, b):
            cap.paths(m, x, LO)
        fixed, new = fixed + a, new + b
        j = max(int(np.searchsorted(m["t"], LO)) - 1, 0)
        ms[c] = {"t": m["t"][j:].copy(), "c": m["c"][j:].copy()}  # what the book marks with
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIAL["id"],
           "pool": metrics.trial_pool()["n_trials"], "check": check, "multiples": again, "fixed_no_sigma": no_sigma,
           "rules": {}}
    for name, fs in (("fixed", fixed), ("scaled", new)):
        fs.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
        out["rules"][name] = {"9": describe(fs, ms), "20": describe(at_cost(fs, x17.COST_THIN), ms),
                              "t8": t8_days(fs), "cascade": cascade(fs)}
    out["verdict"] = judge(out["rules"]["scaled"]["9"], out["rules"]["fixed"]["9"]["days"])
    out["thin"] = judge(out["rules"]["scaled"]["20"], out["rules"]["fixed"]["20"]["days"])
    out["fields"], out["fills"] = list(FIELDS), [[f[k] for k in FIELDS] for f in new]
    return out


# ---------------------------------------------------------------- the results file

HEAD = f"""# Stink bids at levels that follow each coin's volatility

Pre-registered in `{PREREG}` (committed first), the multiples in `results/{NAME}_k.json` (committed before the run).
Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _row(name: str, s: dict) -> list:
    n = s1._n
    return [name, f"{s['fills']:,}", n(s["net_bps"], "{:+.1f}"), n(s["pnl_usd"], "{:+.2f}"), n(s["tp_share"], "{:.0%}"),
            n(s["worst_bps"], "{:,.0f}"), n(s["t"], "{:.2f}")]


def markdown(o: dict) -> str:
    n, fx, sc, k = s1._n, o["rules"]["fixed"], o["rules"]["scaled"], o["multiples"]
    cols = ["fills", "net bps a fill", "net USD", "take profit", "worst bps", "t"]
    two = [("fixed", fx), ("scaled", sc)]
    out = [f"Generated {o['generated']}. Binance spot 1 minute candles of 20 coins, minutes before 2026-07-01 only; "
           "judged fills 2022-12-01 to 2026-06-30, 10 USD an order, 9 bps a round trip. t counts every fill as its "
           f"own, so it flatters both rules. One trial, `{o['trial']}`; pool {o['pool']:,}.", "",
           f"**Verdict: {'PASS' if o['verdict']['pass'] else 'FAIL'}**", ""]
    out += cap._tab(["condition", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"]
                                                     for r in o["verdict"]["rules"]])
    out += ["", "Check: rebuilt judged fills equal to the stored ones in every field, "
            + " and ".join(f"{v['fills']:,} of {v['stored']:,} ({s})" for s, v in o["check"].items()) + ".", "",
            f"Multiples: median sigma {k['median_sigma']:.4%} an hour over {k['coin_hours']:,} coin-hours of "
            f"{k['coins']} coins before 2022-12-01, so k = {', '.join(f'{x:.3f}' for x in k['k'])}. "
            f"{o['fixed_no_sigma']} fills of the fixed levels fell in hours without a sigma (a coin's first 7 days).", "",
            "## Both rules by part (judged)", ""]
    out += cap._tab(["rule, part"] + cols,
                    [_row(f"{name}, {p['part']}", p) for name, r in two for p in r["9"]["parts"]]
                    + [_row(f"{name}, pooled", r["9"]["pooled"]) for name, r in two])
    out += ["", "## The rest side by side (9 bps, and 20 bps unjudged)", ""]
    rows = []
    for name, r in two:
        for c in ("9", "20"):
            d = r[c]
            rows.append([f"{name}, {c} bps", n(d["pooled"]["net_bps"], "{:+.1f}"),
                         f"{d['days']:,} of {(END - LO) // DAY_US:,}", f"{d['positive']} of {len(COINS)}",
                         f"{d['book']['dd']:.1%} ({d['book']['dd_at']})", f"{d['book']['end_equity']:,.2f}"])
    out += cap._tab(["rule", "net bps a fill", "days with a fill", "coins positive", "book drawdown",
                     f"end of {CASH:.0f} USD"], rows)
    thin = "; ".join(f"{r['rule']}: {r['value']}, {'yes' if r['pass'] else 'no'}" for r in o["thin"]["rules"])
    out += ["", f"The conditions read at 20 bps: {'all hold' if o['thin']['pass'] else 'not all hold'} ({thin}).",
            "", "## Levels (unjudged, 9 bps)", ""]
    out += cap._tab(["rule, level"] + cols + ["median distance", "on the floor"],
                    [_row(f"{name}, {lv}", s) + [n(s["dist"], "{:.2%}"), n(s["floor"], "{:.0%}")]
                     for name, r in two for lv, s in r["9"]["levels"].items()])
    out += ["", "## Coins (unjudged, 9 bps)", ""]
    out += cap._tab(["coin", "fixed fills", "fixed net bps", "scaled fills", "scaled net bps", "scaled net USD"],
                    [[c, f"{fx['9']['coins'][c]['fills']:,}", n(fx["9"]["coins"][c]["net_bps"], "{:+.1f}"),
                      f"{s['fills']:,}", n(s["net_bps"], "{:+.1f}"), f"{s['pnl_usd']:+.2f}"]
                     for c, s in sc["9"]["coins"].items()])
    out += ["", "## T8's fixed sample (unjudged)", ""]
    out += cap._tab(["rule", "days needed", "Sharpe of the day's sum", "fills a day"],
                    [[name, n(r["t8"]["days"], "{:,.0f}") if r["t8"]["days"] else "never (net not above 0)",
                      n(r["t8"]["sharpe"], "{:.2f}"), f"{r['t8']['fills_a_day']:.2f}"] for name, r in two])
    out += ["", "## The deepest cascade of 2025-10-10 (unjudged, 10 USD an order, at the minute's lows)", ""]
    rows = []
    for name, r in two:
        x = r["cascade"]
        rows.append([name] + ([x["start"], f"{x['minutes']:,}", x["fills"], x["coins"], x["most"],
                               f"{x['depth_usd']:,.2f}", f"{x['net_usd']:,.2f}"] if x else
                              ["not among the 20 deepest"] + [""] * 6))
    out += cap._tab(["rule", "start UTC", "minutes", "fills", "coins", "most open at once", "depth USD",
                     "net USD at the end"], rows)
    out += ["", "## What follows", "",
            ("Pass: a separate paper book is proposed to the owner; no money, F1, F2 and C1 unchanged."
             if o["verdict"]["pass"] else "Fail: the idea ends here. No second scale, window or floor, no level or "
             "coin picked; F1, F2 and C1 unchanged."), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    hist = (Path(argv[argv.index("--hist") + 1]) if "--hist" in argv
            else data.ROOT / "hist" / "binance_spot" / "klines_1m")
    out = RESULTS / f"{NAME}.json"
    if "--k" in argv:
        k = find_k(hist)
        (RESULTS / f"{NAME}_k.json").write_text(json.dumps(k, indent=1) + "\n", encoding="utf-8")
        print(k)
        return 0
    if "--report" not in argv:
        o = run(hist)
        fills = o.pop("fills")                                   # one fill a line keeps the file small and readable
        rows = ",\n".join(json.dumps(f, separators=(",", ":"), default=float) for f in fills)
        out.write_text(json.dumps(o, indent=1, default=float)[:-2] + ',\n "fills": [\n' + rows + "\n]}\n",
                       encoding="utf-8")
    write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    sys.exit(main())
