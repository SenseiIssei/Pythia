"""cb_small_capital: which long-only spot paper book can a real Coinbase account of 50, 100 or 200 USD hold, from which
capital all of its positions, and what Coinbase's fees and spread would have cost it a year on its paper record.

Pre-registered in results/cb_small_capital_prereg.md; results in results/cb_small_capital.md and .json.

    python -m lab.experiments.cb_small_capital

Reads <data>/paper/<book>/journal.csv of the 14 books (every row: weights, turnover, paper_cost_bps, equity) and, once
at run time, Coinbase Exchange's public product list and one ticker per coin held (no key). A row holds each listed
coin at C x w; under the product's minimum order it is not held, nothing is handed to the other coins. No trial;
changes no book, size, rule, executor or key, and sends no order.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ..data import ROOT
from . import director_common as dc

NAME = "cb_small_capital"
PREREG = "results/cb_small_capital_prereg.md"
RESULTS = dc.RESULTS
BOOKS = ["tsmom", "tsmom_regime", "tsmom_top20", "breakout_top10", "tsmom_tranches", "tsmom_tranches_lowmax",
         "tsmom_tranches_lowkr", "memes_rotation", "memes_tsmom", "trend4h_pullback", "btc_gated", "small50_tsmom1",
         "small50_tsmom1_wk", "small100_breakout_sol3"]
CAPITALS = [50.0, 100.0, 200.0]
FEES = {"taker": 0.005, "maker": 0.0025}   # the owner's account, read on 2026-12-09
DEFAULT_MIN = 1.0                          # USD, where a product has no min_market_funds
API = "https://api.exchange.coinbase.com"
EPS = 1e-12


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "pythia-lab", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def cb_listing(products: list[dict]) -> dict[str, float]:
    """{coin: minimum order in USD} of the products <coin>-USD that are online and neither disabled nor cancel only."""
    out = {}
    for p in products:
        if (p.get("quote_currency") != "USD" or p.get("status") != "online" or p.get("trading_disabled")
                or p.get("cancel_only")):
            continue
        m = _f(p.get("min_market_funds"))
        out[str(p.get("base_currency"))] = m if m and m > 0 else DEFAULT_MIN
    return out


def half_spread(ticker: dict) -> float | None:
    bid, ask = _f(ticker.get("bid")), _f(ticker.get("ask"))
    if not bid or not ask or ask < bid:
        return None
    return (ask - bid) / (ask + bid)


def cb_spreads(coins: list[str], fetch=fetch_json, pause: float = 0.15) -> dict[str, float | None]:
    out = {}
    for c in coins:
        try:
            out[c] = half_spread(fetch(f"{API}/products/{c}-USD/ticker"))
        except Exception:                      # noqa: BLE001  a coin without an answer gets the median (prereg)
            out[c] = None
        time.sleep(pause)
    return out


def weights(cell: str | None) -> dict[str, float]:
    try:
        raw = json.loads(cell or "{}")
    except ValueError:
        return {}
    return {str(c): float(w) for c, w in raw.items() if _f(w)}


def journal_rows(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def deltas(ws: list[dict[str, float]]) -> list[dict[str, float]]:
    """Rule 5: |w today - w the row before| per coin, the first row against an empty book."""
    out, prev = [], {}
    for w in ws:
        out.append({c: abs(w.get(c, 0.0) - prev.get(c, 0.0)) for c in set(w) | set(prev)
                    if abs(w.get(c, 0.0) - prev.get(c, 0.0)) > EPS})
        prev = w
    return out


def cell(ws: list[dict[str, float]], dws: list[dict[str, float]], listing: dict[str, float], cap: float) -> dict:
    """Rules 2, 3 and 5 at capital `cap`."""
    kept = []
    for w in ws:
        tot = sum(w.values())
        if tot <= EPS:
            continue
        held = sum(x for c, x in w.items() if c in listing and cap * x >= listing[c] - EPS)
        kept.append(held / tot)
    tot_dw = sum(x for d in dws for c, x in d.items() if c in listing)
    small = sum(x for d in dws for c, x in d.items() if c in listing and cap * x < listing[c] - EPS)
    return {"capital": cap, "rows_held": len(kept), "rows_full": sum(k >= 1 - 1e-9 for k in kept),
            "kept_mean": statistics.fmean(kept) if kept else None, "kept_min": min(kept) if kept else None,
            "fits": bool(kept) and all(k >= 1 - 1e-9 for k in kept),
            "small_trade_share": small / tot_dw if tot_dw > EPS else None}


def book_result(book: str, rows: list[dict], listing: dict[str, float], hs: dict[str, float | None]) -> dict:
    ws = [weights(r.get("weights")) for r in rows]
    base = {"book": book, "rows": len(rows), "first": rows[0].get("date") if rows else None,
            "last": rows[-1].get("date") if rows else None}
    if not rows:
        return {**base, "missing": True, "verdict": "no journal"}
    if any(x < 0 for w in ws for x in w.values()) or any(sum(w.values()) > 1 + 1e-6 for w in ws):
        return {**base, "out": True, "verdict": "out: a weight below 0 or a sum above 1"}
    held_rows = [w for w in ws if sum(w.values()) > EPS]
    coins = sorted(set().union(*ws))
    unlisted = sorted(c for c in coins if c not in listing)
    unl_share = max((sum(x for c, x in w.items() if c not in listing) / sum(w.values()) for w in held_rows),
                    default=None)
    dws = deltas(ws)
    cells = [cell(ws, dws, listing, c) for c in CAPITALS]
    need = (None if unlisted or not held_rows else
            max(listing[c] / x for w in held_rows for c, x in w.items() if x > EPS))
    # rule 6: the book's half spread, each coin weighted by its summed |dw|; a coin without a ticker gets the median
    known = [v for v in hs.values() if v is not None]
    med = statistics.median(known) if known else None
    traded = {}
    for d in dws:
        for c, x in d.items():
            if c in listing:
                traded[c] = traded.get(c, 0.0) + x
    num = sum(x * (hs.get(c) if hs.get(c) is not None else med or 0.0) for c, x in traded.items())
    hs_book = num / sum(traded.values()) if traded else None
    n = len(rows)
    rec = {"half_spread": hs_book, "paper_cost_year": None, "paper_return_year": None,
           "cb_cost_year": {k: None for k in FEES}, "cb_return_year": {k: None for k in FEES}}
    if n > 1:
        k = 365 / (n - 1)
        turn = sum(_f(r.get("turnover")) or 0.0 for r in rows[1:])
        pc = sum((_f(r.get("paper_cost_bps")) or 0.0) / 1e4 for r in rows[1:]) * k
        e0, e1 = _f(rows[0].get("equity")), _f(rows[-1].get("equity"))
        ret = (e1 / e0 - 1) * k if e0 and e1 is not None else None
        rec["paper_cost_year"], rec["paper_return_year"], rec["turnover_year"] = pc, ret, turn * k
        for name, fee in FEES.items():
            cc = turn * (fee + (hs_book or 0.0)) * k
            rec["cb_cost_year"][name] = cc
            rec["cb_return_year"][name] = None if ret is None else ret + pc - cc
    fits = [c["capital"] for c in cells if c["fits"]]
    if not held_rows:
        verdict = "no holdings in the record"
    elif unlisted:
        verdict = f"never: unlisted ({', '.join(unlisted)})"
    elif fits:
        verdict = f"fits {fits[0]:g} USD"
    else:
        verdict = f"needs {need:,.0f} USD"
    return {**base, "coins": coins, "positions_max": max((len(w) for w in held_rows), default=0),
            "rows_held": len(held_rows), "unlisted": unlisted, "unlisted_share": unl_share, "need": need,
            "cells": cells, "record": rec, "fits": fits, "verdict": verdict}


def study(root: Path | None = None, fetch=fetch_json, pause: float = 0.15) -> dict:
    root = root or ROOT
    journals = {b: journal_rows(root / "paper" / b / "journal.csv") for b in BOOKS}
    products = fetch(f"{API}/products")
    listing = cb_listing(products)
    held = sorted({c for rows in journals.values() for r in rows for c in weights(r.get("weights"))})
    hs = cb_spreads([c for c in held if c in listing], fetch, pause)
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "trials": 0,
           "fees": FEES, "listed": len(listing),
           "snapshot": {c: {"listed": c in listing, "min_usd": listing.get(c), "half_spread": hs.get(c)}
                        for c in held},
           "books": {b: book_result(b, journals[b], listing, hs) for b in BOOKS}}
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# cb_small_capital: the slow spot paper books at 50, 100 and 200 USD on Coinbase

Pre-registered in `results/cb_small_capital_prereg.md`. Code: `lab.experiments.cb_small_capital`, tests
`tests/test_cb_small_capital.py`. Paper only: no book, size, executor or key changed, no order sent or previewed. The
part below the marker is generated.
"""


def _p(x, f: str = ".1f") -> str:
    if x is None:
        return "n/a"
    s = format(x * 100, f)
    return (format(0.0, f) if float(s) == 0 else s) + " %"          # no "-0.0 %"


def _bps(x) -> str:
    return "n/a" if x is None else f"{x * 1e4:.1f}"


def markdown(o: dict) -> str:
    bs = [x for x in o["books"].values() if not x.get("missing") and not x.get("out")]
    md = [f"Generated {o['generated']}. Coinbase lists {o['listed']} coins against USD today (public `GET /products`, "
          f"online, not disabled, not cancel only). Holdings, turnover, paper costs and equity from every row of each "
          f"book's `paper/<book>/journal.csv`; a year = the rows after the first x 365 / (rows - 1), a short record, "
          f"not a forecast. Fees: the account's taker {FEES['taker'] * 100:.2f} % and maker "
          f"{FEES['maker'] * 100:.2f} %, plus each book's half spread. No trial.\n"]
    md.append("## Verdict per book\n")
    md.append(dc.table([{"book": x["book"], "rows": x["rows"], "rows held": x["rows_held"],
                         "positions (max)": x["positions_max"], "unlisted on Coinbase": _p(x["unlisted_share"]),
                         "need (USD)": "never" if x["need"] is None else f"{x['need']:,.0f}",
                         "small trades at 100 USD": _p(next(c for c in x["cells"] if c["capital"] == 100.0)
                                                       ["small_trade_share"], ".0f"),
                         "verdict": x["verdict"]} for x in bs],
                       ["book", "rows", "rows held", "positions (max)", "unlisted on Coinbase", "need (USD)",
                        "small trades at 100 USD", "verdict"]))
    md.append("\n## Costs and return a year on the paper record\n")
    md.append(dc.table([{"book": x["book"], "from": x["first"], "to": x["last"],
                         "turnover a year": "n/a" if x["record"].get("turnover_year") is None
                         else f"{x['record']['turnover_year']:.1f}",
                         "half spread (bps)": _bps(x["record"]["half_spread"]),
                         "paper cost": _p(x["record"]["paper_cost_year"]),
                         "Coinbase taker": _p(x["record"]["cb_cost_year"]["taker"]),
                         "Coinbase maker": _p(x["record"]["cb_cost_year"]["maker"]),
                         "paper return": _p(x["record"]["paper_return_year"]),
                         "return at taker": _p(x["record"]["cb_return_year"]["taker"]),
                         "return at maker": _p(x["record"]["cb_return_year"]["maker"])} for x in bs],
                       ["book", "from", "to", "turnover a year", "half spread (bps)", "paper cost", "Coinbase taker",
                        "Coinbase maker", "paper return", "return at taker", "return at maker"]))
    md.append("\n## Per capital\n")
    rows = []
    for x in bs:
        for c in x["cells"]:
            rows.append({"book": x["book"], "USD": f"{c['capital']:g}",
                         "rows with every position": f"{c['rows_full']} of {c['rows_held']}",
                         "kept share (mean)": _p(c["kept_mean"], ".0f"), "kept share (lowest)": _p(c["kept_min"], ".0f"),
                         "trades under the minimum": _p(c["small_trade_share"], ".0f"), "fits": c["fits"]})
    md.append(dc.table(rows, ["book", "USD", "rows with every position", "kept share (mean)", "kept share (lowest)",
                              "trades under the minimum", "fits"]))
    md.append("\n## The coins the books held\n")
    md.append(dc.table([{"coin": c, "listed": s["listed"], "minimum (USD)": "" if s["min_usd"] is None
                         else f"{s['min_usd']:g}", "half spread (bps)": _bps(s["half_spread"])}
                        for c, s in sorted(o["snapshot"].items())],
                       ["coin", "listed", "minimum (USD)", "half spread (bps)"]))
    odd = [f"{b} ({x['verdict']})" for b, x in o["books"].items() if x.get("missing") or x.get("out")]
    if odd:
        md.append(f"\nNot measured: {', '.join(odd)}.")
    md.append("\nTrades under the minimum are approximated from the change of the end of day weights (rule 5); they "
              "could not be placed, so a real account drifts from the paper there. Whether the owner's EU account may "
              "trade each product is not in the public list. Nothing is decided here; the owner decides.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    o = study()
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
