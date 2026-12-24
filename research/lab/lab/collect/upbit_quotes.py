"""Venue books, mark price and funding around each new Upbit won market, public endpoints only (no key).

    python -m lab.collect.upbit_quotes            one run: Upbit's list, the snapshots due, health, the hourly report
    python -m lab.collect.upbit_quotes report     the report only (reports/upbit_quotes/latest.md)

results/upbit_quotes_prereg.md. Each run reads Upbit's public market list once and compares its KRW markets with those
seen before. The first list only seeds. An answer under SHRINK_LIMIT of the last accepted one (lab.ops.listings' rule)
or with more than MAX_NEW new markets is skipped, so an outage never reads as listings; a market that comes back is not
new. A new market opens a watch of WATCH_DAYS days: its coin's perp on Hyperliquid (m4_hl_small.hl_coin) and Kraken
Futures (m4_perps.coin_of), looked up once per venue, and BTC's beside it. Every 5-minute slot for 24 hours, then once
a clock hour: 20 levels a side, mark price, current funding rate, with perps_books' calls and pace. A coin without a
perp on either venue gets one row that says so.

Under $PYTHIA_FREE/upbit_quotes/ (lab.collect.pit, the first value seen stays):
  listings.parquet      one row per new market: ts_us (first seen), prev_read_us (the last list read before it), coin,
                        name (Upbit's English name), the venues' symbols (null: no perp), status
  books/<day>.parquet   one row per venue, symbol and slot_us: ts_us (the venue's book time), bid_px, bid_sz, ask_px,
                        ask_sz (lists, best first), mark_px, funding_rate (share of the price per hour, positive
                        when longs pay)
  state.json            the markets seen, the last list read, the watches
  health.json           the feeds row upbit-quotes

Data only: no signal, book, order or account; no book, bot or engine reads it. The report shows no price and no return.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
import polars as pl

from .. import report
from ..ops.listings import SHRINK_LIMIT, why
from . import perps_books as pb
from . import pit

SOURCE = "upbit_quotes"
UPBIT_MARKETS = "https://api.upbit.com/v1/market/all"
KF_TICKER = "https://futures.kraken.com/derivatives/api/v3/tickers/{sym}"
VENUES = ("hyperliquid", "kraken_futures")
BTC = {"hyperliquid": "BTC", "kraken_futures": "PF_XBTUSD"}
MARKET = re.compile(r"KRW-[A-Z0-9]{1,20}")
MIN_SEED = 200                # won markets the first answer needs (308 on 2026-12-24)
MAX_NEW = 10                  # more new markets than this at once is a bad answer, not a listing day
SLOT_US, HOUR_US, DAY_US = pb.SLOT_US, pit.HOUR_US, pit.DAY_US
DENSE_US = DAY_US             # every slot this long, then once an hour
WATCH_DAYS = 8
DEADLINE_S = 120              # no new call after this
LIST_MAX_AGE_US = 2 * HOUR_US
COVERAGE_MIN = 0.90
BUDGET_MB = 5
SIZES = (100.0, 500.0, 2000.0)
NEAR_US = 30 * 60_000_000     # a report moment takes the first snapshot within this
SHOWN = 40                    # listings in the report, newest first
KEYS = ["venue", "symbol", "slot_us"]
LEVEL = pl.List(pl.Float64)
BOOKS = {"ts_us": pl.Int64, "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean,
         "slot_us": pl.Int64, "venue": pl.Utf8, "symbol": pl.Utf8, "coin": pl.Utf8, "bid_px": LEVEL, "bid_sz": LEVEL,
         "ask_px": LEVEL, "ask_sz": LEVEL, "mark_px": pl.Float64, "funding_rate": pl.Float64}
LISTINGS = {"ts_us": pl.Int64, "market": pl.Utf8, "coin": pl.Utf8, "name": pl.Utf8, "prev_read_us": pl.Int64,
            "hyperliquid": pl.Utf8, "kraken_futures": pl.Utf8, "status": pl.Utf8}

Fetch = Callable[..., object]


def request(url: str, body: dict | None = None) -> object:
    """perps_books.request with a User-Agent that names nobody."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"User-Agent": "market-data-collector", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ---------------------------------------------------------------- state

def state_path() -> Path:
    return pit.FREE / SOURCE / "state.json"


def load_state() -> dict:
    """{} without a file; an unreadable one raises, since a silent new seed would lose the open watches."""
    p = state_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_state(st: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------- Upbit's list

def parse_markets(answer) -> dict[str, str]:
    """{market: English name} of the won markets."""
    if not isinstance(answer, list):
        raise ValueError("market list answer is no list")
    return {m["market"]: str(m.get("english_name") or "")[:80] for m in answer
            if isinstance(m, dict) and MARKET.fullmatch(str(m.get("market") or ""))}


def diff(st: dict, markets: dict[str, str], now: int) -> tuple[list[str], str | None]:
    """(new markets, why the answer was skipped); an accepted answer updates the state and opens the watches."""
    seen, n = st.get("seen"), len(markets)
    if not seen:
        if n < MIN_SEED:
            return [], f"{n} won markets, too few to seed"
        st.update(seen={m: now for m in sorted(markets)}, seeded_us=now, last_n=n, last_read_us=now)
        return [], None
    if n < SHRINK_LIMIT * st["last_n"]:
        return [], f"{n} won markets against {st['last_n']} in the last list"
    new = sorted(set(markets) - set(seen))
    if len(new) > MAX_NEW:
        return [], f"{len(new)} new won markets at once (over {MAX_NEW})"
    slot = now // SLOT_US * SLOT_US
    for m in new:
        seen[m] = now
        st.setdefault("watches", {})[m] = {
            "coin": m.split("-", 1)[1], "name": markets[m], "first_us": now, "prev_us": st["last_read_us"],
            "slot0_us": slot, "end_us": slot + WATCH_DAYS * DAY_US, "symbols": {}}
    st.update(last_n=n, last_read_us=now)
    return new, None


# ---------------------------------------------------------------- the watch

def is_open(w: dict, now: int) -> bool:
    """Inside its 8 days, with a perp on a venue or a venue's listing still unread."""
    return now < w["end_us"] and any(w["symbols"].get(v, "unread") for v in VENUES)


def slot_due(w: dict, now: int) -> int | None:
    """The slot a run at `now` fills: the 5-minute slot in the first 24 hours, then the clock hour."""
    dense_end = w["slot0_us"] + DENSE_US
    if now < dense_end:
        return now // SLOT_US * SLOT_US
    h = now // HOUR_US * HOUR_US
    return h if dense_end <= h < w["end_us"] else None


def slots(w: dict, lo: int, hi: int) -> list[int]:
    """The watch's slots in [lo, hi)."""
    d0, d1 = w["slot0_us"], w["slot0_us"] + DENSE_US
    out = list(range(d0, d1, SLOT_US)) + list(range(-(-d1 // HOUR_US) * HOUR_US, w["end_us"], HOUR_US))
    return [s for s in out if lo <= s < hi]


def legs(w: dict) -> list[tuple[str, str | None]]:
    """(venue, symbol) of the coin and of BTC on each venue with the perp; symbol None where the listing is unread."""
    out = []
    for v in VENUES:
        s = w["symbols"].get(v, "unread")
        if s == "unread":
            out += [(v, None), (v, None)]
        elif s:
            out += [(v, s), (v, BTC[v])]
    return out


def hl_symbol(coin: str, listed) -> str | None:
    """PEPE is kPEPE there: hl_coin tries the thousand's name first, then the plain one."""
    from ..paper import m4_hl_small as hs
    return hs.hl_coin(f"1000{coin}USDT", listed)


def kf_symbol(coin: str, listing: dict[str, str]) -> str | None:
    from ..paper import m4_perps as mp
    return listing.get(mp.coin_of(coin))


def store_listing(market: str, w: dict, now: int) -> None:
    """The market's one row, once both venues are looked up (or its watch is over)."""
    s = w["symbols"]
    status = "watched" if any(s.values()) else "no perp" if all(v in s for v in VENUES) else "venue listing unread"
    df = pl.DataFrame([{"ts_us": w["first_us"], "market": market, "coin": w["coin"], "name": w["name"],
                        "prev_read_us": w["prev_us"], **{v: s.get(v) for v in VENUES}, "status": status}],
                      schema=LISTINGS)
    pit.append(SOURCE, "listings", pit.stamp(df, now), ["market"])
    w["stored"] = True


# ---------------------------------------------------------------- snapshots

def hl_marks(answer) -> dict[str, tuple[float | None, float | None]]:
    """{coin: (mark price, funding rate)} of a metaAndAssetCtxs answer."""
    return {u["name"]: (num(c.get("markPx")), num(c.get("funding")))
            for u, c in zip(answer[0].get("universe") or [], answer[1] or []) if isinstance(c, dict)}


def kf_mark(answer) -> tuple[float | None, float | None]:
    if not isinstance(answer, dict) or answer.get("result") != "success" or not isinstance(answer.get("ticker"), dict):
        raise ValueError(f"ticker answer: {str(answer)[:120]}")
    return num(answer["ticker"].get("markPrice")), num(answer["ticker"].get("relativeFundingRate"))


def read_books(days: list[str], columns: list[str] | None = None) -> pl.DataFrame:
    fs = [p for p in (pit.path(SOURCE, f"books/{d}") for d in days) if p.exists()]
    if not fs:
        return pl.DataFrame(schema={c: BOOKS[c] for c in columns or BOOKS})
    return pl.concat([pl.read_parquet(p, columns=columns) for p in fs])


def due(st: dict, venue: str, now: int) -> list[dict]:
    """The venue's snapshots due now, coins first, each symbol and slot once, what is stored left out."""
    coins, btc = [], []
    for w in st.get("watches", {}).values():
        s, slot = w["symbols"].get(venue), slot_due(w, now)
        if s and slot is not None and is_open(w, now):
            coins.append({"symbol": s, "coin": w["coin"], "slot_us": slot})
            btc.append({"symbol": BTC[venue], "coin": "BTC", "slot_us": slot})
    if not coins:
        return []
    have = read_books(sorted({pb.day_str(t["slot_us"]) for t in coins}), KEYS).filter(pl.col("venue") == venue)
    done = set(have.select("symbol", "slot_us").iter_rows())
    out = []
    for t in coins + btc:
        k = (t["symbol"], t["slot_us"])
        if k not in done:
            done.add(k)
            out.append(t)
    return out


def visit(v: pb.Venue, st: dict, start: float, now: int, now_us: Callable[[], int]) -> tuple[list[dict], dict]:
    """One venue in one run: the listing for coins not looked up yet, then the snapshots due; (rows, what happened).
    A 429 that stays (perps_books.Venue) stops the venue for this run, any other failure costs one symbol."""
    from ..paper import m4_hl_small as hs
    from ..paper import m4_perps as mp
    rows, errs = [], []
    hl = v.venue == "hyperliquid"
    unread = [w for w in st.get("watches", {}).values() if is_open(w, now) and v.venue not in w["symbols"]]
    marks, asked = {}, 0

    def late() -> bool:
        return v.clock() - start > DEADLINE_S

    try:
        if (unread or (hl and due(st, v.venue, now))) and not late():
            try:
                answer = v.call(pb.HL_INFO, {"type": "metaAndAssetCtxs"}) if hl else v.call(pb.KF_INSTRUMENTS)
                listing = hs.parse_ctxs(answer) if hl else mp.parse_listing(answer)
                marks = hl_marks(answer) if hl else {}
                for w in unread:
                    w["symbols"][v.venue] = (hl_symbol if hl else kf_symbol)(w["coin"], listing)
            except pb.RateLimited:
                raise
            except Exception as e:  # noqa: BLE001 - the listing is asked again by the next run
                errs.append(f"listing: {why(e)}")
        todo = due(st, v.venue, now)
        asked = len(todo)
        for t in todo:
            if late():
                errs.append(f"deadline {DEADLINE_S} s reached")
                break
            try:
                ts, (bp, bs), (ap, az) = pb.snapshot(v, t)
            except pb.RateLimited:
                raise
            except Exception as e:  # noqa: BLE001 - one symbol failing does not stop the others
                errs.append(f"{t['symbol']} book: {why(e)}")
                continue
            limited, (mark, rate) = None, marks.get(t["symbol"], (None, None))
            if not hl and not late():
                try:
                    mark, rate = kf_mark(v.call(KF_TICKER.format(sym=t["symbol"])))
                except pb.RateLimited as e:
                    limited = e
                except Exception as e:  # noqa: BLE001 - the book is kept, the slot does not count as whole
                    errs.append(f"{t['symbol']} ticker: {why(e)}")
            got = now_us()
            rows.append({"ts_us": ts or got, "collected_us": got, "known_us": max(got, ts or got), "backfilled": False,
                         "slot_us": t["slot_us"], "venue": v.venue, "symbol": t["symbol"], "coin": t["coin"],
                         "bid_px": bp, "bid_sz": bs, "ask_px": ap, "ask_sz": az, "mark_px": mark,
                         "funding_rate": rate})
            if limited:
                raise limited
    except pb.RateLimited as e:
        errs.append(str(e))
    return rows, {"asked": asked, "taken": len(rows), "n429": v.n429, "errors": errs[:5]}


def store_books(rows: list[dict]) -> None:
    df = pl.DataFrame(rows, schema=BOOKS)
    for day in sorted({pb.day_str(r["slot_us"]) for r in rows}):
        d0 = pb.day_us(day)
        part = df.filter(pl.col("slot_us").is_between(d0, d0 + DAY_US, closed="left"))
        pit.append(SOURCE, f"books/{day}", part, KEYS)


# ---------------------------------------------------------------- coverage and health

def days_of(w: dict, now: int) -> list[str]:
    last = min(now, w["end_us"] - 1)
    return [pb.day_str(t) for t in range(pb.day_us(pb.day_str(w["slot0_us"])), last + 1, DAY_US)]


def coverage(w: dict, df: pl.DataFrame, lo: int, hi: int, venue: str | None = None) -> tuple[int, int]:
    """(whole snapshots stored, expected) of the watch's slots in [lo, hi), coin and BTC on each venue (or on one).
    Whole: book, mark price and funding rate."""
    want = set(slots(w, lo, hi))
    whole = set(df.filter(pl.col("mark_px").is_not_null() & pl.col("funding_rate").is_not_null()).select(KEYS)
                .iter_rows())
    ls = [x for x in legs(w) if venue in (None, x[0])]
    return sum(1 for v, s in ls for t in want if (v, s, t) in whole), len(ls) * len(want)


def red_day(w: dict, now: int) -> str | None:
    """The worst finished UTC day of an open watch under COVERAGE_MIN, None when every one is above."""
    days = [d for d in days_of(w, now) if pb.day_us(d) + DAY_US <= now]
    df = read_books(days, KEYS + ["mark_px", "funding_rate"])
    worst = None
    for d in days:
        got, exp = coverage(w, df, pb.day_us(d), pb.day_us(d) + DAY_US)
        if exp and got / exp < COVERAGE_MIN and (worst is None or got / exp < worst[0]):
            worst = (got / exp, f"{d} {100 * got / exp:.1f} % of {exp} snapshots (under {100 * COVERAGE_MIN:.0f} %)")
    return worst and worst[1]


def health(st: dict, now: int, notes: dict[str, str]) -> dict:
    """The feeds row's file. feed_check prints the tables' names, so the one table's name says what is watched."""
    opened = {m: w for m, w in st.get("watches", {}).items() if is_open(w, now)}
    errors = {}
    last = st.get("last_read_us")
    if last is not None and now - last > LIST_MAX_AGE_US and "upbit list" in notes:
        errors["Upbit list"] = notes["upbit list"]
    for m, w in opened.items():
        red = red_day(w, now)
        if red:
            errors[m] = red
    yday = pb.day_str(now - DAY_US)
    p = pit.path(SOURCE, f"books/{yday}")
    mb = p.stat().st_size / 1e6 if p.exists() else 0.0
    if mb > BUDGET_MB:
        errors["storage"] = f"{yday} {mb:.1f} MB (budget {BUDGET_MB} MB a day)"
    what = f"watching {', '.join(sorted(w['coin'] for w in opened.values()))}" if opened else "no listing being watched"
    table = {"rows": st.get("last_n") or 0, "last_ts_us": last, "gaps": 0, "missing": [], "schema_ok": True}
    return pit.write_health(SOURCE, {f"{what}, Upbit list": table}, errors, notes=notes)


# ---------------------------------------------------------------- report

def moments(w: dict) -> dict[str, int]:
    s = w["slot0_us"]
    return {"first sight": s, "after 1 hour": s + HOUR_US, "next 00:00 UTC": (s // DAY_US + 1) * DAY_US}


def costs_at(df: pl.DataFrame, at: int, buy: bool) -> dict | None:
    """Half spread and cost of SIZES in bps of the mid at the first snapshot from `at` on (m4_fill_c2's walk)."""
    from ..experiments import m4_fill_c2 as fc
    r = df.filter(pl.col("slot_us").is_between(at, at + NEAR_US)).sort("slot_us").head(1)
    if r.is_empty():
        return None
    S = fc.sides(r)
    out = {"taken_us": int(r["collected_us"][0]), "half_spread": None, "cost": {f"{q:.0f}": None for q in SIZES}}
    if S["ok"][0]:
        out["half_spread"] = float((S["ask"][0][0, 0] - S["bid"][0][0, 0]) / 2 / S["mid"][0] * 1e4)
        for q in SIZES:
            out["cost"][f"{q:.0f}"] = num(fc.cost(S, np.array([q]))["buy" if buy else "sell"][0])
    return out


def funding(w: dict, df: pl.DataFrame, now: int) -> dict:
    """Sum in bps over the finished clock hours since first sight of the last rate recorded in each, and the hours."""
    h0, h1 = w["slot0_us"] // HOUR_US, min(now, w["end_us"]) // HOUR_US
    r = (df.filter(pl.col("funding_rate").is_not_null()).with_columns(h=pl.col("slot_us") // HOUR_US)
         .filter(pl.col("h").is_between(h0, h1, closed="left")).sort("slot_us").group_by("h").agg(
        pl.col("funding_rate").last()))
    return {"bps": float(r["funding_rate"].sum() * 1e4) if r.height else None, "hours": r.height, "of": h1 - h0}


def summary(market: str, w: dict, now: int) -> dict:
    """One listing without a price or a return."""
    out = {"market": market, "coin": w["coin"], "first_seen_us": w["first_us"], "list_before_us": w["prev_us"],
           "end_us": w["end_us"], "open": is_open(w, now), "symbols": w["symbols"], "venues": {}}
    df = read_books(days_of(w, now))
    for v in VENUES:
        if not w["symbols"].get(v):
            continue
        got, exp = coverage(w, df, w["slot0_us"], now + 1, v)
        out["venues"][v] = x = {"stored": got, "expected": exp, "legs": {}}
        for leg, sym, buy in (("coin", w["symbols"][v], False), ("BTC", BTC[v], True)):
            d = df.filter((pl.col("venue") == v) & (pl.col("symbol") == sym))
            x["legs"][leg] = {"symbol": sym, "funding": funding(w, d, now),
                              "costs": {k: costs_at(d, t, buy) or ("not yet" if t + NEAR_US > now else "missing")
                                        for k, t in moments(w).items()}}
    return out


def _t(us: int, f: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.fromtimestamp(us / 1e6, timezone.utc).strftime(f)


def _cell(c: dict | str) -> str:
    if isinstance(c, str):
        return c
    if c["half_spread"] is None:
        return f"{_t(c['taken_us'], '%d %H:%M')}: no two-sided book"
    cost = " / ".join("too thin" if x is None else f"{x:.1f}" for x in c["cost"].values())
    return f"{_t(c['taken_us'], '%d %H:%M')}: {c['half_spread']:.1f} / {cost}"


def _fund(f: dict) -> str:
    return "-" if f["bps"] is None else f"{f['bps']:+.1f} ({f['hours']} of {f['of']} h)"


def render(st: dict, now: int) -> tuple[str, dict]:
    ws = sorted(st.get("watches", {}).items(), key=lambda x: -x[1]["first_us"])
    rows = [summary(m, w, now) for m, w in ws[:SHOWN]]
    n_open = sum(is_open(w, now) for _, w in ws)
    last = st.get("last_read_us")
    lines = ["# Upbit won listings: what the perp venues showed", "",
             f"`results/upbit_quotes_prereg.md`, `lab.collect.upbit_quotes`. As of {_t(now)} UTC. Upbit's list read "
             f"{_t(last) + ' UTC' if last else 'never'}, {st.get('last_n') or 0} won markets; seeded "
             f"{_t(st['seeded_us']) + ' UTC' if st.get('seeded_us') else 'not yet'}. {len(ws)} new since, "
             f"{f'{n_open} being watched' if n_open else 'no listing being watched'}. Data only: no price, return or "
             "profit is shown, nothing reads it yet. About 40 usable listings a year are expected, so no verdict soon.",
             "", "## Listings", "",
             "| market | first seen (UTC) | list before it | Hyperliquid | Kraken Futures | watch |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        sym = [r["symbols"].get(v, "listing unread") or "no perp" for v in VENUES]
        watch = (f"to {_t(r['end_us'])}" if r["open"] else "none, no perp" if not any(r["symbols"].values())
                 else f"ended {_t(r['end_us'])}")
        lines.append(f"| {r['market']} | {_t(r['first_seen_us'])} | {_t(r['list_before_us'])} | {sym[0]} | {sym[1]} | "
                     f"{watch} |")
    if not rows:
        lines.append("| - | none yet | | | | |")
    if len(ws) > SHOWN:
        lines += ["", f"The newest {SHOWN} of {len(ws)}; `listings.parquet` has all."]
    legs_ = [(r, v, k, x) for r in rows for v, y in r["venues"].items() for k, x in y["legs"].items()]
    if legs_:
        lines += ["", "## Half spread and cost of 100 / 500 / 2,000 USD", "",
                  "bps of the mid at one snapshot: its day and time, half spread / cost of the three sizes, impact "
                  "included, fees not. The coin sold into the bids, BTC bought from the asks. Too thin: 20 levels hold "
                  "less.", "",
                  "| market | venue | leg | first sight | after 1 hour | next 00:00 UTC |", "|---|---|---|---|---|---|"]
        lines += [f"| {r['market']} | {pb.NAMES[v]} | {x['symbol']} | " + " | ".join(map(_cell, x["costs"].values()))
                  + " |" for r, v, _, x in legs_]
        lines += ["", "## Coverage and funding so far", "",
                  "Snapshots with book, mark price and funding rate, coin and BTC. Funding: bps of the notional, "
                  "positive when longs pay, the last rate recorded in each finished hour since first sight, added up.",
                  "",
                  "| market | venue | snapshots | coverage | coin's funding | BTC's funding |",
                  "|---|---|--:|--:|--:|--:|"]
        for r in rows:
            for v, y in r["venues"].items():
                cov = "-" if not y["expected"] else f"{100 * y['stored'] / y['expected']:.1f} %"
                lines.append(f"| {r['market']} | {pb.NAMES[v]} | {y['stored']} / {y['expected']} | {cov} | "
                             f"{_fund(y['legs']['coin']['funding'])} | {_fund(y['legs']['BTC']['funding'])} |")
    return "\n".join(lines) + "\n", {"at_us": now, "last_read_us": last, "open": n_open, "listings": rows}


def write_report(st: dict, now: int) -> str:
    md, data = render(st, now)
    report.write(SOURCE, md, data)
    return md


# ---------------------------------------------------------------- one run

def run(fetch: Fetch | None = None, sleep=time.sleep, clock=time.time, now_us: Callable[[], int] | None = None) -> dict:
    fetch = fetch or request
    now_us = now_us or (lambda: int(clock() * 1e6))
    t0, now = clock(), now_us()
    st = load_state()
    notes, new, listed = {}, [], False
    try:
        new, skipped = diff(st, parse_markets(fetch(UPBIT_MARKETS, None)), now)
        listed = True
        if skipped:
            notes["upbit list"] = f"skipped, {skipped}"
    except Exception as e:  # noqa: BLE001 - the watches go on; the feed is red after 2 hours without a list
        notes["upbit list"] = f"not read, {why(e)}"
    save_state(st)      # the time first seen is kept whatever happens below

    watches, taken = st.get("watches", {}), 0
    for v in VENUES:
        if not any(is_open(w, now) for w in watches.values()):
            break
        rows, res = visit(pb.Venue(v, fetch, sleep, clock), st, t0, now, now_us)
        if rows:
            store_books(rows)
        taken += len(rows)
        if res["errors"] or res["n429"]:
            notes[v] = f"{res['taken']} of {res['asked']} taken, {res['n429']} HTTP 429; " + "; ".join(res["errors"])
        print(f"{v}: {res['taken']} of {res['asked']} taken, {res['n429']} 429", flush=True)
    for m, w in watches.items():
        if not w.get("stored") and (all(v in w["symbols"] for v in VENUES) or now >= w["end_us"]):
            store_listing(m, w, now)
    save_state(st)
    doc = health(st, now, notes)
    print(f"{st.get('last_n') or 0} won markets, new: {', '.join(new) or 'none'}", flush=True)
    for k, e in {**notes, **doc["errors"]}.items():
        print(f"  {k}: {e}", flush=True)
    # the report once an hour (the run in the hour's first slot), on the day's first run and with a new market
    if new or now % HOUR_US < SLOT_US or st.get("reported") != pb.day_str(now):
        write_report(st, now)
        st["reported"] = pb.day_str(now)
        save_state(st)
    doc["exit"] = 0 if listed or taken else 1
    return doc


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["report"]:
        write_report(load_state(), int(time.time() * 1e6))
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    return run()["exit"]


if __name__ == "__main__":
    sys.exit(main())
