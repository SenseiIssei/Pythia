"""S1's stink bids mirrored: sells resting 4, 7 and 10 % above the last hour's close (results/stinkask_prereg.md).

Binance spot 1 minute bars of the 20 coins of S1 and X17, only files before 2026-07: at every full UTC hour a post-only sell per
level, filled at the ask when a minute's high is 0.2 % through it, covered at entry x 0.97 (0.2 % through) or after 6 hours, one
position per coin and level. First S1's own code must give the stored fills again that were out before 2026-07-01, then lab.leak on
the asks' decisions; then seven bars at 20 bps a round trip with Hyperliquid's hourly funding where it is stored. One trial,
registered before the numbers; no other level, exit or coin. Reads no key, trades nothing.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.stinkask     the one run, then
    python -m lab.experiments.stinkask_check                the second program, which must agree
    python -m lab.experiments.stinkask --report             results/stinkask.md again from the .json
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_capital as k
from . import stinkbid_hl_lows as hl
from . import stinkbid_s1 as s1
from . import stinkbid_x17 as x17
from .director_common import write_results
from .stinkbid_cap import PARTS

NAME = "stinkask"
RESULTS = s1.RESULTS
PREREG = f"results/{NAME}_prereg.md"
TRIAL = {"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
MIN_US, HOUR_US, DAY_US = s1.MIN_US, s1.HOUR_US, 24 * s1.HOUR_US

# the pre-registered numbers; levels, 0.2 % through, 3 %, 6 hours and 10 USD an order are S1's
COINS = k.COINS
LO, END = s1.VALID[0], s1._us("2026-07-01")      # judged; nothing from END on is read
COSTS = k.COSTS                                  # 9 and 20 bps a round trip
JUDGED = "20"
CASH = s1.ORDER_USD * k.SLOTS
MIN_FILLS, MIN_NET_BPS, MIN_T, MIN_PARTS = 300, 40.0, 3.0, 3
COIN_FILLS, COIN_SHARE, MAX_DD, BEST_DAYS = 10, 0.60, 0.15, 3
WORST = 10
WEEK_US = 7 * DAY_US
LEAK = (s1._us("2024-11-05"), s1._us("2024-12-05"))
LEAK_LAST = 3


def load(coin: str, hist: Path) -> dict:
    """S1's arrays of one coin from the files of months before END alone."""
    import polars as pl
    files = [f for f in sorted((hist / f"symbol={coin}USDT").glob("*.parquet")) if f.stem[:7] < s1._day(END)[:7]]
    d = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "high", "low", "close"]) for f in files])
         .unique("open_time_us", keep="first").sort("open_time_us").filter(pl.col("open_time_us") < END))
    return {"t": d["open_time_us"].to_numpy().astype(np.int64), "h": d["high"].to_numpy().astype(float),
            "l": d["low"].to_numpy().astype(float), "c": d["close"].to_numpy().astype(float)}


# ---------------------------------------------------------------- the rule, S1's functions the other way round

def cover_of(m: dict, f: int, entry: float) -> tuple[int, float, str]:
    """s1.exit_of for a short: covered 3 % lower from the next minute on, else at the time exit; both in one minute: the
    higher price."""
    t, low, c = m["t"], m["l"], m["c"]
    x = int(np.searchsorted(t, t[f] + s1.HOLD_MIN * MIN_US))   # first minute ending 6 h or more after the fill's end
    tp = entry * (1 - s1.TP)
    last = min(x, len(t) - 1)
    hit = np.flatnonzero(low[f + 1:last + 1] <= tp * (1 - s1.THROUGH))
    if len(hit) and f + 1 + int(hit[0]) < x:
        return f + 1 + int(hit[0]), tp, "tp"
    if x >= len(t):                                              # data ends first
        return len(t) - 1, float(c[-1]), "end"
    if len(hit):
        return x, max(tp, float(c[x])), "tp" if tp >= c[x] else "time"
    return x, float(c[x]), "time"


def simulate(m: dict, d: float, hr: dict | None = None) -> list[dict]:
    """Every fill of one coin's level d, in time order, one open position at most; gross is the short's gain over its entry."""
    hr = hr or s1.hours(m)
    high = np.maximum.reduceat(m["h"], hr["first"])
    ask = hr["ref"] * (1 + d)
    t, out, free_from = m["t"], [], -1
    for i in np.flatnonzero(high >= ask * (1 + s1.THROUGH)):     # nan compares False: no ask, no fill
        if hr["start"][i] < free_from:
            continue
        a, b = hr["first"][i], hr["end"][i]
        f = a + int(np.argmax(m["h"][a:b] >= ask[i] * (1 + s1.THROUGH)))
        entry = float(ask[i])
        x, px, how = cover_of(m, f, entry)
        out.append({"level": d, "fill_t": int(t[f]), "entry": entry, "exit_t": int(t[x]), "exit": px, "how": how,
                    "gross": 1 - px / entry})
        free_from = t[x] + MIN_US                                # the next ask: the first full hour at or after it
    return out


def run_all(ms: dict[str, dict]) -> list[dict]:
    fills = []
    for c, m in ms.items():
        hr = s1.hours(m)
        for d in s1.LEVELS:
            fills += [{"coin": c, **f} for f in simulate(m, d, hr)]
    return sorted(fills, key=lambda f: (f["fill_t"], f["coin"], f["level"]))


def paths(m: dict, fills: list[dict]) -> None:
    """stinkbid_capital.paths with the highs: minutes from LO of fill and exit, every minute's high and close over the entry."""
    for f in fills:
        a, b = (f["fill_t"] - LO) // MIN_US, (f["exit_t"] - LO) // MIN_US
        t = LO + np.arange(a, b + 1, dtype=np.int64) * MIN_US
        i = np.searchsorted(m["t"], t, side="right") - 1
        c = m["c"][i]
        f |= {"a": int(a), "b": int(b), "highs": np.where(m["t"][i] == t, m["h"][i], c) / f["entry"], "closes": c / f["entry"]}


def fund(fills: list[dict], rates: dict[int, float]) -> None:
    """What the short receives over the hold (the long's payment); 0 and known False where no funding is stored."""
    for f in fills:
        got, _, miss = hl.pays(f, rates)
        f |= {"fund": got or 0.0, "known": got is not None, "miss": miss if got is not None else 0}


def priced(fills: list[dict], cost: float, funded: bool = True) -> list[dict]:
    return [f | {"net": f["gross"] + (f["fund"] if funded else 0.0) - cost} for f in fills]


# ---------------------------------------------------------------- the leak check

def decisions(df):
    """The rule from raw minutes as rows (known_us, coin, level, leg, price), each entry and exit at its minute's end."""
    import polars as pl

    from ..leak import checks
    rows = []
    for f in run_all(checks.sb_minutes(df, COINS)):
        c = (f["coin"], f"{f['level']:.2f}")
        rows.append((f["fill_t"] + MIN_US, *c, "entry", f["entry"]))
        if f["how"] != "end":
            rows.append((f["exit_t"] + MIN_US, *c, f"exit {f['how']}", f["exit"]))
    return pl.DataFrame(rows, orient="row", schema={"known_us": pl.Int64, "coin": pl.Utf8, "level": pl.Utf8, "leg": pl.Utf8,
                                                    "price": pl.Float64})


def leak(ms: dict[str, dict], fn=decisions) -> dict:
    """lab.leak on the raw minutes of the registered days, cut at the harness's quantiles and at the last entries and exits."""
    import polars as pl

    from ..leak import _cuts, check
    parts = []
    for c, m in ms.items():
        a, b = np.searchsorted(m["t"], LEAK)
        parts.append(pl.DataFrame({"symbol": c, "open_time_us": m["t"][a:b], "high": m["h"][a:b], "low": m["l"][a:b],
                                   "close": m["c"][a:b], "known_us": m["t"][a:b] + MIN_US}))
    raw = pl.concat(parts)
    out = decisions(raw)
    legs, at = Counter(out["leg"].to_list()), _cuts(raw["known_us"].to_numpy(), 4)
    if not legs["entry"]:
        raise SystemExit(f"{NAME}: no entry in the leak check's days, nothing checked")
    for entry in (True, False):
        for t in out.filter((pl.col("leg") == "entry") == entry)["known_us"].unique().sort().tail(LEAK_LAST).to_list():
            at += [t - MIN_US, t]
    return check(fn, raw, cuts=sorted(set(at)), name=NAME) | {"decisions": dict(legs)}


# ---------------------------------------------------------------- the numbers

def day_sums(fills: list[dict]) -> dict[int, float]:
    by: dict[int, float] = {}
    for f in fills:
        by[f["fill_t"] // DAY_US] = by.get(f["fill_t"] // DAY_US, 0.0) + f["net"]
    return by


def day_t(fills: list[dict]) -> float | None:
    """t of the net summed by UTC day of the fill, over the days with a fill."""
    v = np.array(list(day_sums(fills).values()))
    sd = float(v.std(ddof=1)) if len(v) > 1 else 0.0
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 1e-12 else None


def without_best(fills: list[dict], n: int = BEST_DAYS) -> dict:
    """The n days with the highest summed net, and the mean net a fill without their fills."""
    by = day_sums(fills)
    top = sorted(by, key=lambda d: (-by[d], d))[:n]
    rest = [f["net"] for f in fills if f["fill_t"] // DAY_US not in top]
    return {"days": [[s1._day(d * DAY_US), by[d] * s1.ORDER_USD] for d in top], "net_bps": float(np.mean(rest) * 1e4) if rest else None}


def book(fills: list[dict], ms: dict[str, dict], hi: int = END) -> dict:
    """s1.book for shorts: 600 USD, realized net, open positions marked at every hour's last close."""
    grid = np.arange(LO, hi + 1, HOUR_US, dtype=np.int64)
    eq = np.full(len(grid), CASH)
    if fills:
        by = sorted(fills, key=lambda f: f["exit_t"])
        done, pnl = np.array([f["exit_t"] + MIN_US for f in by]), np.array([s1.ORDER_USD * f["net"] for f in by])
        eq += np.r_[0.0, np.cumsum(pnl)][np.searchsorted(done, grid, side="right")]
        px = {c: s1.marks(m, grid) for c, m in ms.items()}
        for f in fills:
            a, b = np.searchsorted(grid, [f["fill_t"] + MIN_US, f["exit_t"] + MIN_US])
            eq[a:b] += s1.ORDER_USD * (1 - px[f["coin"]][a:b] / f["entry"])
    dd = 1 - eq / np.maximum.accumulate(eq)
    j = int(np.argmax(dd))
    return {"dd": float(dd[j]), "dd_at": s1._day(int(grid[j])), "end_equity": float(eq[-1])}


def account(fills: list[dict], cost: float, n: int) -> dict:
    """The uncapped 1x account by minute: 600 USD, 10 USD an order whatever is open, open shorts at the minute's high; the
    round trip's cost leaves at the entry, the rest comes at the end of the exit minute."""
    q = s1.ORDER_USD
    cnt, size, high, close, cash = np.zeros(n + 1, dtype=int), *(np.zeros(n + 2) for _ in range(4))
    for f in fills:
        a, b = f["a"], f["b"]
        cnt[a:b + 1] += 1
        size[a:b + 1] += q
        high[a:b + 1] += q * f["highs"]
        close[a:b] += q * (1 - f["closes"][:-1])
        close[b] += q * (f["gross"] + f["fund"])
        cash[a] -= q * cost
        cash[b + 1] += q * (f["gross"] + f["fund"])
    base = CASH + np.cumsum(cash)[:n]
    worst, end = base + size[:n] - high[:n], base + close[:n]
    peak = np.maximum.accumulate(np.r_[CASH, end])[:-1]           # before the minute
    fall = (peak - worst) / peak
    on = cnt[:n] > 0
    ratio = np.where(on, worst / np.where(on, high[:n], 1.0), np.inf)
    j, i, z = int(np.argmax(fall)), int(np.argmin(ratio)), int(np.argmax(cnt))
    lost = Counter()
    for f in fills:
        if f["a"] <= j <= f["b"]:
            lost[f["coin"]] += q * (1 - float(f["highs"][j - f["a"]]))

    def at(x):
        return k.stamp(LO + x * MIN_US)
    return {"most": int(cnt[z]), "most_at": at(z), "fall": float(fall[j]), "fall_usd": float(peak[j] - worst[j]), "fall_at": at(j),
            "fall_open": int(cnt[j]), "fall_coins": sorted(([c, v] for c, v in lost.items()), key=lambda x: x[1])[:5],
            "ratio": float(ratio[i]) if on.any() else None, "ratio_at": at(i), "ratio_open": int(cnt[i]), "lowest": float(worst.min()),
            "breach": int((ratio < k.MAINT).sum())}


def weekly(fills: list[dict]) -> np.ndarray:
    v = np.zeros(-(-(END - LO) // WEEK_US))
    for f in fills:
        v[(f["fill_t"] - LO) // WEEK_US] += f["net"]
    return v


def correlations(fills: list[dict], bids: dict[str, list[dict]]) -> dict:
    """Weekly net of the asks against each set of stored bids."""
    x, out = weekly(fills), {}
    for name, fs in bids.items():
        y = weekly(fs)
        ok = x.std() > 0 and y.std() > 0
        out[name] = {"fills": len(fs), "weeks": len(x), "corr": float(np.corrcoef(x, y)[0, 1]) if ok else None,
                     "both_down": int(((x < 0) & (y < 0)).sum()), "asks_down": int((x < 0).sum()), "bids_down": int((y < 0).sum())}
    return out


def judge(fills: list[dict], dd: float) -> dict:
    """The seven bars on fills that carry the judged net; dd: the book's drawdown."""
    s, t, best = s1.stats(fills), day_t(fills), without_best(fills)
    parts = [{"part": f"{s1._day(a)} to {s1._day(b - 1)}", **s1.stats([f for f in fills if a <= f["fill_t"] < b])} for a, b in PARTS]
    up = [p["fills"] > 0 and p["pnl_usd"] > 0 for p in parts]
    coins = {c: s1.stats([f for f in fills if f["coin"] == c]) for c in COINS}
    big = [c for c, x in coins.items() if x["fills"] >= COIN_FILLS]
    pos = [c for c in big if coins[c]["pnl_usd"] > 0]
    n = s1._n
    rules = [(f"(a) at least {MIN_FILLS} fills", f"{s['fills']:,}", s["fills"] >= MIN_FILLS),
             (f"(b) mean net above {MIN_NET_BPS:.0f} bps a fill", n(s["net_bps"], "{:+.1f}"), s["net_bps"] is not None and s["net_bps"] > MIN_NET_BPS),
             (f"(c) t above {MIN_T:.0f}, fills summed by day", n(t, "{:.2f}"), t is not None and t > MIN_T),
             (f"(d) net above 0 in at least {MIN_PARTS} of 4 equal parts, the last among them",
              f"{sum(up)} of 4, the last {'above' if up[-1] else 'not above'} 0", sum(up) >= MIN_PARTS and up[-1]),
             (f"(e) at least {COIN_SHARE:.0%} of the coins with {COIN_FILLS} or more fills positive",
              f"{len(pos)} of {len(big)}" + (f" ({len(pos) / len(big):.0%})" if big else ""), bool(big) and len(pos) >= COIN_SHARE * len(big)),
             (f"(f) drawdown of the {CASH:.0f} USD book under {MAX_DD:.0%}", f"{dd:.1%}", dd < MAX_DD),
             (f"(g) mean net above 0 without the best {BEST_DAYS} days", n(best["net_bps"], "{:+.1f}"),
              best["net_bps"] is not None and best["net_bps"] > 0)]
    return {"pass": all(ok for *_, ok in rules), "rules": [{"rule": r, "value": v, "pass": bool(ok)} for r, v, ok in rules],
            "pooled": s, "t": t, "days": len(day_sums(fills)), "best": best, "parts": parts, "coins": coins}


# ---------------------------------------------------------------- the run

FIELDS = ("coin", "level", "fill_t", "entry", "exit_t", "exit", "how", "gross")


def stored_bids(fills: list[dict]) -> dict:
    """S1's and X17's stored judged fills that were out before END, and whether S1's code gives them again on these minutes."""
    out = {}
    for name, coins in (("stinkbid_s1", s1.COINS), ("stinkbid_x17", x17.COINS)):
        old = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))["fills"]
        old, new = ([{x: f[x] for x in (*FIELDS, "net")} for f in sorted(fs, key=lambda f: (f["fill_t"], f["coin"], f["level"]))
                     if f["fill_t"] >= LO and f["exit_t"] < END and f["how"] != "end" and f["coin"] in coins] for fs in (old, fills))
        out[name] = {"stored": len(old), "equal": bool(old) and old == new, "fills": old}
    return out


def run(root: Path) -> dict:
    from .. import metrics
    from ..leak import reason
    ms = {c: load(c, root / "hist" / "binance_spot" / "klines_1m") for c in COINS}
    old = stored_bids(s1.run_all(ms))
    if not all(v["equal"] for v in old.values()):
        raise SystemExit(f"{NAME}: S1's code does not give the stored fills again, no number computed")
    metrics.register([TRIAL])                                     # before any number of the asks
    lk = leak(ms)
    if not lk["ok"]:
        raise SystemExit(f"{NAME}: {reason(lk)}, no number computed")
    every = run_all(ms)
    fills = [f for f in every if f["fill_t"] >= LO]
    for c, m in ms.items():
        own = [f for f in fills if f["coin"] == c]
        paths(m, own)
        fund(own, hl.funding(root, c))
    before = [f | {"fund": 0.0} for f in every if f["fill_t"] < LO]
    n, nets = (END - LO) // MIN_US, {x: priced(fills, v) for x, v in COSTS.items()}
    bare, thin = priced(fills, COSTS[JUDGED], False), nets[JUDGED]
    bids = {s: [f | {"net": f["gross"] - COSTS[JUDGED]} for f in v["fills"]] for s, v in old.items()}
    bids["both"] = [f for v in bids.values() for f in v]
    known = [f for f in fills if f["known"]]
    worst = sorted(thin, key=lambda f: f["net"])[:WORST]
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIAL["id"], "pool": metrics.trial_pool()["n_trials"],
            "again": {s: v["stored"] for s, v in old.items()}, "leak": {x: lk[x] for x in ("ok", "runs", "cuts", "decisions")},
            "verdict": judge(thin, book(thin, ms)["dd"]), "bare": judge(bare, book(bare, ms)["dd"]),
            "costs": {x: s1.stats(fs) | {"t_day": day_t(fs), "book": book(fs, ms)} for x, fs in nets.items()},
            "levels": {f"{d:.0%}": {x: s1.stats([f for f in fs if f["level"] == d]) for x, fs in nets.items()} for d in s1.LEVELS},
            "windows": [{"window": w, **s1.stats([f for f in thin if a <= f["fill_t"] < b])} for w, a, b in k.WINDOWS[:2]],
            "funding": {"missing": len(fills) - len(known), "share": 1 - len(known) / len(fills) if fills else None,
                        "part_hours": sum(f["miss"] for f in known), "bps_known": float(np.mean([f["fund"] for f in known]) * 1e4) if known else None,
                        "bps_all": float(np.mean([f["fund"] for f in fills]) * 1e4) if fills else None,
                        "paid": sum(f["fund"] < 0 for f in known)},
            "account": account(fills, COSTS[JUDGED], n), "correlation": correlations(thin, bids), "carried": sum(f["exit_t"] >= LO for f in before),
            "worst": [{x: f[x] for x in (*FIELDS, "fund", "net")} | {"top": float(f["highs"].max() - 1)} for f in worst],
            "before": {"from": {c: s1._day(int(m["t"][0])) for c, m in ms.items()}, **{x: s1.stats(priced(before, v)) for x, v in COSTS.items()}},
            "fills": [[f["coin"], f["level"], f["fill_t"] // MIN_US, f["exit_t"] // MIN_US, f["how"], round(f["gross"] * 1e4, 4),
                       round(f["fund"] * 1e4, 4) if f["known"] else None] for f in fills]}


# ---------------------------------------------------------------- the results file

HEAD = f"""# Stink asks: S1's rule mirrored to the sell side, result

Pre-registered in `{PREREG}` (committed first). Code: `lab.experiments.{NAME}`, the second program
`lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _row(name: str, s: dict) -> list:
    n = s1._n
    return [name, f"{s['fills']:,}", n(s["net_bps"], "{:+.1f}"), n(s["gross_bps"], "{:+.1f}"), n(s["pnl_usd"], "{:+.2f}"),
            n(s["tp_share"], "{:.0%}"), n(s["worst_bps"], "{:,.0f}")]


def markdown(o: dict) -> str:
    n, tab, v, fu, ac = s1._n, k._tab, o["verdict"], o["funding"], o["account"]
    cols = ["fills", "net bps a fill", "gross bps", "net USD (10 USD orders)", "take profit", "worst bps"]
    out = [f"Generated {o['generated']}. Binance spot 1 minute bars of 20 coins, files before 2026-07 only; fills 2022-12-01 to 2026-06-30. "
           f"One trial, `{o['trial']}`; R5's pool {o['pool']:,}.", "", f"**Verdict: {'PASS' if v['pass'] else 'FAIL'}** (20 bps a round trip, "
           "with funding where it is stored).", ""]
    out += tab(["bar", "value", "holds", "without funding", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no", b["value"], "yes" if b["pass"] else "no"]
                                                                       for r, b in zip(v["rules"], o["bare"]["rules"])])
    out += ["", "The columns without funding decide nothing. Best days by summed net: " + ", ".join(f"{d} ({x:+.2f} USD)" for d, x in v["best"]["days"])
            + f"; {v['days']:,} days with a fill.", "", "Before any number: S1's code on these minutes gives " + " and ".join(
                f"{x:,} ({s})" for s, x in o["again"].items()) + f" stored fills that were out before 2026-07-01 again, equal in every field. `lab.leak`: clean, "
            f"{o['leak']['runs']} runs at {len(o['leak']['cuts'])} cuts over {o['leak']['decisions']['entry']:,} entries and "
            f"{sum(x for y, x in o['leak']['decisions'].items() if y != 'entry'):,} exits.", "", "## Costs and funding", ""]
    out += tab(["round trip", *cols, "t by day", "book drawdown", f"end of {CASH:.0f} USD"], [
        [*_row(f"{x} bps", s), n(s["t_day"], "{:.2f}"), f"{s['book']['dd']:.1%} ({s['book']['dd_at']})", f"{s['book']['end_equity']:,.2f}"]
        for x, s in o["costs"].items()])
    out += ["", f"Funding: {fu['missing']:,} of {v['pooled']['fills']:,} fills ({n(fu['share'], '{:.0%}')}) lie in a time without stored funding and count 0; "
            f"{fu['part_hours']} single hours were filled with the hold's mean. The short receives {n(fu['bps_known'], '{:+.2f}')} bps a fill where it is "
            f"stored ({n(fu['bps_all'], '{:+.2f}')} over all) and pays in {fu['paid']:,} of these fills.", "", "## Parts, windows and levels (not judged but for the parts' sign, 20 bps)", ""]
    out += tab(["", *cols], [_row(p["part"], p) for p in v["parts"]] + [_row("pooled", v["pooled"])] + [_row(w["window"], w) for w in o["windows"]]
               + [_row(f"level {d}, {x} bps", s) for d, z in o["levels"].items() for x, s in z.items()])
    out += ["", "## Coins (not judged one by one, 20 bps)", ""] + tab(["coin", *cols], [_row(c, s) for c, s in v["coins"].items()])
    out += ["", f"## The {WORST} worst fills", ""]
    out += tab(["coin", "level", "filled (UTC)", "covered (UTC)", "entry", "cover", "by", "highest in the hold", "net bps"], [
        [f["coin"], f"{f['level']:.0%}", k.stamp(f["fill_t"]), k.stamp(f["exit_t"]), f"{f['entry']:.6g}", f"{f['exit']:.6g}", f["how"],
         f"{f['top']:+.1%}", f"{f['net'] * 1e4:,.0f}"] for f in o["worst"]])
    out += ["", "## Open at once, and the uncapped 1x account at the highs", "", f"Most open at once: {ac['most']} of {k.SLOTS} ({ac['most_at']} UTC).", "",
            f"{CASH:.0f} USD, 10 USD an order, 20 bps, marked at every minute's high. Worst minute {ac['fall_at']} UTC: {ac['fall']:.1%} "
            f"({ac['fall_usd']:,.2f} USD) under the peak with {ac['fall_open']} open, most lost in "
            + ", ".join(f"{c} {x:+.2f} USD" for c, x in ac["fall_coins"]) + f". Lowest equity over open notional {n(ac['ratio'], '{:.1%}')} "
            f"({ac['ratio_at']}, {ac['ratio_open']} open); {ac['breach']} minutes under the {k.MAINT:.0%} stand-in for a liquidation. Lowest equity {ac['lowest']:,.2f} USD.",
            "", "## Weekly correlation with the stink bids", "", "Net summed by 7 days from 2022-12-01, 20 bps; the bids as stored, without funding.", ""]
    out += tab(["stored fills of", "fills", "weeks", "correlation", "weeks below 0: asks", "bids", "both"], [
        [s, f"{c['fills']:,}", c["weeks"], n(c["corr"], "{:+.2f}"), c["asks_down"], c["bids_down"], c["both_down"]] for s, c in o["correlation"].items()])
    b = o["before"]
    out += ["", "## Before 2022-12 (reported only, no funding stored)", "", "From " + ", ".join(f"{c} {d}" for c, d in b["from"].items() if d < s1._day(LO))
            + " to 2022-11-30.", ""] + tab(["round trip", *cols], [_row(f"{x} bps", b[x]) for x in COSTS])
    out += ["", "## What follows", "", ("All bars hold: a registration for a forward paper record on Hyperliquid's own minutes is proposed to the owner, no money."
            if v["pass"] else "A bar fails: the idea ends here. No single level or coin is rescued, no other level or exit is tried. F1, F2 and C1 stay as they are."), ""]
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
        out.write_text(dump(run(data.ROOT)), encoding="utf-8")
    print(write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD).read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
