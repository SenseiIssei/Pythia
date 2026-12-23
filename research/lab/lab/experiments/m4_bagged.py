"""M4B: is reg7n as the mean of ten refits stable where one fit is not?

Pre-registered in results/m4_bagged_prereg.md (a first attempt at the same task failed and was discarded; a pass here
would settle nothing); results in results/m4_bagged.md and .json.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<scratch with m4h/hl_meta.json> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<a copy of the registry> OMP_WAIT_POLICY=PASSIVE flock <heavy lock> \
        python -m lab.experiments.m4_bagged --stage repro|plan|fit|judge [--panel 0..3]
    ... python -m lab.experiments.m4_bagged --report      results/m4_bagged.md and .json again from the report

The stages in this order, each under its own lock so other jobs get a turn between them, every fit kept in
<reports>/m4_bagged/ (a stopped run goes on where it was):
  repro   reg7n refit on M4L's frozen panel must give M4L's stored band series and M4S2's stored late series
  plan    the clean panel (xs_daily_leak_fix.clean_panel), one fit timed, ten or five fits a bag written down
  fit     one panel's single fit and its bag; panels 1 to 3 miss 0.1 % of the training rows
  judge   M4S2's two books on every score, one close late: name overlap between the panels, the late Sharpe's range,
          turnover, the era's costs, 10 and 20 bps, DSR and PBO as the ladder reads them, the rule
Nothing from 2026-07-01 is read; no running book, stored model or band changes.
"""

from __future__ import annotations

import itertools
import json
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import metrics
from . import director_common as dc
from . import m4_step2 as s2
from . import m4h

NAME = "m4_bagged"
PREREG = "results/m4_bagged_prereg.md"
OLD = "xs_daily_leak_fix_old.json"            # M4S2's series on the frozen panel, before the restatement
SEED = 20261223
FITS, FITS_SHORT, MAX_HOURS = 10, 5, 2.5
DAY_SHARE, DROP_SHARE = 0.8, 0.001
PANELS = 4                                    # 0 the clean one, 1 to 3 with DROP_SHARE of the training rows missing
BOOKS = ("m4_perps", "m4_hl_small")
IDS = {"m4_perps": "hand:m4_bagged:m4_perps", "m4_hl_small": "small:m4_bagged:m4_hl_small"}
KINDS = ("single", "bag")
FLATS = (10, 20)                              # bps a side in place of the era's costs
NAMES, MIN_OVERLAP, RANGE_SHARE, MAX_LOSS = 20, 18, 0.5, 0.1
TOL = 1e-9                                    # step 1: largest daily difference allowed


# ---------------------------------------------------------------- the fits

def drop_rows(y: np.ndarray, p: int) -> np.ndarray:
    """(n,) bool: the training rows panel p misses, DROP_SHARE of the rows with a label; none on panel 0."""
    out = np.zeros(len(y), dtype=bool)
    if p:
        has = np.flatnonzero(np.isfinite(y))
        n = int(round(DROP_SHARE * len(has)))
        out[np.random.default_rng([SEED, 1000 + p]).choice(has, n, replace=False)] = True
    return out


def day_draw(days: np.ndarray, m: int, f: int) -> np.ndarray:
    """(n,) bool: the rows of fit m's random DAY_SHARE of the distinct days, for fold f."""
    u = np.unique(days)
    pick = np.random.default_rng([SEED, m, f]).choice(u, int(round(DAY_SHARE * len(u))), replace=False)
    return np.isin(days, pick)


def day_ranks(days: np.ndarray, s: np.ndarray) -> np.ndarray:
    """The score's rank in its day, 0 to 1, ties averaged; NaN where there is no score."""
    r = pl.DataFrame({"d": days, "s": s}).with_columns(pl.col("s").fill_nan(None)).select(
        (pl.col("s").rank().over("d") - 1) / (pl.col("s").count().over("d") - 1).clip(1))
    return r.to_series().fill_null(np.nan).to_numpy()


def bagged(days: np.ndarray, fits: list[np.ndarray]) -> np.ndarray:
    return np.mean([day_ranks(days, s) for s in fits], axis=0)


def inputs(P: pl.DataFrame) -> dict:
    """reg7n's rows, features and labels as two_leads_t6b.reg7n_scores takes them, and its folds."""
    from ..cv import walk_forward
    from . import xs_daily as xs
    P, _ = xs.add_net_labels(P)
    E = xs.ranked(P.with_columns(adv28_raw=pl.col("adv28"), r1_raw=pl.col("r1"), r28_raw=pl.col("r28"),
                                 fund7_raw=pl.col("fund7"), vol28_raw=pl.col("vol28")))
    days = E["day"].to_numpy()
    return {"key": E.select("day", "symbol"), "days": days, "X": E.select(xs.FEATURES).to_numpy().astype(np.float32),
            "y": np.asarray(E["y7n"].to_numpy(), dtype=float),
            "folds": walk_forward(days, xs.FIRST_TEST, embargo_h=8 * 24)}


def train_rows(D: dict, f: int, drop: np.ndarray, m: int | None) -> np.ndarray:
    """The training rows of fold f: labelled, not dropped, and for fit m of a bag on its drawn days (drawn from the
    fold's days before the drop, so a bag draws the same days on every panel)."""
    tr = D["folds"][f].train & np.isfinite(D["y"])
    if m is not None:
        rows = np.flatnonzero(tr)
        tr = np.zeros(len(tr), dtype=bool)
        tr[rows[day_draw(D["days"][rows], m, f)]] = True
    return tr & ~drop


def fit_scores(D: dict, drop: np.ndarray, m: int | None = None, model=None) -> np.ndarray:
    """reg7n's walk-forward scores: the single fit (m None) or fit m of a bag. model() makes one regressor."""
    if model is None:
        import lightgbm as lgb
        from . import xs_daily as xs
        model = lambda: lgb.LGBMRegressor(**xs.REG_PARAMS)       # noqa: E731
    s = np.full(len(D["y"]), np.nan)
    for f, fold in enumerate(D["folds"]):
        tr = train_rows(D, f, drop, m)
        s[fold.test] = model().fit(D["X"][tr], D["y"][tr]).predict(D["X"][fold.test])
    return s


def plan_of(seconds: float, rows_timed: int, rows: list[int]) -> dict:
    """The time rule: one timed fit scaled by the training rows of every fold to four panels with FITS a bag (a bag's
    fit has DAY_SHARE of the rows) and one single fit each; over MAX_HOURS it is FITS_SHORT."""
    one = seconds * sum(rows) / rows_timed

    def hours(k: int) -> float:
        return PANELS * one * (1 + k * DAY_SHARE) / 3600
    h = hours(FITS)
    return {"seconds_one_fit": seconds, "rows_timed": rows_timed, "hours": h,
            "fits": FITS if h <= MAX_HOURS else FITS_SHORT, "hours_chosen": h if h <= MAX_HOURS else hours(FITS_SHORT)}


# ---------------------------------------------------------------- the books

def score_matrix(X: dict, key: pl.DataFrame, s: np.ndarray) -> np.ndarray:
    """The scores of the rows `key` on the books' calendar and columns."""
    return m4h.panel_matrix(key.with_columns(s=pl.Series(s).fill_nan(None)), X["days"], X["syms"], "s")


def held_sides(X: dict, t0: int, t1: int, S: np.ndarray, listed: np.ndarray, hl_funding: bool) -> np.ndarray:
    """(days, coins) the side held after each day's orders by the rule's ideal account, one close late."""
    nan = np.full(X["R"].shape, np.nan)
    Xc = {**X, "slip": S, "F": X["F_hl"] if hl_funding else nan, "F2": nan, "score": s2.late_score(X["score"])}
    return np.sign(m4h.simulate(Xc, t0, t1, 10, 1, None, 0.0, "base", listed, keep_weights=True)["W"]).astype(np.int8)


def overlap(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(days,) the coins held on the same side in both."""
    return ((a == b) & (a != 0)).sum(1)


def pair_overlap(sides: list[np.ndarray]) -> dict:
    """The overlap over all days and all pairs of panels."""
    o = np.concatenate([overlap(a, b) for a, b in itertools.combinations(sides, 2)])
    return {"median": float(np.median(o)), "mean": float(o.mean()), "p10": float(np.percentile(o, 10)),
            "share_min": float((o >= MIN_OVERLAP).mean()), "held": float(np.median([(x != 0).sum(1) for x in sides]))}


def rule(single: dict, bag: dict) -> dict:
    """The four conditions of a book: {id: {"ok", "single", "bag"}}. Takes each kind's overlap, late Sharpes and
    yearly returns at 20 bps over the panels."""
    rs, rb = np.ptp(single["late"]), np.ptp(bag["late"])
    ms, mb = np.mean(single["late"]), np.mean(bag["late"])
    ov_s, ov_b = single["overlap"]["median"], bag["overlap"]["median"]
    lo_s, lo_b = min(single["cagr20"]), min(bag["cagr20"])
    out = {"overlap": (ov_b >= MIN_OVERLAP and ov_b > ov_s, ov_s, ov_b), "range": (rb <= RANGE_SHARE * rs, rs, rb),
           "mean": (mb >= ms - MAX_LOSS, ms, mb), "at20": (lo_b > 0, lo_s, lo_b)}
    return {k: {"ok": bool(o), "single": float(a), "bag": float(b)} for k, (o, a, b) in out.items()}


def verdict(rules: dict[str, dict]) -> str:
    """fail, or not settled: the discarded first attempt failed by the same rule, so a pass here is never a pass."""
    return "not settled" if all(c["ok"] for r in rules.values() for c in r.values()) else "fail"


# ---------------------------------------------------------------- the stages

def rep_dir():
    from .. import report
    d = report.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def dump(name: str, o: dict) -> None:
    (rep_dir() / f"{name}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")


def load(name: str) -> dict:
    return json.loads((rep_dir() / f"{name}.json").read_text(encoding="utf-8"))


def cached(name: str, make) -> np.ndarray:
    f = rep_dir() / f"{name}.npy"
    if not f.exists():
        x = make()
        tmp = f.with_name(f"{name}.tmp.npy")
        np.save(tmp, x)
        tmp.replace(f)
    return np.load(f)


def clean(log=print) -> tuple[pl.DataFrame, dict]:
    """The clean panel of the frozen cut, the perp history cut at the same day; built once, checked by its hash."""
    from . import xs_daily as xs
    from .xs_daily_leak_fix import clean_panel
    f = rep_dir() / "clean_panel.parquet"
    if f.exists():
        Q, st = pl.read_parquet(f), load("clean_panel")
        if m4h.panel_hash(Q) != st["sha256"]:
            raise ValueError(f"{f} does not match its stamp")
        return Q, st
    P, fst = m4h.frozen_panel(log=log)
    Q = clean_panel(P, xs.perp_daily(dc.us(m4h.CUT)))
    st = {"sha256": m4h.panel_hash(Q), "clean_of": fst["sha256"], "rows": Q.height,
          "last": dc.day_str(int(Q["day"].max()))}
    dump("clean_panel", st)
    Q.write_parquet(f)
    return Q, st


def share_single(D: dict, s: np.ndarray, tag: str) -> None:
    """A panel's single scores where m4h.build and m4_step2.family_matrices look for them."""
    m4h.CACHE.mkdir(parents=True, exist_ok=True)
    D["key"].with_columns(reg7n=pl.Series(s)).write_parquet(m4h.CACHE / f"reg7n_scores{tag}.parquet")


def costs(X: dict) -> dict[str, np.ndarray]:
    """M4S2's costs of the era a side, per venue."""
    from . import two_leads_t6b as t6b
    D, _ = t6b.depth_matrix(X["days"], [t6b.coin_key(s) for s in X["syms"]], t6b.fill_hours(m4h.CUT), s2.DEPTH_USD)
    return {v: s2.era_cost(s2.venue_fee(X["days"], v), D, X["slip"]) for v in ("kraken_futures", "hyperliquid")}


def book_run(X: dict, t0: int, t1: int, b: str, S: np.ndarray, listed, hl: bool = True) -> dict:
    """M4S2's run of a book, one close late (in sample: every coin, Binance's funding)."""
    return s2.m4_run(X, t0, t1, b, S, listed, True, hl_funding=hl and s2.BOOKS[b]["venue"] == "hyperliquid")


def repro(log=print) -> int:
    from .xs_daily_leak_fix import listed_of
    P, st = m4h.frozen_panel(log=log)
    tag = "_" + st["sha256"][:12]
    D = inputs(P)
    s = cached(f"frozen{tag}", lambda: fit_scores(D, np.zeros(len(D["y"]), dtype=bool)))
    share_single(D, s, tag)
    X = m4h.build(log, P, tag)
    L, S = listed_of(X), costs(X)
    o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    out = {"panel": st["sha256"], "band": s2.band_check(X, L), "late": {}}
    old = json.loads((dc.RESULTS / OLD).read_text(encoding="utf-8"))["m4_step2"]
    for b in BOOKS:
        x = book_run(X, o0, o1, b, S[s2.BOOKS[b]["venue"]], L[s2.BOOKS[b]["venue"]])["ret"]
        y = np.asarray(old["books"][b]["oos_returns"], dtype=float)
        d = float(np.max(np.abs(x - y))) if len(x) == len(y) else None
        out["late"][b] = {"days": len(x), "max_diff": d, "ok": d is not None and d <= TOL,
                          "sharpe": m4h.ann_sharpe(x)}
    out["ok"] = old["panel"] == st["sha256"] and all(v["ok"] for k in ("band", "late") for v in out[k].values())
    dump("repro", out)
    log(f"reproduced: {out['ok']} " + ", ".join(f"{k} {b} {v['max_diff']}" for k in ("band", "late")
                                                for b, v in out[k].items()))
    return 0 if out["ok"] else 1


def plan(log=print) -> int:
    if not load("repro")["ok"]:
        raise SystemExit("step 1 did not reproduce the stored series")
    import lightgbm as lgb
    from . import xs_daily as xs
    Q, st = clean(log)
    D = inputs(Q)
    none = np.zeros(len(D["y"]), dtype=bool)
    rows = [int(train_rows(D, f, none, None).sum()) for f in range(len(D["folds"]))]
    f = len(rows) - 1
    tr, te = train_rows(D, f, none, None), D["folds"][f].test
    t = time.time()
    lgb.LGBMRegressor(**xs.REG_PARAMS).fit(D["X"][tr], D["y"][tr]).predict(D["X"][te])
    p = {**plan_of(time.time() - t, rows[f], rows), "folds": len(rows), "panel": st["sha256"],
         "labelled": int(np.isfinite(D["y"]).sum()), "dropped": [int(drop_rows(D["y"], q).sum()) for q in range(PANELS)],
         "decided": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    dump("plan", p)
    log(f"clean panel {st['sha256'][:12]}; one fit {p['seconds_one_fit']:.1f} s, ten fits a bag {p['hours']:.2f} h: "
        f"{p['fits']} fits a bag")
    return 0


def fit(p: int, log=print) -> int:
    n = load("plan")["fits"]
    D = inputs(clean(log)[0])
    drop = drop_rows(D["y"], p)
    for m in (None, *range(n)):
        cached(f"p{p}_{'single' if m is None else m}", lambda m=m: fit_scores(D, drop, m))
        log(f"panel {p}: {'single' if m is None else f'fit {m}'}")
    return 0


def judge(log=print) -> int:
    from . import xs_daily as xs
    from .xs_daily_leak_fix import listed_of
    pn, rp = load("plan"), load("repro")
    Q, st = clean(log)
    tag = "_" + st["sha256"][:12]
    D = inputs(Q)
    raw = {(p, "single"): np.load(rep_dir() / f"p{p}_single.npy") for p in range(PANELS)}
    raw |= {(p, "bag"): bagged(D["days"], [np.load(rep_dir() / f"p{p}_{m}.npy") for m in range(pn["fits"])])
            for p in range(PANELS)}
    share_single(D, raw[(0, "single")], tag)
    X = m4h.build(log, Q, tag)
    L, S = listed_of(X), costs(X)
    score = {k: score_matrix(X, D["key"], s) for k, s in raw.items()}
    assert np.array_equal(score[(0, "single")], X["score"], equal_nan=True)
    assert all(np.array_equal(np.isfinite(v), np.isfinite(X["score"])) for v in score.values())
    i0, i1 = m4h.window_rows(X["days"], m4h.IS_FROM, m4h.IS_TO)
    o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    od = X["days"][o0:o1 + 1]
    venue = {b: s2.BOOKS[b]["venue"] for b in BOOKS}

    # In sample first, offered to the registry before any judged number (it holds both ids already).
    XB = {**X, "score": score[(0, "bag")]}
    ins = {b: m4h.ann_sharpe(book_run(XB, i0, i1, b, S[venue[b]], None, hl=False)["ret"]) for b in BOOKS}
    T = [{"id": IDS[b], "family": IDS[b].split(":")[0], "n": 1, "sharpe": ins[b], "source": PREREG} for b in BOOKS]
    new = metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f) for f in ("all", "hand", "small")}
    log(f"{len(new)} new rows in the registry copy; pool {pools['all']['n_trials']:,}")

    M = s2.family_matrices(Q, tag, log)
    fa = s2.fa_books(M)
    g, tu, fu, _ = xs.book_buffer(M, score_matrix(M, D["key"], raw[(0, "bag")]), 10, 0.5, 100)
    j0, j1 = m4h.window_rows(M["days"], m4h.IS_FROM, m4h.OOS_TO)
    fams = {"fa": s2.pbo_of({k: x[j0:j1 + 1] for k, x in {**fa, "bag": g + fu - s2.FA_COST * tu}.items()})}
    cells, nan = {}, np.full(X["R"].shape, np.nan)
    for name, Xs, k in [(f"k{k}", X, k) for k in m4h.KS] + [("bag", XB, 10)]:
        a, z = (m4h.simulate({**Xs, "F": F}, t0, t1, k, 1, m4h.ACCOUNTS["230usd"], m4h.FEE["taker"], "base", ls)["ret"]
                for F, t0, t1, ls in ((nan, i0, i1, None), (X["F_hl"], o0, o1, L["hyperliquid"])))
        cells[name] = np.r_[a, z]
    fams["m4h"] = s2.pbo_of(cells)

    now = json.loads((dc.RESULTS / "m4_step2.json").read_text(encoding="utf-8"))
    books = {}
    for b in BOOKS:
        v, ls = venue[b], L[venue[b]]
        row = {"stored_late": now["books"][b]["late"]["sharpe"], "in_sample": ins[b]}
        for kind in KINDS:
            r = {"late": [], "cagr": [], "turnover": [], **{f"cagr{c}": [] for c in FLATS},
                 **{f"sharpe{c}": [] for c in FLATS}}
            sides = []
            for p in range(PANELS):
                Xs = {**X, "score": score[(p, kind)]}
                e = book_run(Xs, o0, o1, b, S[v], ls)
                r["late"].append(m4h.ann_sharpe(e["ret"]))
                r["cagr"].append(m4h.cagr(e["ret"]))
                r["turnover"].append(float(e["tr"].sum(1).mean()))
                for c in FLATS:
                    x = book_run(Xs, o0, o1, b, np.full(S[v].shape, c / 1e4), ls)["ret"]
                    r[f"cagr{c}"].append(m4h.cagr(x))
                    r[f"sharpe{c}"].append(m4h.ann_sharpe(x))
                sides.append(held_sides(Xs, o0, o1, S[v], ls, v == "hyperliquid"))
                if p == 0:
                    r["clean"] = {**s2.stats(e["ret"], od), "dsr_all": metrics.dsr(e["ret"], pools["all"]),
                                  "dsr_family": metrics.dsr(e["ret"], pools[s2.BOOKS[b]["family"]]),
                                  "oos_returns": [round(float(q), 10) for q in e["ret"]]}
            r["overlap"] = pair_overlap(sides)
            row[kind] = r
        row["rule"] = rule(row["single"], row["bag"])
        row["pbo"] = s2.judged_pbo(b, fams)
        books[b] = row
        log(f"{b}: " + ", ".join(f"{k} {c['single']:.2f} / {c['bag']:.2f} {'ok' if c['ok'] else 'no'}"
                                 for k, c in row["rule"].items()))
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st,
           "repro": rp, "plan": pn, "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])), "days": len(od),
           "pool": {f: {"n_trials": q["n_trials"], "sr0_annual": q["sr0_annual"]} for f, q in pools.items()},
           "new_rows": len(new), "books": books, "verdict": verdict({b: r["rule"] for b, r in books.items()})}
    dump("latest", out)
    write(out)
    log(f"done: {out['verdict']}")
    return 0


# ---------------------------------------------------------------- the results file

HEAD = """# M4 as an average of ten refits (m4_bagged)

Pre-registered in `results/m4_bagged_prereg.md` (committed first). Code: `lab.experiments.m4_bagged`, tests
`tests/test_m4_bagged.py`. The tables below the marker are generated."""
RULES = {"overlap": ("median overlap of the 20 names, 18 or more and above the single fit", ".0f"),
         "range": ("range of the late Sharpe, at most half", ".2f"),
         "mean": ("mean late Sharpe, no more than 0.1 below", ".2f"),
         "at20": ("yearly return at 20 bps, worst panel, above 0", ".1%")}


def write(o: dict) -> None:
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)


def markdown(o: dict) -> str:
    rp, pn = o["repro"], o["plan"]
    diffs = [v["max_diff"] for k in ("band", "late") for v in rp[k].values()]
    lines = [f"Generated {o['generated']}. Judged days {o['first']} to {o['last']} ({o['days']}), one close late. "
             f"Clean panel {o['panel']['sha256'][:12]} of the frozen {o['panel']['clean_of'][:12]}, last day "
             f"{o['panel']['last']}. Verdict: **{o['verdict']}**.", "",
             f"Step 1: the frozen panel's refit gives the four stored series back (largest daily difference "
             f"{max(diffs):.1e}).",
             f"Time rule: one fit {pn['seconds_one_fit']:.1f} s, all with ten a bag {pn['hours']:.2f} h, so "
             f"**{pn['fits']} fits a bag** ({pn['folds']} folds). Missing training rows on panels 1 to 3: "
             f"{', '.join(f'{x:,}' for x in pn['dropped'][1:])} of {pn['labelled']:,}.", "", "## The rule", "",
             "| book | condition | single | bag | holds |", "|---|---|---|---|---|"]
    for b, r in o["books"].items():
        for k, c in r["rule"].items():
            text, f = RULES[k]
            lines.append(f"| {b} | {text} | {c['single']:{f}} | {c['bag']:{f}} | {'yes' if c['ok'] else 'no'} |")
    lines += ["", "## Per panel (0 the clean one)", "",
              "| book | score | late Sharpe 0 / 1 / 2 / 3 | a year, era | at 10 bps | at 20 bps | turnover a day |",
              "|---|---|---|---|---|---|---|"]
    j = lambda v, f: " / ".join(format(x, f) for x in v)                   # noqa: E731
    for b, r in o["books"].items():
        for k in KINDS:
            x = r[k]
            lines.append(f"| {b} | {k} | {j(x['late'], '.2f')} | {j(x['cagr'], '.1%')} | {j(x['cagr10'], '.1%')} | "
                         f"{j(x['cagr20'], '.1%')} | {j(x['turnover'], '.3f')} |")
    lines += ["", "## Name overlap between two panels (same coin, same side, ideal account)", "",
              "| book | score | median | mean | 10th percentile | days with 18 or more | names held |",
              "|---|---|---|---|---|---|---|"]
    for b, r in o["books"].items():
        for k in KINDS:
            v = r[k]["overlap"]
            lines.append(f"| {b} | {k} | {v['median']:.0f} | {v['mean']:.1f} | {v['p10']:.0f} | {v['share_min']:.0%} | "
                         f"{v['held']:.0f} |")
    p = o["pool"]
    lines += ["", "## On the clean panel, as the ladder reads it", "",
              f"R5: {p['all']['n_trials']:,} trials, noise bar {p['all']['sr0_annual']:.2f} a year; {o['new_rows']} rows "
              "added by this run. PBO with the bagged book beside the family's.", "",
              "| book | score | late Sharpe | max drawdown | DSR, all | DSR, family | PBO |", "|---|---|---|---|---|---|---|"]
    for b, r in o["books"].items():
        for k in KINDS:
            c = r[k]["clean"]
            lines.append(f"| {b} | {k} | {c['sharpe']:.2f} | {c['max_dd']:.1%} | {c['dsr_all']:.3f} | "
                         f"{c['dsr_family']:.3f} | {r['pbo']['value']:.2f} |")
    lines += ["", "In sample (2022 to 2023, all coins, late): " +
              ", ".join(f"{b} bag {r['in_sample']:.2f}" for b, r in o["books"].items()) + ". Late Sharpe of the single "
              "fit in `results/m4_step2.json` (the lost clean panel): " +
              ", ".join(f"{b} {r['stored_late']:.2f}" for b, r in o["books"].items()) + "."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--report" in argv:
        write(load("latest"))
        return 0
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    stage = argv[argv.index("--stage") + 1]
    if stage == "fit":
        return fit(int(argv[argv.index("--panel") + 1]), log)
    return {"repro": repro, "plan": plan, "judge": judge}[stage](log)


if __name__ == "__main__":
    raise SystemExit(main())
