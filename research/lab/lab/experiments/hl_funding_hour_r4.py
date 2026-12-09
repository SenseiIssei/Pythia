"""R4: the funding hour, does taking the side that is paid extreme funding on Hyperliquid pay?

Pre-registered in results/hl_funding_hour_r4_prereg.md; results in results/hl_funding_hour_r4.md and .json.

    PYTHIA_FREE=<scratch folder> python -m lab.experiments.hl_funding_hour_r4 --fetch
    PYTHIA_FREE=<scratch folder with hl_candles_4h and perps_all> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hl_funding_hour_r4 [--no-register]
    python -m lab.experiments.hl_funding_hour_r4 --report      results/hl_funding_hour_r4.md again from the .json

--fetch asks Hyperliquid once for the 4-hour candles of every main-dex perp, live and delisted, up to 2026-07-01
00:00 UTC (the lockbox is never asked for), into <free>/hl_candles_4h. The study reads them and the hourly funding in
<free>/perps_all/hyperliquid/funding. Every 4 hours the rate settled an hour earlier decides: at least 20 bps in size,
the paid side is taken at the last close before the settlement and held while the signal stays, BTC against it. HLP
over the same days from results/hlp_history.json. One counted trial registered before any number. No account, key,
order or book.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from ..collect.hl_perps_1d import API, perps
from . import director_common as dc
from .hip3_gold_q3 import block_boot
from .hl_basis_p9 import hlp_over

NAME = "hl_funding_hour_r4"
PREREG = "results/hl_funding_hour_r4_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
HEDGE = "BTC"
HOUR_US, DAY_US = pit.HOUR_US, pit.DAY_US
BLOCK = 4 * HOUR_US
LO_US, MID_US, CUT_US = (pit.us_of(d) for d in (date(2024, 10, 1), date(2025, 8, 16), date(2026, 7, 1)))
THR, THR_BESIDE = 20e-4, (10e-4, 30e-4)
FRAC, SLOTS = 0.25, 4
MIN_USD = 1e6                                       # the last 24 hours' volume times close
TAKER, HALF, HALF_BTC = 4.5e-4, 10e-4, 0.5e-4
HALF_BESIDE = (5e-4, 20e-4)
BAR = {"trips": 100, "days": 60, "t": 2.0, "a_year": 0.08}
ACCOUNT = 150.0
TRIALS = [{"id": f"hand:{NAME}:paid_side", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]
PARTS = ("price", "btc", "funding", "costs")


# ---------------------------------------------------------------- the data

def fetch(free: Path, get: pit.Fetch | None = None) -> dict:
    """Every perp's 4-hour candles from two days before the window to the cut, once."""
    get = get or pit.paced(1.2)
    coins = perps(get(API, {"type": "meta"}))
    frames, errors = [], {}
    for p in coins:
        def one(p=p, c=p["coin"]) -> None:
            raw = get(API, {"type": "candleSnapshot", "req": {"coin": c, "interval": "4h",
                            "startTime": (LO_US - 2 * DAY_US) // 1000, "endTime": CUT_US // 1000 - 1}})
            rows = [(c, int(x["t"]) * 1000, float(x["h"]), float(x["l"]), float(x["c"]), float(x["v"]), int(x["n"]))
                    for x in raw or [] if int(x["t"]) * 1000 + BLOCK <= CUT_US]
            p["candles"] = len(rows)
            if rows:
                frames.append(pl.DataFrame(rows, orient="row", schema={
                    "coin": pl.Utf8, "ts_us": pl.Int64, "high": pl.Float64, "low": pl.Float64, "close": pl.Float64,
                    "volume": pl.Float64, "n": pl.Int64}))
        pit.step(errors, p["coin"], one)
    out = free / "hl_candles_4h"
    out.mkdir(parents=True, exist_ok=True)
    pl.concat(frames).write_parquet(out / "candles.parquet", compression="zstd")
    doc = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "perps": coins, "errors": errors}
    (out / "meta.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"{len(coins)} perps, {sum(x.height for x in frames):,} candles, errors {errors}", flush=True)
    return doc


def load(free: Path) -> dict:
    """On the 4-hour boundaries k of the window: each coin's close before k (carried on over a gap), the trades and the
    24-hour volume behind k, the high and low after k, the rate settled an hour before k and the four from k on."""
    c = (pl.read_parquet(free / "hl_candles_4h" / "candles.parquet")
         .filter((pl.col("ts_us") + BLOCK <= CUT_US) & (pl.col("ts_us") >= LO_US - 6 * BLOCK)))
    fdir = free / "perps_all" / "hyperliquid" / "funding"
    names = sorted(c["coin"].unique().to_list())
    coins = [x for x in names if (fdir / f"{x}.parquet").exists()]
    at = {x: i for i, x in enumerate(coins)}
    if HEDGE not in at:
        raise SystemExit("no BTC, the run stops")
    K, N = (CUT_US - LO_US) // BLOCK, len(coins)
    raw = {f: np.full((K + 6, N), np.nan) for f in ("close", "high", "low", "usd", "n")}   # row r ends at k = r - 5
    c = c.filter(pl.col("coin").is_in(coins)).with_columns(usd=pl.col("volume") * pl.col("close"))
    r = ((c["ts_us"] - LO_US) // BLOCK + 6).to_numpy()
    j = np.array([at[x] for x in c["coin"]])
    for f, a in raw.items():
        a[r, j] = c[f].to_numpy()
    if np.isnan(raw["close"][:, at[HEDGE]]).any():
        raise SystemExit("BTC's candles have a gap, the run stops")
    last = np.full(N, -1)                                            # the boundary at which a coin's last candle ends
    np.maximum.at(last, j, r - 5)
    usd = sum(raw["usd"][i:i + K + 1] for i in range(6))             # nan when one of the six is missing
    close = raw["close"]
    for i in range(1, len(close)):
        np.copyto(close[i], close[i - 1], where=np.isnan(close[i]))
    sig, fund = np.full((K + 1, N), np.nan), np.full((K, 4, N), np.nan)
    top = 0
    for x, i in at.items():
        f = (pl.scan_parquet(fdir / f"{x}.parquet").select("ts_us", "funding_rate")
             .filter((pl.col("ts_us") < CUT_US) & (pl.col("ts_us") >= LO_US - HOUR_US)
                     & pl.col("funding_rate").is_not_null()).collect())
        if not f.height:
            continue
        top = max(top, f["ts_us"].max())
        h = ((f["ts_us"].to_numpy() + HOUR_US // 2) // HOUR_US) - LO_US // HOUR_US
        v = f["funding_rate"].to_numpy()
        ok = (h >= 0) & (h < 4 * K)
        fund[h[ok] // 4, h[ok] % 4, i] = v[ok]
        s = h % 4 == 3                                               # an hour before a boundary
        sig[(h[s] + 1) // 4, i] = v[s]
    return {"coins": coins, "btc": at[HEDGE], "close": close[5:], "n": raw["n"][5:], "usd": usd,
            "high": raw["high"][6:], "low": raw["low"][6:], "last": last, "sig": sig, "fund": fund,
            "no_funding": [x for x in names if x not in at], "max_us": max(int(c["ts_us"].max()) + BLOCK, top)}


# ---------------------------------------------------------------- the rule

def simulate(d: dict, thr: float = THR, half: float = HALF, hedge: bool = True, side: int = 0, late: int = 0) -> dict:
    """The book over the window: its equity at every boundary before that boundary's trades (the last one after them),
    the round trips and the skipped signals. `side` keeps only longs (1) or shorts (-1); `late` uses the signals that
    many blocks later."""
    px, b, K = d["close"], d["btc"], len(d["close"]) - 1
    sig = np.vstack([np.full((late, px.shape[1]), np.nan), d["sig"][:-late]]) if late else d["sig"]
    fill, fill_b = TAKER + half, (TAKER + HALF_BTC if hedge else 0.0)
    E, eq, held, trips, skip = 1.0, np.empty(K + 1), {}, [], Counter()
    missing = blocks = 0

    def shut(c: int, k: int) -> None:
        nonlocal E
        p = held.pop(c)
        cost = p["u"] * px[k, c] * fill + p["ub"] * px[k, b] * fill_b
        E -= cost
        p["costs"] -= cost
        trips.append({"coin": d["coins"][c], "side": p["s"], "k": p["k"], "blocks": k - p["k"], "rate": p["rate"],
                      "got": p["got"] / (4 * (k - p["k"])), "worst": p["worst"],
                      **{x: p[x] / p["n0"] for x in PARTS}, "net": sum(p[x] for x in PARTS) / p["n0"]})

    for k in range(K + 1):
        eq[k] = E
        want = {}
        if k < K:
            for c in np.flatnonzero(np.abs(sig[k]) >= thr):
                s = -1 if sig[k, c] > 0 else 1
                if c != b and side in (0, s):
                    want[int(c)] = s
        for c in list(held):
            if d["last"][c] <= k:                                    # delisted, or the window's end
                want.pop(c, None)
                shut(c, k)
            elif want.get(c) != held[c]["s"]:
                shut(c, k)
        base = E
        for c in sorted((c for c in want if c not in held), key=lambda c: (-abs(sig[k, c]), d["coins"][c])):
            if not np.isfinite(d["usd"][k, c]):
                skip["a candle of the last 24 hours missing"] += 1
            elif d["usd"][k, c] < MIN_USD:
                skip["under 1 million USD in 24 hours"] += 1
            elif not d["n"][k, c] >= 1:
                skip["no trade in the last candle"] += 1
            elif len(held) >= SLOTS:
                skip["four positions held"] += 1
            else:
                n0 = FRAC * base
                cost = n0 * (fill + fill_b)
                E -= cost
                held[c] = {"s": want[c], "k": k, "n0": n0, "u": n0 / px[k, c], "ub": n0 / px[k, b] if hedge else 0.0,
                           "rate": float(sig[k, c]), "got": 0.0, "worst": 0.0, "price": 0.0, "btc": 0.0,
                           "funding": 0.0, "costs": -cost}
        if k == K:
            break
        for c, p in held.items():
            f = d["fund"][k, :, c]
            missing += int(np.isnan(f).sum())
            blocks += 1
            got = -p["s"] * float(np.nansum(f))                      # a positive rate is paid by the longs
            m = {"price": p["s"] * p["u"] * (px[k + 1, c] - px[k, c]),
                 "btc": -p["s"] * p["ub"] * (px[k + 1, b] - px[k, b]),
                 "funding": got * p["u"] * px[k, c] + p["s"] * float(np.nansum(d["fund"][k, :, b])) * p["ub"] * px[k, b]}
            for x, v in m.items():
                p[x] += v
                E += v
            p["got"] += got
            x = d["low"][k, c] if p["s"] > 0 else d["high"][k, c]
            if np.isfinite(x):
                p["worst"] = min(p["worst"], p["s"] * (x * p["u"] / p["n0"] - 1))
    eq[K] = E                                                        # after the last closes
    return {"eq": eq, "trips": trips, "skip": dict(skip), "missing_rates": missing, "blocks": blocks}


# ---------------------------------------------------------------- the numbers

def clustered(net: np.ndarray, day: np.ndarray) -> dict:
    """The mean and its t with standard errors clustered by day."""
    n = len(net)
    g = np.unique(day, return_inverse=True)[1] if n else np.array([], int)
    G = int(g.max()) + 1 if n else 0
    if G < 2:
        return {"mean": float(net.mean()) if n else 0.0, "t": 0.0, "n": n, "days": G}
    m = float(net.mean())
    se = math.sqrt(G / (G - 1) * float((np.bincount(g, net - m) ** 2).sum())) / n
    return {"mean": m, "t": m / se if se > 0 else 0.0, "n": n, "days": G}


def stats(s: dict) -> tuple[dict, np.ndarray]:
    eq, t = s["eq"], s["trips"]
    e = eq[::6]
    r = e[1:] / e[:-1] - 1
    h = (MID_US - LO_US) // DAY_US
    net, day = np.array([x["net"] for x in t]), np.array([x["k"] // 6 for x in t], int)
    coin, per_day = defaultdict(float), defaultdict(float)
    for x in t:
        coin[x["coin"]] += x["net"]
        per_day[x["k"] // 6] += x["net"]
    best = max(coin.items(), key=lambda v: v[1], default=None)
    return {"trip": clustered(net, day), "total": float(e[-1] / e[0] - 1), "boot5": block_boot(r),
            "a_year": float((e[-1] / e[0]) ** (365.25 / len(r)) - 1),
            "halves": [float(e[h] / e[0] - 1), float(e[-1] / e[h] - 1)],
            "max_dd": float((eq / np.maximum.accumulate(eq) - 1).min()),
            "sum": float(net.sum()), "best_coin": best,
            "sum_wo_coin": float(net.sum() - (best[1] if best else 0.0)),
            "sum_wo_days": float(net.sum() - sum(sorted(per_day.values(), reverse=True)[:5])),
            "blocks_held": s["blocks"], "won": float((net > 0).mean()) if len(net) else 0.0,
            "parts": {p: float(np.mean([x[p] for x in t])) if t else 0.0 for p in PARTS}}, r


def reading(s: dict, hlp: float | None) -> dict:
    t = s["trip"]
    if t["n"] < BAR["trips"] or t["days"] < BAR["days"]:
        return {"verdict": "rests, too few round trips", "rules": [], "failed": ["at least 100 round trips on 60 days"]}
    rules = [("a round trip's mean net return above 0 with t above 2", t["mean"] > 0 and t["t"] > BAR["t"]),
             ("above 8 % a year and above HLP over the same days",
              s["a_year"] > BAR["a_year"] and hlp is not None and s["a_year"] > hlp),
             ("7-day block bootstrap 5th percentile above 0", s["boot5"] > 0),
             ("both halves positive", all(x > 0 for x in s["halves"])),
             ("positive without the best coin and without the five best days",
              s["sum_wo_coin"] > 0 and s["sum_wo_days"] > 0)]
    failed = [k for k, v in rules if not v]
    return {"verdict": "not worth it" if failed else "worth a forward paper book",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules], "failed": failed}


def when(k: int) -> str:
    return datetime.fromtimestamp((LO_US + k * BLOCK) / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")


def quarter(x: dict) -> str:
    w = when(x["k"])
    return f"{w[:4]} Q{(int(w[5:7]) + 2) // 3}"


def groups(trips: list[dict], key) -> list[dict]:
    g = defaultdict(list)
    for x in trips:
        g[key(x)].append(x)
    return [{"key": k, "n": len(v), **{p: float(np.mean([x[p] for x in v])) for p in ("net", *PARTS)},
             "sum": float(sum(x["net"] for x in v))} for k, v in g.items()]


def run(register: bool = True, free: Path | None = None, raw_hlp: dict | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    d = load(free)
    if d["max_us"] > CUT_US:
        raise SystemExit("a row after the cut was read, the run stops")
    if raw_hlp is None:
        raw_hlp = json.loads((RESULTS / "hlp_history.json").read_text(encoding="utf-8"))["raw"]
    b = simulate(d)
    s, r = stats(b)
    s["dsr_all"], s["dsr_hand"] = metrics.dsr(r), metrics.dsr(r, family="hand")
    hlp = hlp_over(raw_hlp, pit.day_of(LO_US), pit.day_of(CUT_US - DAY_US))
    views = {"without the BTC leg": {"hedge": False}, "longs only": {"side": 1}, "shorts only": {"side": -1},
             **{f"rate at least {x * 1e4:.0f} bps": {"thr": x} for x in THR_BESIDE},
             **{f"half spread {x * 1e4:.0f} bps": {"half": x} for x in HALF_BESIDE},
             "signals one block late": {"late": 1}}
    t = b["trips"]
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "free": str(free),
         "trials": [x["id"] for x in TRIALS], "perps": len(d["coins"]), "no_funding": d["no_funding"], "summary": s,
         "hlp_year": hlp, "reading": reading(s, hlp), "skipped": b["skip"], "missing_rates": b["missing_rates"],
         "rates": {"signal": float(np.mean([abs(x["rate"]) for x in t])) if t else None,
                   "received": float(np.mean([x["got"] for x in t])) if t else None},
         "worst": min((x["worst"] for x in t), default=0.0),
         "beside": {k: stats(simulate(d, **v))[0] for k, v in views.items()},
         "quarters": sorted(groups(t, quarter), key=lambda x: x["key"]),
         "coins": sorted(groups(t, lambda x: x["coin"]), key=lambda x: -x["sum"]),
         "account": {"start": ACCOUNT, "end": ACCOUNT * (1 + s["total"])},
         "trips": [{**x, "entry": when(x["k"])} for x in t], "pool": metrics.trial_pool(None)["n_trials"]}
    print(f"paid side: {s['trip']['n']} round trips on {s['trip']['days']} days, {s['trip']['mean'] * 1e4:+.1f} bps each "
          f"(t {s['trip']['t']:+.2f}), {s['a_year'] * 100:+.1f} % a year, {o['reading']['verdict']}", flush=True)
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# R4: the funding hour, does taking the side that is paid extreme funding on Hyperliquid pay?

Pre-registered in `results/hl_funding_hour_r4_prereg.md` (committed first). Code: `lab.experiments.hl_funding_hour_r4`,
data its own `--fetch` (4-hour candles) and the lake's funding, tests `tests/test_hl_funding_hour_r4.py`. The tables
below the marker are generated.
"""


def _p(v, f="+.1f") -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 100:{f}} %"


def _b(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v * 1e4:+.1f}"


def _row(name: str, s: dict) -> dict:
    return {"": name, "round trips": s["trip"]["n"], "net each (bps)": _b(s["trip"]["mean"]), "t": s["trip"]["t"],
            **{f"{p} (bps)": _b(s["parts"][p]) for p in PARTS}, "a year": _p(s["a_year"]),
            "halves": " / ".join(_p(h) for h in s["halves"]), "max DD": _p(s["max_dd"])}


def markdown(o: dict) -> str:
    s = o["summary"]
    cols = ["", "round trips", "net each (bps)", "t", *(f"{p} (bps)" for p in PARTS), "a year", "halves", "max DD"]
    g = ["n", "net (bps)", *(f"{p} (bps)" for p in PARTS), "sum (bps)"]

    def grp(x: dict, name: str) -> dict:
        return {name: x["key"], "n": x["n"], **{f"{p} (bps)": _b(x[p]) for p in ("net", *PARTS, "sum")}}

    best, coins = s["best_coin"] or ["none", 0.0], o["coins"]
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing after 2026-07-01 00:00 UTC read. {o['perps']} perps, "
          f"2024-10-01 to 2026-06-30. Trial: {', '.join(o['trials'])} (counted); pool {o['pool']:,}. Bps of a position's "
          f"coin leg at entry; a year, halves and drawdown of the book's equity.\n",
          "## The rule\n", dc.table([_row("the paid side, BTC against it", s)], cols),
          f"\n{s['trip']['days']} entry days, {s['blocks_held']} blocks of 4 hours held, {_p(s['won'], '.0f')} of the "
          f"round trips won. HLP over the same days {_p(o['hlp_year'])} a year. Bootstrap 5th percentile "
          f"{_b(s['boot5'])} bps a day. Sum of all round trips {_b(s['sum'])} bps, without the best coin ({best[0]}) "
          f"{_b(s['sum_wo_coin'])}, without the five best days {_b(s['sum_wo_days'])}. DSR all / hand: "
          f"{s['dsr_all']:.3f} / {s['dsr_hand']:.3f}.",
          f"\nRate at the signal {_b(o['rates']['signal'])} bps an hour in size, received while held "
          f"{_b(o['rates']['received'])}. Worst price against an open position {_p(o['worst'])}. Missing settlements "
          f"while held: {o['missing_rates']}. Signals skipped: "
          + (", ".join(f"{k} {v}" for k, v in sorted(o["skipped"].items())) or "none")
          + f". A {o['account']['start']:.0f} USD account ends at {o['account']['end']:.2f} USD.",
          "\n## Beside, not judged\n", dc.table([_row(k, x) for k, x in o["beside"].items()], cols),
          "\n## By quarter of entry\n", dc.table([grp(x, "quarter") for x in o["quarters"]], ["quarter", *g]),
          "\n## By coin, the ten best and the ten worst\n",
          dc.table([grp(x, "coin") for x in (coins if len(coins) <= 20 else coins[:10] + coins[-10:])], ["coin", *g]),
          "\n## Verdict by the registered rules\n"]
    r = o["reading"]
    md.append(f"- **paid side: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--fetch" in argv:
        return 1 if fetch(pit.FREE)["errors"] else 0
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
