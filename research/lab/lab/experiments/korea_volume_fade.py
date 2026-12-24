"""Fading a Korean turnover spike: short the coin's perp at the close of the day, long BTC's, 7 days.

Pre-registered in results/korea_volume_fade_prereg.md; events in results/korea_volume_fade_events.csv, results in
results/korea_volume_fade.md and .json. The trade, its costs, funding and hold are upbit_listing_fade's, who may be a
control is upbit_fade_control's.

    python -m lab.experiments.korea_volume_fade --events       the event table, no return after the day itself
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.korea_volume_fade [--no-register]     the one run, on the committed table
    python -m lab.experiments.korea_volume_fade --report       results/korea_volume_fade.md again from the .json

Reads the stored files only (<data>/flow, hist/binance_um, free/perps_all), everything cut at 2026-07-01 00:00 UTC (the
lockbox is not read). One counted trial, registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import bisect
import csv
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
from . import upbit_fade_control as C
from . import upbit_listing_fade as U

NAME = "korea_volume_fade"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
LAST_D = U.LAST_EXIT - timedelta(days=U.HOLD)
MIN_LISTED, MEDIAN_DAYS = 60, 30                # days on Upbit; days before d in the median
MIN_WON, TIMES, SHARE, GAIN = 5e9, 5.0, 0.5, 0.10
APART = 14                                      # the coin's next event is more than so many days later
LOW, K = 0.1, 5                                 # a control's Upbit share is under this; controls an event
BAR = {"events": 200, "mean": 0.0100, "t": 3.0}
PARTS = C.PARTS
COLS = ["market", "day", "status", "reason", "perp", "won_bn", "times", "share", "gain", "price_ratio", "hyperliquid",
        "kraken"]
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the data

def upbit(root: Path) -> dict[str, dict[date, tuple[float, float]]]:
    """{market: {day: (won turnover, close in KRW)}} before the lockbox."""
    df = (pl.read_parquet(root / "flow/upbit_krw_1d.parquet", columns=["market", "day_us", "value_krw", "close"])
          .filter(pl.col("day_us") + U.DAY_US <= U.CUT_US).sort("market", "day_us"))
    out: dict[str, dict] = {}
    for m, t, v, c in df.iter_rows():
        out.setdefault(m, {})[pit.day_of(t)] = (v, c)
    return out


def rates(root: Path):
    """USD/KRW of a day: the last ECB rate on or before it (upbit_listing_fade.usdkrw, the file read once)."""
    fx = pl.read_parquet(root / "flow/fx_usdkrw.parquet").filter(pl.col("day_us") < U.CUT_US).sort("day_us")
    t, r = fx["day_us"].to_list(), fx["usdkrw"].to_list()
    return lambda d: r[bisect.bisect_right(t, pit.us_of(d)) - 1]


def clash(won_close: float, rate: float, perp_close: float, symbol: str, coin: str) -> float:
    """Upbit's close in USD over the perp's, a multiplied contract converted."""
    return won_close / rate / (perp_close / U.multiple(symbol, coin))


# ---------------------------------------------------------------- the event table (no return after d)

def spikes(won: dict[date, tuple[float, float]]) -> list[tuple[date, float]]:
    """The market's days that meet the rules on won turnover alone, with turnover over its median."""
    first, out = min(won), []
    for d, (v, _) in sorted(won.items()):
        if not U.FIRST_D <= d <= LAST_D or (d - first).days < MIN_LISTED or v < MIN_WON:
            continue
        med = float(np.median([won.get(d - timedelta(days=i), (0.0, 0.0))[0] for i in range(1, MEDIAN_DAYS + 1)]))
        if v >= TIMES * med:
            out.append((d, v / med if med else math.inf))
    return out


def perp_data(root: Path, symbol: str) -> dict:
    b = U.bars(root, symbol)
    return {"bars": b, "close": dict(zip(b["day"].to_list(), b["close"].to_list())),
            "qv": C.quote_volumes(root, symbol), "first": b["day"][0] if b.height else date.max}


def market_rows(root: Path, market: str, won: dict, rate, btc: dict, venues: dict) -> list[dict]:
    """The market's days that meet rules 1 to 5, each an event or out with its reason (rules 6 and 7)."""
    coin, days = market.split("-", 1)[1], spikes(won)
    if not days or coin == "BTC":
        return []
    old = [f"{U.RENAMED[coin]}USDT"] if coin in U.RENAMED else []
    old = [s for s in old if any((root / "hist/binance_um/klines_1d" / f"symbol={s}").glob("*.parquet"))]
    perps = {s: x for s in U.symbols_of(root, coin) + old if (x := perp_data(root, s))["bars"].height}
    out, last = [], None
    for d, times in days:
        eve = d - timedelta(days=1)
        ok = [s for s, x in perps.items() if (d - x["first"]).days >= U.MIN_AGE and d in x["close"] and eve in x["close"]]
        if not ok:
            continue
        why = {s: U.broken(perps[s]["bars"], d) for s in ok}
        s = min(ok, key=lambda s: (why[s] is not None, perps[s]["first"]))
        x, usd = perps[s], won[d][0] / rate(d)
        gain = C.jump(x, btc, d)
        if usd < SHARE * x["qv"][d] or gain < GAIN:
            continue
        r = dict.fromkeys(COLS, "") | {
            "market": market, "day": str(d), "status": "out", "perp": s, "won_bn": f"{won[d][0] / 1e9:.1f}",
            "times": f"{times:.1f}", "share": f"{usd / x['qv'][d]:.2f}" if x["qv"][d] else "inf", "gain": f"{gain:.4f}"}
        ratio = 1.0 if s in old else clash(won[d][1], rate(d), x["close"][d], s, coin)
        r["price_ratio"] = "" if s in old else f"{ratio:.4g}"
        reason = ("pegged" if coin in U.PEGGED else "renamed or migrated" if coin in U.RENAMED
                  else f"perp dead or reused: {why[s]}" if why[s]
                  else "ticker clash" if abs(math.log(ratio)) > math.log(U.CLASH)
                  else f"within {APART} days of an event" if last and (d - last).days <= APART else "")
        if reason:
            out.append(r | {"reason": reason})
            continue
        last = d
        hl, kr = (U.live_on(venues[v], U.ALIAS[coin] if coin == "MET2" else coin, d) for v in ("hyperliquid", "kraken"))
        out.append(r | {"status": "event", "hyperliquid": "yes" if hl else "no", "kraken": "yes" if kr else "no"})
    return out


def table(root: Path) -> list[dict]:
    btc, venues, rate = perp_data(root, "BTCUSDT"), U.venue_days(root), rates(root)
    rows = [r for m, won in upbit(root).items() for r in market_rows(root, m, won, rate, btc, venues)]
    return sorted(rows, key=lambda r: (r["day"], r["market"]))


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- the control

def quarter(d: date) -> tuple[int, int]:
    return d.year, (d.month - 1) // 3


def pool(root: Path, P: dict[str, dict], near: list, won: dict, rate) -> dict[tuple, list[dict]]:
    """{quarter: coin-days that gained GAIN on BTC without Korean turnover}. Looks at the day and before, but for the
    listing days in `near`."""
    btc, days, of = P["BTCUSDT"], {}, {}
    for m in won:
        c = m.split("-", 1)[1]
        for s in U.symbols_of(root, c):
            of[s] = (m, c)
        if c in U.RENAMED:
            of[f"{U.RENAMED[c]}USDT"] = (m, None)
    for s, x in P.items():
        for d in x["close"]:
            if U.FIRST_D <= d <= LAST_D and d - timedelta(days=1) in x["close"] and C.jump(x, btc, d) >= GAIN:
                days.setdefault(d, []).append(s)
    out: dict[tuple, list[dict]] = {}
    for d in sorted(days):
        for s in C.candidates({s: P[s] for s in days[d]}, d, near):
            m, coin = of.get(s, (None, None))
            v, close = won[m].get(d, (None, None)) if m else (None, None)
            if v is not None:
                if v / rate(d) >= LOW * P[s]["qv"][d]:
                    continue
                if coin and abs(math.log(clash(close, rate(d), P[s]["close"][d], s, coin))) > math.log(U.CLASH):
                    continue
            out.setdefault(quarter(d), []).append({"perp": s, "day": d, "gain": C.jump(P[s], btc, d),
                                                   "listed": v is not None})
    return out


def nearest(cands: list[dict], perp: str, gain: float) -> list[dict]:
    """The K coin-days closest in gain, one a coin, not the event's own; ties by day, then ticker."""
    out: dict[str, dict] = {}
    for c in sorted(cands, key=lambda c: (abs(c["gain"] - gain), c["day"], c["perp"])):
        if c["perp"] != perp and c["perp"] not in out:
            out[c["perp"]] = c
            if len(out) == K:
                break
    return list(out.values())


# ---------------------------------------------------------------- the statistics

def clustered_t(rows: list[dict]) -> float | None:
    """The mean net over its standard error with the events of one day as one cluster."""
    if len({r["day"] for r in rows}) < 2:
        return None
    m, by = float(np.mean([r["net"] for r in rows])), {}
    for r in rows:
        by[r["day"]] = by.get(r["day"], 0.0) + r["net"] - m
    g = len(by)
    se = math.sqrt(g / (g - 1) * sum(v * v for v in by.values())) / len(rows)
    return m / se if se > 0 else None


def brief(rows: list[dict]) -> dict:
    b = U.brief(rows)
    return {**b, "t": clustered_t(rows), "days": len({r["day"] for r in rows})} if rows else b


def summary(rows: list[dict]) -> dict:
    """upbit_listing_fade.summary with every t clustered by day."""
    top = sorted(rows, key=lambda r: r["net"], reverse=True)
    return {**U.summary(rows), **brief(rows),
            "halves": [{**brief(h), "from": h[0]["day"], "to": h[-1]["day"]} for h in U.halves(rows) if h],
            "without_best3": brief(top[3:]), "reachable": brief([r for r in rows if r["reachable"]]),
            "not_reachable": brief([r for r in rows if not r["reachable"]]),
            "no_funding": brief([{**r, "net": r["net"] - r["f_coin"] - r["f_btc"]} for r in rows])}


def views(rows: list[dict]) -> dict:
    return {**{y: brief([r for r in rows if r["day"][:4] == y]) for y in sorted({r["day"][:4] for r in rows})},
            "in sample (to 2023)": brief([r for r in rows if r["day"] < str(U.VALIDATION)]),
            "validation (from 2024)": brief([r for r in rows if r["day"] >= str(U.VALIDATION)])}


def overlap(rows: list[dict], listings: list[dict]) -> dict:
    """Events in the coins of the listing study's events, and events whose hold overlaps one of theirs in time."""
    coins, days = {e["market"] for e in listings}, sorted(date.fromisoformat(e["day"]) for e in listings)
    same = [r["market"] in coins for r in rows]
    held = [any(abs((date.fromisoformat(r["day"]) - x).days) < U.HOLD for x in days) for r in rows]
    return {"listings": len(listings), "same_coin": sum(same), "same_time": sum(held),
            "identical": len({(r["market"], r["day"]) for r in rows} & {(e["market"], e["day"]) for e in listings}),
            "other_coins": brief([r for r, k in zip(rows, same) if not k]),
            "other_times": brief([r for r, k in zip(rows, held) if not k])}


def reading(s: dict, stress_mean: float, diff: dict) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("at least 200 events", s["events"] >= BAR["events"]),
             ("mean net above 100 bps", s["mean"] > BAR["mean"]),
             ("t with days clustered above 3", (s["t"] or 0) > BAR["t"]),
             ("month bootstrap 5 % bound above 0", s["boot5"] > 0),
             ("both halves above 0", len(h) == 2 and min(h) > 0),
             ("mean at 80 bps above 0", stress_mean > 0),
             ("event minus control above 0, its bootstrap bound too", diff["mean"] > 0 and diff["boot5"] > 0)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


# ---------------------------------------------------------------- the run

def run(register: bool = True, root: Path | None = None, events: list[dict] | None = None,
        listings: list[dict] | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or U.data_root()
    rows_ = U.read_events(EVENTS) if events is None else events
    listings = U.read_events() if listings is None else listings
    use = [e for e in rows_ if e["status"] == "event"]
    P = C.panel(root)
    btc = (P["BTCUSDT"]["bars"], P["BTCUSDT"]["funding"])
    short = sorted({e["perp"] for e in use if not P[e["perp"]]["funding"]})
    if short or not btc[1]:
        raise SystemExit(f"no funding for {short or 'BTC'}, the run stops")
    cands = pool(root, P, C.listed(root, listings), upbit(root), rates(root))
    gains = [C.jump(P[e["perp"]], P["BTCUSDT"], date.fromisoformat(e["day"])) for e in use]
    picks = [nearest(cands.get(quarter(date.fromisoformat(e["day"])), []), e["perp"], g) for e, g in zip(use, gains)]
    few = [f"{e['market']} {e['day']}" for e, p in zip(use, picks) if len(p) < K]
    if few:
        raise SystemExit(f"fewer than {K} controls for {few}, the run stops")
    done: dict[tuple, dict] = {}
    rows = []
    for e, g, p in zip(use, gains, picks):
        x = P[e["perp"]]
        t = U.trade(e, (x["bars"], x["funding"]), btc)
        held = (date.fromisoformat(t["exit"]) - date.fromisoformat(t["day"])).days
        t["unpaid"] = sum(date.fromisoformat(t["day"]) + timedelta(days=i) not in x["paid"] for i in range(1, held + 1))
        for c in p:
            k = (c["perp"], c["day"])
            if k not in done:
                done[k] = {**C.control(P, {"perp": c["perp"]}, c["day"]), "day": str(c["day"]), "gain": c["gain"],
                           "listed": c["listed"]}
        rows.append({"event": t, "perp": e["perp"], "gain": g, "control": [done[c["perp"], c["day"]] for c in p]})
    mine = [r["event"] for r in rows]
    ctl = [{**r["event"], **{q: float(np.mean([c[q] for c in r["control"]])) for q in ("net", *PARTS)}} for r in rows]
    diff = [C.minus(r["event"], r["control"]) for r in rows]
    s, d = summary(mine), summary(diff)
    stress = brief([{**r, "net": r["net"] + U.COST - U.STRESS} for r in mine])
    gap = [abs(float(np.mean([c["gain"] for c in r["control"]])) - r["gain"]) for r in rows]
    reasons: dict[str, int] = {}
    for e in rows_:
        if e["status"] == "out":
            k = e["reason"].split(":")[0]
            reasons[k] = reasons.get(k, 0) + 1
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"], "left_out": reasons,
         "coins": len({r["market"] for r in mine}), "summary": s, "stress": stress, "control": summary(ctl), "diff": d,
         "reading": reading(s, stress["mean"], d), "beside": views(mine), "beside_diff": views(diff),
         "overlap": overlap(mine, [e for e in listings if e["status"] == "event"]),
         "match": {"pool": sum(map(len, cands.values())), "trades": sum(len(r["control"]) for r in rows),
                   "distinct": len(done), "perps": len({k[0] for k in done}),
                   "listed": sum(c["listed"] for c in done.values()), "gain": float(np.mean([r["gain"] for r in rows])),
                   "control_gain": float(np.mean([c["gain"] for r in rows for c in r["control"]])),
                   "gap_median": float(np.median(gap)), "gap_over_5": sum(x > 0.05 for x in gap),
                   "stopped": sum(c["why"] != "hold" for c in done.values()),
                   "broken": sum(c["broke"] for c in done.values()), "unpaid": sum(c["unpaid"] for c in done.values())},
         "unpaid": sum(r["unpaid"] for r in mine), "rows": rows}
    U.log(f"{s['events']} events, mean {s['mean'] * 1e4:+.0f} bps, clustered t {s['t'] or 0:.2f}, minus control "
          f"{d['mean'] * 1e4:+.0f}: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Fading a Korean turnover spike: short the perp for a week, hedged with BTC

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv` (committed before the run).
Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _sets(s: dict) -> list[dict]:
    h = [U._row(f"{n} half ({x['from']} to {x['to']})", x) for n, x in zip(("first", "second"), s["halves"])]
    return [U._row("all events", s), *h, U._row("without the best three", s["without_best3"]),
            U._row("without funding", s["no_funding"]), U._row("reachable (Hyperliquid or Kraken)", s["reachable"]),
            U._row("not reachable", s["not_reachable"])]


def markdown(o: dict) -> str:
    s, c, d, m, v = o["summary"], o["control"], o["diff"], o["match"], o["overlap"]
    cols, w, k = ["set", "events", "mean", "median", "won", "t"], s["worst"], s["peak"]
    sets = _sets(s)
    ev = [{"market": r["event"]["market"], "day": r["event"]["day"], "gain": f"{r['gain'] * 100:+.0f} %",
           "net": U._b(r["event"]["net"]), "coin": U._b(r["event"]["coin_px"]), "BTC": U._b(r["event"]["btc_px"]),
           "funding": U._b(r["event"]["f_coin"] + r["event"]["f_btc"]), "peak": f"{r['event']['peak'] * 100:+.0f} %",
           "control": U._b(float(np.mean([x["net"] for x in r["control"]]))),
           "reachable": "yes" if r["event"]["reachable"] else "no"} for r in o["rows"]]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; "
        f"{U.COST * 1e4:.0f} bps a round trip of the pair; every t with the events of one day as one cluster. Trials: "
        f"{', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        f"\n## Events\n\n{s['events']} events in {o['coins']} coins on {s['days']} days in {s['months']} calendar months. Days "
        "that met the turnover and price rules and were left out: "
        + (", ".join(f"{n} {r}" for r, n in sorted(o["left_out"].items())) or "none") + ".\n",
        "## Result\n", dc.table([sets[0], U._row("at 80 bps", o["stress"]), *sets[1:]], cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(s['boot5'])} bps. Best three: "
        + ", ".join(f"{r['market']} {r['day']} ({U._b(r['net'])})" for r in s["best3"]) + ".\n",
        f"Worst event: {w['market']} {w['day']}, {U._b(w['net'])} bps. Highest price against a short inside the hold: "
        f"{k['market']} {k['day']}, {k['peak'] * 100:+.0f} % (closed at {U._b(k['net'])} bps). {s['stopped']} perps stopped "
        f"trading inside, {o['unpaid']} days held without a stored settlement.\n",
        "## Event minus control\n", dc.table(_sets(d), cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(d['boot5'])} bps. {m['trades']} controls, {m['distinct']} distinct "
        f"coin-days in {m['perps']} perps from a pool of {m['pool']}; {m['listed']} of them listed on Upbit with a share under "
        f"{LOW}, the rest not listed there. Gain on BTC of the day: events {m['gain'] * 100:+.1f} %, controls "
        f"{m['control_gain'] * 100:+.1f} %; distance at the median {m['gap_median'] * 100:.2f} points, over 5 points in "
        f"{m['gap_over_5']} events. {m['stopped']} controls stopped trading inside, {m['broken']} opened more than 1.5 times "
        f"away from the close before, {m['unpaid']} days held without a stored settlement.\n",
        "## Where it comes from\n",
        dc.table([C._split("events", s), C._split("control", c), C._split("event minus control", d)],
                 ["", "net", "coin", "BTC", "coin's funding", "BTC's funding", "costs"]),
        "\n## The control itself\n", dc.table(_sets(c), cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(c['boot5'])} bps. The halves, subsets and days are the events'.\n",
        f"## Overlap with the {v['listings']} listing events\n",
        f"{v['identical']} events are one of them, {v['same_coin']} are in one of their coins, {v['same_time']} were held "
        "while one of theirs was.\n",
        dc.table([U._row("in other coins", v["other_coins"]), U._row("held at other times", v["other_times"])], cols),
        "\n## Beside, judging nothing\n", dc.table([U._row(n, x) for n, x in o["beside"].items()], cols),
        "\nEvent minus control:\n", dc.table([U._row(n, x) for n, x in o["beside_diff"].items()], cols),
        "\n## Every event\n\nGain: the perp's return of day d minus BTC's. Peak: the highest price inside the hold over the "
        "entry.\n",
        dc.table(ev, ["market", "day", "gain", "net", "coin", "BTC", "funding", "peak", "control", "reachable"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        rows = table(U.data_root())
        write_events(rows)
        for k in ("event", "out"):
            U.log(f"{k}: {sum(r['status'] == k for r in rows)}")
        return 0
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
