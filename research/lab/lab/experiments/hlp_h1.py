"""H1: Hyperliquid's HLP vault as the small account's parking place and benchmark (results/hlp_history_prereg.md).

Fetches HLP's allTime vaultDetails and BTC's daily candles from Hyperliquid's public info endpoint once, computes the
step returns from the P&L over the value before (flows do not count), and judges the five pre-registered rules over
the last 24 months. Writes results/hlp_history.json (the raw series with the fetch time, the numbers) and
results/hlp_history.md. Registers its one trial before the numbers. Reads no key, trades nothing.

  python -m lab.experiments.hlp_h1            fetch, judge, write
  python -m lab.experiments.hlp_h1 --raw F    judge a saved results/hlp_history.json instead of fetching
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/hlp_history_prereg.md"
HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"
API = "https://api.hyperliquid.xyz/info"
DAY_MS = 86_400_000
TRIAL = {"id": "hand:hlp_h1:history", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

# the pre-registered numbers
WINDOW_DAYS = 730
RECENT_DAYS = 365
MIN_ANN = 0.08
WORST_30_MIN = -0.10
WORST_LO, WORST_HI = 28, 45
BTC_CORR_MAX = 0.3
BLOCK, DRAWS, SEED = 5, 2000, 1
INFLATION = 0.04


def post(body: dict):
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch(poster=post) -> dict:
    v = poster({"type": "vaultDetails", "vaultAddress": HLP})
    port = dict(v["portfolio"])["allTime"]
    first = int(port["accountValueHistory"][0][0])
    now = int(time.time() * 1000)
    candles = poster({"type": "candleSnapshot", "req": {"coin": "BTC", "interval": "1d", "startTime": first - 3 * DAY_MS,
                                                        "endTime": now}})
    return {"fetched_ms": now, "vault": HLP, "value": port["accountValueHistory"], "pnl": port["pnlHistory"],
            "btc": [[int(c["t"]), float(c["c"])] for c in candles]}


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def steps(raw: dict) -> dict:
    """Step returns (P&L change over the value before), their times, BTC's return over each step, dropped steps."""
    val = {int(t): float(x) for t, x in raw["value"]}
    pnl = {int(t): float(x) for t, x in raw["pnl"]}
    ts = sorted(set(val) & set(pnl))
    bt = sorted((int(t), float(c)) for t, c in raw["btc"])
    bts = np.array([t for t, _ in bt])
    btc_close = np.array([c for _, c in bt])

    def btc_at(t: int) -> float | None:
        i = int(np.searchsorted(bts, t + DAY_MS, side="right")) - 1     # the daily candle that opened before t closes
        return float(btc_close[i]) if i >= 0 else None

    t_out, r, b, dropped = [ts[0]] if ts else [], [], [], 0
    for a, c in zip(ts, ts[1:]):
        if not val[a] > 0:
            dropped += 1
            continue
        r.append((pnl[c] - pnl[a]) / val[a])
        x, y = btc_at(a), btc_at(c)
        b.append(y / x - 1 if x and y else math.nan)
        t_out.append(c)
    return {"t": t_out, "r": np.array(r), "btc": np.array(b), "dropped": dropped}


def ann(index: float, days: float) -> float:
    return index ** (365.0 / days) - 1 if days > 0 and index > 0 else math.nan


def worst_30(t: list[int], r: np.ndarray) -> float:
    idx = np.concatenate([[1.0], np.cumprod(1 + r)])
    worst = math.inf
    for i in range(len(t)):
        for j in range(i + 1, len(t)):
            d = (t[j] - t[i]) / DAY_MS
            if d > WORST_HI:
                break
            if d >= WORST_LO:
                worst = min(worst, idx[j] / idx[i] - 1)
    return worst if worst < math.inf else math.nan


def band(r: np.ndarray, days: float) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    n = len(r)
    if n < BLOCK:
        return math.nan, math.nan
    out = []
    for _ in range(DRAWS):
        pick = []
        while len(pick) < n:
            s = int(rng.integers(0, n - BLOCK + 1))
            pick.extend(range(s, s + BLOCK))
        out.append(ann(float(np.prod(1 + r[pick[:n]])), days))
    return float(np.percentile(out, 5)), float(np.percentile(out, 95))


def window(s: dict, start_ms: int, end_ms: int) -> dict:
    t = s["t"]
    keep = [i for i in range(1, len(t)) if t[i - 1] >= start_ms and t[i] <= end_ms]
    if not keep:
        return {"steps": 0}
    r, b = s["r"][[i - 1 for i in keep]], s["btc"][[i - 1 for i in keep]]
    tt = [t[keep[0] - 1]] + [t[i] for i in keep]
    days = (tt[-1] - tt[0]) / DAY_MS
    idx = float(np.prod(1 + r))
    ok = np.isfinite(b)
    corr = float(np.corrcoef(r[ok], b[ok])[0, 1]) if ok.sum() > 2 else math.nan
    lo, hi = band(r, days)
    return {"from": _day(tt[0]), "to": _day(tt[-1]), "days": round(days, 1), "steps": len(r), "total": idx - 1,
            "ann": ann(idx, days), "band": [lo, hi], "worst_30": worst_30(tt, r), "btc_corr": corr,
            "worst_step": float(r.min()), "worst_step_to": _day(tt[1 + int(r.argmin())])}


def judge(raw: dict) -> dict:
    s = steps(raw)
    end = s["t"][-1]
    w24 = window(s, end - WINDOW_DAYS * DAY_MS, end)
    w12 = window(s, end - RECENT_DAYS * DAY_MS, end)
    rules = [
        ("annualised above 8 % (24 months)", w24.get("ann", math.nan) > MIN_ANN, w24.get("ann")),
        ("90 % band lower end above 0", w24.get("band", [math.nan])[0] > 0, w24.get("band", [None])[0]),
        ("worst 30 days better than -10 %", w24.get("worst_30", math.nan) > WORST_30_MIN, w24.get("worst_30")),
        ("BTC correlation below 0.3", w24.get("btc_corr", math.nan) < BTC_CORR_MAX, w24.get("btc_corr")),
        ("last 12 months annualised above 8 %", w12.get("ann", math.nan) > MIN_ANN, w12.get("ann")),
    ]
    years = {}
    for y in range(2023, 2027):
        a, b = int(datetime(y, 1, 1, tzinfo=timezone.utc).timestamp() * 1000), \
            int(datetime(y + 1, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        years[str(y)] = window(s, a, b)
    jelly = window(s, int(datetime(2025, 3, 20, tzinfo=timezone.utc).timestamp() * 1000),
                   int(datetime(2025, 4, 15, tzinfo=timezone.utc).timestamp() * 1000))
    return {"prereg": PREREG, "fetched": _day(raw["fetched_ms"]), "dropped": s["dropped"],
            "pass": all(bool(ok) for _, ok, _ in rules),
            "rules": [{"rule": n, "pass": bool(ok), "value": v} for n, ok, v in rules],
            "last_24m": w24, "last_12m": w12, "all": window(s, s["t"][0], end), "years": years,
            "jelly_2025_03": jelly, "inflation": INFLATION}


def pc(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x * 100:+.1f} %"


def markdown(j: dict) -> str:
    w = j["last_24m"]
    out = [f"# H1: HLP as the small account's parking place, result ({j['fetched']})", "",
           f"Pre-registration: `results/hlp_history_prereg.md`. Code: `lab/experiments/hlp_h1.py`; raw series and numbers "
           f"in `results/hlp_history.json`. One trial, `hand:hlp_h1:history`.", "",
           "## Short answer", "",
           f"**{'Pass' if j['pass'] else 'Fail'}.** Over the last 24 months ({w.get('from')} to {w.get('to')}, "
           f"{w.get('steps')} steps) HLP returned {pc(w.get('ann'))} a year (band {pc(w['band'][0])} to "
           f"{pc(w['band'][1])}), worst 30 days {pc(w.get('worst_30'))}, BTC correlation {w.get('btc_corr', math.nan):.2f}; "
           f"the last 12 months {pc(j['last_12m'].get('ann'))} a year.", "",
           "| rule | value | pass |", "|---|---|---|"]
    for r in j["rules"]:
        v = r["value"]
        vs = f"{v:.2f}" if "correlation" in r["rule"] and v is not None else pc(v)
        out.append(f"| {r['rule']} | {vs} | {'yes' if r['pass'] else 'no'} |")
    out += ["", "## Not judged", "", "| window | from | to | steps | total | a year | worst 30 days | BTC corr |",
            "|---|---|---|---|---|---|---|---|"]
    rows = [("all", j["all"])] + list(j["years"].items()) + [("JELLY, 2025-03-20 to 04-15", j["jelly_2025_03"])]
    for name, x in rows:
        if x.get("steps"):
            out.append(f"| {name} | {x['from']} | {x['to']} | {x['steps']} | {pc(x['total'])} | {pc(x['ann'])} | "
                       f"{pc(x['worst_30'])} | {x['btc_corr']:.2f} |")
    out += ["", f"Euro area inflation for comparison: {j['inflation'] * 100:.0f} % a year. Steps dropped (value at or "
            f"below 0 before): {j['dropped']}. Points are about 12 days apart, so a loss inside a step is not seen; "
            "the worst 30 days is a lower bound on the real dip.", "",
            "## What follows", "",
            ("A proposal only: the capital allocator could park unallocated budget in HLP. That needs a deposit "
             "executor and the owner's yes; HLP locks a deposit for 4 days, and the tax treatment of vault income is "
             "unclear (a question for a tax adviser)." if j["pass"] else
             "HLP is the benchmark the small account's books are measured against, nothing more.")]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import metrics
    metrics.register([TRIAL])                                   # before any number
    if "--raw" in argv:
        raw = json.loads(Path(argv[argv.index("--raw") + 1]).read_text())["raw"]
    else:
        raw = fetch()
    j = judge(raw)
    (RESULTS / "hlp_history.json").write_text(json.dumps({"result": j, "raw": raw}, indent=1, default=float))
    (RESULTS / "hlp_history.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
