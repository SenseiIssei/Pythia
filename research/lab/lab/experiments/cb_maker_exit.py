"""cb_maker_exit (T1): S1's stink bids at the owner's Coinbase rates, the time exit resting as a maker sell for an hour.

Pre-registered in results/cb_maker_exit_prereg.md; results in results/cb_maker_exit.md and .json.

    PYTHIA_TRIALS_REGISTRY=<registry> flock <heavy lock> python -m lab.experiments.cb_maker_exit [--hist DIR]

S1's rule (lab.experiments.stinkbid_s1, unchanged and not edited) on Binance spot minutes of BTC, ETH and SOL cut at
2026-12-01, with one change: where S1 sells at the close of the 6 hour minute x, a post-only limit sell rests at
P = close(x) and fills on the first later minute whose high is 0.2 % through it; after 60 minutes the position goes at
market. Costs: maker 0.25 % in, maker 0.25 % out on a take profit or a resting fill, taker 0.50 % on a fallback, plus
S1's 3 bps. The baseline is S1's own market time exit at the same rates (C1's rule). One trial, registered before any
number. Reads no key, sends no order.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import director_common as dc
from . import stinkbid_s1 as s1

NAME = "cb_maker_exit"
PREREG = "research/lab/results/cb_maker_exit_prereg.md"
RESULTS = s1.RESULTS
TRIAL = {"id": "hand:cb_maker_exit:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

WAIT_MIN = 60
ADVERSE = 0.0003
SCHEDULES = {"owner": (0.0025, 0.0050), "mid": (0.0040, 0.0060), "intro": (0.0060, 0.0120)}   # maker, taker
JUDGED = "owner"
MIN_NET_BPS = 20.0
CUT = s1.VALID[1]
DAY_US = 24 * s1.HOUR_US
MAKER_OUT = ("tp", "rest")             # exits that rest on the book; "time", "fallback" and "end" go at market


def resting_exit(m: dict, f: int, entry: float) -> tuple[int, float, str, float | None]:
    """(exit index, price, how, P): S1's exit, but its time exit rests as a limit at P = close(x) for WAIT_MIN."""
    x, px, how = s1.exit_of(m, f, entry)
    if how != "time":
        return x, px, how, None
    t, h, c = m["t"], m["h"], m["c"]
    p = float(c[x])                    # below the take profit: S1 counts x as "tp" when the close reached it
    y = int(np.searchsorted(t, t[x] + WAIT_MIN * s1.MIN_US))   # first minute ending 60 min or more after x's end
    last = min(y, len(t) - 1)
    hit = np.flatnonzero(h[x + 1:last + 1] >= p * (1 + s1.THROUGH))
    if len(hit):
        return x + 1 + int(hit[0]), p, "rest", p
    if y >= len(t):
        return len(t) - 1, float(c[-1]), "end", p
    return y, float(c[y]), "fallback", p


def fee(how: str, schedule: str, adverse: float = ADVERSE) -> float:
    maker, taker = SCHEDULES[schedule]
    return maker + (maker if how in MAKER_OUT else taker) + adverse


def simulate(m: dict, d: float, hr: dict, exit_fn) -> list[dict]:
    """S1's simulate with the exit as an argument (with s1.exit_of it returns S1's fills, tested)."""
    bid = hr["ref"] * (1 - d)
    cand = np.flatnonzero(hr["low"] <= bid * (1 - s1.THROUGH))
    t, out, free_from = m["t"], [], -1
    for i in cand:
        if hr["start"][i] < free_from:
            continue
        a, b = hr["first"][i], hr["end"][i]
        f = a + int(np.argmax(m["l"][a:b] <= bid[i] * (1 - s1.THROUGH)))
        entry = float(bid[i])
        x, px, how, p = exit_fn(m, f, entry)
        out.append({"level": d, "fill_t": int(t[f]), "entry": entry, "exit_t": int(t[x]), "exit": px, "how": how,
                    "rest_px": p, "gross": px / entry - 1})
        free_from = t[x] + s1.MIN_US
    return out


def _s1_exit(m, f, entry):
    x, px, how = s1.exit_of(m, f, entry)
    return x, px, how, None


def run(ms: dict[str, dict], exit_fn, schedule: str = JUDGED, adverse: float = ADVERSE) -> list[dict]:
    fills = []
    for c, m in ms.items():
        hr = s1.hours(m)
        for d in s1.LEVELS:
            fills += [{"coin": c, **f, "net": f["gross"] - fee(f["how"], schedule, adverse)}
                      for f in simulate(m, d, hr, exit_fn)]
    return sorted(fills, key=lambda f: f["fill_t"])


def renet(fills: list[dict], schedule: str, adverse: float = ADVERSE) -> list[dict]:
    return [dict(f, net=f["gross"] - fee(f["how"], schedule, adverse)) for f in fills]


def judged(fills: list[dict]) -> list[dict]:
    return [f for f in fills if s1.VALID[0] <= f["fill_t"] < s1.VALID[1]]


def exits(fills: list[dict]) -> dict:
    """How the time exits went: resting fills, fallbacks, and the fallback's price against P."""
    val = judged(fills)
    rest = [f for f in val if f["how"] == "rest"]
    fb = [f for f in val if f["how"] in ("fallback", "end") and f["rest_px"]]
    n = len(rest) + len(fb)
    return {"time_exits": n, "rest": len(rest), "fallback": len(fb),
            "rest_share": len(rest) / n if n else None,
            "fallback_vs_p_bps": float(np.mean([f["exit"] / f["rest_px"] - 1 for f in fb]) * 1e4) if fb else None,
            "by_how": {h: sum(f["how"] == h for f in val) for h in ("tp", "rest", "fallback", "end", "time")}}


def judge(fills: list[dict], base: list[dict], ms: dict[str, dict]) -> dict:
    j = s1.judge(fills, ms)                       # S1's breakdowns: years, coins, levels, cells, book, before
    p, b = j["pooled"], s1.stats(judged(base))
    y4 = j["years"][-1]
    rules = [
        {"rule": f"at least {s1.MIN_FILLS} fills", "value": p["fills"], "pass": p["fills"] >= s1.MIN_FILLS},
        {"rule": f"mean net per fill above {MIN_NET_BPS:.0f} bps", "value": p["net_bps"],
         "pass": p["net_bps"] is not None and p["net_bps"] > MIN_NET_BPS},
        {"rule": f"at least {s1.MIN_YEARS} of 4 blocks positive", "value": sum(y["positive"] for y in j["years"]),
         "pass": sum(y["positive"] for y in j["years"]) >= s1.MIN_YEARS},
        {"rule": "last block (Y4) mean net per fill above 0 bps", "value": y4["net_bps"],
         "pass": y4["net_bps"] is not None and y4["net_bps"] > 0},
        {"rule": f"book drawdown below {s1.MAX_DD:.0%}", "value": j["book"]["dd"], "pass": j["book"]["dd"] < s1.MAX_DD},
        {"rule": "mean net per fill above the market time exit's", "value": (None if p["net_bps"] is None or
                                                                           b["net_bps"] is None else
                                                                           p["net_bps"] - b["net_bps"]),
         "pass": p["net_bps"] is not None and b["net_bps"] is not None and p["net_bps"] > b["net_bps"]}]
    return {**j, "pass": all(r["pass"] for r in rules), "rules": rules, "baseline": b,
            "baseline_years": [s1.stats([f for f in judged(base) if a <= f["fill_t"] < z]) for _, a, z in s1.YEARS]}


def dsr(fills: list[dict], pool: dict | None) -> dict | None:
    if not pool:
        return None
    from . import stinkbid_step2 as sb2
    series = [[sb2._uday(f["fill_t"]), float(f["net"])] for f in judged(fills)]
    return sb2.dsr_pair(series, pool, (s1.VALID[1] - s1.VALID[0]) / DAY_US)


def cb_replay() -> dict | None:
    """C1's own Coinbase minutes from 2026-12-03 under this rule, reported only."""
    try:
        from ..paper import stinkbid_cb as cb
        ms = cb.cb_minutes(int(datetime.now(timezone.utc).timestamp() * 1e6))
    except Exception:  # noqa: BLE001 - reported only; no Coinbase minutes leaves it out
        return None
    if not ms:
        return None
    out = {}
    for name, fn in (("resting", resting_exit), ("market", _s1_exit)):
        fs = [f for f in run(ms, fn) if f["fill_t"] >= cb.START_US]
        out[name] = {"fills": len(fs), "how": {h: sum(f["how"] == h for f in fs) for h in
                                               ("tp", "rest", "fallback", "end", "time")},
                     "net_bps": float(np.mean([f["net"] for f in fs]) * 1e4) if fs else None,
                     "gross_bps": float(np.mean([f["gross"] for f in fs]) * 1e4) if fs else None}
    return out


def study(ms: dict[str, dict], register=None, pool_fn=None, cb=None) -> dict:
    if register is not None:
        register([TRIAL])                                       # before any number
    rest = run(ms, resting_exit)
    base = run(ms, _s1_exit)
    j = judge(rest, base, ms)
    pool = pool_fn() if pool_fn is not None else None
    others = {}
    for s in SCHEDULES:
        r, b = s1.stats(judged(renet(rest, s))), s1.stats(judged(renet(base, s)))
        r0, b0 = s1.stats(judged(renet(rest, s, 0.0))), s1.stats(judged(renet(base, s, 0.0)))
        others[s] = {"resting": r["net_bps"], "market": b["net_bps"], "resting_fees_only": r0["net_bps"],
                     "market_fees_only": b0["net_bps"]}
    return {"study": NAME, "prereg": PREREG, "trial": TRIAL["id"], "cut": s1._day(CUT),
            "schedules": SCHEDULES, "judged_schedule": JUDGED, "adverse": ADVERSE, "wait_min": WAIT_MIN,
            "result": j, "exits": exits(rest), "schedules_net_bps": others,
            "fills_differ": len({(f["coin"], f["level"], f["fill_t"]) for f in judged(rest)} ^
                                {(f["coin"], f["level"], f["fill_t"]) for f in judged(base)}),
            "dsr": dsr(rest, pool), "pool": None if pool is None else {
                "n_trials": pool["n_trials"], "hand": pool["families"].get("hand", {}).get("n_trials")},
            "coinbase": cb() if cb is not None else None}


# ---------------------------------------------------------------- the results file

HEAD = """# cb_maker_exit (T1): S1's stink bids at Coinbase's fees with a resting time exit

Pre-registered in `results/cb_maker_exit_prereg.md` (committed before the code). Code: `lab.experiments.cb_maker_exit`,
tests `tests/test_cb_maker_exit.py`. Paper only, history only: no book, job, executor or rule of C1 changed. The part
below the marker is generated.
"""


def _n(x, f: str = "{:.1f}") -> str:
    return s1._n(x, f)


def markdown(o: dict) -> str:
    j = o["result"]
    md = [f"Binance spot 1 minute candles of BTC, ETH and SOL, minutes open before {o['cut']}; judged fills 2022-12-01 "
          f"to 2026-11-30. Costs judged at the owner's rates (maker 0.25 %, taker 0.50 %) plus {o['adverse'] * 1e4:.0f} "
          f"bps; the time exit rests {o['wait_min']} minutes at the 6 hour close, then goes at market. One trial, "
          f"`{o['trial']}`.\n",
          f"**Verdict: {'PASS' if j['pass'] else 'FAIL'}**\n",
          dc.table([{"rule": r["rule"], "value": (f"{r['value']:.1%}" if "drawdown" in r["rule"] else
                                                  _n(r["value"]) if isinstance(r["value"], float) else
                                                  str(r["value"])), "pass": r["pass"]} for r in j["rules"]],
                   ["rule", "value", "pass"])]
    md.append(f"\nBook drawdown {j['book']['dd']:.1%} (deepest on {j['book']['dd_at']}), equity at the end "
              f"{j['book']['end_equity']:.2f} USD of 90.")

    def row(name, s):
        return {"": name, "fills": s["fills"], "net bps a fill": _n(s["net_bps"]), "gross bps": _n(s["gross_bps"]),
                "P&L USD": _n(s["pnl_usd"], "{:.2f}"), "take profit": _n(s["tp_share"], "{:.0%}"),
                "worst bps": _n(s["worst_bps"], "{:.0f}"), "t": _n(s["t"], "{:.2f}")}
    cols = ["", "fills", "net bps a fill", "gross bps", "P&L USD", "take profit", "worst bps", "t"]
    md.append("\n## Blocks (judged, the owner's rates)\n")
    md.append(dc.table([row(y["year"], y) for y in j["years"]] + [row("pooled", j["pooled"])], cols))
    md.append("\n## Baseline: S1's market time exit at the same rates (C1's rule)\n")
    md.append(dc.table([row(n, s) for (n, _, _), s in zip(s1.YEARS, j["baseline_years"])] +
                       [row("pooled", j["baseline"])], cols))
    e = o["exits"]
    md.append(f"\n## The time exits\n\n{e['time_exits']} time exits in the judged window: {e['rest']} filled resting "
              f"({_n(e['rest_share'], '{:.0%}')}), {e['fallback']} went at market after {o['wait_min']} minutes, on "
              f"average {_n(e['fallback_vs_p_bps'])} bps against the resting price. Exits by kind: "
              + ", ".join(f"{k} {v}" for k, v in e["by_how"].items()) + f". Fills that differ between the two runs "
              f"(a resting exit can delay a level's next bid): {o['fills_differ']}.")
    md.append("\n## Other fee schedules (reported, not judged; net bps a fill, judged window)\n")
    md.append(dc.table([{"schedule": s, "maker / taker": f"{o['schedules'][s][0] * 100:.2f} / "
                         f"{o['schedules'][s][1] * 100:.2f} %", "resting": _n(v["resting"]), "market": _n(v["market"]),
                         "resting, fees only": _n(v["resting_fees_only"]), "market, fees only": _n(v["market_fees_only"])}
                        for s, v in o["schedules_net_bps"].items()],
                       ["schedule", "maker / taker", "resting", "market", "resting, fees only", "market, fees only"]))
    md.append("\n## Coins and levels (reported, not judged)\n")
    md.append(dc.table([row(k, s) for k, s in j["coins"].items()] + [row(k, s) for k, s in j["levels"].items()],
                       cols))
    b = j["before"]
    md.append("\n## Before the judged window (reported, not judged)\n")
    md.append(dc.table([row("before", b)], cols))
    d = o["dsr"]
    if d:
        md.append(f"\nDSR per fill (step 2's way, daily clock; reported): {d['all']['dsr']:.3f} over "
                  f"{o['pool']['n_trials']:,} trials, {d['family']['dsr']:.3f} over the hand family "
                  f"({o['pool']['hand']:,}); Sharpe per fill {_n(d['all']['sharpe'], '{:.3f}')} against the bar "
                  f"{_n(d['all']['sr0'], '{:.3f}')}.")
    cb = o.get("coinbase")
    if cb:
        md.append("\nC1's Coinbase minutes from 2026-12-03 (reported only): " + "; ".join(
            f"{k} exit {v['fills']} fills, {_n(v['net_bps'])} bps net a fill ("
            + ", ".join(f"{h} {n}" for h, n in v["how"].items() if n) + ")" for k, v in cb.items()) + ".")
    md.append("\n## What follows\n")
    md.append("Pass: a pre-registration for a second forward paper book beside C1 on Coinbase's minutes with this "
              "exit; C1 and its executor stay as they are. No money." if j["pass"] else
              "Fail: the idea ends here; C1 keeps its market time exit. No level, coin, wait, price or fee is tried "
              "after these numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import data, metrics
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    metrics.register([TRIAL])                                   # before loading a single minute
    ms = s1.load_all(hist, until=CUT)
    o = study(ms, register=None, pool_fn=metrics.trial_pool, cb=cb_replay)
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
