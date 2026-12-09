"""cb_stinkbid_t6 (T6): S1's stink bids, unchanged, on Coinbase's own minutes, 2022-12 to 2026-11.

Pre-registered in results/cb_stinkbid_t6_prereg.md; results in results/cb_stinkbid_t6.md and .json.

    python -m lab.experiments.cb_stinkbid_t6                 Binance twin from <PYTHIA_DATA>/hist/binance_spot/klines_1m
    python -m lab.experiments.cb_stinkbid_t6 --hist DIR      the Binance 1 minute archive somewhere else

Fetches Coinbase Exchange's public 1 minute candles of BTC, ETH and SOL-USD once (no key, paced, kept in memory in
preallocated arrays, nothing written to the lake), runs lab.experiments.stinkbid_s1's functions unchanged on them,
and judges the five pre-registered rules at the owner's eu_entry fees (maker in, maker on a take profit, taker on a
time exit). Reports mid, intro and 9 bps, and the twin on Binance's minutes with the fill match. One trial,
registered before the first candle is fetched. Sends no order.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import director_common as dc
from . import stinkbid_s1 as s1

NAME = "cb_stinkbid_t6"
PREREG = "research/lab/results/cb_stinkbid_t6_prereg.md"
RESULTS = s1.RESULTS
TRIAL = {"id": "hand:cb_stinkbid_t6:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

API = "https://api.exchange.coinbase.com"
COINS = s1.COINS
MIN_US, HOUR_US = s1.MIN_US, s1.HOUR_US
PAGE = 300
LO, HI = s1.VALID
# (maker, taker) per schedule (C1's), and S1's flat 9 bps
SCHEDULES = {"eu_entry": (0.0025, 0.0050), "mid": (0.0040, 0.0060), "intro": (0.0060, 0.0120)}
JUDGED = "eu_entry"
MIN_FILLS, MIN_T, MIN_YEARS, MAX_DD = 50, 2.0, 3, 0.15


def _iso(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- data

def fetch_coin(coin: str, fetch, lo: int = LO, hi: int = HI) -> dict:
    """One coin's Coinbase minutes over [lo, hi) as S1's dict (t, h, l, c), sorted, only minutes Coinbase returned.
    Filled into preallocated arrays by minute index: no per row Python objects."""
    n = (hi - lo) // MIN_US
    h, l, c = np.empty(n), np.empty(n), np.empty(n)
    have = np.zeros(n, dtype=bool)
    a = lo
    while a < hi:
        b = min(hi, a + PAGE * MIN_US)
        q = urllib.parse.urlencode({"granularity": 60, "start": _iso(a), "end": _iso(b - MIN_US)})
        doc = fetch(f"{API}/products/{coin}-USD/candles?{q}")
        if not isinstance(doc, list):
            raise ValueError(f"candles {coin}: unexpected answer")
        if doc:
            r = np.asarray(doc, dtype=float)                    # [time s, low, high, open, close, volume]
            i = (r[:, 0].astype(np.int64) * 1_000_000 - lo) // MIN_US
            ok = (i >= 0) & (i < n)
            i, r = i[ok], r[ok]
            l[i], h[i], c[i] = r[:, 1], r[:, 2], r[:, 4]
            have[i] = True
        a = b
    k = np.flatnonzero(have)
    return {"t": lo + k.astype(np.int64) * MIN_US, "h": h[k], "l": l[k], "c": c[k]}


def cut(m: dict, lo: int = LO, hi: int = HI) -> dict:
    a, b = np.searchsorted(m["t"], [lo, hi])
    return {k: v[a:b] for k, v in m.items()}


# ---------------------------------------------------------------- costs and judging

def fee(how: str, schedule: str) -> float:
    if schedule == "s1":
        return s1.COST
    maker, taker = SCHEDULES[schedule]
    return maker + (maker if how == "tp" else taker)


def priced(fills: list[dict], schedule: str) -> list[dict]:
    return [{**f, "net": f["gross"] - fee(f["how"], schedule)} for f in fills]


def judge(fills: list[dict], ms: dict[str, dict]) -> dict:
    years = []
    for name, a, b in s1.YEARS:
        s = s1.stats([f for f in fills if a <= f["fill_t"] < b])
        years.append({"year": name, **s, "positive": s["fills"] > 0 and s["pnl_usd"] > 0})
    p = s1.stats(fills)
    bk = s1.book(fills, ms, LO, HI)
    last = years[-1]
    rules = [
        {"rule": f"at least {MIN_FILLS} fills", "value": p["fills"], "pass": p["fills"] >= MIN_FILLS},
        {"rule": f"mean net per fill above 0 with t above {MIN_T:g}", "value": p["net_bps"],
         "pass": p["net_bps"] is not None and p["net_bps"] > 0 and p["t"] is not None and p["t"] > MIN_T},
        {"rule": f"at least {MIN_YEARS} of 4 years positive", "value": sum(y["positive"] for y in years),
         "pass": sum(y["positive"] for y in years) >= MIN_YEARS},
        {"rule": "the last year's mean net per fill above 0", "value": last["net_bps"],
         "pass": last["net_bps"] is not None and last["net_bps"] > 0},
        {"rule": f"book drawdown below {MAX_DD:.0%}", "value": bk["dd"], "pass": bk["dd"] < MAX_DD}]
    years_n = (HI - LO) / (365 * 86_400 * 1e6)
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "pooled": p, "book": bk, "years": years,
            "usd_a_year": p["pnl_usd"] / years_n,
            "coins": {c: s1.stats([f for f in fills if f["coin"] == c]) for c in ms},
            "levels": {f"{d:.0%}": s1.stats([f for f in fills if f["level"] == d]) for d in s1.LEVELS}}


def match(cb: list[dict], bn: list[dict]) -> dict:
    """Fills in the same coin, level and hour on both venues; gross per fill of the matched ones on each."""
    def key(f):
        return (f["coin"], f["level"], f["fill_t"] - f["fill_t"] % HOUR_US)
    a, b = {key(f): f for f in cb}, {key(f): f for f in bn}
    both = sorted(set(a) & set(b))
    g = (lambda d: float(np.mean([d[k]["gross"] for k in both]) * 1e4) if both else None)
    return {"both": len(both), "only_coinbase": len(set(a) - set(b)), "only_binance": len(set(b) - set(a)),
            "both_gross_bps_coinbase": g(a), "both_gross_bps_binance": g(b)}


def no_bid_hours(m: dict) -> int:
    hr = s1.hours(m)
    span = (HI - LO) // HOUR_US
    return int(span - np.count_nonzero(~np.isnan(hr["ref"])))


def study(fetch=None, register=None, cb: dict | None = None, bn: dict | None = None, hist: Path | None = None) -> dict:
    if register is not None:
        register([TRIAL])                                       # before the first candle
    if cb is None:
        cb = {c: fetch_coin(c, fetch) for c in COINS}
    if bn is None:
        bn = {c: cut(s1.load(c, hist, HI)) for c in COINS}
    gross_cb, gross_bn = s1.run_all(cb, 0.0), s1.run_all(bn, 0.0)
    out = {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "judged": JUDGED,
           "minutes": {c: {"coinbase": int(len(cb[c]["t"])), "binance": int(len(bn[c]["t"])),
                           "hours_without_bid_coinbase": no_bid_hours(cb[c])} for c in COINS},
           "schedules": {}}
    for s in list(SCHEDULES) + ["s1"]:
        out["schedules"][s] = {"coinbase": judge(priced(gross_cb, s), cb), "binance": judge(priced(gross_bn, s), bn)}
    out["match"] = match(gross_cb, gross_bn)
    j = out["schedules"][JUDGED]["coinbase"]
    out["pass"], out["rules"] = j["pass"], j["rules"]
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# cb_stinkbid_t6 (T6): S1's stink bids on Coinbase's own minutes

Pre-registered in `results/cb_stinkbid_t6_prereg.md` (committed before the code). Code: `lab.experiments.cb_stinkbid_t6`,
tests `tests/test_cb_stinkbid_t6.py`. Paper only, history only, no order. The part below the marker is generated.
"""

LABEL = {"eu_entry": "eu_entry (0.25 % maker, 0.50 % taker)", "mid": "mid (0.40 / 0.60 %)",
         "intro": "intro (0.60 / 1.20 %)", "s1": "S1's 9 bps a round trip"}


def _n(x, f: str = "{:.1f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def _rowset(j: dict) -> list[dict]:
    rows = [{"": "all", **j["pooled"]}] + [{"": y["year"], **y} for y in j["years"]] + \
           [{"": c, **v} for c, v in j["coins"].items()] + [{"": lv, **v} for lv, v in j["levels"].items()]
    return [{"": r[""], "fills": r["fills"], "net bps": _n(r["net_bps"], "{:+.1f}"),
             "gross bps": _n(r["gross_bps"], "{:+.1f}"), "t": _n(r["t"], "{:.2f}"),
             "take profit": _n(None if r["tp_share"] is None else r["tp_share"] * 100, "{:.0f} %"),
             "net USD": _n(r["pnl_usd"], "{:+.2f}")} for r in rows]


COLS = ["", "fills", "net bps", "gross bps", "t", "take profit", "net USD"]


def markdown(o: dict) -> str:
    md = ["Coinbase Exchange's public 1 minute candles of BTC, ETH and SOL-USD, 2022-12-01 to 2026-11-30, fetched once: " +
          "; ".join(f"{c} {v['coinbase']:,} minutes ({v['hours_without_bid_coinbase']:,} hours without a bid)"
                    for c, v in o["minutes"].items()) +
          f". The twin: Binance spot's minutes from the lake. S1's rule unchanged. One trial, `{o['trial']}`.\n"]
    md.append(f"**Verdict: {'PASS' if o['pass'] else 'FAIL'}** (Coinbase's minutes, {LABEL[JUDGED]})\n")
    md.append(dc.table([{"rule": r["rule"], "value": _n(r["value"], "{:.2f}") if isinstance(r["value"], float)
                         else str(r["value"]), "pass": r["pass"]} for r in o["rules"]], ["rule", "value", "pass"]))
    j = o["schedules"][JUDGED]["coinbase"]
    md.append(f"\n90 USD book: drawdown {j['book']['dd'] * 100:.1f} % (deepest on {j['book']['dd_at']}), equity at the "
              f"end {j['book']['end_equity']:.2f} USD, {j['usd_a_year']:+.2f} USD a year.\n")
    m = o["match"]
    md.append(f"Fill match (coin, level, hour): {m['both']} on both venues, {m['only_coinbase']} only on Coinbase, "
              f"{m['only_binance']} only on Binance; gross per matched fill {_n(m['both_gross_bps_coinbase'], '{:+.1f}')}"
              f" bps on Coinbase against {_n(m['both_gross_bps_binance'], '{:+.1f}')} on Binance.\n")
    md.append("| fees | Coinbase fills | Coinbase net bps | t | years positive | last year bps | Binance fills | "
              "Binance net bps |\n|---|---|---|---|---|---|---|---|")
    for s, v in o["schedules"].items():
        a, b = v["coinbase"], v["binance"]
        md.append(f"| {LABEL[s]} | {a['pooled']['fills']} | {_n(a['pooled']['net_bps'], '{:+.1f}')} | "
                  f"{_n(a['pooled']['t'], '{:.2f}')} | {sum(y['positive'] for y in a['years'])} | "
                  f"{_n(a['years'][-1]['net_bps'], '{:+.1f}')} | {b['pooled']['fills']} | "
                  f"{_n(b['pooled']['net_bps'], '{:+.1f}')} |")
    for venue in ("coinbase", "binance"):
        md.append(f"\n## {venue.capitalize()}'s minutes, {LABEL[JUDGED]}\n")
        md.append(dc.table(_rowset(o["schedules"][JUDGED][venue]), COLS))
    md.append("\n## What follows\n")
    md.append("Pass: C1 stays as it is; S1 earned after the owner's fees on Coinbase's own book. Nothing is switched."
              if o["pass"] else
              "Fail: C1 keeps recording as a measurement; the rule did not earn after the owner's fees on Coinbase's "
              "history, which weighs against arming `cb_live`. No level, coin, fee, window or variant is tried after "
              "these numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import data, metrics
    from ..collect import pit
    argv = sys.argv[1:] if argv is None else argv
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    metrics.register([TRIAL])                                   # before the first candle
    o = study(fetch=pit.paced(0.15), hist=hist)
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
