"""Fading Coinbase listings: short the coin's existing perp at the close of the listing day, long BTC's, 7 days.

Pre-registered in results/coinbase_listing_fade_prereg.md; events in results/coinbase_listing_fade_events.csv, results
in results/coinbase_listing_fade.md and .json. The trade, its costs, funding, hold and exclusions are
upbit_listing_fade's, the matched controls upbit_fade_control's, the clustered t korea_volume_fade's.

    python -m lab.experiments.coinbase_listing_fade --events       the event table with every exclusion, no return
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.coinbase_listing_fade [--no-register]     the one run, on the committed table
    python -m lab.experiments.coinbase_listing_fade --report       results/coinbase_listing_fade.md again from the .json

Reads coin and listing day of results/cb_listing_t7.json (none of its returns) and the stored files (<data>/flow,
hist/binance_um, free/perps_all), bars and funding cut at 2026-07-01 00:00 UTC (the lockbox is not read). One counted
trial, registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import korea_volume_fade as V
from . import upbit_fade_control as C
from . import upbit_listing_fade as U

NAME = "coinbase_listing_fade"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
LISTINGS = RESULTS / "cb_listing_t7.json"
EVENTS = RESULTS / f"{NAME}_events.csv"
CB_NAME = {"JUPITER": "JUP", "COSMOSDYDX": "DYDX", "ZETACHAIN": "ZETA"}     # Coinbase's own names of three coins
OTHER = {"META": "MetaDAO, the perp is the stock of Meta Platforms", "AI": "Gensyn, the perp was Sleepless AI's"}
NEAR = C.NEAR                                   # days either side of d for an Upbit listing
BAR = {"events": 60, "mean": 0.0150, "t": 3.0}
COLS = ["coin", "day", "status", "reason", "perp", "perp_first", "age_days", "upbit_day", "apart", "hyperliquid",
        "kraken", "note"]
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the event table (no return)

def listings(path: Path = LISTINGS) -> list[tuple[str, date]]:
    """(coin, L) of T7's events, L the first UTC day with a trade on Coinbase; nothing else of the file."""
    rows = json.loads(path.read_text(encoding="utf-8"))["events"]
    return sorted(((e["coin"], date.fromisoformat(e["L"])) for e in rows), key=lambda x: (x[1], x[0]))


def upbit_days(root: Path) -> dict[str, date]:
    """{coin: its first stored won day}, a renamed coin under its old name too."""
    up = pl.read_parquet(root / "flow/upbit_krw_1d.parquet", columns=["market", "day_us"])
    out = {m.split("-", 1)[1]: pit.day_of(t) for m, t in up.group_by("market").agg(pl.col("day_us").min()).iter_rows()}
    return {**{old: out[new] for new, old in U.RENAMED.items() if new in out}, **out}


def judge(root: Path, coin: str, d: date, venues: dict, upbit: dict[str, date]) -> dict:
    """One listing's row of the event table: event or out. Looks at the perp up to d only."""
    r = dict.fromkeys(COLS, "") | {"coin": coin, "day": str(d), "status": "out"}
    if d + timedelta(days=U.HOLD) > U.LAST_EXIT:
        return r | {"status": "unread", "reason": "exit after 2026-06-30"}
    if coin in U.PEGGED:
        return r | {"reason": "pegged"}
    if coin in U.RENAMED:
        return r | {"reason": "renamed or migrated", "note": f"{U.RENAMED[coin]} before"}
    if coin in OTHER:
        return r | {"reason": "ticker clash", "note": OTHER[coin]}
    k = CB_NAME.get(coin, coin)
    syms = U.symbols_of(root, k)
    if not syms:
        return r | {"reason": "no perp"}
    b = {s: U.bars(root, s, d) for s in syms}
    first = {s: x["day"][0] for s, x in b.items() if x.height}
    old = {s: f for s, f in first.items() if (d - f).days >= U.MIN_AGE}
    if not old:
        s = min(first, key=first.get) if first else syms[0]
        return r | {"reason": "perp under 30 days old", "perp": s, "perp_first": str(first.get(s, "")),
                    "age_days": (d - first[s]).days if first else "", "note": "" if first else "opened after d"}
    why = {s: U.broken(b[s], d) for s in old}
    s = min(old, key=lambda s: (why[s] is not None, old[s]))
    r |= {"perp": s, "perp_first": str(old[s]), "age_days": (d - old[s]).days}
    if why[s]:
        return r | {"reason": "perp dead or reused", "note": why[s]}
    u = upbit.get(k)
    hl, kr = (U.live_on(venues[v], k, d) for v in ("hyperliquid", "kraken"))
    return r | {"status": "event", "upbit_day": str(u or ""), "note": U.earlier_break(b[s]),
                "apart": "yes" if u is None or abs((u - d).days) > NEAR else "no",
                "hyperliquid": "yes" if hl else "no", "kraken": "yes" if kr else "no"}


def table(root: Path, listed: list[tuple[str, date]] | None = None) -> list[dict]:
    venues, upbit = U.venue_days(root), upbit_days(root)
    return [judge(root, c, d, venues, upbit) for c, d in (listings() if listed is None else listed)]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- the reading

def summary(rows: list[dict]) -> dict:
    """korea_volume_fade.summary (every t clustered by day) with the events apart from Upbit and near it."""
    return {**V.summary(rows), "apart": V.brief([r for r in rows if r["apart"]]),
            "near": V.brief([r for r in rows if not r["apart"]])}


def reading(s: dict, stress_mean: float) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("at least 60 events", s["events"] >= BAR["events"]),
             ("mean net above 150 bps", s["mean"] > BAR["mean"]),
             ("t with days clustered above 3", (s["t"] or 0) > BAR["t"]),
             ("month bootstrap 5 % bound above 0", s["boot5"] > 0),
             ("both halves above 0", len(h) == 2 and min(h) > 0),
             ("mean at 80 bps above 0", stress_mean > 0),
             (f"the {s['apart']['events']} events apart from Upbit above 0", s["apart"].get("mean", -1) > 0)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


def near_days(root: Path, upbit: list[dict], listed: list[tuple[str, date]]) -> list[tuple[date, set[str]]]:
    """Every listing day on Upbit or Coinbase and its coin's perps: no control within 30 days of it."""
    return C.listed(root, upbit) + [(d, set(U.symbols_of(root, CB_NAME.get(c, c)))) for c, d in listed]


def group(rows: list[dict], k: str) -> dict:
    """The events less their controls of kind k, and the controls themselves."""
    ctl = [{**r["event"], **{q: float(np.mean([c[q] for c in r[k]])) for q in ("net", *C.PARTS)}} for r in rows]
    all_ = [c for r in rows for c in r[k]]
    return {"diff": summary([C.minus(r["event"], r[k]) for r in rows]), "control": summary(ctl), "trades": len(all_),
            "perps": len({c["perp"] for c in all_}), "stopped": sum(c["why"] != "hold" for c in all_),
            "broken": [f"{c['perp']} for {r['event']['market']}" for r in rows for c in r[k] if c["broke"]],
            "unpaid": sum(c["unpaid"] for c in all_), "jump": float(np.mean([c["jump"] for c in all_]))}


# ---------------------------------------------------------------- the run

def run(register: bool = True, root: Path | None = None, events: list[dict] | None = None,
        listed: list[tuple[str, date]] | None = None, upbit: list[dict] | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or U.data_root()
    events = U.read_events(EVENTS) if events is None else events
    near = near_days(root, U.read_events() if upbit is None else upbit, listings() if listed is None else listed)
    use = [e for e in events if e["status"] == "event"]
    P = C.panel(root)
    btc = P["BTCUSDT"]
    short = sorted({e["perp"] for e in use if not P[e["perp"]]["funding"]})
    if short or not btc["funding"]:
        raise SystemExit(f"no funding for {short or 'BTC'}, the run stops")
    rows = []
    for e in use:
        d, x = date.fromisoformat(e["day"]), P[e["perp"]]
        t = U.trade({**e, "market": e["coin"]}, (x["bars"], x["funding"]), (btc["bars"], btc["funding"]))
        held = (date.fromisoformat(t["exit"]) - d).days
        t |= {"apart": e["apart"] == "yes", "unpaid": sum(d + timedelta(days=i) not in x["paid"] for i in range(1, held + 1))}
        cand = C.candidates(P, d, near)
        if len(cand) < C.K:
            raise SystemExit(f"{e['coin']} has {len(cand)} candidates, the run stops")
        m = C.match(P, e["perp"], d, cand)
        rows.append({"event": t, "perp": e["perp"], "upbit_day": e["upbit_day"], "candidates": len(cand),
                     "jump": C.jump(x, btc, d), **{k: [C.control(P, c, d) for c in m[k]] for k in m}})
    mine = [r["event"] for r in rows]
    s = summary(mine)
    stress = V.brief([{**r, "net": r["net"] + U.COST - U.STRESS} for r in mine])
    reasons: dict[str, int] = {}
    for e in events:
        if e["status"] == "out":
            reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"], "listings": len(events),
         "left_out": reasons, "unread": sum(e["status"] == "unread" for e in events), "summary": s, "stress": stress,
         "reading": reading(s, stress["mean"]), "beside": V.views(mine), "unpaid": sum(r["unpaid"] for r in mine),
         "jump": float(np.mean([r["jump"] for r in rows])),
         "candidates": [min(r["candidates"] for r in rows), max(r["candidates"] for r in rows)],
         "a": group(rows, "a"), "b": group(rows, "b"), "rows": rows}
    U.log(f"{s['events']} events, mean {s['mean'] * 1e4:+.0f} bps, clustered t {s['t'] or 0:.2f}: "
          f"{o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Fading Coinbase listings: short the existing perp for a week, hedged with BTC

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv` (committed before the run).
Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _sets(s: dict) -> list[dict]:
    return [*V._sets(s), U._row("apart from Upbit (no won listing within 30 days)", s["apart"]),
            U._row("near an Upbit listing", s["near"])]


def markdown(o: dict) -> str:
    s, a, b = o["summary"], o["a"], o["b"]
    cols, w, k, sets = ["set", "events", "mean", "median", "won", "t"], s["worst"], s["peak"], _sets(s)

    def facts(g: dict) -> str:
        return (f"{g['trades']} control trades in {g['perps']} perps; {g['stopped']} stopped trading inside, "
                f"{len(g['broken'])} opened more than 1.5 times away from the close before"
                + (f" ({', '.join(g['broken'])})" if g["broken"] else "")
                + f", {g['unpaid']} days held without a stored settlement. Month bootstrap, 5 % bound of the difference: "
                f"{U._b(g['diff']['boot5'])} bps.")

    def mean(r: dict, kind: str) -> str:
        return U._b(r["event"]["net"] - float(np.mean([c["net"] for c in r[kind]])))
    ev = [{"coin": r["event"]["market"], "day": r["event"]["day"], "net": U._b(r["event"]["net"]),
           "price": U._b(r["event"]["coin_px"]), "BTC": U._b(r["event"]["btc_px"]),
           "funding": U._b(r["event"]["f_coin"] + r["event"]["f_btc"]), "peak": f"{r['event']['peak'] * 100:+.0f} %",
           "minus A": mean(r, "a"), "minus B": mean(r, "b"), "Upbit": r["upbit_day"] or "no",
           "apart": "yes" if r["event"]["apart"] else "no", "reachable": "yes" if r["event"]["reachable"] else "no"}
          for r in o["rows"]]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; "
        f"{U.COST * 1e4:.0f} bps a round trip of the pair; every t with the events of one day as one cluster. Trials: "
        f"{', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        f"\n## Events\n\n{o['listings']} Coinbase listings, {s['events']} are events on {s['days']} days in {s['months']} "
        "calendar months. Left out: " + ", ".join(f"{n} {r}" for r, n in sorted(o["left_out"].items()))
        + f". {o['unread']} unread.\n",
        "## Result\n", dc.table([sets[0], U._row("at 80 bps", o["stress"]), *sets[1:]], cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {U._b(s['boot5'])} bps. Best three: "
        + ", ".join(f"{r['market']} {r['day']} ({U._b(r['net'])})" for r in s["best3"]) + ".\n",
        f"Worst event: {w['market']} {w['day']}, {U._b(w['net'])} bps. Highest price against a short inside the hold: "
        f"{k['market']} {k['day']}, {k['peak'] * 100:+.0f} % (closed at {U._b(k['net'])} bps). {s['stopped']} perps stopped "
        f"trading inside, {o['unpaid']} days held without a stored settlement.\n",
        "## Beside, judging nothing: years and windows\n",
        dc.table([U._row(n, x) for n, x in o["beside"].items()], cols),
        "\n## Beside, judging nothing: matched controls\n",
        dc.table([C._split("events", s), C._split("control A (volume)", a["control"]), C._split("event minus A", a["diff"]),
                  C._split("control B (volume, day d)", b["control"]), C._split("event minus B", b["diff"])],
                 ["", "net", "coin", "BTC", "coin's funding", "BTC's funding", "costs"]),
        "\nEvent minus control A:\n", dc.table(_sets(a["diff"]), cols),
        "\nEvent minus control B:\n", dc.table(_sets(b["diff"]), cols),
        f"\n{o['candidates'][0]} to {o['candidates'][1]} candidates an event. Mean return of day d against BTC: events "
        f"{o['jump'] * 100:+.1f} %, control A {a['jump'] * 100:+.1f} %, control B {b['jump'] * 100:+.1f} %. A: {facts(a)} "
        f"B: {facts(b)}\n",
        "## Every event\n\nPeak: the highest price inside the hold over the entry. Upbit: the coin's first won day there.\n",
        dc.table(ev, ["coin", "day", "net", "price", "BTC", "funding", "peak", "minus A", "minus B", "Upbit", "apart",
                      "reachable"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        rows = table(U.data_root())
        write_events(rows)
        for k in ("event", "out", "unread"):
            U.log(f"{k}: {sum(r['status'] == k for r in rows)}")
        return 0
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
