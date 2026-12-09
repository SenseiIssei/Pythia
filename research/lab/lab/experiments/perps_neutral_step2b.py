"""PNS2B: perps_neutral's step 2 record brought up to date with FCS2 and the point in time panel, and its band.

Pre-registered in results/perps_neutral_step2b_prereg.md; results in results/perps_neutral_step2b.md and
results/perps_neutral_step2b.json (the tested daily series, which lab.ops.ladder deflates again over every day's
registry in place of M4S2's, and the band series lab.paper.forward_report reads).

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_AGENT_OUT=<a copy of lab-cache's cache/ and m4h/> PYTHIA_REPORTS=<reports> \
        PYTHIA_TRIALS_REGISTRY=<registry> flock <heavy lock> python -m lab.experiments.perps_neutral_step2b [--no-register]
    ... python -m lab.experiments.perps_neutral_step2b --report     results again from the report

M4S2's rule unchanged (ERC monthly over M4, carry F7 and low vol on Kraken's coins, m4_step2.pn_legs and
pn_candidates), on better inputs: xs_daily_pit's point in time panel (the frozen panel with the perps of a coin's older
segment restored, reg7n refit on it) for M4 and Carry, Kraken's own funding where the lab holds a full holding day of
it for both (FCS2's kraken_fund), Binance's elsewhere and for LowVol (the sweep panel). First the checks: the panel
restores xs_daily_pit's five segments, and on the frozen panel m4_perps' and funding_carry's late cases equal their
stored series (M4S2, FCS2), or the run stops. Then the 26 trials go into R5's registry with their in-sample Sharpes
(perps_neutral from 2022-03-01 to 2023-12-31, the Binance universe) before any number of the judged days (return
days 2024-01-02 to 2026-06-29): one close late and on time at the costs of their era, DSR of the late case over R5
and the hand family, PBO the highest of reg7n's 18 books and perps_neutral's six (both on the point in time panel),
the band (on time, 10 bps, Binance's funding, as the paper book books it) and the DSR bar's arithmetic. Nothing from
2026-07-01 is read; nothing here changes a book, a gate, the engine or a wallet.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone

import numpy as np
import polars as pl
from scipy import optimize, stats

from .. import metrics
from . import director_common as dc
from . import funding_carry_step2 as fcs2
from . import m4_step2 as s2
from . import m4h

NAME = "perps_neutral_step2b"
PREREG = "results/perps_neutral_step2b_prereg.md"
STUDY = "PNS2B"
IS_FROM, IS_TO, PN_IS_FROM = m4h.IS_FROM, m4h.IS_TO, s2.PN_IS_FROM
OOS_FROM, OOS_TO, CUT = m4h.OOS_FROM, m4h.OOS_TO, m4h.CUT
YEARS = m4h.YEARS_OOS
DAY_US = m4h.DAY_US
BAND_COST = 0.0010                                  # the paper book's model cost (lab.paper.perps_neutral, pc.JUDGED)
# xs_daily_pit's restored segments: eligible days that get their perp back (results/xs_daily_pit.md)
PIT_SEGMENTS = {"CVCUSDT~0": 729, "LUNAUSDT~0": 465, "BNXUSDT~0": 301, "FTTUSDT~0": 214, "STRAXUSDT~0": 161}
Z95 = float(stats.norm.ppf(0.95))
RULE = ("ERC monthly over M4 (m4_perps' rule, reg7n refit on the point in time panel), carry F7 (10/10 of the 100 most "
        "liquid, three 3-day tranches) and low vol (vol 60d, top 50, beta-neutral, weekly), each on Kraken's coins, "
        "Kraken's funding where the lab holds it for M4 and carry, book reweights 10 bps")
CONDS = s2.CONDS


def trial(id_: str, sharpe: float) -> dict:
    return {"id": id_, "family": "hand", "n": 1, "sharpe": float(sharpe), "source": PREREG}


# ---------------------------------------------------------------- the checks

def pit_of(P: pl.DataFrame) -> tuple[pl.DataFrame, list[dict]]:
    """xs_daily_pit's point in time panel of P: the segments' first days from the raw hourly files of the tickers
    with an older segment (only those rows change), the perps from xs_daily.perp_daily. Returns it and what it
    restored (xs_daily_pit.restored)."""
    from . import xs_daily as xs
    from . import xs_daily_pit as xp
    tickers = sorted({s.split("~")[0] for s in P["symbol"].unique().to_list() if "~" in s})
    seen = [(t, int(g["open_time_us"][0]) // DAY_US * DAY_US) for t in tickers for g in xs.hourly_segments(t)]
    Q = xp.pit_panel(P, xp.segment_starts(seen), xs.perp_daily())
    return Q, xp.restored(P, Q)


def pit_check(rest: list[dict]) -> dict:
    """The restored segments against xs_daily_pit's: the same symbols with the same eligible days."""
    got = {r["symbol"]: int(r["days"]) for r in rest}
    return {"segments": got, "days": sum(got.values()), "ok": got == PIT_SEGMENTS}


def series_check(x: np.ndarray, stored) -> dict:
    """A rebuilt daily series against a stored one (results json, rounded to 1e-10): the largest difference."""
    y = np.asarray(stored if stored is not None else [], dtype=float)
    x = np.asarray(x, dtype=float)
    if len(x) != len(y) or not len(x):
        return {"days": int(len(x)), "stored": int(len(y)), "max_diff": None, "ok": False}
    d = float(np.max(np.abs(x - y)))
    return {"days": int(len(x)), "stored": int(len(y)), "max_diff": d, "ok": d <= s2.CHECK_TOL}


def stored_books() -> tuple[dict, dict]:
    """(M4S2's books, FCS2's funding_carry) as results/ holds them."""
    m4 = json.loads((dc.RESULTS / "m4_step2.json").read_text(encoding="utf-8"))["books"]
    fc = json.loads((dc.RESULTS / "funding_carry_step2.json").read_text(encoding="utf-8"))["books"]["funding_carry"]
    return m4, fc


def venue_x(X: dict, K: np.ndarray) -> dict:
    """M4's matrices with Kraken's funding where it has the holding day (its Fb, the fallback m4h.simulate books when
    no venue funding is given), Binance's elsewhere."""
    return {**X, "Fb": np.where(np.isfinite(K), K, X["Fb"])}


# ---------------------------------------------------------------- the DSR bar

def dsr_bar(x: np.ndarray, pools: dict) -> dict:
    """Can the series ever reach DSR 0.95? Its per-day Sharpe, skew and kurtosis; per pool (all, hand) the noise bar
    SR0, the Sharpe a year it would need over its own length, and the days of record at its own Sharpe that reach
    0.95 (None when its Sharpe is at or below the bar: more days only lower the DSR); and the days against N = 1."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    s = float(x.mean() / x.std())
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = lambda v: math.sqrt(max(1 - sk * v + (ku - 1) / 4 * v ** 2, 1e-12))     # noqa: E731
    T = len(x)

    def days_for(sr0: float):
        return None if s <= sr0 else int(math.ceil(1 + (Z95 * den(s) / (s - sr0)) ** 2))

    def sharpe_for(sr0: float) -> float:
        f = lambda v: (v - sr0) * math.sqrt(T - 1) / den(v) - Z95                  # noqa: E731
        return float(optimize.brentq(f, sr0, sr0 + 1.0) * math.sqrt(365))
    out = {"days": T, "sharpe": s * math.sqrt(365), "skew": sk, "kurt": ku, "days_n1": days_for(0.0)}
    for f, p in pools.items():
        sr0 = metrics.expected_max_sharpe(p["var"], p["n_trials"])
        out[f] = {"n_trials": p["n_trials"], "sr0_annual": sr0 * math.sqrt(365), "sharpe_needed": sharpe_for(sr0),
                  "days_needed": days_for(sr0)}
    return out


def trials_of(ins: dict[str, float]) -> list[dict]:
    """The 26 trials with their in-sample Sharpes (ids as pre-registered)."""
    out = []
    for k, v in ins.items():
        if k == "band":
            out.append(trial("hand:pns2b:band", v))
        elif k.startswith("pn:") or k.startswith("fa:"):
            out.append(trial(f"hand:pns2b:pbo:{k}", v))
        else:
            out.append(trial(f"hand:pns2b:{k}", v))
    return out


# ---------------------------------------------------------------- the run

def m4_inputs(P: pl.DataFrame, tag: str, kf: dict, log=print) -> dict:
    """M4's matrices on a panel (reg7n cached under tag), Kraken's listing and funding, and the era's cost a side."""
    from . import two_leads_t6b as t6b
    X = m4h.build(log, P, tag)
    days = X["days"]
    Dx, Bx = t6b.depth_matrix(days, [t6b.coin_key(s) for s in X["syms"]], t6b.fill_hours(CUT), s2.DEPTH_USD)
    return {"X": X, "K": fcs2.kraken_fund(days, X["syms"]), "Dx": Dx, "Bx": Bx,
            "listed": m4h.listed_matrix(days, X["perp"], {s: (f, None) for s, f in kf.items()}),
            "S": s2.era_cost(s2.venue_fee(days, "kraken_futures"), Dx, X["slip"])}


def carry_inputs(P: pl.DataFrame, first: dict) -> dict:
    """Carry's matrices on a panel, Kraken's listing and funding, and the era's cost (T5's half-spread without depth)."""
    from . import pit_universe_t5 as t5
    from . import two_leads_t6b as t6b
    F = s2.carry_matrices(P)
    Df, Bf = t6b.depth_matrix(F["days"], [t6b.coin_key(s) for s in F["syms"]], t6b.fill_hours(CUT), s2.DEPTH_USD)
    return {"F": F, "K": fcs2.kraken_fund(F["days"], F["syms"]), "Df": Df, "Bf": Bf,
            "L": s2.coin_listed(F["days"], F["syms"], first),
            "C": s2.era_cost(np.full(len(F["days"]), s2.FEE_KF), Df, t5.half_spread(F["perp_adv28"]))}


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
    from . import daytrade_dt1 as dt
    from . import fam_common as fc
    from . import pit_universe_t5 as t5
    from . import two_leads_t6 as t6
    from . import two_leads_t6b as t6b
    from .. import universe as U
    from .perps_neutral_portfolio import on_calendar

    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
           "oos_from": OOS_FROM, "oos_to": OOS_TO}
    rep.mkdir(parents=True, exist_ok=True)

    def stop(why: str) -> int:
        out["stopped"] = why
        (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        dc.write_results(NAME, markdown(out), HEAD)
        log(why)
        return 1

    # The point in time panel and the checks, before anything else.
    P, st = m4h.frozen_panel(log=log)
    out["panel"] = st
    Q, rest = pit_of(P)
    out["pit"] = {**pit_check(rest), "sha256": m4h.panel_hash(Q)}
    log(f"pit panel {out['pit']['sha256'][:12]}: {out['pit']['segments']}")
    if not out["pit"]["ok"]:
        return stop("the point in time panel does not restore xs_daily_pit's segments")
    kf, first = dt.kf_listings(), s2.kraken_by_coin()
    Pw = dc.cut_panel(fc.load_panel(), CUT)
    vol = U.median_volume(Pw)
    fh = t6b.fill_hours(CUT)
    Dw, Bw = t6b.depth_matrix(Pw.days, [t6b.coin_key(n) for n in Pw.names], fh, s2.DEPTH_USD)
    Cw = s2.era_cost(np.full(Pw.T, s2.FEE_KF), Dw, t5.half_spread(vol))
    Lw = s2.coin_listed(Pw.days, Pw.names, first)
    cal = Pw.days
    jm = (cal >= dc.us(OOS_FROM) + DAY_US) & (cal <= dc.us(OOS_TO) + DAY_US)

    sm, sf = stored_books()
    A, C = m4_inputs(P, "_" + st["sha256"][:12], kf, log), carry_inputs(P, first)
    X, F = A["X"], C["F"]
    i0, _ = m4h.window_rows(X["days"], IS_FROM, IS_TO)
    o0, o1 = m4h.window_rows(X["days"], OOS_FROM, OOS_TO)
    fj = (F["days"] >= dc.us(OOS_FROM)) & (F["days"] <= dc.us(OOS_TO))
    out["check"] = {
        "m4_perps": series_check(s2.m4_run(X, o0, o1, "m4_perps", A["S"], A["listed"], True)["ret"],
                                 sm["m4_perps"]["oos_returns"]),
        "funding_carry": series_check(s2.carry_run(fcs2.venue(F, C["K"]), C["L"], C["C"], True)[0][fj],
                                      sf["oos_returns"])}
    log(f"checks: {out['check']}")
    if not all(v["ok"] for v in out["check"].values()):
        return stop("a component rebuilt on the frozen panel differs from its stored series")
    legs = s2.pn_legs(X, i0, o1, F, Pw, A["S"], C["C"], Cw, A["listed"], (C["L"], Lw), True, on_calendar)
    c, _ = s2.pn_candidates(Pw, legs)
    out["frozen_pn"] = series_check(c["ERC"][jm], sm["perps_neutral"]["oos_returns"])     # information
    log(f"M4S2's perps_neutral on the frozen panel against its stored series: {out['frozen_pn']}")
    del A, C, X, F, legs, c, P

    # The refreshed inputs: the point in time panel, the venue's funding.
    tag = "_pit_" + out["pit"]["sha256"][:12]
    A, C = m4_inputs(Q, tag, kf, log), carry_inputs(Q, first)
    M = s2.family_matrices(Q, tag, log)
    del Q
    X, F = A["X"], C["F"]
    assert np.array_equal(M["days"], X["days"]) and list(M["syms"]) == list(X["syms"])
    Xv, Fv = venue_x(X, A["K"]), fcs2.venue(F, C["K"])
    days = X["days"]
    i0, i1 = m4h.window_rows(days, IS_FROM, IS_TO)
    o0, o1 = m4h.window_rows(days, OOS_FROM, OOS_TO)
    S, Cf = A["S"], C["C"]
    flat_x, flat_f, flat_w = (np.full(X["R"].shape, BAND_COST), np.full(F["R"].shape, BAND_COST),
                              np.full(Cw.shape, BAND_COST))
    log(f"inputs ready; Kraken's funding on {int(np.isfinite(A['K']).sum()):,} M4 and "
        f"{int(np.isfinite(C['K']).sum()):,} carry coin-days")

    # In sample (the Binance universe), every trial's Sharpe, registered before any judged number.
    ins = {}
    Pi = dc.cut_panel(Pw, IS_TO)
    for case in ("late", "era"):
        lg = s2.pn_legs(Xv, i0, i1, t6.cut_matrices(Fv, IS_TO), Pi, S, Cf, Cw, None, None, case == "late", on_calendar)
        cd, common = s2.pn_candidates(Pi, lg)
        m_is = common & (Pi.days >= dc.us(PN_IS_FROM))
        ins[f"perps_neutral:{case}"] = dc.sharpe(cd["ERC"][m_is])
        if case == "late":
            for k in ("M4", "Carry", "LowVol", "EW", "IV"):
                ins[f"pn:{k}"] = dc.sharpe(cd[k][m_is])
    lg = s2.pn_legs(X, i0, i1, t6.cut_matrices(F, IS_TO), Pi, flat_x, flat_f, flat_w, None, None, False, on_calendar)
    cd, common = s2.pn_candidates(Pi, lg)
    ins["band"] = dc.sharpe(cd["ERC"][common & (Pi.days >= dc.us(PN_IS_FROM))])
    Mi = t6.cut_matrices(M, IS_TO)
    r0 = int(np.searchsorted(Mi["days"], dc.us(IS_FROM)))
    for k, x in s2.fa_books(Mi).items():
        ins[f"fa:{k}"] = m4h.ann_sharpe(x[r0:])
    del Mi
    T = trials_of(ins)
    if register:
        metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f, extra=T) for f in ("all", "hand", "small")}
    log(f"{len(T)} trials registered; pool {pools['all']['n_trials']:,}")

    # The judged days.
    fams: dict[str, dict | None] = {}
    fams["fa"] = s2.pbo_of({k: x[i0:o1 + 1] for k, x in s2.fa_books(M).items()})
    del M
    pn = {}
    for case in ("late", "era"):
        for u, (lx, lfw) in (("bin", (None, None)), ("kr", (A["listed"], (C["L"], Lw)))):
            if case == "era" and u == "bin":
                continue
            lg = s2.pn_legs(Xv, i0, o1, Fv, Pw, S, Cf, Cw, lx, lfw, case == "late", on_calendar)
            pn[(case, u)] = s2.pn_candidates(Pw, lg)[0]
    c_late, c_era = pn[("late", "kr")], pn[("era", "kr")]
    spl = {k: np.where(cal <= dc.us(IS_TO), pn[("late", "bin")][k], c_late[k]) for k in c_late}
    win = (cal >= dc.us(PN_IS_FROM)) & (cal <= dc.us(OOS_TO) + DAY_US)
    fams["pn"] = s2.pbo_of({k: x[win] for k, x in spl.items()})
    sh = s2.pn_shares(Xv, o0, o1, Fv, Pw, S, Cf, Cw, A["listed"], C["L"], Lw, A["Dx"], A["Bx"], C["Df"], C["Bf"],
                      Dw, Bw)
    s = np.where(C["L"], F["s_F7"], np.nan)
    fs = fcs2.funding_shares(F, s, C["K"], (F["days"] >= dc.us(OOS_FROM)) & (F["days"] <= dc.us(OOS_TO)))
    row = s2.book_row("perps_neutral", c_late["ERC"][jm], c_era["ERC"][jm], cal[jm], sh, pools)
    row.update({"study": STUDY, "rule": RULE})
    row["era"]["funding"] = fs
    row["era"]["proxy"] = proxy_text(sh, fs)
    row["pbo"] = s2.judged_pbo("perps_neutral", fams)
    row["conditions"] = s2.conditions(row)
    lg = s2.pn_legs(X, i0, o1, F, Pw, flat_x, flat_f, flat_w, A["listed"], (C["L"], Lw), False, on_calendar)
    bx = np.asarray(s2.pn_candidates(Pw, lg)[0]["ERC"][jm], dtype=float)
    out.update({"book": row, "families": fams, "trials": [t["id"] for t in T], "in_sample": ins,
                "pool": {f: {"n_trials": p["n_trials"], "sr0_annual": p["sr0_annual"]} for f, p in pools.items()},
                "bar": dsr_bar(np.asarray(row["oos_returns"]), {f: pools[f] for f in ("all", "hand")}),
                "m4s2": m4s2_of(sm["perps_neutral"]),
                "band": {"book": "perps_neutral", "source": "PNS2B: perps_neutral's paper rule on the point in time "
                         "panel (Kraken's coins, 10 bps, Binance's funding, as the paper book books it)",
                         "period_days": 1, "first": row["first"], "last": row["last"],
                         "max_dd_pct": m4h.max_dd(bx) * 100, "stats": s2.stats(bx, cal[jm]),
                         "panel": {"built": st.get("built"), "sha256": out["pit"]["sha256"]},
                         "returns": [round(float(v), 10) for v in bx]}})
    log(f"late {row['late']['sharpe']:.2f}, era {row['era']['sharpe']:.2f}, DSR {row['dsr_all']:.3f}, "
        f"PBO {row['pbo']['value']}, band {out['band']['stats']['sharpe']:.2f}")
    (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    write_json(out)
    dc.write_results(NAME, markdown(out), HEAD)
    log("done")
    return 0


def m4s2_of(r: dict) -> dict:
    """M4S2's perps_neutral as results/m4_step2.json stored it: both cases, both DSRs, the PBO (to compare)."""
    keep = ("sharpe", "cagr", "max_dd", "by_year")
    return {"late": {k: v for k, v in (r.get("late") or {}).items() if k in keep},
            "era": {k: v for k, v in (r.get("era") or {}).items() if k in keep},
            "dsr_all": r.get("dsr_all"), "dsr_hand": r.get("dsr_hand"), "pbo": (r.get("pbo") or {}).get("value")}


def proxy_text(sh: dict, fs: dict) -> str:
    """M4S2's proxy text and the share of carry's held gross funded at Kraken's rates."""
    yrs = ", ".join(f"{y} {v * 100:.0f} %" for y, v in fs["by_year"].items() if v is not None)
    return (s2.proxy_text(sh, "kraken_futures") + f"; Kraken's own funding on {_pc(fs['share'])} of carry's held gross "
            f"({yrs}) and on M4's coin-days it covers, Binance's on the rest and on low vol")


def write_json(o: dict) -> None:
    """results/perps_neutral_step2b.json: the book in results/m4_step2.json's shape (the ladder's rows read only it),
    the band the forward report reads and the DSR bar."""
    keep = ("book", "study", "family", "venue", "rule", "first", "last", "days", "late", "era", "dsr_all", "dsr_hand",
            "dsr_small", "pool_all", "pool_family", "pbo", "conditions", "oos_returns")
    r = {k: o["book"].get(k) for k in keep}
    fs = (r.get("pbo") or {}).get("families") or {}
    r["pbo"] = {**r["pbo"], "families": {f: v if v is None else {**v, "label": s2.FAMILIES[f].split(":")[0]}
                                         for f, v in fs.items()}}
    d = {"generated": o["generated"], "prereg": PREREG, "panel": (o.get("pit") or {}).get("sha256"),
         "pool": o.get("pool"), "books": {"perps_neutral": r}, "bar": o.get("bar"), "band": o.get("band")}
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(d, indent=1, default=float), encoding="utf-8")


# ---------------------------------------------------------------- the results file

HEAD = """# PNS2B: perps_neutral's step 2 record on the point in time panel and the venue's funding, and its band

Pre-registered in `results/perps_neutral_step2b_prereg.md` (committed first). Code:
`lab.experiments.perps_neutral_step2b`, tests `tests/test_perps_neutral_step2b.py`; the ladder and the forward report
read `results/perps_neutral_step2b.json`. The tables below the marker are generated.
"""


def _pc(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:.1f} %"


def _yrs(x: dict) -> str:
    y = x.get("by_year") or {}
    return " | ".join(f"{y[str(k)]:.2f}" if str(k) in y else "n/a" for k in YEARS)


def _ck(v: dict) -> str:
    return (f"{'matches' if v.get('ok') else 'DIFFERS'} over {v.get('days')} days (largest difference "
            f"{'n/a' if v.get('max_diff') is None else format(v['max_diff'], '.1e')})")


def markdown(o: dict) -> str:
    pan, pit = o.get("panel") or {}, o.get("pit") or {}
    md = [f"Generated {o['generated']}. M4L's frozen panel {(pan.get('sha256') or '')[:12]} (built {pan.get('built')}) "
          f"made point in time ({(pit.get('sha256') or '')[:12]}), cut at {CUT}; judged return days 2024-01-02 to "
          f"2026-06-29 (decision days {OOS_FROM} to {OOS_TO}); in sample {PN_IS_FROM} to {IS_TO} on the Binance "
          "universe; nothing from 2026-07-01 read.", ""]
    if pit:
        md.append(f"Check 1 (the point in time panel restores xs_daily_pit's segments): "
                  f"{'yes' if pit.get('ok') else 'NO'}, " + ", ".join(
                      f"{k} {v}" for k, v in (pit.get("segments") or {}).items()) + f" ({pit.get('days')} days).")
    ck = o.get("check") or {}
    if ck:
        md.append("Check 2 (on the frozen panel against the stored series): " + "; ".join(
            f"{b} late {_ck(v)}" for b, v in ck.items()) + ".")
    if o.get("frozen_pn"):
        md.append(f"Information: M4S2's perps_neutral rebuilt on the frozen panel with today's sweep panel against "
                  f"results/m4_step2.json: {_ck(o['frozen_pn'])}.")
    if o.get("stopped"):
        return "\n".join(md + ["", f"**Stopped**: {o['stopped']}. No trial was registered, no number judged."]) + "\n"
    p, r, m = o["pool"], o["book"], o.get("m4s2") or {}
    md += ["", f"{len(o['trials'])} trials in R5's registry (hand, with their in-sample Sharpes, before any judged "
           f"number); pool {p['all']['n_trials']:,} (hand {p['hand']['n_trials']:,}), noise bar "
           f"{p['all']['sr0_annual']:.2f} a year.", "", "## Step 2, one row per requirement", "",
           "| requirement | result | number |", "|---|---|---|",
           "| leak check passed (T1) | the ladder's | T1's weekly row `perps_neutral lowvol` |"]
    for cid in CONDS:
        md.append(f"| {s2.LABEL[cid]} | {'pass' if r['conditions'][cid]['ok'] else 'fail'} | "
                  f"{cond_text(r, cid).replace('|', '/')} |")
    b = o["band"]["stats"]
    md += ["", "## The cases", "", "| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |", "|---|---|---|---|---|---|---|"]
    for lab, x in (("one close late, era costs, venue's funding (tested)", r["late"]),
                   ("on time, era costs, venue's funding", r["era"]),
                   ("M4S2: one close late, era costs, frozen panel, Binance's funding", m.get("late")),
                   ("M4S2: on time, era costs, frozen panel, Binance's funding", m.get("era")),
                   ("the band: on time, 10 bps, Binance's funding (as the paper book books it)", b)):
        if x and x.get("sharpe") is not None:
            md.append(f"| {lab} | {x['sharpe']:.2f} | {_pc(x['cagr'])} | {_pc(x['max_dd'])} | {_yrs(x)} |")
    md += ["", f"DSR of the late case (higher is better): all {r['dsr_all']:.3f}, hand {r['dsr_hand']:.3f}, small "
           f"{r['dsr_small']:.3f} (M4S2: all {m.get('dsr_all', 0):.3f}, hand {m.get('dsr_hand', 0):.3f}).", "",
           "## Costs and funding (on time)", ""]
    s, f = r["era"]["shares"], r["era"].get("funding") or {}
    md.append(f"T4's depth prices {_pc(s['depth'])} of the judged turnover ({_pc(s['beyond'])} beyond the hour's "
              "depth), the proxy the rest: " + ", ".join(
                  f"{y} {_pc(None if v['depth'] is None else 1 - v['depth'])}" for y, v in s["by_year"].items()) + ".")
    if f:
        md += ["", f"Kraken's own funding stands for {_pc(f['share'])} of carry's held gross over the judged days (" +
               ", ".join(f"{y} {_pc(v)}" for y, v in f["by_year"].items()) + f"); over the {f['covered_days']} days "
               f"Kraken covers (from {f['covered_from']}) carry received {_pc(f['kraken_ann'])} a year on those coins "
               f"at Kraken's rates against {_pc(f['binance_ann'])} at Binance's."]
    md += ["", "## PBO (CSCV, 16 blocks, every split, in sample and judged days together, the point in time panel)", "",
           "| family | PBO | candidates | splits | days | median logit |", "|---|---|---|---|---|---|"]
    for k, v in o["families"].items():
        md.append(f"| {s2.FAMILIES[k]} | " + ("not measured | | | | |" if v is None else
                  f"{v['pbo']:.2f} | {v['n']} | {v['combos']:,} | {v['days']} | {v['median_logit']:.2f} |"))
    md += ["", "## Can it ever pass the DSR bar?", ""] + bar_lines(o["bar"])
    md += ["", "## The band for gate 7", "",
           f"{o['band']['source']}: {len(o['band']['returns'])} days {o['band']['first']} to {o['band']['last']}, "
           f"Sharpe {b['sharpe']:.2f}, CAGR {_pc(b['cagr'])}, worst dip {_pc(b['max_dd'])}. The forward report "
           "bootstraps it when reports/forward/backtest/perps_neutral.json is absent."]
    return "\n".join(md) + "\n"


def bar_lines(br: dict) -> list[str]:
    out = [f"The tested series: {br['days']} days, Sharpe {br['sharpe']:.2f} a year, skew {br['skew']:.2f}, kurtosis "
           f"{br['kurt']:.1f}.", "", "| pool | trials | noise bar a year | Sharpe needed over these days | days at its "
           "own Sharpe |", "|---|---|---|---|---|"]
    for f in ("all", "hand"):
        v = br[f]
        out.append(f"| {f} | {v['n_trials']:,} | {v['sr0_annual']:.2f} | {v['sharpe_needed']:.2f} | "
                   + ("never (its Sharpe is below the bar)" if v["days_needed"] is None else f"{v['days_needed']:,}")
                   + " |")
    n1 = br["days_n1"]
    out += ["", "Against N = 1 (a single pre-registered forward test, no deflation) a record at its Sharpe reaches 0.95 "
            + ("never" if n1 is None else f"after {n1:,} days (about {n1 / 365:.1f} years)") + "."]
    return out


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
    f = r["pbo"]["families"]
    return ("not measured" if c["value"] is None else f"{c['value']:.2f} (the highest of: " + "; ".join(
        f"{s2.FAMILIES[k].split(':')[0]} {v['pbo']:.2f} over {v['n']}" for k, v in f.items() if v) + ")")


if __name__ == "__main__":
    sys.exit(main())
