"""R5: announced big orders, does the price follow large TWAPs on Hyperliquid?

Pre-registered in results/hl_twap_flow_r5_prereg.md; results in results/hl_twap_flow_r5.md and .json.

    PYTHIA_FREE=<scratch folder with hl_twaps/twaps.jsonl, hl_candles_4h and perps_all> \
        PYTHIA_TRIALS_REGISTRY=<the run's copy> python -m lab.experiments.hl_twap_flow_r5 [--no-register]
    python -m lab.experiments.hl_twap_flow_r5 --report      results/hl_twap_flow_r5.md again from the .json

Reads the TWAP orders lab.collect.hl_twaps fetched (the 5,000 largest accounts) and R4's candles and funding. Every 4
hours the running TWAPs of a coin announce a flow for the next 4; at least 10 % of the coin's usual volume and the book
goes with it. Book, costs, BTC hedge and reading rule are R4's (lab.experiments.hl_funding_hour_r4), unchanged. One
counted trial registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc
from . import hl_funding_hour_r4 as r4
from .hl_basis_p9 import hlp_over

NAME = "hl_twap_flow_r5"
PREREG = "results/hl_twap_flow_r5_prereg.md"
RESULTS = r4.RESULTS
B_MS, LO_MS, CUT_MS = r4.BLOCK // 1000, r4.LO_US // 1000, r4.CUT_US // 1000
THR, THR_BESIDE = 0.10, (0.05, 0.20)
VOL = 42                                            # the candles of the usual volume, 7 days
LIMIT = 2000                                        # the endpoint's most rows an account
ENDS = {"finished", "terminated", "error", "stopped"}
TRIALS = [{"id": f"hand:{NAME}:follow", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the signal

def usual(free: Path, coins: list[str]) -> np.ndarray:
    """[k, coin]: the mean 4-hour volume in USD over the 42 candles before boundary k, nan without all of them."""
    at = {x: i for i, x in enumerate(coins)}
    c = (pl.read_parquet(free / "hl_candles_4h" / "candles.parquet", columns=["coin", "ts_us", "close", "volume"])
         .filter((pl.col("ts_us") + r4.BLOCK <= r4.CUT_US) & pl.col("coin").is_in(coins)).sort("coin", "ts_us")
         .with_columns(v=(pl.col("close") * pl.col("volume")).rolling_mean(VOL).over("coin"),
                       a=pl.col("ts_us").shift(VOL - 1).over("coin"))
         .filter(pl.col("v").is_not_null() & (pl.col("ts_us") - pl.col("a") == (VOL - 1) * r4.BLOCK)
                 & (pl.col("ts_us") + r4.BLOCK >= r4.LO_US)))
    out = np.full(((r4.CUT_US - r4.LO_US) // r4.BLOCK + 1, len(coins)), np.nan)
    out[((c["ts_us"] - r4.LO_US) // r4.BLOCK + 1).to_numpy(), np.array([at[x] for x in c["coin"]], int)] = c["v"].to_numpy()
    return out


def announced(lines, coins: list[str], K: int, skip: str = r4.HEDGE) -> tuple[np.ndarray, dict]:
    """[k, coin]: the size the TWAPs running at boundary k announce for the next 4 hours, buys minus sells, and counts."""
    at = {x: i for i, x in enumerate(coins) if x != skip}
    q = np.zeros((K + 1, len(coins)))
    n = {"accounts": 0, "with orders": 0, "at the row limit": 0, "cut inside the window": 0, "started on a perp": 0,
         "of 4 hours or more": 0, "never at a boundary": 0}
    for line in lines:
        _, rows, oldest, h = json.loads(line)
        n["accounts"] += 1
        n["with orders"] += rows > 0
        n["at the row limit"] += rows >= LIMIT
        n["cut inside the window"] += rows >= LIMIT and oldest > LO_MS
        if any(x[6] * 1000 >= CUT_MS or x[1] >= CUT_MS for x in h):
            raise SystemExit("an order after the cut was read, the run stops")
        end = {tuple(x[:4]): x[6] * 1000 for x in h if x[5] in ENDS}
        for coin, ts, side, sz, minutes, start in {(*x[:5], x[6]) for x in h if x[5] == "activated"}:
            if coin not in at or not minutes:
                continue
            start = max(ts, start * 1000)
            stop, over = start + minutes * 60_000, end.get((coin, ts, side, sz))
            if stop <= LO_MS:
                continue
            n["started on a perp"] += 1
            n["of 4 hours or more"] += minutes >= 240
            k0 = k = max(0, (start - LO_MS) // B_MS + 1)
            rate = (1 if side == "B" else -1) * float(sz) / minutes * 240
            while k < K and LO_MS + (k + 1) * B_MS <= stop and (over is None or over > LO_MS + k * B_MS):
                q[k, at[coin]] += rate
                k += 1
            n["never at a boundary"] += k == k0
    return q, n


def load(free: Path) -> tuple[dict, dict]:
    """R4's grid with the announced share in the place of its rate: negative for buys, as R4 goes long below 0."""
    d = r4.load(free)
    K = len(d["close"]) - 1
    with (free / "hl_twaps" / "twaps.jsonl").open(encoding="utf-8") as fh:
        q, n = announced(fh, d["coins"], K)
    d["sig"] = -q * d["close"] / usual(free, d["coins"])
    return d, n


# ---------------------------------------------------------------- beside

def around(d: dict, trips: list[dict]) -> dict:
    """The coin's move against BTC in the flow's direction in the 24 hours before the entries and after the exits."""
    px, b, at = d["close"], d["btc"], {x: i for i, x in enumerate(d["coins"])}

    def move(t: dict, lo: int, hi: int) -> float | None:
        c = at[t["coin"]]
        if lo < 0 or hi >= len(px) or d["last"][c] < hi or not np.isfinite(px[lo, c]):
            return None
        return t["side"] * float(px[hi, c] / px[lo, c] - px[hi, b] / px[lo, b])

    out = {}
    for name, at_k in (("24 hours before the entry", lambda t: (t["k"] - 6, t["k"])),
                       ("24 hours after the exit", lambda t: (t["k"] + t["blocks"], t["k"] + t["blocks"] + 6))):
        got = [(x, t["k"] // 6) for t in trips if (x := move(t, *at_k(t))) is not None]
        out[name] = r4.clustered(np.array([x for x, _ in got]), np.array([k for _, k in got], int))
    return out


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None, raw_hlp: dict | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    d, orders = load(free)
    if d["max_us"] > r4.CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    if raw_hlp is None:
        raw_hlp = json.loads((RESULTS / "hlp_history.json").read_text(encoding="utf-8"))["raw"]
    b = r4.simulate(d, THR)
    s, r = r4.stats(b)
    s["dsr_all"], s["dsr_hand"] = metrics.dsr(r), metrics.dsr(r, family="hand")
    hlp = hlp_over(raw_hlp, pit.day_of(r4.LO_US), pit.day_of(r4.CUT_US - r4.DAY_US))
    views = {"without the BTC leg": {"hedge": False}, "longs only": {"side": 1}, "shorts only": {"side": -1},
             **{f"share at least {x:.0%}".replace("%", " %"): {"thr": x} for x in THR_BESIDE},
             **{f"half spread {x * 1e4:.0f} bps": {"half": x} for x in r4.HALF_BESIDE},
             "signals one block late": {"late": 1}}
    t = b["trips"]
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "free": str(free),
         "trials": [x["id"] for x in TRIALS], "perps": len(d["coins"]), "orders": orders, "summary": s,
         "signals": int((np.abs(d["sig"][:-1]) >= THR).sum()), "hlp_year": hlp, "reading": r4.reading(s, hlp),
         "skipped": b["skip"], "missing_rates": b["missing_rates"], "worst": min((x["worst"] for x in t), default=0.0),
         "median": float(np.median([x["net"] for x in t])) if t else None, "around": around(d, t),
         "beside": {k: r4.stats(r4.simulate(d, **{"thr": THR, **v}))[0] for k, v in views.items()},
         "quarters": sorted(r4.groups(t, r4.quarter), key=lambda x: x["key"]),
         "coins": sorted(r4.groups(t, lambda x: x["coin"]), key=lambda x: -x["sum"]),
         "account": {"start": r4.ACCOUNT, "end": r4.ACCOUNT * (1 + s["total"])},
         "trips": [{"coin": x["coin"], "entry": r4.when(x["k"]), "side": x["side"], "blocks": x["blocks"],
                    "share": -x["rate"], "worst": x["worst"], "net": x["net"], **{p: x[p] for p in r4.PARTS}} for x in t],
         "pool": metrics.trial_pool(None)["n_trials"]}
    print(f"follow: {s['trip']['n']} round trips on {s['trip']['days']} days, {s['trip']['mean'] * 1e4:+.1f} bps each "
          f"(t {s['trip']['t']:+.2f}), {s['a_year'] * 100:+.1f} % a year, {o['reading']['verdict']}", flush=True)
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# R5: announced big orders, does the price follow large TWAPs on Hyperliquid?

Pre-registered in `results/hl_twap_flow_r5_prereg.md` (committed first). Code: `lab.experiments.hl_twap_flow_r5` on R4's
book, data `lab.collect.hl_twaps` and R4's files, tests `tests/test_hl_twap_flow_r5.py`. The tables below the marker are
generated.
"""


def markdown(o: dict) -> str:
    s, p, b = o["summary"], r4._p, r4._b
    cols = ["", "round trips", "net each (bps)", "t", *(f"{x} (bps)" for x in r4.PARTS), "a year", "halves", "max DD"]
    g = ["n", "net (bps)", *(f"{x} (bps)" for x in r4.PARTS), "sum (bps)"]

    def grp(x: dict, name: str) -> dict:
        return {name: x["key"], "n": x["n"], **{f"{q} (bps)": b(x[q]) for q in ("net", *r4.PARTS, "sum")}}

    best, coins, r = s["best_coin"] or ["none", 0.0], o["coins"], o["reading"]
    return "\n".join([
        f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. {o['perps']} perps, "
        f"2024-10-01 to 2026-06-30. Trial: {', '.join(o['trials'])} (counted); pool {o['pool']:,}. Bps of a position's "
        f"coin leg at entry; a year, halves and drawdown of the book's equity.\n",
        "Orders: " + ", ".join(f"{k} {v:,}" for k, v in o["orders"].items()) + f". Signals of at least 10 %: "
        f"{o['signals']:,} pairs of coin and boundary.\n",
        "## The rule\n", dc.table([r4._row("with the announced flow, BTC against it", s)], cols),
        f"\n{s['trip']['days']} entry days, {s['blocks_held']} blocks of 4 hours held, {p(s['won'], '.0f')} of the round "
        f"trips won, median {b(o['median'])} bps. HLP over the same days {p(o['hlp_year'])} a year. Bootstrap 5th "
        f"percentile {b(s['boot5'])} bps a day. Sum of all round trips {b(s['sum'])} bps, without the best coin "
        f"({best[0]}) {b(s['sum_wo_coin'])}, without the five best days {b(s['sum_wo_days'])}. DSR all / hand: "
        f"{s['dsr_all']:.3f} / {s['dsr_hand']:.3f}.",
        f"\nWorst price against an open position {p(o['worst'])}. Missing settlements while held: {o['missing_rates']}. "
        "Signals skipped: " + (", ".join(f"{k} {v}" for k, v in sorted(o["skipped"].items())) or "none")
        + f". A {o['account']['start']:.0f} USD account ends at {o['account']['end']:.2f} USD.",
        "\n## The coin against BTC, in the flow's direction, no costs\n",
        dc.table([{"": k, "mean (bps)": b(x["mean"]), "t": x["t"], "n": x["n"]} for k, x in o["around"].items()],
                 ["", "mean (bps)", "t", "n"]),
        "\n## Beside, not judged\n", dc.table([r4._row(k, x) for k, x in o["beside"].items()], cols),
        "\n## By quarter of entry\n", dc.table([grp(x, "quarter") for x in o["quarters"]], ["quarter", *g]),
        "\n## By coin, the ten best and the ten worst\n",
        dc.table([grp(x, "coin") for x in (coins if len(coins) <= 20 else coins[:10] + coins[-10:])], ["coin", *g]),
        "\n## Verdict by the registered rules\n",
        f"- **follow: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + ".")])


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
