"""Deribit implied volatility, hourly: BTC and ETH DVOL, ATM IV and 25-delta skew at 7, 30 and 90
days, put/call open interest; every BTC, ETH and SOL expiry up to 3 days ahead
(results/hip4_inputs_prereg.md). Data only, point in time (lab.collect.pit).

Deribit's public API, no key. Two kinds of request:
  public/get_volatility_index_data   DVOL hourly candles (1000 a request, paged backwards through
                                     its continuation); history from 2021-03-24, backfilled once
  public/get_book_summary_by_currency  today's book of every option (mark IV, underlying, open
                                     interest): ATM IV and the 25-delta risk reversal per expiry,
                                     interpolated in days to 7, 30 and 90 (lab.collect.flow's
                                     skew_row), and the open interest of puts and calls. The same
                                     answer gives the short expiries; SOL's options are in the book
                                     of currency=USDC, one request more, for `short` only
Public requests are limited by credits (about 20 a second without a key); we send at most one
every 0.3 s and about 5 a run.

Tables under $PYTHIA_FREE/deribit (with ts_us, collected_us, known_us, backfilled):
  dvol      ts_us (hour open), currency, open, high, low, close; known at the hour's close (backfill)
  surface   ts_us (the snapshot), currency, atm_7, atm_30, atm_90, rr25_7, rr25_30, rr25_90
            (IV as a fraction, call minus put), days_7, days_30, days_90 (the days actually used,
            the nearest expiry when a target is outside), oi_call, oi_put (coins), pc_oi, n_options.
            Deribit serves no history of these without a key: live only, from the first run.
  short     one row per currency, listed expiry up to 72 hours ahead and hour (slot_us; the first run of an
            hour stays), ts_us as in surface: SHORT, described at short_rows. Deribit's daily options end at
            08:00 UTC, Hyperliquid's daily binaries (lab.collect.hip4) at 06:00: the hours left to both are
            there, the volatility between them is a study's to work out. Its failure is an error in
            health.json, never a failed job, and comes after surface is stored.

    python -m lab.collect.deribit_vol [--dry-run]
"""

from __future__ import annotations

import argparse
import math
import sys
import urllib.parse
from datetime import datetime

import numpy as np
import polars as pl

from . import pit
from .flow import bs_delta, parse_instrument, skew_row

SOURCE = "deribit"
API = "https://www.deribit.com/api/v2/public"
CURRENCIES = ("BTC", "ETH")
DVOL_START_MS = 1616544000000  # 2021-03-24, the first DVOL candle
TENORS = (7, 30, 90)
LIVE_LAG_US = 2 * pit.HOUR_US  # a candle stored later than this after its close counts as backfilled
DVOL_COLS = ["currency", "open", "high", "low", "close"]
SURFACE_COLS = ["currency"] + [f"{k}_{d}" for k in ("atm", "rr25", "days") for d in TENORS] + \
    ["oi_call", "oi_put", "pc_oi", "n_options"]
SHORT_US = 3 * pit.DAY_US
HIP4_BEFORE_US = 2 * pit.HOUR_US  # Hyperliquid's daily binaries settle at 06:00 UTC, Deribit's daily options at 08:00
DELTA_OFF = 0.10                  # a 25-delta option is at most this far from 0.25
YEAR_US = 365 * pit.DAY_US
SHORT = {"slot_us": pl.Int64, "currency": pl.Utf8, "quote_us": pl.Int64, "expiry_us": pl.Int64, "hours_left": pl.Float64,
         "hip4_us": pl.Int64, "hip4_hours_left": pl.Float64, "forward": pl.Float64, "atm_iv": pl.Float64,
         "strike_lo": pl.Float64, "iv_lo": pl.Float64, "strike_hi": pl.Float64, "iv_hi": pl.Float64, "rr25": pl.Float64,
         "call25_iv": pl.Float64, "call25_strike": pl.Float64, "put25_iv": pl.Float64, "put25_strike": pl.Float64,
         "n_options": pl.Int64, "n_quoted": pl.Int64, "bid_iv": pl.Float64, "ask_iv": pl.Float64,
         "quote_strike": pl.Float64, "quote_kind": pl.Utf8}


def dvol(fetch: pit.Fetch, currency: str, start_ms: int, now: int) -> pl.DataFrame:
    """Closed hourly DVOL candles from start_ms, stamped: backfilled when stored more than 2 h after the close."""
    end_ms = now // 1000
    rows: list[list] = []
    while end_ms > start_ms:
        q = urllib.parse.urlencode({"currency": currency, "start_timestamp": start_ms, "end_timestamp": end_ms,
                                    "resolution": 3600})
        res = (fetch(f"{API}/get_volatility_index_data?{q}") or {}).get("result") or {}
        data = res.get("data") or []
        rows.extend(data)
        nxt = res.get("continuation")
        if not data or not nxt or int(nxt) >= end_ms:
            break
        end_ms = int(nxt)
    df = pl.DataFrame({"ts_us": [int(r[0]) * 1000 for r in rows], "open": [float(r[1]) for r in rows],
                       "high": [float(r[2]) for r in rows], "low": [float(r[3]) for r in rows],
                       "close": [float(r[4]) for r in rows]},
                      schema={"ts_us": pl.Int64, "open": pl.Float64, "high": pl.Float64, "low": pl.Float64,
                              "close": pl.Float64})
    df = df.filter(pl.col("ts_us") + pit.HOUR_US <= now).unique("ts_us", keep="last").sort("ts_us") \
        .with_columns(currency=pl.lit(currency))
    close = pl.col("ts_us") + pit.HOUR_US
    late = now - close > LIVE_LAG_US
    return df.with_columns(collected_us=pl.lit(now, pl.Int64),
                           known_us=pl.when(late).then(close).otherwise(pl.lit(now, pl.Int64)),
                           backfilled=late).select(["ts_us"] + DVOL_COLS + pit.PIT[1:])


def surface_row(snap: list[dict], now: datetime, currency: str) -> dict | None:
    """ATM IV and 25-delta risk reversal at 7, 30 and 90 days, and the open interest of calls and puts."""
    if not snap:
        return None
    out: dict = {"currency": currency, "n_options": len(snap)}
    for d in TENORS:
        r = skew_row(snap, now, currency, float(d))
        out[f"atm_{d}"] = r["atm_iv"] if r else None
        out[f"rr25_{d}"] = r["rr25"] if r else None
        out[f"days_{d}"] = r["days"] if r else None
    oi = {"C": 0.0, "P": 0.0}
    for o in snap:
        p = parse_instrument(o.get("instrument_name", ""))
        if p is not None and o.get("open_interest") is not None:
            oi[p[2]] = oi.get(p[2], 0.0) + float(o["open_interest"])
    out["oi_call"], out["oi_put"] = oi["C"], oi["P"]
    out["pc_oi"] = oi["P"] / oi["C"] if oi["C"] > 0 else None
    return out


def implied(price: float, fwd: float, strike: float, t_years: float, kind: str) -> float | None:
    """The Black-76 volatility (rate 0) of a price in the strike's currency, None when no volatility gives it."""
    from scipy.optimize import brentq
    from scipy.stats import norm

    def off(iv: float) -> float:
        s = iv * math.sqrt(t_years)
        d1 = math.log(fwd / strike) / s + s / 2
        call = fwd * norm.cdf(d1) - strike * norm.cdf(d1 - s)
        return float(call if kind == "C" else call - fwd + strike) - price
    lo, hi = 0.01, 20.0
    return float(brentq(off, lo, hi)) if off(lo) < 0 < off(hi) else None


def short_rows(snap: list[dict], now: int, currency: str, coin_priced: bool = True) -> list[dict]:
    """One row per expiry up to 72 hours ahead: its forward (the options' median), the mark volatility at the forward
    (straight between the strikes below and above it, both stored), the 25-delta call and put (none further off than
    DELTA_OFF), how many options are listed and have both a bid and an ask, and the bid and ask volatility of the one
    nearest the money that has both, worked out of its prices (`coin_priced`: quoted in the coin, else in dollars)."""
    per: dict[int, list[dict]] = {}
    for o in snap:
        p = parse_instrument(o.get("instrument_name", ""))
        if p is not None and p[1] > 0 and 0 < (exp := int(p[0].timestamp()) * 1_000_000) - now <= SHORT_US:
            per.setdefault(exp, []).append({"k": p[1], "kind": p[2], "f": float(o.get("underlying_price") or 0),
                                            "iv": float(o.get("mark_iv") or 0) / 100, "bid": float(o.get("bid_price") or 0),
                                            "ask": float(o.get("ask_price") or 0),
                                            "at": int(o.get("creation_timestamp") or 0) * 1000})
    out = []
    for exp, listed in sorted(per.items()):
        venue = max(o["at"] for o in listed)
        at = venue or now
        t = (exp - at) / YEAR_US
        opts = [o for o in listed if o["f"] > 0]
        if t <= 0 or not opts:
            continue
        fwd = float(np.median([o["f"] for o in opts]))
        row = dict.fromkeys(SHORT) | {
            "slot_us": now - now % pit.HOUR_US, "currency": currency, "quote_us": venue or None,
            "expiry_us": exp, "hours_left": (exp - at) / pit.HOUR_US, "hip4_us": exp - HIP4_BEFORE_US,
            "hip4_hours_left": (exp - HIP4_BEFORE_US - at) / pit.HOUR_US, "forward": fwd, "n_options": len(listed)}
        ivs = {o["k"]: o["iv"] for o in opts if o["iv"] > 0}                    # call and put of a strike share it
        lo, hi = max((k for k in ivs if k <= fwd), default=None), min((k for k in ivs if k >= fwd), default=None)
        if lo is not None:
            row |= {"strike_lo": lo, "iv_lo": ivs[lo], "atm_iv": ivs[lo]}
        if hi is not None:
            row |= {"strike_hi": hi, "iv_hi": ivs[hi], "atm_iv": ivs[hi]}
        if lo is not None and hi is not None and lo < hi:
            row["atm_iv"] = ivs[lo] + (fwd - lo) / (hi - lo) * (ivs[hi] - ivs[lo])
        for kind, name in (("C", "call25"), ("P", "put25")):
            off = [(abs(abs(bs_delta(o["f"], o["k"], o["iv"], t, kind)) - 0.25), o["k"], o["iv"]) for o in opts
                   if o["kind"] == kind and o["iv"] > 0]
            if off and min(off)[0] <= DELTA_OFF:
                _, row[f"{name}_strike"], row[f"{name}_iv"] = min(off)
        if row["call25_iv"] is not None and row["put25_iv"] is not None:
            row["rr25"] = row["call25_iv"] - row["put25_iv"]
        both = [o for o in opts if o["bid"] > 0 and o["ask"] > 0]
        row["n_quoted"] = len(both)
        for o in sorted(both, key=lambda o: (abs(math.log(o["k"] / fwd)), (o["kind"] == "C") != (o["k"] >= fwd))):
            usd = o["f"] if coin_priced else 1.0
            bid, ask = (implied(o[s] * usd, o["f"], o["k"], t, o["kind"]) for s in ("bid", "ask"))
            if bid is not None and ask is not None:
                row |= {"bid_iv": bid, "ask_iv": ask, "quote_strike": o["k"], "quote_kind": o["kind"]}
                break
        out.append(row)
    return out


def snapshot(fetch: pit.Fetch, currency: str) -> list[dict]:
    q = urllib.parse.urlencode({"currency": currency, "kind": "option"})
    return (fetch(f"{API}/get_book_summary_by_currency?{q}") or {}).get("result") or []


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(0.3)
    now = now or pit.now_us()
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    snaps: dict[str, list[dict]] = {}

    def do_dvol() -> None:
        frames = []
        for cur in CURRENCIES:
            last = pit.last_ts(SOURCE, "dvol", "currency", cur)
            start = DVOL_START_MS if last is None else (last - 3 * pit.HOUR_US) // 1000
            frames.append(dvol(fetch, cur, start, now))
        pit.append(SOURCE, "dvol", pl.concat(frames), ["currency", "ts_us"], dry)

    def do_surface() -> None:
        t = datetime.fromtimestamp(now / 1e6, pit.UTC)
        for cur in CURRENCIES:
            snaps[cur] = snapshot(fetch, cur)
        rows = [r for cur in CURRENCIES if (r := surface_row(snaps[cur], t, cur))]
        if not rows:
            raise RuntimeError("no option snapshot")
        df = pl.DataFrame(rows, schema={c: (pl.Utf8 if c == "currency" else pl.Int64 if c == "n_options"
                                            else pl.Float64) for c in SURFACE_COLS})
        df = pit.stamp(df.with_columns(ts_us=pl.lit(now, pl.Int64)), now)
        pit.append(SOURCE, "surface", df.select(["ts_us"] + SURFACE_COLS + pit.PIT[1:]), ["currency", "ts_us"], dry)

    def do_sol() -> None:
        snaps["SOL"] = [o for o in snapshot(fetch, "USDC") if str(o.get("instrument_name")).startswith("SOL_USDC-")]

    def do_short() -> None:
        rows = []
        for cur, snap in snaps.items():
            got = short_rows(snap, now, cur, coin_priced=cur in CURRENCIES)
            rows += got
            if not got:
                notes[f"short {cur}"] = "no expiry up to 3 days ahead in the answer"
        if rows:
            df = pl.DataFrame(rows, schema=SHORT).with_columns(ts_us=pl.lit(now, pl.Int64))
            df = pit.stamp(df, now, pl.max_horizontal(pl.lit(now, pl.Int64), "quote_us"))
            pit.append(SOURCE, "short", df.select(["ts_us", *SHORT, *pit.PIT[1:]]), ["slot_us", "currency", "expiry_us"], dry)

    pit.step(errors, "dvol", do_dvol)
    pit.step(errors, "surface", do_surface)
    pit.step(errors, "short SOL", do_sol)
    pit.step(errors, "short", do_short)
    tables = {"dvol": pit.table_health(SOURCE, "dvol", DVOL_COLS, pit.HOUR_US, now, by="currency"),
              "surface": pit.table_health(SOURCE, "surface", SURFACE_COLS, pit.HOUR_US, now, by="currency"),
              "short": pit.table_health(SOURCE, "short", list(SHORT), pit.HOUR_US, now, by="currency")}
    return pit.write_health(SOURCE, tables, errors, dry, notes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"deribit vol -> {pit.FREE / SOURCE}", flush=True)
    errors = run(a.dry_run)["errors"]
    return pit.exit_code({k: v for k, v in errors.items() if not k.startswith("short")}, 2)   # short: red, not failed


if __name__ == "__main__":
    sys.exit(main())
