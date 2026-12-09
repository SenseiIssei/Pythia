"""hl_small_capital: which perps paper book can a real account of 50, 100 or 200 USD hold on Hyperliquid, with how many
of its positions, from which capital all of them, and at what cost a year.

Pre-registered in results/hl_small_capital_prereg.md (re-registered on 2026-12-07 after lane 12064's first run, whose
commits were lost); results in results/hl_small_capital.md and .json.

    PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.hl_small_capital [--no-register]

Reads only <data>: each book's newest paper/<book>/state.json (the weights, a signed share of its equity), its
journal.csv (costs, funding, return over every row) and free/perps_all/hyperliquid/listings.json (what Hyperliquid
lists). On the paper share: an account of C USD at leverage L holds each listed coin at C x L x |w|, never more to
fill what is dropped; under 10 USD is not held. 20 counted trials, registered by id once (they are in R5 since
2026-12-01). Changes no book, size, rule, executor or wallet.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import metrics
from ..data import ROOT
from ..ops import capital as K
from . import director_common as dc
from .picks_ls import COST as PICKS_COST   # what picks_ls_v2 books per unit traded

NAME = "hl_small_capital"
PREREG = "results/hl_small_capital_prereg.md"
RESULTS = dc.RESULTS
BOOKS = ["funding_carry", "perps_neutral", "m4_perps", "m4_hl_small", "picks_ls_v2"]
CAPITALS = [50.0, 100.0, 200.0]
LEVERAGES = [1.0, 2.0]                 # 2: lab.paper.hl_dryrun's gross cap
FIT_L = 2.0
MIN_ORDER = 10.0                       # Hyperliquid's minimum order, USD
TRIALS = [{"id": f"hand:{NAME}:{b}:{c}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for b in BOOKS for c in ("50", "100", "200")] + \
         [{"id": f"hand:{NAME}:{b}:need", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for b in BOOKS]


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def base(sym: str) -> str:
    """A coin's base on every venue's spelling: BTCUSDT, 1000PEPEUSDT, PEPE and Hyperliquid's kPEPE all to BTC, PEPE."""
    s = sym[:-4] if sym.endswith("USDT") else sym
    if s.startswith("1000") and len(s) > 4:
        s = s[4:]
    if s.startswith("k") and s[1:].isupper():
        s = s[1:]
    return s


def hl_listed(path: Path | None = None) -> set[str]:
    """The bases Hyperliquid lists today: a first day and not delisted (T12b's listing history)."""
    path = path or ROOT / "free" / "perps_all" / "hyperliquid" / "listings.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {base(c) for c, v in raw.items() if v.get("first_day") and not v.get("delisted")}


def weights(book: str, st: dict) -> dict[str, float]:
    """{base: signed weight} as a share of the book's equity, from its state."""
    if book == "m4_hl_small":
        eq = _f(st.get("equity_usd")) or 0.0
        mid = st.get("mid") or {}
        return {base(c): u * mid[c] / eq for c, u in (st.get("units") or {}).items() if eq > 0 and mid.get(c) and u}
    if book == "picks_ls_v2":
        eq = _f(st.get("equity")) or 0.0
        return {base(s): (1 if p["side"] == "long" else -1) * p["qty"] * p["price"] / eq
                for s, p in (st.get("positions") or {}).items() if eq > 0 and p.get("qty")}
    return {base(s): float(w) for s, w in (st.get("weights") or {}).items() if w}


def holding(w: dict[str, float], listed: set[str], capital: float, lev: float) -> dict:
    """Rule 2: what an account of `capital` at `lev` holds of the paper weights."""
    tot = sum(abs(x) for x in w.values())
    held = {s: x for s, x in w.items() if s in listed and capital * lev * abs(x) >= MIN_ORDER}
    small = [s for s, x in w.items() if s in listed and s not in held]
    kept = sum(abs(x) for x in held.values()) / tot if tot else 0.0
    return {"capital": capital, "leverage": lev, "positions": len(w), "held": len(held), "too_small": len(small),
            "kept": kept, "gross_usd": capital * lev * sum(abs(x) for x in held.values()),
            "smallest_usd": min((capital * lev * abs(x) for s, x in w.items() if s in listed), default=None)}


def need(w: dict[str, float], listed: set[str], lev: float) -> float | None:
    """Rule 4: the smallest capital at which every position is held; None when anything is unlisted."""
    if not w or any(s not in listed for s in w):
        return None
    return MIN_ORDER / (lev * min(abs(x) for x in w.values()))


def journal_rows(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def record(book: str, rows: list[dict]) -> dict:
    """Rules 5 and 6 on the paper record: fees, spread and impact, funding paid (plus = paid) and the return, each a
    share of equity a year (sum over the rows x 365 / days)."""
    n = len(rows)
    if not n:
        return {"days": 0, "first": None, "last": None, "cost_year": None, "funding_year": None, "return_year": None}
    eq = [_f(r.get("equity")) for r in rows]
    if book == "picks_ls_v2":
        cost = sum((_f(r.get("turnover")) or 0.0) * PICKS_COST for r in rows)
        fund = sum(-(_f(r.get("funding_pnl")) or 0.0) / e for r, e in zip(rows, eq) if e)
    else:
        cost = sum((_f(r.get("paper_cost_bps")) or 0.0) / 1e4 for r in rows)
        fund = (sum(-(_f(r.get("funding_pct")) or 0.0) / 100 for r in rows) if "funding_pct" in rows[0] else None)
    ret = (eq[-1] / eq[0] - 1) * 365 / (n - 1) if n > 1 and eq[0] and eq[-1] is not None else None
    return {"days": n, "first": rows[0].get("date"), "last": rows[-1].get("date"), "cost_year": cost * 365 / n,
            "funding_year": None if fund is None else fund * 365 / n, "return_year": ret}


def _times(x: float | None, k: float) -> float | None:
    return None if x is None else x * k


def book_result(book: str, st: dict, rows: list[dict], listed: set[str]) -> dict:
    w = weights(book, st)
    tot = sum(abs(x) for x in w.values())
    unl = sorted(s for s in w if s not in listed)
    rec = record(book, rows)
    cells = []
    for c in CAPITALS:
        for lev in LEVERAGES:
            h = holding(w, listed, c, lev)
            k = lev * h["kept"]
            h.update({"cost_year": _times(rec["cost_year"], k), "funding_year": _times(rec["funding_year"], k),
                      "return_year": _times(rec["return_year"], k)})
            cells.append(h)
    needs = {f"{lev:g}x": need(w, listed, lev) for lev in LEVERAGES}
    k1 = K.min_capital_usd(rows[-1] if rows else None, MIN_ORDER)[0]
    fits = [c for c in CAPITALS if next(h for h in cells if h["capital"] == c and h["leverage"] == FIT_L)["kept"]
            >= 1.0 - 1e-12]
    n2 = needs[f"{FIT_L:g}x"]
    verdict = (f"fits {fits[0]:g} USD" if fits else f"needs {n2:.0f} USD at {FIT_L:g}x" if n2 is not None
               else "never: unlisted")
    at_need = None
    if n2 is not None:
        k = FIT_L
        at_need = {"capital": n2, "cost_year": _times(rec["cost_year"], k),
                   "funding_year": _times(rec["funding_year"], k), "return_year": _times(rec["return_year"], k)}
    ms = st.get("last_run_ms")
    return {"book": book, "snapshot": (datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="minutes")
                                       if ms else None),
            "positions": len(w), "gross": tot, "unlisted": unl,
            "unlisted_share": sum(abs(w[s]) for s in unl) / tot if tot else None,
            "smallest_w": min((abs(x) for x in w.values()), default=None), "record": rec, "cells": cells,
            "need": needs, "k1_min_capital": k1, "at_need": at_need, "fits": fits, "verdict": verdict}


def study(root: Path | None = None, listing: Path | None = None, register=metrics.register,
          pool_fn=metrics.trial_pool) -> dict:
    root = root or ROOT
    if register:
        register(TRIALS)                                      # by id: the 20 from 2026-12-01 count once
    listed = hl_listed(listing or root / "free" / "perps_all" / "hyperliquid" / "listings.json")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
           "trials": [t["id"] for t in TRIALS], "listed": len(listed), "books": {}}
    for b in BOOKS:
        d = root / "paper" / b
        try:
            st = json.loads((d / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out["books"][b] = {"book": b, "verdict": "no state", "missing": True}
            continue
        out["books"][b] = book_result(b, st, journal_rows(d / "journal.csv"), listed)
    out["pool"] = pool_fn(None)["n_trials"] if pool_fn else None
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# hl_small_capital: the perps paper books at 50, 100 and 200 USD on Hyperliquid

Pre-registered in `results/hl_small_capital_prereg.md`, re-registered on 2026-12-07 after lane 12064's first run (its
commits were lost in a merge conflict; its numbers are quoted there). Code: `lab.experiments.hl_small_capital`, tests
`tests/test_hl_small_capital.py`. Paper only: no book, size, executor or wallet changed. The part below the marker is
generated.
"""


def _p(x, f: str = ".1f") -> str:
    if x is None:
        return "n/a"
    s = format(x * 100, f)
    return (format(0.0, f) if float(s) == 0 else s) + " %"          # no "-0.0 %"


def _u(x) -> str:
    return "never" if x is None else f"{x:,.0f}"


def markdown(o: dict) -> str:
    bs = [x for x in o["books"].values() if not x.get("missing")]
    pool = f"; pool {o['pool']:,}" if o.get("pool") is not None else ""
    md = [f"Generated {o['generated']}. Hyperliquid lists {o['listed']} coins today "
          f"(`free/perps_all/hyperliquid/listings.json`). Weights from each book's newest `paper/<book>/state.json`, "
          f"costs, funding and return from its `journal.csv`, a year = sum over the rows x 365 / days (a short record, "
          f"not a forecast). Trials: 20 hand, `hand:hl_small_capital:<book>:<50|100|200|need>`, counted once by id"
          f"{pool}.\n"]
    md.append("## Verdict per book\n")
    md.append(dc.table([{"book": x["book"], "snapshot": x["snapshot"], "positions": x["positions"],
                         "gross": f"{x['gross']:.2f}", "unlisted on Hyperliquid": _p(x["unlisted_share"]),
                         "need 1x (USD)": _u(x["need"]["1x"]), "need 2x (USD)": _u(x["need"]["2x"]),
                         "K1 minimum (USD)": _u(x["k1_min_capital"]), "verdict": x["verdict"]} for x in bs],
                       ["book", "snapshot", "positions", "gross", "unlisted on Hyperliquid", "need 1x (USD)",
                        "need 2x (USD)", "K1 minimum (USD)", "verdict"]))
    for x in bs:
        if x["unlisted"]:
            md.append(f"\n{x['book']} unlisted: {', '.join(x['unlisted'])}.")
    md.append("\n## Per capital and leverage\n")
    rows = []
    for x in bs:
        for h in x["cells"]:
            rows.append({"book": x["book"], "USD": f"{h['capital']:g}", "L": f"{h['leverage']:g}x",
                         "held": f"{h['held']} of {h['positions']}", "under 10 USD": h["too_small"],
                         "kept share": _p(h["kept"], ".0f"), "gross USD": f"{h['gross_usd']:.1f}",
                         "fees, spread, impact a year": _p(h["cost_year"]), "funding paid a year": _p(h["funding_year"]),
                         "return a year": _p(h["return_year"])})
    md.append(dc.table(rows, ["book", "USD", "L", "held", "under 10 USD", "kept share", "gross USD",
                              "fees, spread, impact a year", "funding paid a year", "return a year"]))
    md.append("\n## The paper record each line is scaled from\n")
    md.append(dc.table([{"book": x["book"], "rows": x["record"]["days"],
                         "from": x["record"]["first"], "to": x["record"]["last"],
                         "fees, spread, impact a year": _p(x["record"]["cost_year"]),
                         "funding paid a year": _p(x["record"]["funding_year"]),
                         "return a year": _p(x["record"]["return_year"]),
                         "at the need (2x)": ("" if not x["at_need"] else
                                              f"{_u(x['at_need']['capital'])} USD: costs "
                                              f"{_p(x['at_need']['cost_year'])}, funding "
                                              f"{_p(x['at_need']['funding_year'])}, return "
                                              f"{_p(x['at_need']['return_year'])}")} for x in bs],
                       ["book", "rows", "from", "to", "fees, spread, impact a year", "funding paid a year",
                        "return a year", "at the need (2x)"]))
    miss = [b for b, x in o["books"].items() if x.get("missing")]
    if miss:
        md.append(f"\nNo state: {', '.join(miss)}.")
    md.append("\nFunding: plus = paid, minus = earned; perps_neutral books its funding inside its return (n/a). "
              "Nothing is decided here; the owner decides.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    o = study(register=metrics.register if "--no-register" not in argv else None)
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
