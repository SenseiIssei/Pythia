"""P3: resting bids on stablecoins below the peg (results/depeg_bids_p3_prereg.md).

Downloads Binance spot's monthly 1 minute archives of the pre-registered stablecoins (data.binance.vision, public)
one file after the other into a run folder, simulates three resting bids per coin (0.985, 0.97, 0.95, 10 USD each,
set hourly only at the peg, filled 0.1 % through, sold at 0.997 or after 30 days, no stop, 20 bps a round trip) and
judges the four pre-registered rules. Registers its one trial before the numbers. Writes results/depeg_bids_p3.md
and .json. Reads no key, trades nothing.

  python -m lab.experiments.depeg_bids_p3 --data DIR     download into DIR (resumes), judge, write
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "results"
PREREG = "research/lab/results/depeg_bids_p3_prereg.md"
TRIAL = {"id": "hand:depeg_bids_p3:rule", "family": "hand", "n": 1, "sharpe": None, "source": PREREG}

MIN_US = 60_000_000
HOUR_US = 60 * MIN_US
DAY_US = 24 * HOUR_US
YEAR_US = 365.25 * DAY_US

# the pre-registered numbers
COINS = {"USDC": ["USDCUSDT"], "FDUSD": ["FDUSDUSDT"], "TUSD": ["TUSDUSDT"], "USDP": ["PAXUSDT", "USDPUSDT"],
         "BUSD": ["BUSDUSDT"], "USDE": ["USDEUSDT"], "USD1": ["USD1USDT"], "XUSD": ["XUSDUSDT"],
         "SUSD": ["SUSDUSDT"], "USDS": ["USDSUSDT"], "BFUSD": ["BFUSDUSDT"], "UST": ["USTUSDT", "USTCUSDT"]}
LEVELS = (0.985, 0.97, 0.95)
PEG = 0.995
THROUGH = 0.001
SELL = 0.997
HOLD_US = 30 * DAY_US
GAP_US = DAY_US                 # a hole of more than a day in a coin's minutes is where its data ended
ORDER_USD = 10.0
COST = 0.0020
COST_LOW = 0.0004
EVENT_GAP_US = 7 * DAY_US
TIED_USD = 30.0
MIN_FILLS, MIN_EVENTS, MIN_ANN = 8, 5, 0.05


def _day(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- data

def download(data: Path, pause: float = 0.3) -> None:
    from . import vision
    data.mkdir(parents=True, exist_ok=True)
    for syms in COINS.values():
        for s in syms:
            d = data / s
            d.mkdir(exist_ok=True)
            for key in sorted(vision.list_files(f"data/spot/monthly/klines/{s}/1m/")):
                out = d / (key.rsplit("-1m-", 1)[1].removesuffix(".zip") + ".parquet")
                if out.exists():
                    continue
                raw = vision._get(f"https://data.binance.vision/{key}")
                if raw is None:
                    continue
                vision.parse(raw).select(["open_time_us", "high", "low", "close"]).write_parquet(out)
                time.sleep(pause)


def load(data: Path, syms: list[str]) -> dict:
    import polars as pl
    files = [f for s in syms for f in sorted((data / s).glob("*.parquet"))]
    if not files:
        return {"t": np.array([], np.int64), "h": np.array([]), "l": np.array([]), "c": np.array([])}
    df = pl.concat([pl.read_parquet(f) for f in files]).unique("open_time_us", keep="first").sort("open_time_us")
    return {"t": df["open_time_us"].to_numpy().astype(np.int64), "h": df["high"].to_numpy().astype(float),
            "l": df["low"].to_numpy().astype(float), "c": df["close"].to_numpy().astype(float)}


# ---------------------------------------------------------------- the rule

def hours(m: dict) -> dict:
    t = m["t"]
    key = t - t % HOUR_US
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    end = np.r_[first[1:], len(t)]
    start = key[first]
    ref = np.full(len(first), np.nan)
    ok = first > 0
    prev = first[ok] - 1
    near = t[prev] >= start[ok] - HOUR_US
    ref[np.flatnonzero(ok)[near]] = m["c"][prev[near]]
    low = np.minimum.reduceat(m["l"], first) if len(t) else np.array([])
    return {"start": start, "first": first, "end": end, "ref": ref, "low": low}


def exit_of(m: dict, f: int) -> tuple[int, float, str]:
    """The sell at SELL from the next minute, else the close 30 days on; the last close before a hole of more than a
    day (or the data's end) when that comes first."""
    t, h, c = m["t"], m["h"], m["c"]
    n = len(t)
    stop = f + 1
    while stop < n and t[stop] - t[stop - 1] <= GAP_US and t[stop] < t[f] + HOLD_US:
        stop += 1
    # stop: the first minute at or after 30 days, or the first minute after a hole, or n
    timed = stop < n and t[stop] >= t[f] + HOLD_US and t[stop] - t[stop - 1] <= GAP_US
    last = stop if timed else stop - 1
    hit = np.flatnonzero(h[f + 1:last + 1] >= SELL * (1 + THROUGH))
    if len(hit):
        k = f + 1 + int(hit[0])
        if k < last or not timed:
            return k, SELL, "sell"
        return k, min(SELL, float(c[k])), "sell" if SELL <= c[k] else "time"
    return last, float(c[last]), "time" if timed else "data_end"


def simulate(m: dict, bid: float, hr: dict | None = None) -> list[dict]:
    if not len(m["t"]):
        return []
    hr = hr or hours(m)
    cand = np.flatnonzero((hr["ref"] >= PEG) & (hr["low"] <= bid * (1 - THROUGH)))
    out, free_from = [], -1
    for i in cand:
        if hr["start"][i] < free_from:
            continue
        a, b = hr["first"][i], hr["end"][i]
        f = a + int(np.argmax(m["l"][a:b] <= bid * (1 - THROUGH)))
        x, px, how = exit_of(m, f)
        gross = px / bid - 1
        out.append({"level": bid, "fill_t": int(m["t"][f]), "exit_t": int(m["t"][x]), "entry": bid, "exit": px,
                    "how": how, "gross": gross, "net": gross - COST, "net_low": gross - COST_LOW,
                    "usd": ORDER_USD * (gross - COST), "usd_low": ORDER_USD * (gross - COST_LOW)})
        free_from = m["t"][x] + MIN_US
    return out


def events(fills: list[dict]) -> list[dict]:
    """Per coin, runs of fills each within 7 days of the one before."""
    out = []
    for coin in sorted({f["coin"] for f in fills}):
        fs = sorted((f for f in fills if f["coin"] == coin), key=lambda f: f["fill_t"])
        cur = None
        for f in fs:
            if cur is None or f["fill_t"] - cur["last"] > EVENT_GAP_US:
                cur = {"coin": coin, "from": f["fill_t"], "last": f["fill_t"], "fills": []}
                out.append(cur)
            cur["last"] = f["fill_t"]
            cur["fills"].append(f)
    return [{"event": f"{e['coin']} {_day(e['from'])}", "coin": e["coin"], "fills": len(e["fills"]),
             "usd": sum(f["usd"] for f in e["fills"]), "usd_low": sum(f["usd_low"] for f in e["fills"]),
             "levels": sorted({f["level"] for f in e["fills"]}, reverse=True),
             "worst_exit": min(f["exit"] for f in e["fills"]),
             "days_held_max": max((f["exit_t"] - f["fill_t"]) / DAY_US for f in e["fills"])} for e in out]


def judge(ms: dict[str, dict]) -> dict:
    fills, spans = [], {}
    for coin, m in ms.items():
        if not len(m["t"]):
            continue
        spans[coin] = (int(m["t"][0]), int(m["t"][-1]))
        hr = hours(m)
        for b in LEVELS:
            fills += [{"coin": coin, **f} for f in simulate(m, b, hr)]
    fills.sort(key=lambda f: f["fill_t"])
    ev = events(fills)
    total = sum(f["usd"] for f in fills)
    best = max(ev, key=lambda e: e["usd"]) if ev else None
    years = sum((b - a) / YEAR_US for a, b in spans.values())
    ann = total / (TIED_USD * years) if years else math.nan
    rules = [
        {"rule": f"at least {MIN_FILLS} fills from at least {MIN_EVENTS} events", "value": f"{len(fills)} / {len(ev)}",
         "pass": len(fills) >= MIN_FILLS and len(ev) >= MIN_EVENTS},
        {"rule": "net P&L incl. UST above 0", "value": total, "pass": total > 0},
        {"rule": "above 0 without the best event", "value": total - (best["usd"] if best else 0),
         "pass": total - (best["usd"] if best else 0) > 0},
        {"rule": f"above {MIN_ANN:.0%} a year on {TIED_USD:g} USD a coin tied", "value": ann,
         "pass": bool(ann > MIN_ANN)}]
    per = lambda key, val: {"fills": sum(1 for f in fills if f[key] == val),          # noqa: E731
                            "usd": sum(f["usd"] for f in fills if f[key] == val)}
    total_low = sum(f["usd_low"] for f in fills)
    return {"pass": all(r["pass"] for r in rules), "rules": rules, "fills": len(fills), "total_usd": total,
            "ann_on_tied": ann, "tied_years": years, "best_event": best["event"] if best else None,
            "low_cost": {"total_usd": total_low, "ann_on_tied": total_low / (TIED_USD * years) if years else None},
            "sell_share": float(np.mean([f["how"] == "sell" for f in fills])) if fills else None,
            "events": ev, "coins": {c: {**per("coin", c), "from": _day(a), "to": _day(b)} for c, (a, b) in spans.items()},
            "levels": {f"{b:.3f}": per("level", b) for b in LEVELS},
            "fill_list": [{k: (f[k] if k not in ("fill_t", "exit_t") else _day(f[k])) for k in
                           ("coin", "level", "fill_t", "exit_t", "exit", "how", "net")} for f in fills]}


def hlp_years() -> dict:
    try:
        r = json.loads((RESULTS / "hlp_history.json").read_text())["result"]
        return {y: v.get("total") for y, v in r.get("years", {}).items()} | {"all_ann": r.get("all", {}).get("ann")}
    except (OSError, ValueError, KeyError):
        return {}


def _p(x, f="{:+.1%}") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)


def markdown(j: dict) -> str:
    out = ["# P3: resting bids on stablecoins below the peg", "",
           f"Pre-registration: `{PREREG}`. One trial, `{TRIAL['id']}`. Binance spot 1 minute archives, quote USDT.", "",
           f"**Verdict: {'pass' if j['pass'] else 'fail'}**", "", "| rule | value | pass |", "|---|---|---|"]
    for r in j["rules"]:
        v = r["value"]
        v = v if isinstance(v, str) else (_p(v) if "year" in r["rule"] else f"{v:+.2f} USD")
        out.append(f"| {r['rule']} | {v} | {'yes' if r['pass'] else 'no'} |")
    out += ["", f"{j['fills']} fills, net {j['total_usd']:+.2f} USD at 20 bps a round trip over {j['tied_years']:.1f} "
            f"coin years of 30 USD tied: {_p(j['ann_on_tied'])} a year. At 2 bps a side (Hyperliquid spot): "
            f"{j['low_cost']['total_usd']:+.2f} USD, {_p(j['low_cost']['ann_on_tied'])} a year. Sold at 0.997: "
            f"{_p(j['sell_share'], '{:.0%}')}. HLP for comparison (H1, a year's total): "
            + ", ".join(f"{y} {_p(v)}" for y, v in hlp_years().items() if y != "all_ann") + " (H1's totals for the span of each year).",
            "", "| event | fills | levels | net USD (20 bps) | net USD (4 bps) | worst exit | days held (max) |",
            "|---|---|---|---|---|---|---|"]
    for e in j["events"]:
        out.append(f"| {e['event']} | {e['fills']} | {', '.join(f'{x:.3f}' for x in e['levels'])} | {e['usd']:+.2f} | "
                   f"{e['usd_low']:+.2f} | {e['worst_exit']:.4f} | {e['days_held_max']:.1f} |")
    out += ["", "| coin | data | fills | net USD |", "|---|---|---|---|"]
    for c, v in j["coins"].items():
        out.append(f"| {c} | {v['from']} to {v['to']} | {v['fills']} | {v['usd']:+.2f} |")
    out += ["", "| level | fills | net USD |", "|---|---|---|"]
    for b, v in j["levels"].items():
        out.append(f"| {b} | {v['fills']} | {v['usd']:+.2f} |")
    out += ["", "The quote is USDT: a USDT premium shows as a discount of the other coin. Fills assume the whole 10 USD "
            "at the bid once the low is 0.1 % through. Binance is data only: a live version would run where the owner "
            "can trade from Germany (Hyperliquid spot USDT0/USDC, Kraken's stablecoin pairs against USD and EUR).", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .. import metrics
    metrics.register([TRIAL])                                   # before any number
    data = Path(argv[argv.index("--data") + 1]) if "--data" in argv else Path("depeg_data")
    if "--no-download" not in argv:
        download(data)
    ms = {coin: load(data, syms) for coin, syms in COINS.items()}
    j = judge(ms)
    (RESULTS / "depeg_bids_p3.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "depeg_bids_p3.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j))
    return 0


if __name__ == "__main__":
    sys.exit(main())
