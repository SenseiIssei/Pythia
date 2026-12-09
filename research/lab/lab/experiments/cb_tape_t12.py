"""cb_tape_t12 (T12): T5's fills on Coinbase's perps replayed against the venue's own trades.

Pre-registered in results/cb_tape_t12_prereg.md; results in results/cb_tape_t12.md and .json.

    python -m lab.experiments.cb_tape_t12 --fetch FILE              candles and the trades needed, into FILE (npz)
    python -m lab.experiments.cb_tape_t12 --judge FILE [--hist DIR] the gates, the replay and the verdict from FILE

Two steps so that the server's heavy lock is held only while judging. Trades are fetched only for the minutes whose
candle reaches a bid or a take profit. No new rule, no trial: T5's registered rule with stricter fills. No order.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import cb_perp_t5 as t5
from . import cb_stinkbid_t6 as t6
from . import director_common as dc
from . import stinkbid_s1 as s1

NAME = "cb_tape_t12"
PREREG = "research/lab/results/cb_tape_t12_prereg.md"
RESULTS = s1.RESULTS
MIN_US, HOUR_US, SEC_US = s1.MIN_US, s1.HOUR_US, 1_000_000
PAGE = 1000
CONTRACTS, OTHERS = 10, (1, 50)
DELAY_US = 10 * SEC_US
T5_FILLS, T5_NET, T5_TOL = 78, 95.1, 0.1
MIN_TAPE = 0.95


# ---------------------------------------------------------------- the trades

def fetch_minute(pid: str, minute: int, fetch) -> np.ndarray:
    """(trades, 3) of one minute, oldest first: time in us, price, contracts."""
    lo, end, seen = minute // SEC_US, minute // SEC_US + 60, {}
    while True:
        q = urllib.parse.urlencode({"limit": PAGE, "start": lo, "end": end})
        doc = fetch(f"{t5.API}/{pid}/ticker?{q}")
        rows = doc.get("trades") if isinstance(doc, dict) else None
        if rows is None:
            raise ValueError(f"trades {pid}: unexpected answer")
        n = len(seen)
        for r in rows:
            us = int(datetime.fromisoformat(r["time"].replace("Z", "+00:00")).timestamp() * 1e6)
            seen[int(r["trade_id"])] = (us, float(r["price"]), float(r["size"]))
        if len(rows) < PAGE:
            break
        if len(seen) == n:
            raise RuntimeError(f"trades {pid} {t6._iso(minute)}: one second holds more than a page")
        end = min(v[0] for v in seen.values()) // SEC_US + 1
    x = np.array([seen[k] for k in sorted(seen)], dtype=float).reshape(-1, 3)
    x = x[(x[:, 0] >= minute) & (x[:, 0] < minute + MIN_US)]
    return x[np.argsort(x[:, 0], kind="stable")]


class Tape:
    """The trades of single minutes by (coin, minute), fetched when first asked for."""

    def __init__(self, fetch=None, have: dict | None = None):
        self.fetch, self.have = fetch, have or {}

    def __call__(self, coin: str, minute: int) -> np.ndarray:
        k = (coin, int(minute))
        if k not in self.have:
            if self.fetch is None:
                raise KeyError(f"trades of {coin} {t6._iso(int(minute))} were not fetched")
            self.have[k] = fetch_minute(t5.PRODUCTS[coin], int(minute), self.fetch)
        return self.have[k]


def reached(tape: Tape, coin: str, mins: np.ndarray, price: float, below: bool, after: int, k: float) -> int | None:
    """The time of the trade that completes k contracts at or beyond price, over the given minutes."""
    total = 0.0
    for mn in mins:
        x = tape(coin, mn)
        x = x[(x[:, 0] >= after) & ((x[:, 1] <= price) if below else (x[:, 1] >= price))]
        if len(x) and total + x[:, 2].sum() >= k:
            return int(x[np.argmax(total + np.cumsum(x[:, 2]) >= k), 0])
        total += x[:, 2].sum()
    return None


# ---------------------------------------------------------------- the replay

def entry_time(f: dict, m: dict, tape: Tape, k: float) -> int | None:
    hour = f["fill_t"] - f["fill_t"] % HOUR_US
    a, b = np.searchsorted(m["t"], [f["fill_t"], hour + HOUR_US])
    thr = f["entry"] * (1 - s1.THROUGH)
    return reached(tape, f["coin"], m["t"][a:b][m["l"][a:b] <= thr], thr, True, hour + DELAY_US, k)


def strict_exit(f: dict, m: dict, tape: Tape, at: int, k: float, low: bool) -> dict:
    """The exit of a fill at time `at`: take profit on k contracts, else the next traded minute's low (or, with low
    False, S1's close of the last minute)."""
    t, mn = m["t"], at - at % MIN_US
    tp = f["entry"] * (1 + s1.TP)
    thr = tp * (1 + s1.THROUGH)
    a, b = np.searchsorted(t, [mn + MIN_US, mn + (s1.HOLD_MIN + 1) * MIN_US])
    hit = reached(tape, f["coin"], t[a:b][m["h"][a:b] >= thr], thr, False, max(mn + MIN_US, at + DELAY_US), k)
    if hit is not None:
        x, px, how = hit - hit % MIN_US, tp, "tp"
    else:
        i = b if low else int(np.searchsorted(t, mn + s1.HOLD_MIN * MIN_US))
        if i < len(t):
            x, px, how = int(t[i]), float(m["l" if low else "c"][i]), "time"
        else:
            x, px, how = int(t[-1]), float(m["c"][-1]), "end"
    return {**f, "fill_t": mn, "exit_t": x, "exit": px, "how": how, "gross": px / f["entry"] - 1}


def replay(fills: list[dict], ms: dict, tape: Tape, k: float = CONTRACTS, exits: str = "low",
           busy: bool = True) -> tuple[list[dict], dict]:
    """T5's fills under the strict rules. exits: "t5" keeps T5's, "close" the strict take profit with S1's time exit,
    "low" the pre-registered one. Returns the fills that stay and what happened to all."""
    out, seen, free = [], {"same minute": 0, "later in the hour": 0, "not filled": 0, "place still taken": 0}, {}
    for f in fills:
        key, m = (f["coin"], f["level"]), ms[f["coin"]]
        if busy and f["fill_t"] - f["fill_t"] % HOUR_US < free.get(key, -1):
            seen["place still taken"] += 1
            continue
        at = entry_time(f, m, tape, k)
        if at is None:
            seen["not filled"] += 1
            continue
        seen["same minute" if at - at % MIN_US == f["fill_t"] else "later in the hour"] += 1
        g = f if exits == "t5" else strict_exit(f, m, tape, at, k, exits == "low")
        out.append(g)
        free[key] = g["exit_t"] + MIN_US
    return out, seen


def tape_gate(tape: Tape, ms: dict) -> dict:
    bad = []
    for (c, mn), x in tape.have.items():
        i = int(np.searchsorted(ms[c]["t"], mn))
        if not len(x) or x[:, 1].min() != ms[c]["l"][i] or x[:, 1].max() != ms[c]["h"][i]:
            bad.append(f"{c} {t6._iso(mn)}")
    n = len(tape.have)
    return {"minutes": n, "trades": int(sum(len(x) for x in tape.have.values())), "differ": len(bad), "which": bad[:20],
            "share": 1 - len(bad) / n if n else 0.0}


# ---------------------------------------------------------------- the study

def day_t(fills: list[dict]) -> dict:
    by: dict[int, float] = {}
    for f in fills:
        d = f["fill_t"] // (24 * HOUR_US)
        by[d] = by.get(d, 0.0) + f["net"]
    v = np.array(list(by.values()))
    sd = float(v.std(ddof=1)) if len(v) > 1 else 0.0
    return {"days": len(v), "t": float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 1e-12 else None,
            "best_day_share": float(v.max() / v.sum()) if len(v) and v.sum() > 0 else None}


def warm(fills: list[dict], ms: dict, tape: Tape) -> None:
    """Ask for every minute the judging step will read."""
    for k in (CONTRACTS, *OTHERS):
        replay(fills, ms, tape, k)
    replay(fills, ms, tape, CONTRACTS, "low", False)
    for f in fills:
        tape(f["coin"], f["fill_t"])


def study(ms: dict, tape: Tape, bn: dict | None = None) -> dict:
    window = t5.span(ms)
    raw = s1.run_all(ms, 0.0)
    was = t5.judge(t5.priced(raw, t5.JUDGED), ms, window)
    out = {"study": NAME, "prereg": PREREG, "contracts": CONTRACTS, "t5": was["pooled"], "t5_days":
           day_t(t5.priced(raw, t5.JUDGED))}
    net = was["pooled"]["net_bps"]
    gate = tape_gate(tape, ms)
    out["gates"] = [{"rule": f"T5's own fills again: {T5_FILLS} at {T5_NET:+.1f} bps",
                     "value": f"{len(raw)} at {t5._n(net, '{:+.2f}')} bps",
                     "pass": len(raw) == T5_FILLS and net is not None and abs(net - T5_NET) <= T5_TOL},
                    {"rule": f"trades give the candle's low and high in {MIN_TAPE:.0%} of the minutes fetched",
                     "value": f"{gate['share']:.1%} of {gate['minutes']}", "pass": gate["share"] >= MIN_TAPE}]
    out["tape"] = gate
    if not all(g["pass"] for g in out["gates"]):
        return {**out, "pass": None}

    def judged(fills, cost=t5.JUDGED):
        return t5.judge(t5.priced(fills, cost), ms, window)
    strict, seen = replay(raw, ms, tape)
    j = judged(strict)
    out.update({"pass": j["pass"], "rules": j["rules"], "strict": j, "seen": seen,
                "days": day_t(t5.priced(strict, t5.JUDGED)), "thin": judged(strict, "thin")["pooled"]})
    steps = [("T5 as it was", raw), ("only fills with 10 contracts through", replay(raw, ms, tape, CONTRACTS, "t5", False)[0]),
             ("and the take profit the same", replay(raw, ms, tape, CONTRACTS, "close", False)[0]),
             ("and the time exit at the next minute's lowest trade", replay(raw, ms, tape, CONTRACTS, "low", False)[0]),
             ("and one position per place (judged)", strict)]
    out["steps"] = [{"step": n, **judged(f)["pooled"]} for n, f in steps]
    out["others"] = {}
    for k in OTHERS:
        f, s = replay(raw, ms, tape, k)
        o = judged(f)
        out["others"][str(k)] = {**o["pooled"], "seen": s, "pass": o["pass"]}
    rows = []
    kept = {(g["coin"], g["level"], g["fill_t"] // HOUR_US): g for g in t5.priced(strict, t5.JUDGED)}
    theirs = None if bn is None else {(g["coin"], g["level"], g["fill_t"] // HOUR_US) for g in s1.run_all(bn, 0.0)}
    for f in t5.priced(raw, t5.JUDGED):
        x, thr = tape(f["coin"], f["fill_t"]), f["entry"] * (1 - s1.THROUGH)
        x = x[x[:, 1] <= thr]
        hour = f["fill_t"] - f["fill_t"] % HOUR_US
        t = ms[f["coin"]]["t"]
        key = (f["coin"], f["level"], hour // HOUR_US)
        g = kept.get(key)
        rows.append({"coin": f["coin"], "level": f["level"], "fill": t6._iso(f["fill_t"]), "trades_through": int(len(x)),
                     "contracts_through": float(x[:, 2].sum()), "ref_age_min":
                     int((hour - t[np.searchsorted(t, hour) - 1]) // MIN_US) - 1, "t5_how": f["how"],
                     "t5_net_bps": f["net"] * 1e4, "strict_how": g and g["how"], "strict_net_bps": g and g["net"] * 1e4,
                     "on_binance": None if theirs is None else key in theirs})
    out["fills"] = rows
    if theirs is not None:
        out["shared"] = {}
        for name, want in (("both venues", True), ("the perps only", False)):
            r = [x for x in rows if x["on_binance"] is want]
            s = [x["strict_net_bps"] for x in r if x["strict_net_bps"] is not None]
            out["shared"][name] = {"fills": len(r), "t5_net_bps": float(np.mean([x["t5_net_bps"] for x in r])) if r else
                                   None, "strict": len(s), "strict_net_bps": float(np.mean(s)) if s else None}
    return out


# ---------------------------------------------------------------- between the steps

def save(path: Path, ms: dict, tape: Tape) -> None:
    z = {f"{c}_{k}": v for c, m in ms.items() for k, v in m.items()}
    for c in ms:
        ks = sorted(k for k in tape.have if k[0] == c)
        z[f"{c}_tape_min"] = np.array([k[1] for k in ks], dtype=np.int64)
        z[f"{c}_tape_n"] = np.array([len(tape.have[k]) for k in ks], dtype=np.int64)
        z[f"{c}_tape"] = np.concatenate([tape.have[k] for k in ks] or [np.empty((0, 3))])
    np.savez_compressed(path, **z)


def load(path: Path) -> tuple[dict, Tape]:
    with np.load(path) as z:
        ms = {c: {k: z[f"{c}_{k}"] for k in "thlc"} for c in t5.PRODUCTS}
        have = {}
        for c in ms:
            x = np.split(z[f"{c}_tape"], np.cumsum(z[f"{c}_tape_n"])[:-1])
            have.update({(c, int(mn)): v for mn, v in zip(z[f"{c}_tape_min"], x)})
    return ms, Tape(None, have)


# ---------------------------------------------------------------- the results file

HEAD = """# cb_tape_t12 (T12): were T5's fills real? Its 78 fills against the perps' own trades

Pre-registered in `results/cb_tape_t12_prereg.md` (committed before the code). Code: `lab.experiments.cb_tape_t12`,
tests `tests/test_cb_tape_t12.py`. Paper only, history only, no order. Whether the owner may trade these futures is not
settled; nothing here answers that. The part below the marker is generated.
"""


def markdown(o: dict) -> str:
    n = t5._n

    def bps(x):
        return n(x, "{:+.1f}")

    def row(name, s):
        return {"": name, "fills": s["fills"], "net bps": bps(s["net_bps"]), "t": n(s["t"], "{:.2f}"),
                "take profit": n(None if s["tp_share"] is None else s["tp_share"] * 100, "{:.0f} %"),
                "worst bps": n(s["worst_bps"], "{:.0f}")}
    cols = ["", "fills", "net bps", "t", "take profit", "worst bps"]
    g = o["tape"]
    md = [f"{g['trades']:,} trades of {g['minutes']:,} minutes read. No trial.\n",
          dc.table(o["gates"], ["rule", "value", "pass"])]
    if o["pass"] is None:
        return "\n".join(md + ["\n**Nothing is judged: a gate is missed.**"])
    md.insert(1, f"**Verdict: T5 {'STANDS' if o['pass'] else 'DOES NOT STAND'} on the tape** (T5's four rules on the "
                 f"strict fills, {t5.LABEL[t5.JUDGED]})\n")
    md.append("\n" + dc.table([{"rule": r["rule"], "value": n(r["value"], "{:.3f}") if isinstance(r["value"], float) else
                                str(r["value"]), "pass": r["pass"]} for r in o["rules"]], ["rule", "value", "pass"]))
    md.append("\n" + "; ".join(f"{k}: {v}" for k, v in o["seen"].items()) + ".\n")
    md.append("## What each change costs\n")
    md.append(dc.table([row(s["step"], s) for s in o["steps"]], cols))
    md.append("\n## The strict fills\n")
    j = o["strict"]
    md.append(dc.table([row("all", j["pooled"])] + [row(h["half"], h) for h in j["halves"]] +
                       [row(k, v) for k, v in j["coins"].items()] + [row(k, v) for k, v in j["levels"].items()] +
                       [row("all, 20 bps a round trip", o["thin"])] +
                       [row(f"all, {k} contract{'s' if k != '1' else ''} through", v) for k, v in o["others"].items()],
                       cols))
    md.append(f"\nSeparate days with a fill: {o['days']['days']} (T5: {o['t5_days']['days']}); t over the day sums "
              f"{n(o['days']['t'], '{:.2f}')} (T5: {n(o['t5_days']['t'], '{:.2f}')}); the best day's share of the sum "
              f"{n(None if o['days']['best_day_share'] is None else o['days']['best_day_share'] * 100, '{:.0f} %')}.\n")
    ct = np.array([f["contracts_through"] for f in o["fills"]])
    tr = np.array([f["trades_through"] for f in o["fills"]])
    age = np.array([f["ref_age_min"] for f in o["fills"]])
    md.append(f"Through the bid in T5's fill minute: median {np.median(ct):,.0f} contracts in {np.median(tr):,.0f} trades, "
              f"smallest {ct.min():,.0f} in {tr.min():,.0f}; under {CONTRACTS} contracts in {int((ct < CONTRACTS).sum())} "
              f"of {len(ct)}. The reference close was more than a minute old at {int((age > 0).sum())} bids, at most "
              f"{age.max()} minutes.\n")
    if "shared" in o:
        md.append(dc.table([{"": k, "T5 fills": v["fills"], "T5 net bps": bps(v["t5_net_bps"]), "strict fills":
                             v["strict"], "strict net bps": bps(v["strict_net_bps"])} for k, v in o["shared"].items()],
                           ["", "T5 fills", "T5 net bps", "strict fills", "strict net bps"]))
    md.append("\n## What follows\n")
    md.append("Stands: the rule on more of these perps (T13) may be proposed again; still no order, and the open "
              "permission question first." if o["pass"] else
              "Does not stand: the futures branch ends; T13 and T14 are withdrawn. No contract number, delay, level or "
              "coin is tried after these numbers.")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    from .. import data
    from ..collect import pit
    argv = sys.argv[1:] if argv is None else argv
    if "--fetch" in argv:
        pit.UA = "python-research"                          # this process only: a plain client name
        fetch = pit.paced(0.15)
        ms = {c: t5.fetch_product(p, fetch) for c, p in t5.PRODUCTS.items()}
        tape = Tape(fetch)
        warm(s1.run_all(ms, 0.0), ms, tape)
        save(Path(argv[argv.index("--fetch") + 1]), ms, tape)
        print(f"{len(tape.have)} minutes of trades stored")
        return 0
    ms, tape = load(Path(argv[argv.index("--judge") + 1]))
    hist = Path(argv[argv.index("--hist") + 1]) if "--hist" in argv else data.ROOT / "hist" / "binance_spot" / "klines_1m"
    a, b, _ = t5.span(ms)
    o = study(ms, tape, {c: t6.cut(s1.load(c, hist, t5.HI), a, b + MIN_US) for c in t5.PRODUCTS})
    o["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
    dc.write_results(NAME, markdown(o), HEAD)
    print(markdown(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
