"""PLS2: step 2 of the readiness ladder for picks_ls_v2, as it runs on paper, and its backtest band for gate 7.

Registered after the fact (nachträglich) in results/picks_ls_v2_retro_prereg.md: the book started 2026-10-07 on a rule
picked from numbers already seen; that file fixes the rule, the 139 trials of its development and this study before
any number of it. Results in results/picks_ls_v2_step2.md and results/picks_ls_v2_step2.json (the tested daily
series, which lab.ops.ladder deflates again over every day's registry, and the band lab.paper.forward_report reads).

    PYTHIA_REPORTS=<reports> PYTHIA_TRIALS_REGISTRY=<registry> flock <heavy lock> \
        python -m lab.experiments.picks_ls_v2_step2 [--no-register] [--no-leak]
    ... python -m lab.experiments.picks_ls_v2_step2 --report     results again from the report

The rule unchanged (lab.paper.picks_ls --v2): every 7 days the 50 most liquid USDT perps M2 v2 scored, long the 10
best, short the 10 worst whose funding over the last three days was not negative, half the capital a side. Replayed
on M2 v2's walk-forward scores (frozen with their hash on the first run) and picks_ls.perp_panel's history cut at
2026-06-30, every week kept as its 7 daily returns (the ladder's DSR is per day). Two ways of booking a week:
"backtest" (picks_ls.long_short's: names in or out at 0.5 / k, funding on the entry notional; its weeks exactly) and
"paper" (the paper book's: the drifted book traded back to equal weights, funding on the held notional). First the
check: the backtest replay at 10 bps equals long_short's own weekly returns for all 16 variants or the run stops. Then
the development block and the 19 trials go into R5's registry with their in-sample Sharpes (decision days 2022-01-01
to 2023-12-31) before any number of the judged days (2024-01-01 to 2026-06-23): one close late and on time at the
costs of their era (Binance USD-M's 5 bps taker plus T4's 1k depth, its own book; T5's half-spread where no depth
file) with Binance's funding; DSR of the late case over R5 and the hand family; PBO (CSCV) over the 16 variants on
M2 v1's and v2's scores as the pick was made; the band: on time, 10 bps, as the paper book books it. Nothing from
2026-07-01 is read for a number; nothing here changes a book, a gate, the engine or a wallet.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import metrics
from . import director_common as dc
from . import m4_step2 as s2
from . import m4h
from .picks import ticker_base

NAME = "picks_ls_v2_step2"
PREREG = "results/picks_ls_v2_retro_prereg.md"
RETRO = "nachträglich"                              # registered after the fact: every text says so
REGISTERED, BOOK_START = "2026-12-01", "2026-10-07"
IS_FROM, IS_TO = "2022-01-01", "2023-12-31"         # M2's first scored day to R6's in-sample end
OOS_FROM, OOS_TO, CUT = "2024-01-01", "2026-06-23", "2026-06-30"   # decision days; the last holding ends at the cut
YEARS = m4h.YEARS_OOS
DAY_US = m4h.DAY_US
HORIZON, K, N = 7, 10, 50                           # lab.paper.picks_ls
BAND_COST = 0.0010                                  # the paper book's model cost (picks_ls.COST)
DEV_TRIALS = 139                                    # the development, counted after the fact (the registration)
KS, NS = (5, 10), (50, 100)                         # picks_ls's variants, on M2 v1's and v2's scores
VERSIONS = {"v1": "picks", "v2": "picks_v2"}
RULE = ("M2 v2 top 10 / bottom 10 of the 50 most liquid USDT perps on Binance USD-M, no paying shorts, half the "
        "capital a side, every 7 days, Binance's funding")
CONDS = s2.CONDS


def trial(id_: str, sharpe: float | None, n: int = 1) -> dict:
    return {"id": id_, "family": "hand", "n": n, "sharpe": None if sharpe is None else float(sharpe), "source": PREREG}


def variant(v: str, k: int, n: int, paying: bool) -> str:
    return f"{v}:{k}:{n}:{'pay' if paying else 'nopay'}"


# ---------------------------------------------------------------- inputs

def frozen_scores(src: str, log=print) -> tuple[pl.DataFrame, dict]:
    """(M2's walk-forward scores of `src`, the stamp): the study's copy under its report folder when frozen (its hash
    checked), else <data>/reports/<src>/scores.parquet copied there now with its sha256, rows and days."""
    from .. import report
    from ..data import ROOT
    d = report.REPORTS / NAME
    f, sf = d / f"scores_{src}.parquet", d / f"scores_{src}.json"

    def sha(p) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    if f.exists() and sf.exists():
        st = json.loads(sf.read_text(encoding="utf-8"))
        if sha(f) != st.get("sha256"):
            raise ValueError(f"{f} does not match its stamp {sf}: move both away to freeze new scores")
        log(f"frozen scores {src} {st['sha256'][:12]} ({st['rows']:,} rows)")
        return pl.read_parquet(f), st
    s = ROOT / "reports" / src / "scores.parquet"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(s, f)
    S = pl.read_parquet(f)
    st = {"source": f"reports/{src}/scores.parquet", "sha256": sha(f), "rows": S.height,
          "written": datetime.fromtimestamp(s.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d"),
          "first": dc.day_str(int(S["day"].min())), "last": dc.day_str(int(S["day"].max())),
          "frozen": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    sf.write_text(json.dumps(st, indent=1), encoding="utf-8")
    log(f"scores {src} frozen: {st['sha256'][:12]} (written {st['written']}, {st['rows']:,} rows)")
    return S, st


def frame(scores: pl.DataFrame, perps: pl.DataFrame, last: str = OOS_TO, late: bool = False) -> pl.DataFrame:
    """picks_ls.main's coin-days (score, perp, fwd, fund_fwd, fund_past, adv28) to the decision day `last`; late: the
    score, adv28 and fund_past of day d - 1 on day d's row (its returns and funding stay day d's)."""
    sc = scores.select("day", "score", base=ticker_base())       # the ticker's, not the segment's name
    if not late:
        df = sc.join(perps.select("day", "base", "perp", "fwd", "fund_fwd", "fund_past", "adv28"), on=["day", "base"],
                     how="inner")
    else:
        dec = (sc.join(perps.select("day", "base", "perp", "fund_past", "adv28"), on=["day", "base"], how="inner")
               .with_columns(day=pl.col("day") + DAY_US))
        df = dec.join(perps.select("day", "perp", "fwd", "fund_fwd"), on=["day", "perp"], how="inner")
    return (df.filter(pl.col("day") <= dc.us(last)).drop_nulls(["fwd", "adv28", "score"])
            .with_columns(pl.col("fund_fwd").fill_null(0.0), pl.col("fund_past").fill_null(0.0)))


def grid(perps: pl.DataFrame, first: str = IS_FROM, last: str = CUT) -> dict:
    """The perps on a calendar from `first` to `last`: days (T,), perps (N,), C closes (T, N) carried forward (a
    delisted perp stays at its last close), F Binance's funding of each day (0 without), A adv28 (NaN without)."""
    cal = pl.DataFrame({"day": np.arange(dc.us(first), dc.us(last) + 1, DAY_US, dtype=np.int64)})
    p = perps.filter(pl.col("day") <= dc.us(last))
    names = sorted(p["perp"].unique().to_list())

    def wide(col: str) -> pl.DataFrame:
        w = p.pivot(on="perp", index="day", values=col, aggregate_function="first")
        w = w.with_columns(*[pl.lit(None, dtype=pl.Float64).alias(n) for n in names if n not in w.columns])
        return cal.join(w, on="day", how="left").sort("day").select(names)
    C = wide("close").fill_null(strategy="forward").to_numpy().astype(float)
    # Closes before the calendar starts carry in: the last one at or before `first`.
    before = (p.filter(pl.col("day") < dc.us(first)).sort("day").group_by("perp").last())
    if before.height:
        b = dict(zip(before["perp"].to_list(), before["close"].to_list()))
        for j, n in enumerate(names):
            if n in b and not np.isfinite(C[0, j]):
                first_seen = np.flatnonzero(np.isfinite(C[:, j]))
                upto = first_seen[0] if len(first_seen) else len(C)
                C[:upto, j] = b[n]
    return {"days": cal["day"].to_numpy(), "perps": names, "col": {n: j for j, n in enumerate(names)}, "C": C,
            "F": wide("funding").fill_null(0.0).to_numpy().astype(float), "A": wide("adv28").to_numpy().astype(float)}


def era_costs(G: dict, fh: pl.DataFrame | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(T, N) a side per unit traded at each day's close: Binance USD-M's taker (T5's 5 bps) plus T4's 1k depth cost
    where its file exists (Binance USD-M's own book), else T5's half-spread tier on the perp's adv28; and T4's has and
    beyond masks."""
    from . import pit_universe_t5 as t5
    from . import two_leads_t6b as t6b
    fh = t6b.fill_hours(CUT) if fh is None else fh
    D, B = t6b.depth_matrix(G["days"], [t6b.coin_key(p) for p in G["perps"]], fh, s2.DEPTH_USD)
    return t5.PERP_FEE + np.where(np.isfinite(D), D, t5.half_spread(G["A"])), np.isfinite(D), B


# ---------------------------------------------------------------- the book

def weeks(df: pl.DataFrame) -> list[int]:
    """long_short's decision days: every HORIZON-th day the frame has."""
    return sorted(df["day"].unique().to_list())[::HORIZON]


def choose(g: pl.DataFrame | None, k: int, n: int, paying: bool) -> tuple[pl.DataFrame, pl.DataFrame] | None:
    """long_short's (and the paper book's) choice of one day: the n most liquid, long the k best scores, short the k
    worst of the rest (without paying shorts: fund_past at least 0); None when there is no book (a flat week)."""
    if g is None:
        return None
    g = g.sort("adv28", descending=True).head(n).sort("score", descending=True)
    lo = g.head(k)
    pool = g.tail(max(g.height - k, 0))
    if not paying:
        pool = pool.filter(pl.col("fund_past") >= 0)
    if g.height < 2 * k or pool.height < k:
        return None
    return lo, pool.tail(k)


def simulate(df: pl.DataFrame, G: dict, k: int, n: int, paying: bool, C: np.ndarray, mode: str = "paper",
             days: list[int] | None = None, has: np.ndarray | None = None, bey: np.ndarray | None = None) -> dict:
    """One book's daily returns on G's calendar (NaN outside its weeks): each week decided at day d's close (df's rows
    of d) and held to d + 7, C (T, N) its cost a side per unit traded. mode "backtest": long_short's week (names in or
    out at 0.5 / k, the week's funding on the entry notional, its last day the panel's fwd and fund_fwd), so the 7
    returns compound to long_short's net exactly; "paper": the paper book's (the drifted book traded to equal weights,
    each day's funding on the notional at that day's close). "tr": (3, T) the weight traded on each decision day, all,
    where T4 has the day (has) and beyond its depth (bey)."""
    T, Nn = G["C"].shape
    row = {int(d): i for i, d in enumerate(G["days"])}
    by = {int(d[0]): g for d, g in df.partition_by("day", as_dict=True, maintain_order=True).items()}
    has = np.zeros((T, Nn), dtype=bool) if has is None else has
    bey = np.zeros((T, Nn), dtype=bool) if bey is None else bey
    ret, tr = np.full(T, np.nan), np.zeros((3, T))
    held = np.zeros(Nn)                     # paper: the signed weights after last week's drift
    prev_l: set[int] = set()
    prev_s: set[int] = set()
    w0 = 0.5 / k
    for d in (weeks(df) if days is None else days):
        t = row[int(d)]
        assert t + HORIZON < T, "a week past the calendar's end"
        pick = choose(by.get(int(d)), k, n, paying)
        if pick is None:
            if mode == "backtest":
                out = sorted(prev_l) + sorted(prev_s) if prev_l else []
                tw = np.zeros(Nn)
                np.add.at(tw, out, w0)
            else:
                tw = np.abs(held)
            cost = float((tw * C[t]).sum())
            tr[:, t] += [tw.sum(), (tw * has[t]).sum(), (tw * bey[t]).sum()]
            ret[t + 1] = -cost
            ret[t + 2:t + HORIZON + 1] = 0.0
            held[:] = 0.0
            prev_l, prev_s = set(), set()
            continue
        lo, sh = pick
        L, S = [G["col"][p] for p in lo["perp"].to_list()], [G["col"][p] for p in sh["perp"].to_list()]
        w = np.zeros(Nn)
        np.add.at(w, L, w0)
        np.add.at(w, S, -w0)
        cols = L + S
        x = G["C"][t + 1:t + HORIZON + 1, cols] / G["C"][t, cols]               # (7, 2k) price relatives
        if mode == "backtest":
            sl, ss = set(L), set(S)
            tw = np.zeros(Nn)
            np.add.at(tw, sorted(sl ^ prev_l), w0)
            np.add.at(tw, sorted(ss ^ prev_s), w0)
            fw = np.r_[lo["fwd"].to_numpy(), sh["fwd"].to_numpy()]
            ff = np.r_[lo["fund_fwd"].to_numpy(), sh["fund_fwd"].to_numpy()]
            x[-1] = np.exp(fw)
            fc = np.cumsum(G["F"][t + 1:t + HORIZON + 1, cols], axis=0)
            fc[-1] = ff
            ws = w[cols]
            cost = float((tw * C[t]).sum())
            U = np.r_[1.0, 1.0 + ((x - 1) * ws).sum(1) - (fc * ws).sum(1) - cost]
            prev_l, prev_s = sl, ss
        else:
            tw = np.abs(w - held)
            cost = float((tw * C[t]).sum())
            ws = w[cols]
            xp = np.vstack([np.ones(len(cols)), x])
            pnl = ((xp[1:] - xp[:-1]) * ws).sum(1) - (xp[1:] * ws * G["F"][t + 1:t + HORIZON + 1, cols]).sum(1)
            U = np.r_[1.0, 1.0 - cost + np.cumsum(pnl)]
            held[:] = 0.0
            np.add.at(held, cols, ws * x[-1] / U[-1])
        tr[:, t] += [tw.sum(), (tw * has[t]).sum(), (tw * bey[t]).sum()]
        ret[t + 1:t + HORIZON + 1] = U[1:] / U[:-1] - 1
    return {"ret": ret, "tr": tr}


def weekly(ret: np.ndarray, G: dict, days: list[int]) -> np.ndarray:
    """The daily returns of each week (decided on `days`) compounded: long_short's weekly net."""
    row = {int(d): i for i, d in enumerate(G["days"])}
    return np.array([float(np.prod(1 + ret[row[int(d)] + 1:row[int(d)] + HORIZON + 1]) - 1) for d in days])


def check(frames: dict[str, pl.DataFrame], G: dict) -> dict:
    """The backtest replay on time at a flat 10 bps against picks_ls.long_short's own weekly returns on the same
    frames, every variant and week: the largest difference and whether it is within 1e-9."""
    from . import picks_ls
    flat = np.full(G["C"].shape, picks_ls.COST)
    worst, weeks_n = 0.0, 0
    for v, df in frames.items():
        days = weeks(df)
        for k in KS:
            for n in NS:
                for paying in (True, False):
                    own, _ = picks_ls.long_short(df, k, n, paying_shorts=paying)
                    mine = weekly(simulate(df, G, k, n, paying, flat, "backtest", days)["ret"], G, days)
                    if len(own) != len(mine):
                        return {"weeks": len(own), "max_diff": None, "ok": False, "variants": 16}
                    worst = max(worst, float(np.max(np.abs(own - mine))))
                    weeks_n = len(own)
    return {"weeks": weeks_n, "max_diff": worst, "ok": worst <= s2.CHECK_TOL, "variants": 16}


def window(G: dict, df: pl.DataFrame, first: str, last: str) -> tuple[list[int], np.ndarray]:
    """The decision days of df's weeks from `first` to `last` and the mask of their return days on G's calendar."""
    ds = [d for d in weeks(df) if dc.us(first) <= d <= dc.us(last)]
    row = {int(d): i for i, d in enumerate(G["days"])}
    m = np.zeros(len(G["days"]), dtype=bool)
    for d in ds:
        m[row[int(d)] + 1:row[int(d)] + HORIZON + 1] = True
    return ds, m


def trials_of(ins: dict[str, float]) -> list[dict]:
    """The development block and the 19 trials with their in-sample Sharpes (ids as registered)."""
    out = [trial("hand:pls2:development", None, DEV_TRIALS)]
    for k, v in ins.items():
        if k == "band":
            out.append(trial("hand:pls2:band", v))
        elif k.startswith("pbo:"):
            out.append(trial(f"hand:pls2:{k}", v))
        else:
            out.append(trial(f"hand:pls2:picks_ls_v2:{k}", v))
    return out


def leak_row(log=print) -> dict:
    """T1's new row for the book (lab.leak.checks.picks_ls_v2) run once here: ok and the reason (information; the
    ladder reads T1's weekly report)."""
    from ..leak import checks, reason
    try:
        r = checks.picks_ls_v2()
    except Exception as e:      # noqa: BLE001 (its raw rows missing: said, the study goes on)
        return {"ok": False, "why": f"could not check: {type(e).__name__}: {e}"[:300]}
    log(f"leak: {reason(r)}")
    return {"ok": bool(r["ok"]), "why": reason(r), "cuts": r.get("cuts")}


# ---------------------------------------------------------------- the run

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        o = json.loads((rep / "latest.json").read_text(encoding="utf-8"))
        if o.get("book"):
            write_json(o)
        dc.write_results(NAME, markdown(o), HEAD)
        return 0
    register = "--no-register" not in argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    from . import picks_ls

    scores = {v: frozen_scores(src, log) for v, src in VERSIONS.items()}
    perps = picks_ls.perp_panel(exact=True).filter(pl.col("day") <= dc.us(CUT))
    G = grid(perps)
    on = {v: frame(s, perps) for v, (s, _) in scores.items()}
    late_f = frame(scores["v2"][0], perps, late=True)
    del perps
    ck = check(on, G)
    log(f"check: {ck}")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "retro": RETRO,
           "registered": REGISTERED, "book_start": BOOK_START, "scores": {v: st for v, (_, st) in scores.items()},
           "check": ck, "oos_from": OOS_FROM, "oos_to": OOS_TO}
    rep.mkdir(parents=True, exist_ok=True)
    if not ck["ok"]:
        out["stopped"] = "the replay differs from picks_ls.long_short's own weekly returns"
        (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        dc.write_results(NAME, markdown(out), HEAD)
        log(out["stopped"])
        return 1

    Ce, has, bey = era_costs(G)
    flat = np.full(G["C"].shape, BAND_COST)
    days = weeks(on["v2"])               # one calendar: the late case trades the same weeks one close later
    log("inputs ready")

    # In sample, every trial's Sharpe, registered before any judged number.
    _, im = window(G, on["v2"], IS_FROM, IS_TO)
    is_days = [d for d in days if d <= dc.us(IS_TO)]
    ins = {"late": dc.sharpe(simulate(late_f, G, K, N, False, Ce, "paper", is_days)["ret"][im]),
           "era": dc.sharpe(simulate(on["v2"], G, K, N, False, Ce, "paper", is_days)["ret"][im]),
           "band": dc.sharpe(simulate(on["v2"], G, K, N, False, flat, "paper", is_days)["ret"][im])}
    for v, df in on.items():
        vd = [d for d in weeks(df) if d <= dc.us(IS_TO)]
        for k in KS:
            for n in NS:
                for paying in (True, False):
                    x = simulate(df, G, k, n, paying, flat, "backtest", vd)["ret"]
                    ins[f"pbo:{variant(v, k, n, paying)}"] = dc.sharpe(x[im])
    T = trials_of(ins)
    if register:
        metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f, extra=T) for f in ("all", "hand", "small")}
    log(f"{len(T)} registry lines ({sum(t['n'] for t in T)} trials); pool {pools['all']['n_trials']:,}")

    # The judged days.
    od_days, jm = window(G, on["v2"], OOS_FROM, OOS_TO)
    late = simulate(late_f, G, K, N, False, Ce, "paper", days)
    era = simulate(on["v2"], G, K, N, False, Ce, "paper", days, has, bey)
    band = simulate(on["v2"], G, K, N, False, flat, "paper", days)["ret"]
    fam_series = {}
    for v, df in on.items():
        for k in KS:
            for n in NS:
                for paying in (True, False):
                    fam_series[variant(v, k, n, paying)] = simulate(df, G, k, n, paying, flat, "backtest")["ret"]
    _, pm = window(G, on["v2"], IS_FROM, OOS_TO)
    fam = s2.pbo_of({k: x[pm] for k, x in fam_series.items()})
    dm = np.isin(G["days"], od_days)
    sh = s2.share_rows(era["tr"][0][dm], era["tr"][1][dm], era["tr"][2][dm], G["days"][dm])
    od = G["days"][jm]
    x = np.asarray(late["ret"][jm], dtype=float)
    row = {"book": "picks_ls_v2", "study": "PLS2", "retro": RETRO, "family": "hand", "venue": "binance_um",
           "rule": RULE, "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])), "days": int(len(od)),
           "late": s2.stats(x, od), "era": {**s2.stats(era["ret"][jm], od), "shares": sh, "proxy": proxy_text(sh)},
           **{f"dsr_{f}": metrics.dsr(x, pools[f]) for f in ("all", "hand", "small")},
           "pool_all": pools["all"]["n_trials"], "pool_family": pools["hand"]["n_trials"],
           "pbo": {"value": None if fam is None else fam["pbo"],
                   "families": {"pls": None if fam is None else {**fam, "label": "picks_ls's 16 variants"}}},
           "oos_returns": [round(float(v), 10) for v in x]}
    row["conditions"] = s2.conditions(row)
    bx = np.asarray(band[jm], dtype=float)
    st2 = scores["v2"][1]
    out.update({"book": row, "trials": [t["id"] for t in T], "trial_n": sum(t["n"] for t in T), "in_sample": ins,
                "pool": {f: {"n_trials": p["n_trials"], "sr0_annual": p["sr0_annual"]} for f, p in pools.items()},
                "band": {"book": "picks_ls_v2", "source": f"PLS2 ({RETRO}): picks_ls_v2's paper rule on M2 v2's "
                         f"walk-forward scores {str(st2.get('sha256'))[:12]} of {st2.get('written')} (10 bps, Binance's "
                         "funding, as the paper book books it)", "period_days": 1,
                         "first": row["first"], "last": row["last"], "max_dd_pct": m4h.max_dd(bx) * 100,
                         "stats": s2.stats(bx, od), "returns": [round(float(v), 10) for v in bx]}})
    if "--no-leak" not in argv:
        out["leak"] = leak_row(log)
    log(f"late {row['late']['sharpe']:.2f}, era {row['era']['sharpe']:.2f}, DSR {row['dsr_all']:.3f}, "
        f"PBO {row['pbo']['value']}, band {out['band']['stats']['sharpe']:.2f}")
    (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    write_json(out)
    dc.write_results(NAME, markdown(out), HEAD)
    log("done")
    return 0


def proxy_text(sh: dict) -> str:
    """Which periods run on a proxy: the fee for the whole window, the turnover priced without a depth file."""
    yrs = ", ".join(f"{y} {(1 - v['depth']) * 100:.0f} %" for y, v in sh["by_year"].items() if v["depth"] is not None)
    return (f"Binance USD-M's 5 bps taker for the whole window (no dated schedule); T4's depth (Binance USD-M's own "
            f"book) on {_pc(sh['depth'])} of the judged turnover, T5's tiers on the rest ({yrs})")


def write_json(o: dict) -> None:
    """results/picks_ls_v2_step2.json: the book in results/m4_step2.json's shape (the ladder's rows read only it)
    and the band the forward report reads."""
    keep = ("book", "study", "retro", "family", "venue", "rule", "first", "last", "days", "late", "era", "dsr_all",
            "dsr_hand", "dsr_small", "pool_all", "pool_family", "pbo", "conditions", "oos_returns")
    d = {"generated": o["generated"], "prereg": PREREG, "retro": RETRO, "registered": REGISTERED,
         "book_start": BOOK_START, "scores": (o.get("scores") or {}).get("v2", {}).get("sha256"),
         "pool": o.get("pool"), "leak": o.get("leak"), "books": {"picks_ls_v2": {k: o["book"].get(k) for k in keep}},
         "band": o.get("band")}
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(d, indent=1, default=float), encoding="utf-8")


# ---------------------------------------------------------------- the results file

HEAD = """# PLS2: step 2 of the readiness ladder for picks_ls_v2, and its backtest band (registered nachträglich)

Registered after the fact in `results/picks_ls_v2_retro_prereg.md` (on 2026-12-01, committed first; the book started
2026-10-07 on a rule picked from numbers already seen, so this is no pre-registration). Code:
`lab.experiments.picks_ls_v2_step2`, tests `tests/test_picks_ls_v2_step2.py`; the ladder and the forward report read
`results/picks_ls_v2_step2.json`. The tables below the marker are generated.
"""


def _pc(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:.1f} %"


def _yrs(x: dict) -> str:
    y = x.get("by_year") or {}
    return " | ".join(f"{y[str(k)]:.2f}" if str(k) in y else "n/a" for k in YEARS)


def markdown(o: dict) -> str:
    sc = (o.get("scores") or {}).get("v2") or {}
    md = [f"Generated {o['generated']}. Registered {RETRO} ({o.get('registered')}; the book started "
          f"{o.get('book_start')}). M2 v2's walk-forward scores {(sc.get('sha256') or '')[:12]} (written "
          f"{sc.get('written')}), picks_ls.perp_panel cut at {CUT}; judged decision days {OOS_FROM} to {OOS_TO} (their "
          f"daily returns); in sample {IS_FROM} to {IS_TO}; nothing from 2026-07-01 read for a number.", ""]
    ck = o.get("check") or {}
    md.append(f"Check (the backtest replay at 10 bps against picks_ls.long_short's own weekly returns, all "
              f"{ck.get('variants')} variants): {'matches' if ck.get('ok') else 'DIFFERS'} over {ck.get('weeks')} weeks "
              f"(largest difference {'n/a' if ck.get('max_diff') is None else format(ck['max_diff'], '.1e')}).")
    if o.get("stopped"):
        return "\n".join(md + ["", f"**Stopped**: {o['stopped']}. No trial was registered, no number judged."]) + "\n"
    p, r = o["pool"], o["book"]
    lk = o.get("leak")
    md += ["", f"{len(o['trials'])} lines in R5's registry, {o['trial_n']} trials (hand: the development block of "
           f"{DEV_TRIALS} counted after the fact and this study's {len(o['trials']) - 1} with their in-sample Sharpes, "
           f"before any judged number); pool {p['all']['n_trials']:,} (hand {p['hand']['n_trials']:,}), noise bar "
           f"{p['all']['sr0_annual']:.2f} a year.", "", "## Step 2, one row per requirement", "",
           "| requirement | result | number |", "|---|---|---|",
           "| leak check passed (T1) | the ladder's | T1's weekly row `picks_ls_v2` (new); run once here: "
           + ("not run" if not lk else ("no leak" if lk["ok"] else "RED") + f": {lk['why']}").replace("|", "/") + " |"]
    for cid in CONDS:
        md.append(f"| {s2.LABEL[cid]} | {'pass' if r['conditions'][cid]['ok'] else 'fail'} | "
                  f"{cond_text(r, cid).replace('|', '/')} |")
    b = o["band"]["stats"]
    md += ["", "## The cases", "", "| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |", "|---|---|---|---|---|---|---|"]
    for lab, x in (("one close late, era costs, as the paper book trades (tested)", r["late"]),
                   ("on time, era costs, as the paper book trades", r["era"]),
                   ("the band: on time, 10 bps, as the paper book books it", b)):
        md.append(f"| {lab} | {x['sharpe']:.2f} | {_pc(x['cagr'])} | {_pc(x['max_dd'])} | {_yrs(x)} |")
    s = r["era"]["shares"]
    md += ["", f"DSR of the late case (higher is better): all {r['dsr_all']:.3f}, hand {r['dsr_hand']:.3f}, small "
           f"{r['dsr_small']:.3f}.", "", "## Costs (on time)", "",
           f"T4's depth prices {_pc(s['depth'])} of the judged turnover ({_pc(s['beyond'])} beyond the hour's depth), "
           "T5's tiers the rest: " + ", ".join(f"{y} {_pc(None if v['depth'] is None else 1 - v['depth'])}"
                                              for y, v in s["by_year"].items()) + "."]
    fam = (r["pbo"]["families"] or {}).get("pls")
    md += ["", "## PBO (CSCV, 16 blocks, every split, in sample and judged days together)", "",
           "| family | PBO | candidates | splits | days | median logit |", "|---|---|---|---|---|---|",
           "| picks_ls's 16 variants (top/bottom 5 or 10 of 50 or 100, paying shorts or not, M2 v1 and v2; 10 bps, "
           "on time) | " + ("not measured | | | | |" if fam is None else
                            f"{fam['pbo']:.2f} | {fam['n']} | {fam['combos']:,} | {fam['days']} | "
                            f"{fam['median_logit']:.2f} |"),
           "", "## The band for gate 7", "",
           f"{o['band']['source']}: {len(o['band']['returns'])} days {o['band']['first']} to {o['band']['last']}, "
           f"Sharpe {b['sharpe']:.2f}, CAGR {_pc(b['cagr'])}, worst dip {_pc(b['max_dd'])}. The forward report "
           "bootstraps it when reports/forward/backtest/picks_ls_v2.json is absent."]
    return "\n".join(md) + "\n"


def cond_text(r: dict, cid: str) -> str:
    c, la, er = r["conditions"][cid], r["late"], r["era"]
    if cid == "late":
        return f"late CAGR {_pc(la['cagr'])} a year, Sharpe {la['sharpe']:.2f}, drawdown {_pc(la['max_dd'])}"
    if cid == "era":
        return f"on time at the era's costs CAGR {_pc(er['cagr'])}, Sharpe {er['sharpe']:.2f}; {er['proxy']}"
    if cid == "dsr_all":
        return f"{r['dsr_all']:.3f} over {r['pool_all']:,} trials"
    if cid == "dsr_family":
        return f"{c['value']:.3f} over the hand family's {r['pool_family']:,}"
    return "not measured" if c["value"] is None else f"{c['value']:.2f} over picks_ls's 16 variants"


if __name__ == "__main__":
    sys.exit(main())
