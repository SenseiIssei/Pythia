"""Proofs for repair 1 of results/m4_repairs_prereg.md (funding sums rounded, ties in a fixed order). 0 new trials: no
performance is computed, no model is saved, nothing is registered.

  python -m lab.experiments.m4_repairs picks --panel stored --models DIR --out A.json   the books' choice of the last run day
  python -m lab.experiments.m4_repairs picks --panel PATH --models DIR --out B.json     the same on another panel
  python -m lab.experiments.m4_repairs builds --out DIR                                 two builds, compared, one fit on each

`picks` run by the old code on the stored panel and by the new code on a new build, compared with `diff A.json B.json`,
is the plan's part 2. DIR holds the boosters by name: <book>@<model_trained>.txt. Reads <data> only.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl

from ..data import ROOT
from ..paper import funding_carry as carry
from ..paper import m4_ls as m4
from . import xs_daily as xs
from . import xs_fund_noise as fn

DAY = xs.DAY_US
LAST = 30                                                   # days whose choice is compared after the two fits


def stored_panel() -> Path:
    return ROOT / "lab-cache" / "xs_daily_panel.parquet"


def picks(panel: Path, run: str, models: Path) -> dict:
    """Every book's list and target on the day the run of `run` decided on: the newest with 20 scoreable perps, from
    the day before the run back. The holdings before the run and the listings come from the books' own records."""
    yesterday = fn.day_us(run) - DAY
    P = pl.read_parquet(panel).filter(pl.col("day") <= yesterday)
    E = fn.live_ranked(P, yesterday)
    del P
    n = lambda d: E.filter((pl.col("day") == d) & pl.col("perp").is_not_null()).height                    # noqa: E731
    d = next(x for x in (yesterday - j * DAY for j in range(4)) if n(x) >= 20)
    live = set(E.filter(pl.col("day") == d)["perp"].drop_nulls().to_list())
    out = {"run": run, "decision_day": fn.iso(d), "perps": len(live)}

    def booster(book: str) -> lgb.Booster:
        return lgb.Booster(model_file=str(max(models.glob(f"{book}@*.txt"))))

    def ties(c: pl.DataFrame) -> int:
        return c.height - c["score"].n_unique()
    for book, cfg in fn.CFG.items():
        rows = fn.journal(book)
        held = fn.held_kraken(rows) if book == "m4_perps" else fn.held_hl(book, rows)
        r = next(x for x in rows if x["date"] == run)
        c = fn.m4_list(E, booster(book), d, set(r["dropped_unlisted"].split()), cfg, "coin" if book == "m4_perps" else "perp")
        before, after = held[run]
        tgt = fn.signs(m4.buffer_target(c, {s: x * 0.5 / cfg["k"] for s, x in before.items()}, cfg=cfg))
        out[book] = {"order": c["perp"].to_list(), "target": dict(sorted(tgt.items())), "tied_scores": ties(c),
                     "not_as_stored": fn.moved(tgt, after)}
    c = m4.candidates(E, booster("m4_ls"), d, live)
    out["m4_ls"] = {"order": c["perp"].to_list(), "target": dict(sorted(fn.signs(m4.new_tranche(c)).items())),
                    "tied_scores": ties(c)}
    st = json.loads((ROOT / "paper" / "funding_carry" / "state.json").read_text())
    r = next(x for x in fn.journal("funding_carry") if x["date"] == run)
    c = carry.candidates(E, d, live, st["kraken_listing"]["symbols"])
    tgt = fn.signs(carry.new_tranche(c))
    stored = {s: 1 for s in r["longs"].split()} | {s: -1 for s in r["shorts"].split()}
    out["funding_carry"] = {"order": c["perp"].to_list(), "target": dict(sorted(tgt.items())), "tied_scores": ties(c),
                            "tied_at_cut": fn.cut_tie(c, carry.K), "not_as_stored": fn.moved(tgt, stored)}
    return out


def diff(a: dict, b: dict) -> dict:
    """Book by book: the names whose side differs and the places of the list that do."""
    out = {"decision_day": [a["decision_day"], b["decision_day"]]}
    for k in ("m4_perps", "m4_hl_small", "m4_hl_5x5", "m4_ls", "funding_carry"):
        x, y = a[k], b[k]
        out[k] = {"target_differs": {s: [x["target"].get(s, 0), y["target"].get(s, 0)]
                                     for s in fn.moved(x["target"], y["target"])},
                  "places_differ": sum(p != q for p, q in zip(x["order"], y["order"])),
                  "listed": [len(x["order"]), len(y["order"])], "tied_scores": [x["tied_scores"], y["tied_scores"]]}
    return out


def same(a: pl.DataFrame, b: pl.DataFrame) -> dict:
    """Cells that differ, by column (none: {}), null against null and NaN against NaN being equal."""
    if a.columns != b.columns or a.height != b.height:
        return {"shape": [list(a.shape), list(b.shape)]}
    return {c: n for c in a.columns if (n := int(a[c].ne_missing(b[c]).sum()))}


def fits(E: pl.DataFrame) -> tuple[dict[str, str], dict[str, list]]:
    """reg7n and rank3 fitted on every labelled row as m4_ls.model_for does (in memory): the trees' text and the top
    and bottom 10 of the 100 most liquid perps on the last LAST days with perps."""
    days = E["day"].to_numpy()
    X = E.select(xs.FEATURES).to_numpy().astype(np.float32)
    y = np.asarray(E["y7n"].to_numpy(), dtype=float)
    tr = np.isfinite(y)
    reg = lgb.LGBMRegressor(**xs.REG_PARAMS).fit(X[tr], y[tr]).booster_
    y = np.asarray(E["q3"].to_numpy(), dtype=float)
    tr = np.isfinite(y) & np.isfinite(np.asarray(E["fwd3"].to_numpy(), dtype=float))
    o = np.argsort(days[tr], kind="stable")
    _, group = np.unique(days[tr][o], return_counts=True)
    rank = lgb.LGBMRanker(**xs.RANK_PARAMS).fit(X[tr][o], y[tr][o].astype(np.int32), group=group).booster_
    tail, top = E.select("day", "symbol", "perp", "perp_adv28", "fund7_raw", *xs.FEATURES), {}
    ok = tail.filter(pl.col("perp").is_not_null()).group_by("day").len().filter(pl.col("len") >= 20)["day"].sort().to_list()
    tail = tail.filter(pl.col("day").is_in(ok[-LAST:]))
    for n, bst in (("reg7n", reg), ("rank3", rank)):
        top[n] = []
        for d in ok[-LAST:]:
            c = m4.candidates(tail, bst, d, set(tail["perp"].drop_nulls().to_list()))
            top[n].append([c["perp"].to_list()[:10], c["perp"].to_list()[-10:]])
    return {"reg7n": reg.model_to_string(), "rank3": rank.model_to_string()}, top


def text_diff(a: str, b: str) -> dict:
    """The fields of two model texts that differ, with the number of lines (none: {}). leaf_value and tree_sizes alone
    mean the same splits with a last digit from LightGBM's threads, which two fits on one frame show as well."""
    x, y = a.splitlines(), b.splitlines()
    if len(x) != len(y):
        return {"lines": [len(x), len(y)]}
    out: dict[str, int] = {}
    for p, q in zip(x, y):
        if p != q:
            out[p.split("=")[0]] = out.get(p.split("=")[0], 0) + 1
    return out


def builds(out: Path) -> dict:
    built = []
    for n in ("a", "b"):
        xs.CACHE = out / n
        xs.CACHE.mkdir(parents=True, exist_ok=True)
        xs.build_panel(refresh=True)
        built.append(xs.CACHE / "xs_daily_panel.parquet")
    a, b = (pl.read_parquet(p) for p in built)
    res = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": a.height, "columns": a.width,
           "cells_differ": same(a, b), "fund_decimals": getattr(xs, "FUND_DECIMALS", None)}
    old = pl.read_parquet(stored_panel())
    if old.columns == a.columns:
        j = same(old.sort("day", "symbol"), a.sort("day", "symbol"))
        res["stored_against_a"] = j
    del a, b, old
    yesterday = (int(datetime.now(timezone.utc).timestamp()) // 86_400 - 1) * DAY
    got = []
    for p in (built[0], *built):                             # the first build twice: what the fit alone changes
        E = fn.live_ranked(pl.read_parquet(p).filter(pl.col("day") <= yesterday), yesterday)
        got.append(fits(E))
        del E
    for k, (p, q) in {"one_build_fitted_twice": got[:2], "two_builds": got[1:]}.items():
        res[k] = {n: {"model_text_differs": text_diff(p[0][n], q[0][n]), "days": len(p[1][n]),
                      "days_differ": sum(x != y for x, y in zip(p[1][n], q[1][n]))} for n in ("reg7n", "rank3")}
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("picks")
    p.add_argument("--panel", default="stored")
    p.add_argument("--run", required=True, help="the run's date, YYYY-MM-DD")
    p.add_argument("--models", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("builds")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("diff")
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "diff":
        print(json.dumps(diff(*(json.loads(f.read_text(encoding="utf-8")) for f in (a.a, a.b))), indent=1))
        return 0
    if a.cmd == "picks":
        res, f = picks(stored_panel() if a.panel == "stored" else Path(a.panel), a.run, a.models), a.out
    else:
        res, f = builds(a.out), a.out / "builds.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items()} if a.cmd == "builds" else
                     {k: {x: y for x, y in v.items() if x != "order"} if isinstance(v, dict) else v for k, v in res.items()},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
