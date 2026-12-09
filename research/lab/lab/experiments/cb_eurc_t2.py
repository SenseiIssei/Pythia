"""cb_eurc_t2 (T2): EURC-USDC against Coinbase's own euro rate, a mean reversion test against half and half.

Pre-registered in results/cb_eurc_t2_prereg.md; results in results/cb_eurc_t2.md and .json.

    python -m lab.experiments.cb_eurc_t2

Fetches Coinbase Exchange's public 1 minute candles of EURC-USDC and USDC-EUR for 2025-12-01 to 2026-12-01 once (no
key, paced, kept in memory, nothing written to the lake). dev = EURC-USDC close x USDC-EUR close - 1 on the minutes
both have. The book leaves half and half for all EURC at dev <= -10 bps or all USDC at dev >= +10 bps, comes back when
dev crosses 0, and trades at the next common minute's close; judged at 0 % fee plus half a tick, 0.25 % reported. One
trial, registered before the first candle is fetched. Sends no order.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
from datetime import datetime, timezone

import numpy as np

from . import director_common as dc

NAME = "cb_eurc_t2"
PREREG = "research/lab/results/cb_eurc_t2_prereg.md"
RESULTS = dc.RESULTS
TRIAL = {"id": "hand:cb_eurc_t2:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

API = "https://api.exchange.coinbase.com"
PAIRS = ("EURC-USDC", "USDC-EUR")
MIN_US = 60_000_000
PAGE = 300
ENTER = 0.0010
HALF_TICK = 0.00005
FEES = {"zero": 0.0, "maker": 0.0025}
JUDGED = "zero"
MIN_TRIPS, MIN_BPS, MIN_T = 30, 2.0, 2.0


def _us(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1e6)


START, END = _us("2025-12-01"), _us("2026-12-01")
HALVES = [("H1 2025-12 to 2026-05", _us("2025-12-01"), _us("2026-06-01")),
          ("H2 2026-06 to 2026-11", _us("2026-06-01"), _us("2026-12-01"))]


def _iso(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- data

def fetch_pair(pair: str, fetch, lo: int = START, hi: int = END) -> tuple[np.ndarray, np.ndarray]:
    """(minute opens in us, closes) of one product over [lo, hi), sorted, one row a minute."""
    t, c = [], []
    a = lo
    while a < hi:
        b = min(hi, a + PAGE * MIN_US)
        q = urllib.parse.urlencode({"granularity": 60, "start": _iso(a), "end": _iso(b - MIN_US)})
        doc = fetch(f"{API}/products/{pair}/candles?{q}")
        if not isinstance(doc, list):
            raise ValueError(f"candles {pair}: unexpected answer")
        for row in doc:
            ts = int(row[0]) * 1_000_000
            if a <= ts < b:
                t.append(ts)
                c.append(float(row[4]))
        a = b
    t, c = np.asarray(t, dtype=np.int64), np.asarray(c, dtype=float)
    t, i = np.unique(t, return_index=True)
    return t, c[i]


def common(e: tuple[np.ndarray, np.ndarray], u: tuple[np.ndarray, np.ndarray]) -> dict:
    t, ia, ib = np.intersect1d(e[0], u[0], return_indices=True)
    a, b = e[1][ia], u[1][ib]
    return {"t": t, "a": a, "b": b, "dev": a * b - 1}


# ---------------------------------------------------------------- the rule

def desired(dev: np.ndarray) -> np.ndarray:
    """The state after each minute's signal: +1 all EURC (entered cheap), -1 all USDC (entered dear), 0 half and half."""
    out = np.zeros(len(dev), dtype=np.int8)
    s = 0
    for i, x in enumerate(dev):
        if s == 0:
            if x <= -ENTER:
                s = 1
            elif x >= ENTER:
                s = -1
        elif (s == 1 and x >= 0) or (s == -1 and x <= 0):
            s = 0
        out[i] = s
    return out


def weight(s: int) -> float:
    return {1: 1.0, -1: 0.0, 0: 0.5}[int(s)]


def simulate(m: dict, fee: float, lag: int = 1) -> dict:
    """Round trips and their net gains (share of the book) against half and half; trades at the close of the common
    minute `lag` after the signal minute."""
    a, dev, t = m["a"], m["dev"], m["t"]
    n = len(a)
    want = desired(dev)
    held = np.full(n, 0.5)                     # the weight held from the close of minute j to the next close
    for j in range(n):
        k = j - lag
        held[j] = weight(want[k]) if k >= 0 else 0.5
    trips, cur = [], None
    prev = 0.5
    for j in range(n):
        w = held[j]
        if w != prev:                          # a trade at the close of minute j
            cost = abs(w - prev) * (fee + HALF_TICK)
            if cur is not None:                # the way back, or straight into the other side's entry
                cur["net"] -= cost if w == 0.5 else abs(0.5 - prev) * (fee + HALF_TICK)
                cur["exit_t"] = int(t[j])
                trips.append(cur)
                cur = None
            if w != 0.5:
                rest = abs(w - 0.5) * (fee + HALF_TICK)
                cur = {"entry_t": int(t[j]), "signal_t": int(t[max(j - lag, 0)]), "side": "eurc" if w > 0.5 else
                       "usdc", "net": -rest, "dev_part": 0.0, "eur_part": 0.0}
            prev = w
        if cur is not None and j + 1 < n:
            g = (w - 0.5) * (a[j + 1] / a[j] - 1)
            cur["net"] += g
            cur["dev_part"] += (w - 0.5) * (math.log1p(dev[j + 1]) - math.log1p(dev[j]))
            cur["eur_part"] += (w - 0.5) * -(math.log(m["b"][j + 1]) - math.log(m["b"][j]))
    if cur is not None:                        # open at the end: back to half and half at the last close
        cur["net"] -= abs(prev - 0.5) * (fee + HALF_TICK)
        cur["exit_t"] = int(t[-1])
        cur["open"] = True
        trips.append(cur)
    return {"trips": trips}


def stats(trips: list[dict]) -> dict:
    n = len(trips)
    if not n:
        return {"trips": 0, "mean_bps": None, "sum_bps": 0.0, "t": None, "hold_mean_min": None, "hold_max_min": None,
                "dev_part_bps": None, "eur_part_bps": None}
    x = np.array([r["net"] for r in trips])
    sd = x.std(ddof=1) if n > 1 else float("nan")
    hold = np.array([(r["exit_t"] - r["entry_t"]) / MIN_US for r in trips])
    return {"trips": n, "mean_bps": float(x.mean() * 1e4), "sum_bps": float(x.sum() * 1e4),
            "t": float(x.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else None,
            "hold_mean_min": float(hold.mean()), "hold_max_min": float(hold.max()),
            "dev_part_bps": float(np.mean([r["dev_part"] for r in trips]) * 1e4),
            "eur_part_bps": float(np.mean([r["eur_part"] for r in trips]) * 1e4)}


def judge(m: dict) -> dict:
    out = {}
    for fname, fee in FEES.items():
        tr = simulate(m, fee)["trips"]
        late = simulate(m, fee, lag=2)["trips"]
        halves = [{"half": h, **stats([r for r in tr if a <= r["signal_t"] < b])} for h, a, b in HALVES]
        days = (m["t"][-1] - m["t"][0]) / (86_400 * 1e6) if len(m["t"]) > 1 else 0.0
        s = stats(tr)
        out[fname] = {"all": s, "late": stats(late), "halves": halves,
                      "usd_a_year_100": None if not days else s["sum_bps"] / 1e4 * 100 * 365 / days}
    j = out[JUDGED]
    s, lt = j["all"], j["late"]
    rules = [
        {"rule": f"at least {MIN_TRIPS} round trips", "value": s["trips"], "pass": s["trips"] >= MIN_TRIPS},
        {"rule": f"mean net gain per round trip above {MIN_BPS:g} bps", "value": s["mean_bps"],
         "pass": s["mean_bps"] is not None and s["mean_bps"] > MIN_BPS},
        {"rule": "both halves with a positive net gain sum", "value": sum(h["sum_bps"] > 0 for h in j["halves"]),
         "pass": all(h["trips"] > 0 and h["sum_bps"] > 0 for h in j["halves"])},
        {"rule": f"t statistic above {MIN_T:g}", "value": s["t"], "pass": s["t"] is not None and s["t"] > MIN_T},
        {"rule": "one minute late, mean net gain above 0", "value": lt["mean_bps"],
         "pass": lt["mean_bps"] is not None and lt["mean_bps"] > 0}]
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "fees": out}


def study(fetch=None, register=None, pairs: dict | None = None) -> dict:
    if register is not None:
        register([TRIAL])                                       # before the first candle
    if pairs is None:
        pairs = {p: fetch_pair(p, fetch) for p in PAIRS}
    m = common(pairs["EURC-USDC"], pairs["USDC-EUR"])
    ad = np.abs(m["dev"]) * 1e4
    info = {p: {"minutes": int(len(v[0])), "first": _iso(int(v[0][0])) if len(v[0]) else None,
                "last": _iso(int(v[0][-1])) if len(v[0]) else None} for p, v in pairs.items()}
    return {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "pairs": info, "common": int(len(m["t"])),
            "dev_abs_bps": None if not len(ad) else {"median": float(np.median(ad)), "p01": float(np.percentile(ad, 1)),
                                                     "p99": float(np.percentile(ad, 99))},
            "dev_mean_bps": None if not len(ad) else float(np.mean(m["dev"]) * 1e4),
            "minutes_beyond_enter": int(np.sum(ad >= ENTER * 1e4)), "result": judge(m) if len(m["t"]) > 2 else None}


# ---------------------------------------------------------------- the results file

HEAD = """# cb_eurc_t2 (T2): EURC-USDC against Coinbase's own euro rate

Pre-registered in `results/cb_eurc_t2_prereg.md` (committed before the code). Code: `lab.experiments.cb_eurc_t2`,
tests `tests/test_cb_eurc_t2.py`. Paper only, history only, no order. The part below the marker is generated.
"""


def _n(x, f: str = "{:.1f}") -> str:
    return "n/a" if x is None else f.format(x)


def markdown(o: dict) -> str:
    md = ["Coinbase Exchange's public 1 minute candles, fetched once: " + "; ".join(
        f"{p} {v['minutes']:,} minutes ({v['first']} to {v['last']})" for p, v in o["pairs"].items()) +
        f"; {o['common']:,} minutes in both. dev = EURC-USDC x USDC-EUR - 1. One trial, `{o['trial']}`.\n"]
    d = o["dev_abs_bps"]
    if d:
        md.append(f"|dev| in bps: median {d['median']:.2f}, 1st percentile {d['p01']:.2f}, 99th {d['p99']:.2f}; mean "
                  f"dev {o['dev_mean_bps']:+.2f} bps; {o['minutes_beyond_enter']:,} minutes at 10 bps or more.\n")
    j = o["result"]
    if not j:
        md.append("**No result**: too few common minutes.")
        return "\n".join(md)
    md.append(f"**Verdict: {'PASS' if j['pass'] else 'FAIL'}** (at 0 % fee plus half a tick)\n")
    md.append(dc.table([{"rule": r["rule"], "value": _n(r["value"], "{:.2f}") if isinstance(r["value"], float)
                         else str(r["value"]), "pass": r["pass"]} for r in j["rules"]], ["rule", "value", "pass"]))
    for fname, f in j["fees"].items():
        md.append(f"\n## Fee {FEES[fname] * 100:.2f} % plus half a tick\n")
        rows = [{"": "all", **f["all"]}, {"": "one minute late", **f["late"]}] + \
               [{"": h["half"], **h} for h in f["halves"]]
        md.append(dc.table([{"": r[""], "round trips": r["trips"], "mean bps": _n(r["mean_bps"], "{:.2f}"),
                             "sum bps": _n(r["sum_bps"], "{:.1f}"), "t": _n(r["t"], "{:.2f}"),
                             "hold mean (min)": _n(r["hold_mean_min"], "{:.0f}"),
                             "hold max (min)": _n(r["hold_max_min"], "{:.0f}"),
                             "from the deviation (bps)": _n(r["dev_part_bps"], "{:.2f}"),
                             "from the euro (bps)": _n(r["eur_part_bps"], "{:.2f}")} for r in rows],
                           ["", "round trips", "mean bps", "sum bps", "t", "hold mean (min)", "hold max (min)",
                            "from the deviation (bps)", "from the euro (bps)"]))
        md.append(f"\nOn a 100 USD book: {_n(f['usd_a_year_100'], '{:+.2f}')} USD a year.")
    md.append("\n## What follows\n")
    md.append("Pass: only once the owner has seen a 0 % fee on EURC-USDC in the app, a pre-registration for a forward "
              "paper book on both pairs' live minutes; no money." if j["pass"] else
              "Fail: the idea ends here; no threshold, exit, pair, window or cost is tried after these numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import metrics
    from ..collect import pit
    metrics.register([TRIAL])                                   # before the first candle
    o = study(fetch=pit.paced(0.35))
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
