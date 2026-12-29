"""Hourly candles of Hyperliquid's HIP-3 markets, and daily ones for the longer past, public endpoint only, a daily job
(results/hip3_hours_job_prereg.md). Data only. The API keeps the newest 5,000 candles of a market, so a live one's hour is
gone after about 208 days.

    python -m lab.collect.hip3_1h            one run: every market's hours, the days of DAYS_A_RUN, health.json, the report
    python -m lab.collect.hip3_1h report     the report only (reports/hip3_1h/latest.md)
    python -m lab.collect.hip3_1h --coins xyz:GOLD   only these markets (no meta.json, health.json or report)
    python -m lab.collect.hip3_1h --dry-run  fetch and print counts, write nothing

Markets: those on any HIP-3 dex with MIN_VOLUME of day volume in any hour of lab.collect.hip3's ctx.parquet known at the
start, never dropped again once in (meta.json keeps them). `coin` is the full name, `dex` stands beside it.

A run (job free-hip3-1h, 07:02 UTC) is lab.collect.hl_perps_1h's, with its rows, its overlap and its order (live markets
first, the ones longest behind before the others, so a cut run goes on where it is needed), then the days of the
DAYS_A_RUN markets read longest ago. One request every 2.5 s; an answer of more than 60 candles, and any after QUIET_S,
blocks the next one for its own weight at WEIGHT_MIN a minute. A 429 waits, the third stops the run, and so does RUN_MAX_S.
What was read is stored.

Under $PYTHIA_FREE/hip3_1h/ (lab.collect.pit, the first value seen stays):
  candles.parquet       coin, ts_us (the hour's start), dex, open, high, low, close, volume (base units), collected_us,
                        known_us, backfilled (read later than 48 h after its close; then known_us is the close)
  changed.parquet       a stored hour the source now gives with other values than it last did, as given now
  empty.parquet         coin, ts_us, collected_us: an hour the venue left out between two candles of one answer
  days.parquet, days_changed.parquet   the same for the 1d candles, ts_us the day's 00:00 UTC
  meta.json             the markets, since when they are in, and the time of their last answers (read_us, days_us)
  health.json           the feeds row hip3-1h: red under MIN_SHARE of the live markets with all of yesterday's hours, and on a
                        missed hour (neither a candle nor empty) between a market's first and last stored one

An hour without trades has a candle with volume 0, but only after the market's next trade. A market whose newest hours
wait for one is quiet, and leaves the share, only when its day volume in ctx.parquet did not rise after its newest candle
either; else it is lacking.

The report, the health file and the log hold counts and dates only, never a price. No book, bot or engine reads it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from typing import Callable

import polars as pl

from .. import report
from . import hl_perps_1d as D
from . import hl_perps_1h as H
from . import pit

SOURCE = "hip3_1h"
HOUR_US, DAY_US = pit.HOUR_US, pit.DAY_US
MIN_VOLUME = 1e6                             # USD in the venue's last 24 hours
DAYS_A_RUN = 40                              # days do not expire, so they take turns
QUIET_S = 12 * 60                            # from 07:02 until just before free-hyperliquid at :15
WEIGHT_MIN = 290.0
RUN_MAX_S = 30 * 60
BATCH = 25                                   # answers between two writes
MIN_SHARE = 0.95
RISE = 0.01                                  # USD of day volume, over the last digit's noise
BACKUP_LINE = "- free/hip3_1h"
KEY, VALUES = H.KEY, D.VALUES
STORED = {**KEY, "dex": pl.Utf8, **{c: pl.Float64 for c in VALUES}, "collected_us": pl.Int64, "known_us": pl.Int64,
          "backfilled": pl.Boolean}
TABLES = {"candles": STORED, "changed": STORED, "empty": H.EMPTY, "days": STORED, "days_changed": STORED}
CTX = {**KEY, "dex": pl.Utf8, "day_ntl_vlm": pl.Float64, "delisted": pl.Boolean, "collected_us": pl.Int64,
       "known_us": pl.Int64}


class Api(D.Api):
    """hl_perps_1d's client at one request every 2.5 s, slower after a dear answer and in the minutes of other jobs."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        super().__init__(opener, sleep, clock)
        self.ready, self.quiet, self.end = -1e18, clock() + QUIET_S, clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise D.Stopped(f"the run's {RUN_MAX_S // 60} minutes are up")
        if s > 0:
            self.sleep(s)

    def __call__(self, url: str, body: dict) -> object:
        self._wait(max(0.0, self.ready - self.clock()))
        got = super().__call__(url, body)
        sixties = math.ceil(len(got) / H.PER_WEIGHT) if isinstance(got, list) else 0
        if sixties > 1 or self.last >= self.quiet:
            self.ready = self.last + (H.WEIGHT + sixties) * 60 / WEIGHT_MIN
        return got


# ---------------------------------------------------------------- the markets

def contexts(now: int) -> pl.DataFrame:
    """What lab.collect.hip3 had stored of every market by `now`."""
    p = pit.path("hip3", "ctx")
    if not p.exists():
        return pl.DataFrame(schema=CTX)
    return pl.read_parquet(p, columns=list(CTX)).filter(pl.col("known_us") <= now).select(list(CTX))


def markets(ctx: pl.DataFrame, before: list[dict]) -> list[dict]:
    """The markets that ever met MIN_VOLUME, those of the last list always among them: coin, dex, delisted (or gone from
    the newest 24 hours of ctx), since_us (the hour it first met the bar), read_us and days_us (its last answers)."""
    out = {m["coin"]: dict(m) for m in before}
    met = ctx.filter(pl.col("day_ntl_vlm") >= MIN_VOLUME).group_by("coin", "dex").agg(pl.col("ts_us").min())
    for coin, dex, since in met.sort("coin").iter_rows():
        out.setdefault(coin, {"coin": coin, "dex": dex, "since_us": since, "read_us": None, "days_us": None})
    if ctx.height:
        now_there = ctx.filter(pl.col("ts_us") > pl.col("ts_us").max() - DAY_US).sort("ts_us")
        state = dict(now_there.group_by("coin").agg(pl.col("delisted").last()).iter_rows())
        for m in out.values():
            m["delisted"] = bool(state.get(m["coin"], True))
    return [out[c] for c in sorted(out)]


def quiet(listed: list[dict], df: pl.DataFrame, ctx: pl.DataFrame) -> dict[str, int]:
    """{live market: its newest stored hour} of those that answered without a newer candle and did not trade since: at
    least two readings of the venue's day volume between that hour's end and the answer, and no rise. Without readings
    nothing shows it, so the market counts as lacking."""
    wait = H.waiting(listed, df)
    last = {c: t for c, t in df.group_by("coin").agg(pl.col("ts_us").max()).iter_rows() if c in wait}
    span = pl.DataFrame([(m["coin"], last[m["coin"]] + HOUR_US, m["read_us"]) for m in listed if m["coin"] in last],
                        schema={"coin": pl.Utf8, "end": pl.Int64, "read": pl.Int64}, orient="row")
    seen = (ctx.join(span, on="coin").filter(pl.col("collected_us").is_between("end", "read")).sort("coin", "ts_us")
            .group_by("coin").agg(n=pl.len(), rise=pl.col("day_ntl_vlm").diff().max()))
    return {c: last[c] for c, n, rise in seen.iter_rows() if n > 1 and rise is not None and rise <= RISE}


# ---------------------------------------------------------------- the store

def stored(table: str = "candles") -> pl.DataFrame:
    df = pit.read(SOURCE, table)
    return pl.DataFrame(schema=TABLES[table]) if df is None else df


def last_list() -> list[dict]:
    """The markets of the last run's meta.json."""
    p = pit.FREE / SOURCE / "meta.json"
    return json.loads(p.read_text(encoding="utf-8"))["markets"] if p.exists() else []


def write_list(at_us: int, listed: list[dict]) -> None:
    p = pit.FREE / SOURCE / "meta.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"at_us": at_us, "markets": listed}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------- one run

def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None,
        coins: list[str] | None = None) -> dict:
    fetch = fetch or Api()
    clock = pit.now_us if now is None else lambda: now
    start = clock()
    side = not dry and coins is None                     # meta.json, health.json and the report
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    listed = last_list()
    ctx = pl.DataFrame(schema=CTX)

    def choose() -> None:
        nonlocal listed, ctx
        ctx = contexts(start)
        if not ctx.height:
            raise ValueError("no stored hour in free/hip3/ctx.parquet")
        listed = markets(ctx, listed)

    pit.step(errors, "markets", choose)
    if coins is not None:
        listed = [m for m in listed if m["coin"] in coins]
    print(f"  {len(listed)} markets ({sum(m['delisted'] for m in listed)} delisted or gone)", flush=True)
    if side:
        write_list(start, listed)
    tables = {t: stored(t) for t in TABLES}
    df, days = tables["candles"], tables["days"]
    last = dict(df.group_by("coin").agg(pl.col("ts_us").max()).iter_rows())
    asked = {"1h": H.starts(df, tables["empty"], {m["coin"] for m in listed if not m["delisted"]}, start),
             "1d": {c: t - D.OVERLAP_DAYS * DAY_US
                    for c, t in days.group_by("coin").agg(pl.col("ts_us").max()).iter_rows()}}
    given = {"1h": H.last_given(df, tables["changed"], asked["1h"]), "1d": D.last_given(days, tables["days_changed"])}
    todo = [("1h", m) for m in sorted(listed, key=lambda m: (m["delisted"], last.get(m["coin"], 0)))]
    todo += [("1d", m) for m in sorted(listed, key=lambda m: m["days_us"] or 0)[:DAYS_A_RUN]]
    new: dict[str, list[pl.DataFrame]] = {t: [] for t in TABLES}
    failed: dict[str, str] = {}
    none_in: list[str] = []
    read = {"1h": 0, "1d": 0}

    def flush() -> None:
        for t, parts in new.items():
            if parts:
                fresh = pl.concat(parts)
                pit.append(SOURCE, t, fresh, [*KEY, "collected_us"] if "changed" in t else list(KEY), dry)
                tables[t] = pl.concat([tables[t].select(fresh.columns), fresh])
                parts.clear()

    try:
        for i, (step, m) in enumerate(todo):
            coin, hourly = m["coin"], step == "1h"
            since = asked[step].get(coin, D.START_MS * 1000)
            try:
                raw = fetch(D.API, {"type": "candleSnapshot", "req": {
                    "coin": coin, "interval": step, "startTime": since // 1000, "endTime": start // 1000}})
                rows, none = H.candle_rows(coin, raw, start // 1000) if hourly else (
                    D.candle_rows(coin, raw, start // 1000), [])
            except D.Stopped as e:
                left = [s for s, _ in todo[i:]]
                notes["stopped"] = f"{e}; the hours of {left.count('1h')} and the days of {left.count('1d')} markets not read"
                break
            except D.FAILURES as e:
                failed[f"{coin} {step}"] = f"{type(e).__name__}: {e}"[:120]
                continue
            read[step] += 1
            m["read_us" if hourly else "days_us"] = start
            if not rows:
                none_in.append(f"{coin} {step}")
            got, known = clock(), given[step]
            size, late_us = (HOUR_US, H.LATE_H * HOUR_US) if hourly else (DAY_US, DAY_US)
            late = pl.col("ts_us") + size + late_us < got
            rows = [r for r in rows if r["ts_us"] >= since]
            for keep, to in (([r for r in rows if (coin, r["ts_us"]) not in known], "candles" if hourly else "days"),
                             ([r for r in rows if known.get((coin, r["ts_us"]), D._values(r)) != D._values(r)],
                              "changed" if hourly else "days_changed")):
                if keep:
                    d = pit.stamp(pl.DataFrame(keep, schema=D.SCHEMA).with_columns(dex=pl.lit(m["dex"])), got)
                    if "changed" not in to:
                        d = d.with_columns(backfilled=late, known_us=pl.when(late).then(pl.col("ts_us") + size)
                                           .otherwise(pl.col("known_us")))
                    new[to].append(d.select(list(STORED)).unique("ts_us", keep="first"))
            none = [t for t in none if t >= since and (coin, t) not in known]
            if none:
                new["empty"].append(pl.DataFrame({"coin": coin, "ts_us": none, "collected_us": got}, schema=H.EMPTY))
            if sum(read.values()) % BATCH == 0:
                flush()
    finally:
        flush()
    print(f"  read the hours of {read['1h']} and the days of {read['1d']} markets", flush=True)
    if failed:
        notes["failed"] = f"{len(failed)} answers, " + "; ".join(f"{c} {e}" for c, e in list(failed.items())[:5])
    if none_in:
        notes["empty"] = f"no closed candle in {len(none_in)} answers: {D._names(none_in)}"
    moved = {t: tables[t].filter(pl.col("collected_us") >= start) for t in ("changed", "days_changed")}
    if any(d.height for d in moved.values()):
        notes["changed"] = (f"the source now gives {moved['changed'].height} stored hours and "
                            f"{moved['days_changed'].height} days with other values, the stored ones stay: "
                            f"{D._names({c for d in moved.values() for c in d['coin']})}")
    if side:
        write_list(start, listed)
        pit.step(errors, "report", lambda: write_report(listed, tables, ctx, start) and None)
    return {**health(listed, tables, ctx, errors, notes, start, not side), "read": sum(read.values())}


# ---------------------------------------------------------------- health

def full_days(listed: list[dict], tables: dict[str, pl.DataFrame], ctx: pl.DataFrame,
              now: int) -> dict[int, tuple[list[str], list[str], int]]:
    """{day: (live markets lacking an hour of it, quiet ones, live markets expected without the quiet)} of the last 7
    closed days, newest first. Quiet: hl_perps_1h's rule finds an hour lacking, but the market answered after the day's
    end and did not trade in what is left of the day."""
    still = quiet(listed, tables["candles"], ctx)
    read = {m["coin"]: m["read_us"] or 0 for m in listed}
    out = {}
    for d, (lack, n) in H.full_days(listed, tables["candles"], tables["empty"], now).items():
        calm = [c for c in lack if c in still and still[c] < d + DAY_US - HOUR_US and read[c] >= d + DAY_US]
        out[d] = ([c for c in lack if c not in calm], calm, n - len(calm))
    return out


def _good(lack: list[str], n: int) -> bool:
    return n > 0 and n - len(lack) >= MIN_SHARE * n


def health(listed: list[dict], tables: dict[str, pl.DataFrame], ctx: pl.DataFrame, errors: dict[str, str],
           notes: dict[str, str], now: int, dry: bool = False) -> dict:
    """health.json: the last hour of the newest day MIN_SHARE of the live markets have whole; gaps are the hours missed in
    the last 7 days, each once."""
    df, empty = tables["candles"], tables["empty"]
    shares = full_days(listed, tables, ctx, now)
    top = max(shares)
    lack, calm, n = shares[top]
    good = [d for d, (missing, _, of) in shares.items() if _good(missing, of)]
    if top not in good:
        errors["candles"] = (f"{pit.day_of(top)} whole for {n - len(lack)} of {n} live markets (under "
                             f"{MIN_SHARE * 100:.0f} %), {len(calm)} quiet ones apart"
                             + (f"; {notes['stopped']}" if "stopped" in notes else ""))
    if calm:
        notes["quiet"] = f"no trade in the last hours of {pit.day_of(top)} in {len(calm)} markets: {D._names(calm)}"
    holes = H.missed(df, empty)
    if holes.height:
        errors["holes"] = (f"{holes['hours'].sum()} missed hours inside {holes['coin'].n_unique()} markets: "
                           f"{D._names(set(holes['coin']))}")
    week = {t for _, a, b, _ in holes.iter_rows() for t in range(max(a, now // HOUR_US * HOUR_US - pit.GAP_WINDOW_US),
                                                                b + 1, HOUR_US)}
    lacks = [c for c in STORED if c not in df.columns]
    h = {"rows": df.height, "last_ts_us": max(good) + 23 * HOUR_US if good else None, "missing": lacks,
         "schema_ok": not lacks, "gaps": len(week), "backfilled": int(df["backfilled"].sum()), "live": n + len(calm),
         "live_have": n - len(lack), "quiet": len(calm), "changed": tables["changed"].height,
         "missed_hours": int(holes["hours"].sum()), "empty_hours": H.quiet(df, empty).height,
         "days": tables["days"].height}
    return pit.write_health(SOURCE, {"candles": h}, errors, dry, notes)


# ---------------------------------------------------------------- the report

def mb_a_day(df: pl.DataFrame, day: int) -> float:
    """The folder's parquet bytes per stored hour times the hours of `day`, in MB."""
    size = sum(p.stat().st_size for p in (pit.FREE / SOURCE).glob("*.parquet"))
    n = df.filter(pl.col("ts_us").is_between(day, day + DAY_US, closed="left")).height
    return size / df.height * n / 1e6 if df.height else 0.0


def write_report(listed: list[dict], tables: dict[str, pl.DataFrame], ctx: pl.DataFrame, now: int) -> dict:
    df, days = tables["candles"], tables["days"]
    past = {r["perp"]: r for r in D.coverage(listed, days, tables["days_changed"])}
    rows = [{"market": r.pop("perp"), "dex": c.split(":")[0], **r, "first_day": past[c]["first"], "days": past[c]["days"]}
            for r in H.coverage(listed, df, tables["changed"], tables["empty"]) for c in [r["perp"]]]
    moved = [{"market": r.pop("perp"), **r} for r in H.changes(df, tables["changed"])]
    shares = full_days(listed, tables, ctx, now)
    top = max(shares)
    yesterday = str(pit.day_of(top))
    lack, calm, n = shares[top]
    live = n + len(calm)
    none, no_days = ([r["market"] for r in rows if not r[k]] for k in ("hours", "days"))
    n_missed, n_empty, n_moved = (sum(r[k] for r in rows) for k in ("missed", "empty", "changed"))
    mb, good, holes = mb_a_day(df, top), _good(lack, n), [r for r in rows if r["missed"]]
    head = (f"{n - len(lack)} of {n} live markets have every hour of {yesterday}, {len(calm)} quiet ones apart; {n_missed} "
            f"missed and {n_empty} empty hours, {n_moved} changed candles.")
    ends = [min((r["first"] for r in rows if r["first"]), default="none"),
            max((r["last"] for r in rows if r["last"]), default="none")]
    by_dex = [{"dex": x, "live": sum(r["state"] == "live" for r in of), "delisted": sum(r["state"] != "live" for r in of),
               "hours": sum(r["hours"] for r in of), "first": min((r["first"] for r in of if r["first"]), default=None),
               "last": max((r["last"] for r in of if r["last"]), default=None)}
              for x in sorted({r["dex"] for r in rows}) for of in [[r for r in rows if r["dex"] == x]]]
    text = "\n".join([
        "# Hyperliquid's HIP-3 markets: hourly candles", "", f"{pit.day_of(now)}. {head}", "",
        "Counts and dates only (results/hip3_hours_job_prereg.md). An hour is named by its start, UTC. The venue keeps a "
        "market's newest 5,000 candles, so the first stored hour is not a listing hour.", "",
        report.table([
            {"count": "markets live", "value": live},
            {"count": "markets delisted or gone", "value": len(rows) - live},
            {"count": "hourly candles stored", "value": df.height},
            {"count": "first and last stored hour", "value": " to ".join(ends)},
            {"count": f"live, traded, without every hour of {yesterday}",
             "value": ", ".join([str(len(lack)), *lack[:D.SHOWN]])},
            {"count": f"live, no trade in the last hours of {yesterday}",
             "value": ", ".join([str(len(calm)), *calm[:D.SHOWN]])},
            {"count": "without any stored hour", "value": ", ".join([str(len(none)), *none[:D.SHOWN]])},
            {"count": "daily candles stored", "value": days.height},
            {"count": "changed daily candles", "value": tables["days_changed"].height},
            {"count": "days not read yet", "value": len(no_days)},
            {"count": "MB a day", "value": f"{mb:.2f}"},
        ], ["count", "value"]),
        "## By dex", "", report.table(by_dex, ["dex", "live", "delisted", "hours", "first", "last"]),
        "## Missed hours between a market's first and last stored hour", "",
        "Neither a candle nor an answer that shows the venue has none. The next run asks again.\n",
        D._top([{**r, "which": "; ".join(r["missed_hours"][:5]) + (" and more" if len(r["missed_hours"]) > 5 else "")}
                for r in sorted(holes, key=lambda r: (-r["missed"], r["market"]))],
               ["market", "state", "first", "last", "missed", "which"]),
        "## Hours the venue gave no candle for", "",
        "An answer had candles before and after them. Not missed, not red.\n",
        D._top(sorted((r for r in rows if r["empty"]), key=lambda r: (-r["empty"], r["market"])),
               ["market", "state", "hours", "empty"]),
        "## Live markets whose newest hours wait for a trade", "",
        "The venue gives an hour without trades only after the market's next trade; a later run reads it.\n",
        D._top(sorted((r for r in rows if r["waiting"]), key=lambda r: (-r["waiting"], r["market"])),
               ["market", "last", "waiting"]),
        "## Changed candles", "",
        "The venue gave other values for an hour already stored; the stored candle stays, the new one is in "
        "changed.parquet.\n",
        D._top(moved, ["market", "hour", "seen", "fields"]),
        "## Markets, by first stored hour", "",
        D._top(sorted((r for r in rows if r["hours"]), key=lambda r: (r["first"], r["market"])),
               ["market", "state", "first", "last", "hours", "first_day", "days"]),
        "## Backup", "",
        "This folder is not in the server's backup and a live market's hours cannot be read again after about 208 days. "
        f"The line for `backup: include:` in research/ops/jobs.yaml, if the owner wants it: `{BACKUP_LINE}`", "",
    ])
    items = [{"label": "Live markets", "value": str(live)},
             {"label": "Yesterday whole", "value": f"{n - len(lack)} of {n}", "status": "ok" if good else "bad"},
             {"label": "Quiet markets", "value": str(len(calm))},
             {"label": "Missed hours", "value": str(n_missed), "status": "bad" if holes else "ok"},
             {"label": "Changed candles", "value": str(n_moved)}]
    data = {**report.feed_header("Hyperliquid HIP-3 hourly candles", "ok" if good and not holes else "watch", head, items,
                                 now // 1000),
            "live": live, "delisted": len(rows) - live, "candles": df.height, "daily_candles": days.height,
            "yesterday": yesterday, "without_yesterday": lack, "quiet": calm, "without_candles": none,
            "mb_a_day": round(mb, 3), "missed_hours": n_missed, "empty_hours": n_empty, "markets": rows, "changed": moved}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    ap.add_argument("--coins", help="comma separated full names (no meta.json, health.json or report is then written)")
    a = ap.parse_args(argv)
    if a.what == "report":
        now = pit.now_us()
        write_report(last_list(), {t: stored(t) for t in TABLES}, contexts(now), now)
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, api, coins=a.coins.split(",") if a.coins else None)
    for k, v in {**doc["errors"], **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["read"] else 1


if __name__ == "__main__":
    sys.exit(main())
