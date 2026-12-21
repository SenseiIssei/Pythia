"""F2's fill gap (results/stinkbid_f2_fillgap_prereg.md): 1 fill in F2's first 12 days on 17 coins against X17's
about 3 a day; a quiet market, Hyperliquid's own minutes or a fault in the book.

    python -m lab.experiments.stinkbid_f2_fillgap      on <PYTHIA_DATA> (read only)

Replays S1's rule unchanged (lab.experiments.stinkbid_s1.run_all, X17's arguments) on the stored Hyperliquid minutes
of the 17 coins (free/hl_candles/m1.parquet, read through lab.paper.stinkbid_f2) over F2's window and compares the
fill list with the book's fills.csv; checks the book's inputs (each coin's close against Binance's at the same
minute, kPEPE against PEPE x 1,000, missing minutes, the start day recomputed); runs the same rule on Binance spot
minutes of the same coins and hours (the lake's daily files, no download); per coin and venue the hours with a bid,
the deepest drop of an hour's low below its last hour's close, the hours that reached each level's fill price and
the fills; and the share of X17's judged 12 and 14 day windows (stinkbid_f2_band.json's daily fills) at or below the
window's count, rolling and by the forward report's 7 day block bootstrap. Names the cause by the prereg's rule.
Writes results/stinkbid_f2_fillgap.json and .md. No trial (declared 0). Reads no key, trades nothing.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import stinkbid_s1 as s1

RESULTS = s1.RESULTS
PREREG = "research/lab/results/stinkbid_f2_fillgap_prereg.md"
WINDOW = (s1._us("2026-12-07"), s1._us("2026-12-21"))           # F2's start to the last day both venues hold
TASK_END = s1._us("2026-12-19")                                 # F2's first 12 days
CONTEXT = (s1._us("2026-12-01"), s1._us("2026-12-07"))          # F1's cascade days, before F2's start
SCALE = {"kPEPE": ("PEPE", 1000.0)}                             # Hyperliquid's name -> Binance's coin and factor
BLOCK_DAYS = 7
# the cause's rule: (b) needs twice the fills, 4 more, and the median coin 0.5 points deeper on Binance
B_RATIO, B_MORE, B_DEEPER = 2.0, 4, 0.005
RARE = 0.01


def cut(ms: dict[str, dict], lo: int, hi: int) -> dict[str, dict]:
    """Each coin's minutes from one hour before lo (the first hour's close) to before hi."""
    out = {}
    for c, m in ms.items():
        a, b = np.searchsorted(m["t"], [lo - s1.HOUR_US, hi])
        if b > a:
            out[c] = {k: v[a:b] for k, v in m.items()}
    return out


def window_fills(ms: dict[str, dict], lo: int, hi: int) -> list[dict]:
    """S1's fills from lo to before hi on the minutes before hi (an exit the data has not reached is "end")."""
    return [f for f in s1.run_all(cut(ms, lo, hi)) if f["fill_t"] >= lo]


def read_book(p: Path) -> list[dict]:
    """F2's fills.csv as fills (numbers parsed)."""
    if not p.exists():
        return []
    with p.open(encoding="utf-8", newline="") as fh:
        return [{"coin": r["coin"], "level": float(r["level"]), "fill_t": int(r["fill_t"]), "entry": float(r["entry"]),
                 "exit_t": int(r["exit_t"]), "exit": float(r["exit"]), "how": r["how"],
                 "open": r["open"] == "True", "venue": r.get("venue")} for r in csv.DictReader(fh)]


def match(mine: list[dict], book: list[dict], hi: int) -> dict:
    """The replay's fills against the book's with a fill before hi: coin, level, fill minute and entry; and for the
    fills in both, exit minute, price and how where both exits lie before hi."""
    def fill(f):
        return f["coin"], round(float(f["level"]), 4), int(f["fill_t"]), float(f["entry"])

    def done(f):
        ok = f["how"] != "end" and not f.get("open") and f["exit_t"] < hi
        return (int(f["exit_t"]), float(f["exit"]), f["how"]) if ok else None
    a = {fill(f): done(f) for f in mine}
    b = {fill(f): done(f) for f in book if f["fill_t"] < hi}
    exits = sorted(k for k in a.keys() & b.keys() if None not in (a[k], b[k]) and a[k] != b[k])
    only_r, only_b = sorted(a.keys() - b.keys()), sorted(b.keys() - a.keys())
    return {"match": not (only_r or only_b or exits), "replay": len(a), "book": len(b),
            "only_replay": [list(k) for k in only_r], "only_book": [list(k) for k in only_b],
            "other_exit": [list(k) for k in exits]}


def per_coin(m: dict, fills: list[dict], lo: int, hi: int) -> dict:
    """One coin's hours with a bid from lo to before hi, the deepest drop of an hour's low below its last hour's
    close, the hours whose low reached each level's fill price, and the fills per level."""
    hr = s1.hours(m)
    k = (hr["start"] >= lo) & (hr["start"] < hi) & np.isfinite(hr["ref"])
    drop = hr["low"][k] / hr["ref"][k] - 1
    return {"hours": int(k.sum()), "deepest": float(drop.min()) if len(drop) else None,
            "reached": {f"{d:.0%}": int((hr["low"][k] <= hr["ref"][k] * (1 - d) * (1 - s1.THROUGH)).sum())
                        for d in s1.LEVELS},
            "fills": {f"{d:.0%}": sum(f["level"] == d for f in fills) for d in s1.LEVELS}}


def venue(ms: dict[str, dict], lo: int, hi: int) -> dict:
    fills = window_fills(ms, lo, hi)
    coins = {c: per_coin(m, [f for f in fills if f["coin"] == c], lo, hi) for c, m in sorted(ms.items())}
    deep = [v["deepest"] for v in coins.values() if v["deepest"] is not None]
    return {"fills": len(fills), "list": fills, "coins": coins,
            "median_deepest": float(np.median(deep)) if deep else None}


def checks(hl: dict[str, dict], bn: dict[str, dict], lo: int, hi: int) -> dict:
    """Per Hyperliquid coin: the median ratio of its close to Binance's at the same minute (scaled), and the minutes
    missing from one hour before lo to before hi."""
    want = (hi - lo + s1.HOUR_US) // s1.MIN_US
    out = {}
    for c, m in sorted(hl.items()):
        k = (m["t"] >= lo - s1.HOUR_US) & (m["t"] < hi)
        row = {"missing": int(want - k.sum()), "ratio": None}
        b = bn.get(c)
        if b is not None:
            t, i, j = np.intersect1d(m["t"][k], b["t"], return_indices=True)
            if len(t):
                row["ratio"] = float(np.median(m["c"][k][i] / (b["c"][j] * SCALE.get(c, (c, 1.0))[1])))
        out[c] = row
    return out


def windows(daily: np.ndarray, days: int, at_most: int) -> dict:
    """The share of X17's windows of `days` days with at most `at_most` fills: every rolling window, and the forward
    report's block bootstrap (7 day blocks, seed 7) as SB2 drew them; with the 5th / 50th / 95th percentile."""
    from ..paper import forward_report as fr
    x = np.asarray(daily, dtype=float)
    roll = np.convolve(x, np.ones(days), "valid")
    idx, w = fr.block_draws(len(x), days, block_days=BLOCK_DAYS)
    boot = (x[idx] * w).sum(1)

    def q(s):
        return [float(np.quantile(s, p)) for p in (0.05, 0.5, 0.95)]
    return {"days": days, "at_most": at_most, "rolling_share": float((roll <= at_most).mean()),
            "rolling_n": len(roll), "rolling_q": q(roll), "boot_share": float((boot <= at_most).mean()),
            "boot_q": q(boot)}


def cause(match_ok: bool, n_hl: int, n_bn: int, deep_hl: float | None, deep_bn: float | None) -> str:
    """The prereg's rule: (c) a fault, (b) Hyperliquid's minutes, else (a) a quiet market."""
    if not match_ok:
        return "c"
    if (n_bn >= B_RATIO * n_hl and n_bn >= n_hl + B_MORE and deep_hl is not None and deep_bn is not None
            and deep_bn <= deep_hl - B_DEEPER):
        return "b"
    return "a"


def binance_minutes(hist: Path, coins, lo: int, hi: int) -> dict[str, dict]:
    """Binance spot minutes of the coins (Binance's names) from one hour before lo to before hi, read from the lake's
    monthly and daily files of the months spanned only."""
    import polars as pl
    a = datetime.fromtimestamp((lo - s1.HOUR_US) / 1e6, timezone.utc)
    b = datetime.fromtimestamp((hi - 1) / 1e6, timezone.utc)
    months = {(a + timedelta(days=i)).strftime("%Y-%m") for i in range((b - a).days + 2)}
    out = {}
    for c in coins:
        files = sorted(f for f in (hist / f"symbol={c}USDT").glob("*.parquet") if f.stem[:7] in months)
        if not files:
            continue
        df = (pl.concat([pl.read_parquet(f, columns=["open_time_us", "high", "low", "close"]) for f in files])
              .filter((pl.col("open_time_us") >= lo - s1.HOUR_US) & (pl.col("open_time_us") < hi))
              .unique("open_time_us", keep="first").sort("open_time_us"))
        if df.height:
            out[c] = {"t": df["open_time_us"].to_numpy().astype(np.int64), "h": df["high"].to_numpy().astype(float),
                      "l": df["low"].to_numpy().astype(float), "c": df["close"].to_numpy().astype(float)}
    return out


def study(hl: dict[str, dict], bn: dict[str, dict], bn_context: dict[str, dict], book: list[dict], daily, start: int,
          start_found: int | None, f1: list[dict]) -> dict:
    """hl: Hyperliquid minutes by Hyperliquid name; bn and bn_context: Binance minutes by Hyperliquid name (window,
    context days); book: F2's fills.csv; daily: X17's judged daily fills; start: start.json's; start_found: the
    start recomputed; f1: F1's Hyperliquid fills."""
    lo, hi = WINDOW
    h, b = venue(hl, lo, hi), venue(bn, lo, hi)
    mt = match(h["list"], book, hi)
    n12 = sum(f["fill_t"] < TASK_END for f in h["list"])
    ctx = venue(bn_context, *CONTEXT)
    f1_days: dict[str, int] = {}
    for f in f1:
        f1_days[s1._day(f["fill_t"])] = f1_days.get(s1._day(f["fill_t"]), 0) + 1
    j = {"prereg": PREREG, "window": [s1._day(lo), s1._day(hi)], "start": s1._day(start),
         "start_recomputed": None if start_found is None else s1._day(start_found),
         "match": mt, "hl": {k: v for k, v in h.items() if k != "list"}, "binance": {k: v for k, v in b.items()
                                                                                    if k != "list"},
         "hl_fills": h["list"], "binance_fills": b["list"], "fills_12d": n12,
         "checks": checks(hl, bn, lo, hi),
         "history": {"12d": windows(daily, 12, 1), "14d": windows(daily, (hi - lo) // (24 * s1.HOUR_US), h["fills"]),
                     "x17_fills_a_day": float(np.mean(daily))},
         "context": {"window": [s1._day(CONTEXT[0]), s1._day(CONTEXT[1])], "binance_fills": ctx["fills"],
                     "binance_by_day": {d: sum(s1._day(f["fill_t"]) == d for f in ctx["list"])
                                        for d in sorted({s1._day(f["fill_t"]) for f in ctx["list"]})},
                     "f1_by_day": f1_days, "f1_in_window": sum(lo <= f["fill_t"] < hi for f in f1)}}
    j["cause"] = cause(mt["match"] and j["start_recomputed"] == j["start"], h["fills"], b["fills"],
                       h["median_deepest"], b["median_deepest"])
    return j


def _p(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f} %"


def markdown(j: dict) -> str:
    h, b, hs = j["hl"], j["binance"], j["history"]
    name = {"a": "(a) a quiet market", "b": "(b) Hyperliquid's minutes differ", "c": "(c) a fault in the book"}
    out = ["# F2's fill gap: replay and explanation", "",
           f"Pre-registered in `stinkbid_f2_fillgap_prereg.md`. Window {j['window'][0]} to {j['window'][1]} UTC (F2's "
           f"start {j['start']}, recomputed by the prereg's rule: {j['start_recomputed']}). S1's rule unchanged, "
           "X17's arguments, on the stored minutes; no download, no trial.", "",
           f"**Cause: {name[j['cause']]}.**", "",
           f"- Replay on the stored Hyperliquid minutes against F2's fills.csv: match "
           f"{'yes' if j['match']['match'] else 'no'} ({j['match']['replay']} replayed, {j['match']['book']} in the "
           f"book; only in the replay {j['match']['only_replay']}, only in the book {j['match']['only_book']}, "
           f"another exit {j['match']['other_exit']}); "
           f"{j['fills_12d']} in the first 12 days.",
           f"- Binance spot minutes of the same coins and hours: {b['fills']} fills against Hyperliquid's {h['fills']}; "
           f"the median coin's deepest drop below the last hour's close {_p(h['median_deepest'])} on Hyperliquid, "
           f"{_p(b['median_deepest'])} on Binance.",
           f"- X17's history ({hs['x17_fills_a_day']:.2f} fills a day): 12-day windows with at most 1 fill "
           f"{hs['12d']['rolling_share']:.2%} rolling ({hs['12d']['rolling_n']} windows), "
           f"{hs['12d']['boot_share']:.2%} by 7-day block bootstrap; {hs['14d']['days']}-day windows with at most "
           f"{hs['14d']['at_most']} fills {hs['14d']['rolling_share']:.2%} rolling, {hs['14d']['boot_share']:.2%} "
           f"bootstrap (bootstrap 5th / 50th / 95th percentile "
           + " / ".join(f"{x:.0f}" for x in hs['14d']['boot_q']) + " fills).",
           f"- F1 (BTC, ETH, SOL on Hyperliquid) by day: "
           + ", ".join(f"{d} {n}" for d, n in j["context"]["f1_by_day"].items())
           + f"; inside F2's window {j['context']['f1_in_window']}. Binance replay of the 17 coins over "
           f"{j['context']['window'][0]} to {j['context']['window'][1]} (before F2's start and its recording): "
           f"{j['context']['binance_fills']} fills ("
           + ", ".join(f"{d} {n}" for d, n in j["context"]["binance_by_day"].items()) + ").", "",
           "## Per coin (window)", "",
           "| coin | hours HL / BN | deepest drop HL | deepest drop BN | hours reaching 4 / 7 / 10 % HL | BN | "
           "fills 4 / 7 / 10 % HL | BN | close HL / BN | missing minutes HL |", "|---|---|---|---|---|---|---|---|---|---|"]
    for c, v in h["coins"].items():
        w = b["coins"].get(c, {"hours": 0, "deepest": None, "reached": {}, "fills": {}})
        ck = j["checks"].get(c, {})
        r = ck.get("ratio")

        def t(d):
            return " / ".join(str(d.get(f"{x:.0%}", 0)) for x in s1.LEVELS)
        out.append(f"| {c} | {v['hours']} / {w['hours']} | {_p(v['deepest'])} | {_p(w['deepest'])} | "
                   f"{t(v['reached'])} | {t(w['reached'])} | {t(v['fills'])} | {t(w['fills'])} | "
                   f"{'n/a' if r is None else f'{r:.4f}'} | {ck.get('missing', 'n/a')} |")
    follow = {"a": "No fault and no venue difference: the book replays to the same fills and Binance's minutes give "
                   "the same wicks, so these coins were calm. F2's rule, start and record stay as registered; nothing "
                   "is fixed or replayed.",
              "b": "Hyperliquid's minutes wick less than Binance's on the same hours: F2's rule and record stay as "
                   "registered; the gap is a finding about the venue, read at F2's judging.",
              "c": "The book's fill list differs from S1's rule on the same minutes: the code is fixed with a test "
                   "and the book replayed from its registered start; the rule and start.json stay."}
    out += ["", "## What follows", "", follow[j["cause"]], "", "## Fills (window)", ""]
    for lab_, fl in (("Hyperliquid", j["hl_fills"]), ("Binance", j["binance_fills"])):
        out.append(f"- {lab_}: " + ("; ".join(
            f"{f['coin']} {f['level']:.0%} {datetime.fromtimestamp(f['fill_t'] / 1e6, timezone.utc):%Y-%m-%d %H:%M}"
            f" {f['how']} {f['net'] * 1e4:+.0f} bps" for f in fl) or "none"))
    return "\n".join(out) + "\n"


def main() -> int:
    from .. import data
    from ..paper import stinkbid_f2 as f2
    root = data.ROOT
    hist = root / "hist" / "binance_spot" / "klines_1m"
    d = root / "paper" / f2.NAME
    start = int(json.loads((d / "start.json").read_text(encoding="utf-8"))["start_us"])
    lo, hi = WINDOW
    hl_all = f2.hl_minutes(None, hi)
    start_found = f2.find_start(hl_all, hi)
    names = {c: SCALE.get(c, (c, 1.0))[0] for c in f2.COINS}
    bn, bn_ctx = ({c: ms[n] for c, n in names.items() if n in ms}
                  for ms in (binance_minutes(hist, names.values(), lo, hi),
                             binance_minutes(hist, names.values(), *CONTEXT)))
    daily = json.loads((RESULTS / "stinkbid_f2_band.json").read_text(encoding="utf-8"))["bands"][f2.NAME]["fills"]
    f1 = [f for f in read_book(root / "paper" / "stinkbid" / "fills.csv") if f["venue"] == "hyperliquid"]
    j = study(cut(hl_all, start, hi), bn, bn_ctx, read_book(d / "fills.csv"), daily, start, start_found, f1)
    (RESULTS / "stinkbid_f2_fillgap.json").write_text(json.dumps(j, indent=1, default=float), encoding="utf-8")
    (RESULTS / "stinkbid_f2_fillgap.md").write_text(markdown(j), encoding="utf-8")
    print(markdown(j), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
