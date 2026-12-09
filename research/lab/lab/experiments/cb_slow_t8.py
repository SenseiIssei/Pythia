"""cb_slow_t8 (T8): breakout_top10, unchanged, on Coinbase's own coins, prices and fees.

Pre-registered in results/cb_slow_t8_prereg.md; results in results/cb_slow_t8.md and .json.

    python -m lab.experiments.cb_slow_t8

Fetches Coinbase Exchange's public daily candles of every USD product once, delisted ones included (no key, paced, only
the coins that ever reach the rule's volume are kept, nothing from 2026-07-01 on asked for), builds W7's daily panel
from them and runs the paper book's own target function on it. Judged 2024-01-01 to 2026-06-30 at the owner's taker
rate and a half spread against BTC held and gated BTC, by T3's five rules. One trial, registered before the first
request. No order, no account.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
from datetime import date, datetime, timezone

import numpy as np
import polars as pl

from . import alpaca_universe as au
from . import cb_listing_t7 as t7
from . import cb_premium_t3 as t3
from . import director_common as dc
from . import fam_common as fc
from . import memecoins as w7

NAME = "cb_slow_t8"
BOOK = "breakout_top10"
PREREG = "research/lab/results/cb_slow_t8_prereg.md"
RESULTS = dc.RESULTS
TRIAL = {"id": f"hand:{NAME}:{BOOK}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

DAY_US = fc.DAY_US
LO, HI = t7.LO, t7.HI                                       # [2019-06-01, 2026-07-01): the lockbox stays shut
TAKER, MAKER, HALF, HALF_STRESS = 0.0050, 0.0025, 0.0005, 0.0020
COSTS = {"taker": TAKER + HALF, "maker": MAKER + HALF, "stress": TAKER + HALF_STRESS}
JUDGED = "taker"
GAP_DAYS, MIN_DAYS = 3, 30
WINDOWS = {"judged": t3.VALID, "before": (fc.IS_START, fc.SPLIT)}
ACCOUNT, MIN_ORDER = 100.0, 1.0


# ---------------------------------------------------------------- data

def fetch_daily(coin: str, fetch, lo: date = LO, hi: date = HI) -> np.ndarray:
    """(days with a trade, 5): day start in us, close, high, low, volume in USD; oldest first."""
    n, rows = t7.idx(hi, lo), []
    for a in range(0, n, t7.PAGE):
        b = min(n, a + t7.PAGE)
        q = urllib.parse.urlencode({"granularity": t7.DAY, "start": f"{t7.day(a, lo)}T00:00:00Z",
                                    "end": f"{t7.day(b - 1, lo)}T00:00:00Z"})
        got = fetch(f"{t7.API}/{coin}-USD/candles?{q}")
        if not isinstance(got, list):
            raise ValueError(f"candles {coin}: unexpected answer")
        rows += [(int(r[0]) * 1_000_000, float(r[4]), float(r[2]), float(r[1]), float(r[5]) * float(r[4]))
                 for r in got if float(r[5]) > 0 and float(r[4]) > 0]
    x = np.array(rows, dtype=float).reshape(-1, 5)
    return x[np.unique(x[:, 0], return_index=True)[1]]


def frames_of(coin: str, x: np.ndarray) -> dict[str, pl.DataFrame]:
    """The coin's segments as W7's frames: more than GAP_DAYS days without a trade start a new coin. Names follow
    the lab's panel (<coin>USDT, earlier segments ~0, ~1), although every price here is in USD."""
    if not len(x):
        return {}
    cut = np.flatnonzero(np.diff(x[:, 0]) > (GAP_DAYS + 1) * DAY_US) + 1
    segs = np.split(x, cut)
    out = {}
    for j, s in enumerate(segs):
        if len(s) < MIN_DAYS:
            continue
        out[f"{coin}USDT" + ("" if j == len(segs) - 1 else f"~{j}")] = pl.DataFrame(
            {"day": s[:, 0].astype(np.int64), "close": s[:, 1], "high": s[:, 2], "low": s[:, 3], "qv": s[:, 4],
             "n": np.ones(len(s))})
    return out


def liquid_once(f: pl.DataFrame) -> bool:
    """Whether any 28 day window could reach the rule's volume; the others can never be picked."""
    s = np.concatenate([[0.0], np.cumsum(f["qv"].to_numpy())])
    k = min(28, len(s) - 1)
    return float((s[k:] - s[:-k]).max()) / 20 >= fc.MIN_ADV_USD


def load(fetch, lo: date = LO, hi: date = HI) -> tuple[fc.Panel, dict]:
    coins = t7.products(fetch(t7.API))
    frames, failed, segments = {}, [], 0
    for c in coins:
        try:
            fs = frames_of(c, fetch_daily(c, fetch, lo, hi))
        except (urllib.error.HTTPError, RuntimeError, ValueError):
            failed.append(c)
            continue
        segments += len(fs)
        frames.update({k: f for k, f in fs.items() if c == "BTC" or liquid_once(f)})
    if len(failed) > t7.MAX_FAILED * len(coins):
        raise RuntimeError(f"{len(failed)} of {len(coins)} products did not answer: nothing is judged")
    return w7.build_panel(frames), {"products": len(coins), "failed": failed, "segments": segments,
                                    "kept": len(frames)}


# ---------------------------------------------------------------- the books

def targets(P: fc.Panel) -> np.ndarray:
    from ..paper.families import breakout_targets           # the paper book's own function
    return breakout_targets(P)


def gated(P: fc.Panel) -> np.ndarray:
    W = np.zeros((P.T, P.N))
    W[:, P.btc] = P.btc_on
    return W


def cut(P: fc.Panel, w: tuple[int, int]) -> np.ndarray:
    return (P.days >= w[0]) & (P.days < w[1])


def same_swing(r: np.ndarray, btc: np.ndarray) -> dict:
    """BTC held with a fixed share of the money, so that it swings as much as r (set in hindsight)."""
    k = float(r.std(ddof=1) / btc.std(ddof=1)) if btc.std() > 0 else 0.0
    return {"share": k, **t3.summary(k * btc)}


def coins_of(P: fc.Panel, held: np.ndarray, m: np.ndarray) -> list[dict]:
    """Each coin's summed daily contribution to the book's gross return in the window, largest first."""
    c = np.zeros_like(held)
    c[1:] = held[:-1] * np.nan_to_num(P.ret[1:])
    by: dict[str, float] = {}
    for j in np.flatnonzero((held[m] > 0).any(0)):
        by[P.bases[j]] = by.get(P.bases[j], 0.0) + float(c[m, j].sum())
    return [{"coin": k, "sum": v} for k, v in sorted(by.items(), key=lambda kv: -kv[1])]


def study(P: fc.Panel, info: dict, pool: dict | None = None) -> dict:
    W = targets(P)
    g, tov, expo, held = au.sim_daily(P, W)
    gl, tl, _, _ = au.sim_daily(P, au.one_day_late(W))
    gg, tg, eg, _ = au.sim_daily(P, gated(P))
    btc = np.nan_to_num(P.ret[:, P.btc])
    r_gate = au.net(gg, tg, TAKER)
    trades = np.abs(held - au.drifted(P, held))
    out = {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "book": BOOK, "costs": COSTS, "judged_cost": JUDGED,
           "data": info, "windows": {}}
    for wname, w in WINDOWS.items():
        m = cut(P, w)
        years = m.sum() / 365
        b, gt = btc[m], r_gate[m]
        res = {"from": t3._day(int(P.days[m][0])), "to": t3._day(int(P.days[m][-1])), "hold": t3.summary(b),
               "gated": {**t3.summary(gt), "time_in": float((eg[m] > 0).mean())}, "costs": {}}
        for cname, cost in COSTS.items():
            r, rl = au.net(g, tov, cost)[m], au.net(gl, tl, cost)[m]
            res["costs"][cname] = {"book": t3.summary(r), "late": t3.summary(rl), "same_swing": same_swing(r, b),
                                   "cost_year": float(cost * tov[m].sum() / years)}
        r = au.net(g, tov, COSTS[JUDGED])[m]
        d = P.days[m]
        res["years"] = [{"year": y, "book": float(np.prod(1 + r[s]) - 1), "gated": float(np.prod(1 + gt[s]) - 1),
                         "hold": float(np.prod(1 + b[s]) - 1)}
                        for y, s in ((y, np.array([t3._day(int(x))[:4] == y for x in d]))
                                     for y in sorted({t3._day(int(x))[:4] for x in d}))]
        t = trades[m]
        t = t[t > 1e-9]
        res.update(turnover_year=float(tov[m].sum() / years), time_in=float((expo[m] > 0).mean()),
                   money_in=float(expo[m].mean()), coins_held=float((held[m] > 0).sum(1).mean()),
                   band_hold=t3.band(r, b), band_gated=t3.band(r, gt), coins=coins_of(P, held, m),
                   orders=int(len(t)), small=float((t * ACCOUNT < MIN_ORDER).mean()) if len(t) else None)
        if wname == "judged":
            judged_r = r
        out["windows"][wname] = res
    j = out["windows"]["judged"]
    bk, lt, hd, gt = j["costs"][JUDGED]["book"], j["costs"][JUDGED]["late"], j["hold"], j["gated"]
    f, p = t3._f, t3._p

    def above(a, b):
        return a is not None and b is not None and a > b
    pos = sum(y["book"] > 0 for y in j["years"])
    out["rules"] = [
        {"rule": "Sharpe above BTC held's and gated BTC's",
         "value": f"{f(bk['sharpe'])} against {f(hd['sharpe'])} and {f(gt['sharpe'])}",
         "pass": above(bk["sharpe"], hd["sharpe"]) and above(bk["sharpe"], gt["sharpe"])},
        {"rule": "yearly return above 0", "value": p(bk["cagr"]), "pass": above(bk["cagr"], 0.0)},
        {"rule": "drawdown below BTC held's", "value": f"{p(bk['dd'])} against {p(hd['dd'])}",
         "pass": above(hd["dd"], bk["dd"])},
        {"rule": "a day late, Sharpe above BTC held's", "value": f"{f(lt['sharpe'])} against {f(hd['sharpe'])}",
         "pass": above(lt["sharpe"], hd["sharpe"])},
        {"rule": "positive in at least 2 of 2024, 2025, 2026 to 06-30", "value": str(pos), "pass": pos >= 2}]
    out["pass"] = all(r["pass"] for r in out["rules"])
    if pool:
        from .. import metrics
        out["dsr"] = {"all": metrics.dsr(judged_r, pool), "n_trials": pool["n_trials"]}
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# cb_slow_t8 (T8): the slow books on Coinbase's own coins, prices and fees

Pre-registered in `results/cb_slow_t8_prereg.md` (committed before the code). Code: `lab.experiments.cb_slow_t8`, tests
`tests/test_cb_slow_t8.py`. Paper only, history only, no order. The part below the marker is generated.
"""

LABEL = {"taker": "taker 0.50 % + 5 bps", "maker": "maker 0.25 % + 5 bps", "stress": "taker 0.50 % + 20 bps"}


def _line(name: str, s: dict) -> dict:
    return {"book": name, "Sharpe": t3._f(s["sharpe"]), "a year": t3._p(s["cagr"]), "max DD": t3._p(s["dd"]),
            "total": t3._p(s["total"])}


def _band(b) -> str:
    return "n/a" if b is None else f"{b[0]:+.2f} to {b[1]:+.2f}"


def markdown(o: dict) -> str:
    i, j = o["data"], o["windows"]["judged"]
    md = [f"Coinbase Exchange's public daily candles of {i['products']} USD products, {LO} to {t7.day(t7.idx(HI) - 1)}, "
          f"fetched once; {len(i['failed'])} did not answer{' (' + ', '.join(i['failed']) + ')' if i['failed'] else ''}; "
          f"{i['segments']} coins with {MIN_DAYS} traded days or more, {i['kept']} of them ever near the rule's volume. "
          f"One trial, `{o['trial']}`.\n",
          f"**Verdict: {'PASS' if o['pass'] else 'FAIL'}** ({BOOK}, {LABEL[JUDGED]}, {j['from']} to {j['to']})\n",
          dc.table(o["rules"], ["rule", "value", "pass"])]
    for wname, title in (("judged", "Judged window"), ("before", "The years before (reported, not judged)")):
        w = o["windows"][wname]
        md.append(f"\n## {title}, {w['from']} to {w['to']}\n")
        rows = []
        for c in COSTS:
            x = w["costs"][c]
            rows += [_line(f"{BOOK}, {LABEL[c]}", x["book"]), _line("the same, a day late", x["late"])]
        x = w["costs"][JUDGED]["same_swing"]
        rows += [_line("BTC held", w["hold"]), _line(f"BTC held with {x['share'] * 100:.0f} % of the money", x),
                 _line(f"gated BTC, {TAKER * 100:.2f} % a switch", w["gated"])]
        md.append(dc.table(rows, ["book", "Sharpe", "a year", "max DD", "total"]))
        md.append(f"\nTurnover {w['turnover_year']:.1f} times the book a year, cost "
                  f"{t3._p(w['costs'][JUDGED]['cost_year'])} a year. Something held on {w['time_in'] * 100:.0f} % of the "
                  f"days, {w['money_in'] * 100:.0f} % of the money invested on average, {w['coins_held']:.1f} coins. 90 % "
                  f"band of the Sharpe difference: {_band(w['band_hold'])} against BTC held, {_band(w['band_gated'])} "
                  f"against gated BTC. {w['orders']} trades, {t3._p(w['small'])} of them under {MIN_ORDER:.0f} USD at "
                  f"{ACCOUNT:.0f} USD.\n")
        md.append(dc.table([{"year": y["year"], BOOK: t3._p(y["book"]), "gated BTC": t3._p(y["gated"]),
                             "BTC held": t3._p(y["hold"])} for y in w["years"]], ["year", BOOK, "gated BTC", "BTC held"]))
        cs = w["coins"]
        best, worst = cs[:6], cs[-4:] if len(cs) > 10 else []
        md.append(f"\nCoins ({len(cs)} held), summed contribution before costs: " +
                  ", ".join(f"{c['coin']} {c['sum'] * 100:+.1f}" for c in best) +
                  (" ... " + ", ".join(f"{c['coin']} {c['sum'] * 100:+.1f}" for c in worst) if worst else "") +
                  " points.")
    if o.get("dsr"):
        md.append(f"\nDSR {o['dsr']['all']:.3f} over {o['dsr']['n_trials']:,} trials.")
    md.append("\n## What follows\n")
    md.append("Pass: a Coinbase paper book is prepared under its own pre-registration, its job switched off." if o["pass"]
              else "Fail: no paper book is prepared; no coin list, cost, window, size or variant is tried after these "
                   "numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics
    from ..collect import pit
    pit.UA = "python-research"                              # this process only: a plain client name
    metrics.register([TRIAL])                               # before the first request
    P, info = load(pit.paced(0.15))
    o = study(P, info, metrics.trial_pool())
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
