"""LVHL: does m4_hl_small need the M4 model, or does ranking its coins by 28-day volatility do?

Pre-registered in results/lowvol_hl_small_prereg.md; results in results/lowvol_hl_small.md and .json.

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<scratch with m4h/hl_meta.json> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<a copy of the registry> OMP_WAIT_POLICY=PASSIVE flock <heavy lock> \
        python -m lab.experiments.lowvol_hl_small --stage repro|judge
    ... python -m lab.experiments.lowvol_hl_small --report      results/lowvol_hl_small.md and .json again

  repro   m4_bagged's step 1 on the frozen panel, then its clean panel by hash, reg7n refit on it and on the three
          panels with missing rows: m4_hl_small's stored late series and Sharpes, or a stop
  judge   the leak check on the score (a stop), the in-sample Sharpe into the registry copy, then the one rule: minus
          vol28 in place of the model's score, everything else m4_hl_small's, one close late, and the four conditions
Nothing from 2026-07-01 is read; no book is built, changed or switched on.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import metrics
from . import director_common as dc
from . import m4_bagged as mb
from . import m4_step2 as s2
from . import m4h

NAME = "lowvol_hl_small"
PREREG = "results/lowvol_hl_small_prereg.md"
ID = "hand:lowvol_hl_small:vol28"
BOOK, VENUE = "m4_hl_small", "hyperliquid"
WINDOW = 28
MIN_SHARPE, FLAT, LINE, MAX_UNDER = 1.23, 20, 200.0, 30        # the four conditions
TOL = 1e-9
VOL_TOL = 1e-6                                # the rebuilt vol28 against the panel's, relative


# ---------------------------------------------------------------- the score

def vol_score(P: pl.DataFrame, gone: pl.DataFrame | None = None) -> pl.DataFrame:
    """(day, symbol, s): minus xs_daily's vol28 rebuilt from the daily variances rv. gone: coin days (day, symbol)
    whose row is missing; the mean is then over the last 28 rows still there and the day itself keeps the day
    before's."""
    k = P.select("day", "symbol", "rv").sort("symbol", "day")
    h = k.filter(pl.col("rv").is_not_null())
    if gone is not None:
        h = h.join(gone.select("day", "symbol"), on=["day", "symbol"], how="anti").sort("symbol", "day")
    h = h.select("day", "symbol", s=-pl.col("rv").rolling_mean(WINDOW).over("symbol").sqrt())
    out = k.select("day", "symbol").join(h, on=["day", "symbol"], how="left").sort("symbol", "day")
    return out if gone is None else out.with_columns(pl.col("s").forward_fill().over("symbol"))


def score_rows(p: pl.DataFrame) -> pl.DataFrame:
    """vol_score as lab.leak takes it: rows known at the end of their day."""
    return (vol_score(p).drop_nulls("s").filter(pl.col("s").is_not_nan())
            .select("symbol", "s", known_us=pl.col("day") + m4h.DAY_US))


def leak_check(P: pl.DataFrame, n_cuts: int = 3) -> dict:
    from .. import leak
    p = P.select("day", "symbol", "rv", known_us=pl.col("day") + m4h.DAY_US)
    return leak.check(score_rows, p, n_cuts=n_cuts, name=NAME)


def on_cells(X: dict, s: pl.DataFrame) -> np.ndarray:
    """The score on the books' calendar and columns, exactly where the model has one."""
    m = m4h.panel_matrix(s, X["days"], X["syms"], "s")
    ok = np.isfinite(X["score"])
    if not np.isfinite(m[ok]).all():
        raise ValueError(f"{int((~np.isfinite(m[ok])).sum())} coin days have a model score and no volatility")
    return np.where(ok, m, np.nan)


# ---------------------------------------------------------------- the numbers

def longest_under(x: np.ndarray, start: float, line: float) -> int:
    """The most days in a row an account of start is worth under line after the day's return."""
    best = run = 0
    for v in start * np.cumprod(1 + np.asarray(x, dtype=float)):
        run = run + 1 if v < line else 0
        best = max(best, run)
    return best


def year_returns(x: np.ndarray, days: np.ndarray) -> dict[str, float]:
    yr = dc.years_of(days)
    return {str(y): float(np.prod(1 + x[yr == y]) - 1) for y in s2.YEARS if (yr == y).any()}


def rule(sharpe: float, mean20: float, years: dict[str, float], under: int) -> dict[str, dict]:
    """The four conditions: {id: {"ok", "value"}}."""
    return {"late": {"ok": bool(sharpe >= MIN_SHARPE), "value": sharpe},
            "at20": {"ok": bool(mean20 > 0), "value": mean20},
            "years": {"ok": len(years) == len(s2.YEARS) and all(v > 0 for v in years.values()), "value": years},
            "account": {"ok": bool(under <= MAX_UNDER), "value": under}}


def after_btc(x: np.ndarray, btc: np.ndarray) -> dict:
    """x on BTC's return of the same holding days: the beta, the intercept a year, their standard errors, the Sharpe
    of x less beta times BTC."""
    from .m4_residual import ols, ols_se
    c, r2 = ols(x, btc[:, None])
    se = ols_se(x, btc[:, None])
    return {"beta": float(c[1]), "se_beta": float(se[1]), "alpha_ann": float(c[0] * m4h.YEAR),
            "se_alpha_ann": float(se[0] * m4h.YEAR), "r2": r2, "sharpe": m4h.ann_sharpe(x - c[1] * btc)}


def held_most(X: dict, sides: np.ndarray, n: int = 8) -> dict:
    """The coins held on the most days, long and short, with the share of the days."""
    out = {}
    for name, v in (("long", 1), ("short", -1)):
        c = (sides == v).mean(0)
        out[name] = [[X["syms"][j].removesuffix("USDT"), float(c[j])] for j in np.argsort(-c, kind="stable")[:n]]
    return out


def figures(X: dict, t0: int, t1: int, score: np.ndarray, S: np.ndarray, listed: np.ndarray, pools: dict) -> dict:
    """A score as m4_hl_small's account over the judged days, one close late."""
    Xs, od = {**X, "score": score}, X["days"][t0:t1 + 1]
    e = mb.book_run(Xs, t0, t1, BOOK, S, listed)
    f = mb.book_run(Xs, t0, t1, BOOK, np.full(S.shape, FLAT / 1e4), listed)["ret"]
    x, cap = e["ret"], s2.BOOKS[BOOK]["capital"]
    v = cap * np.cumprod(1 + x)
    return {**s2.stats(x, od), "years": year_returns(x, od), "mean20_ann": float(f.mean() * m4h.YEAR),
            "sharpe20": m4h.ann_sharpe(f), "cagr20": m4h.cagr(f), "under_run": longest_under(x, cap, LINE),
            "under_days": int((v < LINE).sum()), "low_usd": float(v.min()), "end_usd": float(v[-1]),
            "turnover": float(e["tr"].sum(1).mean()), "cost_ann": e["slip"] / e["eq_days"] * m4h.YEAR,
            "funding_ann": float(e["fund"].mean() * m4h.YEAR), "wanted": e["wanted"], "sent": e["sent"],
            "skip_min": e["skip_min"], "btc": after_btc(x, X["R"][t0:t1 + 1, X["syms"].index("BTCUSDT")]),
            "dsr_all": metrics.dsr(x, pools["all"]), "dsr_hand": metrics.dsr(x, pools["hand"]),
            "oos_returns": [round(float(q), 10) for q in x]}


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


def prepare(log=print) -> tuple[pl.DataFrame, dict, dict, dict, dict]:
    """m4_bagged's clean panel, its stamp, reg7n's inputs, the books' matrices, the listings and the era's costs; the
    model's single fits are cached where m4_bagged keeps them."""
    from .xs_daily_leak_fix import listed_of
    Q, st = mb.clean(log)
    D = mb.inputs(Q)
    raw = [mb.cached(f"p{p}_single", lambda p=p: mb.fit_scores(D, mb.drop_rows(D["y"], p))) for p in range(mb.PANELS)]
    tag = "_" + st["sha256"][:12]
    mb.share_single(D, raw[0], tag)
    X = m4h.build(log, Q, tag)
    m4 = [mb.score_matrix(X, D["key"], s) for s in raw]
    if not np.array_equal(m4[0], X["score"], equal_nan=True):
        raise ValueError("the matrices do not hold the clean panel's single fit")
    return Q, st, D, X, {"m4": m4, "listed": listed_of(X)[VENUE], "costs": mb.costs(X)[VENUE]}


def repro(log=print) -> int:
    if mb.repro(log):
        raise SystemExit("m4_bagged's step 1 did not reproduce the stored series")
    old = json.loads((dc.RESULTS / f"{mb.NAME}.json").read_text(encoding="utf-8"))
    want = old["books"][BOOK]["single"]
    _, st, _, X, I = prepare(log)
    o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    runs = [mb.book_run({**X, "score": s}, o0, o1, BOOK, I["costs"], I["listed"])["ret"] for s in I["m4"]]
    y = np.asarray(want["clean"]["oos_returns"], dtype=float)
    d = float(np.max(np.abs(runs[0] - y))) if len(y) == len(runs[0]) else None
    ds = [abs(m4h.ann_sharpe(x) - w) for x, w in zip(runs, want["late"])]
    out = {"frozen": mb.load("repro"), "panel": st["sha256"], "panel_ok": st["sha256"] == old["panel"]["sha256"],
           "days": len(y), "max_diff": d, "sharpes": [m4h.ann_sharpe(x) for x in runs], "sharpe_diff": max(ds)}
    out["ok"] = out["panel_ok"] and d is not None and d <= TOL and max(ds) <= TOL
    dump("repro", out)
    log(f"reproduced: {out['ok']}, panel {st['sha256'][:12]}, largest daily difference {d}, Sharpes {out['sharpes']}")
    return 0 if out["ok"] else 1


def judge(log=print) -> int:
    rp = load("repro")
    if not rp["ok"]:
        raise SystemExit("the stored m4_hl_small series was not reproduced")
    Q, st, D, X, I = prepare(log)
    lk = leak_check(Q)
    s = vol_score(Q)
    c = Q.select("day", "symbol", "vol28", "eligible").join(s, on=["day", "symbol"], how="left").filter("eligible")
    off = float((c["s"] + c["vol28"]).abs().max() / c["vol28"].min()) if c["s"].null_count() == 0 else None
    log(f"leak check {lk['ok']} ({lk['runs']} runs), vol28 rebuilt within {off}")
    if not lk["ok"] or off is None or off > VOL_TOL:
        dump("stopped", {"leak": lk, "vol28_diff": off})
        raise SystemExit("the score leaks or is not the panel's vol28")
    score = on_cells(X, s)
    S, L = I["costs"], I["listed"]
    i0, i1 = m4h.window_rows(X["days"], m4h.IS_FROM, m4h.IS_TO)
    o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    od = X["days"][o0:o1 + 1]

    # In sample first, into the registry before any judged number.
    ins = m4h.ann_sharpe(mb.book_run({**X, "score": score}, i0, i1, BOOK, S, None, hl=False)["ret"])
    new = metrics.register([{"id": ID, "family": "hand", "n": 1, "sharpe": ins, "source": PREREG}])
    pools = {f: metrics.trial_pool(None if f == "all" else f) for f in ("all", "hand")}
    log(f"in sample {ins:.2f}; {len(new)} new rows in the registry copy; pool {pools['all']['n_trials']:,}")

    r, m = (figures(X, o0, o1, z, S, L, pools) for z in (score, I["m4"][0]))
    rules = rule(r["sharpe"], r["mean20_ann"], r["years"], r["under_run"])

    def sides(z: np.ndarray) -> np.ndarray:
        return mb.held_sides({**X, "score": z}, o0, o1, S, L, True)
    miss = [sides(score)] + [sides(on_cells(X, vol_score(Q, D["key"].filter(pl.Series(mb.drop_rows(D["y"], p))))))
                             for p in range(1, mb.PANELS)]
    model = [sides(z) for z in I["m4"]]
    ov = [mb.overlap(miss[0], z) for z in model]
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st,
           "repro": rp, "leak": {k: lk[k] for k in ("ok", "runs", "cuts")}, "vol28_diff": off,
           "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])), "days": len(od), "in_sample": ins,
           "pool": {f: {"n_trials": q["n_trials"], "sr0_annual": q["sr0_annual"]} for f, q in pools.items()},
           "new_rows": len(new), "rule": rules, "verdict": "pass" if all(v["ok"] for v in rules.values()) else "fail",
           "lowvol": r, "m4": m,
           "overlap_m4": [{"median": float(np.median(o)), "mean": float(o.mean()), "p10": float(np.percentile(o, 10))}
                          for o in ov],
           "opposite": float(np.mean([((miss[0] * z) == -1).sum(1).mean() for z in model])),
           "kept": {"lowvol": mb.pair_overlap(miss), "m4": mb.pair_overlap(model)},
           "held_most": held_most(X, miss[0]),
           "corr_m4": float(np.corrcoef(r["oos_returns"], m["oos_returns"])[0, 1])}
    dump("latest", out)
    write(out)
    log(f"done: {out['verdict']}")
    return 0


# ---------------------------------------------------------------- the results file

HEAD = """# A plain low volatility rule in place of the M4 model on Hyperliquid (lowvol_hl_small)

Pre-registered in `results/lowvol_hl_small_prereg.md` (committed first). Code: `lab.experiments.lowvol_hl_small`, tests
`tests/test_lowvol_hl_small.py`. The tables below the marker are generated."""


def write(o: dict) -> None:
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float) + "\n", encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)


def markdown(o: dict) -> str:
    rp, r, m, c = o["repro"], o["lowvol"], o["m4"], o["rule"]
    yr = lambda v, f: " / ".join(format(x, f) for x in v.values())          # noqa: E731
    yes = lambda k: "yes" if c[k]["ok"] else "no"                           # noqa: E731
    lines = [f"Generated {o['generated']}. Judged days {o['first']} to {o['last']} ({o['days']}), one close late, 230 "
             f"USD at the start. Clean panel {o['panel']['sha256'][:12]}, last day {o['panel']['last']}. Verdict: "
             f"**{o['verdict']}**.", "",
             f"Reproduction: the frozen panel's four stored series, the clean panel's hash and m4_hl_small's stored late "
             f"series on it (largest daily difference {rp['max_diff']:.1e}); the four late Sharpes within "
             f"{rp['sharpe_diff']:.1e}. Leak check on the score: {o['leak']['runs']} runs at {', '.join(o['leak']['cuts'])}, "
             f"no leak; the rebuilt vol28 equals the panel's within {o['vol28_diff']:.1e}.", "", "## The rule", "",
             "| condition | value | bar | holds |", "|---|---|---|---|",
             f"| late Sharpe, era's costs | {c['late']['value']:.2f} | at least {MIN_SHARPE} | {yes('late')} |",
             f"| mean return a year at {FLAT} bps a side | {c['at20']['value']:.1%} | above 0 | {yes('at20')} |",
             f"| return 2024 / 2025 / 2026 to June 28 | {yr(c['years']['value'], '.1%')} | each above 0 | {yes('years')} |",
             f"| longest run of days under {LINE:.0f} USD | {c['account']['value']} | at most {MAX_UNDER} | "
             f"{yes('account')} |", "", "## Beside it, judging nothing", "",
             "| | low vol | single M4, same panel |", "|---|---|---|"]
    rows = [("late Sharpe", lambda x: f"{x['sharpe']:.2f}"),
            ("Sharpe 2024 / 2025 / 2026", lambda x: yr(x["by_year"], ".2f")),
            ("return 2024 / 2025 / 2026", lambda x: yr(x["years"], ".1%")),
            ("a year, era's costs", lambda x: f"{x['cagr']:.1%}"),
            (f"a year / Sharpe at {FLAT} bps", lambda x: f"{x['cagr20']:.1%} / {x['sharpe20']:.2f}"),
            ("worst drawdown", lambda x: f"{x['max_dd']:.1%}"),
            ("account lowest / at the end, USD", lambda x: f"{x['low_usd']:.0f} / {x['end_usd']:.0f}"),
            ("days under 200 USD, in all / in a row", lambda x: f"{x['under_days']} / {x['under_run']}"),
            ("turnover a day", lambda x: f"{x['turnover']:.3f}"),
            ("fees and spread a year", lambda x: f"{x['cost_ann']:.1%}"),
            ("funding a year (plus is paid)", lambda x: f"{x['funding_ann']:+.1%}"),
            ("entries wanted / sent / under the minimum", lambda x: f"{x['wanted']:,} / {x['sent']:,} / {x['skip_min']:,}"),
            ("beta to BTC (standard error)", lambda x: f"{x['btc']['beta']:+.3f} ({x['btc']['se_beta']:.3f})"),
            ("left after BTC a year (standard error)",
             lambda x: f"{x['btc']['alpha_ann']:.1%} ({x['btc']['se_alpha_ann']:.1%})"),
            ("Sharpe after BTC", lambda x: f"{x['btc']['sharpe']:.2f}"),
            ("DSR, all / hand (bar 0.95)", lambda x: f"{x['dsr_all']:.3f} / {x['dsr_hand']:.3f}")]
    lines += [f"| {t} | {f(r)} | {f(m)} |" for t, f in rows]
    p, k = o["pool"], o["kept"]
    lines += ["", f"In sample (2022 to 2023, all coins, Binance's funding, late) the low vol rule makes {o['in_sample']:.2f}. "
              f"R5: {p['all']['n_trials']:,} trials, noise bar {p['all']['sr0_annual']:.2f} a year; {o['new_rows']} row "
              f"added by this run. The two daily series correlate {o['corr_m4']:.2f}.", "", "## Names (ideal accounts)", "",
              "| overlap of the 20 names, same side | median | mean | 10th percentile |", "|---|---|---|---|"]
    lines += [f"| low vol against M4's panel {i} | {v['median']:.0f} | {v['mean']:.1f} | {v['p10']:.0f} |"
              for i, v in enumerate(o["overlap_m4"])]
    lines += [f"| {t}, 0.1 % of the rows missing, panel against panel | {v['median']:.0f} | {v['mean']:.1f} | "
              f"{v['p10']:.0f} |" for t, v in (("low vol", k["lowvol"]), ("M4", k["m4"]))]
    lines += ["", f"Held on opposite sides by both: {o['opposite']:.1f} names a day on average."]
    lines += [f"Most held {side}: " + ", ".join(f"{n} {v:.0%}" for n, v in o["held_most"][side]) + " of the days."
              for side in ("long", "short")]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--report" in argv:
        write(load("latest"))
        return 0
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    return {"repro": repro, "judge": judge}[argv[argv.index("--stage") + 1]](log)


if __name__ == "__main__":
    raise SystemExit(main())
