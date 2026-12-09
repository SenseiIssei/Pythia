"""Q1: the weekend move of xyz's HIP-3 equity perps, faded or followed over the Monday.

Pre-registered in results/hip3_weekend_q1_prereg.md; results in results/hip3_weekend_q1.md and .json.

    PYTHIA_FREE=<lake with hip3_1d> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hip3_weekend_q1 [--no-register]
    python -m lab.experiments.hip3_weekend_q1 --report      results/hip3_weekend_q1.md again from the .json

Reads xyz's daily candles and funding (<free>/hip3_1d, lab.collect.hip3_1d), cut at 2026-07-01 00:00 UTC (the lockbox
is not read). Per weekend with a US market day on both sides and per market of UNIVERSE with candles Friday to Monday
and 1M USD traded on the Friday: the weekend move w (Sunday's close over Friday's), a position at Monday 00:00 UTC when
|w| >= K (against w: fade, with it: follow), out at Monday's close, funding received, 24 bps a round trip. A
weekend's return is the mean of its positions. Two counted trials registered before any number. No account, key,
order or book.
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
from ..collect.xstocks import us_holidays
from . import director_common as dc

NAME = "hip3_weekend_q1"
PREREG = "results/hip3_weekend_q1_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
DEX = "xyz"
CUT_US = pit.us_of(date(2026, 7, 1))
LAST_SAT = date(2026, 6, 27)                    # the weekend ending 2026-06-28
DAY_US = pit.DAY_US
K = 0.01
K_BESIDE = (0.0, 0.02)
MIN_NOTIONAL = 1_000_000.0
MIN_MARKETS = 5
FEE, HS = 9.0, 3.0                              # bps a fill, judged: HIP-3's base taker outside growth mode
COSTS_BESIDE = {"growth 0.9 + 3": (0.9, 3.0), "wide 9 + 14": (9.0, 14.0)}
BOOT, SEED = 2000, 0
BAR = {"weekends": 25, "positions": 150, "mean": 0.0020, "t": 2.0}
ACCOUNT, ORDER_USD, TOP = 150.0, 10.0, 5
INDEX = ("XYZ100", "SP500")
# xyz's markets on a single US-listed stock, a US-listed equity ETF or a US equity index (names as on xyz, without
# the dex prefix). Everything else on xyz is left out and named in the result: commodities, currencies, rates, volatility,
# non-US stocks and indices, companies before their listing, and names not identified for sure.
UNIVERSE = INDEX + (
    "TSLA", "NVDA", "HOOD", "INTC", "PLTR", "COIN", "META", "AAPL", "MSFT", "ORCL", "GOOGL", "AMZN", "AMD", "MU",
    "SNDK", "MSTR", "CRCL", "NFLX", "COST", "LLY", "TSM", "RIVN", "BABA", "USAR", "CRWV", "GME", "HIMS", "DKNG", "BX",
    "MRVL", "RKLB", "ZM", "EBAY", "ARM", "ASML", "BB", "DELL", "IBM", "AVGO", "NOW", "NBIS", "WDC", "NOK", "QCOM", "BE",
    "AMAT", "GEV", "IREN", "NET", "CRWD", "RDDT", "AAOI", "MRNA", "BMNR", "CVX", "LRCX", "UMC", "TWST", "GLW", "ACN",
    "TTWO", "ICE", "MELI", "STX", "PANW", "SNAP", "SNOW", "SMCI", "RBLX", "WULF", "COHR", "APP", "NU", "LITE", "STRC",
    "EWY", "EWJ", "EWZ", "EWT", "XLE", "SMH", "XBI", "URNM", "KORU", "MAGS", "SOXL", "SOXS", "TQQQ")
RULES = {"fade": -1, "follow": 1}
TRIALS = [{"id": f"hand:{NAME}:{k}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for k in RULES]


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def load(free: Path) -> dict:
    """{"days": {market: {day: (close, notional)}}, "funding": {market: (ts, rate)}, "listed": [names],
    "max_ts": newest candle close or settlement read}; nothing after CUT_US."""
    c = pl.read_parquet(free / "hip3_1d" / "candles.parquet", columns=["coin", "ts_us", "close", "volume"])
    c = c.filter((pl.col("ts_us") + DAY_US <= CUT_US) & pl.col("coin").str.starts_with(f"{DEX}:"))
    max_ts = int(c["ts_us"].max()) + DAY_US if c.height else 0
    days: dict[str, dict] = {}
    for coin, t, cl, v in c.sort("coin", "ts_us").iter_rows():
        days.setdefault(coin.split(":", 1)[1], {})[pit.day_of(t)] = (cl, v * cl)
    funding = {}
    fp = free / "hip3_1d" / "funding.parquet"
    if fp.exists():
        f = (pl.read_parquet(fp, columns=["coin", "ts_us", "funding_rate"])
             .filter((pl.col("ts_us") <= CUT_US) & pl.col("funding_rate").is_not_null()).sort("coin", "ts_us"))
        if f.height:
            max_ts = max(max_ts, int(f["ts_us"].max()))
        for g in f.partition_by("coin"):
            funding[g["coin"][0].split(":", 1)[1]] = (g["ts_us"].to_numpy(), g["funding_rate"].to_numpy())
    mp = free / "hip3_1d" / "meta.json"                              # a collector run with --coins writes none
    meta = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {"markets": []}
    listed = [m["coin"].split(":", 1)[1] for m in meta["markets"]]
    return {"days": days, "funding": funding, "listed": listed, "max_ts": max_ts}


def market_day(d: date) -> bool:
    return d.weekday() < 5 and d not in us_holidays(d.year)


def fund_sum(funding: dict, m: str, lo_us: int, hi_us: int) -> tuple[float, int]:
    """Sum and count of the settlements in (lo_us, hi_us]."""
    if m not in funding:
        return 0.0, 0
    ts, f = funding[m]
    a, b = np.searchsorted(ts, lo_us, side="right"), np.searchsorted(ts, hi_us, side="right")
    return float(f[a:b].sum()), int(b - a)


def weekends(data: dict, universe: tuple[str, ...] = UNIVERSE, min_markets: int = MIN_MARKETS,
             open_day=market_day) -> list[dict]:
    """Every weekend in range with its eligible market rows: {"sat", "rows": [{"m", "w", "mon", "fund", "nfund"}]}.
    From the first weekend with min_markets eligible markets to LAST_SAT, when open_day holds for its Friday and its
    Monday (R3, lab.experiments.hip3_commodity_r3, passes its own universe and calendar)."""
    firsts = [min(v) for m, v in data["days"].items() if m in universe and v]
    if not firsts:
        return []
    sat = min(firsts) + timedelta(days=(5 - min(firsts).weekday()) % 7)
    out, started = [], False
    while sat <= LAST_SAT:
        fri, sun, mon = sat - timedelta(days=1), sat + timedelta(days=1), sat + timedelta(days=2)
        if open_day(fri) and open_day(mon):
            rows = []
            for m in universe:
                d = data["days"].get(m) or {}
                if not all(x in d for x in (fri, sat, sun, mon)) or d[fri][1] < MIN_NOTIONAL:
                    continue
                lo = pit.us_of(mon)
                fs, nf = fund_sum(data["funding"], m, lo, lo + DAY_US)
                rows.append({"m": m, "w": d[sun][0] / d[fri][0] - 1, "mon": d[mon][0] / d[sun][0] - 1,
                             "fund": fs, "nfund": nf})
            started = started or len(rows) >= min_markets
            if started:
                out.append({"sat": str(sat), "rows": rows})
        sat += timedelta(days=7)
    return out


def positions(wk: list[dict], sign: int, k: float = K, fee: float = FEE, hs: float = HS) -> list[dict]:
    """Every position: {"sat", "m", "w", "net", "px", "fund", "cost"} (fractions of notional)."""
    cost = 2 * (fee + hs) / 1e4
    out = []
    for e in wk:
        for r in e["rows"]:
            if abs(r["w"]) < k or r["w"] == 0:
                continue
            pos = sign * (1 if r["w"] > 0 else -1)
            px, fund = pos * r["mon"], -pos * r["fund"]
            out.append({"sat": e["sat"], "m": r["m"], "w": r["w"], "px": px, "fund": fund, "cost": -cost,
                        "net": px + fund - cost, "nofund": r["nfund"] == 0})
    return out


def by_weekend(pos: list[dict]) -> list[tuple[str, float, int]]:
    g: dict[str, list[float]] = {}
    for p in pos:
        g.setdefault(p["sat"], []).append(p["net"])
    return [(s, float(np.mean(v)), len(v)) for s, v in sorted(g.items())]


def summary(pos: list[dict]) -> dict:
    wk = by_weekend(pos)
    x = np.array([v for _, v, _ in wk])
    n = len(x)
    if n < 2:
        return {"weekends": n, "positions": len(pos)}
    sd = float(x.std(ddof=1))
    rng = np.random.default_rng(SEED)
    boot = [float(x[rng.integers(0, n, n)].mean()) for _ in range(BOOT)]
    h = n // 2
    return {"weekends": n, "positions": len(pos), "mean": float(x.mean()), "median": float(np.median(x)),
            "won": float((x > 0).mean()), "t": float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0,
            "boot5": float(np.percentile(boot, 5)), "halves": [float(x[:h].mean()), float(x[h:].mean())],
            "parts": {k: float(np.mean([p[k] for p in pos])) for k in ("px", "fund", "cost")},
            "per_position": float(np.mean([p["net"] for p in pos])),
            "no_funding": sum(p["nofund"] for p in pos), "first": wk[0][0], "last": wk[-1][0]}


def reading(s: dict) -> dict:
    rules = [("at least 25 weekends and 150 positions",
              s["weekends"] >= BAR["weekends"] and s["positions"] >= BAR["positions"]),
             ("mean weekend net above 20 bps", s.get("mean", -1) > BAR["mean"]),
             ("t above 2 and weekend bootstrap 5th percentile above 0",
              s.get("t", 0) > BAR["t"] and s.get("boot5", -1) > 0),
             ("both halves positive", all(v > 0 for v in s.get("halves", [-1])))]
    ok = all(v for _, v in rules)
    return {"verdict": "worth a forward paper book" if ok else "not worth it",
            "rules": [{"rule": k, "pass": v} for k, v in rules], "failed": [k for k, v in rules if not v]}


def slope(wk: list[dict]) -> dict:
    """OLS of Monday's move on the weekend move over all market-weekends (no threshold)."""
    w = np.array([r["w"] for e in wk for r in e["rows"]])
    y = np.array([r["mon"] for e in wk for r in e["rows"]])
    if len(w) < 3 or w.std() == 0:
        return {"n": len(w)}
    b = float(np.cov(w, y, ddof=1)[0, 1] / w.var(ddof=1))
    a = float(y.mean() - b * w.mean())
    res = y - a - b * w
    se = float(math.sqrt(res.var(ddof=2) / (w.var(ddof=1) * (len(w) - 1))))
    return {"n": int(len(w)), "slope": b, "t": b / se if se > 0 else 0.0,
            "corr": float(np.corrcoef(w, y)[0, 1]) if y.std() > 0 else float("nan")}


def account(pos: list[dict]) -> dict:
    """150 USD, each weekend the TOP largest |w| positions at 10 USD each; the P&L lands on the Monday; daily
    returns over the calendar for the DSR."""
    g: dict[str, list[dict]] = {}
    for p in pos:
        g.setdefault(p["sat"], []).append(p)
    if not g:
        return {"weekends": 0}
    pnl = {date.fromisoformat(s) + timedelta(days=2): sum(ORDER_USD * p["net"] for p in
                                                          sorted(v, key=lambda p: -abs(p["w"]))[:TOP])
           for s, v in g.items()}
    d, end = min(pnl), max(pnl)
    E, rets, path = ACCOUNT, [], [ACCOUNT]
    while d <= end:
        E0 = E
        E += pnl.get(d, 0.0)
        rets.append(E / E0 - 1 if E0 > 0 else 0.0)
        path.append(E)
        d += timedelta(days=1)
    p = np.array(path)
    yrs = len(rets) / 365.25
    return {"weekends": len(pnl), "end_usd": float(E), "a_year": float((E / ACCOUNT) ** (1 / yrs) - 1) if E > 0 else -1.0,
            "max_dd": float((p / np.maximum.accumulate(p) - 1).min()),
            "dsr_all": metrics.dsr(np.array(rets)), "dsr_hand": metrics.dsr(np.array(rets), family="hand")}


def per_market(pos: list[dict]) -> list[dict]:
    g: dict[str, list[float]] = {}
    for p in pos:
        g.setdefault(p["m"], []).append(p["net"])
    return sorted(({"market": m, "positions": len(v), "net_bps": float(np.mean(v)) * 1e4} for m, v in g.items()),
                  key=lambda r: -r["positions"])


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    data = load(free)
    if data["max_ts"] > CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    wk = weekends(data)
    left = sorted(m for m in data["listed"] if m not in UNIVERSE)
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "universe": list(UNIVERSE),
               "left_out": left, "not_on_xyz": sorted(set(UNIVERSE) - set(data["listed"])),
               "weekends_in_range": len(wk), "market_weekends": sum(len(e["rows"]) for e in wk),
               "slope": slope(wk), "rules": {}}
    for name, sign in RULES.items():
        pos = positions(wk, sign)
        s = summary(pos)
        beside = {f"k {k:.0%}": {x: summary(positions(wk, sign, k)).get(x) for x in ("weekends", "positions", "mean", "t")}
                  for k in K_BESIDE}
        beside |= {c: {x: summary(positions(wk, sign, K, *fh)).get(x) for x in ("weekends", "positions", "mean", "t")}
                   for c, fh in COSTS_BESIDE.items()}
        idx = [p for p in pos if p["m"] in INDEX]
        sgl = [p for p in pos if p["m"] not in INDEX]
        beside |= {"index perps": {"positions": len(idx), "per_position": float(np.mean([p["net"] for p in idx]))
                                   if idx else None},
                   "single names and ETFs": {"positions": len(sgl), "per_position":
                                             float(np.mean([p["net"] for p in sgl])) if sgl else None}}
        o["rules"][name] = {"summary": s, "reading": reading(s), "beside": beside, "account": account(pos),
                            "markets": per_market(pos), "weekends": by_weekend(pos)}
        log(f"{name}: {s['weekends']} weekends, {s['positions']} positions, mean "
            f"{s.get('mean', 0) * 1e4:+.1f} bps, {o['rules'][name]['reading']['verdict']}")
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# Q1: the weekend move of HIP-3 equity perps, faded or followed over the Monday

Pre-registered in `results/hip3_weekend_q1_prereg.md` (committed first). Code: `lab.experiments.hip3_weekend_q1`,
data `lab.collect.hip3_1d`, tests `tests/test_hip3_weekend_q1.py`. The tables below the marker are generated.
"""


def _b(v) -> str:
    return "n/a" if v is None else f"{v * 1e4:+.1f}"


def _p(v) -> str:
    return "n/a" if v is None else f"{v * 100:+.1f} %"


def markdown(o: dict) -> str:
    sl = o["slope"]
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. Judged costs: "
          f"two taker fills at {FEE:g} bps plus {HS:g} bps half spread each ({2 * (FEE + HS):g} bps a round trip). "
          f"k = {K:.0%}. Trials: {', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n",
          f"## Universe and weekends\n\n{len(o['universe'])} markets in the universe"
          + (f" ({', '.join(o['not_on_xyz'])} not on xyz)" if o["not_on_xyz"] else "")
          + f"; {o['weekends_in_range']} weekends in range, {o['market_weekends']} market-weekends with candles Friday "
          f"to Monday and {MIN_NOTIONAL / 1e6:g}M USD on the Friday. Left out of xyz's list: {', '.join(o['left_out'])}.\n",
          f"Monday's move on the weekend move over all market-weekends: slope {sl.get('slope', float('nan')):+.3f} "
          f"(t {sl.get('t', float('nan')):.2f}, correlation {sl.get('corr', float('nan')):+.3f}, n {sl['n']}).\n",
          "## Rules\n\nPer weekend in bps (the mean of its positions, net of judged costs and funding):\n"]
    rows = []
    for k, x in o["rules"].items():
        s = x["summary"]
        rows.append({"rule": k, "weekends": s["weekends"], "positions": s["positions"], "mean": _b(s.get("mean")),
                     "median": _b(s.get("median")), "won": f"{s.get('won', 0):.0%}", "t": f"{s.get('t', 0):.2f}",
                     "boot 5 %": _b(s.get("boot5")), "half 1 / half 2": " / ".join(_b(h) for h in s.get("halves", [])),
                     "verdict": x["reading"]["verdict"]})
    md.append(dc.table(rows, ["rule", "weekends", "positions", "mean", "median", "won", "t", "boot 5 %",
                              "half 1 / half 2", "verdict"]))
    md.append("\nPer position (bps of notional) and beside the judged case (mean per weekend in bps / t):\n")
    md.append(dc.table([{"rule": k, "price": _b(x["summary"]["parts"]["px"]), "funding": _b(x["summary"]["parts"]["fund"]),
                         "costs": _b(x["summary"]["parts"]["cost"]), "no funding rows": x["summary"]["no_funding"],
                         **{c: f"{_b(v['mean'])} / {v['t']:.2f}" if v.get("t") is not None else "n/a"
                            for c, v in x["beside"].items() if "mean" in v},
                         "index perps": f"{_b(x['beside']['index perps']['per_position'])} "
                                        f"({x['beside']['index perps']['positions']})",
                         "single names and ETFs": f"{_b(x['beside']['single names and ETFs']['per_position'])} "
                                                  f"({x['beside']['single names and ETFs']['positions']})"}
                        for k, x in o["rules"].items() if "parts" in x["summary"]],
                       ["rule", "price", "funding", "costs", "no funding rows", "k 0%", "k 2%", "growth 0.9 + 3",
                        "wide 9 + 14", "index perps", "single names and ETFs"]))
    md.append("\nThe 150 USD account (each weekend the 5 largest moves at 10 USD):\n")
    md.append(dc.table([{"rule": k, "weekends": a["weekends"], "end USD": f"{a.get('end_usd', 0):.2f}",
                         "a year": _p(a.get("a_year")), "max DD": _p(a.get("max_dd")),
                         "DSR all / hand": f"{a.get('dsr_all', 0):.3f} / {a.get('dsr_hand', 0):.3f}"}
                        for k, x in o["rules"].items() for a in [x["account"]]],
                       ["rule", "weekends", "end USD", "a year", "max DD", "DSR all / hand"]))
    md.append("\nMarkets with the most positions (fade, bps a position):\n")
    md.append(dc.table([{"market": r["market"], "positions": r["positions"], "net": f"{r['net_bps']:+.1f}"}
                        for r in o["rules"]["fade"]["markets"][:15]], ["market", "positions", "net"]))
    md.append("\n## Reading\n")
    for k, x in o["rules"].items():
        r = x["reading"]
        md.append(f"- **{k}: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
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
