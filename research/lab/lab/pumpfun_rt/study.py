"""The daily job of the real-time pump.fun lab: the pre-registered rules and pipeline
strategies on the record, live readiness, the report, the pick for the shadow book and
the decision rows for the retrain. PAPER ONLY.

    python -m lab.pumpfun_rt.study                 run, write reports/pumpfun_rt/ and the rows
    python -m lab.pumpfun_rt.study --card          the same and post the daily card here
    python -m lab.pumpfun_rt.study --dry-run       print the report, write and post nothing

The daily card normally comes from the retrain that runs right after (retrain.py),
so it carries today's models.

Steps (results/pumpfun_realtime_plan.md):

 1. Finished days' part files are merged into one file per table (store.compact).
 2. The record is the last WINDOW_DAYS days; the creator history is warmed up on up
    to WARM_DAYS days before it (creations, completions and the creators' own sells).
 3. The split: the first half of the record's time span is in sample, the rest out.
 4. Pass 1 replays the in-sample half with every rule and the model's decision rows;
    the pick is the rule with the best in-sample mean net return per trade (30+
    trades), and the models for the filters are trained on in-sample rows only (Y9's
    select models too, from its label book's rows, selfeat.LabelPipe; both passes carry Y10's trend tracker,
    trendfeat.py, so the rows have the trend features and the trend strategies run, and Y14's social tracker,
    socialfeat.py, warmed on the warm-up days, for the social link features).
 5. Pass 2 replays the whole record with every rule and every pipeline strategy
    (pipeline.STRATEGIES, plan addendum 2), each also at doubled latency and at
    tripled priority fee, and the pick with the model filter; out-of-sample numbers
    are the trades signalled after the split. The wallet reputation and the name
    categories are point in time.
    Since 2026-10-29 pass 2 is split in two (the job had grown from 2,676 s to 12,943 s in a week as the record
    filled up to WINDOW_DAYS): the model-free part of pass 2 (the rules, their stress twins, every row) is one
    replay, and pass 1 with the part of pass 2 that needs its models (the model rule, the strategies and their
    twins) runs as model_half in a second process at the same time, its LightGBM answers to a row asked again
    remembered (_Memo). Same numbers as the two passes (tests/test_pumpfun_rt.py replays both).
 6. The bar for every rule and strategy; deflation against the lab's global pool.
 7. Readiness for live per strategy (the owner's gate: days, trades, positive with and
    without broken slots, every gate, 30 days of the live paper shadow in the band).
 8. reports/pumpfun_rt/latest.{md,json} (lab feed header), pick.json, the decision
    rows (<data>/pumpfun_rt/rows/latest.parquet) and Y9's rows (rows/select.parquet)
    for retrain.py.

R2 (labels_r2.py): Y9's label book is executed the way the live bot is (realistic.RealExecutor on the day's fit) in
both passes; pass 2 also gives the decision rows and X14's early rows their labels at the realistic entry and exit
(`<label>_r` columns) and keeps the old label book's rows as rows/select_ideal.parquet for the _ideal twins. The
rules and strategies themselves keep their registered fills.
"""

from __future__ import annotations

import argparse
import json
import math
import pickle
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .. import report as rep
from . import curve as C
from . import early as EA
from . import exitpol as XP
from . import labels_r2 as L2
from . import model as M
from . import pipeline as P
from . import realistic as R
from . import selfeat as SF
from . import selmodel as SM
from . import sim
from . import socialfeat as SO
from . import store
from . import strategies as S
from . import wallets as W
from .tokens import CreatorBook

NAME = "pumpfun_rt"
WINDOW_DAYS = 14
WARM_DAYS = 7
BOOK_SOL = 10.0
MIN_IS_TRADES = 30
GATE_DAYS, GATE_TRADES = 14, 300
BOOT_DRAWS = 5000
MIN_BLOCKS = 10
DAY_MS = 86_400_000
# The lab's pool before this study (see the plan): 377 hand trials to C16 at the published
# bar (Sharpe 2.43 over 377), 231 counted in parallel, overnight 39, book_portfolio 30,
# flow_overlays 198 (875, the hand count X9 used), the three 5-minute pump.fun rules, and
# X9's 29 (model_review, registered the same day); plus the factory's ledger.
PRIOR_HAND = 907
LAT_STRESS, PRIO_STRESS = 2.0, 3.0
SHADOW_DAYS = 30                       # readiness: days of the live paper shadow (plan addendum 2)
X14_KEEP_DAYS = 2.0                    # X14 paths and steps: about this many days' worth of tokens (a hash sample)


def select_costs():
    """Y9's label book fills at the latency the live executor measured (select9.SENDER_BUY_MS, SENDER_SELL_MS)."""
    from . import select9
    return select9.scenarios()["B"]


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- warm-up

def warm_book(days: list[str], root=None) -> CreatorBook:
    """The creator history from earlier days: who made what, what completed, who dumped."""
    import polars as pl
    book = CreatorBook()
    if not days:
        return book
    cr = store.read("creates", days, root).select("t", "mint", "creator", pl.col("user").alias("payer")).sort("t")
    ot = store.read("other", days, root).filter(pl.col("kind") == "complete").select("t", "mint")
    tr = store.read("trades", days, root, cols=["t", "mint", "user", "buy", "tok"])
    dev = tr.join(cr.select("mint", "creator", "payer"), on="mint").filter(
        (pl.col("user") == pl.col("creator")) | (pl.col("user") == pl.col("payer")))
    agg = dev.group_by("mint").agg((pl.col("tok") * pl.col("buy")).sum().alias("bought"),
                                   (pl.col("tok") * (~pl.col("buy"))).sum().alias("sold"),
                                   pl.col("t").filter(~pl.col("buy")).min().alias("sell_t"))
    dumped = {r["mint"]: r["sell_t"] for r in agg.iter_rows(named=True)
              if r["bought"] and r["sold"] >= sim.DUMP * r["bought"]}
    events = [(r["t"], 0, r["creator"], r["mint"]) for r in cr.iter_rows(named=True)]
    owner = dict(zip(cr["mint"].to_list(), cr["creator"].to_list()))
    events += [(r["t"], 1, owner[r["mint"]], r["mint"]) for r in ot.iter_rows(named=True) if r["mint"] in owner]
    events += [(t or 0, 2, owner[m], m) for m, t in dumped.items() if m in owner]
    for t, k, creator, _ in sorted(events, key=lambda e: (e[0], e[1])):
        if k == 0:
            book.created(creator, t)
        elif k == 1:
            book.migrated(creator)
        else:
            book.dumped(creator)
    return book


# ---------------------------------------------------------------- numbers

def trade_stats(trades: list[dict], failed: list[dict] | None = None) -> dict:
    rets = np.array([t["ret"] for t in trades], dtype=float)
    n = len(rets)
    fail_pnl = sum(f["pnl_sol"] for f in failed or [])
    pnl = float(sum(t["pnl_sol"] for t in trades)) + fail_pnl
    out = {"n": n, "failed": len(failed or []), "pnl_sol": pnl}
    if n == 0:
        return out
    out.update(hit=float((rets > 0).mean()), mean=float(rets.mean()), median=float(np.median(rets)),
               q05=float(np.quantile(rets, 0.05)), q95=float(np.quantile(rets, 0.95)), best=float(rets.max()),
               worst=float(rets.min()), rugs=int((rets <= -0.9).sum()),
               dev_dumped=float(np.mean([bool(t.get("dev_dumped")) for t in trades])),
               broken=float(np.mean([bool(t.get("breaks")) for t in trades])),
               mean_clean=float(np.mean([t["ret"] for t in trades if not t.get("breaks")]))
               if any(not t.get("breaks") for t in trades) else None,
               hold_s=float(np.median([t["hold_s"] for t in trades])),
               why={w: sum(1 for t in trades if t.get("exit_why") == w) for w in ("take", "stop", "time", "stuck")})
    return out


def daily_pnl(trades: list[dict], failed: list[dict], days: list[str]) -> np.ndarray:
    by = defaultdict(float)
    for t in trades:
        by[_day(t["exit_ms"])] += t["pnl_sol"]
    for f in failed:
        by[_day(f["land_ms"])] += f["pnl_sol"]
    return np.array([by.get(d, 0.0) / BOOK_SOL for d in days])


def boot_mean(trades: list[dict], draws: int = BOOT_DRAWS, seed: int = 7) -> tuple[float, float]:
    """90 % band of the mean net return per trade, resampling whole hours (trades of one hour
    move together: one market, one mood)."""
    if not trades:
        return math.nan, math.nan
    by = defaultdict(list)
    for t in trades:
        by[t["signal_ms"] // 3_600_000].append(t["ret"])
    blocks = [np.array(v) for v in by.values()]
    if len(blocks) < MIN_BLOCKS:
        return math.nan, math.nan                    # a band from a handful of hours means nothing
    sums = np.array([b.sum() for b in blocks])
    lens = np.array([len(b) for b in blocks])
    rng = np.random.default_rng(seed)
    k = len(blocks)
    idx = rng.integers(0, k, size=(draws, k))
    m = sums[idx].sum(axis=1) / np.maximum(lens[idx].sum(axis=1), 1)
    return float(np.quantile(m, 0.05)), float(np.quantile(m, 0.95))


def boot_diff(a: list[dict], b: list[dict], draws: int = BOOT_DRAWS, seed: int = 11) -> tuple[float, float]:
    """90 % band of mean(a) - mean(b), resampling the same hours for both."""
    if not a or not b:
        return math.nan, math.nan
    hours = sorted({t["signal_ms"] // 3_600_000 for t in a + b})
    pos = {h: i for i, h in enumerate(hours)}
    sa, na, sb, nb = (np.zeros(len(hours)) for _ in range(4))
    for t in a:
        sa[pos[t["signal_ms"] // 3_600_000]] += t["ret"]
        na[pos[t["signal_ms"] // 3_600_000]] += 1
    for t in b:
        sb[pos[t["signal_ms"] // 3_600_000]] += t["ret"]
        nb[pos[t["signal_ms"] // 3_600_000]] += 1
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(hours), size=(draws, len(hours)))
    d = sa[idx].sum(1) / np.maximum(na[idx].sum(1), 1) - sb[idx].sum(1) / np.maximum(nb[idx].sum(1), 1)
    return float(np.quantile(d, 0.05)), float(np.quantile(d, 0.95))


def pool(mine_annual: list[float]) -> dict:
    """The global deflation pool with this study's trials in it."""
    from ..experiments import fam_common as fc
    from ..experiments import flow_overlays as fo
    v1 = fo.prior_var()
    try:
        fx = np.clip(fo.factory_sharpes(), -fc.SR_CLIP, fc.SR_CLIP) / math.sqrt(365)
    except Exception:
        fx = np.array([])
    x = np.clip(np.array([s for s in mine_annual if np.isfinite(s)] or [0.0]), -fc.SR_CLIP, fc.SR_CLIP) / math.sqrt(365)
    n1, n2, n3 = PRIOR_HAND, len(fx), S.N_TRIALS
    v2 = float(np.var(fx)) if len(fx) > 1 else 0.0
    v3 = float(np.var(x)) if len(x) > 1 else 0.0
    n = n1 + n2 + n3
    v = (n1 * v1 + n2 * v2 + n3 * v3) / n
    return {"hand_trials": n1, "factory_trials": n2, "mine": n3, "n_total": n, "var": v,
            "sr0_annual": fc._sr0(v, n) * math.sqrt(365)}


def deflated_p(x: np.ndarray, pl_: dict) -> float | None:
    from ..experiments import flow_overlays as fo
    if len(x) < 5 or x.std() == 0:
        return None
    return float(fo.deflated(x, pl_["n_total"], pl_["var"]))


def gates(name: str, oos: list[dict], oos_failed: list[dict], stress: dict[str, list[dict]], days_oos: list[str],
          pl_: dict, base: list[dict] | None = None) -> dict:
    st = trade_stats(oos, oos_failed)
    lo, hi = boot_mean(oos)
    span = (max(t["signal_ms"] for t in oos) - min(t["signal_ms"] for t in oos)) / DAY_MS if oos else 0.0
    daily = daily_pnl(oos, oos_failed, days_oos)
    pnl = st["pnl_sol"]
    top5 = sum(sorted((t["pnl_sol"] for t in oos), reverse=True)[:5])
    g = {
        "g1_mean_band": bool(st.get("mean", -1) > 0 and lo > 0),
        "g2_size": bool(st["n"] >= GATE_TRADES and span >= GATE_DAYS),
        "g3_stress": bool(all(trade_stats(v).get("mean", -1) > 0 for v in stress.values()) and stress),
        "g4_breadth": bool(pnl > 0 and top5 < 0.5 * pnl and len(daily) and (daily > 0).mean() >= 0.6),
    }
    dp = deflated_p(daily, pl_)
    g["g5_deflated"] = bool(dp is not None and dp > 0.95)
    if base is not None:
        dlo, dhi = boot_diff(oos, base)
        g["g6_model_beats_pick"] = bool(st.get("mean", -1) > trade_stats(base).get("mean", -1) and dlo > 0)
        st["diff_band"] = (dlo, dhi)
    return {"rule": name, "stats": st, "band": (lo, hi), "span_days": span, "deflated_p": dp,
            "daily_sharpe": float(daily.mean() / daily.std() * math.sqrt(365)) if len(daily) > 1 and daily.std() > 0
            else None, "gates": g, "passes": all(g.values())}


# ---------------------------------------------------------------- the run

def run(now_ms: int | None = None, window: int = WINDOW_DAYS, root=None, log=print, shadow: dict | None = None,
        parallel: bool = True) -> dict:
    """Both passes, the bar for every rule and strategy, and the readiness of each strategy (parallel: the model
    half of pass 2 in its own process)."""
    res = _run(now_ms, window, root, log, parallel)
    if not res.get("empty"):
        res["shadow"] = shadow if shadow is not None else shadow_stats(res["now_ms"])
        res["readiness"] = readiness(res["results"], len(res["days"]), res["shadow"])
    return res


def _run(now_ms: int | None = None, window: int = WINDOW_DAYS, root=None, log=print, parallel: bool = True) -> dict:
    now_ms = now_ms or int(time.time() * 1000)
    t_run = time.time()
    today = _day(now_ms)
    all_days = store.days(root)
    for d in all_days:
        if d < today:
            store.compact(d, root)
    days = all_days[-window:]
    if not days:
        return {"empty": True, "now_ms": now_ms}
    warm = [d for d in all_days if d < days[0]][-WARM_DAYS:]
    t_lo, t_hi = span_of(days, root)
    split = t_lo + (t_hi - t_lo) // 2
    log(f"{NAME}: {len(days)} day(s) {days[0]} to {days[-1]}, split at "
        f"{datetime.fromtimestamp(split / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC, warm-up {len(warm)} day(s)")

    from .categorize import CategoryIndex
    cats = CategoryIndex.load(None if root is None else Path(root) / "categories")

    # The record is read twice at once: e0 here is the model-free part of pass 2 (every rule and its stress twins,
    # the decision rows, X14's early rows, Y9's and R2's label pipes), and model_half, in a second process while e0
    # replays (parallel), runs pass 1 and then the part of pass 2 that needs its models (the pick's model rule, every
    # pipeline strategy and its stress twins). What the two engines of pass 2 hold apart never meets (positions,
    # books and label pipes are per rule), so their union is the old single pass 2.
    t0 = time.time()
    keep = min(1.0, X14_KEEP_DAYS / max(1, len(days)))
    base = C.Costs()
    rules = list(S.RULES)
    costs = {}
    for r in S.RULES:
        for suffix, c in (("lat2x", base.scaled(latency=LAT_STRESS)), ("prio3x", base.scaled(priority=PRIO_STRESS))):
            v = sim.variant(r, suffix)
            rules.append(v)
            costs[v.name] = c
    # the warm-up once (reading 7 days of trades is the run's largest memory peak), a copy for each engine
    warmed = pickle.dumps((warm_book(warm, root), W.warm(warm, root), EA.warm_snipers(warm, root), SO.warm(warm, root)),
                          protocol=pickle.HIGHEST_PROTOCOL)
    secs = {"warm_up": time.time() - t0}
    book, wallets, snipers, social = pickle.loads(warmed)
    e0 = sim.Engine(rules, book=book, decisions=True, rule_costs=costs, wallets=wallets, cats=cats, early_rows=True,
                    snipers=snipers, select=True, trend=True, social=social)
    e0.early.keep_frac = keep
    real = R.Model()                                         # R2: the day's realistic fit (realistic.json)
    lab2 = e0.add_pipe(SF.LabelPipe(e0, select_costs()))   # Y9: every row of the record, the old labels (_ideal)
    lab2r = e0.add_pipe(L2.RealLabelPipe(e0, real))          # R2: the same rows executed as live, for the retrain
    e0.r2 = L2.Labels(e0, real)                              # R2: the decision and early rows' realistic labels
    job = {"days": days, "root": root, "split": split, "params": dict(M.PARAMS), "warmed": warmed}
    if parallel:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(1, mp_context=mp.get_context("spawn")) as ex:
            fut = ex.submit(model_half, job)
            t1 = time.time()
            sim.replay(days, e0, root, progress=slim_closed(e0))
            secs["pass2_rules"] = time.time() - t1
            half = fut.result()
    else:
        half = model_half(job)
        t1 = time.time()
        sim.replay(days, e0, root, progress=slim_closed(e0))
        secs["pass2_rules"] = time.time() - t1
    secs.update(half.get("seconds") or {})
    for line in half["log"]:
        log(line)
    pick = half["pick"]
    mr = sim.model_rule(S.BY_NAME[pick])
    closed, failed = e0.closed + half["closed"], e0.failed + half["failed"]
    skipped = e0.skipped + Counter(half["skipped"])
    counts2 = Counter(e0.counts)
    counts2.update({k: v for k, v in half["counts"].items() if k not in RECORD_COUNTS})
    log(f"{NAME}: pass 2 in {time.time() - t0:.0f} s, {len(closed)} closed paper trades, {len(e0.rows)} model rows")

    trades = defaultdict(lambda: {"is": [], "oos": []})
    fails = defaultdict(lambda: {"is": [], "oos": []})
    for t in closed:
        trades[t["rule"]]["oos" if t["signal_ms"] >= split else "is"].append(t)
    for f in failed:
        fails[f["rule"]]["oos" if f["signal_ms"] >= split else "is"].append(f)
    days_oos = [d for d in days if d >= _day(split)]
    sharpes = []
    judged = S.RULES + [mr] + list(P.STRATEGIES)
    for r in judged:
        x = daily_pnl(trades[r.name]["is"], fails[r.name]["is"], [d for d in days if d <= _day(split)])
        sharpes.append(float(x.mean() / x.std() * math.sqrt(365)) if len(x) > 1 and x.std() > 0 else 0.0)
    pl_ = pool(sharpes)
    results = []
    for r in judged:
        stress = {} if r is mr else {s: trades[f"{r.name}@{s}"]["oos"] for s in ("lat2x", "prio3x")}
        g = gates(r.name, trades[r.name]["oos"], fails[r.name]["oos"], stress, days_oos, pl_,
                  base=trades[pick]["oos"] if r is mr else None)
        g.update(family=r.family, label=r.label, is_stats=trade_stats(trades[r.name]["is"], fails[r.name]["is"]),
                 stress={s: trade_stats(v) for s, v in stress.items()}, pipeline=P.is_strategy(r),
                 exits=_exit_mix(trades[r.name]["oos"]) if P.is_strategy(r) else None,
                 capture=XP.pipeline_capture(trades[r.name]["oos"], half["max_done"], base.tx_lamports())
                 if P.is_strategy(r) else None)
        results.append(g)

    table = e0.table()
    rec = record_stats(days, root)
    try:                                                     # our detection latency over the last 24 hours
        from . import latency as LT
        lat = LT.summary(days[-2:], root, now_ms=now_ms, hours=24)
    except Exception as e:                                   # the study goes on without it
        log(f"{NAME}: latency failed ({type(e).__name__}: {e})")
        lat = None
    x14 = e0.early.tables()
    secs["total"] = time.time() - t_run
    timing = {"parallel": parallel, **{k: round(v) for k, v in secs.items()}}
    log(f"{NAME}: run time {timing}")
    return {"now_ms": now_ms, "timing": timing, "days": days, "warm": warm, "split_ms": split, "span": (t_lo, t_hi), "pick": pick,
            "picked_by": half["picked_by"], "results": results, "pool": pl_,
            "table": table, "record": rec, "x14": x14, "x14_keep": keep, "latency": lat,
            "select_rows": lab2r.table(), "select_rows_ideal": lab2.table(),
            "counts": {"pass1": half["pass1"], "pass2": dict(counts2)},
            "skipped": {f"{k[0]}: {k[1]}": v for k, v in skipped.items() if "@" not in k[0]},
            "failed_why": dict(sorted(((w, sum(1 for f in failed if f["why"] == w and "@" not in f["rule"]))
                                       for w in {f["why"] for f in failed}), key=lambda x: -x[1])),
            "rows": len(table["t"])}


# The fields of a rule's closed paper trade the study reads (trade_stats, daily_pnl, the bands, the pick) and
# sim.Engine.drop_gapped's: e0's 66 rules close about 135,000 paper trades a day, at 1.3 kB a full record 2.4 GB at
# 14 days, 0.45 kB slim. The study died on its 8 GB from 2026-10-31 (exit 137, 12 to 14 days recorded) and the
# retrain behind it did not run.
TRADE_KEYS = ("rule", "signal_ms", "exit_ms", "ret", "pnl_sol", "hold_s", "breaks", "dev_dumped", "exit_why", "gap")


def slim_closed(eng):
    """A replay's progress: after each day the engine's new closed trades keep TRADE_KEYS only (rules only:
    pipeline strategies' trades, model_half's second engine, keep theirs for the exit mix and the capture)."""
    done = 0

    def slim(day: str, n: int) -> None:
        nonlocal done
        c = eng.closed
        for i in range(done, len(c)):
            c[i] = {k: c[i].get(k) for k in TRADE_KEYS}
        done = len(c)
    return slim


def _table(f):
    """A table or the error it raised (raised again where it is used)."""
    try:
        return f()
    except Exception as e:
        return e


def _table_or_raise(x):
    if isinstance(x, Exception):
        raise x
    return x


# Counts of the record itself (every engine counts them alike): pass 2's are e0's; the rest add up over both engines.
RECORD_COUNTS = {"tokens", "curve_trades", "curve_breaks", "curve_tokens", "curve_tokens_broken"}


class _Memo:
    """A booster that remembers its single-row answers: a strategy and its stress twins, and strategies sharing a
    filter, ask the same model about the same row at the same moment. The same numbers, fewer LightGBM calls."""
    MAX = 50_000

    def __init__(self, booster):
        self.booster, self.seen = booster, {}

    def predict(self, X, *a, **kw):
        if a or kw or getattr(X, "shape", (0,))[0] != 1:
            return self.booster.predict(X, *a, **kw)
        key = X.tobytes()
        v = self.seen.get(key)
        if v is None:
            if len(self.seen) >= self.MAX:
                self.seen.clear()
            v = self.seen[key] = self.booster.predict(X)
        return v.copy()

    def __getattr__(self, name):
        return getattr(self.__dict__["booster"], name)


def model_half(job: dict) -> dict:
    """Pass 1 (the in-sample half with every rule: the pick by in-sample mean and the in-sample models of the decision
    rows, X14 and Y9) and then the part of pass 2 that needs those models on the whole record: the pick's model rule
    and every pipeline strategy with its stress twins, from the same warm-up as e0, without the rows e0 keeps. Runs
    in its own process when the study is parallel (job["params"]: the caller's LightGBM settings, job["warmed"]: the
    warm-up pickled); returns the pick,
    pass 1's counts, pass 2's closed and failed trades, skips, counts, X14's capture marks and its log lines."""
    import copy
    days, root, split = job["days"], job["root"], job["split"]
    M.PARAMS.update(job["params"])
    out = []

    def log(x) -> None:
        out.append(str(x))
    from .categorize import CategoryIndex
    cats = CategoryIndex.load(None if root is None else Path(root) / "categories")
    t0 = time.time()
    keep = min(1.0, X14_KEEP_DAYS / max(1, len(days)))
    book, wallets, snipers, social = pickle.loads(job["warmed"])
    e1 = sim.Engine(S.RULES, book=book, decisions=True, entry_until=split, wallets=wallets, cats=cats,
                    early_rows=True, snipers=snipers, select=True, trend=True, social=social)
    e1.early.keep_frac = keep
    lab1 = e1.add_pipe(L2.RealLabelPipe(e1, R.Model()))     # Y9: the select models' rows, executed as live (R2)
    sim.replay(days, e1, root, until_ms=split + 45 * 60_000, progress=slim_closed(e1))
    is_trades = [t for t in e1.closed if t["signal_ms"] < split]
    by_rule = defaultdict(list)
    for t in is_trades:
        by_rule[t["rule"]].append(t)
    cands = [(trade_stats(v)["mean"], trade_stats(v)["pnl_sol"], r) for r, v in by_rule.items()
             if len(v) >= MIN_IS_TRADES]
    pick = max(cands)[2] if cands else S.DEFAULT_PICK
    # the tables first and then the engine freed: its packed rows next to their copies while the models trained were
    # the peak of this process (exit 137 from 2026-10-31); a table that fails fails its training as before
    rows1, x14, sel1 = _table(e1.table), _table(e1.early.tables), _table(lab1.table)
    pass1 = dict(e1.counts)
    del e1, lab1
    is_models = M.train_all(_table_or_raise(rows1), until_ms=split)
    del rows1
    # X14: the early and exit models the new strategies use, from in-sample rows and steps only
    try:
        is_models.update(XP.fit_live(_table_or_raise(x14), until_ms=split, log=log))
    except Exception as e:                                   # the study goes on; the X14 books then wait
        log(f"{NAME}: X14 in-sample models failed ({type(e).__name__}: {e})")
    del x14
    try:                                                     # Y9: the select models from in-sample rows only
        is_models.update(SM.train(_table_or_raise(sel1), until_ms=split))
    except Exception as e:                                   # the study goes on; the Y9 books then wait
        log(f"{NAME}: Y9 in-sample models failed ({type(e).__name__}: {e})")
    del sel1
    secs = {"pass1": time.time() - t0}
    log(f"{NAME}: pass 1 in {secs['pass1']:.0f} s, {len(is_trades)} in-sample trades, pick {pick}"
        + ("" if cands else f" (no rule had {MIN_IS_TRADES} in-sample trades: the default)"))
    del is_trades, by_rule

    t0 = time.time()
    models = {}
    for k, m in is_models.items():
        if hasattr(getattr(m, "booster", None), "predict"):
            m = copy.copy(m)
            m.booster = _Memo(m.booster)
        models[k] = m
    base = C.Costs()
    costs = {}
    strats = list(P.STRATEGIES)
    for s in P.STRATEGIES:
        for suffix, c in (("lat2x", base.scaled(latency=LAT_STRESS)), ("prio3x", base.scaled(priority=PRIO_STRESS))):
            v = P.variant(s, suffix)
            strats.append(v)
            costs[v.name] = c
    book, wallets, snipers, social = pickle.loads(job["warmed"])
    e = sim.Engine([sim.model_rule(S.BY_NAME[pick])], book=book, model=M.Filter(models), rule_costs=costs,
                   strategies=strats, wallets=wallets, cats=cats, models=models, snipers=snipers, select=True,
                   trend=True, social=social)
    sim.replay(days, e, root)
    secs["model_half"] = time.time() - t0
    log(f"{NAME}: the model half of pass 2 in {secs['model_half']:.0f} s")
    return {"pick": pick, "seconds": secs, "picked_by": "in-sample mean" if cands else "default", "pass1": pass1, "closed": e.closed,
            "failed": e.failed, "skipped": dict(e.skipped), "counts": dict(e.counts), "max_done": e.early.max_done,
            "log": out}


def _exit_mix(trades: list[dict]) -> dict:
    out: dict[str, int] = {}
    for t in trades:
        out[t.get("exit_why") or "?"] = out.get(t.get("exit_why") or "?", 0) + 1
    return out


# ---------------------------------------------------------------- readiness for real money

def shadow_stats(now_ms: int, path=None) -> dict[str, dict]:
    """Per book in the live paper ledger (gaps and restarts left out): closed trades, mean return,
    P&L, and the distinct UTC days with a closed trade; the late-row bug's trades (P1, realistic.tainted) are
    skipped and counted in `tainted`."""
    import csv
    from .live import paper_dir
    from .realistic import tainted
    p = path or (paper_dir() / "ledger.csv")
    by: dict[str, list] = defaultdict(list)
    bad: dict[str, int] = defaultdict(int)
    if p.exists():
        with p.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if not r.get("exit_ms") or r.get("exit_why") == "restart" or r.get("gap") == "True" \
                        or not r.get("ret"):
                    continue
                if tainted(r):
                    bad[r["rule"]] += 1
                    continue
                try:
                    by[r["rule"]].append((int(float(r["exit_ms"])), float(r["ret"]), float(r["pnl_sol"])))
                except ValueError:
                    continue
    out = {}
    for k, v in by.items():
        days = {_day(t) for t, _, _ in v}
        out[k] = {"n": len(v), "mean": float(np.mean([x[1] for x in v])), "pnl_sol": float(sum(x[2] for x in v)),
                  "days": len(days), "first": min(days), "last": max(days), "tainted": bad.get(k, 0)}
    return out


def readiness(results: list[dict], n_days: int, shadow: dict[str, dict]) -> dict[str, dict]:
    """Plan addendum 2: per pipeline strategy, every condition the live gate reads."""
    out = {}
    for r in results:
        if not r.get("pipeline"):
            continue
        s = r["stats"]
        lo, hi = r["band"]
        sh = shadow.get(r["rule"]) or {"n": 0, "mean": None, "days": 0}
        mean, clean = s.get("mean"), s.get("mean_clean")
        core = [g for k, g in r["gates"].items() if k in ("g1_mean_band", "g2_size", "g3_stress", "g4_breadth",
                                                           "g5_deflated")]
        in_band = (sh["mean"] is not None and math.isfinite(lo) and math.isfinite(hi) and lo <= sh["mean"] <= hi)
        c = {"days": n_days, "days_ok": n_days >= GATE_DAYS,
             "trades": s["n"], "trades_ok": s["n"] >= GATE_TRADES,
             "mean": mean, "mean_clean": clean,
             "positive_ok": bool(mean is not None and mean > 0 and clean is not None and clean > 0),
             "gates_ok": bool(core and all(core)),
             "shadow_days": sh["days"], "shadow_trades": sh["n"], "shadow_mean": sh["mean"],
             "shadow_tainted": sh.get("tainted", 0),
             "shadow_ok": bool(sh["days"] >= SHADOW_DAYS and sh["mean"] is not None and sh["mean"] > 0 and in_band)}
        c["ready"] = all(c[k] for k in ("days_ok", "trades_ok", "positive_ok", "gates_ok", "shadow_ok"))
        out[r["rule"]] = c
    return out


def span_of(days: list[str], root=None) -> tuple[int, int]:
    import polars as pl
    tr = store.read("trades", days, root, cols=["t"]).select(pl.col("t").min().alias("a"), pl.col("t").max().alias("b"))
    return int(tr["a"][0] or 0), int(tr["b"][0] or 0)


def record_stats(days: list[str], root=None) -> dict:
    """Per day: tokens created (plain SOL curves among them), curve trades, completions,
    migrations, gaps and their minutes."""
    import polars as pl
    out = {}
    for d in days:
        cr = store.read("creates", [d], root)
        ot = store.read("other", [d], root)
        n_tr = store.read("trades", [d], root, cols=["t"]).height
        plain = cr.filter(pl.col("quote").is_null() & ~pl.col("mayhem").fill_null(False)).height if cr.height else 0
        gaps = ot.filter(pl.col("kind") == "gap") if ot.height else ot
        out[d] = {"tokens": cr.height, "plain": plain, "trades": n_tr,
                  "completed": ot.filter(pl.col("kind") == "complete").height if ot.height else 0,
                  "migrated": ot.filter(pl.col("kind") == "migrate").height if ot.height else 0,
                  "gaps": gaps.height,
                  "gap_min": float(((gaps["t"] - gaps["t0"]).sum() or 0) / 60_000) if gaps.height else 0.0}
    return out


# ---------------------------------------------------------------- report

def pct(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x * 100:+.1f} %"


def report(res: dict) -> tuple[dict, str]:
    days = res["days"]
    rec = res["record"]
    n_days = len(days)
    early = n_days < GATE_DAYS
    tok = sum(v["tokens"] for v in rec.values())
    plain = sum(v["plain"] for v in rec.values())
    trd = sum(v["trades"] for v in rec.values())
    done = sum(v["completed"] for v in rec.values())
    gap_min = sum(v["gap_min"] for v in rec.values())
    results = res["results"]
    passed = [r for r in results if r["passes"]]
    pick = res["pick"]
    pick_row = next(r for r in results if r["rule"] == pick)
    ps = pick_row["stats"]
    msum = models_summary()
    ready = res.get("readiness") or {}
    strat_rows = [r for r in results if r.get("pipeline")]
    best = max(strat_rows, key=lambda r: r["stats"].get("mean") if r["stats"].get("mean") is not None else -9,
               default=None)
    head = (f"Paper only. {n_days} day(s) of record: {tok:,} tokens ({plain:,} on plain SOL curves), {trd:,} curve "
            f"trades, {done:,} completed curves. ")
    if early:
        head += (f"Too early to judge (the bar needs {GATE_DAYS} days and {GATE_TRADES} out-of-sample trades). ")
    head += (f"Out of sample the pick {pick} made {ps['n']} trades, mean {pct(ps.get('mean'))} per trade, "
             f"{ps['pnl_sol']:+.2f} SOL; {len(passed)} of {len(results)} rules and strategies pass the bar")
    if best is not None:
        bs = best["stats"]
        head += (f"; the best pipeline strategy {best['rule']} {pct(bs.get('mean'))} per trade over {bs['n']} trades")
    head += f"; {sum(1 for v in ready.values() if v['ready'])} of {len(ready)} strategies are ready for live."
    if msum:
        head += f" The models beat their baselines on {msum.get('useful', 0)} of {len(msum.get('labels', {}))} labels."
    status = "bad" if not passed else "watch"
    items = [{"label": "Record", "value": f"{n_days} d", "status": "watch" if early else "ok",
              "detail": f"{tok:,} tokens, {plain:,} plain, {trd:,} trades, {done:,} completed, gaps {gap_min:.0f} min",
              "importance": 40}]
    for r in sorted(results, key=lambda r: -(r["stats"].get("mean") if r["stats"].get("mean") is not None else -9))[:8]:
        s = r["stats"]
        items.append({"label": f"pump.fun RT {r['rule']}", "value": pct(s.get("mean")),
                      "status": "ok" if r["passes"] else ("watch" if (s.get("mean") or -1) > 0 else "bad"),
                      "detail": f"{r['label']}. Out of sample {s['n']} trades, hit {pct(s.get('hit'))}, median "
                                f"{pct(s.get('median'))}, {s.get('rugs', 0)} at -90 % or worse, "
                                f"{s['pnl_sol']:+.2f} SOL" + (" (the pick)" if r["rule"] == pick else ""),
                      "link": "study:pumpfun_realtime", "importance": 30 if r["rule"] == pick else 20})
    for k, v in (msum.get("labels") or {}).items():
        items.append({"label": f"Model {k}", "value": f"AUC {v['auc']:.3f}" if v.get("auc") is not None else "n/a",
                      "status": "ok" if v.get("useful") else "watch",
                      "detail": f"{v.get('set')}: {v.get('verdict', '')}", "importance": 15})
    for k, v in ready.items():
        items.append({"label": f"Live readiness {k}", "value": "ready" if v["ready"] else "not ready",
                      "status": "ok" if v["ready"] else "watch",
                      "detail": f"{v['days']}/{GATE_DAYS} days, {v['trades']}/{GATE_TRADES} trades out of sample, "
                                f"mean {pct(v['mean'])} (unbroken {pct(v['mean_clean'])}), gates "
                                f"{'pass' if v['gates_ok'] else 'fail'}, shadow {v['shadow_days']}/{SHADOW_DAYS} days",
                      "importance": 12})
    data = {**rep.feed_header("pump.fun real-time lab", status, head, items, updated_ms=res["now_ms"]),
            "caveat": "Paper only: no wallet, no key, no transaction. Fills are modelled with latency; real "
                      "snipers are faster.",
            "pick": pick, "split_ms": res["split_ms"], "days": days, "record": rec,
            "results": [{k: v for k, v in r.items()} for r in results], "pool": res["pool"],
            "readiness": ready, "shadow": res.get("shadow") or {}, "models": msum, "skipped": res["skipped"],
            "execution": execution_summary(),
            "latency": latency_brief(res.get("latency")),
            "failed_why": res["failed_why"], "counts": res["counts"], "timing": res.get("timing")}
    md = [f"# pump.fun real-time lab ({_day(res['now_ms'])})", "", data["caveat"], "", head, "",
          "## Record", "", "| day | tokens | plain SOL | curve trades | completed | migrated | gaps | gap min |",
          "|---|---|---|---|---|---|---|---|"]
    for d, v in rec.items():
        md.append(f"| {d} | {v['tokens']:,} | {v['plain']:,} | {v['trades']:,} | {v['completed']} | {v['migrated']} | "
                  f"{v['gaps']} | {v['gap_min']:.1f} |")
    q = res["counts"]["pass2"]
    if q.get("curve_trades"):
        md += ["", f"Completeness: {q['curve_trades']:,} trades on {q.get('curve_tokens', 0):,} plain curves; "
               f"{q.get('curve_breaks', 0):,} slots did not chain up (a trade the stream missed), "
               f"{q.get('curve_tokens_broken', 0) / max(1, q.get('curve_tokens', 1)):.0%} of the curves have at "
               f"least one. A trade whose hold spans one is marked; their share is the \"broken\" column."]
    if res.get("timing"):
        md += ["", "Run time: " + timing_line(res["timing"]) + "."]
    md += ["", f"Split at {datetime.fromtimestamp(res['split_ms'] / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC; "
           f"pick {pick} ({res['picked_by']}).", "",
           "## Rules out of sample", "",
           "| rule | trades | failed | hit | mean | median | 5 % | 95 % | worst | best | at -90 % | dev dumped | "
           "broken | mean, unbroken | P&L SOL | band of mean | lat 2x | prio 3x | in-sample mean (n) | passes |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        s, b, i = r["stats"], r["band"], r["is_stats"]
        stx = r.get("stress") or {}
        md.append(f"| {r['rule']} | {s['n']} | {s['failed']} | {pct(s.get('hit'))} | {pct(s.get('mean'))} | "
                  f"{pct(s.get('median'))} | {pct(s.get('q05'))} | {pct(s.get('q95'))} | {pct(s.get('worst'))} | "
                  f"{pct(s.get('best'))} | {s.get('rugs', 0)} | {pct(s.get('dev_dumped'))} | "
                  f"{pct(s.get('broken'))} | {pct(s.get('mean_clean'))} | {s['pnl_sol']:+.3f} | "
                  f"{pct(b[0])} to {pct(b[1])} | {pct((stx.get('lat2x') or {}).get('mean'))} | "
                  f"{pct((stx.get('prio3x') or {}).get('mean'))} | {pct(i.get('mean'))} ({i['n']}) | "
                  f"{'yes' if r['passes'] else 'no'} |")
    md += ["", "Gates (out of sample): g1 mean and its hour-block band above 0; g2 300+ trades over 14+ days; g3 "
           "above 0 at doubled latency and tripled priority fee; g4 best five under half the P&L and 60 % of days "
           "positive; g5 deflated p above 0.95; g6 (model) beats the pick, band of the difference above 0.", ""]
    for r in results:
        failed_g = [k for k, v in r["gates"].items() if not v]
        md.append(f"- {r['rule']}: " + ("passes every gate" if not failed_g else "fails " + ", ".join(failed_g))
                  + (f"; deflated p {r['deflated_p']:.2f}" if r["deflated_p"] is not None else "; deflated p n/a "
                     "(under 5 days)"))
    p = res["pool"]
    md += ["", f"Deflation pool: {p['n_total']} trials ({p['hand_trials']} hand, {p['factory_trials']} factory, "
           f"{p['mine']} here); the best of that many noise strategies shows an annual Sharpe of about "
           f"{p['sr0_annual']:.2f}.", "", "Failed buys: " + ", ".join(f"{k} {v}" for k, v in res["failed_why"].items())]
    if strat_rows:
        md += ["", "## Pipeline strategies: how they exited (out of sample)", "",
               "Capture: realised P&L over the best possible result (every token sold at the highest value within "
               "30 minutes of the landing), over the trades whose best was above their cost (X14).", "",
               "| strategy | " + " | ".join(EXIT_KINDS) + " | capture | never above cost |",
               "|---|" + "---|" * (len(EXIT_KINDS) + 2)]
        for r in strat_rows:
            mix = r.get("exits") or {}
            cap = r.get("capture") or {}
            md.append(f"| {r['rule']} | " + " | ".join(str(mix.get(k, 0)) for k in EXIT_KINDS)
                      + f" | {pct(cap.get('ratio'))} | {pct(cap.get('never_above_cost'))} |")
    ex = data.get("execution")
    md += ["", "## Measured execution (live test)", "",
           "The fill model's assumptions against what the owner's live test measured "
           "(reports/pumpfun_rt/execution.md). The replays above keep the registered assumptions.", "",
           ex["verdict"] if ex else "No live fills measured."]
    if ex and ex.get("lat_buy_ms", {}).get("n"):
        lb, a = ex["lat_buy_ms"], ex["assumed"]
        md += ["", f"Buy latency median {lb['median']:.0f} ms (10 to 90 %: {lb['p10']:.0f} to {lb['p90']:.0f}) over "
               f"{lb['n']} fills, assumed {a['lat_median_ms']:.0f} ms ({a['lat_lo_ms']:.0f} to {a['lat_hi_ms']:.0f})"
               + (f"; ratio {ex['lat_ratio']:.2f}" if ex.get("lat_ratio") is not None else "") + "."]
    lm = live_match(res["now_ms"])
    data["live_match"] = lm
    md += ["", "## Live against paper (the last 24 hours)", "",
           "The coins the paper book of the live strategy entered against the live book's buys, and why the live "
           "book missed the others (data/live/pumpfun_rt/skipped.jsonl).", "", lm["line"]]
    md += ["", "## Readiness for real money", "",
           "The owner's gate (plan addendum 2): 14+ days, 300+ trades out of sample, mean above 0 with and without "
           "broken slots, every gate g1 to g5, and 30+ days of the live paper shadow with its mean inside the "
           "replay's band. Ready is necessary, not sufficient; the live executor stays locked without the owner's "
           "switch and written confirmation.", "",
           "| strategy | days | trades | mean | mean, unbroken | gates | shadow days | shadow trades | shadow mean | "
           "ready |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in ready.items():
        md.append(f"| {k} | {v['days']} | {v['trades']} | {pct(v['mean'])} | {pct(v['mean_clean'])} | "
                  f"{'pass' if v['gates_ok'] else 'fail'} | {v['shadow_days']} | {v['shadow_trades']} | "
                  f"{pct(v['shadow_mean'])} | {'yes' if v['ready'] else 'no'} |")
    bad = sum(v.get("shadow_tainted") or 0 for v in ready.values())
    if bad:
        md += ["", f"Shadow trades the late-row bug made before d84b252's deploy and skipped: {bad} (P1, "
               "results/pumpfun_ledger_taint_p1.md)."]
    md += ["", "## Model", "", "The daily retrain (reports/pumpfun_rt/models.md) runs after this study on its decision "
           "rows; what it said last:", ""]
    if msum:
        md += ["| label | set | AUC | Brier skill | logistic AUC | verdict |", "|---|---|---|---|---|---|"]
        for k, v in msum.get("labels", {}).items():
            md.append(f"| {k} | {v.get('set')} | {pct_auc(v.get('auc'))} | {pct_auc(v.get('brier_skill'), True)} | "
                      f"{pct_auc(v.get('logistic_auc'))} | {v.get('verdict', '')} |")
    else:
        md.append("No retrain yet.")
    lat = res.get("latency")
    if lat and lat.get("n"):
        from . import latency as LT
        md += ["", "## Detection latency (the last 24 hours)", "",
               "How late our feed hands us a token's creation, against the chain's own block time "
               "(lab/pumpfun_rt/latency.py; reports/pumpfun_rt/latency.md has the hours).", ""]
        md += LT.report_md(lat).split("\n")[2:]
    return data, "\n".join(md) + "\n"


EXIT_KINDS = ("take", "take_part", "stop", "trail", "dev_sell", "pull", "risk", "hazard", "time", "kill", "stuck")


def timing_line(t: dict) -> str:
    """The run's seconds by stage (_run's timing) in minutes; the job's timeout is 6 h (jobs.yaml)."""
    names = (("warm_up", "warm-up"), ("pass1", "pass 1"), ("model_half", "model half of pass 2"),
             ("pass2_rules", "rules of pass 2"), ("total", "in all"))
    parts = [f"{label} {t[k] / 60:.0f} min" for k, label in names if t.get(k) is not None]
    return ", ".join(parts) + (" (in parallel)" if t.get("parallel") else " (one after the other)")


def pct_auc(x, signed: bool = False) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:+.3f}" if signed else f"{x:.3f}"


def execution_summary() -> dict | None:
    """The live test's measured execution (reports/pumpfun_rt/execution.json, measure.py), None before it."""
    try:
        d = json.loads((rep.REPORTS / NAME / "execution.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and "verdict" in d else None
    except (OSError, ValueError):
        return None


def live_match(now_ms: int) -> dict:
    """live_exec.paper_match over the last 24 hours with its report line; an empty match before any live book."""
    from . import live_exec as LX
    try:
        m = LX.paper_match(now_ms - 86_400_000, now_ms)
    except Exception as e:                                   # the report goes out without it
        m = {"rule": None, "error": f"{type(e).__name__}: {e}"}
    return {**m, "line": LX.match_line(m)}


def latency_brief(lat: dict | None) -> dict | None:
    """What the card and the feed need of the latency summary (latency.py), None without one."""
    if not lat or not lat.get("n") or "lag_ms" not in lat:
        return None
    return {"n": lat["n"], "slot_ms": lat["slot_ms"], "p10_ms": lat["lag_ms"]["p10"], "p50_ms": lat["lag_ms"]["p50"],
            "p90_ms": lat["lag_ms"]["p90"], "p50_slots": lat["lag_slots"]["p50"], "within_1s": lat["within_1s"],
            "within_2_slots": sum(lat["shares"].get(k, 0.0) for k in ("slot", "+1", "+2")),
            "from_ms": lat.get("from_ms"), "to_ms": lat.get("to_ms")}


def models_summary() -> dict:
    """The last retrain's summary (reports/pumpfun_rt/models.json), {} before the first."""
    try:
        return json.loads((rep.REPORTS / NAME / "models.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- the daily card

# The daily card is posted by the retrain right after this study (card.py), so it carries
# today's models as well as today's study.

def save_outputs(res: dict, data: dict, md: str) -> None:
    from .retrain import rows_path, save_rows
    rep.write(NAME, md, data)
    if res.get("latency"):
        from . import latency as LT
        LT.save(res["latency"])
    if res.get("table") is not None and len(res["table"].get("t", [])):
        save_rows(res["table"], {"now_ms": res["now_ms"], "days": res["days"], "split_ms": res["split_ms"]})
    if res.get("select_rows") is not None and len(res["select_rows"].get("t", [])):
        SM.save_rows(res["select_rows"], {"now_ms": res["now_ms"], "days": res["days"], "split_ms": res["split_ms"],
                                          "labels": "realistic"})
    if res.get("select_rows_ideal") is not None and len(res["select_rows_ideal"].get("t", [])):
        SM.save_rows(res["select_rows_ideal"], {"now_ms": res["now_ms"], "days": res["days"],
                                                "split_ms": res["split_ms"], "labels": "ideal"}, SM.rows_path(L2.IDEAL))
    if res.get("x14") is not None:
        EA.save(res["x14"], rows_path().parent, {"now_ms": res["now_ms"], "days": res["days"],
                                                 "split_ms": res["split_ms"], "keep": res.get("x14_keep")})
    d = rep.REPORTS / NAME
    d.mkdir(parents=True, exist_ok=True)
    (d / "pick.json").write_text(json.dumps({"pick": res["pick"], "picked_by": res["picked_by"],
                                             "updated_ms": res["now_ms"], "split_ms": res["split_ms"]}, indent=1),
                                 encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--card", action="store_true", help="post the daily card here (normally the retrain does)")
    ap.add_argument("--window", type=int, default=WINDOW_DAYS)
    ap.add_argument("--sequential", action="store_true",
                    help="model half after the replay instead of in a second process (about half the peak memory, longer)")
    a = ap.parse_args(argv)
    res = run(window=a.window, parallel=not a.sequential)
    if res.get("empty"):
        print(f"{NAME}: nothing recorded yet")
        return 1
    data, md = report(res)
    if a.dry_run:
        print(md)
        return 0
    save_outputs(res, data, md)
    if a.card:
        from . import card
        from ..ops import notify
        notify.send("trending", [card.daily_card_now(res["now_ms"], models_summary() or None, notify.alert_lang())],
                    now=res["now_ms"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
