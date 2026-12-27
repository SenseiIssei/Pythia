"""S1's stink bids with a cap: no bid rests while 20 or more of the 60 slots are open (results/stinkbid_cap_prereg.md).

Simulates S1's rule on the 20 coins of S1 and X17 from the 1 minute bars, all coins together in time order. With the cap off
it must give S1's 346 and X17's 4,261 stored fills and stinkbid_capital's six stored accounts, else the run stops; then
lab.leak on the capped rule's decisions. Both rules on the minutes before 2026-07-01 through stinkbid_capital's margin
account at 1x, 2x and 3x, 9 and 20 bps, the 20 deepest cascades with and without the cap, five bars at 20 bps. One trial,
registered before the numbers; no other cap. Reads no key, trades nothing.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkbid_cap     the one run
    python -m lab.experiments.stinkbid_cap --report       results/stinkbid_cap.md again from the .json
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_capital as k
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17
from .director_common import write_results
from .stinkbid_exit_depth import apart, plain
from .stinkbid_vol import cut

NAME = "stinkbid_cap"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIAL = {"id": f"hand:{NAME}:20", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
MIN_US, HOUR_US = s1.MIN_US, s1.HOUR_US

# the pre-registered numbers
CAP = 20                                         # of k.SLOTS = 60
LO, END = s1.VALID[0], s1._us("2026-07-01")      # judged; the capped rule reads no minute from END on
PART_DAYS = 327
PARTS = [(LO + i * PART_DAYS * k.DAY_MIN * MIN_US, LO + (i + 1) * PART_DAYS * k.DAY_MIN * MIN_US) for i in range(4)]
JUDGED = "20"
MAX_DD, MAX_LESS, MIN_PARTS = 0.45, 5.0, 3
LIMIT_NEW = 1943.4519021545207                   # results/stinkbid_exit_depth.json, limits.new
LEAK = (s1._us("2025-09-20"), s1._us("2025-10-15"))
LEAK_PULLS = 3


# ---------------------------------------------------------------- the rule

def touches(m: dict, hr: dict, d: float) -> list[tuple[int, int, float]]:
    """(hour, minute index, bid) of the first minute of every hour whose low runs through level d's bid, as S1 fills it."""
    bid = hr["ref"] * (1 - d)
    out = []
    for i in np.flatnonzero(hr["low"] <= bid * (1 - s1.THROUGH)):        # nan compares False: no bid, no fill
        a, b = hr["first"][i], hr["end"][i]
        out.append((int(hr["start"][i]), int(a + np.argmax(m["l"][a:b] <= bid[i] * (1 - s1.THROUGH))), float(bid[i])))
    return out


def simulate(ms: dict[str, dict], cap: int | None = CAP, cost: float = s1.COST) -> tuple[list[dict], list[dict]]:
    """Every fill of all coins and levels in time order, and every pull (minute, open after it, its fills). An hour starts
    without bids when cap or more positions are open; the minute whose fills bring the count to cap keeps all of them and no
    bid rests after it until a full hour finds fewer open. cap None: S1's rule."""
    by_hour: dict[int, list[tuple]] = {}
    for c, m in ms.items():
        hr = s1.hours(m)
        for d in s1.LEVELS:
            for h, f, bid in touches(m, hr, d):
                by_hour.setdefault(h, []).append((int(m["t"][f]), c, d, f, bid))
    fills, pulls = [], []
    until: dict[tuple[str, float], int] = {}                             # a slot's last exit minute, in it the slot is still open
    for h in sorted(by_hour):
        if cap is not None and sum(x >= h for x in until.values()) >= cap:
            continue
        todo = sorted(x for x in by_hour[h] if until.get(x[1:3], -1) < h)
        while todo:
            t = todo[0][0]
            now = [x for x in todo if x[0] == t]
            todo = todo[len(now):]
            for _, c, d, f, bid in now:
                m = ms[c]
                x, px, how = s1.exit_of(m, f, bid)
                gross = px / bid - 1
                fills.append({"coin": c, "level": d, "fill_t": t, "entry": bid, "exit_t": int(m["t"][x]), "exit": px, "how": how,
                              "gross": gross, "net": gross - cost})
                until[c, d] = int(m["t"][x])
            n = sum(x >= t for x in until.values())
            if cap is not None and n >= cap:
                pulls.append({"t": t, "open": n, "fills": len(now)})
                break
    return fills, pulls


def shut(fills: list[dict], cap: int, lo: int, hi: int) -> list[int]:
    """The full hours in [lo, hi] at which cap or more positions are open; one the data's end closed stays open."""
    n = (hi - lo) // HOUR_US + 1
    d = np.zeros(n + 1, dtype=int)
    for f in fills:
        a = max((f["fill_t"] - lo) // HOUR_US + 1, 0)                     # the first full hour after the fill minute
        b = n if f["how"] == "end" else max((f["exit_t"] - lo) // HOUR_US + 1, 0)
        d[min(a, n)] += 1
        d[min(b, n)] -= 1
    return [int(lo + i * HOUR_US) for i in np.flatnonzero(np.cumsum(d[:n]) >= cap)]


# ---------------------------------------------------------------- the leak check

def decisions(df, cap: int = CAP):
    """The capped rule from raw minutes as rows (known_us, coin, level, leg, price): entries and exits at their minute's end,
    pulls at the end of the minute that reached the cap, hours without bids at the hour."""
    import polars as pl

    from ..leak import checks
    fills, pulls = simulate(checks.sb_minutes(df, k.COINS), cap)
    rows = []
    for f in fills:
        c = (f["coin"], f"{f['level']:.2f}")
        rows.append((f["fill_t"] + MIN_US, *c, "entry", f["entry"]))
        if f["how"] != "end":
            rows.append((f["exit_t"] + MIN_US, *c, f"exit {f['how']}", f["exit"]))
    rows += [(p["t"] + MIN_US, "all", "", "pull", float(p["open"])) for p in pulls]
    first, last = int(df["known_us"].min()), int(df["known_us"].max())
    rows += [(h, "all", "", "no bids", 1.0) for h in shut(fills, cap, first - first % HOUR_US, last - last % HOUR_US)]
    return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "coin": pl.Utf8, "level": pl.Utf8, "leg": pl.Utf8,
                                                    "price": pl.Float64})


def leak_cuts(raw, out, n_cuts: int = 4) -> list[int]:
    """The harness's quantiles, and for each of the last pulls its end, a minute before it and the next hour without bids."""
    import polars as pl

    from ..leak import _cuts
    at = _cuts(raw["known_us"].to_numpy(), n_cuts)
    off = out.filter(pl.col("leg") == "no bids")["known_us"].sort()
    for p in out.filter(pl.col("leg") == "pull")["known_us"].sort().tail(LEAK_PULLS).to_list():
        at += [p - MIN_US, p] + off.filter(off >= p).head(1).to_list()
    return sorted(set(at))


def leak(ms: dict[str, dict], fn=decisions) -> dict:
    """lab.leak on the raw minutes of the registered days; no pull in them is no check."""
    import polars as pl

    from ..leak import check
    parts = []
    for c, m in ms.items():
        a, b = np.searchsorted(m["t"], LEAK)
        parts.append(pl.DataFrame({"symbol": c, "open_time_us": m["t"][a:b], "high": m["h"][a:b], "low": m["l"][a:b],
                                   "close": m["c"][a:b], "known_us": m["t"][a:b] + MIN_US}))
    raw = pl.concat(parts)
    out = decisions(raw)
    legs = Counter(out["leg"].to_list())
    if not legs["pull"]:
        raise SystemExit(f"{NAME}: no pull in the leak check's days, nothing checked")
    return check(fn, raw, cuts=leak_cuts(raw, out), name=NAME) | {"decisions": dict(legs)}


# ---------------------------------------------------------------- the numbers

def at_cost(fills: list[dict], cost: float) -> list[dict]:
    return [{**f, "net": f["gross"] - cost} for f in fills]


def accounts(fills: list[dict], n: int, fx: float, old: float) -> list[dict]:
    """stinkbid_capital's account in every cell, with the equity the goal takes and whether either size limit binds there."""
    out = []
    for c, cost in k.COSTS.items():
        for lev in k.LEVERAGE:
            a = k.account(fills, lev, cost, n, lo=LO)
            low = k.lower_year(a.pop("weeks"))
            a["windows"] = a["windows"][:2]                               # the third is the lockbox, no minute of it is read

            def need(net):
                if net <= 0:
                    return None
                eur = k.GOAL_EUR * 12 / net
                q = eur * fx * a["order_share"]
                return {"eur": eur, "order_usd": q, "binds": q > LIMIT_NEW, "binds_old": q > old}
            out.append({"cost": c, **a, "lower_year": low, "mean": need(a["net_year"]), "lower": need(low)})
    return out


def judge(capped: dict, free: dict) -> dict:
    """The five bars; each side: stats at 20 bps, the parts' stats and the accounts."""
    acc = {a["leverage"]: a for a in capped["accounts"] if a["cost"] == JUDGED}
    less = free["pooled"][JUDGED]["net_bps"] - capped["pooled"][JUDGED]["net_bps"]
    good = sum(p["fills"] > 0 and p["pnl_usd"] > 0 for p in capped["parts"])
    eur = {v: acc[v]["lower"] and acc[v]["lower"]["eur"] for v in (2, 3)}
    rules = [("(a) no liquidation at 2x and 3x", ", ".join(f"{v}x {acc[v]['liquidations']}" for v in (2, 3)),
              all(acc[v]["liquidations"] == 0 for v in (2, 3))),
             (f"(b) worst drop at 2x under {MAX_DD:.0%} of the starting equity", f"{acc[2]['dd_low']:.1%}", acc[2]["dd_low"] < MAX_DD),
             (f"(c) net a fill at most {MAX_LESS:.0f} bps below the uncapped rule", f"{-less:+.1f}", less <= MAX_LESS),
             (f"(d) equity for {k.GOAL_EUR:.0f} EUR a month at the lower end under {k.MAX_EUR:,.0f} EUR at 2x or 3x",
              ", ".join(f"{v}x " + (f"{e:,.0f}" if e else "none is enough") for v, e in eur.items()),
              any(e is not None and e < k.MAX_EUR for e in eur.values())),
             (f"(e) net above 0 in at least {MIN_PARTS} of 4 equal parts", f"{good} of 4", good >= MIN_PARTS)]
    return {"pass": all(ok for *_, ok in rules), "rules": [{"rule": r, "value": v, "pass": bool(ok)} for r, v, ok in rules]}


def stretch(fills: list[dict], a0: int, cost: float) -> dict:
    """k.concurrency's numbers of one cascade for these fills alone, from minute a0."""
    q, n = s1.ORDER_USD, max((f["b"] for f in fills), default=a0) - a0 + 1
    c, u, r = np.zeros(n + 1, dtype=int), np.zeros(n + 1), np.zeros(n + 1)
    for f in fills:
        a, b = f["a"] - a0, f["b"] - a0
        c[a:b + 1] += 1
        u[a:b + 1] += q * (f["lows"] - 1)
        r[a] -= q * cost
        r[b + 1] += q * f["gross"]
    return {"fills": len(fills), "coins": len({f["coin"] for f in fills}), "most": int(c.max()),
            "depth_usd": float((np.cumsum(r) + u)[:n].min()), "net_usd": float(q * sum(f["gross"] - cost for f in fills))}


def cascades(free: list[dict], capped: list[dict], worst: list[dict], cost: float) -> list[dict]:
    """The uncapped rule's deepest cascades (worst: k.concurrency's) beside the capped rule's fills in the same time, up to the
    start of the uncapped rule's next cascade."""
    starts, end = [], -2
    for f in sorted(free, key=lambda f: f["a"]):
        if f["a"] > end + 1:                                              # a fill in the minute after an exit goes on with the run
            starts.append(f["a"])
        end = max(end, f["b"])
    out = []
    for w in worst:
        a = (s1._us(w["start"]) - LO) // MIN_US
        nxt = next((s for s in starts if s > a), None)
        own = [f for f in capped if f["a"] >= a and (nxt is None or f["a"] < nxt)]
        out.append({"start": w["start"], "minutes": w["minutes"], "free": {x: w[x] for x in ("fills", "coins", "most", "depth_usd", "net_usd")},
                    "capped": stretch(own, a, cost)})
    return out


def overshoot(pulls: list[dict]) -> dict:
    x = [p["open"] for p in pulls]
    return {"pulls": len(x), "counts": {str(c): n for c, n in sorted(Counter(x).items())}, "median": float(np.median(x)) if x else None,
            "most": max(x, default=None), "most_at": k.stamp(max(pulls, key=lambda p: p["open"])["t"]) if x else None,
            "minute_fills": {str(c): n for c, n in sorted(Counter(p["fills"] for p in pulls).items())}}


def side(fills: list[dict], n: int, fx: float, old: float) -> dict:
    """One rule on the window."""
    thin, con = at_cost(fills, k.COSTS[JUDGED]), k.concurrency(fills, n, k.COSTS[JUDGED], LO)
    return {"pooled": {c: s1.stats(at_cost(fills, v)) for c, v in k.COSTS.items()},
            "parts": [{"part": f"{s1._day(a)} to {s1._day(b - 1)}", **s1.stats([f for f in thin if a <= f["fill_t"] < b])} for a, b in PARTS],
            "levels": {f"{d:.0%}": s1.stats([f for f in thin if f["level"] == d]) for d in s1.LEVELS},
            "accounts": accounts(fills, n, fx, old), "concurrency": con}


# ---------------------------------------------------------------- the run

def stored_again(ms: dict[str, dict], stored: dict) -> dict:
    """The cap off on the old cut: S1's and X17's judged fills and stinkbid_capital's accounts, or the run stops."""
    fills = [f for f in simulate(ms, None)[0] if f["fill_t"] >= LO]
    check = {s: k.same_as_stored(fills, RESULTS / f"{s}.json", cs) for s, cs in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", x17.COINS))}
    if not all(v["equal"] and v["fills"] == k.EXPECT[s] for s, v in check.items()):
        raise SystemExit(f"{NAME}: the rebuilt fills are not the stored ones, no number computed: {check}")
    for c, m in ms.items():
        k.paths(m, [f for f in fills if f["coin"] == c], LO)
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    n, off = (s1.VALID[1] - LO) // MIN_US, 0.0
    for c in stored["cells"]:
        mine = k.account(fills, c["leverage"], k.COSTS[c["cost"]], n)
        at = f"{k.NAME}.{c['leverage']}x_{c['cost']}"
        off = max(off, apart(plain(mine), {x: v for x, v in c.items() if x not in ("cost", "needs")}, at),
                  apart(k.lower_year(mine["weeks"]), c["needs"]["lower"]["net_year"], f"{at}.lower"))
    return {"fills": check, "accounts": len(stored["cells"]), "accounts_off": off}


def run(hist: Path) -> dict:
    from .. import metrics
    from ..leak import reason
    stored = json.loads((RESULTS / f"{k.NAME}.json").read_text(encoding="utf-8"))
    ms = {c: s1.load(c, hist, s1.VALID[1]) for c in k.COINS}
    again = stored_again(ms, stored)
    metrics.register([TRIAL])                                             # before any number of the capped rule
    ms = {c: cut(m, END) for c, m in ms.items()}
    lk = leak(ms)
    if not lk["ok"]:
        raise SystemExit(f"{NAME}: {reason(lk)}, no number computed")
    fx, old, n = stored["eurusd"], stored["size"]["limit"]["p10"], (END - LO) // MIN_US
    fills, sides, pulls = {}, {}, []
    for name, cap in (("free", None), ("capped", CAP)):
        fs, ps = simulate(ms, cap)
        spill = sum(f["fill_t"] < LO <= f["exit_t"] for f in fs)
        if cap:
            pulls = [p for p in ps if p["t"] >= LO]
            off = shut(fs, cap, LO, END - HOUR_US)
        fs = [f for f in fs if f["fill_t"] >= LO]
        for c, m in ms.items():
            k.paths(m, [f for f in fs if f["coin"] == c], LO)
        fs.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
        fills[name], sides[name] = fs, side(fs, n, fx, old) | {"open_at_start": spill}
    key = {x: {(f["coin"], f["level"], f["fill_t"]) for f in fs} for x, fs in fills.items()}
    cost = k.COSTS[JUDGED]

    def only(a, b):
        return s1.stats(at_cost([f for f in fills[a] if (f["coin"], f["level"], f["fill_t"]) not in key[b]], cost))
    rows = [[x, f["coin"], f["level"], f["fill_t"] // MIN_US, f["exit_t"] // MIN_US, f["how"], round(f["gross"] * 1e4, 4)]
            for x, fs in fills.items() for f in fs]
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIAL["id"],
            "pool": metrics.trial_pool()["n_trials"], "again": again, "leak": {x: lk[x] for x in ("ok", "runs", "cuts", "decisions")},
            "eurusd": fx, "limits": {"new": LIMIT_NEW, "old": old}, "verdict": judge(sides["capped"], sides["free"]), "sides": sides,
            "overshoot": overshoot(pulls), "hours_off": len(off), "hours": n // 60, "pulled_minutes": int(sum(59 - p["t"] // MIN_US % 60 for p in pulls)),
            "skipped": only("free", "capped"), "new": only("capped", "free"),
            "cascades": cascades(fills["free"], fills["capped"], sides["free"]["concurrency"]["worst"], cost),
            "pulls": [[p["t"] // MIN_US, p["open"], p["fills"]] for p in pulls], "fills": rows}


# ---------------------------------------------------------------- the results file

HEAD = f"""# Stink bids with a cap of 20 open positions, result

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, the second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""
WHO = {"free": "no cap", "capped": "cap of 20"}


def markdown(o: dict) -> str:
    n, S, ov, tab = s1._n, o["sides"], o["overshoot"], k._tab

    def eur(x):
        return "none is enough" if x is None else f"{x['eur']:,.0f}"

    def order(x):
        return "n/a" if x is None else f"{x['order_usd']:,.0f} ({'yes' if x['binds'] else 'no'} / {'yes' if x['binds_old'] else 'no'})"
    ag = o["again"]
    out = [f"Generated {o['generated']}. Binance spot 1 minute bars of 20 coins, minutes before 2026-07-01; fills 2022-12-01 to 2026-06-30. "
           f"One trial, `{o['trial']}`; R5's pool {o['pool']:,}.", "", f"**Verdict: {'PASS' if o['verdict']['pass'] else 'FAIL'}** "
           "(all bars at 20 bps a round trip).", ""]
    out += tab(["bar", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"] for r in o["verdict"]["rules"]])
    out += ["", "Before any number: with the cap off the simulation gives " + " and ".join(
        f"{v['fills']:,} of {v['stored']:,} stored fills ({s})" for s, v in ag["fills"].items()) + f", equal in every field, and the {ag['accounts']} "
        f"stored accounts of `stinkbid_capital` (largest relative difference {ag['accounts_off']:.0e}). `lab.leak` on the capped rule: clean, "
        f"{o['leak']['runs']} runs at {len(o['leak']['cuts'])} cuts over {sum(o['leak']['decisions'].values())} decisions, "
        f"{o['leak']['decisions'].get('pull', 0)} pulls and {o['leak']['decisions'].get('no bids', 0)} hours without bids among them.", "",
        "## Both rules", ""]
    rows = []
    for x, s in S.items():
        p, c = s["pooled"], s["concurrency"]
        rows.append([WHO[x], f"{p['20']['fills']:,}", n(p["9"]["net_bps"], "{:+.1f}"), n(p["20"]["net_bps"], "{:+.1f}"), n(p["20"]["pnl_usd"], "{:+.2f}"),
                     n(p["20"]["tp_share"], "{:.0%}"), n(p["20"]["worst_bps"], "{:,.0f}"), f"{c['most']} ({c['most_at']})"])
    out += tab(["rule", "fills", "net bps a fill, 9 bps", "at 20 bps", "net USD at 20 (10 USD orders)", "take profit", "worst fill bps",
                "most open at once"], rows)
    out += ["", f"The cap skipped {o['skipped']['fills']:,} fills ({n(o['skipped']['net_bps'], '{:+.1f}')} bps net each at 20 bps, "
            f"{n(o['skipped']['pnl_usd'], '{:+.2f}')} USD) and {o['new']['fills']:,} fills exist only with it ({n(o['new']['net_bps'], '{:+.1f}')} bps, "
            f"{n(o['new']['pnl_usd'], '{:+.2f}')} USD). Without bids: {o['hours_off']:,} of {o['hours']:,} full hours, and "
            f"{o['pulled_minutes']:,} minutes at the end of the hours of the pulls.", "", "By equal part of 327 days and by level, 20 bps, fills / net bps a fill / net USD:", ""]

    def cell(s):
        return f"{s['fills']:,} / {n(s['net_bps'], '{:+.1f}')} / {n(s['pnl_usd'], '{:+.2f}')}"
    out += tab(["", *WHO.values()], [[a["part"], cell(a), cell(b)] for a, b in zip(S["free"]["parts"], S["capped"]["parts"])]
               + [[f"level {d}", cell(S["free"]["levels"][d]), cell(S["capped"]["levels"][d])] for d in S["free"]["levels"]])
    out += ["", "## How far the count overshoots 20", "", f"The count reached {CAP} {ov['pulls']} times. Open after that minute: median "
            f"{n(ov['median'], '{:.0f}')}, the most {ov['most']} ({ov['most_at']} UTC).", ""]
    out += tab(["open after the minute", *ov["counts"]], [["times", *ov["counts"].values()]])
    out += [""] + tab(["fills in that minute", *ov["minute_fills"]], [["times", *ov["minute_fills"].values()]])
    out += ["", "## The margin account", "", "Per 100 USD of starting equity, before tax and funding; 5 % maintenance is a stand-in. Drop: from the peak to a "
            "minute's low, in % of the starting equity (at hourly closes in brackets).", ""]
    rows = []
    for a, b in zip(S["free"]["accounts"], S["capped"]["accounts"]):
        for x, c in (("free", a), ("capped", b)):
            rows.append([f"{c['leverage']}x", c["cost"], WHO[x], c["liquidations"], n(c["lowest_ratio"], "{:.1%}"), c["lowest_at"],
                         f"{c['dd_low']:.1%} ({c['dd_close']:.1%})", f"{c['net_year'] * 100:.2f}", f"{c['lower_year'] * 100:.2f}",
                         *(f"{w['net_year'] * 100:.2f}" for w in c["windows"])])
    out += tab(["leverage", "cost bps", "rule", "liquidations", "lowest margin ratio", "at (UTC)", "worst drop", "net a year", "lower end",
                "in sample, to 2023-12-31", "validation, 2024-01-01 to 2026-06-30"], rows)
    ev = [[WHO[x], f"{c['leverage']}x", c["cost"], e["at"], e["positions"], f"{e['ratio']:.1%}", f"{e['ratio_closes']:.1%}"]
          for x, s in S.items() for c in s["accounts"] for e in c["events"]]
    if ev:
        out += ["", "Liquidations:", ""] + tab(["rule", "leverage", "cost bps", "minute", "positions", "ratio at the lows", "at the same minute's closes"], ev)
    out += ["", f"## Equity for {k.GOAL_EUR:.0f} EUR net a month", "", f"In brackets whether the order is above the size limit of {o['limits']['new']:,.0f} USD "
            f"(`stinkbid_exit_depth`) / of the old {o['limits']['old']:,.0f} USD. EUR/USD {o['eurusd']:.4f}, as stored in `stinkbid_capital`.", ""]
    rows = []
    for a, b in zip(S["free"]["accounts"], S["capped"]["accounts"]):
        for x, c in (("free", a), ("capped", b)):
            rows.append([f"{c['leverage']}x", c["cost"], WHO[x], c["liquidations"], eur(c["mean"]), order(c["mean"]), eur(c["lower"]), order(c["lower"])])
    out += tab(["leverage", "cost bps", "rule", "liquidations", "EUR, mean", "order USD", "EUR, lower end", "order USD"], rows)
    out += ["", "## The 20 deepest cascades, without and with the cap", "", "Of the uncapped rule on this window, 10 USD an order, marked at the lows, 20 bps. The "
            "capped rule's fills from the cascade's start to the start of the next one.", ""]
    rows = []
    for c in o["cascades"]:
        a, b = c["free"], c["capped"]
        rows.append([c["start"], f"{c['minutes'] / 60:.1f}", *(f"{a[x]} / {b[x]}" for x in ("fills", "most")),
                     *(f"{a[x]:.2f} / {b[x]:.2f}" for x in ("depth_usd", "net_usd"))])
    tot = [sum(c[x][y] for c in o["cascades"]) for y in ("fills", "net_usd") for x in ("free", "capped")]
    out += tab(["start (UTC)", "hours", "fills", "most open", "depth USD", "net at the end USD"], rows)
    out += ["", f"All 20: {tot[0]:,} fills without the cap and {tot[1]:,} with it, net {tot[2]:+.2f} and {tot[3]:+.2f} USD.", "", "## What follows", "",
            ("All bars hold: a registration for a paper twin beside F1 and F2 is proposed to the owner, nothing more." if o["verdict"]["pass"] else
             "A bar fails: the idea ends here. No second cap, no other minute or hour for the pull or the return. F1, F2 and C1 stay as they are."), ""]
    return "\n".join(out)


def dump(o: dict) -> str:
    """The .json, the fills one a line."""
    head = json.dumps({x: v for x, v in o.items() if x != "fills"}, indent=1, default=float)
    return head[:-2] + ',\n "fills": [\n' + ",\n".join(json.dumps(f, separators=(",", ":"), default=float) for f in o["fills"]) + "\n]}\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(dump(run(data.ROOT / "hist" / "binance_spot" / "klines_1m")), encoding="utf-8")
    print(write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD).read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
