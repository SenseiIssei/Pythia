"""FCS2: step 2 of the readiness ladder for funding_carry, as it runs on paper, and its backtest band for gate 7.

Pre-registered in results/funding_carry_step2_prereg.md; results in results/funding_carry_step2.md and
results/funding_carry_step2.json (the tested daily series, which lab.ops.ladder deflates again over every day's
registry, and the band series lab.paper.forward_report reads).

    PYTHIA_CACHE=<data>/lab-cache PYTHIA_REPORTS=<reports> PYTHIA_TRIALS_REGISTRY=<registry> \
        flock <heavy lock> python -m lab.experiments.funding_carry_step2 [--no-register]
    ... python -m lab.experiments.funding_carry_step2 --report     results again from the report

The rule unchanged: F7 10/10 of the 100 most liquid perps Kraken Futures lists, three 3-day tranches (M4S2's Carry leg,
m4_step2.carry_run, alone at full capital) on M4L's frozen panel. First the check: the rebuild on Binance's universe
at 10 bps equals funding_carry's own code on the same panel or the run stops. Then the 16 trials go into R5's
registry with their in-sample Sharpes (2020-08-01 to 2023-12-31, the Binance universe) before any number of the
judged days (decision days 2024-01-01 to 2026-06-28): one close late and on time at the costs of their era (Kraken's
5 bps plus T4's 1k depth, T5's half-spread where no depth file) with Kraken's own hourly funding where the lab holds a
full holding day of it, Binance's elsewhere; DSR of the late case over R5 and the hand family; PBO (CSCV) over
funding_carry's 12 books as the pick was made; the band: on time, 10 bps, Binance's funding, as the paper book books
it. Nothing from 2026-07-01 is read; nothing here changes a book, a gate, the engine or a wallet.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from . import director_common as dc
from . import m4_step2 as s2
from . import m4h

NAME = "funding_carry_step2"
PREREG = "results/funding_carry_step2_prereg.md"
IS_FROM, IS_TO = "2020-08-01", "2023-12-31"         # funding_carry's selection window
OOS_FROM, OOS_TO, CUT = m4h.OOS_FROM, m4h.OOS_TO, m4h.CUT
YEARS = m4h.YEARS_OOS
DAY_US, HOUR_US = m4h.DAY_US, 3_600_000_000
BAND_COST = 0.0010                                  # the paper book's model cost (lab.paper.funding_carry, pc.JUDGED)
KR_HOURS = 24                                       # a holding day counts at Kraken's funding only when complete
KR_ALIAS = {"BTC": "XBT"}
FAMILY = "funding_carry's 12 books (F1, F7, F28 x 10/20 x 3-day or weekly tranches; Binance's universe, 10 bps)"
RULE = ("F7 10/10 of the 100 most liquid perps Kraken Futures lists, three 3-day tranches, 01:00 fills, Kraken's "
        "funding where the lab holds it, Binance's elsewhere")
CONDS = s2.CONDS


def trial(id_: str, sharpe: float) -> dict:
    return {"id": id_, "family": "hand", "n": 1, "sharpe": float(sharpe), "source": PREREG}


def rows_of(days: np.ndarray, first: str, last: str) -> np.ndarray:
    return (days >= dc.us(first)) & (days <= dc.us(last))


# ---------------------------------------------------------------- the venue's funding

def kraken_dir() -> Path:
    from ..data import ROOT
    return ROOT / "kraken_futures" / "funding"


def kraken_fund(days: np.ndarray, syms, kdir: Path | None = None, last_us: int | None = None) -> np.ndarray:
    """(T, N) Kraken's funding over each decision day's holding day (settlements after 01:00 UTC of d + 1 up to 01:00
    of d + 2, xs_daily's fund_hold window), summed from lab.collect.kraken_futures' hourly relativeFundingRate (longs
    pay when positive, as Binance's); NaN where the coin has no file or the day not all KR_HOURS of them. Hours after
    last_us (default the cut's 01:00) are not read."""
    from . import perps_common as pc
    kdir = kdir or kraken_dir()
    last_us = dc.us(CUT) + HOUR_US if last_us is None else last_us
    out = np.full((len(days), len(syms)), np.nan)
    row = {int(d): i for i, d in enumerate(days)}
    for j, s in enumerate(syms):
        if "~" in s:
            continue
        c = pc.coin_of(s)
        p = kdir / f"PF_{KR_ALIAS.get(c, c)}USD.parquet"
        if not p.exists():
            continue
        f = (pl.read_parquet(p, columns=["ts_us", "rate"]).unique("ts_us").filter(pl.col("ts_us") <= last_us)
             .with_columns(day=((pl.col("ts_us") - HOUR_US - 1) // DAY_US) * DAY_US - DAY_US)
             .group_by("day").agg(f=pl.col("rate").sum(), n=pl.len()).filter(pl.col("n") >= KR_HOURS))
        for d, v in zip(f["day"].to_list(), f["f"].to_list()):
            if int(d) in row:
                out[row[int(d)], j] = v
    return out


def venue(F: dict, K: np.ndarray) -> dict:
    """The carry matrices with Kraken's funding where it has the day, Binance's elsewhere."""
    return {**F, "fund": np.where(np.isfinite(K), K, F["fund"])}


def funding_shares(F: dict, s: np.ndarray, K: np.ndarray, days_m: np.ndarray) -> dict:
    """Over the rows days_m of the on-time book: the share of its held gross whose funding is Kraken's (all and by
    year), and over the coin-days Kraken covers the funding a year the book received at Kraken's and at Binance's."""
    from . import funding_carry as fcy
    from . import xs_daily as xs
    has = np.isfinite(K)
    lg = fcy.legs({**F, "fund": -has.astype(float)}, s, 10, 3)
    kg = lg["long_fund"] - lg["short_fund"]
    expo = xs.book(F, s, 10, 3, fcy.N_LIQUID, True)[3]
    yr = dc.years_of(F["days"])

    def share(m):
        t = expo[m].sum()
        return float(kg[m].sum() / t) if t > 0 else None
    fk = xs.book({**F, "fund": np.where(has, K, 0.0)}, s, 10, 3, fcy.N_LIQUID, True)[2]
    fb = xs.book({**F, "fund": np.where(has, F["fund"], 0.0)}, s, 10, 3, fcy.N_LIQUID, True)[2]
    cov = days_m & has.any(1)
    n = int(cov.sum())
    return {"share": share(days_m), "by_year": {str(y): share(days_m & (yr == y)) for y in sorted(set(yr[days_m]))},
            "covered_days": n, "covered_from": dc.day_str(int(F["days"][cov][0])) if n else None,
            "kraken_ann": float(fk[cov].sum() / n * 365) if n else None,
            "binance_ann": float(fb[cov].sum() / n * 365) if n else None}


# ---------------------------------------------------------------- the 12 books (funding_carry's family)

def family_books(M: dict) -> dict[str, np.ndarray]:
    """funding_carry's 12 books on its own matrices, daily net at 10 bps (as the pick was made)."""
    from . import funding_carry as fcy
    from . import perps_common as pc
    return {f"{sig}:{k}:{h}": fcy.net(fcy.run_book(M, M[f"s_{sig}"], k, h), pc.JUDGED)
            for sig in fcy.SIGNALS for k in fcy.KS for h in fcy.HOLDS}


def own_matrices(P: pl.DataFrame) -> dict:
    """funding_carry.load on the given panel (xs_daily.build_panel returning it)."""
    from ..leak.checks import patched
    from . import funding_carry as fcy
    from . import xs_daily as xs
    with patched(xs, build_panel=lambda refresh=False: P):
        M, _ = fcy.load()
    return M


def check(F: dict, M: dict, rows: np.ndarray) -> dict:
    """The rebuild (carry_run, Binance's universe, 10 bps flat, on time) against funding_carry's own code on the
    same panel over the given rows: the largest daily difference and whether it is within 1e-9."""
    same = np.array_equal(F["days"], M["days"]) and list(F["syms"]) == list(M["syms"])
    if not same:
        return {"days": int(rows.sum()), "max_diff": None, "ok": False}
    a, _ = s2.carry_run(F, None, np.full(F["R"].shape, BAND_COST), False)
    b = family_books(M)["F7:10:3"]
    d = float(np.max(np.abs(a[rows] - b[rows])))
    return {"days": int(rows.sum()), "max_diff": d, "ok": d <= s2.CHECK_TOL}


def trials_of(ins: dict[str, float]) -> list[dict]:
    """The 16 trials with their in-sample Sharpes (ids as pre-registered)."""
    out = []
    for k, v in ins.items():
        if k == "band":
            out.append(trial("hand:fcs2:band", v))
        elif k.startswith("pbo:"):
            out.append(trial(f"hand:fcs2:{k}", v))
        else:
            out.append(trial(f"hand:fcs2:funding_carry:{k}", v))
    return out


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
    from . import pit_universe_t5 as t5
    from . import two_leads_t6 as t6
    from . import two_leads_t6b as t6b

    P, st = m4h.frozen_panel(log=log)
    F = s2.carry_matrices(P)
    M = own_matrices(P)
    del P
    days = F["days"]
    isr, jm = rows_of(days, IS_FROM, IS_TO), rows_of(days, OOS_FROM, OOS_TO)
    ck = check(F, M, isr | jm)
    log(f"check: {ck}")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "panel": st,
           "check": ck, "oos_from": OOS_FROM, "oos_to": OOS_TO}
    rep.mkdir(parents=True, exist_ok=True)
    if not ck["ok"]:
        out["stopped"] = "the rebuild differs from funding_carry's own code on the frozen panel"
        (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        dc.write_results(NAME, markdown(out), HEAD)
        log(out["stopped"])
        return 1

    # Costs of their era and the venue's funding.
    fh = t6b.fill_hours(CUT)
    Df, Bf = t6b.depth_matrix(days, [t6b.coin_key(s) for s in F["syms"]], fh, s2.DEPTH_USD)
    Cf = s2.era_cost(np.full(len(days), s2.FEE_KF), Df, t5.half_spread(F["perp_adv28"]))
    Lf = s2.coin_listed(days, F["syms"], s2.kraken_by_coin())
    K = kraken_fund(days, F["syms"])
    Fv = venue(F, K)
    flat = np.full(F["R"].shape, BAND_COST)
    log(f"inputs ready; Kraken's funding on {int(np.isfinite(K).sum()):,} coin-days")

    # In sample (the Binance universe), every trial's Sharpe, registered before any judged number.
    n_is = int(np.searchsorted(days, dc.us(IS_TO), side="right"))
    Fi, Mi, Ki = t6.cut_matrices(F, IS_TO), t6.cut_matrices(M, IS_TO), K[:n_is]
    r0 = int(np.searchsorted(Fi["days"], dc.us(IS_FROM)))
    ins = {"late": dc.sharpe(s2.carry_run(venue(Fi, Ki), None, Cf[:n_is], True)[0][r0:]),
           "era": dc.sharpe(s2.carry_run(venue(Fi, Ki), None, Cf[:n_is], False)[0][r0:]),
           "era_binance": dc.sharpe(s2.carry_run(Fi, None, Cf[:n_is], False)[0][r0:]),
           "band": dc.sharpe(s2.carry_run(Fi, None, flat[:n_is], False)[0][r0:])}
    for k, x in family_books(Mi).items():
        ins[f"pbo:{k}"] = dc.sharpe(x[r0:])
    T = trials_of(ins)
    if register:
        metrics.register(T)
    pools = {f: metrics.trial_pool(None if f == "all" else f, extra=T) for f in ("all", "hand", "small")}
    log(f"{len(T)} trials registered; pool {pools['all']['n_trials']:,}")

    # The judged days.
    late, _ = s2.carry_run(Fv, Lf, Cf, True)
    era, _ = s2.carry_run(Fv, Lf, Cf, False)
    era_b, _ = s2.carry_run(F, Lf, Cf, False)
    band, _ = s2.carry_run(F, Lf, flat, False)
    s = np.where(Lf, F["s_F7"], np.nan)
    from . import funding_carry as fcy
    from . import xs_daily as xs
    tr = [xs.book(F, s, 10, 3, fcy.N_LIQUID, True, C=C)[1][jm]
          for C in (np.ones(Df.shape), np.isfinite(Df).astype(float), Bf.astype(float))]
    sh = s2.share_rows(*tr, days[jm])
    fs = funding_shares(F, s, K, jm)
    fam = s2.pbo_of({k: x[isr | jm] for k, x in family_books(M).items()})
    od = days[jm]
    x = np.asarray(late[jm], dtype=float)
    row = {"book": "funding_carry", "study": "FCS2", "family": "hand", "venue": "kraken_futures", "rule": RULE,
           "first": dc.day_str(int(od[0])), "last": dc.day_str(int(od[-1])), "days": int(len(od)),
           "late": s2.stats(x, od),
           "era": {**s2.stats(era[jm], od), "shares": sh, "funding": fs, "proxy": proxy_text(sh, fs)},
           "era_binance": s2.stats(era_b[jm], od),
           **{f"dsr_{f}": metrics.dsr(x, pools[f]) for f in ("all", "hand", "small")},
           "pool_all": pools["all"]["n_trials"], "pool_family": pools["hand"]["n_trials"],
           "pbo": {"value": None if fam is None else fam["pbo"],
                   "families": {"fc": None if fam is None else {**fam, "label": "funding_carry's 12 books"}}},
           "oos_returns": [round(float(v), 10) for v in x]}
    row["conditions"] = s2.conditions(row)
    bx = np.asarray(band[jm], dtype=float)
    out.update({"book": row, "trials": [t["id"] for t in T], "in_sample": ins,
                "pool": {f: {"n_trials": p["n_trials"], "sr0_annual": p["sr0_annual"]} for f, p in pools.items()},
                "band": {"book": "funding_carry", "source": "FCS2: funding_carry's paper rule on M4L's frozen panel "
                         "(Kraken's coins, 10 bps, Binance's funding, as the paper book books it)", "period_days": 1,
                         "first": row["first"], "last": row["last"], "max_dd_pct": m4h.max_dd(bx) * 100,
                         "stats": s2.stats(bx, od), "panel": {"built": st.get("built"), "sha256": st.get("sha256")},
                         "returns": [round(float(v), 10) for v in bx]}})
    log(f"late {row['late']['sharpe']:.2f}, era {row['era']['sharpe']:.2f}, DSR {row['dsr_all']:.3f}, "
        f"PBO {row['pbo']['value']}, band {out['band']['stats']['sharpe']:.2f}")
    (rep / "latest.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    write_json(out)
    dc.write_results(NAME, markdown(out), HEAD)
    log("done")
    return 0


def proxy_text(sh: dict, fs: dict) -> str:
    """M4S2's proxy text (the fee, the depth) and the share of the held gross funded at Kraken's rates."""
    yrs = ", ".join(f"{y} {v * 100:.0f} %" for y, v in fs["by_year"].items() if v is not None)
    return (s2.proxy_text(sh, "kraken_futures") + f"; Kraken's own funding on {_pc(fs['share'])} of the held gross "
            f"({yrs}), Binance's on the rest")


def write_json(o: dict) -> None:
    """results/funding_carry_step2.json: the book in results/m4_step2.json's shape (the ladder's rows read only it)
    and the band the forward report reads."""
    keep = ("book", "study", "family", "venue", "rule", "first", "last", "days", "late", "era", "era_binance",
            "dsr_all", "dsr_hand", "dsr_small", "pool_all", "pool_family", "pbo", "conditions", "oos_returns")
    d = {"generated": o["generated"], "prereg": PREREG, "panel": (o.get("panel") or {}).get("sha256"),
         "pool": o.get("pool"), "books": {"funding_carry": {k: o["book"].get(k) for k in keep}},
         "band": o.get("band")}
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(d, indent=1, default=float), encoding="utf-8")


# ---------------------------------------------------------------- the results file

HEAD = """# FCS2: step 2 of the readiness ladder for funding_carry, and its backtest band

Pre-registered in `results/funding_carry_step2_prereg.md` (committed first). Code: `lab.experiments.funding_carry_step2`,
tests `tests/test_funding_carry_step2.py`; the ladder and the forward report read `results/funding_carry_step2.json`.
The tables below the marker are generated.
"""


def _pc(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:.1f} %"


def _yrs(x: dict) -> str:
    y = x.get("by_year") or {}
    return " | ".join(f"{y[str(k)]:.2f}" if str(k) in y else "n/a" for k in YEARS)


def markdown(o: dict) -> str:
    pan = o.get("panel") or {}
    md = [f"Generated {o['generated']}. M4L's frozen panel {(pan.get('sha256') or '')[:12]} (built {pan.get('built')}), "
          f"cut at {CUT}; judged decision days {OOS_FROM} to {OOS_TO}; in sample {IS_FROM} to {IS_TO} on the Binance "
          "universe; nothing from 2026-07-01 read.", ""]
    ck = o.get("check") or {}
    md.append(f"Check (the rebuild on Binance's universe at 10 bps against funding_carry's own code): "
              f"{'matches' if ck.get('ok') else 'DIFFERS'} over {ck.get('days')} days (largest difference "
              f"{'n/a' if ck.get('max_diff') is None else format(ck['max_diff'], '.1e')}).")
    if o.get("stopped"):
        return "\n".join(md + ["", f"**Stopped**: {o['stopped']}. No trial was registered, no number judged."]) + "\n"
    p, r = o["pool"], o["book"]
    md += ["", f"{len(o['trials'])} trials in R5's registry (hand, with their in-sample Sharpes, before any judged "
           f"number); pool {p['all']['n_trials']:,} (hand {p['hand']['n_trials']:,}), noise bar "
           f"{p['all']['sr0_annual']:.2f} a year.", "", "## Step 2, one row per requirement", "",
           "| requirement | result | number |", "|---|---|---|",
           "| leak check passed (T1) | the ladder's | T1's weekly row `funding_carry` (lab/leak/__main__.py) |"]
    for cid in CONDS:
        md.append(f"| {s2.LABEL[cid]} | {'pass' if r['conditions'][cid]['ok'] else 'fail'} | "
                  f"{cond_text(r, cid).replace('|', '/')} |")
    b = o["band"]["stats"]
    md += ["", "## The cases", "", "| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |", "|---|---|---|---|---|---|---|"]
    for lab, x in (("one close late, era costs, venue's funding (tested)", r["late"]),
                   ("on time, era costs, venue's funding", r["era"]),
                   ("on time, era costs, Binance's funding (information)", r["era_binance"]),
                   ("the band: on time, 10 bps, Binance's funding (as the paper book books it)", b)):
        md.append(f"| {lab} | {x['sharpe']:.2f} | {_pc(x['cagr'])} | {_pc(x['max_dd'])} | {_yrs(x)} |")
    md += ["", f"DSR of the late case (higher is better): all {r['dsr_all']:.3f}, hand {r['dsr_hand']:.3f}, small "
           f"{r['dsr_small']:.3f}.", "", "## Costs and funding (on time)", ""]
    s, f = r["era"]["shares"], r["era"]["funding"]
    md.append(f"T4's depth prices {_pc(s['depth'])} of the judged turnover ({_pc(s['beyond'])} beyond the hour's "
              "depth), the proxy the rest: " + ", ".join(
                  f"{y} {_pc(None if v['depth'] is None else 1 - v['depth'])}" for y, v in s["by_year"].items()) + ".")
    md.append("")
    md.append(f"Kraken's own funding stands for {_pc(f['share'])} of the held gross over the judged days (" + ", ".join(
        f"{y} {_pc(v)}" for y, v in f["by_year"].items()) + f"). Over the {f['covered_days']} days Kraken covers "
        f"(from {f['covered_from']}) the book received {_pc(f['kraken_ann'])} of capital a year in funding on those "
        f"coins at Kraken's rates against {_pc(f['binance_ann'])} at Binance's.")
    fam = (r["pbo"]["families"] or {}).get("fc")
    md += ["", "## PBO (CSCV, 16 blocks, every split, in sample and judged days together)", "",
           "| family | PBO | candidates | splits | days | median logit |", "|---|---|---|---|---|---|",
           f"| {FAMILY} | " + ("not measured | | | | |" if fam is None else
                               f"{fam['pbo']:.2f} | {fam['n']} | {fam['combos']:,} | {fam['days']} | "
                               f"{fam['median_logit']:.2f} |"),
           "", "## The band for gate 7", "",
           f"{o['band']['source']}: {len(o['band']['returns'])} days {o['band']['first']} to {o['band']['last']}, "
           f"Sharpe {b['sharpe']:.2f}, CAGR {_pc(b['cagr'])}, worst dip {_pc(b['max_dd'])}. The forward report "
           "bootstraps it when reports/forward/backtest/funding_carry.json is absent."]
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
    return "not measured" if c["value"] is None else f"{c['value']:.2f} over funding_carry's 12 books"


if __name__ == "__main__":
    sys.exit(main())
