"""Measurement only: how often the float residue in xs_daily's funding sums decided a pick. 0 new trials, no fix.

fund1 (a day's settlements), fund7 (their rolling sum over 7 rows) and fund_hold are float sums of rates that are
multiples of 1e-8. Equal true sums come out up to about 1e-17 apart, at zero and everywhere else, so coins that tie
(most often at the default rate) are put in an order the data does not hold. The model books read fund1 and fund7 as
cross-sectional ranks, funding_carry sorts on fund7. Here every choice is made twice with the paper books' own
functions: on the stored panel as it is (raw) and with the three columns rounded to 12 decimals (rounded; rounding
after the sum is the same as rounding the stored column).

  python -m lab.experiments.xs_fund_noise --models DIR --out DIR

DIR holds the boosters by name: <book>@<model_trained>.txt. Reads <data>/lab-cache/xs_daily_panel.parquet and
<data>/paper; writes only <out>/xs_fund_noise.json. Nothing is registered, no model is saved.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl

from ..data import ROOT
from ..paper import funding_carry as carry
from ..paper import m4_ls as m4
from . import funding_carry as fce
from . import perps_common as pc
from . import xs_daily as xs

COLS = ("fund1", "fund7", "fund_hold")
DECIMALS = 12
DAY = xs.DAY_US
CFG = {"m4_perps": {"k": 10, "n_liquid": 100, "exit_frac": 0.5}, "m4_hl_small": {"k": 10, "n_liquid": 100, "exit_frac": 0.5},
       "m4_hl_5x5": {"k": 5, "n_liquid": 100, "exit_frac": 0.5}}


def day_us(s: str) -> int:
    return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1e6)


def iso(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


def rounded(P: pl.DataFrame) -> pl.DataFrame:
    return P.with_columns([pl.col(c).round(DECIMALS) for c in COLS])


def live_ranked(P: pl.DataFrame, decision_day: int) -> pl.DataFrame:
    """m4_ls.live_panel's frame from a panel in memory: the decision day of the morning it was built scoreable without
    an entry price, then ranked. (Not the panel's last day: a dead coin is carried 10 days past its last bar.)"""
    P, _ = xs.add_net_labels(P)
    last = pl.col("day") == decision_day
    base = ((pl.col("age") >= xs.MIN_HISTORY_D) & (pl.col("adv28") >= np.log(xs.MIN_ADV_USD + 1))
            & pl.col("r112").is_not_null()).fill_null(False)
    P = P.with_columns(eligible=pl.when(last).then(base).otherwise(pl.col("eligible")))
    disp = P.filter(last & pl.col("eligible"))["r1"].std()
    P = P.with_columns(disp1=pl.when(last).then(pl.lit(disp)).otherwise(pl.col("disp1")))
    return xs.ranked(P.with_columns(adv28_raw=pl.col("adv28"), fund7_raw=pl.col("fund7")))


def journal(book: str) -> list[dict]:
    """The journal's runs, the last row of a day that has two."""
    rows = {r["date"]: r for r in csv.DictReader((ROOT / "paper" / book / "journal.csv").open())}
    return [rows[d] for d in sorted(rows)]


def signs(w: dict[str, float]) -> dict[str, int]:
    return {s: 1 if x > 0 else -1 for s, x in w.items() if x}


def moved(a: dict[str, int], b: dict[str, int]) -> list[str]:
    return sorted(s for s in set(a) | set(b) if a.get(s) != b.get(s))


# ---------------------------------------------------------------- the frame's own size of the matter

def ties(P: pl.DataFrame) -> dict:
    """How many rows of the perp universe the raw sums put apart though their rounded sums are equal."""
    e = P.filter(pl.col("eligible") & pl.col("perp").is_not_null() & pl.col("perp_adv28").is_not_null())
    out = {"rows": e.height, "days": e["day"].n_unique()}
    for c in COLS:
        r = pl.col(c).round(DECIMALS)
        g = e.with_columns(_r=r).group_by("day", "_r").agg(n=pl.len(), u=pl.col(c).n_unique())
        s = g.filter(pl.col("u") > 1)
        z = e.filter((r == 0) & (pl.col(c) != 0))
        out[c] = {"tied_rows": int(g.filter(pl.col("n") > 1)["n"].sum()), "split_rows": int(s["n"].sum()),
                  "split_days": s["day"].n_unique(), "residue_at_zero": z.height,
                  "max_shift": float((e[c] - e[c].round(DECIMALS)).abs().max() or 0.0)}
        a = e.with_columns(x=pl.col(c).rank().over("day") - r.rank().over("day"), n=pl.len().over("day"))
        a = a.with_columns(x=pl.col("x").abs() / (pl.col("n") - 1).clip(1))
        out[c] |= {"rank_shift_mean": float(a["x"].mean()), "rank_shift_max": float(a["x"].max()),
                   "rows_rank_shifted": int((a["x"] > 0).sum())}
    return out


# ---------------------------------------------------------------- the stored runs

def m4_scores(E: pl.DataFrame, booster) -> np.ndarray:
    return booster.predict(E.select(xs.FEATURES).to_numpy().astype(np.float32))


def m4_list(E: pl.DataFrame, booster, d: int, dropped: set[str], cfg: dict, by: str) -> pl.DataFrame:
    """The day's listed candidates best first: the books' own candidates(), less what the journal says was unlisted."""
    live = set(E.filter((pl.col("day") == d) & pl.col("perp").is_not_null())["perp"].to_list())
    c = m4.candidates(E, booster, d, live, cfg=cfg)
    c = c.with_columns(coin=pl.Series([pc.coin_of(p) for p in c["perp"].to_list()], dtype=pl.Utf8))
    return (c.filter(~pl.col(by).is_in(sorted(dropped))).sort("perp_adv28", descending=True)
            .unique("coin", keep="first", maintain_order=True).sort("score", descending=True))


def held_kraken(rows: list[dict]) -> dict[str, tuple[dict, dict]]:
    """{date: (held before, held after)} of m4_perps from the journal's weights."""
    out, prev = {}, {}
    for r in rows:
        now = signs(json.loads(r["weights"]))
        out[r["date"]] = (prev, now)
        prev = now
    return out


def held_hl(book: str, rows: list[dict]) -> dict[str, tuple[dict, dict]]:
    """The same for a Hyperliquid book: today's units walked back through the order files. Keys are Binance perps."""
    d = ROOT / "paper" / book
    st = json.loads((d / "state.json").read_text())
    to_perp = {v: k for k, v in st["perp"].items()}
    units, out = {c: float(u) for c, u in st["units"].items()}, {}
    name = lambda u: {to_perp.get(c, c + "USDT"): (1 if x > 0 else -1) for c, x in u.items() if abs(x) > 1e-9}  # noqa: E731
    for r in reversed(rows):
        f = d / "orders" / f"{r['date']}.json"
        if not f.exists():
            break
        after = dict(units)
        for o in json.loads(f.read_text())["orders"]:
            units[o["coin"]] = units.get(o["coin"], 0.0) - float(o["size"]) * (1 if o["side"] == "buy" else -1)
        out[r["date"]] = (name(units), name(after))
    return out


def replay_m4(book: str, frames: dict[str, pl.DataFrame], models: Path) -> dict:
    """Every stored run whose model still exists: the target on each frame from the holdings of that morning. The
    decision day is the one, one to three days back, whose raw target is nearest the stored book."""
    cfg, rows = CFG[book], journal(book)
    held = held_kraken(rows) if book == "m4_perps" else held_hl(book, rows)
    by, runs, gone = "coin" if book == "m4_perps" else "perp", [], 0
    for r in rows:
        f = models / f"{book}@{r['model_trained']}.txt"
        if not f.exists() or r["date"] not in held:
            gone += 1
            continue
        bst, (before, after) = lgb.Booster(model_file=str(f)), held[r["date"]]
        dropped, best = set(r["dropped_unlisted"].split()), None
        for lag in (1, 2, 3):
            d = day_us(r["date"]) - lag * DAY
            tgt, order = {}, {}
            for n, E in frames.items():
                c = m4_list(E, bst, d, dropped, cfg, by)
                order[n] = c["perp"].to_list()
                tgt[n] = signs(m4.buffer_target(c, {s: x * 0.5 / cfg["k"] for s, x in before.items()}, cfg=cfg))
            if len(order["raw"]) < 2 * cfg["k"]:
                continue
            miss = moved(tgt["raw"], after)
            if best is None or len(miss) < len(best["not_reproduced"]):
                best = {"date": r["date"], "model": r["model_trained"], "decision_day": iso(d), "listed": len(order["raw"]),
                        "listed_stored": int(r["listed_universe"]), "not_reproduced": miss,
                        "traded": moved(before, after),
                        **{f"moved_{n}": moved(tgt["raw"], tgt[n]) for n in frames if n != "raw"},
                        "places_moved": sum(a != b for a, b in zip(order["raw"], order["rounded"]))}
        runs.append(best or {"date": r["date"], "no_candidates": True})
    return {"stored_runs": len(rows), "model_gone": gone, "runs": runs}


def carry_pick(E: pl.DataFrame, d: int, listing: dict[str, str]) -> tuple[pl.DataFrame, dict[str, int]]:
    live = set(E.filter((pl.col("day") == d) & pl.col("perp").is_not_null())["perp"].to_list())
    c = carry.candidates(E, d, live, listing)
    return c, signs(carry.new_tranche(c))


def cut_tie(c: pl.DataFrame, k: int) -> list[int]:
    """[names tied across the long cut, across the short cut] on the rounded score; 0 where the cut is clean."""
    s = c["score"].round(DECIMALS).to_list()
    if len(s) < 2 * k:
        return [0, 0]
    return [s.count(s[a]) if s[a] == s[b] else 0 for a, b in ((k - 1, k), (-k, -k - 1))]


def could_tie(E: pl.DataFrame, d: int, listing: dict[str, str], stored: dict[str, int]) -> list[str]:
    """The stored picks whose rounded fund7 a coin not picked on that side shares, among every listed perp of the day
    (not only the 100 most liquid): empty means no order of ties can have made this choice."""
    x = E.filter((pl.col("day") == d) & pl.col("perp").is_not_null() & pl.col("fund7_raw").is_not_null())
    f = {s: round(v, DECIMALS) for s, v in zip(x["perp"].to_list(), x["fund7_raw"].to_list()) if pc.coin_of(s) in listing}
    return sorted(s for s, side in stored.items() if s in f
                  and any(v == f[s] and stored.get(o) != side for o, v in f.items()))


def replay_carry(frames: dict[str, pl.DataFrame]) -> dict:
    st = json.loads((ROOT / "paper" / "funding_carry" / "state.json").read_text())
    unlisted = {r["date"]: set(r["dropped_unlisted"].split()) for r in journal("m4_perps")}
    runs = []
    for r in journal("funding_carry"):
        listing = {c: s for c, s in st["kraken_listing"]["symbols"].items() if c not in unlisted.get(r["date"], set())}
        stored = {s: 1 for s in r["longs"].split()} | {s: -1 for s in r["shorts"].split()}
        listing |= {pc.coin_of(s): "" for s in stored}
        best, tie = None, {}
        for lag in (1, 2, 3):
            d = day_us(r["date"]) - lag * DAY
            tie[iso(d)] = could_tie(frames["raw"], d, listing, stored)
            got = {n: carry_pick(E, d, listing) for n, E in frames.items()}
            if got["raw"][0].height < 2 * carry.K:
                continue
            miss = moved(got["raw"][1], stored)
            if best is None or len(miss) < len(best["not_reproduced"]):
                best = {"date": r["date"], "decision_day": iso(d), "listed": got["raw"][0].height,
                        "listed_stored": int(r["listed_universe"]), "not_reproduced": miss,
                        **{f"moved_{n}": moved(got["raw"][1], got[n][1]) for n in frames if n != "raw"},
                        "stored_vs_rounded": moved(stored, got["rounded"][1]),
                        "tied_at_cut": cut_tie(got["raw"][0], carry.K)}
        runs.append((best or {"date": r["date"], "no_candidates": True}) | {"could_tie": tie})
    return {"stored_runs": len(runs), "runs": runs}


# ---------------------------------------------------------------- the panel's history

def grid(E: pl.DataFrame, cols: dict[str, np.ndarray], coins: set[str] | None) -> tuple[np.ndarray, list[str], dict]:
    """(days, perps, {name: day x perp}) of the rows with a perp, one perp a coin and day (the most liquid)."""
    f = (E.select("day", "perp", "perp_adv28", "fund7_raw").with_columns(**{k: pl.Series(v) for k, v in cols.items()})
         .filter(pl.col("perp").is_not_null() & pl.col("perp_adv28").is_not_null()))
    if coins is not None:
        ok = {p for p in f["perp"].unique().to_list() if pc.coin_of(p) in coins}
        f = f.filter(pl.col("perp").is_in(sorted(ok)))
    f = f.sort("perp_adv28", descending=True).unique(["day", "perp"], keep="first", maintain_order=True)
    days, perps = np.unique(f["day"].to_numpy()), sorted(f["perp"].unique().to_list())
    i, at = np.searchsorted(days, f["day"].to_numpy()), {p: j for j, p in enumerate(perps)}
    j = np.array([at[p] for p in f["perp"].to_list()])
    out = {}
    for c in ("perp_adv28", *cols):
        m = np.full((len(days), len(perps)), np.nan)
        m[i, j] = f[c].to_numpy()
        out[c] = m
    return days, perps, out


def liquid(M: dict, s: np.ndarray, t: int, n: int) -> np.ndarray:
    idx = np.flatnonzero(np.isfinite(s[t]) & np.isfinite(M["perp_adv28"][t]))
    return idx[np.argsort(-M["perp_adv28"][t, idx], kind="stable")][:n]


def step(order: np.ndarray, w: np.ndarray, k: int, frac: float) -> np.ndarray:
    """buffer_target's membership on one day; w and the answer are -1, 0 or 1 a name."""
    out = np.zeros_like(w)
    if len(order) < 2 * k:
        return out
    x = max(k, int(frac * len(order)))
    top, bot = order[:x], order[-x:]
    out[top[w[top] > 0]] = 1
    out[bot[w[bot] < 0]] = -1
    for side, seq in ((1, order), (-1, order[::-1])):
        for i in seq:
            if (out == side).sum() >= k:
                break
            if out[i] == 0:
                out[i] = side
    return out


def count(diff: np.ndarray, used: np.ndarray, days: np.ndarray, k: int) -> dict:
    """diff: names on the other side or missing a day; the weight share is of the book's 2k names."""
    y = np.array([iso(int(d))[:4] for d in days])
    one = lambda m: {"days": int(m.sum()), "days_moved": int((diff[m] > 0).sum()),                 # noqa: E731
                     "share_days": float((diff[m] > 0).mean()) if m.any() else None,
                     "share_names": float(diff[m].sum() / (2 * 2 * k * m.sum())) if m.any() else None}
    return {"all": one(used), **{a: one(used & (y == a)) for a in np.unique(y[used])}}


def back_m4(frames: dict[str, pl.DataFrame], score: dict[str, np.ndarray], cfg: dict, coins: set[str] | None,
            first: int) -> dict:
    """The fixed model over the panel's days. same_start: both frames choose from the raw path's holdings (what the
    rounding does in one day); own_path: each frame keeps its own holdings (what it adds up to)."""
    k, out, G = cfg["k"], {}, {n: grid(frames[n], {"s": score[n]}, coins) for n in frames}
    days, perps, _ = G["raw"]
    used = days >= first
    for n in [x for x in frames if x != "raw"]:
        assert (G[n][0] == days).all() and G[n][1] == perps
        a = b = np.zeros(len(perps), dtype=int)
        one, own = np.zeros(len(days)), np.zeros(len(days))
        for t in np.flatnonzero(used):
            o = {}
            for f in ("raw", n):
                M = G[f][2]
                idx = liquid(M, M["s"], t, cfg["n_liquid"])
                o[f] = idx[np.argsort(-M["s"][t, idx], kind="stable")]
            if len(o["raw"]) < 2 * k:
                used[t] = False
            na, nb, nc = step(o["raw"], a, k, cfg["exit_frac"]), step(o[n], b, k, cfg["exit_frac"]), \
                step(o[n], a, k, cfg["exit_frac"])
            one[t], own[t] = np.abs(na - nc).sum(), np.abs(na - nb).sum()
            a, b = na, nb
        out[n] = {"same_start": count(one, used, days, k), "own_path": count(own, used, days, k)}
        DAILY[n] = {int(d): x / (4 * k) for d, x, u in zip(days, one, used) if u}
    return out


DAILY: dict[str, dict[int, float]] = {}      # the last back_m4's share of names moved, by day


def back_neutral(frames: dict[str, pl.DataFrame], coins: set[str], first: int) -> dict:
    """perps_neutral's two parts that read funding (its low-vol part does not): the paper form of funding_carry on the
    coins Kraken lists today, three tranches, and m4_perps' days from DAILY; weights START_WEIGHTS."""
    from ..paper.perps_neutral import START_WEIGHTS as SW
    k, out = carry.K, {}
    G = {n: grid(E, {"s": -E["fund7_raw"].to_numpy()}, coins) for n, E in frames.items()}
    days, _, _ = G["raw"]
    pick = {}
    for n, (_, perps, M) in G.items():
        pick[n] = np.zeros((len(days), len(perps)), dtype=int)
        for t in range(len(days)):
            idx = liquid(M, M["s"], t, carry.N_LIQUID)
            if len(idx) >= 2 * k:
                o = idx[np.argsort(-M["s"][t, idx], kind="stable")]
                pick[n][t, o[:k]], pick[n][t, o[::-1][:k]] = 1, -1
    used = (np.abs(pick["raw"]).sum(1) > 0) & (days >= first)
    for n in frames:
        if n == "raw":
            continue
        d = np.abs(pick["raw"] - pick[n])
        held = d.copy()
        for j in range(1, carry.HOLD):
            held[j:] += d[:-j]
        c = held.sum(1) / (4 * k * carry.HOLD)
        m = np.array([DAILY[n].get(int(x), 0.0) for x in days])
        y = np.array([iso(int(x))[:4] for x in days])
        tot = SW["Carry"] * c + SW["M4"] * m
        out[n] = {"carry_picks": count(d.sum(1).astype(float), used, days, k),
                  "neutral": {a: {"days": int(u.sum()), "days_moved": int((tot[u] > 0).sum()),
                                  "share_weight": float(tot[u].mean())}
                              for a, u in [("all", used)] + [(a, used & (y == a)) for a in np.unique(y[used])]}}
    return out


def back_carry(P: dict[str, pl.DataFrame], first: int) -> dict:
    """funding_carry's registered pick (F7, 10/10, 3-day tranches) with the study's own code on each panel."""
    out, W = {}, {}
    for n, p in P.items():
        xs.build_panel = lambda refresh=False, p=p: p
        M, end = fce.load()
        s = M["s_F7"]
        picks = np.zeros(s.shape, dtype=np.int8)
        tied = np.zeros(len(s), dtype=bool)
        for t in range(len(s)):
            idx = liquid(M, s, t, carry.N_LIQUID)
            if len(idx) < 2 * carry.K:
                continue
            v = np.round(s[t, idx], DECIMALS)
            o = idx[np.argsort(-s[t, idx])]
            picks[t, o[:carry.K]], picks[t, o[::-1][:carry.K]] = 1, -1
            v = np.sort(v)[::-1]
            tied[t] = v[carry.K - 1] == v[carry.K] or v[-carry.K] == v[-carry.K - 1]
        b = fce.run_book(M, s, carry.K, carry.HOLD)
        W[n] = (M["days"], picks, tied, fce.net(b, pc.JUDGED), end)
    days, a, tied, ra, end = W["raw"]
    used = (np.abs(a).sum(1) > 0) & (days >= day_us(fce.SEL_FROM))
    sr = lambda x, m: float(np.mean(x[m]) / np.std(x[m]) * np.sqrt(365))                          # noqa: E731
    m = (days >= xs.HOLDOUT) & (days <= end)
    out["days_tied_at_cut"] = int((tied & used).sum())
    for n in P:
        r = W[n][3]
        out[n] = {"sharpe_2024_on": round(sr(r, m), 4)}
        if n != "raw":
            out[n] |= {"picks": count(np.abs(a - W[n][1]).sum(1).astype(float), used, days, carry.K),
                       "corr_with_raw": float(np.corrcoef(ra[m], r[m])[0, 1])}
    return out


# ---------------------------------------------------------------- one refit, thrown away

def refits(frames: dict[str, pl.DataFrame], cfg: dict) -> dict:
    """reg7n fitted today on each frame (not saved), each scoring its own frame: the picks from an empty book on the
    last 30 days with perps, against raw's. A second build of the same data is the yardstick of a normal retrain."""
    top = {}
    for n, E in frames.items():
        y = np.asarray(E["y7n"].to_numpy(), dtype=float)
        tr = np.isfinite(y)
        X = E.select(xs.FEATURES).to_numpy().astype(np.float32)
        s = lgb.LGBMRegressor(**xs.REG_PARAMS).fit(X[tr], y[tr]).predict(X)
        days, perps, M = grid(E, {"s": s}, None)
        sets, zero = [], np.zeros(len(perps), dtype=int)
        for t in range(len(days)):
            idx = liquid(M, M["s"], t, cfg["n_liquid"])
            if len(idx) >= 50:
                sets.append(step(idx[np.argsort(-M["s"][t, idx], kind="stable")], zero, cfg["k"], cfg["exit_frac"]))
        top[n] = np.array(sets[-30:])
    return {n: {"days": len(v), "days_moved": int((np.abs(v - top["raw"]).sum(1) > 0).sum()),
                "names_other": float(np.abs(v - top["raw"]).sum(1).mean() / 2)} for n, v in top.items() if n != "raw"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--refit", action="store_true", help="also fit reg7n once a frame, in memory only")
    a = ap.parse_args(argv)
    src = ROOT / "lab-cache" / "xs_daily_panel.parquet"
    built = int(src.stat().st_mtime)
    yesterday = (built // 86_400 - 1) * DAY                 # the paper books' decision day that morning
    raw = pl.read_parquet(src).filter(pl.col("day") <= yesterday)
    # The same columns from a fresh sum over the same files: what a rebuild alone changes.
    pf = xs.perp_daily().select("day", "perp", *COLS)
    j = raw.select("day", "perp").join(pf, on=["day", "perp"], how="left", maintain_order="left")
    again = raw.with_columns([j[c] for c in COLS])         # every other column shared, not copied
    P = {"raw": raw, "rounded": rounded(raw), "rebuilt": again}
    same = raw.select(COLS).with_columns(**{f"{c}_b": again[c] for c in COLS})
    res = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "panel_rows": raw.height,
           "panel_built": datetime.fromtimestamp(built, timezone.utc).isoformat(), "decision_day": iso(yesterday), "ties": ties(raw),
           "rebuilt_vs_raw": {c: {"rows_other": int((same[c].fill_null(-9) != same[f"{c}_b"].fill_null(-9)).sum()),
                                  "rows_other_rounded": int((same[c].round(DECIMALS).fill_null(-9)
                                                             != same[f"{c}_b"].round(DECIMALS).fill_null(-9)).sum()),
                                  "max": float((same[c] - same[f"{c}_b"]).abs().max() or 0.0)} for c in COLS}}
    print(json.dumps(res, indent=1), flush=True)
    res["back_carry"] = back_carry(P, 0)
    print(json.dumps(res["back_carry"], indent=1), flush=True)
    del raw, again, same, pf, j
    keep = ["day", "symbol", "perp", "perp_adv28", "fund7_raw", "y7n", *xs.FEATURES]
    frames = {n: live_ranked(P.pop(n), yesterday).select(keep) for n in list(P)}
    res["funding_carry"] = replay_carry_from(frames)
    st = json.loads((ROOT / "paper" / "m4_perps" / "state.json").read_text())
    kraken = set(st["kraken_listing"]["symbols"])
    hl = {pc.coin_of(p) for b in ("m4_hl_small",) for p in hl_perps(b, frames["raw"])}
    for b in CFG:
        res[b] = replay_m4(b, frames, a.models)
        f = sorted(a.models.glob(f"{b}@*.txt"))[-1]
        bst = lgb.Booster(model_file=str(f))
        sc = {n: m4_scores(E, bst) for n, E in frames.items()}
        res[b]["back"] = {"model": f.stem, **back_m4(frames, sc, CFG[b], kraken if b == "m4_perps" else hl, xs.FIRST_TEST)}
        if b == "m4_perps":
            res["perps_neutral"] = back_neutral(frames, kraken, xs.FIRST_TEST)
            print("perps_neutral", json.dumps(res["perps_neutral"], indent=1), flush=True)
        res[b]["score_shift_max"] = float(np.abs(sc["raw"] - sc["rounded"]).max())
        gain = dict(zip(bst.feature_name(), bst.feature_importance("gain")))
        tot = sum(gain.values())
        res[b]["gain_share"] = {c: gain[f"Column_{xs.FEATURES.index(c)}"] / tot for c in ("fund1", "fund7")}
        print(b, json.dumps(res[b], indent=1), flush=True)
    if a.refit:
        res["refit"] = refits(frames | {"raw_again": frames["raw"]}, CFG["m4_perps"])
        print(json.dumps(res["refit"], indent=1), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "xs_fund_noise.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0


def replay_carry_from(frames: dict[str, pl.DataFrame]) -> dict:
    out = replay_carry(frames)
    print("funding_carry", json.dumps(out, indent=0), flush=True)
    return out


def hl_perps(book: str, E: pl.DataFrame) -> set[str]:
    """The perps the book's journal never dropped as unlisted: Hyperliquid's list as far as the runs show it."""
    gone = {p for r in journal(book) for p in r["dropped_unlisted"].split()}
    return {p for p in E["perp"].drop_nulls().unique().to_list() if p not in gone}


if __name__ == "__main__":
    sys.exit(main())
