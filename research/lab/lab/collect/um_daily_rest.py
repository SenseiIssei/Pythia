"""Yesterday's daily bar of every USD-M perp from Binance's public futures API, and whether it equals the archive's.

    python -m lab.collect.um_daily_rest              one run: the bars, health.json, the parity report
    python -m lab.collect.um_daily_rest report       the parity report only (reports/um_daily_rest/latest.md)
    python -m lab.collect.um_daily_rest --dry-run    read the bars, write nothing

results/perps_bars_rest_prereg.md. The daily archive of day d reaches hist/binance_um/klines_1d with the backfill of
d+2 (03:30 UTC), so the perps books decide on bars two days old. The API has the bar right after midnight. Data only:
no key, no order; no book, bot or engine reads these bars.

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
"""

from __future__ import annotations

import csv
import http.client
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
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
        if o % DAY_US or c != o + DAY_US - 1000:
            raise ValueError(f"not a daily bar: {k[0]} to {k[6]}")
        out.append({"ts_us": o, "open_time_us": o, "close_time_us": c, "open": float(k[1]), "high": float(k[2]),
                    "low": float(k[3]), "close": float(k[4]), "volume": float(k[5]), "quote_volume": float(k[7]),
                    "trades": int(k[8]), "taker_buy_volume": float(k[9]), "taker_buy_quote_volume": float(k[10])})
    return out


# ---------------------------------------------------------------- one run

def stored(table: str = "klines_1d") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=SCHEMA if table == "klines_1d" else RUN_SCHEMA) if df is None else df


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


def headline(p: dict) -> str:
    if not p["compared"]:
        return "Not compared yet: the archive has no day that was read on time."
    text = (f"{p['equal']:,} of {p['compared']:,} symbol days equal ({100 * p['share']:.3f} %) over "
            f"{p['days_on_time']} days")
    return {"equal": f"Equal to the archive: {text}.", "not equal": f"Not equal to the archive: {text}.",
            "not yet": f"Too early to judge ({PARITY_DAYS} days needed): {text}."}[p["verdict"]]


def markdown(p: dict, dec: list[dict], now_us: int) -> str:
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
    data = {**report.feed_header("Perp daily bars, API against archive", status, headline(p), items, now_us // 1000),
            **p, "differences": D[:LIST_MAX], "differences_n": len(D), "decisions": dec}
    report.write(SOURCE, markdown(p, dec, now_us), data)
    return data


def main(argv: list[str], api: Api | None = None) -> int:
    dry = "--dry-run" in argv
    api = api or Api()
    if "report" in argv:
        write_report(int(api.clock() * 1e6))
        return 0
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    pit.step(errors, "collect", lambda: collect(api, errors, notes, dry))
    now_us = int(api.clock() * 1e6)
    if not dry:
        pit.step(errors, "report", lambda: write_report(now_us) and None)
    health(errors, notes, now_us, dry)
    for k, v in {**errors, **notes}.items():
        print(f"{k}: {v}")
    return 1 if "collect" in errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
