"""Fading Bithumb won listings that are not near an Upbit listing: upbit_listing_fade's trade on independent events.

Pre-registered in results/bithumb_listing_fade_prereg.md; events in results/bithumb_listing_fade_events.csv, results in
results/bithumb_listing_fade.md and .json. The trade, its costs, funding, hold and exclusions are upbit_listing_fade's,
the matched controls upbit_fade_control's A, the clustered t korea_volume_fade's.

    python -m lab.experiments.bithumb_listing_fade --events       the event table with every exclusion, no return
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.bithumb_listing_fade [--no-register]     the one run, on the committed table
    python -m lab.experiments.bithumb_listing_fade --report       results/bithumb_listing_fade.md again from the .json

Bithumb's terms forbid passing its data on: its close of D is read for the ticker check only and is in no file and no
log, nor is a ratio to it. Reads the stored files only (<data>/free/bithumb, flow, hist/binance_um, free/perps_all),
bars and funding cut at 2026-07-01 00:00 UTC (the lockbox is not read; later listings are counted). One counted trial,
registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import bithumb as B
from ..collect import pit
from . import coinbase_listing_fade as F
from . import director_common as dc
from . import korea_volume_fade as V
from . import upbit_fade_control as C
from . import upbit_listing_fade as U

NAME = "bithumb_listing_fade"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
UPBIT_NAME = {"MET": "MET2", "CLEAR": "CPOOL", "UP": "UP2", "WAXL": "AXL"}      # the same coin's ticker on Upbit
PERP_NAME = {"RON": "RONIN", "WAXL": "AXL"}                                     # and as a perp
OTHER = {"AI": "Gensyn, the perp was Sleepless AI's"}
NEAR = C.NEAR                                   # days either side of D for an Upbit listing
TABLE_FROM = U.FIRST_D - timedelta(days=NEAR + 1)        # earlier listings touch no control of 2021 either
RATE_FROM = U.VALIDATION                        # the Hyperliquid events a year are averaged from here
BAR = {"events": 60, "mean": 0.0150, "t": 2.0}
COLS = ["coin", "day", "status", "reason", "perp", "perp_first", "age_days", "upbit_day", "hyperliquid", "note"]
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the event table (no return)

def listings(root: Path) -> list[tuple[str, date]]:
    """(coin, D) of every won listing from TABLE_FROM on, D the Korean date of the first stored day; no price column."""
    c = pl.read_parquet(root / "free/bithumb/candles_1d.parquet", columns=["market", "day_kst"])
    rows, _ = B.listings(c, pl.read_parquet(root / "free/bithumb/markets.parquet"))
    return sorted(((r["market"].split("-", 1)[1], r["day"]) for r in rows if r["day"] >= TABLE_FROM),
                  key=lambda x: (x[1], x[0]))


def won_close(root: Path, coin: str, d: date) -> float:
    """Bithumb's close of the Korean day D. For the ticker check, never to be written or logged."""
    c = (pl.scan_parquet(root / "free/bithumb/candles_1d.parquet")
         .filter((pl.col("market") == f"KRW-{coin}") & (pl.col("day_kst") == d)).select("close").collect())
    return float(c["close"][0])


def judge(root: Path, coin: str, d: date, venues: dict, upbit: dict[str, date]) -> dict:
    """One listing's row of the event table: event, before (2020's), unread or out. Looks at the perp up to D only."""
    r = dict.fromkeys(COLS, "") | {"coin": coin, "day": str(d), "status": "out"}
    if d + timedelta(days=U.HOLD) > U.LAST_EXIT:
        return r | {"status": "unread", "reason": "exit after 2026-06-30"}
    if d < U.FIRST_D:
        return r | {"status": "before", "reason": f"before {U.FIRST_D}"}
    u = upbit.get(UPBIT_NAME.get(coin, coin))
    r["upbit_day"] = str(u or "")
    if u is not None and abs((u - d).days) <= NEAR:
        return r | {"reason": "near an Upbit listing"}
    if coin in U.PEGGED:
        return r | {"reason": "pegged"}
    if coin in U.RENAMED:
        return r | {"reason": "renamed or migrated", "note": f"{U.RENAMED[coin]} before"}
    k = PERP_NAME.get(coin, coin)
    syms = U.symbols_of(root, k)
    if not syms:
        return r | {"reason": "no perp"}
    b = {s: U.bars(root, s, d) for s in syms}
    first = {s: x["day"][0] for s, x in b.items() if x.height}
    old = {s: f for s, f in first.items() if (d - f).days >= U.MIN_AGE}
    if not old:
        s = min(first, key=first.get) if first else syms[0]
        return r | {"reason": "perp under 30 days old", "perp": s, "perp_first": str(first.get(s, "")),
                    "age_days": (d - first[s]).days if first else "", "note": "" if first else "opened after D"}
    why = {s: U.broken(b[s], d) for s in old}
    s = min(old, key=lambda s: (why[s] is not None, old[s]))
    r |= {"perp": s, "perp_first": str(old[s]), "age_days": (d - old[s]).days}
    if why[s]:
        return r | {"reason": "perp dead or reused", "note": why[s]}
    if coin in OTHER:
        return r | {"reason": "ticker clash", "note": OTHER[coin]}
    ratio = won_close(root, coin, d) / U.usdkrw(root, d) / (float(b[s]["close"][-1]) / U.multiple(s, k))
    if not abs(math.log(ratio)) <= math.log(U.CLASH):
        return r | {"reason": "ticker clash"}
    return r | {"status": "event", "note": U.earlier_break(b[s]),
                "hyperliquid": "yes" if U.live_on(venues["hyperliquid"], k, d) else "no"}


def table(root: Path) -> list[dict]:
    venues, upbit = U.venue_days(root), F.upbit_days(root)
    return [judge(root, c, d, venues, upbit) for c, d in listings(root)]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- the reading

def near_days(root: Path, upbit: list[dict], events: list[dict]) -> list[tuple[date, set[str]]]:
    """Every won listing day on Upbit or Bithumb and its coin's perps: no control within 30 days of it."""
    return C.listed(root, upbit) + [
        (date.fromisoformat(e["day"]), set(U.symbols_of(root, PERP_NAME.get(e["coin"], e["coin"])))
         | ({f"{U.RENAMED[e['coin']]}USDT"} if e["coin"] in U.RENAMED else set())) for e in events]


def new_access(day: str, upbit_day: str) -> bool:
    """Whether the coin had no won market on Upbit yet; ISO dates."""
    return not upbit_day or upbit_day > day


def summary(rows: list[dict]) -> dict:
    """korea_volume_fade.summary (every t clustered by day) with the coins new to won buyers and the others."""
    return {**V.summary(rows), "new": V.brief([r for r in rows if r["new"]]),
            "known": V.brief([r for r in rows if not r["new"]])}


def a_year(rows: list[dict]) -> dict:
    """The events live on Hyperliquid by year, and a year on average from RATE_FROM to the last possible day."""
    days = [r["day"] for r in rows if r["reachable"]]
    last = U.LAST_EXIT - timedelta(days=U.HOLD)
    years = ((last - RATE_FROM).days + 1) / 365.25
    return {"by_year": {y: sum(d[:4] == y for d in days) for y in sorted({r["day"][:4] for r in rows})},
            "rate": sum(str(RATE_FROM) <= d <= str(last) for d in days) / years, "to": str(last)}


def reading(s: dict, stress_mean: float, control_mean: float) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("at least 60 events", s["events"] >= BAR["events"]),
             ("mean net above 150 bps", s["mean"] > BAR["mean"]),
             ("t with days clustered above 2", (s["t"] or 0) > BAR["t"]),
             ("month bootstrap 5 % bound above 0", s["boot5"] > 0),
             ("both halves above 0", len(h) == 2 and min(h) > 0),
             ("mean at 80 bps above 0", stress_mean > 0),
             ("mean above the controls' mean", s["mean"] > control_mean)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


def controls(rows: list[dict]) -> dict:
    """The events less their controls, and the controls themselves."""
    ctl = [{**r["event"], **{q: float(np.mean([c[q] for c in r["a"]])) for q in ("net", *C.PARTS)}} for r in rows]
    all_ = [c for r in rows for c in r["a"]]
    return {"diff": summary([C.minus(r["event"], r["a"]) for r in rows]), "control": summary(ctl), "trades": len(all_),
            "perps": len({c["perp"] for c in all_}), "stopped": sum(c["why"] != "hold" for c in all_),
            "broken": [f"{c['perp']} for {r['event']['market']}" for r in rows for c in r["a"] if c["broke"]],
            "unpaid": sum(c["unpaid"] for c in all_), "jump": float(np.mean([c["jump"] for c in all_]))}


# ---------------------------------------------------------------- the run

def run(register: bool = True, root: Path | None = None, events: list[dict] | None = None,
        upbit: list[dict] | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or U.data_root()
    events = U.read_events(EVENTS) if events is None else events
    near = near_days(root, U.read_events() if upbit is None else upbit, events)
    use = [e for e in events if e["status"] == "event"]
    P = C.panel(root)
    btc = P["BTCUSDT"]
    short = sorted({e["perp"] for e in use if not P[e["perp"]]["funding"]})
    if short or not btc["funding"]:
        raise SystemExit(f"no funding for {short or 'BTC'}, the run stops")
    rows = []
    for e in use:
        d, x = date.fromisoformat(e["day"]), P[e["perp"]]
        t = U.trade({**e, "market": e["coin"], "kraken": ""}, (x["bars"], x["funding"]), (btc["bars"], btc["funding"]))
        held = (date.fromisoformat(t["exit"]) - d).days
        t |= {"new": new_access(e["day"], e["upbit_day"]),
              "unpaid": sum(d + timedelta(days=i) not in x["paid"] for i in range(1, held + 1))}
        cand = C.candidates(P, d, near)
        if len(cand) < C.K:
            raise SystemExit(f"{e['coin']} has {len(cand)} candidates, the run stops")
        rows.append({"event": t, "perp": e["perp"], "upbit_day": e["upbit_day"], "candidates": len(cand),
                     "jump": C.jump(x, btc, d), "a": [C.control(P, c, d) for c in C.match(P, e["perp"], d, cand)["a"]]})
    mine = [r["event"] for r in rows]
    s, a = summary(mine), controls(rows)
    stress = V.brief([{**r, "net": r["net"] + U.COST - U.STRESS} for r in mine])
    reasons: dict[str, int] = {}
    for e in events:
        if e["status"] == "out":
            reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"],
         "listings": sum(e["status"] in ("event", "out") for e in events), "left_out": reasons,
         "unread": sum(e["status"] == "unread" for e in events), "summary": s, "stress": stress,
         "reading": reading(s, stress["mean"], a["control"]["mean"]), "beside": V.views(mine), "hyperliquid": a_year(mine),
         "unpaid": sum(r["unpaid"] for r in mine), "jump": float(np.mean([r["jump"] for r in rows])),
         "candidates": [min(r["candidates"] for r in rows), max(r["candidates"] for r in rows)], "a": a, "rows": rows}
    U.log(f"{s['events']} events, mean {s['mean'] * 1e4:+.0f} bps, clustered t {s['t'] or 0:.2f}, controls "
          f"{a['control']['mean'] * 1e4:+.0f}: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Fading Bithumb won listings: the Upbit rule on independent events

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv` (committed before the run).
Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _sets(s: dict) -> list[dict]:
    h = [U._row(f"{n} half ({x['from']} to {x['to']})", x) for n, x in zip(("first", "second"), s["halves"])]
    return [U._row("all events", s), *h, U._row("without the best three", s["without_best3"]),
            U._row("without funding", s["no_funding"]), U._row("live on Hyperliquid", s["reachable"]),
            U._row("not on Hyperliquid", s["not_reachable"]), U._row("not on Upbit before", s["new"]),
            U._row("on Upbit for over 30 days", s["known"])]


def markdown(o: dict) -> str:
    s, a, hl = o["summary"], o["a"], o["hyperliquid"]
    cols, p, w, k, sets = ["set", "events", "mean", "median", "won", "t"], s["parts"], s["worst"], s["peak"], _sets(s)
    paid = p["f_coin"] + p["f_btc"]
    share = f", {abs(paid) / (p['coin_px'] + p['btc_px']) * 100:.0f} % of the price gain" if p["coin_px"] + p["btc_px"] > 0 else ""
    ev = [{"coin": r["event"]["market"], "day": r["event"]["day"], "net": U._b(r["event"]["net"]),
           "price": U._b(r["event"]["coin_px"]), "BTC": U._b(r["event"]["btc_px"]),
           "funding": U._b(r["event"]["f_coin"] + r["event"]["f_btc"]), "peak": f"{r['event']['peak'] * 100:+.0f} %",
           "minus A": U._b(r["event"]["net"] - float(np.mean([c["net"] for c in r["a"]]))), "Upbit": r["upbit_day"] or "no",
           "Hyperliquid": "yes" if r["event"]["reachable"] else "no",
           "controls A": " ".join(c["perp"][:-4] for c in r["a"])} for r in o["rows"]]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. Every price and return is Binance's; "
        f"bps of N, the notional of one leg; {U.COST * 1e4:.0f} bps a round trip of the pair; every t with the events of one "
        f"day as one cluster. Trials: {', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        f"\n## Events\n\n{o['listings']} won listings on Bithumb from {U.FIRST_D} to {hl['to']}, {s['events']} are events "
        f"on {s['days']} days in {s['months']} calendar months. Left out: "
        + ", ".join(f"{n} {r}" for r, n in sorted(o["left_out"].items()))
        + f". {o['unread']} later listings are counted and unread.\n",
        "## Result\n", dc.table([sets[0], U._row("at 80 bps", o["stress"]), *sets[1:]], cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(s['boot5'])} bps. Best three: "
        + ", ".join(f"{r['market']} {r['day']} ({U._b(r['net'])})" for r in s["best3"]) + ".\n",
        f"The mean split: coin {U._b(p['coin_px'])}, BTC {U._b(p['btc_px'])}, the coin's funding {U._b(p['f_coin'])}, BTC's "
        f"{U._b(p['f_btc'])}, costs {U._b(p['cost'])}. Both legs' funding: {U._b(paid)} bps{share}.\n",
        f"Worst event: {w['market']} {w['day']}, {U._b(w['net'])} bps. Highest price against a short inside the hold: "
        f"{k['market']} {k['day']}, {k['peak'] * 100:+.0f} % (closed at {U._b(k['net'])} bps). {s['stopped']} perps stopped "
        f"trading inside, {o['unpaid']} days held without a stored settlement.\n",
        "Live on Hyperliquid at the entry: " + ", ".join(f"{n} in {y}" for y, n in hl["by_year"].items())
        + f"; {hl['rate']:.1f} a year from {RATE_FROM} to {hl['to']}.\n",
        "## Beside, judging nothing: years and windows\n",
        dc.table([U._row(n, x) for n, x in o["beside"].items()], cols),
        "\n## Matched controls (their mean is judged by the seventh rule)\n",
        dc.table([C._split("events", s), C._split("control A (volume)", a["control"]), C._split("event minus A", a["diff"])],
                 ["", "net", "coin", "BTC", "coin's funding", "BTC's funding", "costs"]),
        "\nEvent minus control A, judging nothing:\n", dc.table(_sets(a["diff"]), cols),
        f"\nMonth bootstrap, 5 % bound of the difference: {U._b(a['diff']['boot5'])} bps. {o['candidates'][0]} to "
        f"{o['candidates'][1]} candidates an event. {a['trades']} control trades in {a['perps']} perps; {a['stopped']} "
        f"stopped trading inside, {len(a['broken'])} opened more than 1.5 times away from the close before"
        + (f" ({', '.join(a['broken'])})" if a["broken"] else "")
        + f", {a['unpaid']} days held without a stored settlement. Mean return of day D against BTC on the perp: events "
        f"{o['jump'] * 100:+.1f} %, control A {a['jump'] * 100:+.1f} %.\n",
        "## Every event\n\nPeak: the highest price inside the hold over the entry. Upbit: the coin's first won day there.\n",
        dc.table(ev, ["coin", "day", "net", "price", "BTC", "funding", "peak", "minus A", "Upbit", "Hyperliquid",
                      "controls A"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        rows = table(U.data_root())
        write_events(rows)
        for k in ("event", "out", "before", "unread"):
            U.log(f"{k}: {sum(r['status'] == k for r in rows)}")
        return 0
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
