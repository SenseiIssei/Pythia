"""Yesterday's daily bar of every USD-M perp from Binance's public futures API, and whether it equals the archive's.

    python -m lab.collect.um_daily_rest              one run: the bars, health.json, the parity report
    python -m lab.collect.um_daily_rest report       the parity report only (reports/um_daily_rest/latest.md)
    python -m lab.collect.um_daily_rest holes        the days the archive lacks, asked again (job um-perp-holes)
    python -m lab.collect.um_daily_rest --dry-run    read the bars, write nothing (with holes too)

results/perps_bars_rest_prereg.md. The daily archive of day d reaches hist/binance_um/klines_1d with the backfill of
d+2 (03:30 UTC), so the perps books decide on bars two days old. The API has the bar right after midnight. Data only:
no key, no order; no book, bot or engine reads these bars (the filled days below apart).

A run (job um-daily-rest, 00:15 UTC; 02:15 asks only for the perps that still lack a bar): the server's time, every
perpetual with status TRADING (exchangeInfo; its own serverTime can be a cached one, many minutes old), then the last
4 daily klines per symbol. Stored are the last DAYS closed days only: an open bar never (its close at least SETTLE_US
before the request, by the earlier of the server's and the local clock), nor older ones (the API answers a ticker that
is gone, MATICUSDT, with its last bars of 2024). Polite: one request every PACE_S at weight 1 (240 of the 2,400 weight
a minute an IP has); a 429 waits Retry-After, the third one stops the run, a 418 or 403 stops it at once, and so does
the run's limit RUN_MAX_S. What was read until then is stored; the next run asks for the rest.

Under $PYTHIA_FREE/um_daily_rest/ (lab.collect.pit, the first value seen stays):
  klines_1d.parquet   ts_us (the day), symbol, the columns of hist/binance_um/klines_1d, collected_us and known_us
                      (when the answer was in), backfilled (read later than ON_TIME_US after the day's end)
  runs.parquet        one row a run: ts_us (the newest closed day), trading (perps in the list), expected (those
                      listed before that day ended), have (those with the day's bar)
  health.json         the feeds row um-daily-rest: red when have is under MIN_SHARE of expected

The parity report compares each stored symbol day with the archive's once it is there, under the symbol's own ticker
(a renamed perp is two symbols), and shows the decision day each book used and the one these bars would have allowed.

The hole mode (results/perp_bar_holes_prereg.md, right after the backfill): of the HOLE_DAYS days up to today - LAG_D,
the days on which under HOLE_SHARE of the previous day's perps have a bar in hist/, and single days missing between a
perp's first and last bar. Only those are asked for, paced as above; a morning without a hole sends no request. An
answer without the day is final and named, no bar is guessed. Beside the tables above, never in hist/:
  holes_1d.parquet          the filled bars, the columns of klines_1d.parquet, backfilled always true
  holes_unanswered.parquet  the symbol days the API has no bar of, and what it said
  holes_parity.parquet      days hist/ does hold, asked the same way once: PARITY_PERPS perps on HOLE_PARITY_DAYS
  holes/latest.json         what the last run found (the report's section); holes/health.json, the feeds row
                            um-perp-holes: red when a symbol day that ended over OPEN_MAX_US ago is still open
perp_bars_filled() gives hist/'s bars plus the filled ones: the perps panels read it since 2026-12-29
(results/perp_bars_switch_prereg.md; xs_daily.perp_daily and picks_ls.perp_panel), the Upbit readers do not.
"""

from __future__ import annotations

import csv
import hashlib
import http.client
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Callable

import polars as pl

from .. import report
from ..data import ROOT
from . import pit

SOURCE = "um_daily_rest"
FAPI = "https://fapi.binance.com/fapi/v1"
DAY_US = pit.DAY_US
MIN_US = 60_000_000
DAYS = 3                      # closed days a run reads
SETTLE_US = 10 * MIN_US       # a bar counts as closed this long after its close
ON_TIME_US = 4 * pit.HOUR_US  # read by 04:00 UTC of the next day: before the first perps book (04:45)
PACE_S = 0.25
WAIT_429_S, WAIT_MAX_S = 30.0, 600.0
HITS_429 = 3
RUN_MAX_S = 40 * 60
MIN_SHARE = 0.98
TOL = 1e-9                    # relative, of the larger of the two values
PARITY_SHARE = 0.999
PARITY_DAYS = 7
WINDOW_D = 35                 # days the report compares
RUNS_SHOWN = 14
LIST_MAX = 200                # differences in the report's text; differences.csv has all
BARS = ["open_time_us", "close_time_us", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume",
        "taker_buy_quote_volume", "trades"]
COMPARED = ["open", "high", "low", "close", "quote_volume", "taker_buy_volume"]
INTS = {"open_time_us", "close_time_us", "trades"}
SCHEMA = {"ts_us": pl.Int64, "symbol": pl.Utf8, **{c: pl.Int64 if c in INTS else pl.Float64 for c in BARS},
          "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}
RUN_SCHEMA = {"ts_us": pl.Int64, "trading": pl.Int64, "expected": pl.Int64, "have": pl.Int64,
              "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}
HOLE_DAYS, LAG_D = 90, 2       # the days judged end LAG_D days back: the archive of day d is due in the backfill of d+2
LEAD_D = 7                    # days read before them, for the first one's previous day
HOLE_SHARE = 0.9
OPEN_MAX_US = 3 * DAY_US      # red when a day that ended longer ago is still open
HOLES = f"{SOURCE}/holes"
HOLE_PARITY_DAYS = tuple(pit.us_of(d) for d in (date(2026, 10, 27), date(2026, 10, 30), date(2026, 11, 30)))
PARITY_PERPS = 50
NO_SYMBOL = -1121             # the API's code for a symbol it does not know
NONE_SCHEMA = {"ts_us": pl.Int64, "symbol": pl.Utf8, "answer": pl.Utf8, "collected_us": pl.Int64, "known_us": pl.Int64,
               "backfilled": pl.Boolean}
SCHEMAS = {"klines_1d": SCHEMA, "holes_1d": SCHEMA, "holes_parity": SCHEMA, "holes_unanswered": NONE_SCHEMA,
           "runs": RUN_SCHEMA}
# Where each perps book stores the day it decided on. m4_ls stores none.
SIGNAL_BOOKS = ("m4_perps", "funding_carry", "perps_neutral")     # signals/<book>/<run day>.json: as_of_ms
ORDER_BOOKS = ("m4_hl_small", "m4_hl_5x5")                        # paper/<book>/orders/<run day>.json: decision_day
ORDER_RUN_US = 6 * pit.HOUR_US                                    # their runs, 06:00 and 06:15 UTC


class Stopped(Exception):
    """The run ends here (rate limit, ban or its time is up); the next run continues."""


def day_str(ts_us: int) -> str:
    return pit.day_of(ts_us).isoformat()


# ---------------------------------------------------------------- the API

class Api:
    """GET of the public futures API: one request every PACE_S, 429 and 418 as above, 5xx and network errors tried 3
    times."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time):
        self.opener, self.sleep, self.clock = opener or urllib.request.urlopen, sleep, clock
        self.last, self.hits, self.calls = -1e18, 0, 0
        self.end = clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def get(self, path: str, **params) -> object:
        url = f"{FAPI}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        tries = 0
        while True:
            self._wait(max(0.0, self.last + PACE_S - self.clock()))
            self.last = self.clock()
            self.calls += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": pit.UA, "Accept": "application/json"})
                with self.opener(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (403, 418):
                    raise Stopped(f"HTTP {e.code} from Binance (blocked for now)") from e
                if e.code == 429:
                    self.hits += 1
                    wait = max(WAIT_429_S, _seconds((e.headers or {}).get("Retry-After")))
                    if self.hits >= HITS_429 or wait > WAIT_MAX_S:
                        raise Stopped(f"HTTP 429 from Binance (its rate limit), number {self.hits}, "
                                      f"wait {wait:.0f} s") from e
                    self._wait(wait)
                    continue
                if e.code < 500 or tries >= 2:
                    raise
            except (OSError, http.client.HTTPException, json.JSONDecodeError):
                if tries >= 2:
                    raise
            tries += 1
            self._wait(2.0 ** tries)


def _seconds(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def perps(info: dict) -> dict[str, int]:
    """{symbol: listed since (us)} of the perpetuals trading now, of every contract type (TRADIFI_PERPETUAL too) and
    quote coin; dated futures and contracts in settlement are left out. Those quoted in USDT first."""
    rows = [s for s in info["symbols"] if s.get("status") == "TRADING"
            and str(s.get("contractType") or "").endswith("PERPETUAL")]
    rows.sort(key=lambda s: (s.get("quoteAsset") != "USDT", s["symbol"]))
    return {s["symbol"]: int(s.get("onboardDate") or 0) * 1000 for s in rows}


def newest_closed(now_us: int) -> int:
    """The newest day whose bar counts as closed."""
    return ((now_us - SETTLE_US) // DAY_US - 1) * DAY_US


def closed_bars(answer: object, t_us: int) -> list[dict]:
    """The bars of a klines answer that are closed at t_us and among the last DAYS closed days."""
    if not isinstance(answer, list):
        raise ValueError(f"not a list of klines: {str(answer)[:80]}")
    last, out = newest_closed(t_us), []
    for k in answer:
        o, c = int(k[0]) * 1000, int(k[6]) * 1000
        if c + SETTLE_US > t_us or not last - (DAYS - 1) * DAY_US <= o <= last:
            continue
        out.append(bar(k))
    return out


def bar(k: list) -> dict:
    """One kline of the API as hist/'s columns."""
    o, c = int(k[0]) * 1000, int(k[6]) * 1000
    if o % DAY_US or c != o + DAY_US - 1000:
        raise ValueError(f"not a daily bar: {k[0]} to {k[6]}")
    return {"ts_us": o, "open_time_us": o, "close_time_us": c, "open": float(k[1]), "high": float(k[2]),
            "low": float(k[3]), "close": float(k[4]), "volume": float(k[5]), "quote_volume": float(k[7]),
            "trades": int(k[8]), "taker_buy_volume": float(k[9]), "taker_buy_quote_volume": float(k[10])}


# ---------------------------------------------------------------- one run

def stored(table: str = "klines_1d") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=SCHEMAS[table]) if df is None else df


def share(have: int, expected: int) -> float:
    return have / expected if expected else 0.0


def good_days(runs: pl.DataFrame) -> dict[int, int]:
    """{day: when its bars were there for MIN_SHARE of the perps (the first such run's end)}."""
    out: dict[int, int] = {}
    for r in runs.sort("collected_us").iter_rows(named=True):
        if share(r["have"], r["expected"]) >= MIN_SHARE:
            out.setdefault(r["ts_us"], r["collected_us"])
    return out


def collect(api: Api, errors: dict[str, str], notes: dict[str, str], dry: bool = False) -> None:
    """The bars still missing of the last DAYS closed days, and the run's row."""
    def now() -> int:
        return int(api.clock() * 1e6)

    server = int(api.get("time")["serverTime"]) * 1000
    ahead = max(0, now() - server)                   # a local clock ahead of the server's would call an open bar closed
    listed = perps(api.get("exchangeInfo"))
    if not listed:
        raise ValueError("no trading perp in exchangeInfo")
    last = newest_closed(now() - ahead)
    old = stored().filter(pl.col("ts_us") > last - DAYS * DAY_US)
    have = set(zip(old["symbol"].to_list(), old["ts_us"].to_list()))
    days = [last - k * DAY_US for k in range(DAYS)]
    todo = [s for s, since in listed.items() if any(since < d + DAY_US and (s, d) not in have for d in days)]
    rows, failed = [], {}
    for s in todo:
        t = now() - ahead
        try:
            bars = closed_bars(api.get("klines", symbol=s, interval="1d", limit=DAYS + 1), t)
        except Stopped as e:
            notes["stopped"] = f"{e}; {len(todo) - todo.index(s)} of {len(todo)} perps not asked"
            break
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as e:
            failed[s] = f"{type(e).__name__}: {e}"[:120]
            continue
        got = now()
        rows += [{**b, "symbol": s, "collected_us": got, "known_us": got,
                  "backfilled": got > b["ts_us"] + DAY_US + ON_TIME_US} for b in bars]
    if failed:
        notes["failed"] = f"{len(failed)} perps, " + "; ".join(f"{s} {e}" for s, e in list(failed.items())[:5])
    pit.append(SOURCE, "klines_1d", pl.DataFrame(rows, schema=SCHEMA), ["symbol", "ts_us"], dry)
    have |= {(r["symbol"], r["ts_us"]) for r in rows}
    exp = [s for s, since in listed.items() if since < last + DAY_US]
    lack = [s for s in exp if (s, last) not in have]
    end = now()
    run = {"ts_us": last, "trading": len(listed), "expected": len(exp), "have": len(exp) - len(lack),
           "collected_us": end, "known_us": end, "backfilled": False}
    pit.append(SOURCE, "runs", pl.DataFrame([run], schema=RUN_SCHEMA), ["ts_us", "collected_us"], dry)
    print(f"  {day_str(last)}: {run['have']} of {run['expected']} perps, {len(todo)} asked, {api.calls} requests")
    if share(run["have"], run["expected"]) < MIN_SHARE:
        why = f"; {notes['stopped']}" if "stopped" in notes else ""
        errors["bars"] = (f"{day_str(last)} {run['have']} of {run['expected']} perps (under {MIN_SHARE * 100:.0f} %)"
                          f"{why}, missing {', '.join(lack[:5])}")
    elif lack:
        notes["missing"] = f"{day_str(last)} without {', '.join(lack[:20])}"


def health(errors: dict[str, str], notes: dict[str, str], now_us: int, dry: bool = False) -> dict:
    """health.json: the newest day with MIN_SHARE of the perps, and the days of the last 7 that never reached it."""
    h = pit.table_health(SOURCE, "klines_1d", ["symbol", *BARS], DAY_US, now_us)
    good = sorted(good_days(stored("runs")))
    h.update(last_ts_us=good[-1] if good else None, gaps=pit.gaps(good, DAY_US, now_us))
    return pit.write_health(SOURCE, {"klines_1d": h}, errors, dry, notes)


# ---------------------------------------------------------------- parity with the archive

def archive(days: list[int]) -> pl.DataFrame:
    """The archive's bars of these days: hist/binance_um/klines_1d/symbol=<S>/<day>.parquet, else the month's file."""
    names = [day_str(d) for d in days]
    parts = []
    for folder in sorted((ROOT / "hist" / "binance_um" / "klines_1d").glob("symbol=*")):
        files = {folder / f"{n}.parquet" for n in names} | {folder / f"{n[:7]}.parquet" for n in names}
        for f in sorted(p for p in files if p.exists()):
            parts.append(pl.read_parquet(f, columns=["open_time_us", *COMPARED, "trades"])
                         .with_columns(symbol=pl.lit(folder.name[7:])))
    if not parts:
        return pl.DataFrame(schema={"symbol": pl.Utf8, "open_time_us": pl.Int64, "trades": pl.Int64,
                                    **{c: pl.Float64 for c in COMPARED}})
    return (pl.concat(parts, how="vertical_relaxed").filter(pl.col("open_time_us").is_in(days))
            .unique(["symbol", "open_time_us"], keep="first"))


def parity(rest: pl.DataFrame, runs: pl.DataFrame, arch: pl.DataFrame) -> dict:
    """The comparison per symbol day: {days, compared, equal, share, verdict, differences, late_*, not_in_archive}.
    `days` has one row per day the archive holds; the verdict counts what was read on time."""
    on_time = {r["ts_us"] for r in runs.iter_rows(named=True) if r["collected_us"] <= r["ts_us"] + DAY_US + ON_TIME_US}
    days = sorted(set(arch["open_time_us"].to_list()))
    a = arch.select("symbol", ts_us="open_time_us", a_trades="trades", **{f"a_{c}": c for c in COMPARED})
    j = (rest.select("symbol", "ts_us", "backfilled", *COMPARED).filter(pl.col("ts_us").is_in(days))
         .join(a, on=["symbol", "ts_us"], how="full", coalesce=True).sort("ts_us", "symbol"))
    diffs, table = [], {d: dict.fromkeys(("compared", "equal", "late", "late_equal", "dead", "not_in_archive"), 0)
                        for d in days}
    foreign = set()
    for r in j.iter_rows(named=True):
        t = table[r["ts_us"]]
        if r["a_trades"] is None:                                     # the archive does not hold this perp's day
            t["not_in_archive"] += 1
            foreign.add(r["symbol"])
            continue
        if r["backfilled"] is None:                                   # the collector has no bar
            if not r["a_trades"]:
                t["dead"] += 1
                continue
            late = r["ts_us"] not in on_time
            bad = [{"field": "no REST bar", "rest": None, "archive": r["a_close"], "rel": None}]
        else:
            late, bad = r["backfilled"], []
            for c in COMPARED:
                x, y = r[c], r[f"a_{c}"]
                if x is None or y is None or not abs(x - y) <= TOL * max(abs(x), abs(y)):
                    rel = None if x is None or y is None else abs(x - y) / max(abs(x), abs(y))
                    bad.append({"field": c, "rest": x, "archive": y, "rel": rel})
        t["late" if late else "compared"] += 1
        t["late_equal" if late else "equal"] += not bad
        diffs += [{"day": day_str(r["ts_us"]), "symbol": r["symbol"], "on_time": not late, **b} for b in bad]
    n, eq = sum(t["compared"] for t in table.values()), sum(t["equal"] for t in table.values())
    full = sum(t["compared"] > 0 for t in table.values())
    verdict = "not yet" if full < PARITY_DAYS else "equal" if eq >= PARITY_SHARE * n else "not equal"
    return {"verdict": verdict, "days_on_time": full, "compared": n, "equal": eq, "share": eq / n if n else None,
            "late": sum(t["late"] for t in table.values()), "late_equal": sum(t["late_equal"] for t in table.values()),
            "not_in_archive": sorted(foreign), "days": [{"day": day_str(d), **t} for d, t in table.items()],
            "differences": diffs}


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def decisions(runs: pl.DataFrame, now_us: int) -> list[dict]:
    """Per book and run day of the last RUNS_SHOWN days: the decision day it stored, and the newest day these bars
    held before that run for MIN_SHARE of the perps (None while the collector had none)."""
    good, out = good_days(runs), []
    for k in range(RUNS_SHOWN):
        day = (now_us // DAY_US - k) * DAY_US
        for b in SIGNAL_BOOKS + ORDER_BOOKS:
            if b in SIGNAL_BOOKS:
                d = _json(ROOT / "signals" / b / f"{day_str(day)}.json")
                if not d.get("as_of_ms") or not d.get("generated_ms"):
                    continue
                used, at = d["as_of_ms"] * 1000 // DAY_US * DAY_US, d["generated_ms"] * 1000
            else:
                d = _json(ROOT / "paper" / b / "orders" / f"{day_str(day)}.json")
                if not d.get("decision_day"):
                    continue
                used, at = pit.us_of(date.fromisoformat(d["decision_day"])), day + ORDER_RUN_US
            could = max((g for g, known in good.items() if known <= at), default=None)
            out.append({"run": day_str(day), "book": b, "used": day_str(used), "age_d": (day - used) // DAY_US,
                        "could": None if could is None else day_str(could),
                        "could_age_d": None if could is None else (day - could) // DAY_US})
    return out


# ---------------------------------------------------------------- the holes in hist/

def hist_bars(first_us: int, last_us: int) -> tuple[pl.DataFrame, set[str]]:
    """(symbol, ts_us, traded) of every bar hist/ holds from first_us to last_us, and the perps with an older file."""
    base = ROOT / "hist" / "binance_um" / "klines_1d"
    if not base.is_dir():
        raise FileNotFoundError("no hist/binance_um/klines_1d")
    lo, hi = day_str(first_us)[:7], day_str(last_us)[:7]
    files, old = [], set()
    for folder in base.glob("symbol=*"):
        for f in folder.glob("*.parquet"):
            if f.stem[:7] < lo:
                old.add(folder.name[7:])
            elif f.stem[:7] <= hi:
                files.append((folder.name[7:], f))

    def one(x: tuple[str, Path]) -> pl.DataFrame:
        return pl.read_parquet(x[1], columns=["open_time_us", "trades"]).select(
            symbol=pl.lit(x[0]), ts_us=pl.col("open_time_us").cast(pl.Int64), traded=pl.col("trades") > 0)

    with ThreadPoolExecutor(4) as ex:
        parts = list(ex.map(one, files))
    if not parts:
        raise FileNotFoundError(f"no bar in hist/binance_um/klines_1d from {day_str(first_us)} to {day_str(last_us)}")
    return pl.concat(parts).filter(pl.col("ts_us").is_between(first_us, last_us)).unique(["symbol", "ts_us"]), old


def find_holes(bars: pl.DataFrame, old: set[str], first_us: int, last_us: int) -> tuple[dict[int, dict], dict]:
    """The hole days {day: {"base": the previous day that is none, "had": its perps, "traded": those with a trade on
    it, "have": the day's perps}} and what to look for {(symbol, day): "day", "single" or "new"}; "new" are perps whose
    first bar comes after the hole, up to the next day that is none. bars reach back before first_us."""
    on: dict[int, set[str]] = {}
    traded: dict[int, set[str]] = {}
    for s, d, t in bars.iter_rows():
        on.setdefault(d, set()).add(s)
        if t:
            traded.setdefault(d, set()).add(s)
    holes, full = {}, []
    for d in range(min(on), last_us + 1, DAY_US):
        have = on.get(d, set())
        if full and len(have & on[full[-1]]) < HOLE_SHARE * len(on[full[-1]]):
            b = full[-1]
            holes[d] = {"base": b, "had": on[b], "traded": traded.get(b, set()), "have": have}
        else:
            full.append(d)
    want: dict[tuple[str, int], str] = {}
    ends = bars.group_by("symbol").agg(a=pl.col("ts_us").min(), b=pl.col("ts_us").max())
    for s, a, b in ends.iter_rows():
        for d in range(first_us, last_us + 1, DAY_US):
            if s in on.get(d, ()):
                continue
            inside = (a < d or s in old) and d < b
            if d not in holes:
                if inside:
                    want[s, d] = "single"
            elif inside or s in holes[d]["had"]:
                want[s, d] = "day"
            elif d < a <= next((x for x in full if x > d), 0):
                want[s, d] = "new"
    return {d: h for d, h in holes.items() if d >= first_us}, want


def states(holes: dict[int, dict], want: dict, filled: set, none: set) -> dict[tuple[str, int], str]:
    """{(symbol, day): "filled", "unanswered", "not listed" or "open"}. On a hole day where, with the filled bars, under
    HOLE_SHARE of the perps that traded the day before have one, an unanswered perp counts as open and is asked again."""
    dark = {d for d, h in holes.items()
            if sum(s in h["have"] or (s, d) in filled for s in h["traded"]) < HOLE_SHARE * len(h["traded"])}
    return {k: "filled" if k in filled else "open" if k not in none else "not listed" if kind == "new"
            else "open" if k[1] in dark else "unanswered" for k, kind in want.items()}


def stretches(todo: list[tuple[str, int]]) -> list[tuple[str, list[int]]]:
    """The symbol days as (symbol, its days in a row), one request each, the oldest first."""
    out: list[tuple[str, list[int]]] = []
    for s, d in sorted(todo):
        if out and out[-1][0] == s and out[-1][1][-1] == d - DAY_US:
            out[-1][1].append(d)
        else:
            out.append((s, [d]))
    return sorted(out, key=lambda x: (x[1][0], x[0]))


def unknown_symbol(e: Exception) -> bool:
    try:
        return isinstance(e, urllib.error.HTTPError) and e.code == 400 and json.loads(e.read())["code"] == NO_SYMBOL
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        return False


def ask_days(api: Api, todo: list[tuple[str, int]], notes: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """The API's bars of these closed symbol days, and those it has no bar of. A stop is in notes["stopped"]."""
    rows, none, failed = [], [], {}
    asks = stretches(todo)
    for i, (s, days) in enumerate(asks):
        said = "no bar of that day"
        try:
            answer = api.get("klines", symbol=s, interval="1d", startTime=days[0] // 1000,
                             endTime=(days[-1] + DAY_US) // 1000 - 1, limit=len(days))
            if not isinstance(answer, list):
                raise ValueError(f"not a list of klines: {str(answer)[:80]}")
            bars = [bar(k) for k in answer if int(k[0]) * 1000 in days]
        except Stopped as e:
            notes["stopped"] = f"{e}; {len(asks) - i} of {len(asks)} requests not made"
            break
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as e:
            if not unknown_symbol(e):
                failed[s] = f"{type(e).__name__}: {e}"[:120]
                continue
            bars, said = [], f"code {NO_SYMBOL}, unknown symbol"
        got = int(api.clock() * 1e6)
        at = {"symbol": s, "collected_us": got, "known_us": got, "backfilled": True}
        rows += [{**b, **at} for b in bars]
        none += [{"ts_us": d, "answer": said, **at} for d in days if d not in {b["ts_us"] for b in bars}]
    if failed:
        notes["failed"] = f"{len(failed)} perps, " + "; ".join(f"{s} {e}" for s, e in list(failed.items())[:5])
    return rows, none


def keys(df: pl.DataFrame) -> set[tuple[str, int]]:
    return set(zip(df["symbol"].to_list(), df["ts_us"].to_list()))


def parity_todo(done: set[tuple[str, int]]) -> list[tuple[str, int]]:
    """The symbol days of the parity check not asked yet: the first PARITY_PERPS USDT perps by the SHA-256 of their
    symbol with a trade in hist/ on every one of HOLE_PARITY_DAYS. Nothing once all are asked."""
    if len(done) >= PARITY_PERPS * len(HOLE_PARITY_DAYS):
        return []
    a = archive(list(HOLE_PARITY_DAYS)).filter((pl.col("trades") > 0) & pl.col("symbol").str.ends_with("USDT"))
    names = a.group_by("symbol").len().filter(pl.col("len") == len(HOLE_PARITY_DAYS))["symbol"].to_list()
    names.sort(key=lambda s: hashlib.sha256(s.encode()).hexdigest())
    return [(s, d) for s in names[:PARITY_PERPS] for d in HOLE_PARITY_DAYS if (s, d) not in done]


def hole_parity(rest: pl.DataFrame, asked: set[tuple[str, int]]) -> dict:
    """The filled way of asking against hist/, by parity()'s rule on every symbol day asked."""
    a = archive(list(HOLE_PARITY_DAYS)) if asked else archive([])
    a = a.filter(pl.Series([k in asked for k in zip(a["symbol"].to_list(), a["open_time_us"].to_list())], dtype=pl.Boolean))
    p = parity(rest, pl.DataFrame(schema=RUN_SCHEMA), a)
    n, eq = p["late"], p["late_equal"]                                # every one was read late, on purpose
    full = n >= PARITY_PERPS * len(HOLE_PARITY_DAYS)
    return {"verdict": "not yet" if not full else "equal" if eq >= PARITY_SHARE * n else "not equal", "compared": n,
            "equal": eq, "days": [day_str(d) for d in HOLE_PARITY_DAYS], "differences": p["differences"]}


def summary(holes: dict[int, dict], state: dict, first_us: int, last_us: int, now_us: int) -> dict:
    """What a run found, for the report's section and the feeds row."""
    def count(ks) -> dict:
        v = [state[k] for k in ks]
        return {"found": len(v) - v.count("not listed"), "filled": v.count("filled"),
                "unanswered": v.count("unanswered"), "not_listed": v.count("not listed"), "open": v.count("open")}

    def names(what: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for s, d in sorted(k for k, v in state.items() if v == what):
            out.setdefault(s, []).append(day_str(d))
        return out

    one = sorted({s for s, d in state if d not in holes})
    late: dict[str, int] = {}
    for _, d in sorted((k for k, v in state.items() if v == "open"), key=lambda k: k[1]):
        if now_us - (d + DAY_US) > OPEN_MAX_US:
            late[day_str(d)] = late.get(day_str(d), 0) + 1
    days = [{"day": day_str(d), "before": len(h["had"]), "archive": len(h["have"]),
             **count([k for k in state if k[1] == d])} for d, h in sorted(holes.items())]
    single = [{"symbol": s, "days": [day_str(d) for d in sorted(d for x, d in state if x == s and d not in holes)],
               **count([k for k in state if k[0] == s and k[1] not in holes])} for s in one]
    return {"at_us": now_us, "from": day_str(first_us), "to": day_str(last_us), "to_us": last_us, **count(state),
            "days": days, "single": single, "unanswered_names": names("unanswered"),
            "not_listed_names": names("not listed"), "open_late": late}


def collect_holes(api: Api, notes: dict[str, str], dry: bool = False) -> dict:
    """One hole run: the holes in hist/, the bars asked for, the parity check while it lacks symbol days."""
    now_us = int(api.clock() * 1e6)
    last = (now_us // DAY_US - LAG_D) * DAY_US
    first = last - (HOLE_DAYS - 1) * DAY_US
    bars, old = hist_bars(first - LEAD_D * DAY_US, last)
    holes, want = find_holes(bars, old, first, last)
    filled, none = keys(stored("holes_1d")), keys(stored("holes_unanswered"))
    todo = [k for k, v in states(holes, want, filled, none).items() if v == "open"]
    rows, no = ask_days(api, todo, notes)
    pit.append(SOURCE, "holes_1d", pl.DataFrame(rows, schema=SCHEMA), ["symbol", "ts_us"], dry)
    filled |= {(r["symbol"], r["ts_us"]) for r in rows}
    if "stopped" not in notes:
        done = keys(stored("holes_parity")) | {k for k in none if k[1] in HOLE_PARITY_DAYS}
        said: dict[str, str] = {}
        prow, pno = ask_days(api, parity_todo(done), said)
        notes.update({f"parity {k}": v for k, v in said.items()})
        pit.append(SOURCE, "holes_parity", pl.DataFrame(prow, schema=SCHEMA), ["symbol", "ts_us"], dry)
        no += pno
    pit.append(SOURCE, "holes_unanswered", pl.DataFrame(no, schema=NONE_SCHEMA), ["symbol", "ts_us"], dry)
    none |= {(r["symbol"], r["ts_us"]) for r in no}
    rest = stored("holes_parity")
    out = summary(holes, states(holes, want, filled, none), first, last, int(api.clock() * 1e6))
    out["parity"] = hole_parity(rest, keys(rest) | {k for k in none if k[1] in HOLE_PARITY_DAYS})
    print(f"  holes {out['from']} to {out['to']}: {out['found']} symbol days, {out['filled']} filled, "
          f"{out['unanswered']} unanswered, {out['open']} open, {api.calls} requests")
    if not dry:
        p = pit.FREE / HOLES / "latest.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=1), encoding="utf-8")
        os.replace(tmp, p)
    return out


def last_holes() -> dict:
    """What the last hole run found, {} before the first."""
    return _json(pit.FREE / HOLES / "latest.json")


def holes_health(h: dict, errors: dict[str, str], notes: dict[str, str], dry: bool = False) -> dict:
    """The feeds row um-perp-holes: red when a symbol day that ended over OPEN_MAX_US ago is open."""
    if late := h.get("open_late"):
        errors["holes"] = (f"{sum(late.values())} symbol days open over {OPEN_MAX_US // DAY_US} days: "
                           + ", ".join(f"{d} ({n})" for d, n in late.items()))
    if h.get("unanswered_names"):
        names = list(h["unanswered_names"])
        notes["unanswered"] = f"{len(names)} perps, " + ", ".join(names[:20])
    t = {"rows": stored("holes_1d").height, "last_ts_us": h.get("to_us"), "gaps": 0, "missing": [], "schema_ok": True}
    return pit.write_health(HOLES, {"holes_1d": t}, errors, dry, notes)


def perp_bars_filled(symbols: list[str] | None = None, root: Path | None = None, columns: list[str] = BARS
                     ) -> pl.DataFrame:
    """The daily perp bars of hist/ plus the filled ones, by symbol and day: symbol, BARS (or the asked `columns` of
    them, open_time_us always), source ("hist" or "filled") and known_us, when a filled bar was read (null for hist/'s).
    Where both have a day, hist/'s bar stays. root: the reader's data folder; another one than the lab's (a scratch
    copy) has its filled bars under <root>/free."""
    root = root or ROOT
    table = pit.path(SOURCE, "holes_1d") if root == ROOT else root / "free" / SOURCE / "holes_1d.parquet"
    folders = (root / "hist" / "binance_um" / "klines_1d").glob("symbol=*")
    want = None if symbols is None else set(symbols)
    files = sorted(f for d in folders if want is None or d.name[7:] in want for f in d.glob("*.parquet"))
    cols = ["symbol", "open_time_us", *(c for c in columns if c != "open_time_us")]
    fill = (pl.read_parquet(table) if table.exists() else pl.DataFrame(schema=SCHEMA)).select(*cols, "known_us")
    if symbols is not None:
        fill = fill.filter(pl.col("symbol").is_in(symbols))
    parts = [fill.with_columns(source=pl.lit("filled"))]
    if files:
        h = (pl.scan_parquet(files, hive_partitioning=True).select(*(pl.col(c).cast(SCHEMA[c]) for c in cols)).collect()
             .unique(["symbol", "open_time_us"], keep="first"))
        parts = [h.with_columns(known_us=pl.lit(None, pl.Int64), source=pl.lit("hist")),
                 parts[0].join(h, on=["symbol", "open_time_us"], how="anti")]
    return pl.concat(parts, how="diagonal").select(*cols, "source", "known_us").sort("symbol", "open_time_us")


def holes_markdown(h: dict) -> list[str]:
    L = ["", "## Days the archive lacks", ""]
    if not h:
        return L + ["Not looked for yet (job um-perp-holes)."]
    L += [f"Looked for on {day_str(h['at_us'])} in the {HOLE_DAYS} days {h['from']} to {h['to']} "
          f"(results/perp_bar_holes_prereg.md): {h['found']:,} symbol days without a bar in the archive, "
          f"{h['filled']:,} filled from the API, {h['unanswered']:,} unanswered, {h['open']:,} open. The filled bars are "
          "in free/um_daily_rest/holes_1d.parquet; the perps panels read them (results/perp_bars_switch.md)."]
    if h["days"]:
        L += ["", "| day | perps the day before | bars in the archive | missing | filled | unanswered | not listed yet "
              "| open |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {d['day']} | {d['before']} | {d['archive']} | {d['found']} | {d['filled']} | {d['unanswered']} | "
              f"{d['not_listed']} | {d['open']} |" for d in h["days"]]
    if h["single"]:
        L += ["", "| perp | single days missing | filled | unanswered | open |", "|---|---|---|---|---|"]
        L += [f"| {d['symbol']} | {len(d['days'])} ({d['days'][0]} to {d['days'][-1]}) | {d['filled']} | "
              f"{d['unanswered']} | {d['open']} |" for d in h["single"][:LIST_MAX]]
    for key, text in (("unanswered_names", "Unanswered: the API has no bar of the day, none is guessed"),
                      ("not_listed_names", "First bar after the hole and no bar in it: not listed yet")):
        if n := h[key]:
            L += ["", f"{text} ({len(n)} perps): " + ", ".join(list(n)[:LIST_MAX]) + "."]
    if h["open_late"]:
        L += ["", f"Open for over {OPEN_MAX_US // DAY_US} days: "
              + ", ".join(f"{d} ({n})" for d, n in h["open_late"].items()) + "."]
    p = h["parity"]
    says = {"equal": "equal", "not equal": "not equal, nothing may be switched to the filled bars",
            "not yet": f"too early to judge ({PARITY_PERPS * len(HOLE_PARITY_DAYS)} needed)"}[p["verdict"]]
    L += ["", f"Parity on days the archive does hold ({', '.join(p['days'])}), asked the same way: {says}; "
          f"{p['equal']} of {p['compared']} symbol days equal."]
    L += [f"- {d['day']} {d['symbol']} {d['field']}: API {d['rest']!r}, archive {d['archive']!r}"
          for d in p["differences"][:LIST_MAX]]
    return L


def headline(p: dict) -> str:
    if not p["compared"]:
        return "Not compared yet: the archive has no day that was read on time."
    text = (f"{p['equal']:,} of {p['compared']:,} symbol days equal ({100 * p['share']:.3f} %) over "
            f"{p['days_on_time']} days")
    return {"equal": f"Equal to the archive: {text}.", "not equal": f"Not equal to the archive: {text}.",
            "not yet": f"Too early to judge ({PARITY_DAYS} days needed): {text}."}[p["verdict"]]


def markdown(p: dict, dec: list[dict], now_us: int, holes: dict | None = None) -> str:
    L = ["# Perp daily bars: the API's against the archive's", "",
         f"{day_str(now_us)}. {headline(p)}", "",
         f"Rule (results/perps_bars_rest_prereg.md): open, high, low, close, quote volume and taker buy volume within "
         f"{TOL:.0e} relative on at least {PARITY_SHARE * 100:.1f} % of the symbol days read on time, over "
         f"{PARITY_DAYS} days. No book reads these bars.", "", "## Per day", "",
         "| day | compared | equal | read late | of those equal | no trade, no REST bar | not in the archive |",
         "|---|---|---|---|---|---|---|"]
    L += [f"| {d['day']} | {d['compared']} | {d['equal']} | {d['late']} | {d['late_equal']} | {d['dead']} | "
          f"{d['not_in_archive']} |" for d in p["days"]] or ["| none yet | | | | | | |"]
    if p["not_in_archive"]:
        L += ["", f"Perps the archive does not hold on a day ({len(p['not_in_archive'])}): "
              + ", ".join(p["not_in_archive"]) + "."]
    D = p["differences"]
    L += ["", f"## Differences ({len(D)})", ""]
    if D:
        L += ["| day | symbol | field | API | archive | relative | read |", "|---|---|---|---|---|---|---|"]
        L += [f"| {d['day']} | {d['symbol']} | {d['field']} | {'' if d['rest'] is None else repr(d['rest'])} | "
              f"{d['archive']!r} | {'' if d['rel'] is None else format(d['rel'], '.1e')} | "
              f"{'on time' if d['on_time'] else 'late'} |" for d in D[:LIST_MAX]]
        if len(D) > LIST_MAX:
            L += ["", f"The first {LIST_MAX}; all of them in differences.csv next to this report."]
    else:
        L += ["None."]
    books = SIGNAL_BOOKS + ORDER_BOOKS
    L += ["", "## Decision days", "", "The day each book decided on and its age, then the newest day these bars held "
          "before that run. m4_ls stores no decision day.", "",
          "| run | " + " | ".join(books) + " |", "|---" * (len(books) + 1) + "|"]
    by = {(d["run"], d["book"]): d for d in dec}
    for run in sorted({d["run"] for d in dec}, reverse=True):
        cells = []
        for b in books:
            d = by.get((run, b))
            cells.append("" if d is None else f"{d['used'][5:]} ({d['age_d']} d), "
                         + ("no bars yet" if d["could"] is None else f"could {d['could'][5:]} ({d['could_age_d']} d)"))
        L.append(f"| {run} | " + " | ".join(cells) + " |")
    L += holes_markdown(holes or {})
    return "\n".join(L) + "\n"


def write_report(now_us: int) -> dict:
    rest = stored().filter(pl.col("ts_us") >= (now_us // DAY_US - WINDOW_D) * DAY_US)
    runs = stored("runs")
    first = rest["ts_us"].min()
    days = [] if first is None else list(range(int(first), now_us // DAY_US * DAY_US, DAY_US))
    p, dec = parity(rest, runs, archive(days)), decisions(runs, now_us)
    D = p["differences"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, ["day", "symbol", "field", "rest", "archive", "rel", "on_time"], lineterminator="\n")
    w.writeheader()
    w.writerows(D)
    out = report.REPORTS / SOURCE / "differences.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(buf.getvalue(), encoding="utf-8")
    os.replace(tmp, out)
    status = "ok" if p["verdict"] == "equal" or (p["verdict"] == "not yet" and not D) else "watch"
    ages = sorted(d["age_d"] for d in dec)
    items = [{"label": "Symbol days equal", "value": f"{p['equal']} of {p['compared']}", "status": status},
             {"label": "Differences", "value": str(len(D))}]
    if ages:
        items.append({"label": "Median age of the books' decision day", "value": f"{ages[len(ages) // 2]} days"})
    h = last_holes()
    if h:
        items.append({"label": "Missing days filled", "value": f"{h['filled']} of {h['found']}"})
        if h["open_late"] or h["parity"]["verdict"] == "not equal":
            status = "watch"
    data = {**report.feed_header("Perp daily bars, API against archive", status, headline(p), items, now_us // 1000),
            **p, "differences": D[:LIST_MAX], "differences_n": len(D), "decisions": dec, "holes": h or None}
    report.write(SOURCE, markdown(p, dec, now_us, h), data)
    return data


def main(argv: list[str], api: Api | None = None) -> int:
    dry = "--dry-run" in argv
    api = api or Api()
    if "report" in argv:
        write_report(int(api.clock() * 1e6))
        return 0
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    if "holes" in argv:
        found: dict = {}
        pit.step(errors, "collect", lambda: found.update(collect_holes(api, notes, dry)))
        if not dry:
            pit.step(errors, "report", lambda: write_report(int(api.clock() * 1e6)) and None)
        holes_health(found or last_holes(), errors, notes, dry)
        return done(errors, notes)
    pit.step(errors, "collect", lambda: collect(api, errors, notes, dry))
    now_us = int(api.clock() * 1e6)
    if not dry:
        pit.step(errors, "report", lambda: write_report(now_us) and None)
    health(errors, notes, now_us, dry)
    return done(errors, notes)


def done(errors: dict[str, str], notes: dict[str, str]) -> int:
    for k, v in {**errors, **notes}.items():
        print(f"{k}: {v}")
    return 1 if "collect" in errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
