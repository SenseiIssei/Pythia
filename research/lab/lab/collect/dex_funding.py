"""Hourly funding history of two perp DEXes that need no KYC, dYdX v4 and Lighter, for the funding gap study
against Hyperliquid (results/dex_funding_gap_prereg.md). Data only: public endpoints, no key, no account, no order.

  dydx      the indexer's `perpetualMarkets` (every market and its status), then `historicalFunding/<ticker>` per
            market, newest first, DYDX_PAGE settlements a page (`effectiveBeforeOrAt` pages back), from the chain's
            start 2023-10-26. `rate` is the hour's rate (a share of the price, positive = longs pay), `price` the
            oracle price at the settlement. A market is complete once a page back comes back short.
  lighter   `orderBooks` (the perps: market_id, status, fees, minimum), then `fundings` per market at resolution
            1h, LIGHTER_WINDOW hours a request forward from the market's creation, not before 2025-01-17 (the
            answer holds the hours after start_timestamp up to end_timestamp, at most 749 rows). `rate` is in percent
            of the price for the hour and `direction` names the side that pays: stored as rate / 100, positive when
            the longs pay (the study checks the sign against Hyperliquid's before its first number).

A run: per venue the market list, then one page for each market already caught up (so it stays current), then the
backfill of the others, market by market, with what is left of the run's budget (REQUESTS). Polite: one request
every PACE s per venue (dYdX's indexer allows 100 in 10 s an IP); a 429 waits Retry-After (at least WAIT_429 s)
once, a second 429 stops the venue for this run and health.json's notes say so (the next run continues from the
stored rows, it is not a failure); 5xx and network errors are tried again up to 3 times.

Under $PYTHIA_FREE/<venue>/ (dydx, lighter):
  funding/<coin>.parquet   ts_us (the settlement hour), coin (the venue's name), funding_rate (a share of the price
                           for the hour, positive = longs pay), price (dYdX's oracle price, null on Lighter),
                           collected_us, known_us, backfilled (lab.collect.pit). One row per hour, the first value
                           seen wins.
  listings.json            {coin: {base, symbol, market_id (Lighter), status, delisted, complete (dYdX) or caught_up
                           (Lighter), first_ts_us, last_ts_us, taker_fee, maker_fee, min_quote and cursor_us
                           (Lighter), step_size (dYdX)}}; base is the coin per unit (Lighter's 1000PEPE is PEPE).
  health.json              coins done and left, the newest hour of the live coins done (the oldest of their newest,
                           so one dead coin shows), gaps of the worst coin, errors, notes (the feed rows dydx, lighter).
Every write goes through a temporary file, so a cut run leaves the last complete state.

    python -m lab.collect.dex_funding [--venue dydx|lighter] [--requests N] [--dry-run]
    python -m lab.collect.dex_funding --backfill      the one-time backfill: no budget, until every market is done
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Callable

import polars as pl

from . import pit

VENUES = ("dydx", "lighter")
DYDX_API = "https://indexer.dydx.trade/v4"
LIGHTER_API = "https://mainnet.zklighter.elliot.ai/api/v1"
DYDX_PAGE = 1000
LIGHTER_WINDOW = 720                     # hours a request (the answer holds at most 749)
LIGHTER_START_US = pit.us_of(date(2025, 1, 17))
PACE = {"dydx": 1.0, "lighter": 1.5}
REQUESTS = {"dydx": 300, "lighter": 200}
BACKFILL_REQUESTS = 100_000
WAIT_429 = 30.0
LIVE_LAG_US = 2 * pit.HOUR_US
COLS = ["ts_us", "coin", "funding_rate", "price", "collected_us", "known_us", "backfilled"]
SCHEMA = {"ts_us": pl.Int64, "coin": pl.Utf8, "funding_rate": pl.Float64, "price": pl.Float64,
          "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}


class Limited(Exception):
    """The venue answered 429 twice in this run: stop it, the next run continues."""


def polite(pause: float, opener=None, sleep: Callable[[float], None] = time.sleep,
           clock: Callable[[], float] = time.monotonic, wait_429: float = WAIT_429) -> Callable[[str], object]:
    """fetch(url) of JSON, at most one request every `pause` s. The first 429 waits, the second raises Limited."""
    opener = opener or urllib.request.urlopen
    st = {"last": -1e18, "hits": 0}

    def fetch(url: str) -> object:
        tries = 0
        while True:
            wait = st["last"] + pause - clock()
            if wait > 0:
                sleep(wait)
            st["last"] = clock()
            req = urllib.request.Request(url, headers={"User-Agent": pit.UA, "Accept": "application/json"})
            try:
                with opener(req, timeout=60) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    if st["hits"]:
                        raise Limited(f"HTTP 429 at {urllib.parse.urlsplit(url).path}") from e
                    st["hits"] += 1
                    sleep(max(wait_429, _f((e.headers or {}).get("Retry-After")) or 0))
                    continue
                if e.code < 500 or tries >= 2:
                    raise
            except (OSError, http.client.HTTPException, json.JSONDecodeError):
                if tries >= 2:
                    raise
            tries += 1
            sleep(min(60.0, 2.0 ** tries))

    return fetch


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def folder(venue: str) -> Path:
    return pit.FREE / venue


def coin_path(venue: str, coin: str) -> Path:
    return folder(venue) / "funding" / (re.sub(r"[^A-Za-z0-9_-]", "_", coin) + ".parquet")


def _write(p: Path, write) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    write(tmp)
    os.replace(tmp, p)


def read_coin(venue: str, coin: str) -> pl.DataFrame | None:
    p = coin_path(venue, coin)
    return pl.read_parquet(p) if p.exists() else None


def store(venue: str, coin: str, new: pl.DataFrame, dry: bool = False) -> pl.DataFrame:
    """Add the hours of `new` not stored yet (first value wins) and return the coin's whole table."""
    old = read_coin(venue, coin)
    new = new.unique("ts_us", keep="first")
    if old is not None and not old.is_empty():
        new = new.join(old.select("ts_us"), on="ts_us", how="anti")
    out = (new if old is None else pl.concat([old, new], how="vertical_relaxed")).sort("ts_us")
    if not dry and new.height:
        _write(coin_path(venue, coin), out.write_parquet)
    return out


def rows(coin: str, ts_us: list[int], rate: list, price: list, now: int) -> pl.DataFrame:
    """Settlements as stored rows: the nearest hour, known at the settlement when older than LIVE_LAG_US, else now."""
    hours = [(t + pit.HOUR_US // 2) // pit.HOUR_US * pit.HOUR_US for t in ts_us]
    df = pl.DataFrame({"ts_us": hours, "funding_rate": rate, "price": price},
                      schema={"ts_us": pl.Int64, "funding_rate": pl.Float64, "price": pl.Float64})
    late = now - pl.col("ts_us") > LIVE_LAG_US
    return df.with_columns(coin=pl.lit(coin), collected_us=pl.lit(now, pl.Int64),
                           known_us=pl.when(late).then(pl.col("ts_us")).otherwise(pl.lit(now, pl.Int64)),
                           backfilled=late).select(COLS).unique("ts_us", keep="first").sort("ts_us")


def read_listings(venue: str) -> dict:
    p = folder(venue) / "listings.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def write_listings(venue: str, doc: dict, dry: bool = False) -> None:
    if not dry:
        _write(folder(venue) / "listings.json",
               lambda t: t.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8"))


def update_listing(e: dict, df: pl.DataFrame | None) -> None:
    if df is not None and not df.is_empty():
        e.update(first_ts_us=int(df["ts_us"].min()), last_ts_us=int(df["ts_us"].max()))


def base_of(name: str) -> str:
    """The coin per unit: Lighter's 1000PEPE and 1000000MOG are PEPE and MOG."""
    m = re.fullmatch(r"(?:1000000|1000)([A-Z0-9]+)", name)
    return m.group(1) if m else name


def merge(lst: dict, live: dict[str, dict]) -> dict:
    """The venue's market list into the stored listings: a market gone from the list is delisted, one back is not."""
    for c, info in live.items():
        e = lst.setdefault(c, {})
        if e.get("delisted") and not info["delisted"]:
            e.update(caught_up=False)  # listed again: Lighter goes on from its stored rows
        e.update(info)
    for c in set(lst) - set(live):
        lst[c]["delisted"] = True
    return lst


# ---------------------------------------------------------------------------
# dYdX v4
# ---------------------------------------------------------------------------

def dydx_markets(doc) -> dict[str, dict]:
    if not isinstance(doc, dict) or not isinstance(doc.get("markets"), dict):
        raise ValueError("perpetualMarkets: unexpected answer")
    out = {}
    for ticker, m in doc["markets"].items():
        coin = ticker.split("-")[0]
        out[coin] = {"symbol": ticker, "base": base_of(coin), "status": m.get("status"),
                     "delisted": m.get("status") != "ACTIVE", "step_size": _f(m.get("stepSize")),
                     "taker_fee": None, "maker_fee": None}
    return out


def _iso(ts_us: int) -> str:
    return datetime.fromtimestamp(ts_us / 1e6, pit.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _ts(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1e6)


def dydx_page(fetch, symbol: str, coin: str, before_us: int | None, now: int,
              budget: list[int]) -> tuple[pl.DataFrame, int]:
    """The page's rows and how many settlements it held (two can fall on one hour: the count decides the end)."""
    budget[0] -= 1
    url = f"{DYDX_API}/historicalFunding/{urllib.parse.quote(symbol)}?limit={DYDX_PAGE}"
    if before_us is not None:
        url += "&effectiveBeforeOrAt=" + _iso(before_us)
    page = (fetch(url) or {}).get("historicalFunding") or []
    return rows(coin, [_ts(r["effectiveAt"]) for r in page], [_f(r.get("rate")) for r in page],
                [_f(r.get("price")) for r in page], now), len(page)


def dydx_coin(fetch, coin: str, e: dict, now: int, budget: list[int], dry: bool, back: bool) -> None:
    """The newest pages down to the stored rows (a market with rows), then with `back` the pages before the oldest
    stored row until one comes back short (complete)."""
    old = read_coin("dydx", coin)
    have = old is not None and not old.is_empty()
    frames = []
    try:
        if (have or e.get("complete")) and not (e.get("delisted") and e.get("complete")):
            hi, before = int(old["ts_us"].max()) if have else None, None
            while budget[0] > 0:
                page, got = dydx_page(fetch, e["symbol"], coin, before, now, budget)
                frames.append(page)
                if got < DYDX_PAGE or page.is_empty() or (hi is not None and int(page["ts_us"].min()) <= hi):
                    break
                before = int(page["ts_us"].min()) - pit.HOUR_US // 2
        if back and not e.get("complete"):
            before = int(old["ts_us"].min()) - pit.HOUR_US // 2 if have else None
            while budget[0] > 0:
                page, got = dydx_page(fetch, e["symbol"], coin, before, now, budget)
                frames.append(page)
                if got < DYDX_PAGE or page.is_empty():
                    e["complete"] = True
                    break
                before = int(page["ts_us"].min()) - pit.HOUR_US // 2
    finally:  # the pages fetched before a failure are kept
        update_listing(e, store("dydx", coin, pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA), dry))


def run_dydx(fetch, now: int, requests: int, dry: bool = False) -> dict:
    lst = merge(read_listings("dydx"), dydx_markets(fetch(f"{DYDX_API}/perpetualMarkets")))
    budget, notes = [requests - 1], {}
    try:
        for c in sorted(lst):  # the markets with rows (or done) first, one page each (more after a long pause)
            if (lst[c].get("first_ts_us") is not None or lst[c].get("complete")) and budget[0] > 0:
                dydx_coin(fetch, c, lst[c], now, budget, dry, back=False)
        for c in sorted(lst):  # then the backfill, market by market
            if not lst[c].get("complete") and budget[0] > 0:
                dydx_coin(fetch, c, lst[c], now, budget, dry, back=True)
    except Limited as x:
        notes["dydx"] = f"rate limited ({x}), stopped for this run; the next run continues"
    finally:
        write_listings("dydx", lst, dry)
    return {"requests": requests - budget[0], "notes": notes}


# ---------------------------------------------------------------------------
# Lighter
# ---------------------------------------------------------------------------

def lighter_markets(doc) -> dict[str, dict]:
    if not isinstance(doc, dict) or not isinstance(doc.get("order_books"), list):
        raise ValueError("orderBooks: unexpected answer")
    out = {}
    for m in doc["order_books"]:
        if m.get("market_type") != "perp" or not m.get("symbol") or m.get("market_id") is None:
            continue
        created = _f(m.get("created_at"))
        out[m["symbol"]] = {"symbol": m["symbol"], "base": base_of(m["symbol"]), "market_id": int(m["market_id"]),
                            "status": m.get("status"), "delisted": m.get("status") != "active",
                            "taker_fee": _f(m.get("taker_fee")), "maker_fee": _f(m.get("maker_fee")),
                            "min_quote": _f(m.get("min_quote_amount")),
                            "created_us": int(created * 1000) if created else None}
    return out


def lighter_rate(r: dict) -> float | None:
    x = _f(r.get("rate"))
    return None if x is None else (x if r.get("direction") != "short" else -x) / 100


def lighter_coin(fetch, coin: str, e: dict, now: int, budget: list[int], dry: bool) -> None:
    """Forward from the newest stored hour or the cursor, whichever is later (else the market's creation), in
    windows of LIGHTER_WINDOW hours, until now (caught_up) or the budget is spent. The cursor is the last window's
    end, at most LIVE_LAG_US before now, so a market without rows is not read from its start again."""
    old = read_coin("lighter", coin)
    start = max(LIGHTER_START_US, (e.get("created_us") or 0) // pit.HOUR_US * pit.HOUR_US, e.get("cursor_us") or 0)
    if old is not None and not old.is_empty():
        start = max(start, int(old["ts_us"].max()))
    frames = []
    try:
        while budget[0] > 0 and start < now:
            budget[0] -= 1
            end = start + LIGHTER_WINDOW * pit.HOUR_US
            doc = fetch(f"{LIGHTER_API}/fundings?market_id={e['market_id']}&resolution=1h&start_timestamp="
                        f"{start // 1_000_000}&end_timestamp={end // 1_000_000}&count_back={LIGHTER_WINDOW}")
            page = [r for r in (doc or {}).get("fundings") or []
                    if start < int(r["timestamp"]) * 1_000_000 <= end]
            frames.append(rows(coin, [int(r["timestamp"]) * 1_000_000 for r in page],
                               [lighter_rate(r) for r in page], [None] * len(page), now))
            e["cursor_us"] = min(end, (now - LIVE_LAG_US) // pit.HOUR_US * pit.HOUR_US)
            if end >= now:
                e["caught_up"] = True
                break
            start = end
    finally:
        update_listing(e, store("lighter", coin, pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA), dry))


def run_lighter(fetch, now: int, requests: int, dry: bool = False) -> dict:
    lst = merge(read_listings("lighter"), lighter_markets(fetch(f"{LIGHTER_API}/orderBooks")))
    budget, notes = [requests - 1], {}
    try:
        for c in sorted(lst):  # the caught up markets first, one window each
            e = lst[c]
            if e.get("caught_up") and not e.get("delisted") and budget[0] > 0:
                lighter_coin(fetch, c, e, now, budget, dry)
        for c in sorted(lst):
            e = lst[c]
            if not e.get("caught_up") and e.get("market_id") is not None and budget[0] > 0:
                lighter_coin(fetch, c, e, now, budget, dry)
    except Limited as x:
        notes["lighter"] = f"rate limited ({x}), stopped for this run; the next run continues"
    finally:
        write_listings("lighter", lst, dry)
    return {"requests": requests - budget[0], "notes": notes}


RUNS = {"dydx": run_dydx, "lighter": run_lighter}


# ---------------------------------------------------------------------------
# Health and run
# ---------------------------------------------------------------------------

def done(venue: str, e: dict) -> bool:
    return bool(e.get("complete") if venue == "dydx" else e.get("caught_up") or
                (e.get("delisted") and e.get("first_ts_us") is not None))


def venue_health(venue: str, now: int) -> dict:
    lst = read_listings(venue)
    finished = [c for c, e in lst.items() if done(venue, e)]
    lasts, gp, n = [], 0, 0
    for c in finished:
        df = read_coin(venue, c)
        if df is None or df.is_empty():
            continue
        n += df.height
        if not lst[c].get("delisted"):
            lasts.append(int(df["ts_us"].max()))
            gp = max(gp, pit.gaps(df["ts_us"].to_list(), pit.HOUR_US, now))
    return {"rows": n, "last_ts_us": min(lasts) if lasts else None, "gaps": gp, "missing": [], "schema_ok": True,
            "coins": len(lst), "done": len(finished), "left": len(lst) - len(finished),
            "delisted": sum(1 for e in lst.values() if e.get("delisted")),
            "left_coins": sorted(c for c in lst if c not in finished)[:20]}


def run(venues=VENUES, dry: bool = False, fetch: dict | None = None, now: int | None = None,
        requests: dict | None = None) -> dict:
    """One run of each venue; per venue health.json. {venue: health document}."""
    now = now or pit.now_us()
    out = {}
    for v in venues:
        errors: dict[str, str] = {}
        res: dict = {}
        f = (fetch or {}).get(v) or polite(PACE[v])
        n = (requests or {}).get(v, REQUESTS[v])
        pit.step(errors, v, lambda: res.update(RUNS[v](f, now, n, dry)))
        h = venue_health(v, now)
        doc = pit.write_health(v, {"funding": h}, errors, dry=True, notes=res.get("notes") or None)
        doc["requests"] = res.get("requests")
        if not dry:
            _write(folder(v) / "health.json",
                   lambda t: t.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8"))
        print(f"  {v}: {h['done']} of {h['coins']} markets done, {h['left']} left, {h['rows']} rows, "
              f"{res.get('requests')} requests" + (f", {res['notes'][v]}" if res.get("notes") else ""), flush=True)
        out[v] = doc
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--venue", choices=VENUES, help="one venue only (default both)")
    ap.add_argument("--requests", type=int, help="requests a run and venue (default dYdX 300, Lighter 200)")
    ap.add_argument("--backfill", action="store_true", help="the one-time backfill: no budget, until done")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    venues = (a.venue,) if a.venue else VENUES
    n = BACKFILL_REQUESTS if a.backfill else a.requests
    print(f"dex_funding -> {pit.FREE}/<venue>", flush=True)
    docs = run(venues, a.dry_run, requests={v: n for v in venues} if n else None)
    return pit.exit_code({v: d["errors"][v] for v, d in docs.items() if d["errors"]}, len(venues))


if __name__ == "__main__":
    sys.exit(main())
