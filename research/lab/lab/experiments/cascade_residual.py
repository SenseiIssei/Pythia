"""After a market-wide crash hour, long the coins that fell furthest beyond their beta, against BTC.

Pre-registered in results/cascade_residual_prereg.md; events in results/cascade_residual_events.csv, results in
results/cascade_residual.md and .json.

    python -m lab.experiments.cascade_residual --events     the event table, no return after an event's hour

Hour t is the bar that opens at t. An event: the median return in t of the 100 most liquid coins with a listed Binance perp is -4 % or
lower, at most one in 24 hours. The picks are the 10 lowest residuals (return less 28-day beta times BTC's), the control the 10 nearest
zero of the rest. Reads the stored files only (<data>/hist/binance_spot/klines_1h, hist/binance_um), none from 2026-07 on.
No account, key, order or book.
"""

from __future__ import annotations

import csv
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl

from .. import universe
from ..collect import pit
from . import upbit_listing_fade as U
from .picks_ls import perp_base
from .upbit_fade_control import NEVER

NAME = "cascade_residual"
PREREG = f"results/{NAME}_prereg.md"
RESULTS = U.RESULTS
EVENTS = RESULTS / f"{NAME}_events.csv"
HOUR_US, DAY_US = 3_600_000_000, pit.DAY_US
START, CUT = date(2020, 1, 1), date(2026, 7, 1)     # the archive's first day; nothing from CUT on is read
GAP_H, JUMP = 72, math.log(10)                      # another coin: more than 3 days without a bar, or tenfold
ALIAS = {"LUNA2": "LUNA", "DODOX": "DODO", "RAYSOL": "RAY"}     # a perp's ticker where the spot pair's differs
OUT = {s[:-4] for s in NEVER} | set(universe.NOT_COINS)
WIN, MIN_RET, TOP, LEAST = 672, 640, 100, 20
FALL, APART, K = -0.04, 24, 10
ENTRY, HOLD = 1, 24                                 # bars after t: in at the close of t + 1, out at that of t + 25
MIN_EVENTS = 100
COLS = ["event", "week", "coins", "median", "btc", "picks", "picks_residual", "control", "control_residual"]


# ---------------------------------------------------------------- the data

def files(root: Path, kind: str, symbol: str) -> list[Path]:
    """The stored files of a symbol up to 2026-06 (their names start with the month)."""
    return [p for p in sorted((root / "hist" / kind / f"symbol={symbol}").glob("*.parquet")) if p.stem[:7] < str(CUT)[:7]]


def coins(root: Path) -> dict[str, tuple[str, list[str]]]:
    """{coin: (spot symbol, its perps)} of every coin that has both, BTC among them."""
    perps: dict[str, list[str]] = {}
    for p in sorted((root / "hist/binance_um/klines_1d").glob("symbol=*USDT")):
        b = perp_base(p.name[7:])
        perps.setdefault(ALIAS.get(b, b), []).append(p.name[7:])
    out = {}
    for p in sorted((root / "hist/binance_spot/klines_1h").glob("symbol=*USDT")):
        s, b = p.name[7:], perp_base(p.name[7:])
        if b in perps and (b == "BTC" or not {b, s[:-4]} & OUT):
            out[b] = (s, perps[b])
    return out


def lives(row: np.ndarray, close: np.ndarray) -> np.ndarray:
    """The life each bar belongs to, 0, 1, ...: a reused or redenominated ticker starts another."""
    return np.concatenate([[0], np.cumsum((np.diff(row) > GAP_H) | (np.abs(np.diff(np.log(close))) > JUMP))])


def _read(paths: list[Path], cols: list[str]) -> pl.DataFrame:
    lo, hi = pit.us_of(START), pit.us_of(CUT)
    d = pl.concat([pl.read_parquet(p, columns=cols) for p in paths], how="vertical_relaxed")
    return d.filter((pl.col(cols[0]) >= lo) & (pl.col(cols[0]) < hi)).unique(cols[0], keep="first").sort(cols[0])


def _coin(root: Path, spot: str, perps: list[str]) -> tuple:
    """One coin's raw rows: (hour row, close, quote volume), rows of 23:00 of days its perp traded, (row, rate) of settlements."""
    lo, none = pit.us_of(START), np.zeros(0, dtype=np.int64)
    f = files(root, "binance_spot/klines_1h", spot)
    if not f:
        return None, none, (none, none)
    h = _read(f, ["open_time_us", "close", "volume", "quote_volume"]).filter(pl.col("volume") > 0)
    day, rows, rates = [none], [none], [np.zeros(0)]
    for s in perps:
        if k := files(root, "binance_um/klines_1d", s):
            d = _read(k, ["open_time_us", "volume"]).filter(pl.col("volume") > 0)
            day.append((d["open_time_us"].to_numpy() - lo) // DAY_US * 24 + 23)
        if k := files(root, "binance_um/funding", s):
            d = _read(k, ["funding_time_us", "funding_rate"]).filter(pl.col("funding_rate").is_not_null())
            d = d.with_columns(m=(pl.col("funding_time_us") + 30_000_000) // 60_000_000).unique("m", keep="first").sort("m")
            rows.append((d["m"].to_numpy() * 60_000_000 - 1 - lo) // HOUR_US)       # on the hour: the bar that closes then
            rates.append(d["funding_rate"].to_numpy())
    return ((h["open_time_us"].to_numpy() - lo) // HOUR_US, h["close"].to_numpy(), h["quote_volume"].to_numpy()), \
        np.concatenate(day), (np.concatenate(rows), np.concatenate(rates))


def panel(root: Path) -> dict:
    """Hour x coin arrays: close and qv (NaN without a bar), perp (1 in the last hour of a day with a perp bar), fund the rates
    settled in the bar's hour, its end included, n_f how many. BTC is the first column, X~0 an older life of X's ticker."""
    C = coins(root)
    order = ["BTC", *sorted(c for c in C if c != "BTC")]
    with ThreadPoolExecutor(6) as ex:
        raw = list(ex.map(lambda c: _coin(root, *C[c]), order))
    cols = []
    for c, (h, day, paid) in zip(order, raw):
        if h is None or not len(h[0]):
            continue
        g = np.zeros(len(h[0]), dtype=int) if c == "BTC" else lives(h[0], h[1])
        cols += [(c if k == g[-1] else f"{c}~{k}", [x[g == k] for x in h], day, paid) for k in range(g[-1] + 1)]
    T = (CUT - START).days * 24
    out = {"days": pit.us_of(START) + np.arange(T, dtype=np.int64) * HOUR_US, "names": [c[0] for c in cols]}
    for a, fill in (("close", np.nan), ("qv", np.nan), ("perp", 0.0), ("fund", 0.0), ("n_f", 0.0)):
        out[a] = np.full((T, len(cols)), fill)
    for j, (_, (r, close, qv), day, (at, rate)) in enumerate(cols):
        out["close"][r, j], out["qv"][r, j], out["perp"][day, j] = close, qv, 1.0
        ok = (at >= 0) & (at < T)
        np.add.at(out["fund"][:, j], at[ok], rate[ok])
        np.add.at(out["n_f"][:, j], at[ok], 1.0)
    return out


# ---------------------------------------------------------------- the events and the picks (no return after hour t)

def at(D: dict, names: list[str], t: int) -> dict | None:
    """The universe in hour t with its median return, from the rows t - 673 to t. None when no event is possible in t."""
    if t < WIN:
        return None
    lo, day = max(t - WIN - 1, 0), t // 24 * 24     # the arrays start at a midnight
    c = D["close"][lo: t + 1]
    with np.errstate(invalid="ignore"):
        r = c[1:] / c[:-1] - 1                      # the last row is t's
    ok = np.isfinite(r[-1]) & (np.isfinite(r[:-1]).sum(0) >= MIN_RET)
    ok &= (D["perp"][max(day - 96, 0): day] > 0).any(0) & (D["n_f"][t - 24: t] > 0).any(0)
    ok[0] = False                                   # BTC, the hedge
    js = np.flatnonzero(ok)
    if len(js) < LEAST or not np.isfinite(r[-1, 0]):
        return None
    vol = np.nansum(D["qv"][t - WIN: t][:, js], axis=0)
    js = js[sorted(range(len(js)), key=lambda i: (-vol[i], names[js[i]]))[:TOP]]
    return {"js": js, "r": r, "median": float(np.median(r[-1, js]))}


def picks(m: dict, names: list[str]) -> dict:
    """The 10 lowest residuals and, of the rest, the 10 nearest zero."""
    b, now = m["r"][:-1, 0], m["r"][-1]
    res = {}
    for j in m["js"]:
        y = m["r"][:-1, j]
        ok = np.isfinite(b) & np.isfinite(y)
        x = b[ok] - b[ok].mean()
        res[int(j)] = float(now[j] - (x @ y[ok]) / (x @ x) * now[0])
    low = sorted(res, key=lambda j: (res[j], names[j]))[:K]
    near = sorted((j for j in res if j not in low), key=lambda j: (abs(res[j]), names[j]))[:K]
    return {"picks": low, "control": near, "res": res}


def events(D: dict, names: list[str]) -> list[dict]:
    """Every event in time order, with its universe, picks and control."""
    c = D["close"]
    few = np.zeros(len(c), dtype=int)
    with np.errstate(invalid="ignore"):             # a median at -4 % needs half of at least 20 coins there
        few[1:] = (c[1:] / c[:-1] - 1 <= FALL + 1e-9).sum(1)
    out, last = [], -APART
    for t in np.flatnonzero(few >= LEAST // 2):
        if t - last < APART or t < WIN:
            continue
        m = at(D, names, int(t))
        if m and m["median"] <= FALL:
            last = int(t)
            out.append({"t": last, "coins": len(m["js"]), "median": m["median"], "btc": float(m["r"][-1, 0]), **picks(m, names)})
    return out


def taken(D: dict, ev: list[dict]) -> list[dict]:
    """The events that can be traded: BTC has the entry's bar, and the exit closes before the lockbox."""
    T = len(D["close"])
    return [e for e in ev if e["t"] + ENTRY + HOLD < T and np.isfinite(D["close"][e["t"] + ENTRY, 0])]


def book(D: dict, names: list[str]) -> np.ndarray:
    """The choice as an array for the leak check: k for the k-th pick in the event's hour, -k for the k-th control coin."""
    W = np.zeros(D["close"].shape, dtype=np.int8)
    for e in events(D, names):
        W[e["t"], e["picks"]] = np.arange(1, K + 1)
        W[e["t"], e["control"]] = -np.arange(1, K + 1)
    return W


def stamp(us: int) -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime("%Y-%m-%d %H:%M")


def week(us: int) -> str:
    """The Monday of an hour's week."""
    d = pit.day_of(us)
    return str(date.fromordinal(d.toordinal() - d.weekday()))


def table(D: dict, names: list[str]) -> list[dict]:
    """The rows of the event table."""
    f = lambda e, k: " ".join(f"{e['res'][j]:.6f}" for j in e[k])       # noqa: E731
    return [{"event": stamp(int(D["days"][e["t"]])), "week": week(int(D["days"][e["t"]])), "coins": e["coins"], "median": f"{e['median']:.6f}",
             "btc": f"{e['btc']:.6f}", "picks": " ".join(names[j] for j in e["picks"]), "picks_residual": f(e, "picks"),
             "control": " ".join(names[j] for j in e["control"]), "control_residual": f(e, "control")} for e in taken(D, events(D, names))]


def write_events(rows: list[dict], path: Path = EVENTS) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_events(path: Path = EVENTS) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--events" in argv:
        P = panel(U.data_root())
        rows = table(P, P["names"])
        write_events(rows)
        days = sorted({r["event"][:10] for r in rows})
        print(f"{len(rows)} events on {len(days)} days in {len({r['week'] for r in rows})} weeks, {MIN_EVENTS} needed")
        for y in sorted({d[:4] for d in days}):
            print(f"  {y}: {sum(r['event'][:4] == y for r in rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
