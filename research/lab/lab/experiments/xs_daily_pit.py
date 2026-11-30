"""xs_daily's features and universe rebuilt per cut instead of read from the cache (results/xs_daily_pit_prereg.md).

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<a copy of lab-cache's m4h/> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<the run's copy> flock <heavy lock> python -m lab.experiments.xs_daily_pit [--no-register]
    ... python -m lab.experiments.xs_daily_pit --report      results/xs_daily_pit.md again from the report

Per cut (the first day of each month 2024-01 to 2026-06) the panel is built again by xs_daily's own code from the raw
rows known by the end of the cut day (spot hourly bars closed by then, perp daily bars, funding settled by 00:00 of the
next day, metrics stamped before it): picks' breaks look back only, so the segments of those rows are the full ones cut
there, each run through xs_daily._segment_frame and build_panel's panel step (the coins' last WINDOW_D days, enough for
its 56-day terms), perp_daily(cut). The cut day decides as m4_ls.live_panel does (eligible without the entry price,
disp1 over that set). Its rows are compared cell by cell with the same day of the cached panel and of M4L's frozen one.
Then the point in time panel (the frozen one with every cause found applied to each day, checked equal to the rebuild
at every cut) and m4_perps' and funding_carry's holdouts on it against the frozen panel. Reads only <data>; writes
results/xs_daily_pit.md below the marker and <reports>/xs_daily_pit/latest.*; 4 trials into the registry it is given.
Nothing a live bot, a wallet or the engine reads changes.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..data import ROOT
from ..leak.checks import patched
from . import director_common as dc
from . import xs_daily as xs

NAME = "xs_daily_pit"
PREREG = "results/xs_daily_pit_prereg.md"
DAY_US = xs.DAY_US
CUTS = tuple(f"{y}-{m:02d}-01" for y in (2024, 2025, 2026) for m in range(1, 13) if f"{y}-{m:02d}" <= "2026-06")
WINDOW_D = 70                       # days kept before a cut: beta56 and its kin roll over 56 rows of the coin
RTOL = 1e-9                         # "same": lab.leak's relative tolerance
ATOL = 1e-15                        # a differing cell within this is rounding (sums in another order near 0), shown apart
CHECKED = xs.FEATURES + ["perp", "perp_adv28"]
TOP = 100                           # the books' liquidity cut
SHARE_MAX, SHARPE_MAX = 0.01, 0.2   # the reading rule


# ---------------------------------------------------------------- the rebuild at a cut

def spot_frames(sym: str, cuts: list[int], ends: dict[int, int]) -> tuple[dict[int, list[pl.DataFrame]], list[tuple]]:
    """xs_daily._symbol_frames of `sym` on the bars closed by the end of each cut (its last WINDOW_D days), and the
    first day of each of its segments (ticker, day)."""
    segs = xs.hourly_segments(sym)
    out: dict[int, list[pl.DataFrame]] = {}
    for c in cuts:
        cut = [s for s in (g.filter(pl.col("open_time_us") < c + DAY_US) for g in segs) if s.height]
        fr = []
        for j, seg in enumerate(cut):
            f = xs._segment_frame(seg, sym if j == len(cut) - 1 else f"{sym}~{j}", ends[c], j == len(cut) - 1)
            if f is not None:
                fr.append(f.filter(pl.col("day") >= c - WINDOW_D * DAY_US))
        out[c] = fr
    return out, [(sym, int(g["open_time_us"][0]) // DAY_US * DAY_US) for g in segs]


def panel_at(frames: dict[str, list[pl.DataFrame]], pf: pl.DataFrame, data_end: int) -> pl.DataFrame:
    """build_panel's panel step, unchanged, on the frames and perp days of one cut."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            xs, _symbol_frames=lambda s, _end: frames.get(s, []), perp_daily=lambda: pf, CACHE=Path(tmp),
            hourly_segments=lambda _s: [pl.DataFrame({"open_time_us": [data_end]})]):
        return xs.build_panel(refresh=True)


def decision_rows(P: pl.DataFrame, day: int) -> pl.DataFrame:
    """The rows of `day` as m4_ls.live_panel decides on them: eligible by the rule without the entry price, the
    dispersion over that set."""
    base = ((pl.col("age") >= xs.MIN_HISTORY_D) & (pl.col("adv28") >= np.log(xs.MIN_ADV_USD + 1))
            & pl.col("r112").is_not_null()).fill_null(False)
    d = P.filter(pl.col("day") == day).with_columns(eligible=base)
    return d.with_columns(disp1=pl.lit(d.filter("eligible")["r1"].std(), pl.Float64))


def _top(d: pl.DataFrame) -> set[str]:
    e = d.filter(pl.col("eligible") & pl.col("perp").is_not_null() & pl.col("perp_adv28").is_not_null())
    return set(e.sort("perp_adv28", descending=True)["perp"].head(TOP).to_list())


def compare(a: pl.DataFrame, b: pl.DataFrame) -> dict:
    """One decision day, a (the rebuild) against b: a universe cell per coin eligible in either, CHECKED's cells on
    the coins eligible in both; same = both null (or NaN), equal text, or within RTOL relative. A coin is its ticker:
    an old segment is X~0 in a build that saw X listed again later and X in one that did not (at most one segment
    of a ticker is eligible on a day), counted apart under "renamed"."""
    a, b = (d.filter("eligible").with_columns(coin=pl.col("symbol").str.split("~").list.first()) for d in (a, b))
    ea, eb = set(a["coin"].to_list()), set(b["coin"].to_list())
    both = sorted(ea & eb)
    x = a.filter(pl.col("coin").is_in(both)).sort("coin")
    y = b.filter(pl.col("coin").is_in(both)).sort("coin")
    renamed = sorted(f"{p} / {q}" for p, q in zip(x["symbol"].to_list(), y["symbol"].to_list()) if p != q)
    by, rel, rnd = {}, {}, 0
    for c in CHECKED:
        if x[c].dtype == pl.String or y[c].dtype == pl.String:
            u, v = x[c].to_list(), y[c].to_list()
            d = np.array([p != q for p, q in zip(u, v)], dtype=bool)
        else:
            u = x[c].cast(pl.Float64).fill_null(np.nan).to_numpy()
            v = y[c].cast(pl.Float64).fill_null(np.nan).to_numpy()
            with np.errstate(invalid="ignore"):
                same = (u == v) | (np.isnan(u) & np.isnan(v)) | (np.abs(u - v) <= RTOL * np.maximum(np.abs(u), np.abs(v)))
            d = ~same
            fin = d & np.isfinite(u) & np.isfinite(v)
            rnd += int((fin & (np.abs(u - v) <= ATOL)).sum())
            if fin.any():
                rel[c] = float(np.max(np.abs(u - v)[fin] / np.maximum(np.maximum(np.abs(u), np.abs(v))[fin], 1e-300)))
        if d.any():
            by[c] = int(d.sum())
    cells = len(ea | eb) + len(both) * len(CHECKED)
    differ = len(ea ^ eb) + sum(by.values())
    ta, tb = _top(a), _top(b)
    return {"cells": cells, "differ": differ, "share": differ / cells if cells else 0.0, "coins": len(ea | eb),
            "only_rebuild": sorted(ea - eb), "only_other": sorted(eb - ea), "features": by, "max_rel": rel,
            "top_differ": len(ta - tb), "renamed": renamed, "rounding": rnd}


def raw_ends(cuts: list[int]) -> dict[int, int]:
    """Each cut's data end as build_panel takes it: BTCUSDT's last hourly bar closed by the end of the cut day."""
    t = xs.hourly_segments("BTCUSDT")[-1]["open_time_us"].to_numpy()
    return {c: int(t[t < c + DAY_US].max()) for c in cuts}


def rebuild(cuts: list[int], log=print) -> tuple[dict[int, pl.DataFrame], list[tuple]]:
    """{cut: its decision rows rebuilt from the rows known by its end}, and every segment's first day."""
    syms = json.loads((ROOT / "hist" / "universe.json").read_text())
    ends = raw_ends(cuts)
    frames: dict[int, dict[str, list[pl.DataFrame]]] = {c: {} for c in cuts}
    seen: list[tuple] = []
    with ThreadPoolExecutor(6) as ex:
        for i, (s, (fr, sn)) in enumerate(zip(syms, ex.map(lambda s: spot_frames(s, cuts, ends), syms))):
            for c in cuts:
                if fr[c]:
                    frames[c][s] = fr[c]
            seen += sn
            if i % 100 == 0:
                log(f"{i}/{len(syms)} symbols")
    out = {}
    for c in cuts:
        pf = xs.perp_daily(c)
        pf = pf.filter(pl.col("day") >= c - WINDOW_D * DAY_US)
        out[c] = decision_rows(panel_at(frames.pop(c), pf, ends[c]), c)
        log(f"cut {dc.day_str(c)}: {out[c]['eligible'].sum()} eligible")
    return out, seen


def cut_days(path: Path, cuts: list[int]) -> dict[int, pl.DataFrame]:
    """A stored panel's rows of the cut days, decided as on the day (decision_rows)."""
    P = pl.scan_parquet(path).filter(pl.col("day").is_in(cuts)).collect()
    return {c: decision_rows(P, c) for c in cuts}


# ---------------------------------------------------------------- the point in time panel

def segment_starts(seen: list[tuple]) -> pl.DataFrame:
    """(ticker, first, next): each segment's first day and the next segment's of the same ticker (null for the last)."""
    return (pl.DataFrame(seen, orient="row", schema={"ticker": pl.String, "first": pl.Int64}).unique()
            .sort("ticker", "first").with_columns(next=pl.col("first").shift(-1).over("ticker")))


PERP_COLS = ("perp", "perp_qv", "fund1", "fund7", "fund_hold", "perp_adv28", "oi_chg1", "oi_chg7", "ls_top", "basis",
             "perp_share")


def pit_panel(P: pl.DataFrame, starts: pl.DataFrame, pf: pl.DataFrame) -> pl.DataFrame:
    """The panel with each row as a rebuild at its own day has it. The one cause found at the cuts: a segment that a
    later listing of its ticker turned into X~j joins no perp (build_panel takes the base from the name, "X~0"
    keeps no USDT to strip), while on every day before that listing it was X with its perp. Those rows get
    perp_daily's (pf) columns again by build_panel's own join; eligibility does not read them, the rest is as is."""
    seg = (P.group_by("symbol").agg(first=pl.col("day").min())
           .with_columns(ticker=pl.col("symbol").str.split("~").list.first())
           .join(starts, on=["ticker", "first"], how="left").select("symbol", "ticker", "next"))
    P = P.join(seg, on="symbol", how="left")
    old = pl.col("symbol").str.contains("~", literal=True) & (pl.col("day") < pl.col("next")).fill_null(False)
    A, B = P.filter(~old), P.filter(old)
    # build_panel's perp join, on the ticker's base
    B = (B.drop(*PERP_COLS).with_columns(base=pl.col("ticker").str.strip_suffix("USDT"))
         .join(pf, on=["day", "base"], how="left")
         .with_columns(mult=(pl.col("perp_close") / pl.col("close")).log10().round(0))
         .with_columns(basis=(pl.col("perp_close") / (pl.col("close") * 10 ** pl.col("mult"))).log(),
                       perp_share=((pl.col("perp_qv") + 1) / (pl.col("qv") + 1)).log())
         .drop("perp_close", "mult"))
    return pl.concat([A, B.select(A.columns)], how="vertical_relaxed").drop("ticker", "next").sort(["day", "symbol"])


def restored(P: pl.DataFrame, Q: pl.DataFrame) -> list[dict]:
    """Per old segment: its eligible days that gain a perp in Q, all and in the holdout (from R6's validation)."""
    a = P.filter(pl.col("eligible") & pl.col("perp").is_null()).select("day", "symbol")
    q = Q.filter(pl.col("eligible") & pl.col("perp").is_not_null()).select("day", "symbol", "perp")
    j = a.join(q, on=["day", "symbol"], how="inner")
    g = (j.group_by("symbol").agg(days=pl.len(), holdout=(pl.col("day") >= xs.HOLDOUT).sum(), perp=pl.col("perp").last(),
                                  first=pl.col("day").min(), last=pl.col("day").max()).sort("days", descending=True))
    return [{**r, "first": dc.day_str(r["first"]), "last": dc.day_str(r["last"])} for r in g.to_dicts()]


# ---------------------------------------------------------------- the books on both panels

CASES = ("late", "era")


def trial(id_: str, sharpe: float) -> dict:
    return {"id": f"hand:{NAME}:{id_}", "family": "hand", "n": 1, "sharpe": float(sharpe), "source": PREREG}


def m4_perps_runs(P: pl.DataFrame, tag: str, log=print):
    """m4_step2's m4_perps on a panel: reg7n refit walk-forward (m4h.build, its scores cached under tag), Kraken
    Futures' listing, the era's costs (Kraken's taker plus T4's 1k depth, the band's proxy without a file). Returns
    ({case: in-sample Sharpe}, a function giving {case: holdout daily returns}, the holdout's decision days)."""
    from . import daytrade_dt1 as dt, m4h, m4_step2 as s2, two_leads_t6b as t6b
    X = m4h.build(log, P, tag)
    days = X["days"]
    i0, i1 = m4h.window_rows(days, s2.IS_FROM, s2.IS_TO)
    o0, o1 = m4h.window_rows(days, s2.OOS_FROM, s2.OOS_TO)
    listed = m4h.listed_matrix(days, X["perp"], {s: (f, None) for s, f in dt.kf_listings().items()})
    Dx, _ = t6b.depth_matrix(days, [t6b.coin_key(s) for s in X["syms"]], t6b.fill_hours(s2.CUT), s2.DEPTH_USD)
    S = s2.era_cost(s2.venue_fee(days, "kraken_futures"), Dx, X["slip"])
    ins = {c: m4h.ann_sharpe(s2.m4_run(X, i0, i1, "m4_perps", S, None, c == "late")["ret"]) for c in CASES}
    return ins, lambda: {c: s2.m4_run(X, o0, o1, "m4_perps", S, listed, c == "late")["ret"] for c in CASES}, \
        days[o0:o1 + 1]


def carry_runs(P: pl.DataFrame):
    """funding_carry's pick as it runs (F7, 10/10, three 3-day tranches, the 100 most liquid perps, funding both ways,
    10 bps) through its own load on a panel: (the selection window's Sharpe, a function giving the holdout's daily
    returns and days, to the end of the panel's funding)."""
    from . import funding_carry as fcy, perps_common as pc
    with patched(xs, build_panel=lambda refresh=False: P):
        M, fund_end = fcy.load()
    days = M["days"]
    hold_end = min(int(fund_end), int(days[np.isfinite(M["R"]).any(1)][-1]))
    sel = (days >= dc.us(fcy.SEL_FROM)) & (days < xs.HOLDOUT)
    hold = (days >= xs.HOLDOUT) & (days <= hold_end)
    n = fcy.net(fcy.run_book(M, M["s_F7"], 10, 3), pc.JUDGED)
    return dc.sharpe(n[sel]), lambda: (n[hold], days[hold])


def book_stats(x: np.ndarray, sharpe) -> dict:
    x = np.asarray(x, dtype=float)
    eq = np.cumprod(1 + x)
    return {"sharpe": float(sharpe(x)), "cagr": float(eq[-1] ** (365 / len(x)) - 1),
            "max_dd": float(np.max(1 - eq / np.maximum.accumulate(eq))), "days": int(len(x))}


def books(Pf: pl.DataFrame, st: dict, Q: pl.DataFrame, register: bool, log=print) -> dict:
    """Both books on the frozen panel and on the point in time one; m4_perps' frozen run must give M4S2's numbers."""
    from . import m4h
    out: dict = {"m4_perps": {}, "funding_carry": {}}
    stored = json.loads((dc.RESULTS / "m4_step2.json").read_text(encoding="utf-8"))["books"]["m4_perps"]
    ins_f, oos_f, od = m4_perps_runs(Pf, "_" + st["sha256"][:12], log)
    rf = oos_f()
    m = out["m4_perps"]
    m["frozen"] = {c: book_stats(rf[c], m4h.ann_sharpe) for c in CASES}
    m["first"], m["last"] = dc.day_str(int(od[0])), dc.day_str(int(od[-1]))
    m["check"] = {c: {"stored": stored[c]["sharpe"], "rerun": m["frozen"][c]["sharpe"]} for c in CASES}
    if any(abs(v["stored"] - v["rerun"]) > 0.005 for v in m["check"].values()):
        out["stopped"] = "m4_perps on the frozen panel does not give results/m4_step2.json's Sharpes"
        return out
    del rf
    ins_q, oos_q, _ = m4_perps_runs(Q, "_pit_" + m4h.panel_hash(Q)[:12], log)
    T = [trial(f"m4_perps:{c}", ins_q[c]) for c in CASES]
    if register:
        metrics.register(T)                                 # before the holdout's numbers
    rq = oos_q()
    m["pit"] = {c: book_stats(rq[c], m4h.ann_sharpe) for c in CASES}
    m["in_sample"] = {"frozen": ins_f, "pit": ins_q}
    log("m4_perps: " + ", ".join(f"{c} {m['frozen'][c]['sharpe']:.2f} -> {m['pit'][c]['sharpe']:.2f}" for c in CASES))
    c = out["funding_carry"]
    for k, P in (("frozen", Pf), ("pit", Q)):
        s, hold = carry_runs(P)
        t = trial(f"funding_carry:{k}", s)
        if register:
            metrics.register([t])
        T.append(t)
        x, d = hold()
        c[k] = book_stats(x, dc.sharpe)
        c.setdefault("in_sample", {})[k] = s
        c["first"], c["last"] = dc.day_str(int(d[0])), dc.day_str(int(d[-1]))
    log(f"funding_carry: {c['frozen']['sharpe']:.2f} -> {c['pit']['sharpe']:.2f}")
    out["trials"] = [t["id"] for t in T]
    out["pool"] = metrics.trial_pool(None)["n_trials"]
    return out


# ---------------------------------------------------------------- the run

def verdict(o: dict) -> dict:
    """The reading rule: leak when at any cut more than SHARE_MAX of the cells differ (A or B) or a book's holdout
    Sharpe moves by more than SHARPE_MAX; pass otherwise."""
    share = max((r[k]["share"] for r in o["cuts"] for k in ("cache", "frozen")), default=0.0)
    moves = {}
    for b, cs in (("m4_perps", CASES), ("funding_carry", (None,))):
        r = o.get("books", {}).get(b, {})
        for c in cs:
            f, q = (r.get("frozen"), r.get("pit")) if c is None else ((r.get("frozen") or {}).get(c), (r.get("pit") or {}).get(c))
            if f and q:
                moves[b if c is None else f"{b} {c}"] = q["sharpe"] - f["sharpe"]
    leak = share > SHARE_MAX or any(abs(v) > SHARPE_MAX for v in moves.values())
    return {"max_share": share, "moves": moves, "leak": leak, "result": "leak" if leak else "pass"}


def run(register: bool = True, log=print) -> dict:
    from . import m4h
    cuts = [dc.us(c) for c in CUTS]
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG}
    R, seen = rebuild(cuts, log)
    cache = xs.CACHE / "xs_daily_panel.parquet"
    A = cut_days(cache, cuts)
    o["cache"] = {"file": cache.name, "built": datetime.fromtimestamp(cache.stat().st_mtime, timezone.utc)
                  .strftime("%Y-%m-%d")}
    Pf, st = m4h.frozen_panel(log=log)
    o["frozen"] = {k: st.get(k) for k in ("built", "cut", "rows", "sha256")}
    o["cuts"] = [{"cut": dc.day_str(c), "cache": compare(R[c], A[c]), "frozen": compare(R[c], decision_rows(Pf, c))}
                 for c in cuts]
    del A
    for r in o["cuts"]:
        log(f"{r['cut']}: cache {r['cache']['differ']}/{r['cache']['cells']}, frozen {r['frozen']['differ']}/"
            f"{r['frozen']['cells']}")
    Q = pit_panel(Pf, segment_starts(seen), xs.perp_daily())
    o["pit_check"] = [{"cut": dc.day_str(c), **{k: v for k, v in compare(R[c], decision_rows(Q, c)).items()
                                                if k in ("cells", "differ", "rounding", "features", "only_rebuild",
                                                         "only_other")}} for c in cuts]
    o["restored"] = restored(Pf, Q)
    if any(r["differ"] > r["rounding"] for r in o["pit_check"]):
        o["stopped"] = "the point in time panel differs from the rebuild at a cut: no book run"
    else:
        o["books"] = books(Pf, st, Q, register, log)
        o["stopped"] = o["books"].get("stopped")
    o["verdict"] = verdict(o)
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# xs_daily's features rebuilt per cut instead of read from the cache

Pre-registered in `results/xs_daily_pit_prereg.md` (committed first). Code: `lab.experiments.xs_daily_pit`, the leak
harness's `xs_daily.build_panel` check in `lab.leak.checks`, tests `tests/test_xs_daily_pit.py` and
`tests/test_leak.py`. The tables below the marker are generated.
"""


def _s(v) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v:+.2f}"


def markdown(o: dict) -> str:
    v = o["verdict"]
    md = [f"Generated {o['generated']}. Cached panel `{o['cache']['file']}` built {o['cache']['built']}; M4L's frozen "
          f"panel built {o['frozen']['built']} (cut {o['frozen']['cut']}, {o['frozen']['rows']:,} rows, "
          f"{o['frozen']['sha256'][:12]}). **{v['result']}**: largest share of differing cells "
          f"{v['max_share'] * 100:.3f} % (bar {SHARE_MAX * 100:.0f} %), Sharpe moves "
          + (", ".join(f"{k} {_s(x)}" for k, x in v["moves"].items()) or "none") + f" (bar {SHARPE_MAX}).\n"]
    md.append("## Cells per cut\n")
    rows = []
    for r in o["cuts"]:
        a, b = r["cache"], r["frozen"]
        rows.append({"cut": r["cut"], "coins": a["coins"], "cells": f"{a['cells']:,}",
                     "cache differ": f"{a['differ']} ({a['share'] * 100:.3f} %)", "rounding": f"{a['rounding']} / "
                     f"{b['rounding']}", "frozen differ": f"{b['differ']} ({b['share'] * 100:.3f} %)",
                     "features (cache)": ", ".join(f"{k} {n}" for k, n in a["features"].items()) or "none",
                     "universe (cache)": ", ".join([f"+{s}" for s in a["only_rebuild"]] + [f"-{s}" for s in a["only_other"]])
                     or "same", "top 100": f"{a['top_differ']} / {b['top_differ']}",
                     "renamed": ", ".join(a["renamed"]) or "none"})
    md.append(dc.table(rows, ["cut", "coins", "cells", "cache differ", "frozen differ", "rounding", "features (cache)",
                              "universe (cache)", "top 100", "renamed"]))
    md.append("\nCells: a universe cell per coin eligible in either panel on the cut day, 53 feature cells (51 features, "
              "perp, perp_adv28) per coin eligible in both. Rounding: of the differing cells, those within "
              f"{ATOL:g} absolute (cache / frozen). Universe: + only in the rebuild, - only in the panel. Top "
              "100: members of the 100 most liquid eligible perps that differ (cache / frozen). Renamed: rebuild / "
              "cache, a coin under another segment name (not a cell).\n")
    big = {}
    for r in o["cuts"]:
        for k in ("cache", "frozen"):
            for f, x in r[k]["max_rel"].items():
                big[(k, f)] = max(big.get((k, f), 0.0), x)
    if big:
        md.append("Largest relative difference per feature: " + ", ".join(f"{f} {x:.2g} ({k})" for (k, f), x in
                                                                         sorted(big.items())) + ".\n")
    md.append("## The point in time panel\n")
    bad = [r for r in o["pit_check"] if r["differ"] > r.get("rounding", 0)]
    rnd = sum(r.get("rounding", 0) for r in o["pit_check"])
    md.append(f"Checked against the rebuild at all {len(o['pit_check'])} cuts: "
              + (f"0 differing cells beyond rounding ({rnd} within {ATOL:g}).\n" if not bad else
                 "differs at " + ", ".join(f"{r['cut']} ({r['differ'] - r.get('rounding', 0)})" for r in bad) + ".\n"))
    if o["restored"]:
        md.append(dc.table(o["restored"],
                           ["symbol", "perp", "days", "holdout", "first", "last"], fmt=".0f"))
        md.append("\nEligible days of each old segment that get their perp back (holdout: from 2024-01-01).\n")
    if o.get("stopped"):
        md.append(f"**Stopped:** {o['stopped']}.\n")
    bk = o.get("books") or {}
    if bk.get("m4_perps", {}).get("pit") or bk.get("funding_carry", {}).get("pit"):
        md.append("## The books' holdouts\n")
        rows = []
        m = bk["m4_perps"]
        for c in CASES:
            f, q = m["frozen"][c], m["pit"][c]
            rows.append({"book": f"m4_perps, {'one close late' if c == 'late' else 'on time'}, era costs",
                         "days": f"{m['first']} to {m['last']}", "frozen": f"{f['sharpe']:.2f}", "pit": f"{q['sharpe']:.2f}",
                         "change": _s(q["sharpe"] - f["sharpe"]),
                         "cagr": f"{f['cagr'] * 100:.1f} % / {q['cagr'] * 100:.1f} %",
                         "max dd": f"{f['max_dd'] * 100:.1f} % / {q['max_dd'] * 100:.1f} %",
                         "in sample": f"{m['in_sample']['frozen'][c]:.2f} / {m['in_sample']['pit'][c]:.2f}"})
        c = bk["funding_carry"]
        f, q = c["frozen"], c["pit"]
        rows.append({"book": "funding_carry, F7 10/10 3-day, 10 bps", "days": f"{c['first']} to {c['last']}",
                     "frozen": f"{f['sharpe']:.2f}", "pit": f"{q['sharpe']:.2f}", "change": _s(q["sharpe"] - f["sharpe"]),
                     "cagr": f"{f['cagr'] * 100:.1f} % / {q['cagr'] * 100:.1f} %",
                     "max dd": f"{f['max_dd'] * 100:.1f} % / {q['max_dd'] * 100:.1f} %",
                     "in sample": f"{c['in_sample']['frozen']:.2f} / {c['in_sample']['pit']:.2f}"})
        md.append(dc.table(rows, ["book", "days", "frozen", "pit", "change", "cagr", "max dd", "in sample"]))
        md.append(f"\nm4_perps on the frozen panel against `results/m4_step2.json`: "
                  + ", ".join(f"{k} {x['rerun']:.4f} (stored {x['stored']:.4f})" for k, x in m["check"].items())
                  + f". In sample: m4_perps 2022-2023 (the Binance universe), funding_carry its selection window from "
                    f"2020-08-01. Trials: {', '.join(bk['trials'])}; pool {bk['pool']:,}.\n")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads((rep / "latest.json").read_text(encoding="utf-8"))), HEAD)
        return 0
    t_0 = time.time()
    o = run("--no-register" not in argv, lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True))
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
