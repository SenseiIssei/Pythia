"""R2: HYPE and Hyperliquid's fees, does a day of unusually high volume lead HYPE's next day?

Pre-registered in results/hype_fees_r2_prereg.md; results in results/hype_fees_r2.md and .json.

    PYTHIA_FREE=<lake with hl_perps_1d and perps_all> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hype_fees_r2 [--no-register]
    python -m lab.experiments.hype_fees_r2 --report      results/hype_fees_r2.md again from the .json

Reads every main-dex perp's daily candles (<free>/hl_perps_1d) and HYPE's and BTC's hourly funding
(<free>/perps_all/hyperliquid/funding), cut at 2026-07-01 00:00 UTC (the lockbox is not read). V(t) is the daily
notional of all perps without HYPE, z(t) ln V(t) against the 30 days before. Long HYPE at 1x over day t + 1 when
z(t) >= 1, else flat; funding paid, 11 bps a round trip. HLP over the same days from results/hlp_history.json. One
counted trial registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc
from .hip3_gold_q3 import block_boot
from .hl_basis_p9 import hlp_over

NAME = "hype_fees_r2"
PREREG = "results/hype_fees_r2_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
COIN, HEDGE = "HYPE", "BTC"
CUT_US = pit.us_of(date(2026, 7, 1))
DAY_US, HOUR_US = pit.DAY_US, pit.HOUR_US
WIN, K = 30, 1.0
K_BESIDE = (0.5, 1.5)
FILL = 5.5e-4                                       # 4.5 bps taker + 1 bp half spread
FILL_WIDE = 7.5e-4                                  # 4.5 + 3, beside
FILL_HEDGE = 5.0e-4                                 # BTC: 4.5 + 0.5, beside
BAR = {"trips": 20, "days_held": 60, "a_year": 0.08, "t": 2.0}
ACCOUNT = 150.0
TRIALS = [{"id": f"hand:{NAME}:long", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


# ---------------------------------------------------------------- the data

def _funding(p: Path, days: list[date]) -> np.ndarray:
    """The sum of the settlements in (00:00 of d, 00:00 of d + 1] per day; nan on a day without any."""
    f = (pl.read_parquet(p, columns=["ts_us", "funding_rate"])
         .filter((pl.col("ts_us") <= CUT_US) & pl.col("funding_rate").is_not_null())
         .with_columns(h=pl.col("ts_us") - pl.col("ts_us") % HOUR_US)
         .with_columns(d=(pl.col("h") - 1) // DAY_US)
         .group_by("d").agg(pl.col("funding_rate").sum()))
    m = dict(zip(f["d"].to_list(), f["funding_rate"].to_list()))
    return np.array([m.get(pit.us_of(d) // DAY_US, math.nan) for d in days])


def load(free: Path) -> dict:
    """HYPE's days with its close, BTC's close, V without HYPE, both fundings, all closed before the cut."""
    c = (pl.scan_parquet(free / "hl_perps_1d" / "candles.parquet").select("coin", "ts_us", "close", "volume")
         .filter(pl.col("ts_us") + DAY_US <= CUT_US))
    own = c.filter(pl.col("coin").is_in([COIN, HEDGE])).collect()
    v = (c.filter(pl.col("coin") != COIN).group_by("ts_us")
         .agg(v=(pl.col("close") * pl.col("volume")).sum(), n=pl.len()).collect())
    px = {k: dict(own.filter(pl.col("coin") == k).select("ts_us", "close").iter_rows()) for k in (COIN, HEDGE)}
    vol = {t: (x, n) for t, x, n in v.select("ts_us", "v", "n").iter_rows()}
    ts = sorted(px[COIN])
    if not ts or any(b - a != DAY_US for a, b in zip(ts, ts[1:])):
        raise SystemExit("HYPE's daily candles have a gap, the run stops")
    if any(t not in vol or t not in px[HEDGE] for t in ts):
        raise SystemExit("a day without volume or BTC, the run stops")
    days = [pit.day_of(t) for t in ts]
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    return {"days": days, "px": np.array([px[COIN][t] for t in ts]), "btc": np.array([px[HEDGE][t] for t in ts]),
            "v": np.array([vol[t][0] for t in ts]), "perps": [vol[ts[0]][1], vol[ts[-1]][1]],
            "fund": _funding(fdir / f"{COIN}.parquet", days), "fund_btc": _funding(fdir / f"{HEDGE}.parquet", days),
            "max_ts": ts[-1] + DAY_US}


# ---------------------------------------------------------------- the rule

def zscores(v: np.ndarray) -> np.ndarray:
    """z of ln V on each day against the 30 days before it; nan for the first 30."""
    x = np.log(v)
    z = np.full(len(x), np.nan)
    for i in range(WIN, len(x)):
        w = x[i - WIN:i]
        sd = w.std(ddof=1)
        if sd > 0:
            z[i] = (x[i] - w.mean()) / sd
    return z


def returns(px: np.ndarray) -> np.ndarray:
    return np.concatenate([[np.nan], px[1:] / px[:-1] - 1])


def position(z: np.ndarray, k: float = K, delay: int = 0) -> np.ndarray:
    """1 on day j when z of day j - 1 (minus the delay) is at least k."""
    pos = np.zeros(len(z))
    lag = 1 + delay
    pos[lag:] = np.nan_to_num(z[:-lag], nan=-np.inf) >= k
    return pos


def book(pos: np.ndarray, gross: np.ndarray, fill: float) -> tuple[np.ndarray, np.ndarray]:
    """Daily net returns and costs: an entry is charged on the first day held, an exit on the last."""
    prev, nxt = np.concatenate([[0.0], pos[:-1]]), np.concatenate([pos[1:], [0.0]])
    cost = fill * (pos * (1 - prev) + pos * (1 - nxt))
    return pos * gross - cost, cost


def trips(days: list[date], pos: np.ndarray, ret: np.ndarray, fund: np.ndarray, net: np.ndarray) -> list[dict]:
    out, j = [], 0
    while j < len(pos):
        if not pos[j]:
            j += 1
            continue
        e = j
        while e + 1 < len(pos) and pos[e + 1]:
            e += 1
        s = slice(j, e + 1)
        out.append({"entry": str(days[j] - timedelta(days=1)), "exit": str(days[e]), "days": e - j + 1,
                    "price": float(ret[s].sum()), "funding": float(-fund[s].sum()), "net": float(net[s].sum())})
        j = e + 1
    return out


def stats(days: list[date], r: np.ndarray, pos: np.ndarray) -> dict:
    idx = np.cumprod(1 + r)
    h = len(r) // 2
    return {"first": str(days[0]), "last": str(days[-1]), "days": len(r), "days_held": int(pos.sum()),
            "trips": int((np.diff(np.concatenate([[0.0], pos])) > 0).sum()),
            "a_year": float(idx[-1] ** (365.25 / len(r)) - 1), "total": float(idx[-1] - 1), "boot5": block_boot(r),
            "halves": [float(np.prod(1 + r[:h]) - 1), float(np.prod(1 + r[h:]) - 1)],
            "max_dd": float((idx / np.maximum.accumulate(np.concatenate([[1.0], idx]))[1:] - 1).min())}


def welch(a: np.ndarray, b: np.ndarray) -> dict:
    if len(a) < 2 or len(b) < 2:
        return {"on": None, "off": None, "diff": None, "t": 0.0, "n": [len(a), len(b)]}
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    d = float(a.mean() - b.mean())
    return {"on": float(a.mean()), "off": float(b.mean()), "diff": d, "t": d / se if se > 0 else 0.0,
            "n": [len(a), len(b)]}


def reading(s: dict, sig: dict, hlp: float | None) -> dict:
    rules = [("at least 20 round trips and 60 days held",
              s["trips"] >= BAR["trips"] and s["days_held"] >= BAR["days_held"]),
             ("above 8 % a year and above HLP over the same days",
              s["a_year"] > BAR["a_year"] and hlp is not None and s["a_year"] > hlp),
             ("7-day block bootstrap 5th percentile above 0", s["boot5"] > 0),
             ("both halves positive", all(x > 0 for x in s["halves"])),
             ("HYPE minus BTC better after a signal, Welch's t above 2", sig["t"] > BAR["t"])]
    failed = [k for k, v in rules if not v]
    return {"verdict": "not worth it" if failed else "worth a forward paper book",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules], "failed": failed}


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None, raw_hlp: dict | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    d = load(free)
    if d["max_ts"] > CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    if raw_hlp is None:
        raw_hlp = json.loads((RESULTS / "hlp_history.json").read_text(encoding="utf-8"))["raw"]
    z, ret, btc = zscores(d["v"]), returns(d["px"]), returns(d["btc"])
    a = WIN + 1                                                         # the 32nd candle, the first day after a signal
    days = d["days"][a:]
    missing = int(np.isnan(d["fund"][a:]).sum())
    fund, fund_btc = np.nan_to_num(d["fund"]), np.nan_to_num(d["fund_btc"])
    gross = (ret - fund)[a:]

    def view(pos: np.ndarray, g: np.ndarray = gross, fill: float = FILL) -> tuple[dict, np.ndarray]:
        net, _ = book(pos[a:], g, fill)
        return stats(days, net, pos[a:]), net

    pos = position(z)
    s, net = view(pos)
    s["dsr_all"], s["dsr_hand"] = metrics.dsr(net), metrics.dsr(net, family="hand")
    s["parts"] = {"price": float((pos * np.nan_to_num(ret))[a:].sum()), "funding": float(-(pos * fund)[a:].sum()),
                  "costs": float(-book(pos[a:], gross, FILL)[1].sum())}
    hlp = hlp_over(raw_hlp, days[0], days[-1])
    on = pos[a:] > 0
    rel = (ret - btc)[a:]
    sig = welch(rel[on], rel[~on])
    half = 0.5 * ((ret - fund) - (btc - fund_btc))[a:]                  # legs of C / 2
    beside = {"half spread 3 bps": view(pos, fill=FILL_WIDE)[0],
              **{f"z at least {k}": view(position(z, k))[0] for k in K_BESIDE},
              "a day later": view(position(z, delay=1))[0],
              "against BTC (legs of C / 2)": view(pos, half, 0.5 * (FILL + FILL_HEDGE))[0],
              "always long HYPE": view(np.ones(len(z)))[0]}
    zz = z[a - 1:-1]                                                    # z of the day before each judged day
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "free": str(free),
         "trials": [t["id"] for t in TRIALS], "first_candle": str(d["days"][0]), "perps_in_v": d["perps"],
         "days_without_funding": missing, "summary": s, "hlp_year": hlp, "signal": sig,
         "raw_next_day": welch(ret[a:][on], ret[a:][~on]),
         "corr": {"same day": float(np.corrcoef(z[a - 1:], ret[a - 1:])[0, 1]),
                  "next day": float(np.corrcoef(zz, ret[a:])[0, 1])},
         "reading": reading(s, sig, hlp), "beside": beside, "account": {"start": ACCOUNT,
                                                                      "end": ACCOUNT * (1 + s["total"])},
         "trips": trips(days, pos[a:], ret[a:], fund[a:], net),
         "pool": metrics.trial_pool(None)["n_trials"]}
    print(f"long: {s['trips']} round trips, {s['days_held']} days held, {s['a_year'] * 100:+.1f} % a year, "
          f"signal t {sig['t']:+.2f}, {o['reading']['verdict']}", flush=True)
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# R2: HYPE and Hyperliquid's fees, does a day of unusually high volume lead HYPE's next day?

Pre-registered in `results/hype_fees_r2_prereg.md` (committed first). Code: `lab.experiments.hype_fees_r2`, data
`lab.collect.hl_perps_1d` and the lake's funding, tests `tests/test_hype_fees_r2.py`. The tables below the marker are
generated.
"""


def _p(v, f="+.1f") -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:{f}} %"


def _b(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 1e4:+.1f}"


def _row(name: str, s: dict) -> dict:
    return {"": name, "round trips": s["trips"], "days held": s["days_held"], "a year": _p(s["a_year"]),
            "boot 5 % (bps a day)": _b(s["boot5"]), "halves": " / ".join(_p(h) for h in s["halves"]),
            "max DD": _p(s["max_dd"])}


def markdown(o: dict) -> str:
    s, g, w = o["summary"], o["signal"], o["raw_next_day"]
    cols = ["", "round trips", "days held", "a year", "boot 5 % (bps a day)", "halves", "max DD"]
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. HYPE's candles from "
          f"{o['first_candle']}; judged days {s['first']} to {s['last']} ({s['days']}); {o['perps_in_v'][0]} to "
          f"{o['perps_in_v'][1]} perps in V; days without a funding row: {o['days_without_funding']}. Costs a fill: 4.5 + "
          f"1 bps. Returns on C at 1x. Trial: {', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n",
          "## The rule\n",
          dc.table([{**_row("long HYPE after z at least 1", s), "HLP": _p(o["hlp_year"]),
                     "verdict": o["reading"]["verdict"]}], cols + ["HLP", "verdict"]),
          f"\nSums on C over the days held: price {_p(s['parts']['price'])}, funding {_p(s['parts']['funding'])}, costs "
          f"{_p(s['parts']['costs'])}. DSR all / hand: {s['dsr_all']:.3f} / {s['dsr_hand']:.3f}. A "
          f"{o['account']['start']:.0f} USD account fully in the rule ends at {o['account']['end']:.2f} USD.",
          "\n## The signal itself\n",
          dc.table([{"next day": k, "after a signal (bps)": _b(x["on"]), "other days (bps)": _b(x["off"]),
                     "difference": _b(x["diff"]), "Welch t": x["t"], "days": f"{x['n'][0]} / {x['n'][1]}"}
                    for k, x in (("HYPE minus BTC (judged)", g), ("HYPE", w))],
                   ["next day", "after a signal (bps)", "other days (bps)", "difference", "Welch t", "days"]),
          f"\nCorrelation of z with HYPE's return: same day {o['corr']['same day']:+.3f}, next day "
          f"{o['corr']['next day']:+.3f}.",
          "\n## Beside, not judged\n",
          dc.table([_row(k, x) for k, x in o["beside"].items()], cols),
          "\n## Round trips (bps of C)\n",
          dc.table([{"entry": t["entry"], "exit": t["exit"], "days": t["days"], "price": _b(t["price"]),
                     "funding": _b(t["funding"]), "net": _b(t["net"])} for t in o["trips"]],
                   ["entry", "exit", "days", "price", "funding", "net"]) if o["trips"] else "none",
          "\n## Verdict by the registered rules\n"]
    r = o["reading"]
    md.append(f"- **long: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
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
