"""Daily candles of every Hyperliquid perp, live and delisted, public endpoint only: the collector of N3
(results/hl_listing_short_n3_prereg.md), a daily job since results/hl_perps_1d_job_prereg.md. Data only.

    python -m lab.collect.hl_perps_1d            one run: `meta`, every perp's candles, health.json, the report
    python -m lab.collect.hl_perps_1d report     the report only (reports/hl_perps_1d/latest.md)
    python -m lab.collect.hl_perps_1d --coins PAXG   only these perps' candles (no meta.json, health.json or report)
    python -m lab.collect.hl_perps_1d --dry-run  fetch and print counts, write nothing

A run (job free-hl-perps-1d, 01:02 UTC): `meta` lists the perps (isDelisted marks the delisted ones), then one
`candleSnapshot` at 1d per perp: from START_MS for one without stored days, else from OVERLAP_DAYS before its newest
stored day. Live perps first, the ones longest behind before the others, so a cut run goes on where it is needed. A
failed perp is a note and the next one is asked. Polite: one request every PACE_S (a snapshot weighs 20 and 1 per 60
candles, so about 840 of the 1,200 weight a minute an address has on the first run, 480 after); a 429 waits Retry-After,
the third one stops the run, a 403 or 418 at once, and so does RUN_MAX_S. What was read is stored.

Under $PYTHIA_FREE/hl_perps_1d/ (lab.collect.pit, the first value seen stays):
  candles.parquet  coin, ts_us (the day's 00:00 UTC), open, high, low, close, volume (base units), collected_us,
                   known_us, backfilled (read later than a day after its close; then known_us is the close). Closed days
  changed.parquet  a stored day the source now gives with other values than it last did: the candle as given now,
                   collected_us when that was seen. The stored candle is not touched
  meta.json        the perps at the last run
  health.json      the feeds row hl-perps-1d: red under MIN_SHARE of the live perps with yesterday's candle

The first stored day is not a listing day: some histories go back to START_MS, before the venue's first perp. The
report, the health file and the log hold counts and dates only, never a price. Read by the studies
lab.experiments.hl_listing_short_n3, hype_fees_r2 and hip3_gold_q3; no book, bot or engine reads it.
"""

from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Callable

import polars as pl

from .. import report
from . import pit

SOURCE = "hl_perps_1d"
API = "https://api.hyperliquid.xyz/info"
UA = "daily-candle-collector/1.0"
START_MS = 1672531200000                     # 2023-01-01, before Hyperliquid's first perp candle
DAY_MS = 86_400_000
DAY_US = pit.DAY_US
OVERLAP_DAYS = 3
PACE_S = 2.5
WAIT_429_S, WAIT_MAX_S = 60.0, 600.0         # the weight is counted per minute
HITS_429 = 3
RUN_MAX_S = 30 * 60
BATCH = 50                                   # perps between two writes
LIST_SHARE = 0.80
MIN_SHARE = 0.95
SHOWN = 20
VALUES = {"open": "o", "high": "h", "low": "l", "close": "c", "volume": "v"}
SCHEMA = {"coin": pl.Utf8, "ts_us": pl.Int64, **{c: pl.Float64 for c in VALUES}}
STORED = {**SCHEMA, "collected_us": pl.Int64, "known_us": pl.Int64, "backfilled": pl.Boolean}
FAILURES = (OSError, http.client.HTTPException, ValueError)


class Stopped(Exception):
    """The run ends here (rate limit, block or its time is up); the next run continues."""


# ---------------------------------------------------------------- the API

class Api:
    """POST to the public info endpoint: one request every PACE_S, 429, 403 and 418 as above, 5xx and network errors
    tried 3 times."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        self.opener, self.sleep, self.clock = opener or urllib.request.urlopen, sleep, clock
        self.last, self.hits, self.calls = -1e18, 0, 0
        self.end = clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def __call__(self, url: str, body: dict) -> object:
        tries = 0
        while True:
            self._wait(max(0.0, self.last + PACE_S - self.clock()))
            self.last = self.clock()
            self.calls += 1
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
                    "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"})
                with self.opener(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (403, 418):
                    raise Stopped(f"HTTP {e.code} from Hyperliquid (blocked for now)") from e
                if e.code == 429:
                    self.hits += 1
                    wait = max(WAIT_429_S, _seconds((e.headers or {}).get("Retry-After")))
                    if self.hits >= HITS_429 or wait > WAIT_MAX_S:
                        raise Stopped(f"HTTP 429 from Hyperliquid (its rate limit), number {self.hits}, "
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


# ---------------------------------------------------------------- the answers

def perps(meta: dict) -> list[dict]:
    """[{"coin", "delisted"}] in meta's order."""
    return [{"coin": u["name"], "delisted": bool(u.get("isDelisted"))} for u in (meta or {}).get("universe") or []
            if u.get("name")]


def candle_rows(coin: str, raw: list, now_ms: int) -> list[dict]:
    """The closed days of one candleSnapshot answer; the text of an error never holds a value of the answer."""
    if not isinstance(raw, list):
        raise ValueError("no list of candles")
    out = []
    for c in raw:
        try:
            t, r = int(c["t"]), {k: float(c[v]) for k, v in VALUES.items()}
        except (LookupError, TypeError, ValueError):
            raise ValueError("a candle without its fields") from None
        if c.get("s", coin) != coin:
            raise ValueError("a candle of another perp")
        if t % DAY_MS or not all(math.isfinite(x) for x in r.values()):
            raise ValueError("a candle that is no UTC day or no number")
        if t + DAY_MS <= now_ms:
            out.append({"coin": coin, "ts_us": t * 1000, **r})
    return out


# ---------------------------------------------------------------- one run

def stored(table: str = "candles") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=STORED) if df is None else df


def last_list() -> list[dict]:
    """The perps of the last run's meta.json."""
    p = pit.FREE / SOURCE / "meta.json"
    return json.loads(p.read_text(encoding="utf-8"))["perps"] if p.exists() else []


def _values(r: dict) -> tuple:
    return tuple(r[c] for c in VALUES)


def last_given(candles: pl.DataFrame, changed: pl.DataFrame) -> dict[tuple[str, int], tuple]:
    """{(coin, day): its values as the source last gave them} of the days a run reads again."""
    near = candles.filter(pl.col("ts_us") >= pl.col("ts_us").max().over("coin") - OVERLAP_DAYS * DAY_US)
    out = {(r["coin"], r["ts_us"]): _values(r) for r in near.iter_rows(named=True)}
    for r in changed.sort("collected_us").iter_rows(named=True):
        if (r["coin"], r["ts_us"]) in out:
            out[r["coin"], r["ts_us"]] = _values(r)
    return out


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None,
        coins: list[str] | None = None) -> dict:
    fetch = fetch or Api()
    clock = pit.now_us if now is None else lambda: now
    start = clock()
    side = not dry and coins is None                     # meta.json, health.json and the report
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    listed: list[dict] = []

    def meta() -> None:
        got, before = perps(fetch(API, {"type": "meta"})), len(last_list())
        if not got or len(got) < LIST_SHARE * before:
            raise ValueError(f"a list of {len(got)} perps after one of {before}, refused")
        listed.extend(p for p in got if coins is None or p["coin"] in coins)
        print(f"  {len(listed)} perps ({sum(p['delisted'] for p in listed)} delisted)", flush=True)
        if side:
            p = pit.FREE / SOURCE / "meta.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"at_us": start, "perps": listed}, indent=1), encoding="utf-8")
            os.replace(tmp, p)

    pit.step(errors, "meta", meta)
    df, changed = stored(), stored("changed")
    given = last_given(df, changed)
    last: dict[str, int] = {}
    for c, t in given:
        last[c] = max(t, last.get(c, t))
    todo = sorted((p["coin"] for p in listed if not p["delisted"]), key=lambda c: last.get(c, 0))
    todo += sorted((p["coin"] for p in listed if p["delisted"]), key=lambda c: last.get(c, 0))
    new: list[pl.DataFrame] = []
    diff: list[pl.DataFrame] = []
    failed: dict[str, str] = {}
    empty: list[str] = []
    read = 0

    def flush() -> None:
        nonlocal df, changed
        if new:
            fresh = pl.concat(new)
            pit.append(SOURCE, "candles", fresh, ["coin", "ts_us"], dry)
            df = pl.concat([df.select(list(STORED)), fresh])
            new.clear()
        if diff:
            fresh = pl.concat(diff)
            pit.append(SOURCE, "changed", fresh, ["coin", "ts_us", "collected_us"], dry)
            changed = pl.concat([changed.select(list(STORED)), fresh])
            diff.clear()

    try:
        for i, coin in enumerate(todo):
            since = last[coin] - OVERLAP_DAYS * DAY_US if coin in last else START_MS * 1000
            try:
                rows = candle_rows(coin, fetch(API, {"type": "candleSnapshot", "req": {
                    "coin": coin, "interval": "1d", "startTime": since // 1000, "endTime": start // 1000}}),
                    start // 1000)
            except Stopped as e:
                notes["stopped"] = f"{e}; {len(todo) - i} of {len(todo)} perps not read"
                break
            except FAILURES as e:
                failed[coin] = f"{type(e).__name__}: {e}"[:120]
                continue
            read += 1
            if not rows:
                empty.append(coin)
            rows = [r for r in rows if r["ts_us"] >= since]
            got = clock()
            late = pl.col("ts_us") + 2 * DAY_US < got
            for keep, to in (([r for r in rows if (coin, r["ts_us"]) not in given], new),
                             ([r for r in rows if given.get((coin, r["ts_us"]), _values(r)) != _values(r)], diff)):
                if keep:
                    d = pit.stamp(pl.DataFrame(keep, schema=SCHEMA).unique("ts_us", keep="first"), got)
                    if to is new:
                        d = d.with_columns(backfilled=late, known_us=pl.when(late).then(pl.col("ts_us") + DAY_US)
                                           .otherwise(pl.col("known_us")))
                    to.append(d.select(list(STORED)))
            if read % BATCH == 0:
                flush()
    finally:
        flush()
    if failed:
        notes["failed"] = f"{len(failed)} perps, " + "; ".join(f"{c} {e}" for c, e in list(failed.items())[:5])
    if empty:
        notes["empty"] = f"no closed day in the answer of {len(empty)} perps: {_names(empty)}"
    seen_now = changed.filter(pl.col("collected_us") >= start)
    if seen_now.height:
        notes["changed"] = (f"the source now gives {seen_now.height} stored candles with other values, the stored ones "
                            f"stay: {_names(set(seen_now['coin']))}")
    perp_list = listed or last_list()
    if side:
        pit.step(errors, "report", lambda: write_report(perp_list, df, changed, start) and None)
    doc = health(perp_list, df, changed, errors, notes, start, not side)
    return {**doc, "parts": 1 + len(listed), "read": read}


def _names(coins) -> str:
    s = sorted(coins)
    return ", ".join(s[:SHOWN]) + (f" and {len(s) - SHOWN} more" if len(s) > SHOWN else "")


# ---------------------------------------------------------------- health

def day_shares(listed: list[dict], df: pl.DataFrame, now: int, days: int = 7) -> dict[int, tuple[int, int]]:
    """{day: (live perps with its candle, expected)} of the last closed days, newest first. Every live perp is expected
    on the newest day, on an earlier one those that had started by then."""
    live = [p["coin"] for p in listed if not p["delisted"]]
    c = df.filter(pl.col("coin").is_in(live)).select("coin", "ts_us")
    first = c.group_by("coin").agg(pl.col("ts_us").min())["ts_us"].to_list()
    top = now // DAY_US * DAY_US - DAY_US
    return {d: (c.filter(pl.col("ts_us") == d)["coin"].n_unique(),
                len(live) if d == top else sum(f <= d for f in first))
            for d in (top - k * DAY_US for k in range(days))}


def health(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame, errors: dict[str, str], notes: dict[str, str],
           now: int, dry: bool = False) -> dict:
    """health.json: the newest day with MIN_SHARE of the live perps; gaps are the earlier ones of 7 days without."""
    shares = day_shares(listed, df, now)
    top = max(shares)
    good = [d for d, (have, n) in shares.items() if n and have >= MIN_SHARE * n]
    have, n = shares[top]
    if top not in good:
        errors["candles"] = (f"{pit.day_of(top)} {have} of {n} live perps (under {MIN_SHARE * 100:.0f} %)"
                             + (f"; {notes['stopped']}" if "stopped" in notes else ""))
    missing = [c for c in STORED if c not in df.columns]
    h = {"rows": df.height, "last_ts_us": max(good, default=None), "missing": missing, "schema_ok": not missing,
         "gaps": sum(m > 0 and d not in good for d, (_, m) in shares.items() if d != top),
         "backfilled": int(df["backfilled"].sum()), "live": n, "live_have": have, "changed": changed.height}
    return pit.write_health(SOURCE, {"candles": h}, errors, dry, notes)


# ---------------------------------------------------------------- the report

def spans(days: list[int]) -> list[str]:
    """The missing days between the first and the last of `days` (day numbers) as dates, runs as "from to to"."""
    out = []
    for a, b in zip(days, days[1:]):
        if b > a + 1:
            lo, hi = (str(pit.day_of(d * DAY_US)) for d in (a + 1, b - 1))
            out.append(lo if lo == hi else f"{lo} to {hi}")
    return out


def coverage(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame) -> list[dict]:
    """Per perp of the list, and per stored one no longer in it: dates and counts, no value."""
    days = {c: sorted({t // DAY_US for t in ts})
            for c, ts in df.group_by("coin").agg(pl.col("ts_us")).iter_rows()}
    moved = dict(changed.select("coin", "ts_us").unique().group_by("coin").len().iter_rows())
    state = {p["coin"]: "delisted" if p["delisted"] else "live" for p in listed}
    out = []
    for c in sorted({*state, *days}):
        d = days.get(c) or []
        out.append({"perp": c, "state": state.get(c, "not listed"), "days": len(d),
                    "first": str(pit.day_of(d[0] * DAY_US)) if d else None,
                    "last": str(pit.day_of(d[-1] * DAY_US)) if d else None,
                    "missing": d[-1] - d[0] + 1 - len(d) if d else 0, "missing_days": spans(d),
                    "changed": moved.get(c, 0)})
    return out


def changes(df: pl.DataFrame, changed: pl.DataFrame) -> list[dict]:
    """Per changed candle, newest first: perp, day, when it was seen and which fields differ from the stored one."""
    both = changed.join(df.select("coin", "ts_us", *(pl.col(c).alias(f"{c}_0") for c in VALUES)), on=["coin", "ts_us"])
    return [{"perp": r["coin"], "day": str(pit.day_of(r["ts_us"])), "seen": str(pit.day_of(r["collected_us"])),
             "fields": ", ".join(c for c in VALUES if r[c] != r[f"{c}_0"]) or "back to the stored values"}
            for r in both.sort(["collected_us", "coin", "ts_us"], descending=[True, False, True]).iter_rows(named=True)]


def _top(rows: list[dict], cols: list[str]) -> str:
    """The first SHOWN rows as a table, and how many there are when that is not all."""
    if not rows:
        return "None.\n"
    more = f"The first {SHOWN} of {len(rows)}; all in latest.json.\n\n" if len(rows) > SHOWN else ""
    return more + report.table(rows[:SHOWN], cols)


def write_report(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame, now: int) -> dict:
    rows, moved = coverage(listed, df, changed), changes(df, changed)
    n = {s: sum(r["state"] == s for r in rows) for s in ("live", "delisted", "not listed")}
    shares = day_shares(listed, df, now)
    top = max(shares)
    yesterday = str(pit.day_of(top))
    have, live = shares[top]
    good = bool(live) and have >= MIN_SHARE * live
    lack = [r["perp"] for r in rows if r["state"] == "live" and r["last"] != yesterday]
    none = [r["perp"] for r in rows if not r["days"]]
    holes = sorted((r for r in rows if r["missing"]), key=lambda r: (-r["missing"], r["perp"]))
    gone = sorted((r for r in rows if r["state"] == "delisted" and r["last"]), key=lambda r: (r["last"], r["perp"]),
                  reverse=True)
    n_moved = sum(r["changed"] for r in rows)
    total = sum(r["missing"] for r in rows)
    head = (f"{have} of {live} live perps have the candle of {yesterday}; {total} missing days in {len(holes)} perps, "
            f"{n_moved} changed candles.")
    ends = [min((r["first"] for r in rows if r["first"]), default="none"),
            max((r["last"] for r in rows if r["last"]), default="none")]
    text = "\n".join([
        "# Hyperliquid perps: daily candles", "", f"{pit.day_of(now)}. {head}", "",
        "Counts and dates only (results/hl_perps_1d_job_prereg.md). A day is a UTC day. The first stored day is not a "
        "listing day.", "",
        report.table([
            {"count": "perps live", "value": n["live"]},
            {"count": "perps delisted", "value": n["delisted"]},
            {"count": "stored, no longer in the venue's list", "value": n["not listed"]},
            {"count": "daily candles stored", "value": df.height},
            {"count": "first and last stored day", "value": " to ".join(ends)},
            {"count": f"live without the candle of {yesterday}", "value": ", ".join([str(len(lack)), *lack[:SHOWN]])},
            {"count": "without any stored candle", "value": ", ".join([str(len(none)), *none[:SHOWN]])},
        ], ["count", "value"]),
        "## Missing days between a perp's first and last stored day", "",
        _top([{**r, "which": "; ".join(r["missing_days"][:5]) + (" and more" if len(r["missing_days"]) > 5 else "")}
              for r in holes], ["perp", "state", "first", "last", "missing", "which"]),
        "## Changed candles", "",
        "The venue gave other values for a day already stored; the stored candle stays, the new one is in "
        "changed.parquet.\n",
        _top(moved, ["perp", "day", "seen", "fields"]),
        "## Delisted perps, by last day", "",
        _top(gone, ["perp", "first", "last", "days"]),
    ])
    items = [{"label": "Live perps", "value": str(n["live"])},
             {"label": "Yesterday's candles", "value": f"{have} of {live}", "status": "ok" if good else "bad"},
             {"label": "Missing days", "value": str(total)}, {"label": "Changed candles", "value": str(n_moved)}]
    data = {**report.feed_header("Hyperliquid daily candles", "ok" if good else "watch", head, items, now // 1000),
            "live": n["live"], "delisted": n["delisted"], "not_listed": n["not listed"], "candles": df.height,
            "yesterday": yesterday, "without_yesterday": lack, "without_candles": none, "perps": rows,
            "changed": moved}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    ap.add_argument("--coins", help="comma separated perps (no meta.json, health.json or report is then written)")
    a = ap.parse_args(argv)
    if a.what == "report":
        write_report(last_list(), stored(), stored("changed"), pit.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, api, coins=a.coins.split(",") if a.coins else None)
    for k, v in {**doc["errors"], **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["read"] else 1


if __name__ == "__main__":
    sys.exit(main())
