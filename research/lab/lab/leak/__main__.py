"""The weekly leak check (job leak-check, T1): every feature, the zoo's feature builders, the active G2 shadows' specs,
the paper books' weight functions and their panel builder through the harness, and since T1b the ladder's books on
other data and xs_daily's panel builder (other_books); reports/leak/latest.md and .json.

  python -m lab.leak                 everything
  python -m lab.leak --only books    one part: features, zoo, specs, books

A failing feature, builder or book is a red line `leak <kind> <name>` in the health check (ops/jobs.py reads
latest.json); the factories check their genomes and specs themselves before each held-back look. A part that cannot
run (its data missing) is one red result with the error, the rest still runs. Exit 0 unless the run itself breaks.
No trial, no performance number (results/leak_harness_prereg.md).
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone

import polars as pl

from .. import report
from . import checks, reason

NAME = "leak"
PARTS = ("features", "zoo", "specs", "books")
PANEL_DAYS = 900                      # the panel builder on every coin's last 900 days


def _failed(kind: str, name: str, e: Exception) -> dict:
    return {"kind": kind, "name": name, "ok": False, "runs": 0, "cuts": [], "leaks": [], "first": None,
            "error": f"{type(e).__name__}: {e}"[:300]}


def features() -> list[dict]:
    return checks.all_features() + [checks.candles(f) for f in ("1h", "1d")]


def specs() -> list[dict]:
    """The model factory's active shadows (models/factory/shadows.json), each on its target's panel."""
    from ..models import factory as mf
    members = [m for m in mf._read_json(mf.shadows_path(), {"members": []})["members"] if m.get("status") != "retired"]
    P, bad = mf.Panels(), checks.bad_inputs()
    return [checks.spec(P.get(m["target"]), m["spec"], bad) for m in members]


def books() -> list[dict]:
    from ..experiments import fam_common as fc, memecoins as w7
    from ..paper import btc_gated, memes
    out = []
    P = fc.load_panel()
    w7p = {"memes": lambda: w7.build_panel(w7.load_frames(memes.SYMBOLS)),
           "btc_gated": lambda: w7.build_panel(w7.load_frames((btc_gated.SYMBOL,)))}
    for name, fn in checks.book_functions().items():
        try:
            out.append(checks.book(name, fn, w7p[name]() if name in w7p else P))
        except Exception as e:          # noqa: BLE001 (its panel could not be built)
            out.append(_failed("book", name, e))
    out += other_books(P)
    del P
    long = fc.build_daily_panel()
    long = long.filter(pl.col("day") > long["day"].max() - PANEL_DAYS * checks.DAY)
    out.append(checks.panel_builder(long, fc.perp_daily_for(int(long["day"].max()))))
    return out


def other_books(P) -> list[dict]:
    """The ladder's books on other data (results/leak_coverage_prereg.md): EQ1's five rules on their closes, S2's two
    on their market (the panel P and SPY's and GLD's closes in <data>/etf/daily), and funding_carry, m4_perps and
    m4_hl_small on the xs_daily panel in the lab cache with each M4 book's cached model; and that panel's builder from
    its raw rows (results/xs_daily_pit_prereg.md); picks_ls_v2 from its raw rows (results/picks_ls_v2_retro_prereg.md);
    S1's stink bids (F1, C1) from their minutes (results/stinkbid_step2_prereg.md); the event books F2, C1, R3F, the Upbit
    fade and HLP from their stored rows (results/event_books_leak_prereg.md).
    A book whose data is missing is one red result with the error, the rest still run."""
    import json
    from functools import cache

    from ..experiments import etf_books_eq1 as eq1, etf_trend as et, smallaccount_s2 as s2
    from ..paper import m4_hl_small, m4_ls as m4, m4_perps, smallaccount

    closes = cache(lambda: eq1.load(to=None))
    market = cache(lambda: s2.market(P, {s: et.parse_stooq((et.CACHE / f"{s}.csv").read_text(encoding="utf-8"))
                                         for s in ("SPY", "GLD")}, 1.0, {}))        # the lab's copy, never fetched
    xp = cache(lambda: checks.xs_panel(m4.CACHE / "xs_daily_panel.parquet"))

    def m4_book(name: str, cfg: dict) -> dict:
        import lightgbm as lgb
        f = m4.CACHE / f"{name}_{cfg['model']}"
        meta = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
        return checks.xs_book(name, xp(), lgb.Booster(model_file=str(f.with_suffix(".txt"))), meta)

    todo = [(f"etf_books {bk}", lambda bk=bk: checks.eq1_book(bk, closes())) for bk in eq1.BOOKS]
    todo += [(f"smallaccount small40_{k}", lambda k=k: checks.s2_book(k, market())) for k in smallaccount.S2_PICKS]
    todo += [("funding_carry", lambda: checks.xs_book("funding_carry", xp())),
             ("m4_perps", lambda: m4_book("m4_perps", m4_perps.CONFIG)),
             ("m4_hl_small", lambda: m4_book("m4_hl_small", m4_hl_small.CONFIG)),
             (checks.XS_BUILDER, checks.xs_builder),
             (checks.PLS_NAME, checks.picks_ls_v2),
             (checks.SB_NAME, checks.stinkbid)]
    todo += list(checks.EVENT_BOOKS.items())
    out = []
    for name, fn in todo:
        try:
            out.append(fn())
        except Exception as e:          # noqa: BLE001 (its data missing: said, the rest still runs)
            out.append(_failed("book", name, e))
    return out


def run(parts=PARTS, log=print) -> dict:
    t0 = time.time()
    results = []
    for part in parts:
        t = time.time()
        try:
            rs = {"features": features, "zoo": checks.zoo, "specs": specs, "books": books}[part]()
        except Exception as e:          # noqa: BLE001 (one part's data missing must not hide the others)
            rs = [_failed({"features": "feature", "specs": "spec", "books": "book"}.get(part, part), f"({part})", e)]
        for r in rs:
            r["why"] = reason(r)
            if not r["ok"]:
                log(f"  {r['kind']} {r['name']}: {r['why']}")
        results += rs
        log(f"leak check {part}: {len(rs)} checked, {sum(not r['ok'] for r in rs)} red ({time.time() - t:.0f} s)")
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "parts": list(parts),
            "checked": len(results), "red": sum(not r["ok"] for r in results), "seconds": round(time.time() - t0),
            "results": results}


KIND = {"feature": "Features (lab.features)", "candles": "Candle windows (C1/C2)", "zoo": "Zoo feature builders",
        "spec": "G2 specs (active shadows)", "book": "Paper books and their panel"}


def markdown(d: dict) -> str:
    md = [f"# Leak check, {d['generated'][:10]}\n",
          "Every function below ran on its full data and on copies where every value after t was shuffled, shifted "
          "or missing, and on the data cut at t (T1, `results/leak_harness_prereg.md`). Anything at or before t "
          "that moves is a leak. No trial, no performance number.\n",
          f"**{d['checked']} checked, {d['red']} red** ({d['seconds']} s).\n"]
    red = [r for r in d["results"] if not r["ok"]]
    if red:
        md += ["## Red\n", "| kind | name | why |", "|---|---|---|"]
        md += [f"| {r['kind']} | {r['name']} | {r['why']} |" for r in red]
        md.append("")
    for k, title in KIND.items():
        rs = [r for r in d["results"] if r["kind"] == k]
        if not rs:
            continue
        md += [f"## {title}\n", "| name | data | result |", "|---|---|---|"]
        md += [f"| {r['name']} | {r.get('data') or 'real'} | {'pass' if r['ok'] else 'RED'}: {r['why']} |" for r in rs]
        md.append("")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lab.leak")
    ap.add_argument("--only", choices=PARTS, action="append")
    a = ap.parse_args(argv)
    d = run(tuple(a.only or PARTS))
    report.write(NAME, markdown(d), d)
    print(f"leak check: {d['checked']} checked, {d['red']} red; reports/{NAME}/latest.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
