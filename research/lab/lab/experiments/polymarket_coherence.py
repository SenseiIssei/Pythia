"""Polymarket coherence gaps on the recorded books: an exclusive event's YES set and NO set, a market's YES and NO, and
nested ladders, every leg bought at the recorded asks at 10, 50 and 100 USD. A paper study only.

Pre-registered in results/polymarket_coherence_prereg.md; results in results/polymarket_coherence.md.

    PYTHIA_REPORTS=<scratch> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.polymarket_coherence [--no-register]
    ... python -m lab.experiments.polymarket_coherence --report      results/polymarket_coherence.md again

Reads <pm>/books and <pm>/live of every recorded day (one snapshot a day, the same timestamp in both), the outcomes
in <pm>/forecasts/resolved.json and <pm>/resolved/markets, and the study panel <pm>/cache/panel.parquet up to
2026-06-30. A unit is one structure on one snapshot day; a set is one share of each of its legs. The fill walks the
legs' asks together while the marginal set (asks plus taker fees) costs less than the payoff after a 1 % haircut and
the outlay fits the capital; a leg needs the market's minimum size and 1 USD. 13 counted trials into the registry it
is given. PAPER ONLY: no order, no signing, no wallet, no key, no endpoint; nothing is fetched.
"""

from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..polymarket import book as B, store
from . import director_common as dc

NAME = "polymarket_coherence"
PREREG = "results/polymarket_coherence_prereg.md"
KINDS = ("event_yes", "event_no", "binary", "nested")
CAPITAL = (10, 50, 100)
JUDGED_C = 50
HAIRCUT = 0.01                    # of the gross payoff: a disputed or voided resolution
MIN_USD, MIN_SHARES = B.MIN_USD, B.MIN_SHARES
EVENTS_A_WEEK, MEDIAN_NET_USD, RESOLVED_SHARE, MIN_RESOLVED = 3.0, 5.0, 0.95, 10
WEEK_MIN_DAYS = 5
PANEL_CUT_S = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp())
DAY_MS = 86_400_000
EPS = 1e-9
TRIALS = [{"id": f"hand:pmcoh:{k}:c{c}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}
          for k in KINDS for c in CAPITAL] + \
         [{"id": "hand:pmcoh:panel", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]

# ---------------------------------------------------------------- ladders from the questions

UP = ("reach", "above", "over", "more than", "greater than", "at least", "hit", "exceed")
DOWN = ("dip to", "below", "under", "less than", "fall to", "drop to")
NUM = re.compile(r"([+-]?)\$?(\d[\d,]*(?:\.\d+)?)([kmb](?![a-z]))?", re.I)
SCALE = {"k": 1e3, "m": 1e6, "b": 1e9}


def rung(question: str, outcome_a: str | None = None) -> tuple[str, float, str] | None:
    """(template, value, "up" or "down") of a ladder question, else None. The first number preceded by a direction
    phrase is the rung; `Spread: Team (-3.5)` is up in minus the handicap, an `O/U` (or `Over/Under`) line up when YES
    is Over."""
    q = question or ""
    for m in NUM.finditer(q):
        pre = q[:m.start()].lower().rstrip()
        sign, digits, suf = m.group(1), m.group(2).replace(",", ""), (m.group(3) or "").lower()
        try:
            v = float(digits) * SCALE.get(suf, 1.0)
        except ValueError:
            continue
        way = None
        if pre.endswith(("o/u", "over/under")):          # one line type: up when YES is Over, never "under"
            way = "up" if (outcome_a or "").strip().lower() == "over" else None
        elif pre.endswith("(") and q.lower().startswith("spread:"):
            way, v = "up", -(v if sign != "-" else -v)
        else:
            p = pre.rstrip("$").rstrip()
            if any(p.endswith(w) for w in UP):
                way = "up"
            elif any(p.endswith(w) for w in DOWN):
                way = "down"
        if way:
            return q[:m.start()] + "#" + q[m.end():] + f" | {outcome_a or ''}", v, way
    return None


# ---------------------------------------------------------------- the fill

def fee(px: float, rate: float, expo: float) -> float:
    return B.fee_per_share(px, rate, expo)


def walk(legs: list[dict], payoff: float, budget: float | None, marginal_stop: bool = True,
         n_max: float | None = None) -> dict:
    """Buy sets along every leg's asks at once. A leg is {"asks": [(px, sz)], "rate", "expo"}. While the marginal
    set (the legs' current asks plus fees) costs under payoff x (1 - haircut) (unless marginal_stop is off) and the
    outlay fits the budget and n_max. Returns n, outlay, the legs' spend (prices only) and whether depth ran out."""
    lv = [sorted((float(p), float(s)) for p, s in L["asks"] if s > 0 and 0 < p < 1) for L in legs]
    idx, left = [0] * len(legs), [x[0][1] if x else 0.0 for x in lv]
    n = outlay = 0.0
    spend = [0.0] * len(legs)
    target = payoff * (1 - HAIRCUT)
    while True:
        if any(i >= len(x) for i, x in zip(idx, lv)):
            return {"n": n, "outlay": outlay, "spend": spend, "dry": True}
        px = [x[i][0] for i, x in zip(idx, lv)]
        per = sum(p + fee(p, L["rate"], L["expo"]) for p, L in zip(px, legs))
        if marginal_stop and per >= target:
            break
        take = min(left)
        if budget is not None:
            take = min(take, (budget - outlay) / per)
        if n_max is not None:
            take = min(take, n_max - n)
        if take <= EPS:
            break
        n += take
        outlay += take * per
        for j, p in enumerate(px):
            spend[j] += take * p
            left[j] -= take
            if left[j] <= EPS:
                idx[j] += 1
                left[j] = lv[j][idx[j]][1] if idx[j] < len(lv[j]) else 0.0
    return {"n": n, "outlay": outlay, "spend": spend, "dry": False}


def min_sets(legs: list[dict]) -> float:
    """The smallest n every leg may be bought at: its minimum size and 1 USD at its own asks."""
    need = []
    for L in legs:
        got = cost = 0.0
        for p, s in sorted((float(p), float(s)) for p, s in L["asks"] if s > 0 and 0 < p < 1):
            if cost + p * s >= MIN_USD:
                got += (MIN_USD - cost) / p
                cost = MIN_USD
                break
            got, cost = got + s, cost + p * s
        need.append(max(float(L.get("min_size") or MIN_SHARES), got if cost >= MIN_USD - EPS else math.inf))
    return max(need) if need else math.inf


def fill(legs: list[dict], payoff: float, capital: float) -> dict:
    """The net of one unit at a capital: the walk; when it stops under the minimums, the smallest allowed n bought
    through the whole walk, executable only when it fits the capital and the depth."""
    w = walk(legs, payoff, capital)
    lo = min_sets(legs)
    if w["n"] + EPS < lo:
        if not math.isfinite(lo):
            return {"n": 0.0, "outlay": 0.0, "net": 0.0, "exec": False}
        w = walk(legs, payoff, None, marginal_stop=False, n_max=lo)
        if w["n"] + EPS < lo or w["outlay"] > capital + EPS:
            return {"n": 0.0, "outlay": 0.0, "net": 0.0, "exec": False}
    net = w["n"] * payoff * (1 - HAIRCUT) - w["outlay"]
    return {"n": w["n"], "outlay": w["outlay"], "net": net, "exec": w["n"] > 0 and net > EPS}


# ---------------------------------------------------------------- the units of one day

def levels(books: pl.DataFrame) -> dict[str, dict[str, list[tuple[float, float]]]]:
    out: dict[str, dict] = {}
    for r in books.iter_rows(named=True):
        out.setdefault(str(r["market_id"]), {})[r["side"]] = [(p, s) for p, s in zip(r["ask_px"] or [],
                                                                                     r["ask_sz"] or []) if s > 0]
    return out


def units(live: pl.DataFrame, books: pl.DataFrame) -> list[dict]:
    """Every structure of one snapshot: {"kind", "uid", "event_id", "legs": [(market_id, side)], "payoff", "end_ms",
    "leg": [the leg dicts]}."""
    asks = levels(books)
    meta = {str(r["id"]): r for r in live.iter_rows(named=True)}
    by_event: dict[str, list[str]] = {}
    for mid, r in meta.items():
        by_event.setdefault(str(r.get("event_id") or mid), []).append(mid)

    def leg(mid: str, side: str) -> dict | None:
        a = (asks.get(mid) or {}).get(side)
        if not a or mid not in meta:
            return None
        r = meta[mid]
        return {"market_id": mid, "side": side, "asks": a, "rate": float(r.get("fee_rate") or 0.0),
                "expo": float(r.get("fee_exponent") or 1.0), "min_size": float(r.get("min_size") or MIN_SHARES)}

    def unit(kind, uid, ev, ls, payoff):
        if any(x is None for x in ls):
            return None
        ends = [meta[x["market_id"]].get("end_ms") for x in ls]
        ends = [e for e in ends if e]
        return {"kind": kind, "uid": uid, "event_id": ev, "legs": [(x["market_id"], x["side"]) for x in ls],
                "payoff": float(payoff), "end_ms": min(ends) if ends else None, "leg": ls}

    out = []
    for ev, mids in sorted(by_event.items()):
        mids = sorted(mids)
        if not all(bool(meta[m].get("neg_risk")) for m in mids):
            continue
        if len(mids) >= 2:                                    # complete as recorded: every live market has a book
            u = unit("event_yes", f"event_yes:{ev}", ev, [leg(m, "yes") for m in mids], 1)
            if u:
                out.append(u)
        no = [leg(m, "no") for m in mids]
        no = [x for x in no if x is not None]
        if len(no) >= 2:
            out.append(unit("event_no", f"event_no:{ev}", ev, no, len(no) - 1))
    for mid in sorted(asks):
        if mid in meta:
            u = unit("binary", f"binary:{mid}", str(meta[mid].get("event_id") or mid), [leg(mid, "yes"),
                                                                                       leg(mid, "no")], 1)
            if u:
                out.append(u)
    ladders: dict[tuple, list[tuple[float, str]]] = {}
    for mid in sorted(asks):
        r = meta.get(mid)
        if r is None:
            continue
        x = rung(r.get("question") or "", r.get("outcome_a"))
        if x:
            ladders.setdefault((str(r.get("event_id") or mid), x[0], x[2]), []).append((x[1], mid))
    for (ev, _, way), rs in sorted(ladders.items()):
        rs = sorted(rs)
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                (vlo, lo), (vhi, hi) = rs[i], rs[j]
                if vlo == vhi:
                    continue
                y, n = (lo, hi) if way == "up" else (hi, lo)  # YES of the wider market, NO of the narrower
                u = unit("nested", f"nested:{y}:{n}", ev, [leg(y, "yes"), leg(n, "no")], 1)
                if u:
                    out.append(u)
    return out


def measure(u: dict, ts: int) -> dict:
    best = sum(min(p for p, _ in L["asks"]) for L in u["leg"])
    depth = walk(u["leg"], u["payoff"], None)
    r = {"kind": u["kind"], "uid": u["uid"], "event_id": u["event_id"], "legs": u["legs"], "payoff": u["payoff"],
         "gross_c": (u["payoff"] - best) * 100, "days_to_end": (u["end_ms"] - ts) / DAY_MS if u["end_ms"] else None,
         "depth_usd": depth["outlay"]}
    for c in CAPITAL:
        f = fill(u["leg"], u["payoff"], c)
        r[f"net{c}"], r[f"out{c}"], r[f"exec{c}"] = f["net"], f["outlay"], f["exec"]
    return r


def day_rows(day: str, live: pl.DataFrame, books: pl.DataFrame) -> list[dict]:
    ts = int(books["ts_ms"][0])
    rows = [measure(u, ts) for u in units(live, books)]
    for r in rows:
        r["day"] = day
    return rows


# ---------------------------------------------------------------- outcomes and summaries

def outcomes() -> dict[str, float]:
    out: dict[str, float] = {}
    for f in sorted(store.path("resolved", "markets").glob("*.parquet")):
        d = store.read_parquet(f)
        if d is not None and "outcome" in d.columns:
            for mid, y in d.select("id", "outcome").iter_rows():
                if y is not None:
                    out[str(mid)] = float(y)
    for mid, r in (store.read_json(store.path("forecasts", "resolved.json"), {}) or {}).items():
        if isinstance(r, dict) and r.get("outcome") is not None:
            out[str(mid)] = float(r["outcome"])
    return out


def realised(legs: list, payoff: float, res: dict[str, float]) -> bool | None:
    """True when the set paid at least what was assumed, None while a leg is open."""
    ys = [res.get(str(m)) for m, _ in legs]
    if any(y is None for y in ys):
        return None
    got = sum(y if s == "yes" else 1.0 - y for (_, s), y in zip(legs, ys))
    return got >= payoff - EPS


def _q(x: list[float], q: float) -> float | None:
    return float(np.quantile(x, q)) if x else None


def runs(days: list[str], present: dict[str, set]) -> dict:
    """Snapshot to snapshot: the share of a day's units still there on the next snapshot, and run lengths."""
    nxt, kept = 0, 0
    for a, b in zip(days, days[1:]):
        nxt += len(present.get(a, set()))
        kept += len(present.get(a, set()) & present.get(b, set()))
    lengths, cur = [], {}
    for d in days:
        now = present.get(d, set())
        for uid in list(cur):
            if uid not in now:
                lengths.append(cur.pop(uid))
        for uid in now:
            cur[uid] = cur.get(uid, 0) + 1
    lengths += list(cur.values())
    return {"next_share": kept / nxt if nxt else None, "run_median": float(np.median(lengths)) if lengths else None,
            "run_max": max(lengths) if lengths else None, "gaps": len(lengths)}


def weeks(days: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for d in days:
        dt = datetime.strptime(d, "%Y-%m-%d")
        out.setdefault(datetime.fromordinal(dt.toordinal() - dt.weekday()).strftime("%Y-%m-%d"), []).append(d)
    return out


def summarise(rows: list[dict], days: list[str], res: dict[str, float]) -> dict:
    full = {w: ds for w, ds in weeks(days).items() if len(ds) >= WEEK_MIN_DAYS}
    out: dict = {}
    for k in KINDS:
        rk = [r for r in rows if r["kind"] == k]
        per_day = {d: [r for r in rk if r["day"] == d] for d in days}
        uniq = {}
        for r in rk:
            uniq[(r["uid"], tuple(map(tuple, r["legs"])))] = r
        ok_all = [realised(r["legs"], r["payoff"], res) for r in uniq.values()]
        s = {"units": len(rk), "distinct": len(uniq), "per_day_units": float(np.mean([len(v) for v in per_day.values()]))
             if days else 0.0,
             "gross_pos_per_day": float(np.mean([sum(r["gross_c"] > 0 for r in v) for v in per_day.values()]))
             if days else 0.0,
             "gross_pos": sum(r["gross_c"] > 0 for r in rk),
             "gross_c_med": _q([r["gross_c"] for r in rk if r["gross_c"] > 0], 0.5),
             "gross_c_p90": _q([r["gross_c"] for r in rk if r["gross_c"] > 0], 0.9),
             "gross_c_all_med": _q([r["gross_c"] for r in rk], 0.5),
             "resolved_all": sum(x is not None for x in ok_all),
             "as_assumed_all": (sum(bool(x) for x in ok_all) / sum(x is not None for x in ok_all))
             if any(x is not None for x in ok_all) else None, "cells": []}
        for c in CAPITAL:
            g = [r for r in rk if r[f"exec{c}"]]
            byday = [sum(r[f"exec{c}"] for r in v) for v in per_day.values()]
            ev_week = [len({r["event_id"] for d in ds for r in per_day[d] if r[f"exec{c}"]}) for ds in full.values()]
            ok = [realised(r["legs"], r["payoff"], res) for r in g]
            nres = sum(x is not None for x in ok)
            net = [r[f"net{c}"] for r in g]
            s["cells"].append({
                "capital": c, "gaps": len(g), "per_day_mean": float(np.mean(byday)) if byday else 0.0,
                "per_day_median": float(np.median(byday)) if byday else 0.0,
                "events_week": float(np.mean(ev_week)) if ev_week else None, "weeks": len(ev_week),
                "net_med": _q(net, 0.5), "net_p90": _q(net, 0.9),
                "net_day_sum": float(sum(net) / len(days)) if days else 0.0,
                "ret_med": _q([r[f"net{c}"] / r[f"out{c}"] for r in g if r[f"out{c}"] > 0], 0.5),
                "days_to_end_med": _q([r["days_to_end"] for r in g if r["days_to_end"] is not None], 0.5),
                "depth_med": _q([r["depth_usd"] for r in g], 0.5), "depth_p90": _q([r["depth_usd"] for r in g], 0.9),
                "resolved": nres, "as_assumed": sum(bool(x) for x in ok) / nres if nres else None,
                "persist": runs(days, {d: {r["uid"] for r in per_day[d] if r[f"exec{c}"]} for d in days})})
        s["reading"] = {c["capital"]: reading(c) for c in s["cells"]}
        out[k] = s
    return out


def reading(c: dict) -> dict:
    miss = []
    if not (c["events_week"] is not None and c["events_week"] >= EVENTS_A_WEEK):
        miss.append(f"net gaps on {_n(c['events_week'])} events a week (bar {EVENTS_A_WEEK:g})")
    if not (c["net_med"] is not None and c["net_med"] >= MEDIAN_NET_USD):
        miss.append(f"median net {_n(c['net_med'], '.2f')} USD (bar {MEDIAN_NET_USD:g})")
    if not (c["resolved"] >= MIN_RESOLVED and c["as_assumed"] is not None and c["as_assumed"] >= RESOLVED_SHARE):
        miss.append(f"{c['resolved']} resolved, {_p(c['as_assumed'])} as assumed (bar {MIN_RESOLVED} and "
                    f"{RESOLVED_SHARE * 100:.0f} %)")
    return {"verdict": "worth a forward look" if not miss else "not worth it at this size", "missing": miss}


# ---------------------------------------------------------------- the panel (descriptive)

def panel_check(panel: pl.DataFrame, questions: pl.DataFrame | None) -> dict:
    """Daily decision prices to 2026-06-30: neg_risk event-days whose sampled YES prices sum above 1, ladder pair-days
    in the wrong order, and resolved neg_risk events with more than one sampled winner."""
    p = panel.filter(pl.col("t_s") < PANEL_CUT_S).with_columns((pl.col("t_s") // 86_400).alias("d")) \
        .sort("t_s").unique(["market_id", "d"], keep="first")
    nr = p.filter(pl.col("neg_risk") > 0.5)
    ev = nr.group_by(["event_id", "d"]).agg(pl.col("p").sum().alias("s"), pl.len().alias("k")).filter(pl.col("k") >= 2)
    over = ev.filter(pl.col("s") > 1.0)
    win = nr.group_by("event_id").agg(pl.col("market_id").n_unique().alias("k"), pl.col("y"), pl.col("market_id"))
    nwin = []
    for k, ys, ms in win.filter(pl.col("k") >= 2).select("k", "y", "market_id").iter_rows():
        first = {}
        for m, y in zip(ms, ys):
            first.setdefault(m, y)
        if all(y is not None for y in first.values()):
            nwin.append(sum(1 for y in first.values() if y >= 0.5))
    o = {"rows": p.height, "event_days": ev.height, "over_share": over.height / ev.height if ev.height else None,
         "over_c_med": _q(((over["s"] - 1) * 100).to_list(), 0.5), "over_c_p90": _q(((over["s"] - 1) * 100).to_list(), 0.9),
         "over5_share": ev.filter(pl.col("s") > 1.05).height / ev.height if ev.height else None,
         "events_resolved": len(nwin), "at_most_one": sum(n <= 1 for n in nwin) / len(nwin) if nwin else None}
    pairs = wrong = 0
    gaps: list[float] = []
    if questions is not None and questions.height:
        rr = {}
        for mid, q, a in questions.select("id", "question", "outcome_a").iter_rows():
            x = rung(q or "", a)
            if x:
                rr[str(mid)] = x
        lp = p.filter(pl.col("market_id").is_in(list(rr)))
        lad: dict[tuple, dict[str, dict]] = {}
        for mid, eid, d, px in lp.select("market_id", "event_id", "d", "p").iter_rows():
            t, v, way = rr[mid]
            lad.setdefault((eid, t, way, d), {})[mid] = (v, px)
        for (_, _, way, _), ms in lad.items():
            xs = sorted(ms.values())
            for i in range(len(xs)):
                for j in range(i + 1, len(xs)):
                    if xs[i][0] == xs[j][0]:
                        continue
                    pairs += 1
                    g = (xs[j][1] - xs[i][1]) if way == "up" else (xs[i][1] - xs[j][1])
                    if g > 0:
                        wrong += 1
                        gaps.append(g * 100)
    o.update({"pair_days": pairs, "wrong_share": wrong / pairs if pairs else None, "wrong_c_med": _q(gaps, 0.5),
              "wrong_c_p90": _q(gaps, 0.9)})
    return o


# ---------------------------------------------------------------- the run

def recorded_days() -> list[str]:
    b = {f.stem for f in store.path("books").glob("*.parquet")}
    return sorted(d for d in b if store.path("live", f"{d}.parquet").exists())


def run(register: bool = True, log=print) -> dict:
    if register:
        metrics.register(TRIALS)                              # before the first number
    days, rows = [], []
    for d in recorded_days():
        bk = store.read_parquet(store.path("books", f"{d}.parquet"))
        lv = store.read_parquet(store.path("live", f"{d}.parquet"))
        if bk is None or lv is None or not bk.height:
            continue
        lv = lv.filter(pl.col("ts_ms") == int(bk["ts_ms"][0])) if "ts_ms" in lv.columns else lv
        days.append(d)
        rows += day_rows(d, lv, bk)
        log(f"{d}: {len(rows)} units so far")
    res = outcomes()
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "pm": str(store.root()), "trials": [t["id"] for t in TRIALS], "days": days, "haircut": HAIRCUT,
               "capital": list(CAPITAL), "outcomes": len(res), "kinds": summarise(rows, days, res)}
    o["top"] = {k: sorted(({kk: r[kk] for kk in ("day", "uid", "event_id", "payoff", "gross_c", "net50", "out50",
                                                 "days_to_end", "depth_usd")}
                           for r in rows if r["kind"] == k and r["exec50"]), key=lambda r: -r["net50"])[:10]
                for k in KINDS}
    pp = store.path("cache", "panel.parquet")
    if pp.exists():
        panel = pl.read_parquet(pp, columns=["market_id", "event_id", "t_s", "p", "neg_risk", "y"])
        qs = store.read_all("resolved/markets")
        o["panel"] = panel_check(panel, qs.select("id", "question", "outcome_a") if qs is not None else None)
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# Polymarket coherence gaps: how often and how large (paper only)

Pre-registered in `results/polymarket_coherence_prereg.md` (committed first). Code:
`lab.experiments.polymarket_coherence`, tests `tests/test_polymarket_coherence.py`. The tables below the marker are
generated.
"""

LABEL = {"event_yes": "Exclusive event, every YES", "event_no": "Exclusive event, every NO",
         "binary": "One market, YES and NO", "nested": "Nested ladder pair"}


def _n(v, f: str = ".1f") -> str:
    return "n/a" if v is None or (isinstance(v, float) and not math.isfinite(v)) else format(v, f)


def _p(v) -> str:
    return "n/a" if v is None else f"{v * 100:.1f} %"


def markdown(o: dict) -> str:
    d = o["days"]
    md = [f"Generated {o['generated']}. Data `{o['pm']}`: {len(d)} snapshot days, {d[0] if d else 'n/a'} to "
          f"{d[-1] if d else 'n/a'}, one a day; outcomes known for {o['outcomes']:,} markets. Haircut "
          f"{o['haircut'] * 100:.0f} % of the payoff; taker fees of each market's recorded schedule; a leg at least "
          f"its minimum size and {MIN_USD:g} USD. Trials: {', '.join(o['trials'])} (counted only); pool "
          f"{o['pool']:,}.\n"]
    md.append("## Frequency and gross size (top of book)\n")
    md.append(dc.table([{"kind": LABEL[k], "units": s["units"], "distinct": s["distinct"],
                         "units a day": _n(s["per_day_units"]), "gross > 0 a day": _n(s["gross_pos_per_day"], ".2f"),
                         "gross > 0": s["gross_pos"], "gross median c": _n(s["gross_c_med"], ".2f"),
                         "gross p90 c": _n(s["gross_c_p90"], ".2f"), "gross median, all c": _n(s["gross_c_all_med"], ".2f"),
                         "resolved": s["resolved_all"], "as assumed": _p(s["as_assumed_all"])}
                        for k, s in o["kinds"].items()],
                       ["kind", "units", "distinct", "units a day", "gross > 0 a day", "gross > 0", "gross median c",
                        "gross p90 c", "gross median, all c", "resolved", "as assumed"]))
    md.append("\nGross: payoff minus the best asks of a set, cents; units: structure-days; distinct: structures with "
              "their legs; as assumed: every distinct unit whose legs all resolved, the set paid at least its "
              "assumed payoff.\n")
    md.append("## After cost, by capital\n")
    rows = []
    for k, s in o["kinds"].items():
        for c in s["cells"]:
            pr = c["persist"]
            rows.append({"kind": LABEL[k], "C": f"{c['capital']} USD", "net gaps": c["gaps"],
                         "a day (mean / median)": f"{_n(c['per_day_mean'], '.2f')} / {_n(c['per_day_median'], '.1f')}",
                         "events a week": _n(c["events_week"], ".2f"),
                         "net USD median / p90": f"{_n(c['net_med'], '.2f')} / {_n(c['net_p90'], '.2f')}",
                         "net a day USD": _n(c["net_day_sum"], ".2f"), "net / outlay": _p(c["ret_med"]),
                         "days to end": _n(c["days_to_end_med"]),
                         "depth USD median / p90": f"{_n(c['depth_med'], '.0f')} / {_n(c['depth_p90'], '.0f')}",
                         "next snapshot": _p(pr["next_share"]),
                         "run days median / max": f"{_n(pr['run_median'])} / {pr['run_max'] or 'n/a'}",
                         "resolved, as assumed": f"{c['resolved']}, {_p(c['as_assumed'])}"})
    md.append(dc.table(rows, ["kind", "C", "net gaps", "a day (mean / median)", "events a week",
                              "net USD median / p90", "net a day USD", "net / outlay", "days to end",
                              "depth USD median / p90", "next snapshot", "run days median / max",
                              "resolved, as assumed"]))
    md.append("\nA net gap: executable at the minimums and positive after fees and the haircut. Events a week: distinct "
              f"events with a net gap, mean over calendar weeks with at least {WEEK_MIN_DAYS} snapshot days. Depth: "
              "what the unit takes while the marginal set still pays, no capital limit, 15 levels. Next snapshot: the "
              "share of a day's net gaps present the next day.\n")
    md.append("## Reading (pre-registered rule; judged at 50 USD)\n")
    for k, s in o["kinds"].items():
        for c, r in s["reading"].items():
            judged = int(c) == JUDGED_C
            md.append(f"- {LABEL[k]}, {c} USD{'' if judged else ' (reported)'}: "
                      + (f"**{r['verdict']}**" if judged else r["verdict"])
                      + ("" if not r["missing"] else ": " + "; ".join(r["missing"])) + ".")
    md.append("\n## The largest net gaps at 50 USD\n")
    top = [dict(r, kind=LABEL[k]) for k, rs in o["top"].items() for r in rs[:5]]
    md.append(dc.table([{"kind": r["kind"], "day": r["day"], "unit": r["uid"], "gross c": _n(r["gross_c"], ".2f"),
                         "net USD": _n(r["net50"], ".2f"), "outlay USD": _n(r["out50"], ".2f"),
                         "days to end": _n(r["days_to_end"]), "depth USD": _n(r["depth_usd"], ".0f")} for r in top],
                       ["kind", "day", "unit", "gross c", "net USD", "outlay USD", "days to end", "depth USD"])
              if top else "None.")
    if o.get("panel"):
        p = o["panel"]
        md.append("\n## The study panel to 2026-06-30 (descriptive: a history price, no ask, no cost)\n")
        md.append(f"- {p['event_days']:,} neg_risk event-days with at least 2 sampled markets: the YES prices sum above "
                  f"1 on {_p(p['over_share'])} (above 1.05 on {_p(p['over5_share'])}), by {_n(p['over_c_med'], '.1f')} "
                  f"cents median, {_n(p['over_c_p90'], '.1f')} at the 90th percentile.")
        md.append(f"- {p['pair_days']:,} ladder pair-days: in the wrong order on {_p(p['wrong_share'])}, by "
                  f"{_n(p['wrong_c_med'], '.1f')} cents median, {_n(p['wrong_c_p90'], '.1f')} at the 90th percentile.")
        md.append(f"- {p['events_resolved']:,} resolved neg_risk events with at least 2 sampled markets: "
                  f"{_p(p['at_most_one'])} with at most one sampled winner.")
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
    (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
