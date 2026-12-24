"""The Upbit listing fade forward on Hyperliquid, paper (results/upbit_fade_prereg.md). No real money.

    python -m lab.paper.upbit_fade              one run (the job paper-upbit-fade: 00:30, 01:30, 02:30, 03:30 UTC)
    python -m lab.paper.upbit_fade --dry-run    what a run would do now, write nothing

A won market that the collector upbit-quotes first sees after the book's first run is a candidate. Its listing day d is
the UTC day of its first Upbit day candle. From 00:30 UTC on d + 1 (the runs up to 03:30): the registration's rules on
Hyperliquid's own data, then a 50 USD short of the coin's perp and a 50 USD long of BTC's, both walked through the
order book of that moment plus 4.5 bps a fill, and the 5 controls of the same size beside, outside the account. Once a
day the short's Hyperliquid liquidation is checked on hourly highs; from 00:30 UTC on d + 8 out through the books, with
Hyperliquid's hourly funding on the hourly closes. The early ends and the one judgement at 40 events are the
registration's and happen here.

Standard library for every run; polars and the lake (Binance's daily bars, Upbit's days) only while a candidate is
judged. One process of a few seconds, no state in memory between runs. Public data, no key, no order.
Book: <data>/paper/upbit_fade/ (state.json the whole record, journal.csv with equity_usd, latest.json, health.json the
feed upbit-fade).
"""

from __future__ import annotations

import csv
import json
import math
import os
import random
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..ops import notify

NAME = "upbit_fade"
PREREG = "research/lab/results/upbit_fade_prereg.md"
API = "https://api.hyperliquid.xyz/info"
UPBIT = "https://api.upbit.com/v1"
MIN_MS, HOUR_MS, DAY_MS = 60_000, 3_600_000, 86_400_000
N, CASH, FLOOR = 50.0, 1_000.0, 500.0           # a leg; the paper account; below it the book ends
SHORT_M, LONG_M = 3.2, 1.0                      # isolated margin of the short and of BTC's long, of N
BOUND = SHORT_M + LONG_M
MAX_OPEN, K, MAX_CHECKS = 4, 5, 15              # events at once; controls an event; candidates looked up for them
FEE, FLAT = 4.5e-4, 0.0040                      # Hyperliquid's base taker fee a fill; the study's pair cost, beside
ENTRY_MS = 30 * MIN_MS                          # 00:30 UTC
LATE_MS = 3 * HOUR_MS + 35 * MIN_MS             # the run of 03:30, 5 minutes to start; later is missed
HOLD, MIN_AGE, BREAK, CLASH = 7, 30, 1.5, 1.5
SEEN_LATE_DAYS = 2                              # a first candle older than this when seen: no new listing
NO_CANDLE_DAYS = 8                              # a market without a day candle this long after it was seen: out
EVENTS, END, LIQ_END = 40, date(2029, 6, 30), 2
MEAN_BAR, T_BAR, MISSED_BAR = 0.0150, 2.0, 0.20
BOOT, SEED = 10_000, 0
LIST_MAX_MS = 2 * HOUR_MS                       # upbit-quotes' list older than this at a run: health red
# upbit_listing_fade's (the test holds them equal; imported there with polars and numpy)
PEGGED = ("USDT", "USDC", "USD1", "USDE", "USDS", "XAUT")
RENAMED = {"POL": "MATIC", "G": "GAL", "MANTRA": "OM"}
ALIAS = {"BEAM": "BEAMX", "RAY": "RAYSOL", "MET2": "MET"}
MULTIPLIERS = ("", "1000", "10000", "1000000", "1M")
STRIP = ("1000000", "100000", "10000", "1000", "1M")       # m4_perps.coin_of's
COLS = ["day", "market", "status", "equity_usd", "dd", "open", "entered", "missed", "net_bps", "mean_bps",
        "controls_bps"]


# ---------------------------------------------------------------- the public endpoints

def ask(body: dict, tries: int = 3):
    """One POST to Hyperliquid's info endpoint."""
    for k in range(tries):
        try:
            req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "pythia-lab paper"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.load(r)
        except (OSError, ValueError):
            if k == tries - 1:
                raise
            time.sleep(1 + 2 * k)


def upbit(path: str, tries: int = 3):
    """One GET of Upbit's quotation API."""
    for k in range(tries):
        try:
            req = urllib.request.Request(UPBIT + path, headers={"Accept": "application/json",
                                                                "User-Agent": "market-data-collector"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.load(r)
        except (OSError, ValueError):
            if k == tries - 1:
                raise
            time.sleep(1 + 2 * k)


def ms_of(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def day_of(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date()


def candles(coin: str, interval: str, lo: int, hi: int) -> list[dict]:
    """Hyperliquid's candles opening in [lo, hi), in time order."""
    raw = ask({"type": "candleSnapshot", "req": {"coin": coin, "interval": interval, "startTime": lo,
                                                 "endTime": hi - 1}}) or []
    return sorted((c for c in raw if lo <= int(c["t"]) < hi), key=lambda c: int(c["t"]))


def settlements(coin: str, lo: int, hi: int) -> list[tuple[int, float]]:
    """Hyperliquid's hourly funding settled in (lo, hi] as (time, rate), positive when longs pay."""
    raw = ask({"type": "fundingHistory", "coin": coin, "startTime": lo, "endTime": hi}) or []
    return sorted((int(r["time"]), float(r["fundingRate"])) for r in raw if lo < int(r["time"]) <= hi)


def universe() -> dict[str, dict]:
    """{coin: {"max_lev", "mark"}} of Hyperliquid's live perps."""
    meta, ctxs = ask({"type": "metaAndAssetCtxs"})
    return {u["name"]: {"max_lev": int(u.get("maxLeverage") or 3), "mark": float(c.get("markPx") or 0)}
            for u, c in zip(meta["universe"], ctxs) if not u.get("isDelisted")}


# ---------------------------------------------------------------- names

def hl_of(coin: str, uni) -> str | None:
    """An Upbit coin's Hyperliquid perp as upbit-quotes finds it (kPEPE for PEPE)."""
    return next((c for c in ("k" + coin, coin, ALIAS.get(coin)) if c and c in uni), None)


def coin_of(symbol: str) -> str:
    """The coin of a Binance USDT perp (m4_perps.coin_of): 1000PEPEUSDT -> PEPE, MATICUSDT -> POL."""
    s = symbol[:-4] if symbol.endswith("USDT") else symbol
    for p in STRIP:
        if s.startswith(p) and len(s) > len(p):
            s = s[len(p):]
            break
    return {"MATIC": "POL"}.get(s, s)


def hl_of_binance(symbol: str, uni) -> str | None:
    """A Binance perp's Hyperliquid perp (m4_hl_small.hl_coin)."""
    base = symbol[:-4]
    cands = (["k" + base[4:]] if base.startswith("1000") and len(base) > 4 else []) + [base, coin_of(symbol)]
    return next((c for c in cands if c in uni), None)


def free_root(root: Path) -> Path:
    return Path(os.environ["PYTHIA_FREE"]) if os.environ.get("PYTHIA_FREE") else root / "free"


# ---------------------------------------------------------------- the lake (polars, only while judging)

def binance_symbols(root: Path, coin: str) -> list[str]:
    """The stored USDT perps of an Upbit coin, multiplied contracts included (upbit_listing_fade.symbols_of)."""
    names = [ALIAS[coin]] if coin in ALIAS else [m + coin for m in MULTIPLIERS]
    base = root / "hist/binance_um/klines_1d"
    return [f"{n}USDT" for n in names if any((base / f"symbol={n}USDT").glob("*.parquet"))]


def binance_first(root: Path, symbol: str) -> date | None:
    """The perp's first stored daily bar."""
    import polars as pl
    files = sorted((root / "hist/binance_um/klines_1d" / f"symbol={symbol}").glob("*.parquet"))
    for p in files:
        t = pl.read_parquet(p, columns=["open_time_us"])["open_time_us"].min()
        if t is not None:
            return day_of(int(t) // 1000)
    return None


def sizes(root: Path, d: date) -> dict[str, float]:
    """Median daily quote volume of every stored Binance USDT perp from d - 30 to d - 1 (the lake, the newest days
    from um_daily_rest), perps with 25 of those days or more."""
    import polars as pl
    lo, hi = d - timedelta(days=MIN_AGE), d - timedelta(days=1)
    months = sorted({str(lo + timedelta(days=i))[:7] for i in range(MIN_AGE)})
    base = root / "hist/binance_um/klines_1d"
    files = [p for m in months for p in base.glob(f"symbol=*USDT/{m}*.parquet")]
    cols = (pl.col("symbol").cast(pl.Utf8), pl.col("open_time_us").cast(pl.Int64),
            pl.col("quote_volume").cast(pl.Float64))
    parts = []
    if files:
        parts.append(pl.scan_parquet(files, hive_partitioning=True).select(*cols))
    rest = free_root(root) / "um_daily_rest/klines_1d.parquet"
    if rest.exists():
        parts.append(pl.scan_parquet(rest).select(*cols))
    if not parts:
        return {}
    a, b = ms_of(lo) * 1000, ms_of(hi) * 1000
    df = (pl.concat(parts).filter(pl.col("open_time_us").is_between(a, b)).unique(["symbol", "open_time_us"])
          .group_by("symbol").agg(pl.col("quote_volume").median().alias("qv"), pl.len().alias("n"))
          .filter((pl.col("n") >= MIN_AGE - 5) & (pl.col("qv") > 0)).collect())
    return dict(zip(df["symbol"].to_list(), df["qv"].to_list()))


def upbit_listed(root: Path, coll: dict, d: date) -> set[str]:
    """The coins of the won markets first traded from d - 30 to d: the lake's Upbit days and the collector's new ones."""
    import polars as pl
    lo, hi = ms_of(d - timedelta(days=MIN_AGE)), ms_of(d) + DAY_MS
    out = set()
    p = root / "flow/upbit_krw_1d.parquet"
    if p.exists():
        f = (pl.scan_parquet(p).group_by("market").agg(pl.col("day_us").min())
             .filter(pl.col("day_us").is_between(lo * 1000, (hi - DAY_MS) * 1000)).collect())
        out |= {m.split("-", 1)[1] for m in f["market"].to_list()}
    seeded = coll.get("seeded_us") or 0
    out |= {m.split("-", 1)[1] for m, t in (coll.get("seen") or {}).items() if t > seeded and lo <= t // 1000 < hi + DAY_MS}
    return out | {RENAMED[c] for c in out if c in RENAMED}


# ---------------------------------------------------------------- the event rules

def listing_day(market: str) -> date | str | None:
    """The UTC day of the market's first Upbit day candle; None before any, "old" with 200 or more."""
    rows = upbit(f"/candles/days?market={market}&count=200") or []
    if not rows:
        return None
    if len(rows) >= 200:
        return "old"
    return min(date.fromisoformat(r["candle_date_time_utc"][:10]) for r in rows)


def alive(coin: str, d: date) -> str | None:
    """Why the Hyperliquid perp is not one living contract from d - 30 to d, or None: a day candle with volume on each
    of the 31 days, no open 1.5 times off the close before it."""
    lo = ms_of(d - timedelta(days=MIN_AGE))
    c = {int(x["t"]): x for x in candles(coin, "1d", lo, ms_of(d) + DAY_MS)}
    days = [lo + i * DAY_MS for i in range(MIN_AGE + 1)]
    dead = sum(t not in c or float(c[t]["v"]) <= 0 for t in days)
    if dead:
        return f"{dead} of {MIN_AGE + 1} days without a candle or volume"
    for a, b in zip(days, days[1:]):
        j = float(c[b]["o"]) / float(c[a]["c"])
        if abs(math.log(j)) > math.log(BREAK):
            return f"opens at {j:.3g} times the close before it on {day_of(b)}"
    return None


def price_ratio(market: str, hl: str, mark: float) -> float:
    """Upbit's price in won over KRW-USDT's, against Hyperliquid's mark of one coin."""
    t = {r["market"]: float(r["trade_price"]) for r in upbit(f"/ticker?markets={market},KRW-USDT")}
    one = mark / (1000.0 if hl.startswith("k") and hl[1:] == market.split("-", 1)[1] else 1.0)
    return t[market] / t["KRW-USDT"] / one


def eligible(root: Path, market: str, d: date, uni: dict) -> tuple[dict | None, str | None]:
    """(what the trade needs, None) or (None, why it is no event): the registration's point 1, cheapest first."""
    coin = market.split("-", 1)[1]
    if coin in PEGGED:
        return None, "pegged"
    if coin in RENAMED:
        return None, "renamed or migrated"
    hl = hl_of(coin, uni)
    if not hl:
        return None, "no live Hyperliquid perp"
    why = alive(hl, d)
    if why:
        return None, f"Hyperliquid perp dead or reused: {why}"
    first = {s: binance_first(root, s) for s in binance_symbols(root, coin)}
    old = {s: f for s, f in first.items() if f and (d - f).days >= MIN_AGE}
    if not old:
        return None, "no Binance perp 30 days old"
    r = price_ratio(market, hl, uni[hl]["mark"])
    if abs(math.log(r)) > math.log(CLASH):
        return None, f"ticker clash ({r:.3g})"
    return {"hl": hl, "perp": min(old, key=lambda s: (old[s], s)), "max_lev": uni[hl]["max_lev"],
            "price_ratio": round(r, 4)}, None


def controls(root: Path, coll: dict, ev: dict, uni: dict) -> tuple[list[dict], str | None]:
    """The K perps closest in size to the event's Binance perp (upbit_fade_control's rule a) that pass point 1, without a
    won listing from d - 30 to d; at most MAX_CHECKS looked up on Hyperliquid."""
    from ..experiments.upbit_fade_control import NEVER      # with numpy, only here
    d = date.fromisoformat(ev["d"])
    sz = sizes(root, d)
    if ev["perp"] not in sz:
        return [], f"no size of {ev['perp']}"
    listed = upbit_listed(root, coll, d) | {ev["coin"]}
    cands = []
    for s, v in sz.items():
        if s in NEVER or s == ev["perp"] or coin_of(s) in listed or coin_of(s) in PEGGED:
            continue
        hl = hl_of_binance(s, uni)
        if hl and hl != ev["hl"]:
            cands.append((abs(math.log(v / sz[ev["perp"]])), s, hl, v / sz[ev["perp"]]))
    out, checked = [], 0
    for _, s, hl, ratio in sorted(cands):
        if len(out) == K or checked == MAX_CHECKS:
            break
        f = binance_first(root, s)
        if not f or (d - f).days < MIN_AGE:
            continue
        checked += 1
        try:
            why = alive(hl, d)
        except Exception as e:  # noqa: BLE001 - that candidate counts as looked up and failed
            why = _err(e)
        if why is None:
            out.append({"perp": s, "hl": hl, "size": round(ratio, 4)})
    return out, None if len(out) == K else f"{len(out)} of {K} controls after {checked} looked up"


# ---------------------------------------------------------------- prices

def book(coin: str) -> dict:
    """{"ms", "mid", "bids", "asks"} of the order book now, levels as (price, size)."""
    b = ask({"type": "l2Book", "coin": coin})
    bids, asks = ([(float(x["px"]), float(x["sz"])) for x in side] for side in b["levels"])
    if not bids or not asks:
        raise ValueError(f"{coin}: an empty side")
    return {"ms": int(b["time"]), "mid": (bids[0][0] + asks[0][0]) / 2, "bids": bids, "asks": asks}


def fill(levels: list[tuple[float, float]], usd: float) -> tuple[float, bool]:
    """(average price of `usd` walked through one side, whether the levels did not hold it: the rest at the last)."""
    left, size = usd, 0.0
    for px, sz in levels:
        take = min(left, px * sz)
        size += take / px
        left -= take
        if left <= 1e-9:
            return usd / size, False
    return usd / (size + left / levels[-1][0]), True


def close_at(closes: dict[int, float], t: int, first: float) -> float:
    """The hourly close of the hour ending at or before t (the entry price before any)."""
    h = t // HOUR_MS * HOUR_MS
    for k in range(48):
        if h - k * HOUR_MS in closes:
            return closes[h - k * HOUR_MS]
    return first


def funding(rates: list[tuple[int, float]], closes: dict[int, float], entry: float, lo: int, hi: int
            ) -> tuple[float, int]:
    """(received by a short as a share of N, settlements filled with the mean) in (lo, hi], each rate on the hour's
    close over the entry price."""
    got = [r * close_at(closes, t, entry) / entry for t, r in rates if lo < t <= hi]
    miss = max(0, hi // HOUR_MS - lo // HOUR_MS - len(got))
    return sum(got) + (miss * sum(got) / len(got) if got else 0.0), miss


def liquidation(ev: dict, bars: list[dict], rates: list[tuple[int, float]], closes: dict[int, float]) -> int | None:
    """The end of the first hour in which the short's loss, the funding it paid and Hyperliquid's maintenance margin
    (half the initial at the coin's largest leverage) reach its 3.2 N, or None."""
    e, lev = ev["coin_in"], ev["max_lev"]
    recv, i = 0.0, 0
    for b in bars:
        t = int(b["t"])
        while i < len(rates) and rates[i][0] <= t:
            recv += rates[i][1] * close_at(closes, rates[i][0], e) / e
            i += 1
        h = float(b["h"]) / e
        if (h - 1) - recv + h / (2 * lev) >= SHORT_M:
            return t + HOUR_MS
    return None


# ---------------------------------------------------------------- the trade

def enter(ev: dict, root: Path, coll: dict, uni: dict, now: int) -> None:
    """The event's two legs filled now, its controls beside."""
    cb, bb = book(ev["hl"]), book("BTC")
    sell, thin_c = fill(cb["bids"], N)
    buy, thin_b = fill(bb["asks"], N)
    ev.update(status="open", entry_ms=now, coin_in=sell, coin_mid_in=cb["mid"], btc_in=buy, btc_mid_in=bb["mid"],
              in_bps=round(((cb["mid"] - sell) / cb["mid"] + (buy - bb["mid"]) / bb["mid"]) * 1e4, 3),
              thin=thin_c or thin_b)
    try:
        ctl, note = controls(root, coll, ev, uni)
    except Exception as e:  # noqa: BLE001 - the event stands without its controls, marked
        ctl, note = [], f"{type(e).__name__}: {e}"[:200]
    for c in ctl:
        try:
            b = book(c["hl"])
            c["entry"], c["thin"] = fill(b["bids"], N)
            c["mid_in"] = b["mid"]
        except Exception as e:  # noqa: BLE001
            c["error"] = f"{type(e).__name__}: {e}"[:200]
    ev["controls"] = ctl
    if note:
        ev["controls_note"] = note


def _leg(coin: str, lo: int, hi: int) -> tuple[list[dict], dict[int, float], list[tuple[int, float]]]:
    """(the hourly candles opening after lo, every hourly close by its end, the settlements in (lo, hi])."""
    bars = candles(coin, "1h", lo // HOUR_MS * HOUR_MS, hi)
    return ([b for b in bars if int(b["t"]) >= lo], {int(b["t"]) + HOUR_MS: float(b["c"]) for b in bars},
            settlements(coin, lo, hi))


def settle(ev: dict, now: int, due: bool) -> bool:
    """Close the event when liquidated by now or, when `due`, through the books now. False: still open."""
    lo = ev["entry_ms"]
    bars, closes, rates = _leg(ev["hl"], lo, now)
    liq = liquidation(ev, bars, rates, closes)
    if liq is None and not due:
        return False
    end = liq or now
    _, bcloses, brates = _leg("BTC", lo, end)
    f_coin, miss_c = funding(rates, closes, ev["coin_in"], lo, end)
    f_btc, miss_b = funding(brates, bcloses, ev["btc_in"], lo, end)
    peak = max((float(b["h"]) for b in bars if int(b["t"]) < end), default=ev["coin_in"]) / ev["coin_in"] - 1
    if liq:
        btc_out = close_at(bcloses, end, ev["btc_in"])
        coin_out = coin_mid = close_at(closes, end, ev["coin_in"])
        btc_mid, out_bps = btc_out, None
    else:
        cb, bb = book(ev["hl"]), book("BTC")
        coin_out, thin_c = fill(cb["asks"], N * cb["mid"] / ev["coin_in"])
        btc_out, thin_b = fill(bb["bids"], N * bb["mid"] / ev["btc_in"])
        coin_mid, btc_mid = cb["mid"], bb["mid"]
        out_bps = round(((coin_out - coin_mid) / coin_mid + (btc_mid - btc_out) / btc_mid) * 1e4, 3)
        ev["thin"] = ev.get("thin") or thin_c or thin_b
    btc_px = btc_out / ev["btc_in"] - 1
    fees_btc = FEE * (2 + btc_px)
    if liq:
        coin_px, f_short, fees_coin = -SHORT_M, 0.0, FEE
    else:
        coin_px, f_short, fees_coin = -(coin_out / ev["coin_in"] - 1), f_coin, FEE * (1 + coin_out / ev["coin_in"])
    gross_mid = -(coin_mid / ev["coin_mid_in"] - 1) + (btc_mid / ev["btc_mid_in"] - 1)
    net = coin_px + btc_px + f_short - f_btc - fees_coin - fees_btc
    ev.update(status="closed", exit_ms=end, late_ms=max(0, end - (ms_of(date.fromisoformat(ev["d"]))
                                                                  + (HOLD + 1) * DAY_MS + ENTRY_MS)) if not liq else 0,
              liquidated=bool(liq), coin_out=coin_out, btc_out=btc_out, out_bps=out_bps, coin_px=coin_px,
              btc_px=btc_px, f_coin=f_short, f_coin_paid=f_coin, f_btc=-f_btc, fees=-(fees_coin + fees_btc),
              fund_missing=miss_c + miss_b, peak=peak, net=net,
              net_flat=gross_mid + f_coin - f_btc - FLAT if not liq else net,
              cost=-(gross_mid - (-(coin_out / ev["coin_in"] - 1) + btc_px)) - fees_coin - fees_btc if not liq else None)
    btc_part = btc_px - f_btc - fees_btc
    for c in ev.get("controls") or []:
        if "entry" not in c:
            continue
        try:
            cbars, ccl, cr = _leg(c["hl"], lo, end)
            if liq:
                out = close_at(ccl, end, c["entry"])
            else:
                b = book(c["hl"])
                out, _ = fill(b["asks"], N * b["mid"] / c["entry"])
            f, _ = funding(cr, ccl, c["entry"], lo, end)
            c.update(exit=out, f_coin=f, net=-(out / c["entry"] - 1) + f - FEE * (1 + out / c["entry"]) + btc_part,
                     peak=max((float(b["h"]) for b in cbars), default=c["entry"]) / c["entry"] - 1)
        except Exception as e:  # noqa: BLE001 - one control failing leaves the others
            c["error"] = f"{type(e).__name__}: {e}"[:200]
    return True


# ---------------------------------------------------------------- the registered rules

def entered(st: dict) -> list[dict]:
    return [e for e in st["events"].values() if e["status"] in ("open", "closed")]


def closed(st: dict) -> list[dict]:
    """The closed events in order of entry."""
    return sorted((e for e in st["events"].values() if e["status"] == "closed"), key=lambda e: (e["d"], e["market"]))


def equity(st: dict) -> float:
    return CASH + N * sum(e["net"] for e in closed(st))


def stats(x: list[float]) -> dict:
    n = len(x)
    if n < 2:
        return {"events": n, "mean": x[0] if x else None, "t": None}
    m = sum(x) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1))
    return {"events": n, "mean": m, "t": m / (sd / math.sqrt(n)) if sd > 0 else None,
            "won": sum(v > 0 for v in x) / n}


def halves(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """In order of d, cut at half the number; the events of one day stay together in the first (the study's)."""
    k = len(rows) // 2
    while 0 < k < len(rows) and rows[k]["d"] == rows[k - 1]["d"]:
        k += 1
    return rows[:k], rows[k:]


def boot_months(rows: list[dict], draws: int = BOOT) -> float:
    """5th percentile of the mean net over resamples of the calendar months of d (the study's)."""
    by: dict[str, list[float]] = {}
    for r in rows:
        by.setdefault(r["d"][:7], []).append(r["net"])
    s, n = [sum(by[k]) for k in sorted(by)], [len(by[k]) for k in sorted(by)]
    rng, out = random.Random(SEED), []
    for _ in range(draws):
        pick = [rng.randrange(len(s)) for _ in s]
        out.append(sum(s[i] for i in pick) / sum(n[i] for i in pick))
    return sorted(out)[int(0.05 * draws)]


def control_means(rows: list[dict]) -> list[float]:
    """Each event's mean control net, events without one left out."""
    out = []
    for e in rows:
        v = [c["net"] for c in e.get("controls") or [] if "net" in c]
        if v:
            out.append(sum(v) / len(v))
    return out


def counts(st: dict) -> dict:
    ev = list(st["events"].values())
    return {"seen": len(ev), "entered": len(entered(st)), "open": sum(e["status"] == "open" for e in ev),
            "missed": sum(e["status"] == "missed" for e in ev),
            "missed_eligible": sum(e["status"] == "missed" and e.get("eligible") is not False for e in ev),
            "skipped": sum(e["status"] == "skipped" for e in ev), "out": sum(e["status"] == "out" for e in ev),
            "liquidated": sum(bool(e.get("liquidated")) for e in ev)}


def judge(st: dict) -> list[dict]:
    rows = closed(st)
    x, c = [e["net"] for e in rows], counts(st)
    s, ctl = stats(x), control_means(rows)
    a, b = halves(rows)
    pool = c["entered"] + c["missed_eligible"] + c["skipped"]
    return [{"rule": k, "pass": bool(v)} for k, v in (
        ("at least 40 events, at most 20 % of the eligible missed",
         len(x) >= EVENTS and c["missed_eligible"] <= MISSED_BAR * pool),
        ("mean net above 150 bps", (s["mean"] or 0) > MEAN_BAR),
        ("t above 2", (s["t"] or 0) > T_BAR),
        ("month bootstrap 5 % bound above 0", len(x) > 1 and boot_months(rows) > 0),
        ("both halves above 0", bool(a and b) and min(sum(e["net"] for e in h) / len(h) for h in (a, b)) > 0),
        ("mean above the controls' mean", bool(ctl) and s["mean"] > sum(ctl) / len(ctl)))]


def ended(st: dict, today: date) -> str | None:
    """Why the book is over, or None: the early ends, then the one judgement, then the end date."""
    if equity(st) < FLOOR:
        return "not passed: the account below 500 USD"
    if counts(st)["liquidated"] >= LIQ_END:
        return "not passed: a second liquidated short, the margin rule does not hold"
    c = counts(st)
    if c["entered"] >= EVENTS and not c["open"]:
        bad = [r["rule"] for r in judge(st) if not r["pass"]]
        return "not passed: " + "; ".join(bad) if bad else "passed: a proposal to the owner, nothing more"
    if today > END and not c["open"]:
        return f"ended without a verdict: fewer than {EVENTS} events by {END}"
    return None


# ---------------------------------------------------------------- one run

def _err(e: Exception) -> str:
    return f"{type(e).__name__}: {e}"[:200]


def missed(ev: dict, root: Path, uni_get) -> None:
    """No entry in the window: missed, with whether it would have been an event when that can still be read."""
    ev["status"] = "missed"
    try:
        _, why = eligible(root, ev["market"], date.fromisoformat(ev["d"]), uni_get())
        ev["eligible"] = why is None
        if why:
            ev["reason"] = why
    except Exception as e:  # noqa: BLE001 - unknown counts as eligible
        ev["eligible"] = None
        ev["reason"] = _err(e)


def run(root: Path | None = None, now: int | None = None, write: bool = True) -> dict:
    """One run: settle what is due, look at the collector's new markets, enter what is in its window."""
    root = Path(root) if root is not None else notify.data_root()
    d = root / "paper" / NAME
    now = now or notify.clock_ms()
    today = day_of(now)
    p = d / "state.json"
    # a record that is there but cannot be read stops the run: starting over would lose the events taken
    st = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"start_ms": now, "events": {}, "ended": None}
    errors: dict[str, str] = {}
    cache: dict = {}
    if st["ended"] and not counts(st)["open"]:
        if write:
            save(d, st, now, errors)
        st["_errors"] = errors
        return st

    def uni_get() -> dict:
        if "uni" not in cache:
            cache["uni"] = universe()
        return cache["uni"]

    cp = free_root(root) / "upbit_quotes" / "state.json"
    coll = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    age = now - (coll.get("last_read_us") or 0) // 1000
    if age > LIST_MAX_MS:
        errors["upbit-quotes"] = "no list read yet" if not coll else f"its list is {age / HOUR_MS:.1f} h old"
    seeded = coll.get("seeded_us") or 0
    for m, t in sorted((coll.get("seen") or {}).items()):
        if t > seeded and t // 1000 >= st["start_ms"] and m not in st["events"]:
            st["events"][m] = {"market": m, "coin": m.split("-", 1)[1], "seen_ms": t // 1000, "status": "seen"}

    for ev in sorted((e for e in st["events"].values() if e["status"] == "open"), key=lambda e: e["market"]):
        due = now >= ms_of(date.fromisoformat(ev["d"])) + (HOLD + 1) * DAY_MS + ENTRY_MS
        if not due and ev.get("checked") == str(today):
            continue
        try:
            if not settle(ev, now, due):
                ev["checked"] = str(today)
        except Exception as e:  # noqa: BLE001 - stays open, the next run tries again
            errors[ev["market"]] = f"not settled: {_err(e)}"
        if due and ev["status"] == "open" and now > ms_of(date.fromisoformat(ev["d"])) + (HOLD + 2) * DAY_MS + ENTRY_MS:
            errors[ev["market"]] = errors.get(ev["market"], "") + "; past its exit by more than a day"

    for ev in sorted((e for e in st["events"].values() if e["status"] == "seen"), key=lambda e: e["market"]):
        try:
            x = listing_day(ev["market"])
        except Exception as e:  # noqa: BLE001
            errors[ev["market"]] = f"no Upbit day candles: {_err(e)}"
            continue
        if x is None:
            if now - ev["seen_ms"] > NO_CANDLE_DAYS * DAY_MS:
                ev.update(status="out", reason=f"no Upbit day candle {NO_CANDLE_DAYS} days after it was seen")
        elif x == "old" or (day_of(ev["seen_ms"]) - x).days > SEEN_LATE_DAYS:
            ev.update(status="out", reason="no new listing: Upbit's first day candle long before it was seen",
                      d=None if x == "old" else str(x))
        else:
            ev.update(status="waiting", d=str(x))

    for ev in sorted((e for e in st["events"].values() if e["status"] == "waiting"), key=lambda e: (e["d"], e["market"])):
        lo = ms_of(date.fromisoformat(ev["d"])) + DAY_MS + ENTRY_MS
        if now < lo:
            continue
        if now > lo - ENTRY_MS + LATE_MS:
            missed(ev, root, uni_get)
            if ev.get("eligible") is not False:
                errors[ev["market"]] = "missed: no entry by 03:30 UTC"
            continue
        try:
            info, why = eligible(root, ev["market"], date.fromisoformat(ev["d"]), uni_get())
        except Exception as e:  # noqa: BLE001 - the next run in the window tries again
            errors[ev["market"]] = f"not judged: {_err(e)}"
            continue
        if why:
            ev.update(status="out", reason=why)
            continue
        ev.update(info)
        c = counts(st)
        if st["ended"] or c["entered"] >= EVENTS:
            ev.update(status="skipped", reason="the book is full or ended")
        elif c["open"] >= MAX_OPEN:
            ev.update(status="skipped", reason=f"{MAX_OPEN} events open")
        elif equity(st) - BOUND * N * c["open"] < BOUND * N:
            ev.update(status="skipped", reason="free equity under 4.2 N")
        else:
            try:
                enter(ev, root, coll, uni_get(), now)
            except Exception as e:  # noqa: BLE001 - the next run in the window tries again
                for k in info:
                    ev.pop(k, None)
                errors[ev["market"]] = f"not entered: {_err(e)}"
    if not st["ended"]:
        st["ended"] = ended(st, today)
    if write:
        save(d, st, now, errors)
    st["_errors"] = errors
    return st


# ---------------------------------------------------------------- the files

def _bps(v: float | None) -> float | None:
    return None if v is None else round(v * 1e4, 1)


def journal(st: dict) -> list[dict]:
    """One row a closed event, the book's numbers up to it."""
    out, eq, top, nets = [], CASH, CASH, []
    for e in sorted(closed(st), key=lambda e: e["exit_ms"]):
        eq += N * e["net"]
        top = max(top, eq)
        nets.append(e["net"])
        ctl = control_means([e])
        out.append({"day": str(day_of(e["exit_ms"])), "market": e["market"],
                    "status": "liquidated" if e.get("liquidated") else "closed", "equity_usd": round(eq, 4),
                    "dd": round(1 - eq / top, 6), "open": 0, "entered": len(nets), "missed": 0,
                    "net_bps": _bps(e["net"]), "mean_bps": _bps(sum(nets) / len(nets)),
                    "controls_bps": _bps(ctl[0]) if ctl else None})
    if out:
        c = counts(st)
        out[-1].update(open=c["open"], entered=c["entered"], missed=c["missed"])
    return out


def summary(st: dict) -> dict:
    rows = closed(st)
    x = [e["net"] for e in rows]
    ctl = control_means(rows)
    parts = {k: _bps(sum(e[k] for e in rows) / len(rows)) if rows else None
             for k in ("coin_px", "btc_px", "f_coin", "f_btc", "fees")}
    measured = [e["cost"] for e in rows if e.get("cost") is not None]
    return {"judged case": stats(x), "counts": counts(st), "parts_bps": parts,
            "flat_40bps": stats([e["net_flat"] for e in rows]),
            "cost_bps": _bps(sum(measured) / len(measured)) if measured else None,
            "controls": stats(ctl), "less_controls_bps": _bps(sum(x) / len(x) - sum(ctl) / len(ctl)) if x and ctl
            else None,
            "worst": min(rows, key=lambda e: e["net"])["market"] if rows else None,
            "peak": max(rows, key=lambda e: e["peak"])["market"] if rows else None}


def health(st: dict, now: int, errors: dict[str, str]) -> dict:
    """The feed upbit-fade (lab.collect.pit's format): red on an error, on a missed event, on an old list."""
    c = counts(st)
    doc = {"at": datetime.fromtimestamp(now / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": NAME,
           "tables": {"book": {"rows": c["seen"], "last_ts_us": now * 1000, "gaps": 0, "missing": [],
                               "schema_ok": True}},
           "errors": dict(sorted(errors.items()))}
    if not c["open"]:
        doc["notes"] = {"book": "no event open"}
    return doc


def save(d: Path, st: dict, now: int, errors: dict[str, str]) -> None:
    notify.write_json(d / "state.json", {k: v for k, v in st.items() if not k.startswith("_")})
    rows = journal(st)
    if rows:
        tmp = d / "journal.csv.tmp"
        with tmp.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(d / "journal.csv")
    opened = [{k: e.get(k) for k in ("market", "hl", "d", "entry_ms", "coin_in", "btc_in", "max_lev")}
              for e in st["events"].values() if e["status"] == "open"]
    notify.write_json(d / "latest.json", {"prereg": PREREG, "at_ms": now, "cash_usd": CASH, "n_usd": N,
                                          "start_ms": st["start_ms"], "ended": st.get("ended"),
                                          "judged_after_events": EVENTS, "open": opened,
                                          "row": rows[-1] if rows else None, "summary": summary(st)})
    notify.write_json(d / "health.json", health(st, now, errors))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    st = run(write="--dry-run" not in argv)
    c, s = counts(st), stats([e["net"] for e in closed(st)])
    print(f"{NAME}: {c['seen']} new markets seen, {c['entered']} of {EVENTS} events entered ({c['open']} open), "
          f"{c['missed']} missed, {c['skipped']} skipped, {c['out']} out; mean {_bps(s['mean'])} bps"
          + (f"; ended, {st['ended']}" if st["ended"] else "")
          + (f"; errors: {st['_errors']}" if st["_errors"] else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
