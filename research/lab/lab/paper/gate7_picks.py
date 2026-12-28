"""Gate 7 for picks_ls_v2 (results/gate7_picks_prereg.md): the band of PLS2 (lab.experiments.picks_ls_v2_step2) run over
the paper days only, for lab.paper.review_perps' rows and its weekly --replay, and the study beside it: whose fit chose
the paper's names, the turnover at Kraken Futures' and Hyperliquid's recorded half spreads, the legs a venue lists.

  replay()   called by review_perps.replay: PLS2's stored band back first (its scores fitted again once, then kept in
             the review's cache), then M2 v2's fold of the paper quarter and the band's rule from an empty book; fills
             at 00:00 UTC, the close the rule decides on
  flock <heavy lock> python -m lab.paper.gate7_picks [--old-raw <M2 v2's raw panel built by the code
             before 01034602, the leak fix of 2026-12-22>]
             the study: results/gate7_picks.json and the generated part of results/gate7_picks.md. It reads the replay's
             names from the review's cache (run review_perps --replay first)

M2 v2 is refitted by the paper book inside every rebalance and never stored; the ranks it gave are in the book's
shadow_m2_lowvol.jsonl. Reads <data> only; no trial, no return of a refit is computed, nothing the book, a live bot, a
wallet or the engine reads changes.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .. import report
from ..data import ROOT
from . import review_perps as rp

BOOK = "picks_ls_v2"
NAME, PREREG = "gate7_picks", "results/gate7_picks_prereg.md"
RESULTS = rp.RESULTS
DAY_US = rp.DAY_US
COST = 0.0010                           # the paper book's and the band's, per unit traded
LEG = 0.05                              # a leg's weight: half the capital a side, ten names
SLOT_US = 5 * 3_600_000_000 + 30 * 60_000_000       # the 5-minute slot the book runs in
SCHEDULE_US = SLOT_US                   # a run before the job's log starts
BARS_SINCE = 7                          # days a perp may be without a bar and still count as living
VENUES = {"kraken_futures": ("Kraken Futures", 5.0), "hyperliquid": ("Hyperliquid", 4.5)}     # taker, bps
REASONS = ("the fit", "the leak fix", "the spot panel", "the perp side", "cannot be told")
FROZEN = "m2v2_band_scores.parquet"


# ---------------------------------------------------------------- the journal

def journal_row(r: dict, before: float) -> dict:
    """A row of the book's journal with the columns the other perps books carry: the booked cost is the model's (10 bps
    a unit of turnover), funding in % of the equity before the row."""
    bps = rp._f(r, "turnover") * COST * 1e4
    return {**r, "paper_cost_bps": bps, "model_cost_bps": bps,
            "funding_pct": rp._f(r, "funding_pnl") / before * 100 if before else 0.0}


def journal_rows(rows: list[dict]) -> list[dict]:
    eq = [rp.START_EQUITY] + [rp._f(r, "equity") for r in rows]
    return [journal_row(r, e) for r, e in zip(rows, eq)]


def legs_of(r: dict) -> dict[str, float]:
    """{perp: signed weight} of a rebalance row."""
    return {s: w for k, w in (("longs", LEG), ("shorts", -LEG)) for s in str(r.get(k) or "").split()}


# ---------------------------------------------------------------- M2 v2's scores

def fold_scores(P, first_us: int, log=print):
    """picks.main's walk-forward scores of M2 v2 on the ranked panel P (day, symbol, score) for the folds whose quarter
    holds a day from first_us on."""
    import lightgbm as lgb
    import polars as pl

    from ..cv import walk_forward
    from ..experiments import picks
    feats = picks.FEATURES + picks.PERP_FEATURES
    days, fwd = P["day"].to_numpy(), P["fwd"].to_numpy()
    X, y = P.select(feats).to_numpy().astype(np.float32), P["label"].to_numpy()
    s = np.full(P.height, np.nan)
    for fold in walk_forward(days, picks.FIRST_TEST, embargo_h=picks.HORIZON * 24):
        if not (days[fold.test] >= first_us).any():
            continue
        tr = fold.train & np.isfinite(fwd)
        order = np.argsort(days[tr], kind="stable")
        _, group = np.unique(days[tr][order], return_counts=True)
        m = lgb.LGBMRanker(**picks.PARAMS).fit(X[tr][order], y[tr][order].astype(np.int32), group=group)
        s[fold.test] = m.predict(X[fold.test])
        log(f"  M2 v2 {fold.name}: {int(tr.sum()):,} rows")
    return P.select("day", "symbol").with_columns(score=pl.Series(s)).filter(pl.col("score").is_finite())


def ranked(raw):
    from ..experiments import picks
    return picks.rank_cross_section(raw, picks.FEATURES + picks.PERP_FEATURES)


def band_check(scores, perps) -> dict:
    """PLS2's band from these scores against the stored one, a day at a time."""
    import polars as pl

    from ..experiments import picks_ls_v2_step2 as pls2
    from .forward_report import stored_series
    pp = perps.filter(pl.col("day") <= pls2.dc.us(pls2.CUT))
    G, on = pls2.grid(pp), pls2.frame(scores, pp)
    _, jm = pls2.window(G, on, pls2.OOS_FROM, pls2.OOS_TO)
    net = pls2.simulate(on, G, pls2.K, pls2.N, False, np.full(G["C"].shape, pls2.BAND_COST), "paper", pls2.weeks(on))
    band = stored_series(BOOK)
    return rp.diff_check(net["ret"][jm], None if band is None else band["returns"])


def frozen_check(cache: Path, perps, panel, log=print) -> dict:
    """The check before the replay: the kept scores, else M2 v2 fitted again to PLS2's cut on panel() (the ranked
    panel). Only scores that bring the band back are kept."""
    import polars as pl

    from ..experiments import picks_ls_v2_step2 as pls2
    f = cache / FROZEN
    if f.exists() and (c := band_check(pl.read_parquet(f), perps))["ok"]:
        return c
    from ..experiments import picks
    S = fold_scores(panel().filter(pl.col("day") <= pls2.dc.us(pls2.CUT)), picks.FIRST_TEST, log)
    c = band_check(S, perps)
    if c["ok"]:
        S.write_parquet(f)
    return c


# ---------------------------------------------------------------- the replay

def last_return_day(perps) -> int:
    """The last day (us) on which at least half of the perps with a bar in the 7 days before have one, and at least half
    of those settled funding."""
    import polars as pl
    p = perps.select("day", "perp", "funding")
    for d in sorted(p["day"].unique().to_list(), reverse=True):
        alive = p.filter((pl.col("day") < d) & (pl.col("day") >= d - BARS_SINCE * DAY_US))["perp"].unique()
        now = p.filter((pl.col("day") == d) & pl.col("perp").is_in(alive.to_list()))
        if len(alive) and 2 * now.height >= len(alive) and 2 * now.filter(pl.col("funding") != 0).height >= now.height:
            return int(d)
    raise ValueError("no day with bars and funding of half of the perps")


def decision_days(first_us: int, last_us: int) -> list[int]:
    """The first decision day and every 7th after it whose first return day is there."""
    return list(range(first_us, last_us, 7 * DAY_US))


def kept(df, G: dict, days: list[int], C: np.ndarray, still: bool = False) -> dict:
    """PLS2's "paper" booking with the weights, funding and cost of each day kept: ret equals simulate()'s. still: a
    decision day without a single scored perp trades nothing and the book drifts on (the second line's rule 2)."""
    from ..experiments import picks_ls_v2_step2 as pls2
    T, Nn = G["C"].shape
    row = {int(d): i for i, d in enumerate(G["days"])}
    by = {int(d[0]): g for d, g in df.partition_by("day", as_dict=True, maintain_order=True).items()}
    days = [d for d in days if not (still and d != days[0] and by.get(int(d)) is None)]
    out = {"ret": np.full(T, np.nan), "fund": np.full(T, np.nan), "cost": np.full(T, np.nan), "W": np.zeros((T, Nn)),
           "names": {}}
    held = np.zeros(Nn)
    for i, d in enumerate(days):
        t = row[int(d)]
        end = min(row[int(days[i + 1])] if i + 1 < len(days) else T - 1, T - 1)
        n = end - t if still else pls2.HORIZON
        a = slice(t + 1, t + n + 1)
        pick = pls2.choose(by.get(int(d)), pls2.K, pls2.N, False)
        w = np.zeros(Nn)
        if pick is not None:
            L, S = pick[0]["perp"].to_list(), pick[1]["perp"].to_list()
            out["names"][rp.dstr(int(d) // DAY_US)] = {"longs": L, "shorts": S}
            np.add.at(w, [G["col"][p] for p in L], LEG)
            np.add.at(w, [G["col"][p] for p in S], -LEG)
        cost = float((np.abs(w - held) * C[t]).sum())
        on = np.flatnonzero(w)
        xp = np.ones((n + 1, Nn))
        xp[1:, on] = G["C"][a][:, on] / G["C"][t, on]
        fund = -(xp[1:] * w * np.where(w != 0, G["F"][a], 0.0)).sum(1)
        U = np.r_[1.0, 1.0 - cost + np.cumsum(((xp[1:] - xp[:-1]) * w).sum(1) + fund)]
        out["ret"][a] = U[1:] / U[:-1] - 1
        out["fund"][a] = fund / U[:-1]
        out["cost"][a] = np.r_[cost, np.zeros(n - 1)]
        out["W"][a] = xp[:-1] * w / U[:-1, None]
        held = xp[-1] * w / U[-1]
    return out


def run_band(scores, perps, first_us: int, last_us: int) -> dict:
    """The band's rule from an empty book: PLS2's own simulate(), its days cut at last_us, and the same with the weights
    kept (which must agree); "still" the second line's booking."""
    import polars as pl

    from ..experiments import picks_ls_v2_step2 as pls2
    ds = decision_days(first_us, last_us)
    pp = perps.filter(pl.col("day") <= last_us)
    G = pls2.grid(pp, rp.dstr(first_us // DAY_US), rp.dstr(ds[-1] // DAY_US + pls2.HORIZON + 1))
    # A 7-day forward return is not asked for: nobody knows it on the decision day, the "paper" booking never reads it.
    df = pls2.frame(scores, pp.with_columns(fwd=pl.lit(0.0)), rp.dstr(ds[-1] // DAY_US))
    C = np.full(G["C"].shape, pls2.BAND_COST)
    ret = pls2.simulate(df, G, pls2.K, pls2.N, False, C, "paper", ds)["ret"]
    k, s = kept(df, G, ds, C), kept(df, G, ds, C, still=True)
    d = float(np.nanmax(np.abs(k["ret"] - ret), initial=0.0))
    if not d <= rp.CHECK_TOL or (np.isnan(k["ret"]) != np.isnan(ret)).any():
        raise RuntimeError(f"the kept-weights run differs from PLS2's by {d}")
    R = np.vstack([np.full(G["C"].shape[1], np.nan), G["C"][1:] / G["C"][:-1] - 1])
    m = (G["days"] > first_us) & (G["days"] <= last_us)
    bars = set(pp["day"].unique().to_list())
    return {"days": G["days"][m], "perps": G["perps"], "ret": ret[m], "fund": k["fund"][m], "cost": k["cost"][m],
            "names": k["names"], "still": {x: s[x][m] for x in ("ret", "fund", "cost", "W")}, "R": R[m],
            "holes": [rp.dstr(d // DAY_US) for d in range(first_us, last_us, DAY_US) if d not in bars]}


def cache_dir() -> Path:
    d = report.REPORTS / "paper_review" / "replay_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def replay(first_decision: str, log=print) -> tuple[dict, dict | None]:
    """(the check, the band over the paper days or None when the check failed) on today's data (heavy)."""
    from ..experiments import picks, picks_ls
    from ..experiments import director_common as dc
    perps = picks_ls.perp_panel(exact=True)
    got: list = []

    def panel():
        if not got:
            got.append(ranked(picks.build_raw(with_perp=True)))
        return got[0]
    c = frozen_check(cache_dir(), perps, panel, log)
    log(f"{BOOK} check: {c}")
    if not c["ok"]:
        return c, None
    first = dc.us(first_decision)
    o = run_band(fold_scores(panel(), first, log), perps, first, last_return_day(perps))
    log(f"{BOOK}: {len(o['days'])} days, {len(o['names'])} rebalances")
    return c, o


def entry(o: dict, first_decision: str, source: str) -> dict:
    """The json's part of the book: the daily series by UTC return day and the names of each decision day."""
    pick = lambda v: [round(float(x), 10) if np.isfinite(x) else None for x in v]      # noqa: E731
    return {"source": source, "first_decision": first_decision, "days": [rp.dstr(int(d) // DAY_US) for d in o["days"]],
            **{k: pick(o[k]) for k in ("ret", "fund", "cost")}, "names": o["names"], "holes": o["holes"]}


def hour_leg(o: dict) -> dict:
    """The second line's replay as gate7_gap's pricing reads it: one leg filled at 00:00 UTC."""
    s = o["still"]
    k = rp.BookHour.leg(o["days"], s["W"], o["R"], None, o["perps"], s["fund"], s["cost"], shift=0)
    days = [int(d) // DAY_US for d in o["days"]]
    return {"ret": dict(zip(days, map(float, s["ret"]))), "fund": k["fund"], "cost": k["cost"],
            "legs": [{"fill_h": 0, "W": k["W"], "R": k["R"]}], "panel": {}, "fallback": k["R"]}


def names_shared(rows: list[dict], rep: dict | None) -> list[dict]:
    """Per rebalance of the journal the legs (perp and side) it shares with the replay's of the day before."""
    out = []
    for r in rows:
        a = legs_of(r)
        n = (rep or {}).get("names", {}).get(rp.dstr(rp.dnum(r["date"]) - 1)) if a else None
        if n:
            b = legs_of({k: " ".join(v) for k, v in n.items()})
            out.append({"date": r["date"], "shared": sum(1 for s in a if b.get(s) == a[s]), "of": len(a)})
    return out


# ---------------------------------------------------------------- the study: whose fit chose the names

def paper_choice(score: dict[str, float], perps, day_us: int, older: bool = False) -> dict[str, float]:
    """lab.paper.picks_ls.pick_book's choice from {spot symbol: score} on the perp panel cut at day_us; the live list,
    which is not stored, is the perps with a bar on that day. older: the perps' last day with bars before day_us, which
    is what the archive holds at the book's run (found after the first numbers, no reason of why() reads it)."""
    import polars as pl

    from ..experiments import picks_ls_v2_step2 as pls2
    if older:
        day_us = perps.filter(pl.col("day") < day_us)["day"].max()
    s = pl.DataFrame({"base": [k.removesuffix("USDT") for k in score], "score": list(score.values())},
                     schema={"base": pl.Utf8, "score": pl.Float64})
    today = perps.filter(pl.col("day") == day_us).select("base", "perp", "adv28", "fund_past")
    g = (s.join(today, on="base", how="inner")
         .drop_nulls(["adv28"]).with_columns(pl.col("fund_past").fill_null(0.0))
         .sort("adv28", descending=True).head(pls2.N).sort("score", descending=True))
    lo, rest = g.head(pls2.K), g.tail(max(g.height - pls2.K, 0)).filter(pl.col("fund_past") >= 0)
    return {**{p: LEG for p in lo["perp"].to_list()}, **{p: -LEG for p in rest.tail(pls2.K)["perp"].to_list()}}


def own_fit(raw, day_us: int) -> dict[str, float]:
    """The paper's recipe on a raw panel cut at day_us: M2 v2 on every row older than 7 days before it, that day
    scored."""
    import lightgbm as lgb
    import polars as pl

    from ..experiments import picks
    feats = picks.FEATURES + picks.PERP_FEATURES
    P = ranked(raw.filter(pl.col("day") <= day_us))
    days, fwd = P["day"].to_numpy(), P["fwd"].to_numpy()
    X, y = P.select(feats).to_numpy().astype(np.float32), P["label"].to_numpy()
    tr = np.isfinite(fwd) & (days < day_us - picks.HORIZON * DAY_US)
    order = np.argsort(days[tr], kind="stable")
    _, group = np.unique(days[tr][order], return_counts=True)
    m = lgb.LGBMRanker(**picks.PARAMS).fit(X[tr][order], y[tr][order].astype(np.int32), group=group)
    today = days == day_us
    return dict(zip(P["symbol"].to_numpy()[today], map(float, m.predict(X[today])))) if today.any() else {}


def recorded_ranks(root: Path | None = None) -> dict[str, dict[str, float]]:
    """{decision day: {spot symbol: the rank M2 v2 gave it inside the paper's run}}."""
    p = (root or ROOT) / "paper" / BOOK / "shadow_m2_lowvol.jsonl"
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
        r = json.loads(line)
        out[rp.dstr(r["day_us"] // DAY_US)] = {s: v[0] for s, v in r["ranks"].items()}
    return out


def why(paper: dict, R: dict, N: dict, O: dict | None, S: dict | None) -> dict[str, str]:  # noqa: E741
    """{leg of the paper the replay lacks: its reason}, in the registered order."""
    out = {}
    for s, w in paper.items():
        if R.get(s) == w:
            continue
        out[s] = (REASONS[0] if N.get(s) == w else REASONS[1] if (O or {}).get(s) == w
                  else REASONS[4] if S is None else REASONS[2] if S.get(s) == w else REASONS[3])
    return out


def same(a: dict, b: dict | None) -> int | None:
    return None if b is None else sum(1 for s, w in a.items() if b.get(s) == w)


def names_study(rows: list[dict], rep: dict, raw, old_raw, perps, ranks: dict, log=print) -> list[dict]:
    from ..experiments import director_common as dc
    out = []
    for r in rows:
        paper = legs_of(r)
        if not paper:
            continue
        day = rp.dstr(rp.dnum(r["date"]) - 1)
        R = legs_of({k: " ".join(v) for k, v in rep["names"].get(day, {}).items()})
        N = paper_choice(own_fit(raw, dc.us(day)), perps, dc.us(day))
        O = None if old_raw is None else paper_choice(own_fit(old_raw, dc.us(day)), perps, dc.us(day))      # noqa: E741
        S = paper_choice(ranks[day], perps, dc.us(day)) if day in ranks else None
        w = why(paper, R, N, O, S)
        out.append({"date": r["date"], "R": same(paper, R), "N": same(paper, N), "O": same(paper, O),
                    "S": same(paper, S), "S_older": None if S is None else
                    same(paper, paper_choice(ranks[day], perps, dc.us(day), older=True)),
                    "ranked": len(ranks.get(day, {})) or None,
                    "panel_coins": raw.filter(raw["day"] == dc.us(day)).height, "why": w})
        log(f"  {r['date']}: {out[-1]}")
    return out


# ---------------------------------------------------------------- the study: what it traded, at which cost, and where

def times(rows: list[dict], root: Path | None = None) -> dict[str, tuple[int, str]]:
    """{date: (the run's time, us, where from)}: the job's log, else the state's start on the first day, else 05:30."""
    from . import gate7_gap as gg
    got = gg.run_times(BOOK, [r["date"] for r in rows], root)
    try:
        st = json.loads(((root or ROOT) / "paper" / BOOK / "state.json").read_text(encoding="utf-8"))
        start = int(datetime.fromisoformat(st["started"]).timestamp() * 1e6)
    except (OSError, ValueError, KeyError):
        start = None
    out = {}
    for d, (t, src) in got.items():
        if src in ("run log", "signal"):
            out[d] = (t, src)
        elif start is not None and start // DAY_US == rp.dnum(d):
            out[d] = (start, "state")
        else:
            out[d] = (rp.dnum(d) * DAY_US + SCHEDULE_US, "schedule")
    return out


def holdings(rows: list[dict], at: dict, bars) -> list[dict]:
    """Per rebalance: its legs, their returns and funding to the next one (the last: to the journal's last run
    with bars for most of them), and the weight traded per perp as a share of the equity after it. "none": perps without
    a bar, held at a return of 0."""
    from .gate7_gap import coin_of
    reb = [i for i, r in enumerate(rows) if legs_of(r)]
    out, old = [], {}
    for k, i in enumerate(reb):
        j = reb[k + 1] if k + 1 < len(reb) else len(rows) - 1
        r, t0, t1 = rows[i], at[rows[i]["date"]][0], at[rows[j]["date"]][0]
        after = rp._f(r, "equity")
        before = after * (1 + rp._f(r, "turnover") * COST)
        new = legs_of(r)
        traded = {s: abs(new.get(s, 0.0) * before - old.get(s, 0.0)) / after for s in {*new, *old}}
        ret = {s: bars.ret(coin_of(s), t0, t1) if j > i else 0.0 for s in new}
        while k + 1 == len(reb) and j > i and 2 * sum(x is None for x in ret.values()) > len(ret):
            j -= 1                                          # the spot bars end before the book's last run
            t1 = at[rows[j]["date"]][0]
            ret = {s: bars.ret(coin_of(s), t0, t1) if j > i else 0.0 for s in new}
        out.append({"date": r["date"], "to": rows[j]["date"], "legs": new, "traded": traded,
                    "turnover": rp._f(r, "turnover"), "none": sorted(s for s, x in ret.items() if x is None),
                    "ret": {s: x or 0.0 for s, x in ret.items()},
                    "fund": {s: bars.funding(coin_of(s), t0, t1) if j > i else 0.0 for s in new},
                    "paper": (rp._f(rows[j], "equity") * (1 + rp._f(rows[j], "turnover") * COST) / before - 1)
                    if j > i else 0.0})
        old = {s: w * before * (1 + out[-1]["ret"][s]) for s, w in new.items()}
    return out


def venue_name(perp: str, venue: str, listed) -> str | None:
    """The venue's listing key of a Binance perp, None when it never listed it."""
    if venue == "hyperliquid":
        from .m4_hl_small import hl_coin
        return hl_coin(perp, listed)
    from .m4_perps import coin_of, kraken_coin
    by = {kraken_coin({"base": v.get("base"), "symbol": k}): k for k, v in listed.items() if k.startswith("PF_")}
    return by.get(coin_of(perp))


def listed_on(v: dict | None, day: str) -> bool:
    """A listings.json entry covers the day: from the day after its opening or first record to a delisted one's last."""
    if not v:
        return False
    first = dstr_us(v["opening_us"]) if v.get("opening_us") else v.get("first_day")
    return bool(first) and first < day and not (v.get("delisted") and v.get("last_day") and day > v["last_day"])


def dstr_us(us: int) -> str:
    return rp.dstr(int(us) // DAY_US)


def half_spreads(venue: str, root: Path | None = None) -> dict[str, dict]:
    """{coin: {"bps": median half spread, "n": snapshots}} of the recorded books in the slot the book runs in."""
    import polars as pl
    frames = []
    for f in sorted(((root or ROOT) / "perps_books" / venue).glob("*.parquet")):
        frames.append(pl.read_parquet(f, columns=["slot_us", "coin", "bid_px", "ask_px"])
                      .filter(pl.col("slot_us") % DAY_US == SLOT_US)
                      .select("coin", b=pl.col("bid_px").list.first(), a=pl.col("ask_px").list.first()))
    if not frames:
        return {}
    d = (pl.concat(frames).filter((pl.col("a") > pl.col("b")) & (pl.col("b") > 0))
         .with_columns(h=(pl.col("a") - pl.col("b")) / (pl.col("a") + pl.col("b")) * 1e4)
         .group_by("coin").agg(bps=pl.col("h").median(), n=pl.len()))
    return {c: {"bps": b, "n": n} for c, b, n in d.iter_rows()}


def book_coin(perp: str, venue: str, books: dict) -> str | None:
    """The coin under which a venue's recorded books hold a perp."""
    if venue == "hyperliquid":
        from .m4_hl_small import hl_coin
        return hl_coin(perp, books)
    from .m4_perps import coin_of
    return coin_of(perp) if coin_of(perp) in books else None


def cost_at(hold: list[dict], venue: str, books: dict) -> dict:
    """The traded weight at the venue's taker plus the recorded half spread; a perp without a book is named with its
    share and stays at the booked 10 bps."""
    taker = VENUES[venue][1]
    total = priced = cost = spread = 0.0
    without: dict[str, float] = {}
    for h in hold:
        for s, w in h["traded"].items():
            total += w
            c = book_coin(s, venue, books)
            if c is None:
                without[s] = without.get(s, 0.0) + w
                cost += w * COST * 1e4
            else:
                priced += w
                spread += w * books[c]["bps"]
                cost += w * (taker + books[c]["bps"])
    return {"taker": taker, "traded": total, "priced_share": priced / total if total else None,
            "half_spread": spread / priced if priced else None,
            "recorded_bps": taker + spread / priced if priced else None, "mean_bps": cost / total if total else None,
            "without": {s: w / total for s, w in sorted(without.items(), key=lambda x: -x[1])}}


def subset(hold: list[dict], keep) -> dict:
    """The paper's return with the legs keep(perp, date) alone, each at its weight and the rest in cash."""
    eq, old, rows = 1.0, {}, []
    for h in hold:
        new = {s: w for s, w in h["legs"].items() if keep(s, h["date"])}
        cost = sum(abs(new.get(s, 0.0) - old.get(s, 0.0)) for s in {*new, *old}) * COST
        r = sum(w * (h["ret"][s] - h["fund"][s]) for s, w in new.items()) - cost
        eq *= 1 + r
        old = {s: w * (1 + h["ret"][s]) / (1 + r) for s, w in new.items()}
        rows.append({"date": h["date"], "legs": len(new), "longs": sum(w > 0 for w in new.values()),
                     "shorts": sum(w < 0 for w in new.values()), "net": sum(new.values()), "ret_pct": r * 100})
    return {"ret_pct": (eq - 1) * 100, "rows": rows}


def reach(hold: list[dict], listings: dict[str, dict]) -> dict:
    """Per venue the listed legs of each rebalance, the paper with them alone, and the perps it never could trade."""
    out = {"all": subset(hold, lambda s, d: True)}
    for v, L in listings.items():
        key = {s: venue_name(s, v, L) for h in hold for s in h["legs"]}
        def on(s, d, key=key, L=L):
            return listed_on(L.get(key[s]) if key[s] else None, d)
        out[v] = {**subset(hold, on),
                  "missing": {h["date"]: [s for s in h["legs"] if not on(s, h["date"])] for h in hold}}
    return out


def study(old_raw: Path | None, log=print, root: Path | None = None) -> dict:
    import polars as pl

    from ..experiments import picks, picks_ls
    from . import gate7_gap as gg
    rows = rp.journal(BOOK, root)
    rep = rp.load_replay()
    book = (rep or {}).get("books", {}).get(BOOK)
    raw = picks.build_raw(with_perp=True)
    perps = picks_ls.perp_panel(exact=True)
    at = times(rows, root)
    hold = holdings(rows, at, gg.Bars(root))
    books = {v: half_spreads(v, root) for v in VENUES}
    base = (root or ROOT) / "free" / "perps_all"
    lst = {v: json.loads((base / v / "listings.json").read_text(encoding="utf-8")) for v in VENUES}
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
            "journal_to": rows[-1]["date"], "check": ((rep or {}).get("check") or {}).get(BOOK),
            "names": names_study(rows, book or {"names": {}}, raw,
                                 None if old_raw is None else pl.read_parquet(old_raw), perps, recorded_ranks(root),
                                 log),
            "costs": {v: cost_at(hold, v, books[v]) for v in VENUES},
            "reach": reach(hold, lst),
            "rebalances": [{"date": h["date"], "to": h["to"], "time": at[h["date"]][1], "turnover": h["turnover"],
                            "rebuilt": sum(h["traded"].values()), "paper_pct": h["paper"] * 100, "no_bar": h["none"]}
                           for h in hold]}


# ---------------------------------------------------------------- the results file

HEAD = """# Gate 7 for picks_ls_v2

Pre-registered in `results/gate7_picks_prereg.md` (committed first). Code: `lab.paper.gate7_picks`, called by
`lab.paper.review_perps`; tests `tests/test_gate7_picks.py`. The tables below the marker are generated.
"""
MARKER = "<!-- generated below by lab.paper.gate7_picks; edit above this line only -->"


def _n(x, f="{:.2f}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(o: dict) -> str:
    md = [f"Generated {o['generated']}, journal to {o['journal_to']}. The stored band back first: {o['check']}.", "",
          "## Legs of the paper found again, of 20", "",
          "| rebalance | R replay | N own recipe today | O the same, old code | S recorded ranks | S with the perp "
          "rows a day older | coins ranked then / on today's panel | why the replay lacks them |", "|---" * 8 + "|"]
    for r in o["names"]:
        c = {k: [s for s, w in r["why"].items() if w == k] for k in REASONS}
        md.append(f"| {r['date']} | {r['R']} | {r['N']} | {_n(r['O'], '{}')} | {_n(r['S'], '{}')} | "
                  f"{_n(r['S_older'], '{}')} | "
                  f"{_n(r['ranked'], '{}')} / {r['panel_coins']} | "
                  + "; ".join(f"{k}: {', '.join(v)}" for k, v in c.items() if v) + " |")
    n = {k: sum(w == k for r in o["names"] for w in r["why"].values()) for k in REASONS}
    md += ["", f"{sum(n.values())} legs of {20 * len(o['names'])} are not the replay's: "
           + ", ".join(f"{v} {k}" for k, v in n.items()) + ".", "", "## The turnover at a venue's cost", "",
           "| venue | taker | recorded half spread | recorded coins | their share of the weight traded | all, the rest "
           "at the booked 10 bps |", "|---|---|---|---|---|---|"]
    for v, c in o["costs"].items():
        md.append(f"| {VENUES[v][0]} | {c['taker']:.1f} | {_n(c['half_spread'])} | {_n(c['recorded_bps'])} bps | "
                  f"{_n(c['priced_share'] and c['priced_share'] * 100, '{:.1f}')} % | {_n(c['mean_bps'])} bps |")
    for v, c in o["costs"].items():
        md += ["", f"Without a book on {VENUES[v][0]}: " + (", ".join(f"{s} ({w * 100:.1f} %)" for s, w in
                                                                     c["without"].items()) or "none") + "."]
    vs = [v for v in o["reach"] if v != "all"]
    md += ["", "## The legs a venue lists (a description, not a rule)", "",
           "| rebalance to | " + " | ".join(f"{VENUES[v][0]}: legs (long, short) | return" for v in vs)
           + " | all 20 legs | journal | turnover journal / rebuilt |", "|---" * (5 + len(vs) * 2 - 1) + "|"]
    for i, b in enumerate(o["rebalances"]):
        cells = []
        for v in vs:
            r = o["reach"][v]["rows"][i]
            cells += [f"{r['legs']} ({r['longs']}, {r['shorts']})", f"{r['ret_pct']:+.2f} %"]
        md.append(f"| {b['date']} to {b['to']} | " + " | ".join(cells)
                  + f" | {o['reach']['all']['rows'][i]['ret_pct']:+.2f} % | {b['paper_pct']:+.2f} % | "
                  f"{b['turnover']:.3f} / {b['rebuilt']:.3f} |")
    md += ["", "Together: " + ", ".join(f"{VENUES[v][0]} {o['reach'][v]['ret_pct']:+.2f} %" for v in vs)
           + f", all 20 legs {o['reach']['all']['ret_pct']:+.2f} % the same way."]
    for v in vs:
        miss: dict[str, int] = {}
        for ss in o["reach"][v]["missing"].values():
            for s in ss:
                miss[s] = miss.get(s, 0) + 1
        md += ["", f"Not listed on {VENUES[v][0]} (rebalances): " + (", ".join(
            f"{s} ({k})" for s, k in sorted(miss.items(), key=lambda x: (-x[1], x[0]))) or "none") + "."]
    nb = sorted({s for b in o["rebalances"] for s in b["no_bar"]})
    md += ["", "Legs without a bar, held at 0 %: " + (", ".join(nb) or "none") + "."]
    return "\n".join(md) + "\n"


def write(o: dict, results: Path | None = None) -> Path:
    d = results or RESULTS
    (d / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    p = d / f"{NAME}.md"
    above = p.read_text(encoding="utf-8").split(MARKER)[0].rstrip() if p.exists() else HEAD.rstrip()
    p.write_text(above + "\n\n" + MARKER + "\n\n" + markdown(o), encoding="utf-8")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    t_0 = time.time()
    log = lambda s: print(f"[{time.time() - t_0:.0f} s] {s}", flush=True)       # noqa: E731
    if "--report" in argv:
        o = json.loads((RESULTS / f"{NAME}.json").read_text(encoding="utf-8"))
    else:
        o = study(Path(argv[argv.index("--old-raw") + 1]) if "--old-raw" in argv else None, log)
    write(o)
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
