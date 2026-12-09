"""cb_perp_t5 (T5): S1's stink bids on Coinbase's US perp-style futures, paper only.

Pre-registered in results/cb_perp_t5_prereg.md; results in results/cb_perp_t5.md and .json.

    python -m lab.experiments.cb_perp_t5                 Binance twin from <PYTHIA_DATA>/hist/binance_spot/klines_1m
    python -m lab.experiments.cb_perp_t5 --hist DIR      the Binance 1 minute archive somewhere else

Fetches the public 1 minute candles of Coinbase Derivatives' nano BTC, ETH and SOL perps once (no key, paced, kept in
preallocated arrays, nothing written to the lake), runs lab.experiments.stinkbid_s1's functions unchanged on them and
judges four pre-registered rules at 10 bps a round trip; reports 20 bps, the spot eu_entry fees, the Binance twin
with the fill match and the capital one contract a level would tie up. Whether the owner may trade these futures is
not settled; this module sends no order and touches no account. One trial, registered before the first candle.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import cb_stinkbid_t6 as t6
from . import director_common as dc
from . import stinkbid_s1 as s1

NAME = "cb_perp_t5"
PREREG = "research/lab/results/cb_perp_t5_prereg.md"
RESULTS = s1.RESULTS
TRIAL = {"id": "hand:cb_perp_t5:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

API = "https://api.coinbase.com/api/v3/brokerage/market/products"
PRODUCTS = {"BTC": "BIP-20DEC30-CDE", "ETH": "ETP-20DEC30-CDE", "SOL": "SLP-20DEC30-CDE"}
MIN_US, HOUR_US = s1.MIN_US, s1.HOUR_US
PAGE = 350


def _us(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1e6)


LO, HI = _us("2025-07-01"), _us("2026-12-01")
COSTS = {"judged": 0.0010, "thin": 0.0020}
JUDGED = "judged"
MIN_FILLS, MIN_T, MAX_DD = 30, 2.0, 0.15
# seen on 2026-12-09 about 10:30 UTC (read-only connector): contract size, price, overnight long margin, funding an hour
SEEN = {"BTC": (0.01, 48810.0, 0.21025, 0.000003), "ETH": (0.1, 1453.5, 0.24125, 0.000004),
        "SOL": (5.0, 60.97, 0.366, -0.000002)}


# ---------------------------------------------------------------- data

def fetch_product(pid: str, fetch, lo: int = LO, hi: int = HI) -> dict:
    """One product's minutes over [lo, hi) as S1's dict (t, h, l, c), only the minutes returned; preallocated."""
    n = (hi - lo) // MIN_US
    h, l, c = np.empty(n), np.empty(n), np.empty(n)
    have = np.zeros(n, dtype=bool)
    a = lo
    while a < hi:
        b = min(hi, a + PAGE * MIN_US)
        q = urllib.parse.urlencode({"start": a // 1_000_000, "end": (b - MIN_US) // 1_000_000,
                                    "granularity": "ONE_MINUTE"})
        doc = fetch(f"{API}/{pid}/candles?{q}")
        rows = doc.get("candles") if isinstance(doc, dict) else None
        if rows is None:
            raise ValueError(f"candles {pid}: unexpected answer")
        for r in rows:
            i = (int(r["start"]) * 1_000_000 - lo) // MIN_US
            if 0 <= i < n:
                l[i], h[i], c[i] = float(r["low"]), float(r["high"]), float(r["close"])
                have[i] = True
        a = b
    k = np.flatnonzero(have)
    return {"t": lo + k.astype(np.int64) * MIN_US, "h": h[k], "l": l[k], "c": c[k]}


# ---------------------------------------------------------------- costs and judging

def fee(how: str, cost: str) -> float:
    return COSTS[cost] if cost in COSTS else t6.fee(how, cost)


def priced(fills: list[dict], cost: str) -> list[dict]:
    return [{**f, "net": f["gross"] - fee(f["how"], cost)} for f in fills]


def span(ms: dict[str, dict]) -> tuple[int, int, int]:
    """First minute, last minute and the middle minute between them, over all products with minutes."""
    firsts = [int(m["t"][0]) for m in ms.values() if len(m["t"])]
    lasts = [int(m["t"][-1]) for m in ms.values() if len(m["t"])]
    a, b = min(firsts), max(lasts)
    mid = a + ((b - a) // 2) // MIN_US * MIN_US
    return a, b, mid


def judge(fills: list[dict], ms: dict[str, dict], window: tuple[int, int, int]) -> dict:
    a, b, mid = window
    halves = []
    for name, x, y in (("first half", a, mid), ("second half", mid, b + MIN_US)):
        s = s1.stats([f for f in fills if x <= f["fill_t"] < y])
        halves.append({"half": name, **s, "positive": s["fills"] > 0 and s["pnl_usd"] > 0})
    p = s1.stats(fills)
    lo = a - a % HOUR_US
    bk = s1.book(fills, ms, lo, b - b % HOUR_US + HOUR_US)
    rules = [
        {"rule": f"at least {MIN_FILLS} fills", "value": p["fills"], "pass": p["fills"] >= MIN_FILLS},
        {"rule": f"mean net per fill above 0 with t above {MIN_T:g}", "value": p["net_bps"],
         "pass": p["net_bps"] is not None and p["net_bps"] > 0 and p["t"] is not None and p["t"] > MIN_T},
        {"rule": "both halves with a positive net P&L sum", "value": sum(h["positive"] for h in halves),
         "pass": all(h["positive"] for h in halves)},
        {"rule": f"book drawdown below {MAX_DD:.0%}", "value": bk["dd"], "pass": bk["dd"] < MAX_DD}]
    years_n = (b - a + MIN_US) / (365 * 86_400 * 1e6)
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "pooled": p, "book": bk, "halves": halves,
            "usd_a_year": p["pnl_usd"] / years_n if years_n > 0 else None,
            "coins": {c: s1.stats([f for f in fills if f["coin"] == c]) for c in ms},
            "levels": {f"{d:.0%}": s1.stats([f for f in fills if f["level"] == d]) for d in s1.LEVELS}}


def capital() -> dict:
    rows = {c: {"contract": size, "notional_usd": size * px, "overnight_margin_usd": size * px * mg,
                "funding_an_hour": fu} for c, (size, px, mg, fu) in SEEN.items()}
    n = len(s1.LEVELS)
    return {"per_coin": rows, "all_levels_notional_usd": n * sum(r["notional_usd"] for r in rows.values()),
            "all_levels_margin_usd": n * sum(r["overnight_margin_usd"] for r in rows.values())}


def study(fetch=None, register=None, fx: dict | None = None, bn: dict | None = None, hist: Path | None = None) -> dict:
    if register is not None:
        register([TRIAL])                                       # before the first candle
    if fx is None:
        fx = {c: fetch_product(p, fetch) for c, p in PRODUCTS.items()}
    window = span(fx)
    if bn is None:
        bn = {c: t6.cut(s1.load(c, hist, HI), window[0], window[1] + MIN_US) for c in PRODUCTS}
    g_fx, g_bn = s1.run_all(fx, 0.0), s1.run_all(bn, 0.0)
    out = {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "judged": JUDGED,
           "window": {"first": t6._iso(window[0]), "last": t6._iso(window[1]), "middle": t6._iso(window[2])},
           "minutes": {c: {"product": PRODUCTS[c], "coinbase_perp": int(len(fx[c]["t"])),
                           "binance": int(len(bn[c]["t"]))} for c in PRODUCTS},
           "costs": {}, "capital": capital()}
    for k in list(COSTS) + ["eu_entry"]:
        out["costs"][k] = {"perp": judge(priced(g_fx, k), fx, window), "binance": judge(priced(g_bn, k), bn, window)}
    out["match"] = t6.match(g_fx, g_bn)
    j = out["costs"][JUDGED]["perp"]
    out["pass"], out["rules"] = j["pass"], j["rules"]
    return out


# ---------------------------------------------------------------- the results file

HEAD = """# cb_perp_t5 (T5): S1's stink bids on Coinbase's US perp-style futures, paper only

Pre-registered in `results/cb_perp_t5_prereg.md` (committed before the code). Code: `lab.experiments.cb_perp_t5`,
tests `tests/test_cb_perp_t5.py`. Paper only, history only, no order. Whether the owner may trade these futures from
Germany is not settled; nothing here answers that. The part below the marker is generated.
"""

LABEL = {"judged": "10 bps a round trip", "thin": "20 bps a round trip",
         "eu_entry": "spot eu_entry (0.25 % maker, 0.50 % taker)"}


def _n(x, f: str = "{:.1f}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def _rowset(j: dict) -> list[dict]:
    rows = [{"": "all", **j["pooled"]}] + [{"": h["half"], **h} for h in j["halves"]] + \
           [{"": c, **v} for c, v in j["coins"].items()] + [{"": lv, **v} for lv, v in j["levels"].items()]
    return [{"": r[""], "fills": r["fills"], "net bps": _n(r["net_bps"], "{:+.1f}"),
             "gross bps": _n(r["gross_bps"], "{:+.1f}"), "t": _n(r["t"], "{:.2f}"),
             "take profit": _n(None if r["tp_share"] is None else r["tp_share"] * 100, "{:.0f} %"),
             "net USD": _n(r["pnl_usd"], "{:+.2f}")} for r in rows]


def markdown(o: dict) -> str:
    w = o["window"]
    md = [f"Coinbase Derivatives' public 1 minute candles, fetched once, {w['first']} to {w['last']} (halves split at "
          f"{w['middle']}): " + "; ".join(f"{v['product']} {v['coinbase_perp']:,} minutes"
                                          for v in o["minutes"].values()) +
          f". The twin: Binance spot's minutes of the same coins and window. S1's rule unchanged. One trial, "
          f"`{o['trial']}`.\n"]
    md.append(f"**Verdict: {'PASS' if o['pass'] else 'FAIL'}** (the perps' minutes, {LABEL[JUDGED]})\n")
    md.append(dc.table([{"rule": r["rule"], "value": _n(r["value"], "{:.2f}") if isinstance(r["value"], float)
                         else str(r["value"]), "pass": r["pass"]} for r in o["rules"]], ["rule", "value", "pass"]))
    j = o["costs"][JUDGED]["perp"]
    md.append(f"\n90 USD book (unlevered): drawdown {j['book']['dd'] * 100:.1f} % (deepest on {j['book']['dd_at']}), "
              f"equity at the end {j['book']['end_equity']:.2f} USD, {_n(j['usd_a_year'], '{:+.2f}')} USD a year.\n")
    m = o["match"]
    md.append(f"Fill match (coin, level, hour): {m['both']} on both, {m['only_coinbase']} only on the perps, "
              f"{m['only_binance']} only on Binance; gross per matched fill {_n(m['both_gross_bps_coinbase'], '{:+.1f}')}"
              f" bps on the perps against {_n(m['both_gross_bps_binance'], '{:+.1f}')} on Binance.\n")
    md.append("| costs | perp fills | perp net bps | t | halves positive | Binance fills | Binance net bps |\n"
              "|---|---|---|---|---|---|---|")
    for k, v in o["costs"].items():
        a, b = v["perp"], v["binance"]
        md.append(f"| {LABEL[k]} | {a['pooled']['fills']} | {_n(a['pooled']['net_bps'], '{:+.1f}')} | "
                  f"{_n(a['pooled']['t'], '{:.2f}')} | {sum(h['positive'] for h in a['halves'])} | "
                  f"{b['pooled']['fills']} | {_n(b['pooled']['net_bps'], '{:+.1f}')} |")
    cap = o["capital"]
    md.append("\n## What one contract a level would tie up (prices seen 2026-12-09)\n")
    md.append(dc.table([{"coin": c, "contract": f"{r['contract']:g}", "notional USD": f"{r['notional_usd']:.0f}",
                         "overnight margin USD": f"{r['overnight_margin_usd']:.0f}",
                         "funding an hour": f"{r['funding_an_hour'] * 100:+.4f} %"}
                        for c, r in cap["per_coin"].items()],
                       ["coin", "contract", "notional USD", "overnight margin USD", "funding an hour"]))
    md.append(f"\nAll three levels of all three coins at once: {cap['all_levels_notional_usd']:,.0f} USD notional, "
              f"{cap['all_levels_margin_usd']:,.0f} USD overnight margin; S1's 10 USD orders do not exist here.")
    for venue, label in (("perp", "The perps' minutes"), ("binance", "Binance's minutes")):
        md.append(f"\n## {label}, {LABEL[JUDGED]}\n")
        md.append(dc.table(_rowset(o["costs"][JUDGED][venue]), t6.COLS))
    md.append("\n## What follows\n")
    md.append("Pass: a note to the owner that the arithmetic works at the promotional rate, with the open permission "
              "question and the contract sizes said plainly; nothing more until that is settled." if o["pass"] else
              "Fail: the futures idea ends here; no level, coin, cost, window or venue is tried after these numbers.")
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
