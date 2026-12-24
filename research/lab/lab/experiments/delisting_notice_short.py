"""Shorting the perp after Binance's spot delisting or monitoring notice: from the first daily close, long BTC's, 7 days.

Pre-registered in results/delisting_notice_short_prereg.md; events in results/delisting_notice_short_events.csv, results
in results/delisting_notice_short.md and .json. The trade, its funding and hold are upbit_listing_fade's.

    python -m lab.experiments.delisting_notice_short --events       the event table with every exclusion, no return
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.delisting_notice_short [--no-register]     the one run, on the committed table
    python -m lab.experiments.delisting_notice_short --report       results/delisting_notice_short.md again from the .json

Reads the stored files only (<data>/book_depth/delistings.parquet, hist/binance_um, free/perps_all), bars and funding
cut at 2026-07-01 00:00 UTC (the lockbox is not read). --events looks at each perp's bars up to the entry's day, never
after. With fewer than 30 announcement days in the table the run stops there: no bar read, no return, no trial.
Otherwise one counted trial, registered before any number. No account, key, order or book.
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
from . import upbit_listing_fade as U

NAME = "delisting_notice_short"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
HOUR_US = 3_600_000_000
LAST_D = U.LAST_EXIT - timedelta(days=U.HOLD)
APART = 60                                      # a coin's notices up to so many days after its first are the same event
COST, STRESS = 0.0060, 0.0120                   # the pair's round trip, of N
BAR = {"days": 30, "mean": 0.0150, "t": 2.5}
KINDS = ("spot", "monitoring")
PARTS = ("coin_px", "btc_px", "f_coin", "f_btc", "cost")
ALIAS = {"DODO": "DODOX"}                       # the perp's ticker since 2023; DODOUSDT ended in 2022
# Spot notices whose own text also ends the coins' perps, by hand from Binance's articles: {notice: (settled on, coins)}.
# The stored table has perp rows only from articles about perps.
PERP_ENDS = {
    "2023-03-17": ("2023-03-20", "HNT"), "2024-06-03": ("2024-06-11", "WAVES"), "2024-10-23": ("2024-10-30", "UNFI"),
    "2024-11-26": ("2024-12-03", "KEY REN"), "2024-12-18": ("2024-12-23", "BLZ"),
    "2025-02-17": ("2025-02-21", "AMB STMX"), "2025-03-21": ("2025-03-27", "AERGO COMBO LINA"),
    "2025-04-24": ("2025-04-30", "ALPACA"), "2026-02-02": ("2026-02-06", "CHESS DF GHST NKN"),
    "2026-03-18": ("2026-03-24", "A2Z FORTH HOOK LRC NTRN RDNT"), "2026-04-09": ("2026-04-15", "FIO FUN OXT"),
    "2026-04-17": ("2026-04-21", "DEGO DENT TRU"), "2026-05-13": ("2026-05-19", "ATA MLN PHB SYS"),
    "2026-06-05": ("2026-06-11", "COS HIGH MBOX")}
# Swaps and renames of coins with a perp, by hand from Binance's titles: (completed on, what). Out only if inside
# d - 30 to d + 7.
SWAPS = {
    "A2Z": ("2025-07-30", "LOKA became A2Z"), "COMBO": ("2023-06-02", "COCOS became COMBO"),
    "EPIC": ("2025-03-13", "ERN became EPIC"), "HEI": ("2025-02-13", "LIT became HEI"),
    "HIFI": ("2023-01-12", "MFT became HIFI"), "LEVER": ("2022-07-13", "RAMP became LEVER"),
    "NFP": ("2024-04-05", "contract swap"), "NOM": ("2025-10-01", "OMNI became NOM"),
    "REI": ("2022-05-19", "GXS became REI"), "STMX": ("2022-11-25", "contract swap"),
    "STPT": ("2025-05-21", "became AWE"), "VIC": ("2023-11-24", "TOMO became VIC"),
    "VIDT": ("2022-11-10", "swap and redenomination")}
COLS = ["market", "kind", "notice", "day", "status", "reason", "perp", "perp_first", "hyperliquid", "kraken", "note"]
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the event table (no return)

def entry_day(known_us: int) -> date:
    """The UTC day whose close is the first at least one hour after the notice."""
    return pit.day_of(known_us + HOUR_US - 1)


def ends(coin: str, symbols: list[str], notice: date, d: date, perps: pl.DataFrame) -> str:
    """The perp's own delisting announced by the close of d: a perp row of the table, or the spot notice's text."""
    p = perps.filter(pl.col("symbol").is_in(symbols) & (pl.col("announced_us") <= pit.us_of(d) + U.DAY_US))
    if p.height:
        return f"announced {pit.day_of(p['announced_us'].max())}"
    settled, coins = PERP_ENDS.get(str(notice), ("", ""))
    return f"the notice settles it on {settled}" if coin in coins.split() else ""


def judge(root: Path, row: dict, first: date | None, perps: pl.DataFrame, venues: dict) -> dict:
    """One notice of one coin as a row of the table; `first` is the coin's first notice if at most 60 days before."""
    coin, notice, d = row["base"], pit.day_of(row["known_us"]), entry_day(row["known_us"])
    at = datetime.fromtimestamp(row["known_us"] / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")
    r = dict.fromkeys(COLS, "") | {"market": coin, "kind": row["kind"], "notice": at, "day": str(d), "status": "out"}
    syms = U.symbols_of(root, ALIAS.get(coin, coin))
    if not syms:
        return r | {"reason": "no perp"}
    b = {s: U.bars(root, s, d) for s in syms}
    s = min(syms, key=lambda s: b[s]["day"][0] if b[s].height else date.max)
    r |= {"perp": s, "perp_first": str(b[s]["day"][0]) if b[s].height else ""}
    if first:
        return r | {"reason": "a later notice", "note": f"first {first}"}
    if end := ends(coin, syms, notice, d, perps):
        return r | {"reason": "own perp's delisting announced", "note": end}
    if not b[s].height or (d - b[s]["day"][0]).days < U.MIN_AGE:
        return r | {"reason": "perp under 30 days old", "note": "" if b[s].height else "opened after d"}
    if why := U.broken(b[s], d):
        return r | {"reason": "perp dead or reused", "note": why}
    on, what = SWAPS.get(coin, ("", ""))
    note = f"{what} {on}" if on and on <= str(d) else ""
    if on and d - timedelta(days=U.MIN_AGE) <= date.fromisoformat(on) <= d + timedelta(days=U.HOLD):
        return r | {"reason": "swap or rename", "note": f"{what} {on}"}
    hl, kr = (U.live_on(venues[v], coin, d) for v in ("hyperliquid", "kraken"))
    return r | {"status": "event", "hyperliquid": "yes" if hl else "no", "kraken": "yes" if kr else "no", "note": note}


def table(root: Path) -> list[dict]:
    """Every stored spot and monitoring notice whose exit lies before the lockbox, in order of time."""
    df = pl.read_parquet(root / "book_depth/delistings.parquet")
    perps, venues = df.filter((pl.col("kind") == "perp") & pl.col("announced_us").is_not_null()), U.venue_days(root)
    rows = df.filter(pl.col("kind").is_in(KINDS) & pl.col("announced_us").is_not_null()).sort("known_us", "base", "kind")
    out, firsts = [], {}
    for row in rows.iter_rows(named=True):
        if entry_day(row["known_us"]) > LAST_D:
            continue
        coin, notice = row["base"], pit.day_of(row["known_us"])
        same = coin in firsts and (notice - firsts[coin]).days <= APART
        if not same:
            firsts[coin] = notice
        out.append(judge(root, row, firsts[coin] if same else None, perps, venues))
    return out


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def counts(rows: list[dict]) -> dict:
    """What the table holds, no price."""
    ev = [r for r in rows if r["status"] == "event"]
    n = lambda k, x: len({r["day"] for r in ev if r[k] == x})  # noqa: E731
    out: dict[str, int] = {}
    for r in rows:
        if r["status"] == "out":
            out[r["reason"]] = out.get(r["reason"], 0) + 1
    perp = [r for r in rows if r["reason"] != "no perp"]
    return {"rows": len(rows), "with_perp": len(perp), "notice_days": len({r["day"] for r in perp}), "left_out": out,
            "events": len(ev), "days": len({r["day"] for r in ev}), "kinds": {k: n("kind", k) for k in KINDS},
            "years": {y: len({r["day"] for r in ev if r["day"][:4] == y}) for y in sorted({r["day"][:4] for r in ev})},
            "reachable": sum("yes" in (r["hyperliquid"], r["kraken"]) for r in ev),
            "hyperliquid": sum(r["hyperliquid"] == "yes" for r in ev), "kraken": sum(r["kraken"] == "yes" for r in ev),
            "ends_in_text": sum(r["note"].startswith("the notice settles") for r in rows)}


# ---------------------------------------------------------------- the statistics, over announcement days

def missed(ev: dict, coin: pl.DataFrame, btc: pl.DataFrame) -> float:
    """The coin's return minus BTC's from the last daily close before the notice to the entry: what the rule misses."""
    d, e = date.fromisoformat(ev["day"]), date.fromisoformat(ev["notice"][:10]) - timedelta(days=1)
    c, b = (dict(zip(x["day"].to_list(), x["close"].to_list())) for x in (coin, btc))
    return c[d] / c[e] - b[d] / b[e]


def by_day(rows: list[dict]) -> list[dict]:
    """One observation an announcement day: the mean of its coins, the highest of their peaks."""
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["day"], []).append(r)
    return [{"market": " ".join(r["market"] for r in g), "day": d, "reachable": any(r["reachable"] for r in g),
             "peak": max(r["peak"] for r in g), "why": "hold" if all(r["why"] == "hold" for r in g) else "stopped",
             **{k: float(np.mean([r[k] for r in g])) for k in ("net", "missed", *PARTS)}}
            for d, g in sorted(groups.items())]


def boot_days(days: list[dict]) -> float:
    """upbit_listing_fade.boot_months with every announcement day as a block of its own."""
    return U.boot_months([{"day": f"{i:07d}", "net": r["net"]} for i, r in enumerate(days)])


def summary(rows: list[dict]) -> dict:
    days = by_day(rows)
    d, miss = [date.fromisoformat(r["day"]) for r in days], [r["missed"] for r in days]
    one = lambda keep: U.brief(by_day([r for r in rows if keep(r)]))  # noqa: E731
    return {**U.summary(days), "boot5": boot_days(days), "coins": len(rows),
            "reachable": one(lambda r: r["reachable"]), "not_reachable": one(lambda r: not r["reachable"]),
            "missed": float(np.mean(miss)), "missed_median": float(np.median(miss)),
            "worst_coin": min(rows, key=lambda r: r["net"]), "peak": max(rows, key=lambda r: r["peak"]),
            "stopped": sum(r["why"] != "hold" for r in rows),
            "overlap": sum((b - a).days < U.HOLD for a, b in zip(d, d[1:]))}


def reading(s: dict, stress_mean: float) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("at least 30 announcement days", s["events"] >= BAR["days"]),
             ("mean net above 150 bps", s["mean"] > BAR["mean"]),
             ("t above 2.5", (s["t"] or 0) > BAR["t"]),
             ("bootstrap 5 % bound over announcement days above 0", s["boot5"] > 0),
             ("both halves above 0", len(h) == 2 and min(h) > 0),
             ("mean at 120 bps above 0", stress_mean > 0),
             ("mean without the three best days above 0", s["without_best3"].get("mean", -1) > 0)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


# ---------------------------------------------------------------- the run

def run(register: bool = True, root: Path | None = None, events: list[dict] | None = None) -> dict:
    events = U.read_events(EVENTS) if events is None else events
    n = counts(events)
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "counts": n}
    if n["days"] < BAR["days"]:                                         # before the trial, any bar and any return
        U.log(f"{n['days']} announcement days, {BAR['days']} needed: not judged, no return computed")
        return o | {"trials": [], "reading": {"verdict": "not judged, too few", "rules": []}}
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or U.data_root()
    btc = (U.bars(root, "BTCUSDT"), U.funding(root, "BTCUSDT"))
    use = [e for e in events if e["status"] == "event"]
    data = {e["perp"]: (U.bars(root, e["perp"]), U.funding(root, e["perp"])) for e in use}
    short = sorted(s for s, x in data.items() if not x[1])
    if short or not btc[1]:
        raise SystemExit(f"no funding for {short or 'BTC'}, the run stops")
    rows = [{**U.trade(e, data[e["perp"]], btc, COST), "kind": e["kind"],
             "missed": missed(e, data[e["perp"]][0], btc[0])} for e in use]
    s, days = summary(rows), by_day(rows)
    stress = U.brief([{**r, "net": r["net"] + COST - STRESS} for r in days])
    o |= {"trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"], "summary": s,
          "stress": stress, "reading": reading(s, stress["mean"]),
          "beside": {**{k: U.brief(by_day([r for r in rows if r["kind"] == k])) for k in KINDS},
                     **{y: U.brief([r for r in days if r["day"][:4] == y]) for y in sorted({r["day"][:4] for r in days})},
                     "in sample (to 2023)": U.brief([r for r in days if r["day"] < str(U.VALIDATION)]),
                     "validation (from 2024)": U.brief([r for r in days if r["day"] >= str(U.VALIDATION)])},
          "events": rows}
    U.log(f"{s['events']} announcement days, mean {s['mean'] * 1e4:+.0f} bps, t {s['t'] or 0:.2f}: "
          f"{o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Short the perp after Binance's spot delisting or monitoring notice

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv`
(committed before the run). Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The part below the marker is
generated.
"""


def numbers(o: dict) -> list[str]:
    """The tables of a run that was judged."""
    s, cols = o["summary"], ["set", "days", "mean", "median", "won", "t"]
    row = lambda n, x: {("days" if k == "events" else k): v for k, v in U._row(n, x).items()}  # noqa: E731
    p, w, c, k = s["parts"], s["worst"], s["worst_coin"], s["peak"]
    h = [row(f"{n} half ({x['from']} to {x['to']})", x) for n, x in zip(("first", "second"), s["halves"])]
    ev = [{"coin": r["market"], "day": r["day"], "kind": r["kind"], "net": U._b(r["net"]),
           "price": U._b(r["coin_px"] + r["btc_px"]), "funding": U._b(r["f_coin"] + r["f_btc"]),
           "missed": U._b(r["missed"]), "peak": f"{r['peak'] * 100:+.0f} %",
           "reachable": r["reachable"]} for r in o["events"]]
    return [
        f"bps of N, the notional of one leg; {COST * 1e4:.0f} bps a round trip of the pair; one observation an "
        f"announcement day. Trials: {', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        "\n## Result\n",
        dc.table([row("all days", s), row("at 120 bps", o["stress"]), *h,
                  row("without the best three", s["without_best3"]),
                  row("reachable (Hyperliquid or Kraken)", s["reachable"]),
                  row("not reachable", s["not_reachable"])], cols),
        f"\nBootstrap over announcement days, 5 % bound of the mean: {U._b(s['boot5'])} bps. {s['overlap']} days open "
        "while the one before is held.\n",
        f"The mean split: price {U._b(p['coin_px'] + p['btc_px'])} (coin {U._b(p['coin_px'])}, BTC {U._b(p['btc_px'])}), "
        f"funding {U._b(p['f_coin'] + p['f_btc'])} (coin {U._b(p['f_coin'])}, BTC {U._b(p['f_btc'])}), costs "
        f"{U._b(p['cost'])}.\n",
        "Missed, the coin against BTC from the last daily close before the notice to the entry: mean "
        f"{U._b(s['missed'])}, median {U._b(s['missed_median'])} bps.\n",
        f"Worst day: {w['day']} ({w['market']}), {U._b(w['net'])} bps; worst coin: {c['market']} {c['day']}, "
        f"{U._b(c['net'])} bps. Highest price against a short inside the hold: {k['market']} {k['day']}, "
        f"{k['peak'] * 100:+.0f} %. {s['stopped']} perps stopped trading inside.\n",
        "## Beside, judging nothing\n", dc.table([row(n, x) for n, x in o["beside"].items()], cols),
        "\n## Every event\n",
        dc.table(ev, ["coin", "day", "kind", "net", "price", "funding", "missed", "peak", "reachable"])]


def markdown(o: dict) -> str:
    n = o["counts"]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read.\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        *(numbers(o) if o["reading"]["rules"] else
          [f"{n['days']} announcement days, {BAR['days']} needed. As registered the run stopped at the count: no return "
           "computed, 0 trials registered."]),
        f"\n## Events\n\n{n['rows']} rows of a notice and a coin with an exit before the lockbox, {n['with_perp']} of "
        f"them with a perp on {n['notice_days']} days. {n['events']} are events on **{n['days']} announcement days**: "
        + ", ".join(f"{k} {v}" for k, v in n["kinds"].items()) + "; by year "
        + ", ".join(f"{y} {v}" for y, v in n["years"].items())
        + f". On the day {n['reachable']} of the events were listed on Hyperliquid or Kraken Futures "
        f"({n['hyperliquid']} and {n['kraken']}).\n",
        dc.table([{"left out": k, "rows": v} for k, v in sorted(n["left_out"].items(), key=lambda x: -x[1])],
                 ["left out", "rows"]),
        f"\n{n['ends_in_text']} rows fell because the spot notice's own text settles the perp."])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        rows = table(U.data_root())
        write_events(rows)
        U.log(json.dumps(counts(rows)))
        return 0
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
