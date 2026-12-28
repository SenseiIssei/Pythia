"""After a market-wide crash hour, long the coins that fell furthest beyond their beta, against BTC.

Pre-registered in results/cascade_residual_prereg.md; events in results/cascade_residual_events.csv, results in
results/cascade_residual.md and .json.

    python -m lab.experiments.cascade_residual --events     the event table, no return after an event's hour
    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.cascade_residual     the one run, on the committed table
    python -m lab.experiments.cascade_residual --report     results/cascade_residual.md again from the .json

Hour t is the bar that opens at t. An event: the median return in t of the 100 most liquid coins with a listed Binance perp is -4 % or
lower, at most one in 24 hours. The picks are the 10 lowest residuals (return less 28-day beta times BTC's), the control the 10 nearest
zero of the rest. In at the close of t + 1, out at that of t + 25, the coins long and BTC short for the same notional N, funding on both
legs. Order of the run: the events (equal to the committed table), the stop under 100, the leak checks on the choice, the trial, the
returns. Reads the stored files only (<data>/hist/binance_spot/klines_1h, hist/binance_um, free/perps_all), none from 2026-07 on. One
counted trial. No account, key, order or book.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics, universe
from ..collect import pit
from . import director_common as dc
from . import upbit_listing_fade as U
from .korea_volume_fade import clustered_t
from .picks_ls import perp_base
from .upbit_fade_control import NEVER

NAME = "cascade_residual"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
HOUR_US, DAY_US = 3_600_000_000, pit.DAY_US
START, CUT = date(2020, 1, 1), date(2026, 7, 1)     # the archive's first day; nothing from CUT on is read
GAP_H, JUMP = 72, math.log(10)                      # another coin: more than 3 days without a bar, or tenfold
ALIAS = {"LUNA2": "LUNA", "DODOX": "DODO", "RAYSOL": "RAY"}     # a perp's ticker where the spot pair's differs
OUT = {s[:-4] for s in NEVER} | set(universe.NOT_COINS)
WIN, MIN_RET, TOP, LEAST = 672, 640, 100, 20
FALL, APART, K = -0.04, 24, 10
ENTRY, HOLD = 1, 24                                 # bars after t: in at the close of t + 1, out at that of t + 25
MIN_EVENTS = 100
COST, STRESS = 0.0040, 0.0060                       # 30 bps a round trip on the coins (stress 50) and 10 on BTC, of N
HL_FROM = "2023"
BAR = {"mean": 0.0060, "t": 3.0, "diff_t": 2.0}
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
COLS = ["event", "week", "coins", "median", "btc", "picks", "picks_residual", "control", "control_residual"]


# ---------------------------------------------------------------- the data

def files(root: Path, kind: str, symbol: str) -> list[Path]:
    """The stored files of a symbol up to 2026-06 (their names start with the month)."""
    return [p for p in sorted((root / "hist" / kind / f"symbol={symbol}").glob("*.parquet")) if p.stem[:7] < str(CUT)[:7]]


def coins(root: Path) -> dict[str, tuple[str, list[str]]]:
    """{coin: (spot symbol, its perps)} of every coin that has both, BTC among them."""
    perps: dict[str, list[str]] = {}
    for p in sorted((root / "hist/binance_um/klines_1d").glob("symbol=*USDT")):
        b = perp_base(p.name[7:])
        perps.setdefault(ALIAS.get(b, b), []).append(p.name[7:])
    out = {}
    for p in sorted((root / "hist/binance_spot/klines_1h").glob("symbol=*USDT")):
        s, b = p.name[7:], perp_base(p.name[7:])
        if b in perps and (b == "BTC" or not {b, s[:-4]} & OUT):
            out[b] = (s, perps[b])
    return out


def lives(row: np.ndarray, close: np.ndarray) -> np.ndarray:
    """The life each bar belongs to, 0, 1, ...: a reused or redenominated ticker starts another."""
    return np.concatenate([[0], np.cumsum((np.diff(row) > GAP_H) | (np.abs(np.diff(np.log(close))) > JUMP))])


def _read(paths: list[Path], cols: list[str]) -> pl.DataFrame:
    lo, hi = pit.us_of(START), pit.us_of(CUT)
    d = pl.concat([pl.read_parquet(p, columns=cols) for p in paths], how="vertical_relaxed")
    return d.filter((pl.col(cols[0]) >= lo) & (pl.col(cols[0]) < hi)).unique(cols[0], keep="first").sort(cols[0])


def _coin(root: Path, spot: str, perps: list[str]) -> tuple:
    """One coin's raw rows: (hour row, close, quote volume), rows of 23:00 of days its perp traded, (row, rate) of settlements."""
    lo, none = pit.us_of(START), np.zeros(0, dtype=np.int64)
    f = files(root, "binance_spot/klines_1h", spot)
    if not f:
        return None, none, (none, none)
    h = _read(f, ["open_time_us", "close", "volume", "quote_volume"]).filter(pl.col("volume") > 0)
    day, rows, rates = [none], [none], [np.zeros(0)]
    for s in perps:
        on = none
        if k := files(root, "binance_um/klines_1d", s):
            d = _read(k, ["open_time_us", "volume"]).filter(pl.col("volume") > 0)
            on = (d["open_time_us"].to_numpy() - lo) // DAY_US
            day.append(on * 24 + 23)
        if k := files(root, "binance_um/funding", s):
            d = _read(k, ["funding_time_us", "funding_rate"]).filter(pl.col("funding_rate").is_not_null())
            d = d.with_columns(m=(pl.col("funding_time_us") + 30_000_000) // 60_000_000).unique("m", keep="first").sort("m")
            r = (d["m"].to_numpy() * 60_000_000 - 1 - lo) // HOUR_US            # on the hour: the bar that closes then
            live = np.isin(r // 24 - np.arange(5)[:, None], on).any(0)          # RAYUSDT's go on beside RAYSOLUSDT's after its end
            rows.append(r[live])
            rates.append(d["funding_rate"].to_numpy()[live])
    return ((h["open_time_us"].to_numpy() - lo) // HOUR_US, h["close"].to_numpy(), h["quote_volume"].to_numpy()), \
        np.concatenate(day), (np.concatenate(rows), np.concatenate(rates))


def panel(root: Path) -> dict:
    """Hour x coin arrays: close and qv (NaN without a bar), perp (true in the last hour of a day with a perp bar), fund the rates
    settled in the bar's hour, its end included, n_f whether there was one. BTC is the first column, X~0 an older life of X's ticker."""
    C = coins(root)
    order = ["BTC", *sorted(c for c in C if c != "BTC")]
    with ThreadPoolExecutor(6) as ex:
        raw = list(ex.map(lambda c: _coin(root, *C[c]), order))
    cols = []
    for c, (h, day, paid) in zip(order, raw):
        if h is None or not len(h[0]):
            continue
        g = np.zeros(len(h[0]), dtype=int) if c == "BTC" else lives(h[0], h[1])
        cols += [(c if k == g[-1] else f"{c}~{k}", [x[g == k] for x in h], day, paid) for k in range(g[-1] + 1)]
    T = (CUT - START).days * 24
    out = {"days": pit.us_of(START) + np.arange(T, dtype=np.int64) * HOUR_US, "names": [c[0] for c in cols]}
    for a, fill in (("close", np.nan), ("qv", np.nan), ("fund", 0.0), ("perp", False), ("n_f", False)):
        out[a] = np.full((T, len(cols)), fill)
    for j, (_, (r, close, qv), day, (at, rate)) in enumerate(cols):
        out["close"][r, j], out["qv"][r, j], out["perp"][day, j] = close, qv, True
        ok = (at >= 0) & (at < T)
        np.add.at(out["fund"][:, j], at[ok], rate[ok])
        out["n_f"][at[ok], j] = True
    return out


# ---------------------------------------------------------------- the events and the picks (no return after hour t)

def at(D: dict, names: list[str], t: int) -> dict | None:
    """The universe in hour t with its median return, from the rows t - 673 to t. None when no event is possible in t."""
    if t < WIN:
        return None
    lo, day = max(t - WIN - 1, 0), t // 24 * 24     # the arrays start at a midnight
    c = D["close"][lo: t + 1]
    with np.errstate(invalid="ignore"):
        r = c[1:] / c[:-1] - 1                      # the last row is t's
    ok = np.isfinite(r[-1]) & (np.isfinite(r[:-1]).sum(0) >= MIN_RET)
    ok &= D["perp"][max(day - 96, 0): day].any(0) & D["n_f"][t - 24: t].any(0)
    ok[0] = False                                   # BTC, the hedge
    js = np.flatnonzero(ok)
    if len(js) < LEAST or not np.isfinite(r[-1, 0]):
        return None
    vol = np.nansum(D["qv"][t - WIN: t][:, js], axis=0)
    js = js[sorted(range(len(js)), key=lambda i: (-vol[i], names[js[i]]))[:TOP]]
    return {"js": js, "r": r, "median": float(np.median(r[-1, js]))}


def picks(m: dict, names: list[str]) -> dict:
    """The 10 lowest residuals and, of the rest, the 10 nearest zero."""
    b, now = m["r"][:-1, 0], m["r"][-1]
    res = {}
    for j in m["js"]:
        y = m["r"][:-1, j]
        ok = np.isfinite(b) & np.isfinite(y)
        x = b[ok] - b[ok].mean()
        res[int(j)] = float(now[j] - (x @ y[ok]) / (x @ x) * now[0])
    low = sorted(res, key=lambda j: (res[j], names[j]))[:K]
    near = sorted((j for j in res if j not in low), key=lambda j: (abs(res[j]), names[j]))[:K]
    return {"picks": low, "control": near, "res": res}


def events(D: dict, names: list[str]) -> list[dict]:
    """Every event in time order, with its universe, picks and control."""
    c = D["close"]
    few = np.zeros(len(c), dtype=int)
    with np.errstate(invalid="ignore"):             # a median at -4 % needs half of at least 20 coins there
        few[1:] = (c[1:] / c[:-1] - 1 <= FALL + 1e-9).sum(1)
    out, last = [], -APART
    for t in np.flatnonzero(few >= LEAST // 2):
        if t - last < APART or t < WIN:
            continue
        m = at(D, names, int(t))
        if m and m["median"] <= FALL:
            last = int(t)
            out.append({"t": last, "coins": len(m["js"]), "median": m["median"], "btc": float(m["r"][-1, 0]), **picks(m, names)})
    return out


def taken(D: dict, ev: list[dict]) -> list[dict]:
    """The events that can be traded: BTC has the entry's bar, and the exit closes before the lockbox."""
    T = len(D["close"])
    return [e for e in ev if e["t"] + ENTRY + HOLD < T and np.isfinite(D["close"][e["t"] + ENTRY, 0])]


def book(D: dict, names: list[str]) -> np.ndarray:
    """The choice as an array for the leak check: k for the k-th pick in the event's hour, -k for the k-th control coin."""
    W = np.zeros(D["close"].shape, dtype=np.int8)
    for e in events(D, names):
        W[e["t"], e["picks"]] = np.arange(1, K + 1)
        W[e["t"], e["control"]] = -np.arange(1, K + 1)
    return W


def choice(D: dict, names: list[str], t: int) -> np.ndarray:
    """The same array with the hour t alone, the 24 hours since the last event not asked."""
    W = np.zeros(D["close"].shape, dtype=np.int8)
    m = at(D, names, t)
    if m and m["median"] <= FALL:
        p = picks(m, names)
        W[t, p["picks"]], W[t, p["control"]] = np.arange(1, K + 1), -np.arange(1, K + 1)
    return W


def stamp(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")


def week(us: int) -> str:
    """The Monday of an hour's week."""
    d = pit.day_of(us)
    return str(date.fromordinal(d.toordinal() - d.weekday()))


def table(D: dict, names: list[str]) -> list[dict]:
    """The rows of the event table."""
    f = lambda e, k: " ".join(f"{e['res'][j]:.6f}" for j in e[k])       # noqa: E731
    return [{"event": stamp(int(D["days"][e["t"]])), "week": week(int(D["days"][e["t"]])), "coins": str(e["coins"]), "median": f"{e['median']:.6f}",
             "btc": f"{e['btc']:.6f}", "picks": " ".join(names[j] for j in e["picks"]), "picks_residual": f(e, "picks"),
             "control": " ".join(names[j] for j in e["control"]), "control_residual": f(e, "control")} for e in taken(D, events(D, names))]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_events(path: Path = EVENTS) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def leak(D: dict, names: list[str], ev: list[dict], fn=book, one=choice) -> dict:
    """lab.leak on the whole choice at the first, middle and last event, an hour before each and the harness's quantiles, and on
    every event's choice from its own 28 days."""
    from ..leak import _cuts, check
    X = {k: D[k] for k in ("days", "close", "qv", "perp", "n_f")}
    key = [ev[0]["t"], ev[len(ev) // 2]["t"], ev[-1]["t"]]
    cuts = sorted({*_cuts(np.arange(len(X["days"])), 4), *key, *(t - 1 for t in key)})

    def near(e: dict) -> dict:
        a = max((e["t"] - WIN - 1) // 24 * 24, 0)               # from a midnight on, to a day after the exit
        Z = {k: v[a: e["t"] + 49] for k, v in X.items()}
        w = choice(Z, names, e["t"] - a)[e["t"] - a]
        if [int(np.flatnonzero(w == k)[0]) for k in range(1, K + 1) if (w == k).any()] != e["picks"]:
            raise SystemExit(f"{NAME}: {stamp(int(D['days'][e['t']]))} has other picks from its own 28 days")
        return check(lambda z: one(z, names, e["t"] - a), Z, cuts=[e["t"] - a], seed=e["t"], name=NAME)
    with ThreadPoolExecutor(3) as ex:                           # a cut each: every run holds its own copy of the arrays
        whole = list(ex.map(lambda i: check(lambda x: fn(x, names), X, cuts=[cuts[i]], seed=i, name=NAME), range(len(cuts))))
        each = list(ex.map(near, ev))
    bad = [r for r in whole + each if not r["ok"]]
    return {"ok": not bad, "runs": sum(r["runs"] for r in whole), "cuts": [c for r in whole for c in r["cuts"]],
            "event_runs": sum(r["runs"] for r in each), "events": len(each), "bad": bad[0] if bad else None}


# ---------------------------------------------------------------- the returns

def leg(P: dict, j: int, e: int, x: int) -> dict | None:
    """One coin from the close of row e to its last close up to row x: price, and the funding a long pays, over the entry. None
    without a bar on e."""
    c = P["close"][e: x + 1, j]
    if not np.isfinite(c[0]):
        return None
    on = np.flatnonzero(np.isfinite(c))
    end = int(on[-1])
    held = c[np.maximum.accumulate(np.where(np.isfinite(c), np.arange(len(c)), 0))][: end + 1]
    return {"px": float(held[-1] / c[0] - 1), "fund": float((P["fund"][e + 1: e + end + 1, j] * held[1:]).sum() / c[0]),
            "early": end < x - e, "unpaid": not P["n_f"][e + 1: x + 1, j].any()}


def trade(P: dict, js: list[int], t: int) -> dict | None:
    """The coins js of the event in row t long in equal parts, BTC short, as shares of N before costs. None when no coin opens."""
    e, x = t + ENTRY, t + ENTRY + HOLD
    got = [r for j in js if (r := leg(P, j, e, x))]
    if not got:
        return None
    b, mean = leg(P, 0, e, x), lambda k: float(np.mean([r[k] for r in got]))
    out = {"coin_px": mean("px"), "btc_px": -b["px"], "coin_fund": -mean("fund"), "btc_fund": b["fund"]}
    return {**out, "gross": sum(out.values()), "opened": len(got), "early": sum(r["early"] for r in got), "unpaid": sum(r["unpaid"] for r in got)}


# ---------------------------------------------------------------- the reading

def t_week(x: np.ndarray, weeks: list[str]) -> float:
    return clustered_t([{"day": w, "net": float(v)} for w, v in zip(weeks, x)]) or 0.0


def judge(net: np.ndarray, control: np.ndarray, weeks: list[str], hl: np.ndarray) -> dict:
    """The six bars. net and control in time order after COST, hl the net with Hyperliquid's coins only (since 2023, no NaN)."""
    n, d = len(net), net - control
    v = {"events": n, "weeks": len(set(weeks)), "mean": float(net.mean()), "t": t_week(net, weeks),
         "halves": [float(net[: n // 2].mean()), float(net[n // 2:].mean())], "diff": float(d.mean()), "diff_t": t_week(d, weeks),
         "without3": float(np.sort(net)[:-3].mean()), "hl": float(hl.mean()) if len(hl) else 0.0, "hl_events": len(hl)}
    b = lambda x: f"{x * 1e4:+.0f} bps"     # noqa: E731
    v["rules"] = [{"rule": r, "value": s, "pass": bool(ok)} for r, s, ok in (
        ("1. mean net above 60 bps an event", b(v["mean"]), v["mean"] > BAR["mean"]),
        ("2. t clustered by week above 3", f"{v['t']:.2f}", v["t"] > BAR["t"]),
        ("3. both halves above 0", " / ".join(b(h) for h in v["halves"]), min(v["halves"]) > 0),
        ("4. difference to the control above 0, t above 2", f"{b(v['diff'])}, t {v['diff_t']:.2f}", v["diff"] > 0 and v["diff_t"] > BAR["diff_t"]),
        ("5. mean above 0 without the three best events", b(v["without3"]), v["without3"] > 0),
        ("6. since 2023 with Hyperliquid's coins above 0", f"{b(v['hl'])}, {v['hl_events']} events", v["hl"] > 0))]
    v["pass"] = all(r["pass"] for r in v["rules"])
    return v


def brief(rows: list[dict]) -> dict:
    x, c = np.array([r["net"] for r in rows]), np.array([r["control_net"] for r in rows])
    w = [r["week"] for r in rows]
    return {"events": len(x), "won": int((x > 0).sum()), "mean": float(x.mean()), "median": float(np.median(x)), "t": t_week(x, w),
            "control": float(c.mean()), "control_t": t_week(c, w)}


# ---------------------------------------------------------------- the run

def on_hl(spans: dict, name: str, d: date) -> bool:
    c = name.split("~")[0]
    return U.live_on(spans, c, d) and U.live_on(spans, c, d - timedelta(days=1))


def run(root: Path) -> dict:
    from ..leak import reason
    P = panel(root)
    names = P["names"]
    ev = taken(P, events(P, names))
    if (rows := table(P, names)) != read_events():
        raise SystemExit(f"{NAME}: the events are not those of {EVENTS.name}, no number computed")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trial": TRIALS[0]["id"], "found": len(ev)}
    if len(ev) < MIN_EVENTS:
        return out | {"stopped": f"{len(ev)} events, {MIN_EVENTS} needed: no return computed"}
    lk = leak(P, names, ev)
    if not lk["ok"]:
        raise SystemExit(f"{NAME}: {reason(lk['bad'])}, no number computed")
    metrics.register(TRIALS)                                            # before any number
    hl = U.venue_days(root)["hyperliquid"]
    done = []
    for e, r in zip(ev, rows):
        d = date.fromisoformat(r["event"][:10])
        a, c = trade(P, e["picks"], e["t"]), trade(P, e["control"], e["t"])
        there = [j for j in e["picks"] if on_hl(hl, names[j], d)]
        h = trade(P, there, e["t"]) if there else None
        done.append({"event": r["event"], "week": r["week"], "coins": e["coins"], "median": e["median"], "btc": e["btc"], "picks": r["picks"],
                     "residual": float(np.mean([e["res"][j] for j in e["picks"]])), **a, "net": a["gross"] - COST, "control": r["control"],
                     "control_net": c["gross"] - COST, "control_px": c["coin_px"], "hl": len(there), "hl_net": h["gross"] - COST if h else None})
    net, con = (np.array([r[k] for r in done]) for k in ("net", "control_net"))
    v = judge(net, con, [r["week"] for r in done], np.array([r["hl_net"] for r in done if r["event"] >= HL_FROM and r["hl_net"] is not None]))
    day = np.array([pit.us_of(date.fromisoformat(r["event"][:10])) // DAY_US for r in done])
    daily = np.bincount(day - day[0], weights=net)                      # days without an event are 0
    pool = metrics.trial_pool()
    spans = [(y, [r for r in done if r["event"][:4] == y]) for y in sorted({r["event"][:4] for r in done})]
    spans += [("in sample, to 2023", [r for r in done if r["event"] < "2024"]), ("validation, 2024 to 2026-06", [r for r in done if r["event"] >= "2024"])]
    return out | {"verdict": v, "stress": float(net.mean() - STRESS + COST), "pool": pool["n_trials"], "dsr": metrics.dsr(daily, pool), "leak": lk,
                  "all": brief(done), "spans": [{"span": k, **brief(z)} for k, z in spans if z], "events": done}


# ---------------------------------------------------------------- the results file

HEAD = f"""# After a crash hour, long the coins that fell furthest beyond their beta, against BTC: result

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv` (committed before the trade's code).
Code: `lab.experiments.{NAME}`, the second program `lab.experiments.{NAME}_check`, tests `tests/test_{NAME}.py`. The tables below the
marker are generated.
"""


def _b(x: float) -> str:
    return f"{x * 1e4:+,.0f}"


def _tab(cols: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def markdown(o: dict) -> str:
    out = [f"Generated {o['generated']}. Binance spot, hourly closes, events 2020-02 to 2026-06; nothing from 2026-07-01 on read.", ""]
    if "stopped" in o:
        return "\n".join(out + [f"**Stopped at the count: {o['stopped']}.**"]) + "\n"
    v, ev, a, lk = o["verdict"], o["events"], o["all"], o["leak"]
    mean = lambda k: float(np.mean([r[k] for r in ev]))      # noqa: E731
    out += [f"One trial, `{o['trial']}`; R5's pool {o['pool']:,}.", "",
            f"**Verdict: {'PASS' if v['pass'] else 'FAIL'}** (40 bps an event, bps of one leg's notional, {v['events']} events in {v['weeks']} weeks).", ""]
    out += _tab(["bar", "value", "holds"], [[r["rule"], r["value"], "yes" if r["pass"] else "no"] for r in v["rules"]])
    out += ["", f"At 60 bps an event (50 on the coins) the mean is {_b(o['stress'])} bps. {a['won']} of {a['events']} events win, the median is {_b(a['median'])}. "
            f"The control makes {_b(a['control'])} (t {a['control_t']:.2f}). DSR of the daily series over the pool {o['dsr']:.3f} (higher is better, pass at "
            f"0.95). `lab.leak`: clean, {lk['runs']} runs of the whole choice at {len(lk['cuts'])} cuts and {lk['event_runs']} at the {lk['events']} events.",
            "", "## What it is made of (not judged, means an event in bps)", ""]
    out += _tab(["coins, price", "BTC short, price", "coins, funding", "BTC, funding", "costs", "net", "the control's coins, price"],
                [[_b(mean(k)) for k in ("coin_px", "btc_px", "coin_fund", "btc_fund")] + [_b(-COST), _b(v["mean"]), _b(mean("control_px"))]])
    out += ["", f"In the event's hour the median coin fell {-mean('median'):.1%}, BTC {-mean('btc'):.1%}, and the picks {-mean('residual'):.1%} more than their "
            f"beta explains. Of {K * len(ev):,} picks {K * len(ev) - sum(r['opened'] for r in ev)} were not opened, {sum(r['early'] for r in ev)} closed before the exit's "
            f"hour, {sum(r['unpaid'] for r in ev)} have no stored settlement. Hyperliquid listed {sum(r['hl'] for r in ev if r['event'] >= HL_FROM):,} of the "
            f"{K * sum(r['event'] >= HL_FROM for r in ev):,} picks since 2023.", "", "## Years and windows", ""]
    out += _tab(["", "events", "won", "mean net bps", "median", "t", "control", "t"], [
        [s["span"], s["events"], s["won"], _b(s["mean"]), _b(s["median"]), f"{s['t']:.2f}", _b(s["control"]), f"{s['control_t']:.2f}"] for s in o["spans"]])
    order = sorted(ev, key=lambda r: r["net"])
    out += ["", "## The five best and worst events", ""] + _tab(["", "event (UTC)", "median coin", "BTC", "picks", "coins", "BTC short", "net bps", "control"], [
        [w, r["event"], f"{r['median']:+.1%}", f"{r['btc']:+.1%}", r["picks"], f"{r['coin_px']:+.1%}", f"{r['btc_px']:+.1%}", _b(r["net"]), _b(r["control_net"])]
        for w, q in (("best", order[-5:][::-1]), ("worst", order[:5])) for r in q])
    out += ["", "## What follows", "", "All bars hold: a paper book is proposed under its own registration, no money." if v["pass"] else
            "A bar fails: the idea ends here. No other threshold, holding time or number of coins is tried."]
    return "\n".join(out) + "\n"


def dump(o: dict) -> str:
    """The .json, an event a line."""
    head = json.dumps({k: v for k, v in o.items() if k != "events"}, indent=1, default=float)
    rows = o.get("events", [])
    return head[:-2] + ',\n "events": [\n' + ",\n".join(json.dumps(r, default=float, ensure_ascii=False) for r in rows) + "\n]\n}\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        P = panel(U.data_root())
        rows = table(P, P["names"])
        write_events(rows)
        days = sorted({r["event"][:10] for r in rows})
        print(f"{len(rows)} events on {len(days)} days in {len({r['week'] for r in rows})} weeks, {MIN_EVENTS} needed")
        for y in sorted({d[:4] for d in days}):
            print(f"  {y}: {sum(r['event'][:4] == y for r in rows)}")
        return 0
    if "--report" not in argv:
        out.write_text(dump(run(U.data_root())), encoding="utf-8")
    print(dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD).read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
