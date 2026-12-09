"""R3: the weekend move of HIP-3 commodity perps, faded over the Monday. A close relative of Q1 (which failed).

Pre-registered in results/hip3_commodity_r3_prereg.md; results in results/hip3_commodity_r3.md and .json.

    PYTHIA_FREE=<lake with hip3_1d> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hip3_commodity_r3 [--no-register]
    python -m lab.experiments.hip3_commodity_r3 --report      results/hip3_commodity_r3.md again from the .json

Q1's functions (lab.experiments.hip3_weekend_q1) on xyz's 8 commodity perps: the weekend move w (Sunday's close over
Friday's, at least 1M USD on the Friday) faded from Monday 00:00 UTC to Monday's close when |w| >= 1 %, funding
received, 24 bps a round trip; weekends whose Friday and Monday the futures trade on, from the first with 3 markets to
2026-06-28. Nothing after 2026-07-01 00:00 UTC is read. One counted trial registered before any number. No account,
key, order or book.
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import hip3_weekend_q1 as q1

NAME = "hip3_commodity_r3"
PREREG = "results/hip3_commodity_r3_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
METALS = ("GOLD", "SILVER", "COPPER", "PLATINUM", "PALLADIUM")
ENERGY = ("CL", "BRENTOIL", "NATGAS")
UNIVERSE = METALS + ENERGY
CLOSED = {date(2026, 4, 3)}                         # Good Friday, the range's only Friday or Monday without CME futures
MIN_MARKETS = 3
FEE_TODAY = {m: 9.0 if m == "GOLD" else 0.9 for m in UNIVERSE}      # xyz's meta on 2026-12-09, beside
BAR = {"weekends": 20, "positions": 60, "mean": 0.0020, "t": 2.0}
TRIALS = [{"id": f"hand:{NAME}:fade", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


def open_day(d: date) -> bool:
    return d.weekday() < 5 and d not in CLOSED


def today_fees(pos: list[dict]) -> list[dict]:
    """The positions at today's fee modes instead of the judged 9 bps."""
    out = []
    for p in pos:
        c = -2 * (FEE_TODAY[p["m"]] + q1.HS) / 1e4
        out.append({**p, "cost": c, "net": p["px"] + p["fund"] + c})
    return out


def reading(s: dict) -> dict:
    rules = [("at least 20 weekends and 60 positions",
              s["weekends"] >= BAR["weekends"] and s["positions"] >= BAR["positions"]),
             ("mean weekend net above 20 bps", s.get("mean", -1) > BAR["mean"]),
             ("t above 2 and weekend bootstrap 5th percentile above 0",
              s.get("t", 0) > BAR["t"] and s.get("boot5", -1) > 0),
             ("both halves positive", all(v > 0 for v in s.get("halves", [-1])))]
    failed = [k for k, v in rules if not v]
    return {"verdict": "not worth it" if failed else "worth a forward paper book",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules], "failed": failed}


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    data = q1.load(free)
    if data["max_ts"] > q1.CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    wk = q1.weekends(data, UNIVERSE, MIN_MARKETS, open_day)
    pos = q1.positions(wk, -1)
    s = q1.summary(pos)
    views = {"mirror (follow)": q1.positions(wk, 1), "|w| at least 0": q1.positions(wk, -1, 0.0),
             "|w| at least 2 %": q1.positions(wk, -1, 0.02), "today's fee modes": today_fees(pos),
             "wide 9 + 14": q1.positions(wk, -1, q1.K, 9.0, 14.0), "metals": [p for p in pos if p["m"] in METALS],
             "energy": [p for p in pos if p["m"] in ENERGY]}
    keep = ("weekends", "positions", "mean", "t", "boot5", "halves", "per_position")
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "free": str(free),
         "trials": [t["id"] for t in TRIALS], "universe": list(UNIVERSE),
         "first_candle": {m: str(min(data["days"][m])) for m in UNIVERSE if data["days"].get(m)},
         "weekends_in_range": len(wk), "first_weekend": wk[0]["sat"] if wk else None,
         "market_weekends": sum(len(e["rows"]) for e in wk), "slope": q1.slope(wk), "summary": s,
         "reading": reading(s), "beside": {k: {x: v for x, v in q1.summary(p).items() if x in keep}
                                           for k, p in views.items()},
         "account": q1.account(pos), "markets": q1.per_market(pos), "weekends": q1.by_weekend(pos),
         "positions": [{k: p[k] for k in ("sat", "m", "w", "px", "fund", "net")} for p in pos],
         "pool": metrics.trial_pool(None)["n_trials"]}
    print(f"fade: {s['weekends']} weekends, {s['positions']} positions, mean {s.get('mean', 0) * 1e4:+.1f} bps, "
          f"t {s.get('t', 0):+.2f}, {o['reading']['verdict']}", flush=True)
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# R3: the weekend move of HIP-3 commodity perps, faded over the Monday

Pre-registered in `results/hip3_commodity_r3_prereg.md` (committed first). Code: `lab.experiments.hip3_commodity_r3` on
Q1's functions (`lab.experiments.hip3_weekend_q1`), data `lab.collect.hip3_1d`, tests
`tests/test_hip3_commodity_r3.py`. The tables below the marker are generated.
"""


def _b(v) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v * 1e4:+.1f}"


def _row(name: str, s: dict) -> dict:
    return {"": name.replace("|", "\\|"), "weekends": s["weekends"], "positions": s["positions"],
            "mean": _b(s.get("mean")), "t": s.get("t"), "boot 5 %": _b(s.get("boot5")),
            "half 1 / half 2": " / ".join(_b(h) for h in s.get("halves", [])), "a position": _b(s.get("per_position"))}


def markdown(o: dict) -> str:
    s, sl, a = o["summary"], o["slope"], o["account"]
    cols = ["", "weekends", "positions", "mean", "t", "boot 5 %", "half 1 / half 2", "a position"]
    parts = s.get("parts", {})
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. First daily "
          f"candles: {', '.join(f'{m} {d}' for m, d in o['first_candle'].items())}. {o['weekends_in_range']} weekends in "
          f"range from {o['first_weekend']}, {o['market_weekends']} market-weekends with 1M USD on the Friday. Judged "
          f"costs 24 bps a round trip. Trial: {', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n",
          "## The rule\n\nPer weekend in bps (the mean of its positions, net of costs and funding):\n",
          dc.table([{**_row("fade, |w| at least 1 %", s), "won": f"{s.get('won', 0):.0%}", "median": _b(s.get("median")),
                     "verdict": o["reading"]["verdict"]}], cols + ["won", "median", "verdict"]),
          f"\nPer position in bps: price {_b(parts.get('px'))}, funding {_b(parts.get('fund'))}, costs "
          f"{_b(parts.get('cost'))}; positions without funding rows: {s.get('no_funding', 0)}.",
          f"\nMonday's move on the weekend move over all market-weekends: slope {sl.get('slope', float('nan')):+.3f} (t "
          f"{sl.get('t', float('nan')):.2f}, correlation {sl.get('corr', float('nan')):+.3f}, n {sl['n']}).",
          f"\nThe 150 USD account (each weekend the 5 largest moves at 10 USD): {a.get('end_usd', 150):.2f} USD at the end, "
          f"{a.get('a_year', 0) * 100:+.1f} % a year, drawdown {a.get('max_dd', 0) * 100:.1f} %, DSR all / hand "
          f"{a.get('dsr_all', 0):.3f} / {a.get('dsr_hand', 0):.3f}.",
          "\n## Beside, not judged\n", dc.table([_row(k, x) for k, x in o["beside"].items()], cols),
          "\n## Markets (fade, bps a position)\n",
          dc.table([{"market": r["market"], "positions": r["positions"], "net": f"{r['net_bps']:+.1f}"}
                    for r in o["markets"]], ["market", "positions", "net"]),
          "\n## Weekends (fade, by the Saturday)\n",
          dc.table([{"weekend": d, "positions": n, "net bps": _b(v)} for d, v, n in o["weekends"]],
                   ["weekend", "positions", "net bps"]),
          "\n## Verdict by the registered rules\n"]
    r = o["reading"]
    md.append(f"- **fade: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--report" in argv:
        dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
        return 0
    o = run("--no-register" not in argv)
    out.write_text(json.dumps(o, indent=1, default=str), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
