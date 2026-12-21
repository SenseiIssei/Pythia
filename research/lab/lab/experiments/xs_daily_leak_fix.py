"""T1's red line in xs_daily.build_panel fixed; M4S2, FCS2 and PNS2B restated on the clean panel
(results/xs_daily_leak_fix_first_prereg.md, the text the run followed; a second
attempt's text is results/xs_daily_leak_fix_prereg.md).

    PYTHIA_CACHE=<a folder with lab-cache's files> PYTHIA_AGENT_OUT=<a copy of lab-cache's m4h/> PYTHIA_REPORTS=<scratch> \
        PYTHIA_TRIALS_REGISTRY=<registry> OMP_WAIT_POLICY=PASSIVE flock <heavy lock> \
        python -m lab.experiments.xs_daily_leak_fix [--only panel|pns2b|m4s2|fcs2|compare]
    ... python -m lab.experiments.xs_daily_leak_fix --report     results/xs_daily_leak_fix.md again from the report

The cause: an older segment of a ticker is named X~j only once a later listing exists, and build_panel took the perp's
base and BTC's rows from that name; both come from the ticker now (xs_daily.perp_join, build_panel). The clean panel is
M4L's frozen cut with the fixed join on its older segments' rows (clean_panel), built once and stamped; then, in this
order, PNS2B (its point in time panel is the clean one, its checks on the frozen panel against the stored M4S2 and FCS2
series), M4S2 (its band check on the frozen panel, where M4L's stored series come from) and FCS2 run their own main()
on it with --no-register: the trials are the registered ones, 0 new. The old records are kept in
results/xs_daily_leak_fix_old.json before the first rewrite; the result compares them with the restated ones (late,
on time, DSR over today's pool, PBO, the band at BAND_DAYS, the step 2 verdict). Nothing a live bot, a wallet or the engine reads
changes; no paper book is touched.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl

from .. import metrics
from ..leak.checks import patched
from . import director_common as dc
from . import m4h

NAME = "xs_daily_leak_fix"
PREREG = "results/xs_daily_leak_fix_first_prereg.md"
STUDIES = ("perps_neutral_step2b", "m4_step2", "funding_carry_step2")     # the order they run in
BAND_DAYS = 90
OLD = "xs_daily_leak_fix_old.json"                                        # the records before the restatement
PERP_COLS = ("base", "perp", "perp_qv", "fund1", "fund7", "fund_hold", "perp_adv28", "oi_chg1", "oi_chg7", "ls_top",
             "basis", "perp_share")
ROWS = (("m4_step2", "m4_perps"), ("m4_step2", "m4_hl_small"), ("m4_step2", "perps_neutral"),
        ("perps_neutral_step2b", "perps_neutral"), ("funding_carry_step2", "funding_carry"))


def clean_panel(P: pl.DataFrame, pf: pl.DataFrame) -> pl.DataFrame:
    """P with xs_daily's fixed perp join on its older segments' rows (X~j); the rest as it is. What the fixed builder
    makes of the same rows: BTC has one segment on disk, eligibility and dispersion do not read the perp."""
    from . import xs_daily as xs
    old = pl.col("symbol").str.contains("~", literal=True)
    A, B = P.filter(~old), P.filter(old)
    B = xs.perp_join(B.drop(*[c for c in PERP_COLS if c in B.columns]), pf)
    return pl.concat([A, B.select(A.columns)], how="vertical_relaxed").sort(["day", "symbol"])


def changed(P: pl.DataFrame, Q: pl.DataFrame) -> list[dict]:
    """Per older segment: its rows and eligible days that have a perp in Q and none in P, all and in the holdout."""
    from . import xs_daily as xs
    a = P.filter(pl.col("perp").is_null()).select("day", "symbol", "eligible")
    q = Q.filter(pl.col("perp").is_not_null()).select("day", "symbol", "perp")
    j = a.join(q, on=["day", "symbol"], how="inner")
    g = (j.group_by("symbol").agg(rows=pl.len(), eligible=pl.col("eligible").sum(),
                                  holdout=(pl.col("eligible") & (pl.col("day") >= xs.HOLDOUT)).sum(),
                                  perp=pl.col("perp").last(), first=pl.col("day").min(), last=pl.col("day").max())
         .sort("eligible", "rows", descending=True))
    return [{**r, "first": dc.day_str(r["first"]), "last": dc.day_str(r["last"])} for r in g.to_dicts()]


def band(x, days: int = BAND_DAYS) -> dict | None:
    """The forward report's bootstrap band of a daily series over `days`: median and the 5 and 95 % edges, %."""
    from ..paper import forward_report as fr
    b = fr.bootstrap_band(np.asarray(x if x is not None else [], dtype=float), days)
    return None if b is None else {k: b[k] for k in ("median_pct", "low_pct", "high_pct")}


def m4_band_series(X: dict, listed: dict) -> dict[str, np.ndarray]:
    """Both M4 books on time at the band's costs, as m4_step2.band_check rebuilds M4L's series."""
    o0, o1 = m4h.window_rows(X["days"], m4h.OOS_FROM, m4h.OOS_TO)
    nan = np.full(X["R"].shape, np.nan)
    out = {}
    for b in ("m4_perps", "m4_hl_small"):
        c = m4h.SERIES[b]
        X["F"], X["F2"] = (X["F_hl"] if c["venue"] == "hyperliquid" else nan), nan
        out[b] = m4h.simulate(X, o0, o1, 10, 1, c["capital"], c["fee"], "base", listed[c["venue"]])["ret"]
    X["F"], X["F2"] = nan, nan
    return out


def listed_of(X: dict) -> dict:
    from . import daytrade_dt1 as dt
    kf = dt.kf_listings()
    return {"hyperliquid": X["listed"],
            "kraken_futures": m4h.listed_matrix(X["days"], X["perp"], {s: (f, None) for s, f in kf.items()})}


def verdict(r: dict | None) -> str | None:
    """Step 2's verdict of a book row: "pass" when every condition holds, else the failing ones."""
    if not r:
        return None
    bad = [k for k, v in (r.get("conditions") or {}).items() if not v["ok"]]
    return "pass" if not bad else "fail: " + ", ".join(bad)


def book_cmp(old: dict | None, new: dict | None, pool: dict, old_band, new_band) -> dict:
    """Old against new for one book: late and on time Sharpe, DSR (stored, and the old over today's pool), PBO, the
    band at BAND_DAYS, the verdict and whether the verdict or the band moved."""
    def one(r: dict | None, bx) -> dict | None:
        if not r:
            return None
        return {"late": r["late"]["sharpe"], "era": r["era"]["sharpe"], "dsr_all": r.get("dsr_all"),
                "dsr_today": metrics.dsr(np.asarray(r.get("oos_returns") or [], dtype=float), pool),
                "pool_all": r.get("pool_all"), "pbo": (r.get("pbo") or {}).get("value"), "verdict": verdict(r),
                "band": band(bx), "band_sharpe": None if bx is None else dc.sharpe(np.asarray(bx, dtype=float))}
    o, n = one(old, old_band), one(new, new_band)
    moved = None
    if o and n and o["band"] and n["band"]:
        ob, nb = o["band"], n["band"]
        moved = bool(nb["median_pct"] < ob["low_pct"] or nb["median_pct"] > ob["high_pct"])
    return {"old": o, "new": n, "verdict_moved": None if not (o and n) else o["verdict"] != n["verdict"],
            "band_median_outside_old": moved}


# ---------------------------------------------------------------- the run

def rep_dir():
    from .. import report
    return report.REPORTS / NAME


def keep_old() -> dict:
    """The records as results/ held them before the first rewrite, kept once in results/OLD (a rerun compares with
    them; step2_route_memo's test reads its 2026-12-14 inputs there)."""
    f = dc.RESULTS / OLD
    if not f.exists():
        f.write_text(json.dumps({s: json.loads((dc.RESULTS / f"{s}.json").read_text(encoding="utf-8"))
                                 for s in STUDIES}, indent=1), encoding="utf-8")
    return json.loads(f.read_text(encoding="utf-8"))


def load_clean(log=print) -> tuple[pl.DataFrame, dict, pl.DataFrame, dict]:
    """(frozen panel, its stamp, clean panel, its stamp); the clean one built once and kept in <reports>/NAME/."""
    from . import xs_daily as xs
    P, st = m4h.frozen_panel(log=log)
    f, sf = rep_dir() / "clean_panel.parquet", rep_dir() / "clean_panel.json"
    if f.exists() and sf.exists():
        Q, qs = pl.read_parquet(f), json.loads(sf.read_text(encoding="utf-8"))
        if m4h.panel_hash(Q) != qs["sha256"]:
            raise ValueError(f"{f} does not match its stamp")
        return P, st, Q, qs
    Q = clean_panel(P, xs.perp_daily())
    qs = {**st, "sha256": m4h.panel_hash(Q), "clean_of": st["sha256"], "fix": PREREG, "segments": changed(P, Q),
          "frozen": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    rep_dir().mkdir(parents=True, exist_ok=True)
    Q.write_parquet(f)
    sf.write_text(json.dumps(qs, indent=1, default=str), encoding="utf-8")
    log(f"clean panel {qs['sha256'][:12]} of {st['sha256'][:12]}: " +
        ", ".join(f"{r['symbol']} {r['eligible']}" for r in qs["segments"]))
    return P, st, Q, qs


def run_pns2b(P, st, Q, qs, log=print) -> int:
    from . import perps_neutral_step2b as pnb
    from . import xs_daily_pit as xp
    with patched(m4h, frozen_panel=lambda out=None, log=print: (P, st)), \
            patched(pnb, pit_of=lambda P_: (Q, xp.restored(P_, Q))):
        return pnb.main(["--no-register"])


def share_scores(qs: dict) -> None:
    """PNS2B's refits on the clean panel (tag _pit_<hash>) are M4S2's (tag _<hash>): the same panel and folds."""
    from .. import report
    h = qs["sha256"][:12]
    pairs = [(m4h.CACHE / f"reg7n_scores_pit_{h}.parquet", m4h.CACHE / f"reg7n_scores_{h}.parquet")]
    pairs += [(report.REPORTS / "m4_step2" / f"reg{k}n_scores_pit_{h}.parquet",
               report.REPORTS / "m4_step2" / f"reg{k}n_scores_{h}.parquet") for k in (3, 5)]
    for a, b in pairs:
        if a.exists() and not b.exists():
            shutil.copy(a, b)


def run_m4s2(P, st, Q, qs, log=print) -> int:
    from . import m4_step2 as s2
    share_scores(qs)
    X0 = m4h.build(log, P, "_" + st["sha256"][:12])
    check = s2.band_check(X0, listed_of(X0))
    del X0
    log("band check on the frozen panel: " + ", ".join(f"{b} {v['max_diff']}" for b, v in check.items()))
    with patched(m4h, frozen_panel=lambda out=None, log=print: (Q, qs)), \
            patched(s2, band_check=lambda X, listed, out=None: check):
        return s2.main(["--no-register"])


def run_fcs2(P, st, Q, qs, log=print) -> int:
    from . import funding_carry_step2 as fcs2
    with patched(m4h, frozen_panel=lambda out=None, log=print: (Q, qs)):
        return fcs2.main(["--no-register"])


def compare(P, st, Q, qs, old: dict, log=print) -> dict:
    """Old against new per book row, the M4 bands rebuilt on both panels (M4L's stored ones are the frozen panel's)."""
    new = {s: json.loads((dc.RESULTS / f"{s}.json").read_text(encoding="utf-8")) for s in STUDIES}
    pool = metrics.trial_pool()
    X0 = m4h.build(log, P, "_" + st["sha256"][:12])
    b0 = m4_band_series(X0, listed_of(X0))
    del X0
    X1 = m4h.build(log, Q, "_" + qs["sha256"][:12])
    b1 = m4_band_series(X1, listed_of(X1))
    del X1
    bands = {"m4_perps": (b0["m4_perps"], b1["m4_perps"]), "m4_hl_small": (b0["m4_hl_small"], b1["m4_hl_small"])}
    rows = {}
    for s, b in ROWS:
        if s in ("funding_carry_step2", "perps_neutral_step2b"):
            ob, nb = ((j.get("band") or {}).get("returns") for j in (old[s], new[s]))
        else:
            ob, nb = bands.get(b, (None, None))
        rows[f"{s}:{b}"] = {"study": s, "book": b, **book_cmp(old[s]["books"].get(b), new[s]["books"].get(b), pool,
                                                                ob, nb)}
    return {"rows": rows, "pool": {"n_trials": pool["n_trials"], "sr0_annual": pool["sr0_annual"]},
            "panels": {s: {"old": old[s].get("panel"), "new": new[s].get("panel")} for s in STUDIES}}


def t1_now() -> dict:
    """T1's builder check on the server's raw rows (lab.leak.checks.xs_builder), as the weekly job runs it."""
    from .. import leak
    from ..leak import checks
    r = checks.xs_builder()
    return {"ok": r["ok"], "why": leak.reason(r), "runs": r.get("runs"), "cuts": r.get("cuts")}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rep = rep_dir()
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads((rep / "latest.json").read_text(encoding="utf-8"))), HEAD)
        return 0
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    rep.mkdir(parents=True, exist_ok=True)
    old = keep_old()
    P, st, Q, qs = load_clean(log)
    steps = {"pns2b": run_pns2b, "m4s2": run_m4s2, "fcs2": run_fcs2}
    for k, fn in steps.items():
        if only in (None, k):
            rc = fn(P, st, Q, qs, log)
            log(f"{k}: exit {rc}")
            if rc:
                return rc
    if only not in (None, "compare"):
        return 0
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
           "frozen": {k: st.get(k) for k in ("sha256", "built", "cut", "rows")},
           "clean": {k: qs.get(k) for k in ("sha256", "segments")}, "t1": t1_now(),
           **compare(P, st, Q, qs, old, log)}
    (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(out), HEAD)
    log("done")
    return 0


# ---------------------------------------------------------------- the results file

HEAD = """# T1's red line in xs_daily.build_panel fixed, M4S2, FCS2 and PNS2B restated on the clean panel

Pre-registered in `results/xs_daily_leak_fix_first_prereg.md` (3359dda, committed first). Code:
`lab.experiments.xs_daily` (the fix), `lab.experiments.xs_daily_leak_fix` (the restatement), tests `tests/test_leak.py`
and `tests/test_xs_daily_leak_fix.py`. The tables below the marker are generated.
"""

LABEL = {"m4_step2": "M4S2", "perps_neutral_step2b": "PNS2B", "funding_carry_step2": "FCS2"}


def _n(v, f: str = ".2f") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else format(v, f)


def _band(b: dict | None) -> str:
    return "n/a" if not b else f"{b['median_pct']:+.1f} % ({b['low_pct']:+.1f} to {b['high_pct']:+.1f})"


def markdown(o: dict) -> str:
    fz, cl = o["frozen"], o["clean"]
    md = [f"Generated {o['generated']}. M4L's frozen panel {(fz.get('sha256') or '')[:12]} (built {fz.get('built')}, "
          f"cut {fz.get('cut')}); the clean panel {(cl.get('sha256') or '')[:12]} is it with the fixed perp join. "
          f"DSR over today's pool: {o['pool']['n_trials']:,} trials, noise bar {o['pool']['sr0_annual']:.2f} a year.",
          "", f"T1 on the server's raw rows (`lab.leak.checks.xs_builder`): **{'green' if o['t1']['ok'] else 'red'}**, "
          f"{o['t1']['why']}.", "", "## Rows that got their perp", "",
          "| segment | perp | rows | eligible days | in the holdout | first | last |", "|---|---|---|---|---|---|---|"]
    for r in cl.get("segments") or []:
        md.append(f"| {r['symbol']} | {r['perp']} | {r['rows']} | {r['eligible']} | {r['holdout']} | {r['first']} | "
                  f"{r['last']} |")
    md += ["", f"## Old against new (band: on time at the band's costs, {BAND_DAYS} days, median and 5 to 95 %)", "",
           "| record | book | late | on time | DSR (stored) | DSR today | PBO | band | band Sharpe | step 2 | "
           "verdict moved | band median outside the old band |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in o["rows"].values():
        for k in ("old", "new"):
            x = r[k]
            if not x:
                continue
            md.append(f"| {LABEL[r['study']]} {k} | {r['book']} | {_n(x['late'])} | {_n(x['era'])} | "
                      f"{_n(x['dsr_all'], '.4f')} | {_n(x['dsr_today'], '.4f')} | {_n(x['pbo'])} | {_band(x['band'])} | "
                      f"{_n(x['band_sharpe'])} | {x['verdict']} | "
                      f"{'' if k == 'old' else ('yes' if r['verdict_moved'] else 'no')} | "
                      f"{'' if k == 'old' else {True: 'yes', False: 'no', None: 'n/a'}[r['band_median_outside_old']]} |")
    return "\n".join(md) + "\n"


if __name__ == "__main__":
    sys.exit(main())
