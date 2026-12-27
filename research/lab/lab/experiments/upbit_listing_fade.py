"""Fading Upbit won listings: short the coin's existing perp at the close of the listing day, long BTC's, 7 days.

Pre-registered in results/upbit_listing_fade_prereg.md; events in results/upbit_listing_fade_events.csv, results in
results/upbit_listing_fade.md and .json.

    python -m lab.experiments.upbit_listing_fade --events       the event table with every exclusion, no return
    PYTHIA_TRIALS_REGISTRY=<the run's copy> \
        python -m lab.experiments.upbit_listing_fade [--no-register]     the one run, on the committed table
    python -m lab.experiments.upbit_listing_fade --report       results/upbit_listing_fade.md again from the .json

Reads the stored files only (<data>/flow, hist/binance_um, free/perps_all), bars and funding cut at 2026-07-01 00:00
UTC (the lockbox is not read). --events looks at each perp's bars from d - 30 to d and at Upbit's close of d, never
after. One counted trial, registered before any number. No account, key, order or book.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import metrics
from ..collect import pit
from . import director_common as dc

NAME = "upbit_listing_fade"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = Path(__file__).resolve().parents[2] / "results"
EVENTS = RESULTS / f"{NAME}_events.csv"
DAY_US = pit.DAY_US
CUT_US = pit.us_of(date(2026, 7, 1))
FIRST_D, LAST_EXIT = date(2021, 1, 1), date(2026, 6, 30)
HOLD, MIN_AGE = 7, 30
BREAK = 1.5                                     # an open this far from the close before it: another coin's ticker
CLASH = 1.5                                     # Upbit's close in USD this far from the perp's: another coin
COST, STRESS = 0.0040, 0.0080                   # the pair's round trip, of N
VALIDATION = date(2024, 1, 1)                   # R6: in sample before, validation from here
BOOT, SEED = 10_000, 0
BAR = {"events": 60, "mean": 0.0150, "t": 2.0}
PEGGED = ("USDT", "USDC", "USD1", "USDE", "USDS", "XAUT")
RENAMED = {"POL": "MATIC", "G": "GAL", "MANTRA": "OM"}
ALIAS = {"BEAM": "BEAMX", "RAY": "RAYSOL", "MET2": "MET"}
MULTIPLIERS = ("", "1000", "10000", "1000000", "1M")
COLS = ["market", "day", "status", "reason", "perp", "perp_first", "age_days", "price_ratio", "hyperliquid", "kraken",
        "note"]
TRIALS = [{"id": f"hand:{NAME}:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}]


def data_root() -> Path:
    return Path(os.environ.get("PYTHIA_DATA", "/data"))


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- the data

def bars(root: Path, symbol: str, upto: date | None = None, cut: int = CUT_US) -> pl.DataFrame:
    """The perp's stored daily bars by day (open, high, close, volume), to the lockbox or to `upto` if earlier. Only
    upbit_fade_unread passes another cut."""
    cut = cut if upto is None else min(cut, pit.us_of(upto) + DAY_US)
    files = sorted((root / "hist/binance_um/klines_1d" / f"symbol={symbol}").glob("*.parquet"))
    if not files:
        return pl.DataFrame(schema={"day": pl.Date, "open": pl.Float64, "high": pl.Float64, "close": pl.Float64,
                                    "volume": pl.Float64})
    df = pl.concat([pl.read_parquet(p, columns=["open_time_us", "open", "high", "close", "volume"]) for p in files])
    return (df.filter(pl.col("open_time_us") + DAY_US <= cut).unique("open_time_us", keep="first").sort("open_time_us")
            .with_columns(day=pl.from_epoch("open_time_us", time_unit="us").dt.date())
            .select("day", "open", "high", "close", "volume"))


def funding(root: Path, symbol: str, cut: int = CUT_US) -> list[tuple[int, float]]:
    """The perp's settlements before the lockbox as (time to the minute in us, rate)."""
    files = sorted((root / "hist/binance_um/funding" / f"symbol={symbol}").glob("*.parquet"))
    if not files:
        return []
    df = (pl.concat([pl.read_parquet(p, columns=["funding_time_us", "funding_rate"]) for p in files])
          .filter((pl.col("funding_time_us") < cut) & pl.col("funding_rate").is_not_null())
          .with_columns(ts=(pl.col("funding_time_us") + 30_000_000) // 60_000_000 * 60_000_000)
          .unique("ts", keep="first").sort("ts"))
    return list(zip(df["ts"].to_list(), df["funding_rate"].to_list()))


def usdkrw(root: Path, d: date) -> float | None:
    fx = pl.read_parquet(root / "flow/fx_usdkrw.parquet").filter(pl.col("day_us") <= pit.us_of(d)).sort("day_us")
    return float(fx["usdkrw"][-1]) if fx.height else None


def venue_days(root: Path) -> dict[str, dict[str, list[tuple[date, date | None]]]]:
    """{venue: {coin: [(first day, last day or None)]}}: Hyperliquid's first funding day, Kraken's opening time."""
    out: dict[str, dict] = {"hyperliquid": {}, "kraken": {}}
    for venue, sub in (("hyperliquid", "hyperliquid"), ("kraken", "kraken_futures")):
        for v in json.loads((root / "free/perps_all" / sub / "listings.json").read_text(encoding="utf-8")).values():
            first = pit.day_of(v["opening_us"]) if v.get("opening_us") else date.fromisoformat(v["first_day"])
            last = date.fromisoformat(v["last_day"]) if v.get("last_day") else None
            out[venue].setdefault(v["base"], []).append((first, last))
    return out


def live_on(spans: dict[str, list], coin: str, d: date) -> bool:
    return any(a <= d and (b is None or b > d) for a, b in spans.get(coin, []))


# ---------------------------------------------------------------- the event table (no return)

def symbols_of(root: Path, coin: str) -> list[str]:
    """The stored USDT perps of an Upbit coin, multiplied contracts included."""
    names = [ALIAS[coin]] if coin in ALIAS else [m + coin for m in MULTIPLIERS]
    base = root / "hist/binance_um/klines_1d"
    return [f"{n}USDT" for n in names if any((base / f"symbol={n}USDT").glob("*.parquet"))]


def multiple(symbol: str, coin: str) -> float:
    m = symbol[: -len("USDT")][: -len(ALIAS.get(coin, coin))]
    return {"": 1.0, "1M": 1e6}.get(m) or float(m)


def broken(b: pl.DataFrame, d: date) -> str | None:
    """Why the perp's bars from d - 30 to d are not one living contract, or None."""
    w = b.filter((pl.col("day") >= d - timedelta(days=MIN_AGE)) & (pl.col("day") <= d))
    dead = MIN_AGE + 1 - w.filter(pl.col("volume") > 0).height
    if dead:
        return f"{dead} of {MIN_AGE + 1} days without a bar or volume"
    jump = (w["open"][1:] / w["close"][:-1]).to_numpy()
    k = int(np.argmax(np.abs(np.log(jump))))
    if abs(math.log(jump[k])) > math.log(BREAK):
        return f"opens at {jump[k]:.3g} times the close before it on {w['day'][k + 1]}"
    return None


def earlier_break(b: pl.DataFrame) -> str:
    """The last day before d - 30 on which the ticker was dead or jumped to another price: its age counts an older coin."""
    j = (pl.col("open") / pl.col("close").shift(1)).log().abs() > math.log(BREAK)
    w = b.filter(j.fill_null(False) | (pl.col("volume") <= 0))
    return f"ticker broken before, last on {w['day'][-1]}" if w.height else ""


def judge(root: Path, market: str, d: date, venues: dict, last: date = LAST_EXIT, name: str | None = None) -> dict:
    """One market's row of the event table: status event, before (2020's, shown beside), unread or out. `last` and
    `name` (the coin's ticker as a perp where Upbit's differs) are upbit_fade_unread's."""
    coin = name or market.split("-", 1)[1]
    r = dict.fromkeys(COLS, "") | {"market": market, "day": str(d), "status": "out"}
    if d + timedelta(days=HOLD) > last:
        return r | {"status": "unread", "reason": "exit after 2026-06-30"}
    if coin in PEGGED:
        return r | {"reason": "pegged"}
    if coin in RENAMED:
        return r | {"reason": "renamed or migrated", "note": f"{RENAMED[coin]} before"}
    syms = symbols_of(root, coin)
    if not syms:
        return r | {"reason": "no perp"}
    b = {s: bars(root, s, d, pit.us_of(last) + DAY_US) for s in syms}
    old = {s: x["day"][0] for s, x in b.items() if x.height and (d - x["day"][0]).days >= MIN_AGE}
    if not old:
        started = {s: x["day"][0] for s, x in b.items() if x.height}
        s = min(started, key=started.get) if started else syms[0]
        return r | {"reason": "perp under 30 days old", "perp": s, "perp_first": str(started.get(s, "")),
                    "age_days": (d - started[s]).days if s in started else "",
                    "note": "" if s in started else "opened after d"}
    why = {s: broken(b[s], d) for s in old}
    s = min(old, key=lambda s: (why[s] is not None, old[s]))
    r |= {"perp": s, "perp_first": str(old[s]), "age_days": (d - old[s]).days}
    if why[s]:
        return r | {"reason": "perp dead or reused", "note": why[s]}
    up = (pl.scan_parquet(root / "flow/upbit_krw_1d.parquet")
          .filter((pl.col("market") == market) & (pl.col("day_us") == pit.us_of(d))).collect())
    ratio = float(up["close"][0]) / usdkrw(root, d) / (float(b[s]["close"][-1]) / multiple(s, coin))
    r["price_ratio"] = f"{ratio:.4g}"
    if abs(math.log(ratio)) > math.log(CLASH):
        return r | {"reason": "ticker clash"}
    hl, kr = (live_on(venues[v], ALIAS[coin] if coin == "MET2" else coin, d) for v in ("hyperliquid", "kraken"))
    return r | {"status": "event" if d >= FIRST_D else "before", "hyperliquid": "yes" if hl else "no",
                "kraken": "yes" if kr else "no", "note": earlier_break(b[s])}


def table(root: Path) -> list[dict]:
    """Every won market that opened after the store's first day and from 2020 (Binance's perps start there)."""
    up = pl.read_parquet(root / "flow/upbit_krw_1d.parquet", columns=["market", "day_us"])
    first = up.group_by("market").agg(pl.col("day_us").min()).sort("day_us", "market")
    venues = venue_days(root)
    return [judge(root, m, pit.day_of(t), venues) for m, t in first.iter_rows() if pit.day_of(t) >= date(2020, 1, 1)]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_events(path: Path = EVENTS) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------- one trade

def fund_sum(rates: list[tuple[int, float]], closes: dict[date, float], d: date, x: date) -> float:
    """Settlements after the close of d up to the close of x, each on the last daily close over the entry's."""
    lo, hi = pit.us_of(d) + DAY_US, pit.us_of(x) + DAY_US
    out = 0.0
    for ts, f in rates:
        if lo < ts <= hi:
            k = pit.day_of(ts) - timedelta(days=1)
            while k not in closes:
                k -= timedelta(days=1)
            out += f * closes[k] / closes[d]
    return out


def trade(ev: dict, coin: tuple[pl.DataFrame, list], btc: tuple[pl.DataFrame, list], cost: float = COST,
          last: date = LAST_EXIT) -> dict:
    """Short the coin's perp and long BTC's from the close of d to the close of d + 7, fractions of N."""
    d = date.fromisoformat(ev["day"])
    plan = d + timedelta(days=HOLD)
    if plan > last:
        raise SystemExit(f"{ev['market']} exits after {last}, the run stops")
    alive = coin[0].filter((pl.col("day") >= d) & (pl.col("day") <= plan) & (pl.col("volume") > 0))
    c = dict(zip(alive["day"].to_list(), alive["close"].to_list()))
    b = dict(zip(btc[0]["day"].to_list(), btc[0]["close"].to_list()))
    x = max(c)
    held = alive.filter((pl.col("day") > d) & (pl.col("day") <= x))
    coin_px, btc_px = -(c[x] / c[d] - 1), b[x] / b[d] - 1
    f_coin, f_btc = fund_sum(coin[1], c, d, x), -fund_sum(btc[1], b, d, x)
    return {"market": ev["market"], "day": ev["day"], "exit": str(x), "why": "hold" if x == plan else "stopped trading",
            "reachable": "yes" in (ev["hyperliquid"], ev["kraken"]), "coin_px": coin_px, "btc_px": btc_px,
            "f_coin": f_coin, "f_btc": f_btc, "cost": -cost, "net": coin_px + btc_px + f_coin + f_btc - cost,
            "peak": float(held["high"].max()) / c[d] - 1 if held.height else 0.0}


# ---------------------------------------------------------------- the statistics

def boot_months(rows: list[dict]) -> float:
    """5th percentile of the mean net over resamples of the calendar months of d."""
    by: dict[str, list[float]] = {}
    for r in rows:
        by.setdefault(r["day"][:7], []).append(r["net"])
    s = np.array([sum(by[k]) for k in sorted(by)])
    n = np.array([len(by[k]) for k in sorted(by)])
    pick = np.random.default_rng(SEED).integers(0, len(s), (BOOT, len(s)))
    return float(np.percentile(s[pick].sum(1) / n[pick].sum(1), 5))


def halves(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """In order of d, cut at half the number; the events of one day stay together in the first."""
    rows = sorted(rows, key=lambda r: (r["day"], r["market"]))
    k = len(rows) // 2
    while 0 < k < len(rows) and rows[k]["day"] == rows[k - 1]["day"]:
        k += 1
    return rows[:k], rows[k:]


def brief(rows: list[dict]) -> dict:
    x = np.array([r["net"] for r in rows])
    if not len(x):
        return {"events": 0}
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return {"events": len(x), "mean": float(x.mean()), "median": float(np.median(x)), "won": float((x > 0).mean()),
            "t": float(x.mean() / (sd / math.sqrt(len(x)))) if sd > 0 else None}


def summary(rows: list[dict]) -> dict:
    a, b = halves(rows)
    top = sorted(rows, key=lambda r: r["net"], reverse=True)
    return {**brief(rows), "boot5": boot_months(rows), "months": len({r["day"][:7] for r in rows}),
            "halves": [{**brief(h), "from": h[0]["day"], "to": h[-1]["day"]} for h in (a, b) if h],
            "without_best3": brief(top[3:]), "best3": top[:3],
            "reachable": brief([r for r in rows if r["reachable"]]),
            "not_reachable": brief([r for r in rows if not r["reachable"]]),
            "parts": {k: float(np.mean([r[k] for r in rows])) for k in ("coin_px", "btc_px", "f_coin", "f_btc", "cost")},
            "worst": top[-1], "peak": max(rows, key=lambda r: r["peak"]),
            "stopped": sum(r["why"] != "hold" for r in rows)}


def reading(s: dict, stress_mean: float) -> dict:
    h = [x["mean"] for x in s["halves"]]
    rules = [("at least 60 events", s["events"] >= BAR["events"]),
             ("mean net above 150 bps", s["mean"] > BAR["mean"]),
             ("t above 2", (s["t"] or 0) > BAR["t"]),
             ("month bootstrap 5 % bound above 0", s["boot5"] > 0),
             ("both halves above 0", len(h) == 2 and min(h) > 0),
             ("mean at 80 bps above 0", stress_mean > 0),
             ("reachable subset above 0", s["reachable"].get("mean", -1) > 0)]
    return {"verdict": "pass" if all(v for _, v in rules) else "fail",
            "rules": [{"rule": k, "pass": bool(v)} for k, v in rules]}


# ---------------------------------------------------------------- the run

def run(register: bool = True, root: Path | None = None, events: list[dict] | None = None) -> dict:
    if register:
        metrics.register(TRIALS)                                        # before any number
    root = root or data_root()
    events = read_events() if events is None else events
    btc = (bars(root, "BTCUSDT"), funding(root, "BTCUSDT"))
    use = [e for e in events if e["status"] in ("event", "before")]
    data = {e["market"]: (bars(root, e["perp"]), funding(root, e["perp"])) for e in use}
    short = [e["market"] for e in use if not data[e["market"]][1]]
    if short or not btc[1]:
        raise SystemExit(f"no funding for {short or 'BTC'}, the run stops")
    rows = [trade(e, data[e["market"]], btc) for e in use if e["status"] == "event"]
    before = [trade(e, data[e["market"]], btc) for e in use if e["status"] == "before"]
    s = summary(rows)
    stress = brief([{**r, "net": r["net"] + COST - STRESS} for r in rows])
    reasons: dict[str, int] = {}
    for e in events:
        if e["status"] == "out" and e["day"] >= str(FIRST_D):
            reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG,
         "trials": [t["id"] for t in TRIALS], "pool": metrics.trial_pool(None)["n_trials"],
         "markets": sum(e["day"] >= str(FIRST_D) and e["status"] != "unread" for e in events), "left_out": reasons,
         "unread": sum(e["status"] == "unread" for e in events), "summary": s, "stress": stress,
         "reading": reading(s, stress["mean"]),
         "beside": {**{y: brief([r for r in rows if r["day"][:4] == y]) for y in sorted({r["day"][:4] for r in rows})},
                    "in sample (to 2023)": brief([r for r in rows if r["day"] < str(VALIDATION)]),
                    "validation (from 2024)": brief([r for r in rows if r["day"] >= str(VALIDATION)]),
                    "with 2020's events": brief(before + rows)},
         "events": rows, "before": before}
    log(f"{s['events']} events, mean {s['mean'] * 1e4:+.0f} bps, t {s['t'] or 0:.2f}: {o['reading']['verdict']}")
    return o


# ---------------------------------------------------------------- the results file

HEAD = f"""# Fading Upbit won listings: short the perp from the listing day's close, hedged with BTC

Pre-registered in `{PREREG}` (committed first), the events in `results/{NAME}_events.csv` (committed before the run).
Code: `lab.experiments.{NAME}`, tests `tests/test_{NAME}.py`. The tables below the marker are generated.
"""


def _b(v) -> str:
    return "n/a" if v is None else f"{v * 1e4:+.0f}"


def _row(name: str, s: dict) -> dict:
    if not s["events"]:
        return {"set": name, "events": 0}
    return {"set": name, "events": s["events"], "mean": _b(s["mean"]), "median": _b(s["median"]),
            "won": f"{s['won'] * 100:.0f} %", "t": "n/a" if s["t"] is None else f"{s['t']:.2f}"}


def markdown(o: dict) -> str:
    s, cols = o["summary"], ["set", "events", "mean", "median", "won", "t"]
    p, w, k = s["parts"], s["worst"], s["peak"]
    h = [_row(f"{n} half ({x['from']} to {x['to']})", x) for n, x in zip(("first", "second"), s["halves"])]
    ev = [{"market": r["market"], "day": r["day"], "net": _b(r["net"]), "coin": _b(r["coin_px"]), "BTC": _b(r["btc_px"]),
           "funding": _b(r["f_coin"] + r["f_btc"]), "peak": f"{r['peak'] * 100:+.0f} %",
           "reachable": "yes" if r["reachable"] else "no"} for r in o["before"] + o["events"]]
    return "\n".join([
        f"Generated {o['generated']}. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; "
        f"{COST * 1e4:.0f} bps a round trip of the pair. Trials: {', '.join(o['trials'])}; pool {o['pool']:,}.\n",
        f"## Verdict: {o['reading']['verdict']}\n",
        dc.table([{"rule": r["rule"], "holds": r["pass"]} for r in o["reading"]["rules"]], ["rule", "holds"]),
        f"\n## Events\n\n{o['markets']} won markets opened from {FIRST_D} to 2026-06-23, {s['events']} are events in "
        f"{s['months']} calendar months. Left out: " + ", ".join(f"{n} {r}" for r, n in sorted(o["left_out"].items()))
        + f". {o['unread']} later markets are counted and unread.\n",
        "## Result\n",
        dc.table([_row("all events", s), _row("at 80 bps", o["stress"]), *h,
                  _row("without the best three", s["without_best3"]), _row("reachable (Hyperliquid or Kraken)", s["reachable"]),
                  _row("not reachable", s["not_reachable"])], cols),
        f"\nMonth bootstrap, 5 % bound of the mean: {_b(s['boot5'])} bps. Best three: "
        + ", ".join(f"{r['market']} {r['day']} ({_b(r['net'])})" for r in s["best3"]) + ".\n",
        f"The mean split: coin {_b(p['coin_px'])}, BTC {_b(p['btc_px'])}, the coin's funding {_b(p['f_coin'])}, BTC's "
        f"{_b(p['f_btc'])}, costs {_b(p['cost'])}.\n",
        f"Worst event: {w['market']} {w['day']}, {_b(w['net'])} bps. Highest price against a short inside the hold: "
        f"{k['market']} {k['day']}, {k['peak'] * 100:+.0f} % (closed at {_b(k['net'])} bps). {s['stopped']} perps stopped "
        "trading inside.\n",
        "## Beside, judging nothing\n",
        dc.table([_row(n, x) for n, x in o["beside"].items()], cols),
        "\n## Every event\n\nThe markets of 2020 are not judged. Peak: the highest price inside the hold over the entry.\n",
        dc.table(ev, ["market", "day", "net", "coin", "BTC", "funding", "peak", "reachable"])])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = RESULTS / f"{NAME}.json"
    if "--events" in argv:
        rows = table(data_root())
        write_events(rows)
        for k in ("event", "before", "out", "unread"):
            log(f"{k}: {sum(r['status'] == k for r in rows)}")
        return 0
    if "--report" not in argv:
        out.write_text(json.dumps(run("--no-register" not in argv), indent=1), encoding="utf-8")
    dc.write_results(NAME, markdown(json.loads(out.read_text(encoding="utf-8"))), HEAD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
