"""Hourly candles of every Hyperliquid perp, live and delisted, public endpoint only, a daily job
(results/hl_perps_1h_job_prereg.md). Data only. The API keeps the newest 5,000 candles of a perp: a live perp's hour is
gone after about 208 days, a delisted one keeps its last ones.

    python -m lab.collect.hl_perps_1h            one run: `meta`, every perp's candles, health.json, the report
    python -m lab.collect.hl_perps_1h report     the report only (reports/hl_perps_1h/latest.md)
    python -m lab.collect.hl_perps_1h --coins PAXG   only these perps' candles (no meta.json, health.json or report)
    python -m lab.collect.hl_perps_1h --dry-run  fetch and print counts, write nothing

A run (job free-hl-perps-1h, 01:55 UTC) is lab.collect.hl_perps_1d's at 1h, with its client, its 429 rule and its order
(live perps first, the ones longest behind before the others, so a cut run goes on where it is needed). A perp without
stored hours is asked for everything, else from OVERLAP_H before its newest stored hour, or from before its oldest missed
hour the venue still has. Polite: a snapshot weighs 20 and 1 per 60 candles and blocks the next request for its own weight
at WEIGHT_MIN a minute, so any 60 s stay under 400 of the 1,200 an address has. About 84 minutes for the first run, 17
for a later one, RUN_MAX_S at most. What was read is stored.

Under $PYTHIA_FREE/hl_perps_1h/ (lab.collect.pit, the first value seen stays):
  candles.parquet  coin, ts_us (the hour's start), open, high, low, close, volume (base units), collected_us, known_us,
                   backfilled (read later than LATE_H after its close; then known_us is the close). Closed hours
  changed.parquet  a stored hour the source now gives with other values than it last did: the candle as given now,
                   collected_us when that was seen. The stored candle is not touched
  empty.parquet    coin, ts_us, collected_us: an hour the venue gave no candle for, with candles before and after it in
                   the same answer. A candle that comes later is stored and counts instead
  meta.json        the perps at the last run, each with the time of its last answer (read_us)
  health.json      the feeds row hl-perps-1h: red under MIN_SHARE of the live perps with all of yesterday's hours, and
                   on a missed hour (neither a candle nor empty) between a perp's first and last stored one

An hour without trades has no candle until the perp's next trade; then the venue gives it with volume 0 (seen on HMSTR,
2026-12-26). So a quiet perp's newest hours are waiting, counted apart and read by the next run; they do not count as had,
so a venue that stands still goes red.

The report, the health file and the log hold counts and dates only, never a price. No book, bot or engine reads it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime
from typing import Callable

import polars as pl

from .. import report
from . import hl_perps_1d as D
from . import pit

SOURCE = "hl_perps_1h"
HOUR_MS = 3_600_000
HOUR_US = pit.HOUR_US
DAY_US = pit.DAY_US
KEPT = 5000                                  # candles of a perp the API gives, the newest ones
OVERLAP_H = 6
LATE_H = 48
WEIGHT_MIN = 290.0                           # with the dearest answer (104) under 400 in any 60 s
WEIGHT, PER_WEIGHT = 20, 60
RUN_MAX_S = 110 * 60                         # from 01:55 it ends before the paper books' 04:00
BATCH = 25                                   # perps between two writes
MIN_SHARE = 0.95
BACKUP_LINE = "- free/hl_perps_1h"
VALUES, SCHEMA, STORED = D.VALUES, D.SCHEMA, D.STORED
KEY = {"coin": pl.Utf8, "ts_us": pl.Int64}
EMPTY = {**KEY, "collected_us": pl.Int64}


class Api(D.Api):
    """hl_perps_1d's client, paced by weight: every request, a repeated one too, blocks the next for what it weighed."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        super().__init__(opener, sleep, clock)
        self.open, self.opener = self.opener, self._paced
        self.ready, self.end = -1e18, clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise D.Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def _paced(self, req, timeout):
        self._wait(max(0.0, self.ready - self.clock()))
        self.ready = self.clock() + WEIGHT * 60 / WEIGHT_MIN
        return self.open(req, timeout=timeout)

    def __call__(self, url: str, body: dict) -> object:
        got = super().__call__(url, body)
        if isinstance(got, list):
            self.ready += math.ceil(len(got) / PER_WEIGHT) * 60 / WEIGHT_MIN
        return got


# ---------------------------------------------------------------- the answers

def candle_rows(coin: str, raw: list, now_ms: int) -> tuple[list[dict], list[int]]:
    """The closed hours of one candleSnapshot answer, and the hours without a candle between two of its candles (the
    open one included); the text of an error never holds a value of the answer."""
    if not isinstance(raw, list):
        raise ValueError("no list of candles")
    out: dict[int, dict] = {}
    seen = set()
    for c in raw:
        try:
            t, r = int(c["t"]), {k: float(c[v]) for k, v in VALUES.items()}
        except (LookupError, TypeError, ValueError):
            raise ValueError("a candle without its fields") from None
        if c.get("s", coin) != coin:
            raise ValueError("a candle of another perp")
        if t % HOUR_MS or not all(math.isfinite(x) for x in r.values()):
            raise ValueError("a candle that is no UTC hour or no number")
        seen.add(t)
        if t + HOUR_MS <= now_ms:
            out.setdefault(t, {"coin": coin, "ts_us": t * 1000, **r})
    ts = sorted(seen)
    none = [t * 1000 for a, b in zip(ts, ts[1:]) for t in range(a + HOUR_MS, b, HOUR_MS) if t + HOUR_MS <= now_ms]
    return [out[t] for t in sorted(out)], none


# ---------------------------------------------------------------- the store

def stored(table: str = "candles") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=EMPTY if table == "empty" else STORED) if df is None else df


def last_list() -> list[dict]:
    """The perps of the last run's meta.json."""
    p = pit.FREE / SOURCE / "meta.json"
    return json.loads(p.read_text(encoding="utf-8"))["perps"] if p.exists() else []


def write_list(at_us: int, perps: list[dict]) -> None:
    p = pit.FREE / SOURCE / "meta.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"at_us": at_us, "perps": perps}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def waiting(listed: list[dict], df: pl.DataFrame) -> dict[str, int]:
    """{live perp: closed hours after its newest stored one at its last answer}, those with any."""
    last = dict(df.group_by("coin").agg(pl.col("ts_us").max()).iter_rows())
    out = {p["coin"]: p["read_us"] // HOUR_US - 1 - last[p["coin"]] // HOUR_US for p in listed
           if not p["delisted"] and p.get("read_us") and p["coin"] in last}
    return {c: n for c, n in out.items() if n > 0}


def quiet(df: pl.DataFrame, empty: pl.DataFrame) -> pl.DataFrame:
    """The hours the venue gave no candle for, without those whose candle came later."""
    return empty.select(list(KEY)).unique().join(df.select(list(KEY)), on=list(KEY), how="anti")


def missed(df: pl.DataFrame, empty: pl.DataFrame) -> pl.DataFrame:
    """Per run of missed hours inside a perp's history (no candle, not empty): coin, from_us, to_us, hours."""
    have = pl.concat([df.select(list(KEY)), quiet(df, empty)]).sort("coin", "ts_us")
    return (have.with_columns(before=pl.col("ts_us").shift(1).over("coin"))
            .filter(pl.col("ts_us") - pl.col("before") > HOUR_US)
            .select("coin", from_us=pl.col("before") + HOUR_US, to_us=pl.col("ts_us") - HOUR_US,
                    hours=(pl.col("ts_us") - pl.col("before")) // HOUR_US - 1))


def starts(df: pl.DataFrame, empty: pl.DataFrame, live: set[str], now: int) -> dict[str, int]:
    """{coin: the hour a run asks it from} of the perps with stored hours."""
    last = dict(df.group_by("coin").agg(pl.col("ts_us").max()).iter_rows())
    out = {c: t - OVERLAP_H * HOUR_US for c, t in last.items()}
    for c, a, b, _ in missed(df, empty).iter_rows():
        if b >= (now if c in live else last[c]) - KEPT * HOUR_US:              # the venue still has some of it
            out[c] = min(out[c], a - HOUR_US)
    return out


def last_given(df: pl.DataFrame, changed: pl.DataFrame, since: dict[str, int]) -> dict[tuple[str, int], tuple]:
    """{(coin, hour): its values as the source last gave them} of the hours a run reads again."""
    s = pl.DataFrame({"coin": list(since), "since": list(since.values())}, schema={"coin": pl.Utf8, "since": pl.Int64})
    near = df.join(s, on="coin").filter(pl.col("ts_us") >= pl.col("since"))
    out = {(r["coin"], r["ts_us"]): D._values(r) for r in near.iter_rows(named=True)}
    for r in changed.sort("collected_us").iter_rows(named=True):
        if (r["coin"], r["ts_us"]) in out:
            out[r["coin"], r["ts_us"]] = D._values(r)
    return out


# ---------------------------------------------------------------- one run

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
        got, before = D.perps(fetch(D.API, {"type": "meta"})), {p["coin"]: p.get("read_us") for p in last_list()}
        if not got or len(got) < D.LIST_SHARE * len(before):
            raise ValueError(f"a list of {len(got)} perps after one of {len(before)}, refused")
        listed.extend({**p, "read_us": before.get(p["coin"])} for p in got if coins is None or p["coin"] in coins)
        print(f"  {len(listed)} perps ({sum(p['delisted'] for p in listed)} delisted)", flush=True)
        if side:
            write_list(start, listed)

    pit.step(errors, "meta", meta)
    tables = {t: stored(t) for t in ("candles", "changed", "empty")}
    last = dict(tables["candles"].group_by("coin").agg(pl.col("ts_us").max()).iter_rows())
    asked = starts(tables["candles"], tables["empty"], {p["coin"] for p in listed if not p["delisted"]}, start)
    given = last_given(tables["candles"], tables["changed"], asked)
    todo = sorted(listed, key=lambda p: (p["delisted"], last.get(p["coin"], 0)))
    new: dict[str, list[pl.DataFrame]] = {t: [] for t in tables}
    failed: dict[str, str] = {}
    empty: list[str] = []
    read = 0

    def flush() -> None:
        for t, parts in new.items():
            if parts:
                keys = [*KEY, "collected_us"] if t == "changed" else list(KEY)
                fresh = pl.concat(parts)
                pit.append(SOURCE, t, fresh, keys, dry)
                tables[t] = pl.concat([tables[t].select(fresh.columns), fresh])
                parts.clear()

    try:
        for i, perp in enumerate(todo):
            coin = perp["coin"]
            since = asked.get(coin, D.START_MS * 1000)
            try:
                rows, none = candle_rows(coin, fetch(D.API, {"type": "candleSnapshot", "req": {
                    "coin": coin, "interval": "1h", "startTime": since // 1000, "endTime": start // 1000}}),
                    start // 1000)
            except D.Stopped as e:
                notes["stopped"] = f"{e}; {len(todo) - i} of {len(todo)} perps not read"
                break
            except D.FAILURES as e:
                failed[coin] = f"{type(e).__name__}: {e}"[:120]
                continue
            read += 1
            perp["read_us"] = start
            if not rows:
                empty.append(coin)
            rows = [r for r in rows if r["ts_us"] >= since]
            got = clock()
            late = pl.col("ts_us") + (1 + LATE_H) * HOUR_US < got
            for keep, to in (([r for r in rows if (coin, r["ts_us"]) not in given], "candles"),
                             ([r for r in rows if given.get((coin, r["ts_us"]), D._values(r)) != D._values(r)],
                              "changed")):
                if keep:
                    d = pit.stamp(pl.DataFrame(keep, schema=SCHEMA), got)
                    if to == "candles":
                        d = d.with_columns(backfilled=late, known_us=pl.when(late).then(pl.col("ts_us") + HOUR_US)
                                           .otherwise(pl.col("known_us")))
                    new[to].append(d.select(list(STORED)))
            none = [t for t in none if t >= since and (coin, t) not in given]
            if none:
                new["empty"].append(pl.DataFrame({"coin": coin, "ts_us": none, "collected_us": got}, schema=EMPTY))
            if read % BATCH == 0:
                flush()
    finally:
        flush()
    df, changed, none_us = tables["candles"], tables["changed"], tables["empty"]
    if failed:
        notes["failed"] = f"{len(failed)} perps, " + "; ".join(f"{c} {e}" for c, e in list(failed.items())[:5])
    if empty:
        notes["empty"] = f"no closed hour in the answer of {len(empty)} perps: {D._names(empty)}"
    seen_now = changed.filter(pl.col("collected_us") >= start)
    if seen_now.height:
        notes["changed"] = (f"the source now gives {seen_now.height} stored candles with other values, the stored ones "
                            f"stay: {D._names(set(seen_now['coin']))}")
    perp_list = listed or last_list()
    if side:
        if listed:
            write_list(start, listed)
        pit.step(errors, "report", lambda: write_report(perp_list, df, changed, none_us, start) and None)
    doc = health(perp_list, df, changed, none_us, errors, notes, start, not side)
    return {**doc, "parts": 1 + len(listed), "read": read}


# ---------------------------------------------------------------- health

def full_days(listed: list[dict], df: pl.DataFrame, empty: pl.DataFrame, now: int,
              days: int = 7) -> dict[int, tuple[list[str], int]]:
    """{day: (live perps lacking an hour of it, live perps expected)} of the last closed days, newest first. A perp is
    expected from its first stored hour on, one without any on every day; an empty hour counts as had."""
    live = [p["coin"] for p in listed if not p["delisted"]]
    first = dict(df.group_by("coin").agg(pl.col("ts_us").min()).iter_rows())
    top = now // DAY_US * DAY_US - DAY_US
    have = pl.concat([df.select(list(KEY)), quiet(df, empty)]).filter(pl.col("ts_us") >= top - (days - 1) * DAY_US)
    count = {(c, d): n for c, d, n in have.group_by("coin", pl.col("ts_us") // DAY_US * DAY_US).len().iter_rows()}
    out = {}
    for d in (top - k * DAY_US for k in range(days)):
        due = {c: min(24, (d + DAY_US - first.get(c, d)) // HOUR_US) for c in live if first.get(c, d) < d + DAY_US}
        out[d] = (sorted(c for c, n in due.items() if count.get((c, d), 0) < n), len(due))
    return out


def _good(lack: list[str], n: int) -> bool:
    return n > 0 and n - len(lack) >= MIN_SHARE * n


def health(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame, empty: pl.DataFrame, errors: dict[str, str],
           notes: dict[str, str], now: int, dry: bool = False) -> dict:
    """health.json: the last hour of the newest day MIN_SHARE of the live perps have whole; gaps are the hours missed in
    the last 7 days, each once."""
    shares = full_days(listed, df, empty, now)
    top = max(shares)
    lack, n = shares[top]
    wait = waiting(listed, df)
    good = [d for d, s in shares.items() if _good(*s)]
    if top not in good:
        errors["candles"] = (f"{pit.day_of(top)} whole for {n - len(lack)} of {n} live perps (under "
                             f"{MIN_SHARE * 100:.0f} %), {len(set(lack) & set(wait))} of the others answered without a "
                             "newer candle" + (f"; {notes['stopped']}" if "stopped" in notes else ""))
    holes = missed(df, empty)
    if holes.height:
        errors["holes"] = (f"{holes['hours'].sum()} missed hours inside {holes['coin'].n_unique()} perps: "
                           f"{D._names(set(holes['coin']))}")
    week = {t for _, a, b, _ in holes.iter_rows() for t in range(max(a, now // HOUR_US * HOUR_US - pit.GAP_WINDOW_US),
                                                                b + 1, HOUR_US)}
    lacks = [c for c in STORED if c not in df.columns]
    h = {"rows": df.height, "last_ts_us": max(good) + 23 * HOUR_US if good else None, "missing": lacks,
         "schema_ok": not lacks, "gaps": len(week), "backfilled": int(df["backfilled"].sum()), "live": n,
         "live_have": n - len(lack), "changed": changed.height, "missed_hours": int(holes["hours"].sum()),
         "empty_hours": quiet(df, empty).height, "waiting": len(wait)}
    return pit.write_health(SOURCE, {"candles": h}, errors, dry, notes)


# ---------------------------------------------------------------- the report

def hour_of(ts_us: int) -> str:
    return datetime.fromtimestamp(ts_us / 1e6, pit.UTC).strftime("%Y-%m-%d %H:%M")


def coverage(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame, empty: pl.DataFrame) -> list[dict]:
    """Per perp of the list, and per stored one no longer in it: dates and counts, no value."""
    have = {c: (a, b, n) for c, a, b, n in df.group_by("coin").agg(
        pl.col("ts_us").min(), pl.col("ts_us").max().alias("b"), pl.len().alias("n")).iter_rows()}
    moved = dict(changed.select(list(KEY)).unique().group_by("coin").len().iter_rows())
    wait = waiting(listed, df)
    none = dict(quiet(df, empty).group_by("coin").len().iter_rows())
    holes: dict[str, list] = {}
    for c, a, b, n in missed(df, empty).iter_rows():
        holes.setdefault(c, []).append((hour_of(a) if a == b else f"{hour_of(a)} to {hour_of(b)}", n))
    state = {p["coin"]: "delisted" if p["delisted"] else "live" for p in listed}
    out = []
    for c in sorted({*state, *have}):
        a, b, n = have.get(c, (None, None, 0))
        out.append({"perp": c, "state": state.get(c, "not listed"), "hours": n, "first": hour_of(a) if n else None,
                    "last": hour_of(b) if n else None, "missed": sum(k for _, k in holes.get(c, [])),
                    "missed_hours": [w for w, _ in holes.get(c, [])], "empty": none.get(c, 0),
                    "waiting": wait.get(c, 0), "changed": moved.get(c, 0)})
    return out


def changes(df: pl.DataFrame, changed: pl.DataFrame) -> list[dict]:
    """Per changed candle, newest first: perp, hour, when it was seen and which fields differ from the stored one."""
    both = changed.join(df.select(*KEY, *(pl.col(c).alias(f"{c}_0") for c in VALUES)), on=list(KEY))
    return [{"perp": r["coin"], "hour": hour_of(r["ts_us"]), "seen": str(pit.day_of(r["collected_us"])),
             "fields": ", ".join(c for c in VALUES if r[c] != r[f"{c}_0"]) or "back to the stored values"}
            for r in both.sort(["collected_us", "coin", "ts_us"], descending=[True, False, True]).iter_rows(named=True)]


def mb_a_day(df: pl.DataFrame, day: int) -> float:
    """The folder's parquet bytes per stored candle times the candles of `day`, in MB."""
    size = sum(p.stat().st_size for p in (pit.FREE / SOURCE).glob("*.parquet"))
    n = df.filter(pl.col("ts_us").is_between(day, day + DAY_US, closed="left")).height
    return size / df.height * n / 1e6 if df.height else 0.0


def write_report(listed: list[dict], df: pl.DataFrame, changed: pl.DataFrame, empty: pl.DataFrame, now: int) -> dict:
    rows, moved = coverage(listed, df, changed, empty), changes(df, changed)
    n = {s: sum(r["state"] == s for r in rows) for s in ("live", "delisted", "not listed")}
    shares = full_days(listed, df, empty, now)
    top = max(shares)
    yesterday = str(pit.day_of(top))
    lack, live = shares[top]
    none = [r["perp"] for r in rows if not r["hours"]]
    holes = sorted((r for r in rows if r["missed"]), key=lambda r: (-r["missed"], r["perp"]))
    wait = sorted((r for r in rows if r["waiting"]), key=lambda r: (-r["waiting"], r["perp"]))
    still = sorted((r for r in rows if r["empty"]), key=lambda r: (-r["empty"], r["perp"]))
    gone = sorted((r for r in rows if r["state"] == "delisted" and r["last"]), key=lambda r: (r["last"], r["perp"]),
                  reverse=True)
    n_missed, n_empty, n_moved = (sum(r[k] for r in rows) for k in ("missed", "empty", "changed"))
    mb = mb_a_day(df, top)
    good = _good(lack, live)
    head = (f"{live - len(lack)} of {live} live perps have every hour of {yesterday}; {n_missed} missed hours in "
            f"{len(holes)} perps, {n_empty} hours without a candle at the venue, {n_moved} changed candles.")
    ends = [min((r["first"] for r in rows if r["first"]), default="none"),
            max((r["last"] for r in rows if r["last"]), default="none")]
    text = "\n".join([
        "# Hyperliquid perps: hourly candles", "", f"{pit.day_of(now)}. {head}", "",
        "Counts and dates only (results/hl_perps_1h_job_prereg.md). An hour is named by its start, UTC. The venue keeps a "
        "perp's newest 5,000 candles, so the first stored hour is not a listing hour.", "",
        report.table([
            {"count": "perps live", "value": n["live"]},
            {"count": "perps delisted", "value": n["delisted"]},
            {"count": "stored, no longer in the venue's list", "value": n["not listed"]},
            {"count": "hourly candles stored", "value": df.height},
            {"count": "first and last stored hour", "value": " to ".join(ends)},
            {"count": f"live without every hour of {yesterday}",
             "value": ", ".join([str(len(lack)), *lack[:D.SHOWN]])},
            {"count": "of them answered, the venue had no newer candle yet",
             "value": len(set(lack) & {r["perp"] for r in wait})},
            {"count": "without any stored candle", "value": ", ".join([str(len(none)), *none[:D.SHOWN]])},
            {"count": "MB a day", "value": f"{mb:.2f}"},
        ], ["count", "value"]),
        "## Missed hours between a perp's first and last stored hour", "",
        "Neither a candle nor an answer that shows the venue has none. The next run asks again.\n",
        D._top([{**r, "which": "; ".join(r["missed_hours"][:5]) + (" and more" if len(r["missed_hours"]) > 5 else "")}
                for r in holes], ["perp", "state", "first", "last", "missed", "which"]),
        "## Hours the venue gave no candle for", "",
        "An answer had candles before and after them. Not missed, not red.\n",
        D._top(still, ["perp", "state", "hours", "empty"]),
        "## Live perps whose newest hours wait for a trade", "",
        "The venue gives an hour without trades only after the perp's next trade; the next run reads it.\n",
        D._top(wait, ["perp", "last", "waiting"]),
        "## Changed candles", "",
        "The venue gave other values for an hour already stored; the stored candle stays, the new one is in "
        "changed.parquet.\n",
        D._top(moved, ["perp", "hour", "seen", "fields"]),
        "## Delisted perps, by last hour", "",
        D._top(gone, ["perp", "first", "last", "hours"]),
        "## Backup", "",
        "This folder is not in the server's backup and a live perp's hours cannot be read again after about 208 days. The "
        f"line for `backup: include:` in research/ops/jobs.yaml, if the owner wants it: `{BACKUP_LINE}`", "",
    ])
    ok = good and not holes
    items = [{"label": "Live perps", "value": str(n["live"])},
             {"label": "Yesterday whole", "value": f"{live - len(lack)} of {live}", "status": "ok" if good else "bad"},
             {"label": "Missed hours", "value": str(n_missed), "status": "bad" if holes else "ok"},
             {"label": "Changed candles", "value": str(n_moved)}]
    data = {**report.feed_header("Hyperliquid hourly candles", "ok" if ok else "watch", head, items, now // 1000),
            "live": n["live"], "delisted": n["delisted"], "not_listed": n["not listed"], "candles": df.height,
            "yesterday": yesterday, "without_yesterday": lack, "without_candles": none, "mb_a_day": round(mb, 3),
            "missed_hours": n_missed, "empty_hours": n_empty, "perps": rows, "changed": moved}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    ap.add_argument("--coins", help="comma separated perps (no meta.json, health.json or report is then written)")
    a = ap.parse_args(argv)
    if a.what == "report":
        write_report(last_list(), stored(), stored("changed"), stored("empty"), pit.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, api, coins=a.coins.split(",") if a.coins else None)
    for k, v in {**doc["errors"], **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["read"] else 1


if __name__ == "__main__":
    sys.exit(main())
