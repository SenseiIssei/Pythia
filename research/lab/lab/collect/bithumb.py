"""Bithumb's won markets: daily candles, listing days and the market list with its warning flags. Data only.

    python -m lab.collect.bithumb            one run: the list, the candles, health.json, the report
    python -m lab.collect.bithumb report     the report only (reports/bithumb/latest.md)

results/bithumb_collector_prereg.md: source, terms, pace, storage, health rule. Public quotation API, no key. Its terms
forbid handing the data on: no Bithumb candle goes into the repository, a fixture or a log. A daily candle is a Korean
day, 00:00 to 24:00 KST, so 15:00 UTC of the day before to 15:00 UTC (Upbit's day is a UTC day); one that starts at any
other time is refused. Markets Bithumb has delisted are not served, so the history before the first run is that day's
survivors; from then on a market that disappears keeps what was stored.

A run (job bithumb-collect, daily): today's KRW markets, then each market's candles, newest first, 200 a request. A
market without stored days is read back to its first one (an empty page; a short page can also mean missing days) and
stored only when that worked, so a cut run leaves no hole and the next one goes on with the markets still missing. The
others continue three days before their newest stored day. Polite: one request every PACE_S (the API allows 150 a
second); a 429 waits Retry-After, the third one stops the run, a 403 or 418 at once, and so does RUN_MAX_S.

Under $PYTHIA_FREE/bithumb/ (lab.collect.pit, the first value seen stays):
  candles_1d.parquet   market, ts_us (the UTC start of the Korean day: 15:00 UTC of the day before day_kst), day_kst
                       (the Korean date), open, high, low, close, value_krw, collected_us, known_us, backfilled (read
                       later than a day after its close; then known_us is an hour after it). Closed days only
  markets.parquet      one list a UTC day: ts_us, market, name (Bithumb's English one), warning, caution (TYPE:STEP,
                       comma-separated; null when the flags were not read)

The report has counts and dates only, never a price, a price change or a return. Of Binance's and Upbit's files it reads
the dates alone.
"""

from __future__ import annotations

import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Callable

import polars as pl

from .. import report
from ..data import ROOT
from ..experiments import upbit_listing_fade as fade
from . import pit

SOURCE = "bithumb"
API = "https://api.bithumb.com/v1"
UA = "daily-candle-collector/1.0"
DAY_US = pit.DAY_US
KST_US = 9 * pit.HOUR_US
SETTLE_US = 10 * 60_000_000   # a day counts as closed this long after its end
PAGE = 200
PACE_S = 0.25
WAIT_429_S, WAIT_MAX_S = 60.0, 600.0      # going over the limit blocks for a minute
HITS_429 = 3
RUN_MAX_S = 40 * 60
OVERLAP_DAYS = 3
BATCH = 25                    # markets between two writes
MIN_LIST, LIST_SHARE = 200, 0.80
MIN_SHARE = 0.95
FAR_DAYS = 30                 # from the coin's Upbit won listing
TOGETHER = 5                  # markets that start on one day
MIN_EVENTS = 40
LAST_D = fade.LAST_EXIT - timedelta(days=fade.HOLD)
VALUES = {"open": "opening_price", "high": "high_price", "low": "low_price", "close": "trade_price",
          "value_krw": "candle_acc_trade_price"}
PIT = {"collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}
CANDLES = {"market": pl.Utf8, "ts_us": pl.Int64, "day_kst": pl.Date, **{c: pl.Float64 for c in VALUES}, **PIT}
MARKETS = {"ts_us": pl.Int64, "market": pl.Utf8, "name": pl.Utf8, "warning": pl.Boolean, "caution": pl.Utf8, **PIT}
FAILURES = (OSError, http.client.HTTPException, ValueError)


class Stopped(Exception):
    """The run ends here (rate limit, block or its time is up); the next run continues."""


# ---------------------------------------------------------------- the API

class Api:
    """GET of the public API: one request every PACE_S, 429, 403 and 418 as above, 5xx and network errors 3 tries."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        self.opener, self.sleep, self.clock = opener or urllib.request.urlopen, sleep, clock
        self.last, self.hits, self.calls = -1e18, 0, 0
        self.end = clock() + RUN_MAX_S

    def now_us(self) -> int:
        return int(self.clock() * 1e6)

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def get(self, path: str, **params) -> list:
        url = f"{API}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        tries = 0
        while True:
            self._wait(max(0.0, self.last + PACE_S - self.clock()))
            self.last = self.clock()
            self.calls += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with self.opener(req, timeout=20) as r:
                    doc = json.loads(r.read().decode("utf-8"))
                if not isinstance(doc, list):       # an unknown or delisted market: HTTP 200 with an error object
                    e = doc.get("error") if isinstance(doc, dict) else None
                    raise ValueError(f"no list but error {e.get('name') if isinstance(e, dict) else 'unknown'}")
                return doc
            except urllib.error.HTTPError as e:
                if e.code in (403, 418):
                    raise Stopped(f"HTTP {e.code} from Bithumb (blocked for now)") from e
                if e.code == 429:
                    self.hits += 1
                    wait = max(WAIT_429_S, _seconds((e.headers or {}).get("Retry-After")))
                    if self.hits >= HITS_429 or wait > WAIT_MAX_S:
                        raise Stopped(f"HTTP 429 from Bithumb (its rate limit), number {self.hits}, "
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


# ---------------------------------------------------------------- days

def kst_day(ts_us: int) -> date:
    """The Korean date of a time."""
    return pit.day_of(ts_us + KST_US)


def start_us(d: date) -> int:
    """The UTC start of a Korean day."""
    return pit.us_of(d) - KST_US


def newest_closed(now_us: int) -> date:
    """Yesterday in Korea: the newest day whose candle counts as closed."""
    return kst_day(now_us - SETTLE_US) - timedelta(days=1)


# ---------------------------------------------------------------- the list

def markets(api: Api, notes: dict[str, str]) -> pl.DataFrame:
    """Today's KRW markets, their English name, the warning and the flags that are set."""
    rows = [m for m in api.get("market/all", isDetails="true") if str(m.get("market") or "").startswith("KRW-")]
    flags: dict[str, set[str]] | None = {}
    try:
        for f in api.get("market/virtual_asset_warning"):
            flags.setdefault(f["market"], set()).add(f"{f['warning_type']}:{f['warning_step']}")
    except (*FAILURES, LookupError, TypeError) as e:
        flags, notes["flags"] = None, f"not read, {type(e).__name__}"
    now = api.now_us()
    df = pl.DataFrame([{"ts_us": now // DAY_US * DAY_US, "market": m["market"],
                        "name": str(m.get("english_name") or ""), "warning": m.get("market_warning") == "CAUTION",
                        "caution": None if flags is None else ",".join(sorted(flags.get(m["market"], ())))}
                       for m in rows],
                      schema={k: v for k, v in MARKETS.items() if k not in PIT})
    return pit.stamp(df, now).select(list(MARKETS)).unique("market", keep="first", maintain_order=True)


def stored(table: str = "candles_1d") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=CANDLES if table == "candles_1d" else MARKETS) if df is None else df


def last_list(lists: pl.DataFrame) -> list[str]:
    return lists.filter(pl.col("ts_us") == pl.col("ts_us").max())["market"].to_list()


# ---------------------------------------------------------------- the candles

def parse(page: list, market: str) -> list[dict]:
    """The candles of one answer; the text of an error never holds a value of the answer."""
    out = []
    for c in page:
        try:
            utc, kst = (datetime.fromisoformat(c[f"candle_date_time_{z}"]) for z in ("utc", "kst"))
            r = {"market": c["market"], "ts_us": start_us(kst.date()), "day_kst": kst.date(),
                 **{k: float(c[v]) for k, v in VALUES.items()}}
        except (LookupError, TypeError, ValueError):
            raise ValueError("a candle without its fields") from None
        if r["market"] != market:
            raise ValueError("a candle of another market")
        if kst != datetime.combine(kst.date(), datetime.min.time()) or utc != kst - timedelta(hours=9):
            raise ValueError(f"a candle that is no Korean day, starts {utc:%Y-%m-%d %H:%M} UTC")
        out.append(r)
    return out


def history(api: Api, market: str, since: date | None) -> list[dict]:
    """The closed days of one market from `since` on, or back to its first one (None)."""
    rows: list[dict] = []
    oldest: date | None = None
    n = PAGE if since is None else min(PAGE, (kst_day(api.now_us()) - since).days + 1)
    while True:
        to = {} if oldest is None else {"to": f"{oldest}T00:00:00"}       # KST, itself excluded
        page = parse(api.get("candles/days", market=market, count=n, **to), market)
        if not page:
            break
        first = min(r["day_kst"] for r in page)
        if oldest is not None and first >= oldest:
            raise ValueError("a page that does not go back")
        rows, oldest = rows + page, first
        if since is not None and oldest <= since:
            break
    got = api.now_us()
    out = []
    for r in rows:
        close = r["ts_us"] + DAY_US
        if close + SETTLE_US > got or (since is not None and r["day_kst"] < since):
            continue
        late = got > close + DAY_US
        out.append({**r, "collected_us": got, "known_us": close + pit.HOUR_US if late else got, "backfilled": late})
    return out


def collect(api: Api, notes: dict[str, str]) -> set[str]:
    """Today's list and every market's candles; returns the markets that have no closed day yet."""
    new = markets(api, notes)
    lists = stored("markets")
    before = len(last_list(lists))
    if new.height < max(MIN_LIST, LIST_SHARE * before):
        raise ValueError(f"a list of {new.height} won markets after one of {before}, refused")
    pit.append(SOURCE, "markets", new, ["ts_us", "market"])
    last = {m: d for m, d in stored().group_by("market").agg(pl.col("day_kst").max()).iter_rows()}
    todo = sorted(new["market"], key=lambda m: (m not in last, m))        # the day's candles first, then the backfill
    rows: list[dict] = []
    failed: dict[str, str] = {}
    empty: set[str] = set()

    def flush() -> None:
        if rows:
            pit.append(SOURCE, "candles_1d", pl.DataFrame(rows, schema=CANDLES), ["market", "ts_us"])
            rows.clear()

    try:
        for i, m in enumerate(todo):
            try:
                got = history(api, m, last[m] - timedelta(days=OVERLAP_DAYS) if m in last else None)
                if not got and m not in last:
                    empty.add(m)
                rows += got
            except Stopped as e:
                notes["stopped"] = f"{e}; {len(todo) - i} of {len(todo)} markets not read"
                break
            except FAILURES as e:
                failed[m] = f"{type(e).__name__}: {e}"[:120]
            if i % BATCH == BATCH - 1:
                flush()
    finally:
        flush()
    if failed:
        notes["failed"] = f"{len(failed)} markets, " + "; ".join(f"{m} {e}" for m, e in list(failed.items())[:5])
    print(f"  {len(todo)} won markets, {api.calls} requests", flush=True)
    return empty


# ---------------------------------------------------------------- health

def day_shares(now_us: int, days: int = 7) -> tuple[list[str], dict[date, tuple[int, int]]]:
    """Today's markets and {day: (with a candle, expected)} of the last closed days. Every listed market is expected
    on the newest day, on an earlier one those that had started by then."""
    listed = last_list(stored("markets"))
    c = stored().filter(pl.col("market").is_in(listed)).select("market", "day_kst")
    first = dict(c.group_by("market").agg(pl.col("day_kst").min()).iter_rows())
    top, out = newest_closed(now_us), {}
    for k in range(days):
        d = top - timedelta(days=k)
        have = c.filter(pl.col("day_kst") == d)["market"].n_unique()
        out[d] = (have, len(listed) if k == 0 else sum(f <= d for f in first.values()))
    return listed, out


def health(errors: dict[str, str], notes: dict[str, str], now_us: int) -> dict:
    """health.json: the newest day with MIN_SHARE of the markets; gaps are the earlier ones of 7 days without."""
    _, shares = day_shares(now_us)
    good = [d for d, (have, n) in shares.items() if n and have >= MIN_SHARE * n]
    top = newest_closed(now_us)
    if top not in good:
        have, n = shares[top]
        errors["candles"] = (f"{top} KST {have} of {n} won markets (under {MIN_SHARE * 100:.0f} %)"
                             + (f"; {notes['stopped']}" if "stopped" in notes else ""))
    h = pit.table_health(SOURCE, "candles_1d", list(CANDLES)[:-3], DAY_US, now_us)
    h.update(last_ts_us=start_us(max(good)) if good else None,
             gaps=sum(n > 0 and d not in good for d, (_, n) in shares.items() if d != top))
    return pit.write_health(SOURCE, {"candles_1d": h}, errors, notes=notes)


# ---------------------------------------------------------------- listing days

def listings(candles: pl.DataFrame, lists: pl.DataFrame) -> tuple[list[dict], dict[str, list[str]]]:
    """Every listing (market, day as Korean date, reused) and the markets that vanished, came back or changed name.
    A market missing from a stored list that comes back under another name is another coin."""
    first = dict(candles.group_by("market").agg(pl.col("day_kst").min()).iter_rows())
    rows = [{"market": m, "day": d, "reused": False} for m, d in first.items()]
    days = sorted(set(lists["ts_us"].to_list()))
    seen: dict[str, dict[int, str]] = {}
    for t, m, name in lists.select("ts_us", "market", "name").iter_rows():
        seen.setdefault(m, {})[t] = name
    out: dict[str, list[str]] = {"vanished": [], "reused": [], "renamed": []}
    for m, by in sorted(seen.items()):
        name, gone = None, None
        for t in days:
            if t not in by:
                gone = t if name is not None else None
                continue
            if name is not None and by[t] != name:
                if gone is None:
                    out["renamed"].append(m)
                else:
                    out["reused"].append(m)
                    own = candles.filter((pl.col("market") == m) & (pl.col("day_kst") >= pit.day_of(gone)))
                    d = own["day_kst"].min()
                    if d is not None:
                        rows.append({"market": m, "day": d, "reused": True})
            name, gone = by[t], None
        if gone is not None:
            out["vanished"].append(m)
    return sorted(rows, key=lambda r: (r["day"], r["market"])), out


def perp_days(coin: str) -> dict[str, set[date]]:
    """{perp: the days with a bar} of a coin's stored Binance USDT perps: dates only, no price column is read."""
    out = {}
    for s in fade.symbols_of(ROOT, coin):
        files = sorted((ROOT / "hist/binance_um/klines_1d" / f"symbol={s}").glob("*.parquet"))
        t = pl.concat([pl.read_parquet(p, columns=["open_time_us"]) for p in files])["open_time_us"]
        out[s] = {pit.day_of(x) for x in t.to_list()}
    return out


def upbit_first() -> dict[str, date]:
    """{market: its first stored day} of Upbit's won markets; no price column is read."""
    p = ROOT / "flow/upbit_krw_1d.parquet"
    df = pl.read_parquet(p, columns=["market", "day_us"]).group_by("market").agg(pl.col("day_us").min())
    return {m: pit.day_of(t) for m, t in df.iter_rows()}


def events(rows: list[dict]) -> list[dict]:
    """The listings whose coin had a living perp at least MIN_AGE days old, each with its distance from Upbit's."""
    newest = max(perp_days("BTC").get("BTCUSDT", {date.min}))
    upbit, out = upbit_first(), []
    for r in rows:
        coin, d = r["market"].split("-", 1)[1], r["day"]
        if d < date(2020, 1, 1) or coin in fade.PEGGED or coin in fade.RENAMED:      # Binance's perps start in 2020
            continue
        old = [s for s, days in perp_days(coin).items()
               if min(days) <= d - timedelta(days=fade.MIN_AGE) and min(d, newest) in days]
        if not old:
            continue
        up = upbit.get(r["market"])
        out.append({**r, "perps": old, "upbit_day": up, "independent": up is None or abs((d - up).days) > FAR_DAYS,
                    "window": "before" if d < fade.FIRST_D else "judged" if d <= LAST_D else "lockbox"})
    return out


# ---------------------------------------------------------------- the report

def write_report(now_us: int, empty: set[str] = frozenset()) -> dict:
    candles, lists = stored(), stored("markets")
    listed, shares = day_shares(now_us)
    rows, odd = listings(candles, lists)
    oldest = rows[0]["day"] if rows else None
    at_oldest = [r["market"] for r in rows if r["day"] == oldest]
    real = [r for r in rows if r["day"] != oldest]
    together = {str(d): n for d, n in sorted(Counter(r["day"] for r in real).items()) if n >= TOGETHER}
    years = dict(sorted(Counter(r["day"].year for r in real).items()))
    ev = events(real)
    count = {w: {"perp": sum(e["window"] == w for e in ev),
                 "independent": sum(e["window"] == w and e["independent"] for e in ev)}
             for w in ("before", "judged", "lockbox")}
    unread = sorted(set(listed) - set(candles["market"].to_list()) - set(empty))
    seed = lists.filter(pl.col("ts_us") == lists["ts_us"].min())["market"].to_list()
    done = candles.filter(pl.col("market").is_in(seed)).group_by("market").agg(pl.col("collected_us").min())
    since = None if unread or not done.height else str(pit.day_of(done["collected_us"].max()))
    top = newest_closed(now_us)
    have, n = shares[top]
    good, k = bool(n) and have >= MIN_SHARE * n, count["judged"]["independent"]
    if since is None:
        head = (f"The first history is not complete: {len(unread)} of {len(listed)} markets still to read; the counts "
                "grow.")
    elif k < MIN_EVENTS:
        head = f"{k} independent events, under the {MIN_EVENTS} needed: the replication is not worth running."
    else:
        head = f"{k} independent events (at least {MIN_EVENTS} needed): the replication can be registered from {since}."
    changes = [("vanished", "gone from the list"), ("reused", "back as another coin"),
               ("renamed", "another name while listed")]
    windows = [("before", "2020, before the fade's window"),
               ("judged", f"{fade.FIRST_D} to {LAST_D}, the fade's window"),
               ("lockbox", "later, R6's lockbox")]
    text = "\n".join([
        "# Bithumb won markets: listing days", "", f"{pit.day_of(now_us)}. {head}", "",
        "Counts and dates only (results/bithumb_collector_prereg.md). Days are Korean dates; a Korean day starts at "
        "15:00 UTC of the day before.", "",
        report.table([
            {"count": "won markets listed today", "value": len(listed)},
            {"count": "won markets stored", "value": candles["market"].n_unique()},
            {"count": f"with the candle of {top}", "value": f"{have} of {n}"},
            {"count": "first history still to read", "value": len(unread)},
            {"count": "listed without a closed day yet", "value": len(empty)},
            *({"count": f"{t} since the first list", "value": ", ".join([str(len(odd[c])), *odd[c][:20]])}
              for c, t in changes)], ["count", "value"]),
        "## First days by year", "",
        report.table([{"year": str(y), "markets": v} for y, v in years.items()], ["year", "markets"]),
        f"Not listings, their history starts on the API's oldest day ({oldest}): {len(at_oldest)}"
        + (f" ({', '.join(at_oldest[:20])})." if at_oldest else "."), "",
        f"Days on which {TOGETHER} or more markets start, to be checked before a study: "
        + (", ".join(f"{d} ({v})" for d, v in together.items()) or "none") + ".", "",
        "## Events", "",
        report.table([{"listing day": t, "perp 30 days old": count[w]["perp"],
                       "independent of Upbit": count[w]["independent"]} for w, t in windows],
                     ["listing day", "perp 30 days old", "independent of Upbit"]),
        f"Perp: a Binance USDT perp whose first bar is at least {fade.MIN_AGE} days older, with a bar on the day. "
        f"Independent: more than {FAR_DAYS} days from the coin's first Upbit won day, or without one; a coin Upbit "
        "dropped before 2026-10-21 cannot be seen. Upper bounds: dead or reused perps and ticker clashes are the "
        "study's to check. Markets Bithumb had delisted before the first run are missing.", ""])
    status = "ok" if since and good else "watch"
    items = [{"label": "Won markets", "value": str(len(listed))},
             {"label": "Yesterday's candles", "value": f"{have} of {n}", "status": "ok" if good else "bad"},
             {"label": f"Independent events (needed {MIN_EVENTS})", "value": str(k)}]
    data = {**report.feed_header("Bithumb won listings", status, head, items, now_us // 1000),
            "listed": len(listed), "stored": candles["market"].n_unique(), "unread": unread, "empty": sorted(empty),
            "complete_since": since, "years": years, "oldest_day": oldest, "at_oldest_day": at_oldest,
            "together": together, **odd, "counts": count, "events": ev}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    api = api or Api()
    if "report" in argv:
        write_report(api.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    empty: set[str] = set()
    pit.step(errors, "collect", lambda: empty.update(collect(api, notes)))
    now_us = api.now_us()
    pit.step(errors, "report", lambda: write_report(now_us, empty) and None)
    health(errors, notes, now_us)
    for k, v in {**errors, **notes}.items():
        print(f"{k}: {v}", flush=True)
    return 1 if "collect" in errors else 0


if __name__ == "__main__":
    sys.exit(main())
