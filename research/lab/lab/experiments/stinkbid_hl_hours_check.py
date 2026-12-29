"""Second program for stinkbid_hl_hours: the fills again from the raw files, minute by minute and hour by hour, without
importing the study or anything it uses.

    python -m lab.experiments.stinkbid_hl_hours_check

Shares only the study's .json, which it checks: the minute fills of S1's rule (against the committed ones too), the fills
on Binance's hours with both bounds, the method's error and, if the study went on, Hyperliquid's fills, the groups and the
income. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
M, H = 60_000_000, 3_600_000_000
SAME = 1e-9
COINS = ["BTC", "ETH", "SOL", "AAVE", "ADA", "ATOM", "AVAX", "BCH", "DOGE", "DOT", "FIL", "LINK", "LTC", "NEAR", "PEPE", "SUI", "TRX", "UNI",
         "XLM", "XRP"]


def us(y: int, m: int, d: int) -> int:
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp()) * 1_000_000


FROM, END, EARLY = us(2026, 6, 2), us(2026, 12, 1), us(2026, 5, 25)


def spot(folder: Path) -> dict[int, tuple[float, float, float]]:
    """{minute: (high, low, close)} from a week before the window to its end; the first file's row wins."""
    out: dict[int, tuple] = {}
    for p in sorted(p for p in folder.glob("*.parquet") if p.stem >= "2026-05"):   # named by month, the newest ones by day
        t = pq.read_table(p, columns=["open_time_us", "high", "low", "close"],
                          filters=[("open_time_us", ">=", EARLY), ("open_time_us", "<", END)])
        for x, *v in zip(*(t[c].to_pylist() for c in ("open_time_us", "high", "low", "close"))):
            out.setdefault(x, tuple(v))
    return out


def by_minute(px: dict[int, tuple], level: float) -> list[dict]:
    """S1's rule walked forward one minute at a time."""
    out, bid, pos, wait, seen, final = [], None, None, 0, None, max(px)
    for t in range(min(px), END, M):
        if t % H == 0:
            bid = seen[1] * (1 - level) if seen and t - seen[0] <= H and pos is None and t >= wait else None
        if t not in px:
            continue
        high, low, close = px[t]
        if pos:
            goal, over = pos["entry"] * 1.03, t >= pos["t"] + 360 * M
            there = high >= goal * 1.002                         # six hours later the close, capped only when the target was run through
            sold = (min(goal, close) if there else close) if over else goal if there else close if t == final else None
            if sold is not None:
                out.append({**pos, "gross": sold / pos["entry"] - 1, "exit_t": t})
                pos, wait = None, t + M
        elif bid is not None and low <= bid * 0.998:
            pos, bid = {"t": t, "entry": bid}, None
        seen = (t, close)
    return out


def hourly(px: dict[int, tuple], since: int) -> dict[int, tuple]:
    out: dict[int, tuple] = {}
    for t in sorted(px):
        if t >= since:
            a, (high, low, close) = t - t % H, px[t]
            o = out.get(a, (high, low, close))
            out[a] = (max(o[0], high), min(o[1], low), close)
    return out


def by_hour(px: dict[int, tuple], level: float) -> list[dict]:
    """The rule walked forward one hour at a time, both bounds; the low one frees the slot."""
    out, pos, final = [], None, max(px)
    for t in range(min(px) + H, END, H):
        if pos is None:
            entry = px[t - H][2] * (1 - level)
            if px[t][1] <= entry * 0.998:
                pos = {"t": t, "entry": entry, "own": px[t][0] >= entry * 1.03 * 1.002}
        else:
            goal, age = pos["entry"] * 1.03, (t - pos["t"]) // H
            there = px[t][0] >= goal * 1.002
            if there and age < 6:
                out.append({**pos, "low": 0.03, "after": 0.03})
                pos = None
            elif age == 6:
                two = sorted((px[t - H][2], px[t][2]))
                out.append({**pos, "low": min(goal, two[0]) / pos["entry"] - 1,
                            "after": 0.03 if there else min(goal, two[1]) / pos["entry"] - 1})
                pos = None
        if pos and t == final:                                   # the data end inside the hold
            left = min(pos["entry"] * 1.03, px[t][2]) / pos["entry"] - 1
            out.append({**pos, "low": left, "after": left})
    return out


def table(root: Path, venue_too: bool) -> dict:
    f = root / "free/hl_perps_1h/candles.parquet"
    names = {c: "kPEPE" if c == "PEPE" else c for c in COINS}
    head = pq.read_table(f, columns=["coin", "ts_us"])
    since = {c: pc.min(head.filter(pc.equal(head["coin"], n))["ts_us"]).as_py() for c, n in names.items()}
    sets: dict[str, list] = {"minutes": [], "binance": [], "hl": []}
    for c in COINS:
        px = spot(root / f"hist/binance_spot/klines_1m/symbol={c}USDT")
        hours = {"binance": hourly(px, since[c])}
        if venue_too:
            t = pq.read_table(f, columns=["ts_us", "high", "low", "close"], filters=[("coin", "==", names[c]), ("ts_us", "<", END)])
            hours["hl"] = {x: tuple(v) for x, *v in zip(*(t[n].to_pylist() for n in ("ts_us", "high", "low", "close")))}
        for lev in (0.04, 0.07, 0.10):
            sets["minutes"] += [[c, lev, x["t"], x["entry"], x["gross"], x["exit_t"]] for x in by_minute(px, lev) if x["t"] >= FROM]
            for n, h in hours.items():
                sets[n] += [[c, lev, x["t"], x["entry"], x["low"], 0.03 if x["own"] else x["after"], x["after"]]
                            for x in by_hour(h, lev) if x["t"] >= FROM]
    for v in sets.values():
        v.sort(key=lambda x: (x[2], x[0], x[1]))
    mean = lambda rows: math.fsum(r[4] for r in rows) / len(rows) * 1e4 - 9 if rows else None
    out = {"fills": sets, "error": mean(sets["binance"]) - mean(sets["minutes"])}
    if venue_too:
        at = {n: {tuple(r[:3]): r for r in sets[n]} for n in ("binance", "hl")}
        month = lambda rows, q: math.fsum(r[4] - q / 1e4 for r in rows) * 10 / 182 * 30.4375
        out |= {"groups": [[len(g), mean(g)] for g in ([r for x, r in at[a].items() if (x in at[b]) == both] for a, b, both in (
            ("hl", "binance", True), ("binance", "hl", True), ("binance", "hl", False), ("hl", "binance", False)))],
            "change": mean(sets["hl"]) - mean(sets["binance"]),
            "income": [[month(sets[n], q) for n in ("minutes", "binance", "hl")] for q in (9, 20)]}
    return out


def stored(o: dict) -> dict:
    """The study's json in the shape of table(), the minute fills from the committed results of S1 and X17."""
    old = [f for n in ("stinkbid_s1", "stinkbid_x17") for f in json.loads((RESULTS / f"{n}.json").read_text(encoding="utf-8"))["fills"]
           if FROM <= f["fill_t"] < END]
    out = {"fills": {"minutes": sorted(([f[x] for x in ("coin", "level", "fill_t", "entry", "gross", "exit_t")] for f in old), key=lambda x: (x[2], x[0], x[1])),
                     **{n: [r[:7] for r in o["fills"].get(n, [])] for n in ("binance", "hl")}}, "error": o["error"]["bps"]}
    v = o["venues"]
    if v:
        out |= {"groups": [[g["9 low"]["fills"], g["9 low"]["net"]] for g in v["table"]], "change": v["change"]["bps"],
                "income": [[v["income"][q][x] for x in ("minutes", "binance low", "hl low")] for q in ("9", "20")]}
    return out


def differ(a, b, at: str = "") -> list[tuple[float, str]]:
    """The relative distance of every number, inf where shapes or names differ."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return [x for n in a for x in differ(a[n], b[n], f"{at}/{n}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differ(p, q, f"{at}/{i}")]
    if any(isinstance(x, (dict, list, str, type(None))) for x in (a, b)):
        return [(0.0 if a == b else math.inf, at)]
    return [(0.0 if a == b else abs(a - b) / max(1.0, abs(a), abs(b)), at)]


def main() -> int:
    o = json.loads((RESULTS / "stinkbid_hl_hours.json").read_text(encoding="utf-8"))
    mine = table(Path(os.environ.get("PYTHIA_DATA", "/data")), o["venues"] is not None)
    d = differ(mine, stored(o))
    bad = [x for x in d if not x[0] <= SAME]
    n = {x: len(v) for x, v in mine["fills"].items() if v}
    print(f"{n} fills, error {mine['error']:+.3f} bps; {len(d)} values, largest difference {max(d)[0]:.2g}: {'the same' if not bad else 'DIFFERENT'}")
    for x in bad[:20]:
        print(f"  {x[1]}: {x[0]:.3g}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
