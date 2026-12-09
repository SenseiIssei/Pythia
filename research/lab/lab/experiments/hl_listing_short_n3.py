"""N3: new Hyperliquid perps short against a BTC perp long, from the close of day L + 2 after the first candle.

Pre-registered in results/hl_listing_short_n3_prereg.md; results in results/hl_listing_short_n3.md and .json.

    PYTHIA_FREE=<lake with hl_perps_1d and perps_all> PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.hl_listing_short_n3 [--no-register]
    python -m lab.experiments.hl_listing_short_n3 --report      results/hl_listing_short_n3.md again from the .json

Reads every perp's daily candles (<free>/hl_perps_1d, lab.collect.hl_perps_1d) and hourly funding
(<free>/perps_all/hyperliquid, T12b), cut at 2026-07-01 00:00 UTC (the lockbox is not read). Events: perps whose first
candle L is from 2023-06-01, whose first funding comes at most 7 days after L and whose exit lies by 2026-06-30. Per
event and hold H (7, 30 days): short the perp and long BTC at the close of L + 2, out at the close of L + 2 + H, the
last close when delisted inside, or at the squeeze stop (high at 1.40 x entry). Taker fees and fixed half spreads,
funding on both legs. A 150 USD account at the 10 USD minimum beside. Two counted trials registered before any
number. No account, key, order or book.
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

NAME = "hl_listing_short_n3"
PREREG = "results/hl_listing_short_n3_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
CUT_US = pit.us_of(date(2026, 7, 1))
LAST_EXIT = date(2026, 6, 30)
FIRST_L = date(2023, 6, 1)
DAY_US = pit.DAY_US
ENTRY_LAG = 2
MAX_FUND_LAG = 7
STOP = 1.40
FEE = 4.5                                       # bps a fill, taker, base tier
HS_COIN, HS_BTC = 15.0, 1.0                     # half spreads, bps (judged)
HS_STRESS = (5.0, 40.0)
HOLDS = {"h30": 30, "h7": 7}
HALF = date(2025, 1, 1)
BOOT, SEED = 2000, 0
BAR = {"events": 40, "mean": 0.0100, "t": 2.0}
ACCOUNT, LEG_USD = 150.0, 10.0                  # the account and N a leg; margin per event N (both legs at 2x)
TRIALS = [{"id": f"hand:{NAME}:{k}", "family": "hand", "n": 1, "sharpe": None, "source": PREREG} for k in HOLDS]


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def load(free: Path) -> dict:
    """{"candles": {coin: frame day, open, high, low, close}, "funding": {coin: (ts array, rate array)},
    "first_fund": {coin: date}, "delisted": {coin: bool}, "max_ts": int}; nothing at or after CUT_US."""
    c = pl.read_parquet(free / "hl_perps_1d" / "candles.parquet")
    c = c.filter(pl.col("ts_us") + DAY_US <= CUT_US)
    max_ts = int(c["ts_us"].max()) + DAY_US if c.height else 0
    c = c.with_columns(day=pl.from_epoch(pl.col("ts_us"), time_unit="us").dt.date())
    candles = {g["coin"][0]: g.sort("ts_us").unique("day", keep="first", maintain_order=True)
               .select("day", "open", "high", "low", "close") for _, g in c.group_by("coin")}
    meta = json.loads((free / "hl_perps_1d" / "meta.json").read_text(encoding="utf-8"))
    delisted = {p["coin"]: p["delisted"] for p in meta["perps"]}
    fdir = free / "perps_all" / "hyperliquid"
    funding, first_fund = {}, {}
    for p in sorted(fdir.glob("funding/*.parquet")):
        df = (pl.read_parquet(p, columns=["ts_us", "funding_rate"])
              .filter((pl.col("ts_us") < CUT_US) & pl.col("funding_rate").is_not_null()).unique("ts_us").sort("ts_us"))
        if df.height:
            funding[p.stem] = (df["ts_us"].to_numpy(), df["funding_rate"].to_numpy())
            first_fund[p.stem] = pit.day_of(int(df["ts_us"][0]))
            max_ts = max(max_ts, int(df["ts_us"].max()))
    return {"candles": candles, "funding": funding, "first_fund": first_fund, "delisted": delisted, "max_ts": max_ts}


def fund_sum(funding: dict, coin: str, lo_us: int, hi_us: int) -> float:
    """Sum of the hourly rates settled in (lo_us, hi_us]."""
    if coin not in funding:
        return 0.0
    ts, f = funding[coin]
    a, b = np.searchsorted(ts, lo_us, side="right"), np.searchsorted(ts, hi_us, side="right")
    return float(f[a:b].sum())


# ---------------------------------------------------------------- the events

def universe(data: dict) -> tuple[list[dict], dict]:
    """The listings that can be events (any hold) and what was left out: {"before": n, "btc": n,
    "late_funding": [{"coin", "L", "first_fund"}], "no_funding": [coins], "short_history": [coins]}."""
    out, left = [], {"before": 0, "late_funding": [], "no_funding": [], "short_history": []}
    for coin, df in sorted(data["candles"].items()):
        if coin == "BTC" or df.is_empty():
            continue
        L = df["day"][0]
        if L < FIRST_L:
            left["before"] += 1
            continue
        ff = data["first_fund"].get(coin)
        if ff is None:
            left["no_funding"].append(coin)
            continue
        if (ff - L).days > MAX_FUND_LAG:
            left["late_funding"].append({"coin": coin, "L": str(L), "first_fund": str(ff)})
            continue
        if L + timedelta(days=ENTRY_LAG) not in set(df["day"].to_list()):
            left["short_history"].append(coin)
            continue
        out.append({"coin": coin, "L": L})
    return out, left


def trade(ev: dict, data: dict, hold: int, hs_coin: float = HS_COIN) -> dict | None:
    """One event at hold H: None when its planned exit lies after LAST_EXIT. Fractions of N."""
    coin, L = ev["coin"], ev["L"]
    entry_day = L + timedelta(days=ENTRY_LAG)
    plan_exit = entry_day + timedelta(days=hold)
    if plan_exit > LAST_EXIT:
        return None
    c = data["candles"][coin]
    b = data["candles"]["BTC"]
    cd = dict(zip(c["day"].to_list(), zip(c["open"].to_list(), c["high"].to_list(), c["close"].to_list())))
    bd = dict(zip(b["day"].to_list(), b["close"].to_list()))
    e_px, e_btc = cd[entry_day][2], bd.get(entry_day)
    if e_btc is None or not e_px > 0:
        return None
    exit_day, x_px, why = None, None, "hold"
    last_seen = entry_day
    for k in range(1, hold + 1):
        d = entry_day + timedelta(days=k)
        if d not in cd:
            continue
        last_seen = d
        o, h, cl = cd[d]
        if h >= STOP * e_px:
            exit_day, x_px, why = d, max(STOP * e_px, o), "stop"
            break
    if exit_day is None:
        if plan_exit in cd:
            exit_day, x_px = plan_exit, cd[plan_exit][2]
        else:                                           # no candle on the planned exit: delisted inside, last close
            exit_day, x_px, why = last_seen, cd[last_seen][2], "delisted" if last_seen < plan_exit else "hold"
    x_btc = bd.get(exit_day)
    if x_btc is None:
        prior = [d for d in bd if d <= exit_day]
        x_btc = bd[max(prior)]
    lo, hi = pit.us_of(entry_day) + DAY_US, pit.us_of(exit_day) + DAY_US
    coin_px = -(x_px / e_px - 1)
    btc_px = x_btc / e_btc - 1
    f_coin = fund_sum(data["funding"], coin, lo, hi)          # positive pays the short
    f_btc = -fund_sum(data["funding"], "BTC", lo, hi)         # the long pays positive funding
    cost = -(2 * (FEE + hs_coin) + 2 * (FEE + HS_BTC)) / 1e4
    net = coin_px + btc_px + f_coin + f_btc + cost
    return {"coin": coin, "L": str(L), "entry": str(entry_day), "exit": str(exit_day), "why": why,
            "coin_px": coin_px, "btc_px": btc_px, "funding": f_coin + f_btc, "cost": cost, "net": net}


def boot_months(rows: list[dict]) -> float:
    """5th percentile of the mean net over 2,000 resamples of the listing months."""
    by: dict[str, list[float]] = {}
    for r in rows:
        by.setdefault(r["L"][:7], []).append(r["net"])
    keys = sorted(by)
    rng = np.random.default_rng(SEED)
    means = []
    for _ in range(BOOT):
        pick = rng.integers(0, len(keys), len(keys))
        x = [v for i in pick for v in by[keys[i]]]
        means.append(float(np.mean(x)))
    return float(np.percentile(means, 5))


def summary(rows: list[dict]) -> dict:
    x = np.array([r["net"] for r in rows])
    n = len(x)
    if n < 2:
        return {"events": n}
    sd = float(x.std(ddof=1))
    halves = [[r["net"] for r in rows if date.fromisoformat(r["L"]) < HALF],
              [r["net"] for r in rows if date.fromisoformat(r["L"]) >= HALF]]
    return {"events": n, "mean": float(x.mean()), "median": float(np.median(x)), "won": float((x > 0).mean()),
            "t": float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0, "boot5": boot_months(rows),
            "halves": [{"events": len(h), "mean": float(np.mean(h)) if h else None} for h in halves],
            "parts": {k: float(np.mean([r[k] for r in rows])) for k in ("coin_px", "btc_px", "funding", "cost")},
            "stops": sum(r["why"] == "stop" for r in rows),
            "stop_mean": float(np.mean([r["net"] for r in rows if r["why"] == "stop"])) if any(
                r["why"] == "stop" for r in rows) else None,
            "delisted": sum(r["why"] == "delisted" for r in rows),
            "worst": min(rows, key=lambda r: r["net"]), "best": max(rows, key=lambda r: r["net"])}


def reading(s: dict) -> dict:
    h = [x["mean"] for x in s.get("halves", [])]
    rules = [("at least 40 events", s["events"] >= BAR["events"]),
             ("mean net above 100 bps", s.get("mean", -1) > BAR["mean"]),
             ("t above 2 and month bootstrap 5th percentile above 0", s.get("t", 0) > BAR["t"] and s.get("boot5", -1) > 0),
             ("both halves positive", len(h) == 2 and all(v is not None and v > 0 for v in h))]
    ok = all(v for _, v in rules)
    return {"verdict": "worth a forward paper book" if ok else "not worth it",
            "rules": [{"rule": k, "pass": v} for k, v in rules], "failed": [k for k, v in rules if not v]}


# ---------------------------------------------------------------- the 150 USD account

def path_pnl(r: dict, data: dict) -> list[tuple[date, float]]:
    """Daily P&L in USD of one event at N = LEG_USD a leg, the entry costs on the entry day and the exit costs on the
    exit day; the stop day's price is the stop price."""
    coin = r["coin"]
    e_day, x_day = date.fromisoformat(r["entry"]), date.fromisoformat(r["exit"])
    c = dict(zip(data["candles"][coin]["day"].to_list(), data["candles"][coin]["close"].to_list()))
    b = dict(zip(data["candles"]["BTC"]["day"].to_list(), data["candles"]["BTC"]["close"].to_list()))
    e_px, e_btc = c[e_day], b[e_day]
    uc, ub = LEG_USD / e_px, LEG_USD / e_btc
    half_cost = (FEE + HS_COIN + FEE + HS_BTC) / 1e4 * LEG_USD
    out = [(e_day, -half_cost)]
    pc, pb = e_px, e_btc
    d = e_day
    x_px = e_px * (1 - r["coin_px"])
    while d < x_day:
        d += timedelta(days=1)
        cc = x_px if d == x_day else c.get(d, pc)
        bb = b.get(d, pb)
        lo, hi = pit.us_of(d), pit.us_of(d) + DAY_US
        f = uc * pc * fund_sum(data["funding"], coin, lo, hi) - ub * pb * fund_sum(data["funding"], "BTC", lo, hi)
        pnl = -uc * (cc - pc) + ub * (bb - pb) + f
        if d == x_day:
            pnl -= half_cost
        out.append((d, pnl))
        pc, pb = cc, bb
    return out


def account(rows: list[dict], data: dict) -> dict:
    """Every event at N = 10 USD a leg while the free margin allows (margin N an event); daily returns on equity."""
    paths = {i: path_pnl(r, data) for i, r in enumerate(rows)}
    starts: dict[date, list[int]] = {}
    for i, r in enumerate(rows):
        starts.setdefault(date.fromisoformat(r["entry"]), []).append(i)
    if not starts:
        return {"taken": 0}
    d, end = min(starts), max(date.fromisoformat(r["exit"]) for r in rows)
    E, open_, taken, skipped, most, rets = ACCOUNT, {}, 0, 0, 0, []
    while d <= end:
        E0, pnl = E, 0.0
        for i in list(open_):
            for dd, v in paths[i]:
                if dd == d and dd != date.fromisoformat(rows[i]["entry"]):
                    pnl += v
            if date.fromisoformat(rows[i]["exit"]) <= d:
                del open_[i]
        for i in starts.get(d, []):
            if E + pnl - LEG_USD * (len(open_) + 1) >= 0:
                open_[i] = True
                taken += 1
                pnl += paths[i][0][1]
            else:
                skipped += 1
        most = max(most, len(open_))
        E = E0 + pnl
        rets.append(E / E0 - 1 if E0 > 0 else 0.0)
        d += timedelta(days=1)
    r = np.array(rets)
    idx = np.cumprod(1 + r)
    yrs = len(r) / 365
    return {"taken": taken, "skipped": skipped, "most_open": most, "days": len(r), "end_usd": float(E),
            "a_year": float(idx[-1] ** (1 / yrs) - 1) if idx[-1] > 0 else -1.0,
            "max_dd": float((idx / np.maximum.accumulate(np.concatenate([[1.0], idx]))[1:] - 1).min()),
            "dsr_all": metrics.dsr(r), "dsr_hand": metrics.dsr(r, family="hand")}


# ---------------------------------------------------------------- the run

def run(register: bool = True, free: Path | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    free = free or pit.FREE
    data = load(free)
    if "BTC" not in data["candles"] or "BTC" not in data["funding"]:
        raise SystemExit("no BTC candles or funding, the run stops")
    if data["max_ts"] > CUT_US:
        raise SystemExit("a row at or after the cut was read, the run stops")
    evs, left = universe(data)
    o: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
               "free": str(free), "trials": [t["id"] for t in TRIALS], "listings": len(evs),
               "left_out": left, "rules": {}}
    for name, hold in HOLDS.items():
        rows = [t for t in (trade(e, data, hold) for e in evs) if t]
        s = summary(rows)
        stress = {}
        for hs in HS_STRESS:
            rs = [t for t in (trade(e, data, hold, hs) for e in evs) if t]
            ss = summary(rs)
            stress[str(hs)] = {k: ss.get(k) for k in ("mean", "t", "boot5")}
        o["rules"][name] = {"hold": hold, "summary": s, "reading": reading(s), "stress": stress,
                            "account": account(rows, data), "events": rows}
        log(f"{name}: {s['events']} events, mean {s.get('mean', 0) * 1e4:+.0f} bps, {o['rules'][name]['reading']['verdict']}")
    o["pool"] = metrics.trial_pool(None)["n_trials"]
    return o


# ---------------------------------------------------------------- the results file

HEAD = """# N3: new Hyperliquid perps short against BTC, from day 3 after the listing

Pre-registered in `results/hl_listing_short_n3_prereg.md` (committed first). Code: `lab.experiments.hl_listing_short_n3`,
data `lab.collect.hl_perps_1d`, tests `tests/test_hl_listing_short_n3.py`. The tables below the marker are generated.
"""


def _b(v) -> str:
    return "n/a" if v is None else f"{v * 1e4:+.0f}"


def _p(v, f: str = "+.1f") -> str:
    return "n/a" if v is None else f"{v * 100:{f}} %"


def markdown(o: dict) -> str:
    lf = o["left_out"]
    md = [f"Generated {o['generated']}. Lake `{o['free']}`; nothing at or after 2026-07-01 00:00 UTC read. Costs a "
          f"round trip: 4 taker fills at {FEE} bps, half spreads {HS_COIN} bps on the new perp and {HS_BTC} on BTC "
          f"(judged), {HS_STRESS[0]:g} and {HS_STRESS[1]:g} beside. Squeeze stop at {STOP:.2f} x entry. Trials: "
          f"{', '.join(o['trials'])} (counted); pool {o['pool']:,}.\n",
          f"## Listings\n\n{o['listings']} listings can be events. Left out: {lf['before']} first traded before "
          f"2023-06-01; {len(lf['late_funding'])} whose first funding came more than {MAX_FUND_LAG} days after the "
          f"first candle (pre-launch hyperps and relistings); {len(lf['no_funding'])} without funding; "
          f"{len(lf['short_history'])} without a candle on day L + 2.\n",
          "Left out for late funding: " + ", ".join(f"{x['coin']} ({x['L']}, {x['first_fund']})"
                                                     for x in lf["late_funding"]) + ".\n"]
    if lf["no_funding"] or lf["short_history"]:
        md.append(f"Without funding: {', '.join(lf['no_funding']) or 'none'}. Without day L + 2: "
                  f"{', '.join(lf['short_history']) or 'none'}.\n")
    md.append("## Rules\n\nPer event in bps of N (net of costs at 15 bps), t of the mean, the month bootstrap's 5th "
              "percentile:\n")
    rows = []
    for k, x in o["rules"].items():
        s = x["summary"]
        rows.append({"rule": k, "events": s["events"], "mean": _b(s.get("mean")), "median": _b(s.get("median")),
                     "won": _p(s.get("won"), ".0f"), "t": f"{s.get('t', 0):.2f}", "boot 5 %": _b(s.get("boot5")),
                     "half 1 / half 2": " / ".join(f"{_b(h['mean'])} ({h['events']})" for h in s.get("halves", [])),
                     "stops (mean)": f"{s.get('stops', 0)} ({_b(s.get('stop_mean'))})", "delisted": s.get("delisted"),
                     "verdict": x["reading"]["verdict"]})
    md.append(dc.table(rows, ["rule", "events", "mean", "median", "won", "t", "boot 5 %", "half 1 / half 2",
                              "stops (mean)", "delisted", "verdict"]))
    md.append("\nThe mean per event split (bps of N) and the cost stresses (mean / t):\n")
    md.append(dc.table([{"rule": k, "coin price (short)": _b(x["summary"]["parts"]["coin_px"]),
                         "BTC price (long)": _b(x["summary"]["parts"]["btc_px"]),
                         "funding": _b(x["summary"]["parts"]["funding"]), "costs": _b(x["summary"]["parts"]["cost"]),
                         **{f"at {hs} bps": f"{_b(st['mean'])} / {st['t']:.2f}" if st.get("t") is not None else "n/a"
                            for hs, st in x["stress"].items()}} for k, x in o["rules"].items()],
                       ["rule", "coin price (short)", "BTC price (long)", "funding", "costs"]
                       + [f"at {hs} bps" for hs in next(iter(o["rules"].values()))["stress"]]))
    md.append("\nThe 150 USD account (every event at 10 USD a leg while the margin allows):\n")
    md.append(dc.table([{"rule": k, "taken": a["taken"], "skipped": a["skipped"], "most open": a["most_open"],
                         "end USD": f"{a['end_usd']:.2f}", "a year": _p(a["a_year"]), "max DD": _p(a["max_dd"]),
                         "DSR all / hand": f"{a['dsr_all']:.3f} / {a['dsr_hand']:.3f}"}
                        for k, x in o["rules"].items() for a in [x["account"]]],
                       ["rule", "taken", "skipped", "most open", "end USD", "a year", "max DD", "DSR all / hand"]))
    md.append("\n## Reading\n")
    for k, x in o["rules"].items():
        r = x["reading"]
        md.append(f"- **{k}: {r['verdict']}**" + ("." if not r["failed"] else ": fails " + "; ".join(r["failed"]) + "."))
    for k, x in o["rules"].items():
        s = x["summary"]
        md.append(f"- {k} worst event {s['worst']['coin']} ({s['worst']['L']}, {s['worst']['why']}) "
                  f"{_b(s['worst']['net'])} bps; best {s['best']['coin']} ({s['best']['L']}) {_b(s['best']['net'])} bps.")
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
