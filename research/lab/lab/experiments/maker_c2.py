"""Maker instead of taker execution for the perps books, replayed on C2's recorded Kraken Futures and Hyperliquid books.

Pre-registered in results/maker_c2_prereg.md; results in results/maker_c2.md.

    PYTHIA_REPORTS=<scratch> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.maker_c2 [--no-register]
    ... python -m lab.experiments.maker_c2 --report      results/maker_c2.md again from the report

Reads only <data>: the snapshots lab.collect.perps_books stored (<data>/perps_books/<venue>/<day>.parquet, or
PYTHIA_PERPS_BOOKS) and the paper journals of m4_perps, m4_hl_small and perps_neutral (sizes, turnover). At a
snapshot a buy posts at the best bid, a sale at the best ask, rests unchanged and crosses as taker walking the
recorded levels N snapshots later (N 1, 3, 6) unless filled before: by trade-through (a later opposite best at or
through its price; the reading) or by queue (the size that left its level reaching the size ahead plus its own; the
optimistic bound). Saving per order against crossing at the snapshot, in bps of that mid, with the venues' base tier
fees. 6 counted trials into the registry it is given. Changes no cost model, book, bot or wallet.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import perps_books as pb
from ..data import ROOT
from ..paper import m4_hl_small as hs
from ..paper import m4_perps as mp
from . import director_common as dc
from . import m4_fill_c2 as fc
from . import perps_common as pc

NAME = "maker_c2"
PREREG = "results/maker_c2_prereg.md"
VENUES = pb.VENUES
FIRST, LAST = "2026-11-24", "2026-12-01"       # the rebalance days
PROFILE_LAST = "2026-11-30"                    # the last full day of the time of day profile
DAY_US, SLOT_US = pb.pit.DAY_US, pb.SLOT_US
NS = (1, 3, 6)                                 # snapshots (5 minutes each) before the cross
LATE = 2                                       # a missing cross snapshot: the next stored one up to 2 slots later
# Base tier (maker, taker) in bps, read 2026-12-01: Hyperliquid's docs (Trading / Fees, tier 0) 0.015 / 0.045 %,
# Kraken Pro's fee page (futures, 30-day volume 0 USD) 0.02 / 0.05 %.
FEES = {"kraken_futures": (2.0, 5.0), "hyperliquid": (1.5, 4.5)}
SIZES = [("11.5 USD", 11.5), ("m4_perps paper", None), ("perps_neutral paper", None)]
# each book: its venue, its own size, its model cost per side (fee plus slippage, bps)
BOOKS = {"m4_hl_small": ("hyperliquid", "11.5 USD", (hs.TAKER + hs.MODEL_SLIP) * 1e4),
         "m4_perps": ("kraken_futures", "m4_perps paper", mp.MODEL_COST * 1e4),
         "perps_neutral": ("kraken_futures", "perps_neutral paper", pc.JUDGED * 1e4)}
YEARLY = {"m4_hl_small": "11.5 USD", "perps_neutral": "11.5 USD"}   # the row the yearly cost is read from
CAPITAL = (50.0, 500.0)
BOOT, SEED = 2000, 0
TRIALS = [{"id": f"hand:{NAME}:{v}:n{n}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for v in VENUES for n in NS]


# ---------------------------------------------------------------- the books as arrays

def arrays(D: pl.DataFrame) -> dict:
    """The snapshots as (n, 20) arrays plus mid and ok (fc.sides), and nxt[i, k]: the row of the same symbol k slots
    after row i (-1 when not stored), k up to max(NS) + LATE."""
    D = D.with_row_index("i")
    A = fc.sides(D)
    nxt = np.full((D.height, max(NS) + LATE + 1), -1, dtype=np.int64)
    nxt[:, 0] = np.arange(D.height)
    key = D.select("i", "symbol", "slot_us")
    for k in range(1, nxt.shape[1]):
        j = key.join(key.select("symbol", pl.col("slot_us") - k * SLOT_US, pl.col("i").alias("j")),
                     on=["symbol", "slot_us"], how="left").sort("i")
        nxt[:, k] = j["j"].fill_null(-1).to_numpy()
    return {**A, "nxt": nxt}


def level_size(px: np.ndarray, sz: np.ndarray, p0: np.ndarray, buy: bool) -> np.ndarray:
    """The size resting at p0 on our own side (bids for a buy): the level's size when listed, 0 when p0 lies inside
    the 20 levels' range or above the best (between the best and the opposite best: the level emptied), NaN when
    p0 is past the 20th level (unknown)."""
    match = np.isclose(px, p0[:, None], rtol=1e-10, atol=0.0)
    found = match.any(axis=1)
    s = np.where(match, np.nan_to_num(sz, nan=0.0), 0.0).sum(axis=1)
    fin = np.isfinite(px)
    with np.errstate(invalid="ignore"):
        if buy:
            deep = np.where(fin, px, np.inf).min(axis=1)
            known = found | (p0 >= deep)
        else:
            deep = np.where(fin, px, -np.inf).max(axis=1)
            known = found | (p0 <= deep)
    return np.where(found, s, np.where(known, 0.0, np.nan))


def replay(A: dict, O: np.ndarray, usd: np.ndarray, buy: bool, venue: str) -> dict:
    """Post at the best on our side at rows O, size usd; per N: valid, filled (trade-through, queue), the passive
    cost, the adverse move; and the taker cost at O. All in bps of the mid at O, a positive cost is paid."""
    maker, taker = FEES[venue]
    own, opp = (A["bid"], A["ask"]) if buy else (A["ask"], A["bid"])
    sgn = 1.0 if buy else -1.0
    ok0 = A["ok"][O]
    m0 = np.where(ok0, A["mid"][O], 1.0)
    p0, ahead = own[0][O, 0], np.nan_to_num(own[1][O, 0], nan=0.0)
    q = np.where(ok0, usd / m0, 0.0)
    half0 = (A["ask"][0][O, 0] - A["bid"][0][O, 0]) / 2 / m0 * 1e4
    taker0 = fc.walk(opp[0][O], opp[1][O], A["mid"][O], q, buy) + taker
    first_tt = np.full(O.size, np.inf)
    first_q = np.full(O.size, np.inf)
    prev, left = ahead.copy(), np.zeros(O.size)
    for k in range(1, max(NS) + 1):
        j = A["nxt"][O, k]
        has = (j >= 0) & ok0
        jj = np.where(has, j, 0)
        has &= A["ok"][jj]
        with np.errstate(invalid="ignore"):
            through = has & ((opp[0][jj, 0] <= p0) if buy else (opp[0][jj, 0] >= p0))
        s = np.where(has, level_size(own[0][jj], own[1][jj], p0, buy), np.nan)
        known = np.isfinite(s)
        left += np.where(known, np.maximum(prev - np.nan_to_num(s), 0.0), 0.0)
        prev = np.where(known, s, prev)
        first_tt = np.where(np.isinf(first_tt) & through, k, first_tt)
        first_q = np.where(np.isinf(first_q) & (through | (left >= (ahead + q) * (1 - 1e-9))), k, first_q)
    out = {"taker0": taker0, "half0": half0, "filled_cost": maker - half0}
    for n in NS:
        c = np.full(O.size, -1, dtype=np.int64)
        for k in range(n + LATE, n - 1, -1):                  # the cross: slot n, else the next up to n + LATE
            j = A["nxt"][O, k]
            c = np.where(j >= 0, j, c)
        cc = np.where(c >= 0, c, 0)
        okc = (c >= 0) & A["ok"][cc] & ok0
        mc = np.where(okc, A["mid"][cc], np.nan)
        w = fc.walk(opp[0][cc], opp[1][cc], mc, np.where(okc, q, 0.0), buy)
        vwap = mc * (1 + sgn * w / 1e4)
        cross = sgn * (vwap / m0 - 1) * 1e4 + taker
        valid = okc & np.isfinite(cross) & np.isfinite(taker0)
        tt, qq = first_tt <= n, first_q <= n
        out[n] = {"valid": valid, "tt": tt, "q": qq, "cross": cross, "adverse": sgn * (mc / m0 - 1) * 1e4,
                  "net_tt": taker0 - np.where(tt, out["filled_cost"], cross),
                  "net_q": taker0 - np.where(qq, out["filled_cost"], cross)}
    return out


# ---------------------------------------------------------------- sizes, summaries

def journal_rows(path: Path) -> list[dict]:
    return fc.journal_rows(path)


def neutral_size(paper_root: Path, journal: list[dict], ds: list[int]) -> dict[int, float]:
    """perps_neutral's paper size per day: the median absolute weight of its state's current weights times the
    journal's equity of the day (else the latest before it)."""
    try:
        w = json.loads((paper_root / "perps_neutral" / "state.json").read_text(encoding="utf-8"))["weights"]
    except (OSError, ValueError, KeyError):
        return {}
    x = [abs(float(v)) for v in w.values() if v]
    if not x:
        return {}
    med = float(np.median(x))
    return {d: s / fc.ENTRY_W * med for d, s in fc.paper_size(journal, ds).items()}


def boot(net: np.ndarray, day: np.ndarray, seed: int = SEED, n: int = BOOT) -> tuple[float | None, float | None]:
    """The 5th and 95th percentile of the mean over orders when the days are resampled with replacement."""
    if not net.size:
        return None, None
    ds = np.unique(day)
    s = np.array([net[day == d].sum() for d in ds])
    c = np.array([(day == d).sum() for d in ds], dtype=float)
    pick = np.random.default_rng(seed).integers(0, ds.size, size=(n, ds.size))
    m = s[pick].sum(axis=1) / c[pick].sum(axis=1)
    return float(np.quantile(m, 0.05)), float(np.quantile(m, 0.95))


def _mean(x: np.ndarray) -> float | None:
    return float(x.mean()) if x.size else None


def summary(r: dict, n: int, day: np.ndarray) -> dict:
    """One venue, size and N over both sides (r: the two replays concatenated)."""
    x = r[n]
    v = x["valid"]
    tt, qq = x["tt"][v], x["q"][v]
    net = x["net_tt"][v]
    lo, hi = boot(net, day[v])
    unf = ~tt
    adv = x["adverse"][v][unf]
    return {"n": n, "orders": int(v.size), "valid": int(v.sum()), "dropped": int((~v).sum()),
            "fill_tt": float(tt.mean()) if tt.size else None, "fill_q": float(qq.mean()) if qq.size else None,
            "saving_filled": _mean((r["taker0"] - r["filled_cost"])[v][tt]),
            "adverse_mean": _mean(adv), "adverse_median": float(np.median(adv)) if adv.size else None,
            "net_tt": _mean(net), "lo": lo, "hi": hi, "net_q": _mean(x["net_q"][v]),
            "taker0": _mean(r["taker0"][v])}


def both(A: dict, O: np.ndarray, usd: np.ndarray, venue: str) -> dict:
    """The buy and the sale replays as one (buys first)."""
    b, s = replay(A, O, usd, True, venue), replay(A, O, usd, False, venue)
    out = {k: np.concatenate([b[k], s[k]]) for k in ("taker0", "half0", "filled_cost")}
    for n in NS:
        out[n] = {k: np.concatenate([b[n][k], s[n][k]]) for k in b[n]}
    return out


def reading(lo: float | None, hi: float | None) -> str:
    """The pre-registered rule on the trade-through net saving's day bootstrap interval."""
    if lo is None or hi is None:
        return "no data"
    return "maker saves" if lo > 0 else "maker costs" if hi < 0 else "unclear"


def proposal(model: float, rows: list[dict]) -> dict:
    """The model cost per side less the largest net saving among the N that read "maker saves"; else none."""
    saves = [r for r in rows if r["reading"] == "maker saves"]
    if not saves:
        return {"proposed": None, "n": None, "model": model}
    best = max(saves, key=lambda r: r["net_tt"])
    return {"proposed": round(model - best["net_tt"], 1), "n": best["n"], "model": model}


def turnover_year(journal: list[dict]) -> float | None:
    """The journal's mean daily one-way turnover x 365, every row after the first (the build)."""
    t = [float(r.get("turnover") or 0) for r in journal[1:]]
    return float(np.mean(t)) * 365 if t else None


def usd_of(day: np.ndarray, size: float | None, per_day: dict[int, float]) -> np.ndarray:
    if size is not None:
        return np.full(day.size, size)
    return np.array([per_day.get(int(d), np.nan) for d in day])


# ---------------------------------------------------------------- the study

def run(register: bool = True, root: Path | None = None, paper_root: Path | None = None, first: str = FIRST,
        last: str = LAST, profile_last: str = PROFILE_LAST, log=print) -> dict:
    paper_root = paper_root or ROOT / "paper"
    if register:
        metrics.register(TRIALS)                              # before the first number
    ds = fc.days(first, last)
    jm = journal_rows(paper_root / "m4_perps" / "journal.csv")
    jn = journal_rows(paper_root / "perps_neutral" / "journal.csv")
    jh = journal_rows(paper_root / "m4_hl_small" / "journal.csv")
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "days": [first, last], "profile_days": [first, profile_last], "trials": [t["id"] for t in TRIALS],
               "fees": FEES, "venues": {}}
    for v in VENUES:
        D = fc.load(v, ds, root)
        D = D.sort("symbol", "slot_us")
        A = arrays(D)
        dset = sorted(set(D["day"].to_list()))
        per = {"m4_perps paper": fc.paper_size(jm, dset), "perps_neutral paper": neutral_size(paper_root, jn, dset)}
        R = fc.rebalance_rows(D.with_row_index("row"), v)
        O, day = R["row"].to_numpy().astype(np.int64), R["day"].to_numpy()
        log(f"{v}: {D.height:,} snapshots, {R.height:,} at the rebalance")
        rows = []
        for label, size in SIZES:
            r = both(A, O, usd_of(day, size, per.get(label, {})), v)
            dd = np.concatenate([day, day])
            for n in NS:
                s = summary(r, n, dd)
                rows.append({"size": label, **s, "reading": reading(s["lo"], s["hi"])})
        # the time of day profile: every snapshot of the full days as a start, at each book's own size here
        Pm = (D["day"] <= dc.us(profile_last)).to_numpy()
        PO = np.flatnonzero(Pm).astype(np.int64)
        pday, hour = D["day"].to_numpy()[PO], D["hour"].to_numpy()[PO]
        prof = {}
        for b, (bv, label, _) in BOOKS.items():
            if bv != v:
                continue
            r = both(A, PO, usd_of(pday, dict(SIZES)[label], per.get(label, {})), v)
            hh = np.concatenate([hour, hour])
            hrs = []
            for h in range(24):
                x = {"hour": h}
                for n in NS:
                    m = r[n]["valid"] & (hh == h)
                    x[f"fill_{n}"] = float(r[n]["tt"][m].mean()) if m.any() else None
                    x[f"net_{n}"] = _mean(r[n]["net_tt"][m])
                    x["orders"] = int(m.sum())
                hrs.append(x)
            prof[label] = hrs
        o["venues"][v] = {"snapshots": D.height, "symbols": D["coin"].n_unique(), "rebalances": R["day"].n_unique(),
                          "rebalance_rows": R.height, "sizes_usd": {k: {dc.day_str(d): x for d, x in sorted(p.items())}
                                                                    for k, p in per.items()},
                          "rows": rows, "profile": prof}
    o["books"] = {}
    for b, (v, label, model) in BOOKS.items():
        rs = [r for r in o["venues"][v]["rows"] if r["size"] == label]
        o["books"][b] = {"venue": v, "size": label, "rows": rs, **proposal(model, rs)}
    o["yearly"] = {}
    for b, j in (("m4_hl_small", jh), ("perps_neutral", jn)):
        v, _, model = BOOKS[b]
        rs = [r for r in o["venues"][v]["rows"] if r["size"] == YEARLY[b]]
        ty = turnover_year(j)
        o["yearly"][b] = {"venue": v, "turnover_year": ty, "days": max(0, len(j) - 1), "model": model,
                          "taker": rs[0]["taker0"] if rs else None,
                          "rows": [{"n": r["n"], "taker": r["taker0"], "net_tt": r["net_tt"], "net_q": r["net_q"]}
                                   for r in rs]}
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# Maker instead of taker execution for the perps books on the recorded C2 books

Pre-registered in `results/maker_c2_prereg.md` (committed first). Code: `lab.experiments.maker_c2`, tests
`tests/test_maker_c2.py`. The tables below the marker are generated.
"""


def _b(v, f: str = ".1f") -> str:
    return "n/a" if v is None or not np.isfinite(v) else format(v, f)


def _p(v) -> str:
    return "n/a" if v is None else f"{v * 100:.0f} %"


def yearly_usd(turnover: float | None, capital: float, bps: float | None) -> float | None:
    return None if turnover is None or bps is None else turnover * capital * bps / 1e4


def markdown(o: dict) -> str:
    f = o["fees"]
    md = [f"Generated {o['generated']}. Rebalance days {o['days'][0]} to {o['days'][1]}, time of day "
          f"{o['profile_days'][0]} to {o['profile_days'][1]}. Post at the best bid (buy) or ask (sale) at the "
          f"snapshot, cross as taker N snapshots (5 minutes each) later unless filled. bps of the snapshot's mid per "
          f"side, a positive saving is cheaper than crossing at the snapshot. Fees maker / taker: Hyperliquid "
          f"{f['hyperliquid'][0]} / {f['hyperliquid'][1]}, Kraken Futures {f['kraken_futures'][0]} / "
          f"{f['kraken_futures'][1]} bps (base tier, read 2026-12-01). Fill: **trade-through** (a later opposite "
          f"best at or through the order's price; misses touches between snapshots, fills a touch whole) is the "
          f"reading; **queue** (every decrease of the level counted as a trade ahead) is the optimistic bound. "
          f"Trials: {', '.join(o['trials'])} (counted only); pool {o['pool']:,}.\n"]
    for v, x in o["venues"].items():
        md.append(f"## {pb.NAMES[v]}\n")
        md.append(f"{x['snapshots']:,} snapshots of {x['symbols']} symbols; {x['rebalances']} rebalances, "
                  f"{x['rebalance_rows']:,} rebalance snapshots, both sides. Paper sizes per day (USD): "
                  + "; ".join(f"{k} " + ", ".join(f"{d[5:]} {s:,.0f}" for d, s in p.items())
                              for k, p in x["sizes_usd"].items()) + ".\n")
        md.append(dc.table([{"size": r["size"], "N": f"{r['n']} ({5 * r['n']} min)",
                             "orders (dropped)": f"{r['valid']} ({r['dropped']})",
                             "fill trade-through": _p(r["fill_tt"]), "fill queue": _p(r["fill_q"]),
                             "saving when filled": _b(r["saving_filled"]),
                             "adverse unfilled (mean / median)": f"{_b(r['adverse_mean'])} / {_b(r['adverse_median'])}",
                             "taker at snapshot": _b(r["taker0"]),
                             "net saving trade-through [90 %]": f"**{_b(r['net_tt'])}** [{_b(r['lo'])}, {_b(r['hi'])}]",
                             "net saving queue": _b(r["net_q"]), "reading": r["reading"]} for r in x["rows"]],
                           ["size", "N", "orders (dropped)", "fill trade-through", "fill queue", "saving when filled",
                            "adverse unfilled (mean / median)", "taker at snapshot",
                            "net saving trade-through [90 %]", "net saving queue", "reading"]))
        for label, hrs in x["profile"].items():
            md.append(f"\nTime of day at {label} (UTC hour of the post, every snapshot of the full days): "
                      "trade-through fill rate and mean net saving per N.\n")
            md.append(dc.table([{"hour": f"{h['hour']:02d}", "orders": h["orders"],
                                 **{f"N {n}": f"{_p(h[f'fill_{n}'])}, {_b(h[f'net_{n}'])}" for n in NS}}
                                for h in hrs], ["hour", "orders"] + [f"N {n}" for n in NS]))
        md.append("")
    md.append("## The books' reading\n")
    rows = []
    for b, x in o["books"].items():
        for r in x["rows"]:
            rows.append({"book": b, "venue": pb.NAMES[x["venue"]], "size": x["size"], "N": r["n"],
                         "net saving [90 %]": f"{_b(r['net_tt'])} [{_b(r['lo'])}, {_b(r['hi'])}]",
                         "reading": r["reading"]})
    md.append(dc.table(rows, ["book", "venue", "size", "N", "net saving [90 %]", "reading"]))
    md.append("")
    for b, x in o["books"].items():
        md.append(f"- {b}: " + (f"proposed cost per side under a passive executor {x['proposed']:.1f} bps (the "
                                f"model's {x['model']:.1f} less N {x['n']}'s saving), not applied."
                                if x["proposed"] is not None else
                                f"no number proposed (model {x['model']:.1f} bps per side stands)."))
    md.append("\n## Yearly cost at 50 and 500 USD of capital\n")
    rows = []
    for b, y in o["yearly"].items():
        ty = y["turnover_year"]
        for c in CAPITAL:
            r = {"book": f"{b} ({pb.NAMES[y['venue']]})", "capital": f"{c:,.0f} USD",
                 "turnover a year": "n/a" if ty is None else f"{ty:,.1f}x",
                 "model": _b(yearly_usd(ty, c, y["model"]), ".2f"), "taker": _b(yearly_usd(ty, c, y["taker"]), ".2f")}
            for z in y["rows"]:
                tk = z["taker"]
                r[f"maker N {z['n']}"] = (f"{_b(yearly_usd(ty, c, None if tk is None or z['net_tt'] is None else tk - z['net_tt']), '.2f')}"
                                          f" ({_b(yearly_usd(ty, c, None if tk is None or z['net_q'] is None else tk - z['net_q']), '.2f')})")
            rows.append(r)
    md.append(dc.table(rows, ["book", "capital", "turnover a year", "model", "taker"]
                       + [f"maker N {n}" for n in NS]))
    md.append("\nUSD a year of trading cost (fees plus spread and impact), turnover from the journal's days after the "
              "first; maker: trade-through (queue in brackets). From the 11.5 USD row: at these capitals the orders "
              "are 0.5 to 25 USD; orders under a venue's minimum size are not modelled.\n")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import report
    rep = report.REPORTS / NAME
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads((rep / "latest.json").read_text(encoding="utf-8"))), HEAD)
        return 0
    o = run("--no-register" not in argv)
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "latest.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
