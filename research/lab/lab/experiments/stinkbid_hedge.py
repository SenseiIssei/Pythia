"""S1's stink bids with a BTC short of the same size beside every filled bid (results/stinkbid_hedge_prereg.md).

The bids are S1's on the 20 coins of S1 and X17. Each fill outside BTC gets a BTC perp short from BTC's close of the minute after
the fill to its close of the minute after the exit, at Hyperliquid's taker fee plus 2 bps a side and its funding; BTC's own bids
stay unhedged. First the stored fills and accounts come back or the run stops, then lab.leak, then both rules on the minutes
before 2026-07-01 through stinkbid_capital's margin account, each fill split into BTC's part and the coin's, five bars. One
trial, registered before the numbers; no other ratio, coin or delay. Reads no key, trades nothing.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkbid_hedge     the one run
    python -m lab.experiments.stinkbid_hedge --report       results/stinkbid_hedge.md again from the .json
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_cap as cap
from . import stinkbid_capital as k
from . import stinkbid_hl_lows as hl
from . import stinkbid_s1 as s1
from .director_common import write_results
from .stinkask import day_t
from .stinkbid_exit_depth import apart, plain
from .stinkbid_vol import cut

NAME = "stinkbid_hedge"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIAL = {"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
MIN_US, HOUR_US = s1.MIN_US, s1.HOUR_US

# the pre-registered numbers
COIN = "BTC"
DELAY = 1                                        # minutes after the fill's and the exit's minute
SIDE = (4.5 + 2.0) / 1e4                         # Hyperliquid's base taker fee and 2 bps, of the notional a side
COST = k.COSTS["20"]                             # the bid's round trip
LO, END, PARTS = cap.LO, cap.END, cap.PARTS
JUDGED = 2                                       # x
MIN_NET_BPS, MIN_T, MAX_DD = 30.0, 3.0, 0.45
LEAK_LAST = 3
MARKS = ("highs", "closes")                      # the short's mark in a minute; the first is judged


# ---------------------------------------------------------------- the short

def close_at(btc: dict, t):
    """BTC's close of the minutes t, the last one before where a minute is missing."""
    return btc["c"][np.searchsorted(btc["t"], t, side="right") - 1]


def hedge(fills: list[dict], btc: dict, rates: dict[int, float], last: int, lo: int = LO) -> None:
    """Per fill outside BTC its short, over its entry notional: minutes of opening and closing (never after last, the data's
    last minute), both prices, gross, fees of each side, funding received, and BTC's highs and closes from the one to the other."""
    for f in fills:
        if f["coin"] == COIN:
            continue
        o, x = (min(f[y] + DELAY * MIN_US, last) for y in ("fill_t", "exit_t"))
        t = np.arange(o, x + 1, MIN_US, dtype=np.int64)
        c = close_at(btc, t)
        i = np.searchsorted(btc["t"], t, side="right") - 1
        p0, p1 = float(c[0]), float(c[-1])
        s = {"open_t": int(o), "close_t": int(x), "ha": int((o - lo) // MIN_US), "hb": int((x - lo) // MIN_US), "p0": p0, "p1": p1,
             "gross": 1 - p1 / p0, "fee_in": SIDE, "fee_out": SIDE * p1 / p0, "closes": c / p0,
             "highs": np.where(btc["t"][i] == t, btc["h"][i], c) / p0}
        got, _, _ = hl.pays({"fill_t": s["open_t"], "exit_t": s["close_t"], "closes": s["closes"]}, rates)
        f["short"] = s | {"fund": got or 0.0, "known": got is not None}


def short_net(f: dict) -> float:
    s = f.get("short")
    return s["gross"] + s["fund"] - s["fee_in"] - s["fee_out"] if s else 0.0


def nets(fills: list[dict], hedged: bool) -> list[dict]:
    return [{**f, "net": f["gross"] - COST + (short_net(f) if hedged else 0.0)} for f in fills]


def saving(fills: list[dict]) -> float:
    """Fees that netting would save, summed over the fills' unit notionals: shorts opened and closed in the same minute."""
    o, c = Counter(), Counter()
    for f in fills:
        if s := f.get("short"):
            o[s["open_t"]] += 1.0
            c[s["close_t"]] += s["p1"] / s["p0"]
    return SIDE * math.fsum(2 * min(v, c[t]) for t, v in o.items() if t in c)


# ---------------------------------------------------------------- the leak check

def decisions(df):
    """The rule from raw minutes as rows (known_us, coin, level, leg, price): entries, exits, openings and closings of the shorts,
    each at the end of its minute."""
    import polars as pl

    from ..leak import checks
    ms = checks.sb_minutes(df, k.COINS)
    fills, last = s1.run_all(ms), max(int(m["t"][-1]) for m in ms.values())
    hedge(fills, ms[COIN], {}, last)
    rows = []
    for f in fills:
        c, out = (f["coin"], f"{f['level']:.2f}"), f["how"] != "end"
        rows.append((f["fill_t"] + MIN_US, *c, "entry", f["entry"]))
        if out:
            rows.append((f["exit_t"] + MIN_US, *c, "exit", f["exit"]))
        if s := f.get("short"):
            rows += [(t + (1 + DELAY) * MIN_US, *c, leg, p) for t, leg, p, on in
                     ((f["fill_t"], "short", s["p0"], True), (f["exit_t"], "cover", s["p1"], out)) if on and t + DELAY * MIN_US <= last]
    return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "coin": pl.Utf8, "level": pl.Utf8, "leg": pl.Utf8,
                                                    "price": pl.Float64})


def leak(ms: dict[str, dict], fn=decisions) -> dict:
    """lab.leak on the raw minutes of stinkbid_cap's days, cut at the harness's quantiles and at the last decisions of each kind."""
    import polars as pl

    from ..leak import _cuts, check
    parts = []
    for c, m in ms.items():
        a, b = np.searchsorted(m["t"], cap.LEAK)
        parts.append(pl.DataFrame({"symbol": c, "open_time_us": m["t"][a:b], "high": m["h"][a:b], "low": m["l"][a:b],
                                   "close": m["c"][a:b], "known_us": m["t"][a:b] + MIN_US}))
    raw = pl.concat(parts)
    out = decisions(raw)
    legs, at = Counter(out["leg"].to_list()), _cuts(raw["known_us"].to_numpy(), 4)
    if not legs["short"] or not legs["cover"]:
        raise SystemExit(f"{NAME}: no short in the leak check's days, nothing checked")
    for leg in legs:
        for t in out.filter(pl.col("leg") == leg)["known_us"].unique().sort().tail(LEAK_LAST).to_list():
            at += [t - MIN_US, t]
    return check(fn, raw, cuts=sorted(set(at)), name=NAME) | {"decisions": dict(legs)}


# ---------------------------------------------------------------- the account

def account(fills: list[dict], lev: float, n: int, hedged: bool, mark_at: str = MARKS[0], lo: int = LO) -> dict:
    """stinkbid_capital.account at 20 bps with the shorts beside the bids (pre-registration, "The account"); without them its
    result in every field but the events' loss by coin. The bids' size looks at the bids alone; a short is marked at BTC's highs (or closes), its
    fees leave in their minutes, gross and funding come at its close."""
    slots, q, hours = k.SLOTS, lev * k.E0 / k.SLOTS, n // 60
    # per minute: the bids' notional at the low and at entry, open P&L at the close, the bids' notional at the close, cash moves;
    # the shorts' notional at their mark and their P&L there
    low, size, upl, mark, move, sh, spl = (np.zeros(n + 3) for _ in range(7))
    by_hour: dict[int, list[dict]] = {}
    for f in fills:
        by_hour.setdefault(f["a"] // 60, []).append(f)
    months = k.month_hours(lo, hours)
    cash, out, paid_in, refill = k.E0, 0.0, 0.0, False
    active: list[tuple[dict, float]] = []
    wealth, floor = np.zeros(hours + 1), np.zeros(hours)
    ratio, ratio_at, factors, liq = math.inf, None, [], []
    for h in range(hours):
        a0 = h * 60
        w = slice(a0, a0 + 60)
        if refill:
            cash, paid_in, refill = cash + k.E0, paid_in + k.E0, False
        equity = cash + (upl[a0 - 1] if a0 else 0.0)
        if h in months:
            take = max(0.0, min(cash + move[a0], equity) - k.E0)
            cash, equity, out = cash - take, equity - take, out + take
        active = [(f, x) for f, x in active if f["b"] >= a0]
        if h in by_hour:
            free = equity - (mark[a0 - 1] / lev if a0 else 0.0)
            want = (slots - len(active)) * q / lev
            r = min(1.0, max(0.0, free / want)) if want > 0 else 0.0
            r = 1.0 if r > 1 - 1e-9 else r
            for f in by_hour[h]:
                factors.append(r)
                x, a, b = r * q, f["a"], f["b"]
                if x <= 0:
                    continue
                low[a:b + 1] += x * f["lows"]
                size[a:b + 1] += x
                upl[a:b] += x * (f["closes"][:-1] - 1)
                mark[a:b] += x * f["closes"][:-1]
                upl[b] += x * f["gross"]
                move[a] -= x * COST
                move[b + 1] += x * f["gross"]
                active.append((f, x))
                if hedged and (s := f.get("short")):
                    a, b, got = s["ha"], s["hb"], s["gross"] + s["fund"] - s["fee_out"]
                    sh[a + 1:b + 1] += x * s[mark_at][1:]           # it stands from the end of its opening minute
                    spl[a + 1:b + 1] += x * (1 - s[mark_at][1:])
                    upl[a + 1:b] += x * (1 - s["closes"][1:-1])
                    upl[b] += x * got
                    move[a] -= x * s["fee_in"]
                    move[b + 1] += x * got
        if active or move[w].any() or sh[w].any():
            cum = cash + np.cumsum(move[w])
            eq, nt = cum + low[w] - size[w] + spl[w], low[w] + sh[w]
            open_ = nt > 1e-9
            if open_.any():
                r = np.where(open_, eq / np.where(open_, np.maximum(nt, 1e-12), 1.0), np.inf)
                bad = np.flatnonzero(r < k.MAINT)
                j = int(bad[0]) if len(bad) else int(np.argmin(r))
                if r[j] < ratio:
                    ratio, ratio_at = float(r[j]), k.stamp(lo + (a0 + j) * MIN_US)
                if len(bad):
                    t = a0 + j
                    liq.append({"at": k.stamp(lo + t * MIN_US), "positions": sum(f["a"] <= t <= f["b"] for f, _ in active),
                                "ratio": float(r[j])})
                    floor[h] = out - paid_in
                    for z in (low, size, upl, mark, move, sh, spl):
                        z[t:] = 0.0
                    cash, active, refill = 0.0, [], True
                    wealth[h + 1] = out - paid_in
                    continue
            floor[h] = float(eq.min()) + out - paid_in
            cash = float(cum[-1])
        else:
            floor[h] = cash + out - paid_in
        wealth[h + 1] = cash + upl[a0 + 59] + out - paid_in
    wealth[0] = k.E0
    peak = np.maximum.accumulate(wealth)
    worst = int(np.argmax(peak[:-1] - floor))
    daily = np.diff(wealth[::24]) / k.E0
    sd = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    years = n / k.DAY_MIN / 365.25

    def at(us):
        return float(wealth[min(max((us - lo) // HOUR_US, 0), hours)])
    return {"leverage": lev, "cost_bps": COST * 1e4, "order_share": q / k.E0, "liquidations": len(liq), "events": liq,
            "lowest_ratio": None if ratio == math.inf else ratio, "lowest_at": ratio_at,
            "dd_low": float((peak[:-1] - floor).max() / k.E0), "dd_hour": k.stamp(lo + worst * HOUR_US),
            "dd_close": float((peak - wealth).max() / k.E0),
            "net_year": float((wealth[-1] - k.E0) / k.E0 / years), "sharpe": float(daily.mean() / sd * math.sqrt(365)) if sd else None,
            "smaller": float(np.mean(np.array(factors) < 1)) if factors else 0.0,
            "mean_factor": float(np.mean(factors)) if factors else None,
            "least_factor": float(np.min(factors)) if factors else None,
            "windows": [{"window": w, "net_year": (at(b) - at(a)) / k.E0 / ((b - a) / (365.25 * 86_400e6))} for w, a, b in k.WINDOWS],
            "weeks": k.weeks(wealth)}


def same_account(mine: dict, theirs: dict) -> float:
    """This account without a short against stinkbid_capital's; the run stops where they differ."""
    def bare(a):
        a = {x: v for x, v in a.items() if x != "dd_hour"}
        return plain(a | {"events": [{x: e[x] for x in ("at", "positions", "ratio")} for e in a["events"]]})
    return apart(bare(mine), bare(theirs), f"{NAME}.{mine['leverage']}x")


def with_needs(a: dict, fx: float) -> dict:
    """The account with its lower end and the equity the goal takes from the mean and from there."""
    a = dict(a)
    low = k.lower_year(a.pop("weeks"))
    a["windows"] = a["windows"][:2]                                       # the third is the lockbox, no minute of it is read

    def need(net):
        if net <= 0:
            return None
        eur = k.GOAL_EUR * 12 / net
        return {"eur": eur, "order_usd": eur * fx * a["order_share"], "binds": eur * fx * a["order_share"] > cap.LIMIT_NEW}
    return a | {"lower_year": low, "mean": need(a["net_year"]), "lower": need(low)}


# ---------------------------------------------------------------- the numbers

def split(fills: list[dict]) -> dict:
    """The hedged fills' gross as BTC's part (its return while the short is open) and the coin's (the rest), in bps, by level."""
    def one(sel):
        if not sel:
            return {"fills": 0}
        s = [f["short"] for f in sel]
        gross, btc = np.array([f["gross"] for f in sel]), np.array([-x["gross"] for x in s])
        return {"fills": len(sel), "gross": float(gross.mean() * 1e4), "btc": float(btc.mean() * 1e4), "coin": float((gross - btc).mean() * 1e4),
                "share": float(btc.sum() / gross.sum()) if gross.sum() > 0 else None,
                **{f"t_{x}": day_t([{**f, "net": float(v)} for f, v in zip(sel, y)]) for x, y in (("gross", gross), ("btc", btc), ("coin", gross - btc))},
                "fees": float(np.mean([x["fee_in"] + x["fee_out"] for x in s]) * 1e4), "fund": float(np.mean([x["fund"] for x in s]) * 1e4),
                "free": float((gross - COST).mean() * 1e4), "hedged": float(np.mean([f["gross"] - COST + short_net(f) for f in sel]) * 1e4),
                "btc_up": float((btc > 0).mean())}
    own = [f for f in fills if "short" in f]
    return {f"{d:.0%}": one([f for f in own if f["level"] == d]) for d in s1.LEVELS} | {"all": one(own)}


def side(fills: list[dict], hedged: bool) -> dict:
    fs = nets(fills, hedged)

    def sel(ok):
        return s1.stats([f for f in fs if ok(f)])
    return {"pooled": s1.stats(fs), "t": day_t(fs), "days": len({f["fill_t"] // (24 * HOUR_US) for f in fs}),
            "parts": [{"part": f"{s1._day(a)} to {s1._day(b - 1)}", **sel(lambda f: a <= f["fill_t"] < b)} for a, b in PARTS],
            "levels": {f"{d:.0%}": sel(lambda f: f["level"] == d) for d in s1.LEVELS}, "coins": {c: sel(lambda f: f["coin"] == c) for c in k.COINS},
            "windows": [{"window": w, **sel(lambda f: a <= f["fill_t"] < b)} for w, a, b in k.WINDOWS[:2]]}


def deep(fills: list[dict], a0: int, hedged: bool) -> dict:
    """k.concurrency's depth and net of one cascade's fills from minute a0 on, 10 USD an order, with their shorts if hedged."""
    q, n = s1.ORDER_USD, max(f["b"] for f in fills) - a0 + 2 + DELAY
    u, r = np.zeros(n + 1), np.zeros(n + 2)
    for f in fills:
        a, b = f["a"] - a0, f["b"] - a0
        u[a:b + 1] += q * (f["lows"] - 1)
        r[a] -= q * COST
        r[b + 1] += q * f["gross"]
        if hedged and (s := f.get("short")):
            a, b = s["ha"] - a0, s["hb"] - a0
            u[a + 1:b + 1] += q * (1 - s[MARKS[0]][1:])
            r[a] -= q * s["fee_in"]
            r[b + 1] += q * (s["gross"] + s["fund"] - s["fee_out"])
    return {"depth_usd": float((np.cumsum(r)[:n] + u[:n]).min()), "net_usd": float(q * sum(f["net"] for f in nets(fills, hedged)))}


def cascades(fills: list[dict], n: int) -> list[dict]:
    out = []
    for w in k.concurrency(fills, n, COST, LO)["worst"]:
        a = (s1._us(w["start"]) - LO) // MIN_US
        own = [f for f in fills if a <= f["a"] < a + w["minutes"]]
        out.append({"start": w["start"], "minutes": w["minutes"], "fills": len(own), "most": w["most"],
                    "shorts": sum("short" in f for f in own), "free": deep(own, a, False), "hedged": deep(own, a, True)})
    return out


def most_short(fills: list[dict], n: int) -> dict:
    """The most shorts open at once, each of one order."""
    c = np.zeros(n + 3, dtype=int)
    for f in fills:
        if s := f.get("short"):
            c[s["ha"] + 1:s["hb"] + 1] += 1
    return {"most": int(c.max()), "at": k.stamp(LO + int(c.argmax()) * MIN_US)}


def judge(hedged: dict, free: dict) -> dict:
    """The five bars; each side with its accounts at 20 bps, the shorts marked at BTC's highs."""
    acc = {x: next(a for a in s["accounts"] if a["leverage"] == JUDGED) for x, s in (("h", hedged), ("f", free))}
    net, t, n = hedged["pooled"]["net_bps"], hedged["t"], s1._n
    up = sum(p["fills"] > 0 and p["pnl_usd"] > 0 for p in hedged["parts"])
    eur = {x: a["lower"] and a["lower"]["eur"] for x, a in acc.items()}
    say = {x: f"{e:,.0f}" if e else "none is enough" for x, e in eur.items()}
    rules = [(f"(a) mean net a fill at least {MIN_NET_BPS:.0f} bps", n(net, "{:+.1f}"), net is not None and net >= MIN_NET_BPS),
             (f"(b) t above {MIN_T:.0f}, fills summed by day", n(t, "{:.2f}"), t is not None and t > MIN_T),
             (f"(c) worst drop at {JUDGED}x at most {MAX_DD:.0%} of the starting equity", f"{acc['h']['dd_low']:.1%}", acc["h"]["dd_low"] <= MAX_DD),
             ("(d) net above 0 in all 4 equal parts", f"{up} of 4", up == 4),
             (f"(e) EUR for {k.GOAL_EUR:.0f} a month at the lower end at {JUDGED}x below the unhedged account's", f"{say['h']} against {say['f']}",
              bool(eur["h"]) and (not eur["f"] or eur["h"] < eur["f"]))]
    return {"pass": all(ok for *_, ok in rules), "rules": [{"rule": r, "value": v, "pass": bool(ok)} for r, v, ok in rules]}


# ---------------------------------------------------------------- the run

def study(fills: list[dict], n: int, fx: float) -> dict:
    """Every number of both rules from fills that carry their paths and shorts."""
    sides, off = {}, 0.0
    for name, hedged in (("free", False), ("hedged", True)):
        acc = [account(fills, v, n, hedged) for v in k.LEVERAGE]
        if not hedged:
            off = max(same_account(a, k.account(fills, a["leverage"], COST, n, lo=LO)) for a in acc)
        sides[name] = side(fills, hedged) | {"accounts": [with_needs(a, fx) for a in acc]}
    sides["hedged"]["at_closes"] = [with_needs(account(fills, v, n, True, MARKS[1]), fx) for v in k.LEVERAGE]
    own = [f["short"] for f in fills if "short" in f]
    return {"verdict": judge(sides["hedged"], sides["free"]), "sides": sides, "account_off": off, "split": split(fills),
            "shorts": {"fills": len(own), "no_funding": sum(not s["known"] for s in own), "saving_bps": saving(fills) / len(fills) * 1e4, **most_short(fills, n)},
            "cascades": cascades(fills, n)}


def run(root: Path) -> dict:
    from .. import metrics
    from ..leak import reason
    stored = json.loads((RESULTS / f"{k.NAME}.json").read_text(encoding="utf-8"))
    hist = root / "hist" / "binance_spot" / "klines_1m"
    ms = {c: s1.load(c, hist, s1.VALID[1]) for c in k.COINS}
    again = cap.stored_again(ms, stored)
    ms = {c: cut(m, END) for c, m in ms.items()}
    lk = leak(ms)
    if not lk["ok"]:
        raise SystemExit(f"{NAME}: {reason(lk)}, no number computed")
    metrics.register([TRIAL])                                             # before any hedged number
    fills = [f for f in s1.run_all(ms) if f["fill_t"] >= LO]
    for c, m in ms.items():
        k.paths(m, [f for f in fills if f["coin"] == c], LO)
    fills.sort(key=lambda f: (f["fill_t"], f["coin"], f["level"]))
    hedge(fills, ms[COIN], hl.funding(root, COIN), END - MIN_US)
    o = study(fills, (END - LO) // MIN_US, stored["eurusd"])

    def row(f):
        s = f.get("short")
        return [f["coin"], f["level"], f["fill_t"] // MIN_US, f["exit_t"] // MIN_US, f["how"], round(f["gross"] * 1e4, 4),
                *((s["p0"], s["p1"], round(s["fund"] * 1e4, 5) if s["known"] else None) if s else (None, None, None))]
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIAL["id"], "pool": metrics.trial_pool()["n_trials"],
            "again": again, "leak": {x: lk[x] for x in ("ok", "runs", "cuts", "decisions")}, "eurusd": stored["eurusd"], **o,
            "fills": [row(f) for f in fills]}


# ---------------------------------------------------------------- the results file

HEAD = f"""# Stink bids with a BTC short beside every filled bid, result

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, the second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""
WHO = {"free": "without", "hedged": "with the short"}


def markdown(o: dict) -> str:
    n, S, tab, sh, ag = s1._n, o["sides"], k._tab, o["shorts"], o["again"]

    def bps(x):
        return n(x, "{:+.1f}")

    def eur(x):
        return "none is enough" if x is None else f"{x['eur']:,.0f}"

    def order(x):
        return "n/a" if x is None else f"{x['order_usd']:,.0f}{' (above)' if x['binds'] else ''}"

    def cell(s):
        return f"{s['fills']:,} / {bps(s['net_bps'])} / {n(s['pnl_usd'], '{:+.2f}')}"
    F, H = S["free"], S["hedged"]
    out = [f"Generated {o['generated']}. Binance spot 1 minute bars of 20 coins, minutes before 2026-07-01; fills 2022-12-01 to 2026-06-30, "
           f"20 bps a round trip on the bid, 6.5 bps a side on the short. One trial, `{o['trial']}`; R5's pool {o['pool']:,}.", "",
           f"**Verdict: {'PASS' if o['verdict']['pass'] else 'FAIL'}**", ""]
    out += tab(["bar", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"] for r in o["verdict"]["rules"]])
    out += ["", "Before any hedged number: " + " and ".join(f"{v['fills']:,} of {v['stored']:,} stored fills ({s})" for s, v in ag["fills"].items())
            + f" came back equal in every field, and the {ag['accounts']} stored accounts of `stinkbid_capital` (largest relative difference "
            f"{ag['accounts_off']:.0e}); this study's account without a short against that code on this window: {o['account_off']:.0e}. `lab.leak`: clean, "
            f"{o['leak']['runs']} runs at {len(o['leak']['cuts'])} cuts over " + ", ".join(f"{v} {x}" for x, v in sorted(o["leak"]["decisions"].items())) + ".",
            "", "## Both rules", ""]
    out += tab(["rule", "fills", "net bps a fill", "t by day", "net USD (10 USD orders)", "worst fill bps"],
               [[WHO[x], f"{s['pooled']['fills']:,}", bps(s["pooled"]["net_bps"]), n(s["t"], "{:.2f}"), n(s["pooled"]["pnl_usd"], "{:+.2f}"),
                 n(s["pooled"]["worst_bps"], "{:,.0f}")] for x, s in S.items()])
    out += ["", f"{sh['fills']:,} fills carry a short, BTC's own do not. {sh['no_funding']:,} shorts lie before the first stored funding and count 0 there. "
            f"The most open at once: {sh['most']} ({sh['at']} UTC). Netting would save {sh['saving_bps']:.2f} bps a fill, not credited.", "",
            "## What the edge is made of", "", "Hedged fills only, bps of the bid's notional a fill before costs unless named; t by day in brackets. BTC's part: "
            "its return while the short is open. The coin's part: the rest of the bid's gross.", ""]
    rows = []
    for d, x in o["split"].items():
        if x["fills"]:
            rows.append([d, f"{x['fills']:,}", *(f"{bps(x[y])} ({n(x['t_' + y], '{:.1f}')})" for y in ("gross", "btc", "coin")), n(x["share"], "{:.0%}"),
                         f"{x['btc_up']:.0%}", f"{x['fees']:.1f}", f"{x['fund']:+.2f}", bps(x["free"]), bps(x["hedged"])])
    out += tab(["level", "fills", "gross", "BTC's part", "the coin's part", "BTC's share", "BTC rose in", "short's fees", "its funding", "net without",
                "net with"], rows)
    out += ["", "## By part, window, level and coin", "", "Fills / net bps a fill / net USD, all fills with BTC's own.", ""]
    rows = [[a["part"], cell(a), cell(b)] for a, b in zip(F["parts"], H["parts"])]
    rows += [[a["window"], cell(a), cell(b)] for a, b in zip(F["windows"], H["windows"])]
    for y, pre in (("levels", "level "), ("coins", "")):
        rows += [[pre + x, cell(F[y][x]), cell(H[y][x])] for x in F[y]]
    out += tab(["", *WHO.values()], rows)
    out += ["", "## The margin account", "", "Per 100 USD of starting equity, before tax; 5 % maintenance is a stand-in. Drop: from the peak to a minute's worst mark, "
            "in % of the starting equity (at hourly closes in brackets). The margin ratio is the equity over the notional of bids and short together. Judged: "
            f"{JUDGED}x, the short at BTC's highs.", ""]
    rows, ev = [], []
    for i in range(len(k.LEVERAGE)):
        for x, c in ((WHO["free"], F["accounts"][i]), (WHO["hedged"], H["accounts"][i]), ("with, BTC at its closes", H["at_closes"][i])):
            rows.append([f"{c['leverage']}x", x, c["liquidations"], n(c["lowest_ratio"], "{:.1%}"), c["lowest_at"], f"{c['dd_low']:.1%} ({c['dd_close']:.1%})",
                         c["dd_hour"], f"{c['net_year'] * 100:.2f}", f"{c['lower_year'] * 100:.2f}", *(f"{w['net_year'] * 100:.2f}" for w in c["windows"]),
                         eur(c["mean"]), order(c["mean"]), eur(c["lower"]), order(c["lower"])])
            ev += [f"{c['leverage']}x {x} at {e['at']} ({e['positions']} bids open)" for e in c["events"]]
    out += tab(["leverage", "rule", "liquidations", "lowest margin ratio", "at (UTC)", "worst drop", "in the hour from", "net a year", "lower end",
                "in sample, to 2023-12-31", "validation, 2024-01-01 to 2026-06-30", f"EUR for {k.GOAL_EUR:.0f} a month, mean", "order USD",
                "EUR, lower end", "order USD"], rows)
    out += ["", f"Order sizes against the {cap.LIMIT_NEW:,.0f} USD of `stinkbid_exit_depth`; EUR/USD {o['eurusd']:.4f}, as stored in `stinkbid_capital`."
            + (f" Liquidations: {'; '.join(ev)}." if ev else ""), "", "## The 20 deepest cascades, without and with the short", "",
            "10 USD an order, bids at the lows, the short at BTC's highs.", ""]
    out += tab(["start (UTC)", "hours", "fills", "with a short", "most open", "depth USD", "net at the end USD"],
               [[c["start"], f"{c['minutes'] / 60:.1f}", c["fills"], c["shorts"], c["most"],
                 *(f"{c['free'][y]:.2f} / {c['hedged'][y]:.2f}" for y in ("depth_usd", "net_usd"))] for c in o["cascades"]])
    tot = [sum(c[x]["net_usd"] for c in o["cascades"]) for x in WHO]
    out += ["", f"All {len(o['cascades'])}: net {tot[0]:+.2f} USD without and {tot[1]:+.2f} with the short.", "", "## What follows", "",
            ("All bars hold: a registration for a paper twin is proposed to the owner, nothing more. The fills and crashes were known before, so this is no "
             "evidence." if o["verdict"]["pass"] else
             "A bar fails: the idea ends here. No second ratio, coin or delay. F1, F2 and C1 stay as they are."), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data
    out = RESULTS / f"{NAME}.json"
    if "--report" not in argv:
        out.write_text(cap.dump(run(data.ROOT)), encoding="utf-8")
    print(write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD).read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
