"""Hyperliquid's daily outcome markets (HIP-4): book, trades and settlement of its own price binaries on BTC, ETH, SOL
and HYPE, public endpoint only (results/hip4_collector_prereg.md). Data only.

    python -m lab.collect.hip4            one run (the job free-hip4, every 5 minutes), health.json, the day's report
    python -m lab.collect.hip4 report     the report only (reports/hip4/latest.md)
    python -m lab.collect.hip4 --dry-run  fetch and print counts, write nothing

The first run of a quarter hour: `outcomeMeta`, the perps' marks, then `l2Book` and `recentTrades` per live contract. The
others only the trades: an answer holds the newest 10, so they are asked more often than the books. An expired contract is
asked for its outcome (`settledOutcome`) until it is there. On the client of lab.collect.hl_perps_1d (one request every 2.5
s; a 429 waits, the third one stops the run, and so does RUN_MAX_S); weight 128, 80 without books, 212 at most, of the
1,200 a minute an address has.

Under $PYTHIA_FREE/hip4/ (lab.collect.pit; a stored row is never overwritten), books, trades and reads one file per expiry
day. Prices are the Yes side's, the No side is the same book and the same trades at 1 minus the price:
  contracts.parquet  outcome, coin, target, expiry_us, quote; ts_us when first seen
  books/<day>        slot_us, outcome: the levels (lists, best first), target, expiry; the perp's mark, mid and oracle of
                     the same run (perp_us); surface_us, the newest row of free/deribit/surface.parquet for BTC and ETH
  trades/<day>       outcome, tid: ts_us, side, px, sz
  reads/<day>        outcome, ts_us just before the trades were asked: returned, new, gap (trades may be missing between
                     gap_from_us and gap_to_us). Fills count only up to a contract's last read, without the gaps
  outcomes.parquet   outcome: settle_fraction, settle_price; ts_us is the expiry
  health.json        the feeds row hip4

The report also counts the inputs a later fair value needs (results/hip4_inputs_prereg.md): the hours of a one-day implied
volatility in free/deribit/short.parquet and HYPE's minutes in free/hl_candles/m1.parquet.

The report, the health file and the log hold counts and the median spread, never a price, a target or an outcome. No book,
bot or engine reads it.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime
from typing import Callable

import polars as pl

from .. import report
from . import hl_perps_1d as D
from . import pit

SOURCE = "hip4"
COINS = ("BTC", "ETH", "SOL", "HYPE")
MIN_US = 60 * 1_000_000
SLOT_US = 15 * MIN_US
RUN_MAX_S = 200                              # a run ends before the next one starts
NEWEST = 10                                  # trades in a recentTrades answer
STALE_US = 45 * MIN_US
LATE_US = pit.DAY_US                         # an outcome later than this is red
GIVE_UP_US = 7 * pit.DAY_US
MIN_SHARE = 0.90
NEED_DAYS, NEED_CONTRACTS = 90, 300
REPORT_HOUR = 7                              # after the settlement at 06:00
BUDGET_MB = 5.0                              # stored a day
BACKUP_LINE = "- free/hip4"
KEYS = {"contracts": ["outcome"], "books": ["slot_us", "outcome"], "trades": ["outcome", "tid"],
        "reads": ["outcome", "ts_us"], "outcomes": ["outcome"]}
DAILY = ("books", "trades", "reads")         # one file per expiry day
_KEY = {"ts_us": pl.Int64, "outcome": pl.Int64, "coin": pl.Utf8}
_LEVELS = {f"{s}_{k}": pl.List(t) for s in ("bid", "ask") for k, t in (("px", pl.Float64), ("sz", pl.Float64),
                                                                     ("n", pl.Int64))}
SCHEMA = {
    "contracts": {**_KEY, "target": pl.Float64, "expiry_us": pl.Int64, "quote": pl.Utf8},
    "books": {**_KEY, "slot_us": pl.Int64, "target": pl.Float64, "expiry_us": pl.Int64, **_LEVELS, "perp_us": pl.Int64,
              "mark": pl.Float64, "mid": pl.Float64, "oracle": pl.Float64, "surface_us": pl.Int64},
    "trades": {**_KEY, "tid": pl.Int64, "side": pl.Utf8, "px": pl.Float64, "sz": pl.Float64},
    "reads": {**_KEY, "returned": pl.Int64, "new": pl.Int64, "gap": pl.Boolean, "gap_from_us": pl.Int64,
              "gap_to_us": pl.Int64},
    "outcomes": {**_KEY, "target": pl.Float64, "settle_fraction": pl.Float64, "settle_price": pl.Float64}}


class Api(D.Api):
    """hl_perps_1d's client with this run's shorter end."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        super().__init__(opener, sleep, clock)
        self.end = clock() + RUN_MAX_S

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise D.Stopped(f"the run's {RUN_MAX_S} seconds are up")
        if s > 0:
            self.sleep(s)


# ---------------------------------------------------------------- the answers (an error's text never holds a value)

def _num(v) -> float:
    x = float(v)
    if not math.isfinite(x):
        raise ValueError
    return x


def _price(v) -> float:
    if (x := _num(v)) <= 0:
        raise ValueError
    return x


def _spec(text: str) -> dict[str, str]:
    """'class:priceBinary|underlying:BTC|..' as a dict."""
    return {k: v for k, _, v in (p.partition(":") for p in str(text).split("|"))}


def contracts(doc) -> tuple[list[dict], int]:
    """(the protocol's own daily price binaries on COINS in an outcomeMeta answer, how many of them were unreadable)."""
    out, bad = [], 0
    try:
        listed = [(o, _spec(o.get("description", ""))) for o in doc["outcomes"]]
    except (LookupError, TypeError, AttributeError):
        raise ValueError("outcomeMeta without its outcomes") from None
    for o, d in listed:
        if (o.get("venue"), d.get("class"), d.get("period")) != (None, "priceBinary", "1d") \
                or d.get("underlying") not in COINS:
            continue
        try:
            if o["sideSpecs"][0]["name"] != "Yes":
                raise ValueError
            end = datetime.strptime(d["expiry"], "%Y%m%d-%H%M").replace(tzinfo=pit.UTC)
            out.append({"outcome": int(o["outcome"]), "coin": d["underlying"], "target": _price(d["targetPrice"]),
                        "expiry_us": int(end.timestamp()) * 1_000_000, "quote": str(o["quoteToken"])})
        except (LookupError, TypeError, ValueError):
            bad += 1
    return out, bad


def perps(doc) -> dict[str, dict]:
    """{coin: mark, mid, oracle} in a metaAndAssetCtxs answer; a mid the venue leaves empty (one side of the book is) is
    None."""
    try:
        out = {}
        for u, c in zip(doc[0]["universe"], doc[1]):
            if u["name"] in COINS:
                out[u["name"]] = {"mark": _price(c["markPx"]), "oracle": _price(c["oraclePx"]),
                                  "mid": None if c.get("midPx") is None else _price(c["midPx"])}
    except (LookupError, TypeError, ValueError):
        raise ValueError("the perps in another form") from None
    if lacking := [c for c in COINS if c not in out]:
        raise ValueError(f"no perp of {', '.join(lacking)}")
    return out


def book(doc, name: str) -> dict:
    """One l2Book answer: the venue's time and every level it gave."""
    if doc is None:
        raise ValueError("no book")
    try:
        if doc["coin"] != name or len(doc["levels"]) != 2:
            raise ValueError
        out = {"ts_us": int(doc["time"]) * 1000}
        for side, levels in zip(("bid", "ask"), doc["levels"]):
            out |= {f"{side}_px": [_num(x["px"]) for x in levels], f"{side}_sz": [_num(x["sz"]) for x in levels],
                    f"{side}_n": [int(x["n"]) for x in levels]}
        return out
    except (LookupError, TypeError, ValueError):
        raise ValueError("a book without its fields") from None


def trades(doc, name: str) -> list[dict]:
    """One recentTrades answer; the accounts' addresses in it are left out."""
    if not isinstance(doc, list):
        raise ValueError("no list of trades")
    try:
        if any(x["coin"] != name for x in doc):
            raise ValueError
        return [{"ts_us": int(x["time"]) * 1000, "tid": int(x["tid"]), "side": str(x["side"]), "px": _num(x["px"]),
                 "sz": _num(x["sz"])} for x in doc]
    except (LookupError, TypeError, ValueError):
        raise ValueError("a trade without its fields") from None


def settled(doc, outcome: int) -> dict | None:
    """The outcome in a settledOutcome answer, None while there is none."""
    if doc is None:
        return None
    try:
        if int(doc["spec"]["outcome"]) != outcome:
            raise ValueError
        f = _num(doc["settleFraction"])
        if not 0 <= f <= 1:
            raise ValueError
        return {"settle_fraction": f, "settle_price": _price(_spec(doc["details"])["price"])}
    except (LookupError, TypeError, ValueError):
        raise ValueError("an outcome without its fields") from None


def gap_of(seen: dict[int, int], got: list[dict], start: int) -> tuple[bool, int | None, int | None]:
    """(gap, from, to) of one read: `seen` the stored trades of the contract {tid: time}, `got` the answer. Without a gap
    when the answer reaches back to a stored trade, or is the whole of a contract that had none."""
    if any(t["tid"] in seen for t in got) or (not seen and len(got) < NEWEST):
        return False, None, None
    return True, max(seen.values(), default=start), min((t["ts_us"] for t in got), default=None)


# ---------------------------------------------------------------- storage

def stored(table: str, day: str = "") -> pl.DataFrame:
    df = pit.read(SOURCE, f"{table}/{day}" if day else table)
    return pl.DataFrame(schema={**SCHEMA[table], **{c: pl.Int64 for c in pit.PIT[1:3]}, "backfilled": pl.Boolean}) \
        if df is None else df


def expiry_day(c: dict) -> str:
    return str(pit.day_of(c["expiry_us"]))


def day_mb(day: str) -> float:
    return sum(p.stat().st_size for t in DAILY if (p := pit.path(SOURCE, f"{t}/{day}")).exists()) / 1e6


def surface_times(now: int) -> dict[str, int]:
    """{currency: ts_us of its newest row in deribit's surface known now}; the option data stays there."""
    p = pit.path("deribit", "surface")
    if not p.exists():
        return {}
    df = pit.as_of(pl.read_parquet(p, columns=["currency", "ts_us", "known_us"]), now)
    return dict(df.group_by("currency").agg(pl.col("ts_us").max()).iter_rows())


def pending(known: pl.DataFrame, done: pl.DataFrame, now: int) -> list[dict]:
    """The expired contracts without an outcome, for GIVE_UP_US after their expiry."""
    return known.filter((pl.col("expiry_us") <= now) & (pl.col("expiry_us") > now - GIVE_UP_US)).join(
        done.select("outcome"), on="outcome", how="anti").sort("expiry_us", "outcome").to_dicts()


# ---------------------------------------------------------------- one run

def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or Api()
    clock = pit.now_us if now is None else lambda: now
    start = clock()
    slot = start - start % SLOT_US
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    new: dict[str, list[pl.DataFrame]] = {}
    known = stored("contracts")
    asked = read = 0

    def live() -> list[dict]:
        return known.filter(pl.col("expiry_us") > start).sort("expiry_us", "outcome").to_dicts()

    def put(table: str, day: str, rows: list[dict], at: int) -> pl.DataFrame:
        df = pit.stamp(pl.DataFrame(rows, schema=SCHEMA[table]), at)
        new.setdefault(f"{table}/{day}" if day else table, []).append(df)
        return df

    def ask(name: str, fn: Callable[[], None]) -> None:
        """One request; a failure is a note and the others go on, only Stopped ends the run."""
        nonlocal asked, read
        asked += 1
        try:
            fn()
            read += 1
        except D.FAILURES as e:
            notes[name] = f"{type(e).__name__}: {e}"[:120]

    def do_list() -> None:
        nonlocal known
        got, bad = contracts(fetch(D.API, {"type": "outcomeMeta"}))
        have = {r["outcome"]: r for r in known.to_dicts()}
        if other := [c for c in got if (h := have.get(c["outcome"])) and any(h[k] != c[k] for k in c)]:
            notes["changed"] = f"{len(other)} listed contracts differ from the stored ones, the stored ones stay"
        if fresh := [c for c in got if c["outcome"] not in have]:
            at = clock()
            known = pl.concat([known, put("contracts", "", [{"ts_us": at, **c} for c in fresh], at)],
                              how="diagonal_relaxed")
        if bad:
            notes["unreadable"] = f"{bad} daily binaries on the list without their fields"

    ctx: dict[str, dict] = {}
    vols: dict[str, int] = {}

    def do_perps() -> None:
        at = clock()
        ctx.update({c: {**v, "perp_us": at} for c, v in perps(fetch(D.API, {"type": "metaAndAssetCtxs"})).items()})

    def do_book(c: dict) -> None:
        b = book(fetch(D.API, {"type": "l2Book", "coin": f"#{c['outcome']}0"}), f"#{c['outcome']}0")
        row = {**b, "slot_us": slot, **{k: c[k] for k in ("outcome", "coin", "target", "expiry_us")},
               **ctx.get(c["coin"], {}), "surface_us": vols.get(c["coin"])}
        put("books", expiry_day(c), [row], clock())
        if not b["bid_px"] or not b["ask_px"]:
            notes[f"{c['coin']} one side"] = "the book has an empty side"

    def do_trades(c: dict) -> None:
        day, at = expiry_day(c), clock()
        got = trades(fetch(D.API, {"type": "recentTrades", "coin": f"#{c['outcome']}0"}), f"#{c['outcome']}0")
        seen = dict(stored("trades", day).filter(pl.col("outcome") == c["outcome"]).select("tid", "ts_us").iter_rows())
        gap, lo, hi = gap_of(seen, got, c["expiry_us"] - pit.DAY_US)
        fresh = [{"outcome": c["outcome"], "coin": c["coin"], **t} for t in got if t["tid"] not in seen]
        put("reads", day, [{"ts_us": at, "outcome": c["outcome"], "coin": c["coin"], "returned": len(got),
                            "new": len(fresh), "gap": gap, "gap_from_us": lo, "gap_to_us": hi}], clock())
        if fresh:
            put("trades", day, fresh, clock())
        if gap:
            notes[f"{c['coin']} gap"] = "trades may be missing before this read"

    def do_outcome(c: dict) -> None:
        got = settled(fetch(D.API, {"type": "settledOutcome", "outcome": c["outcome"]}), c["outcome"])
        if got is None:
            return
        put("outcomes", "", [{"ts_us": c["expiry_us"], **{k: c[k] for k in ("outcome", "coin", "target")}, **got}], clock())
        if (got["settle_price"] >= c["target"]) != (got["settle_fraction"] == 1):
            notes[f"{c['coin']} outcome"] = f"contract {c['outcome']}: the settlement price and the outcome do not agree"

    def with_book(c: dict) -> bool:
        return not stored("books", expiry_day(c)).filter(
            (pl.col("slot_us") == slot) & (pl.col("outcome") == c["outcome"])).is_empty()

    have = {c["outcome"] for c in live() if with_book(c)}
    full = {c["coin"] for c in live()} != set(COINS) or len(have) < len(live())
    try:
        if full:
            ask("list", do_list)
            ask("perps", do_perps)
            vols = surface_times(start)
        for c in live():
            if full and c["outcome"] not in have:
                ask(f"{c['coin']} book", lambda: do_book(c))
            ask(f"{c['coin']} trades", lambda: do_trades(c))
        for c in pending(known, stored("outcomes"), start):
            ask(f"{c['coin']} outcome", lambda: do_outcome(c))
    except D.Stopped as e:
        notes["stopped"] = str(e)
    finally:
        # the trades last: a run killed in between leaves a read without its trades, and the next read sees the gap
        for name in sorted(new, key=lambda n: (n.startswith("trades"), n)):
            pit.append(SOURCE, name, pl.concat(new[name]), KEYS[name.split("/")[0]], dry)
    doc = health(errors, notes, start, dry)
    if not dry:
        pit.step(errors, "report", lambda: daily_report(start))
        if "report" in errors:
            doc = health(errors, notes, start, dry)
    return {**doc, "asked": asked, "read": read}


# ---------------------------------------------------------------- health

def newest(table: str, now: int) -> dict[int, int]:
    """{outcome: the time of its newest row} of the live contracts; a book without the perp's mark does not count."""
    out: dict[int, int] = {}
    for day in {str(pit.day_of(now)), str(pit.day_of(now + pit.DAY_US))}:
        df = stored(table, day)
        if table == "books":
            df = df.filter(pl.col("mark").is_not_null())
        out |= dict(df.group_by("outcome").agg(pl.col("collected_us").max()).iter_rows())
    return out


def health(errors: dict[str, str], notes: dict[str, str], now: int, dry: bool = False) -> dict:
    """health.json: red from what is stored, so it does not matter which run of the quarter hour wrote it."""
    known, done = stored("contracts"), stored("outcomes")
    books, reads = newest("books", now), newest("reads", now)
    live = known.filter(pl.col("expiry_us") > now).to_dicts()
    for c in live:
        for what, last in (("snapshot", books), ("read of its trades", reads)):
            if now - last.get(c["outcome"], c["ts_us"]) > STALE_US:
                errors[f"{c['coin']} {what.split()[0]}"] = (f"live contract {c['outcome']} without a {what} for "
                                                            f"{(now - last.get(c['outcome'], c['ts_us'])) // MIN_US} minutes")
    if late := [c["outcome"] for c in pending(known, done, now) if now - c["expiry_us"] > LATE_US]:
        errors["outcomes"] = f"{len(late)} contracts without an outcome after 24 hours, the oldest {late[0]}"
    ends = dict(known.group_by("coin").agg(pl.col("expiry_us").max()).iter_rows())
    if gone := [c for c in COINS if now - ends.get(c, 0) > STALE_US]:
        errors["list"] = f"no live daily binary of {', '.join(gone)}"
    if (mb := day_mb(str(pit.day_of(now)))) > BUDGET_MB:
        notes["disk"] = f"{pit.day_of(now)} took {mb:.1f} MB, over the {BUDGET_MB:.0f} MB a day allowed"
    tables = {}
    for t in ("books", "reads"):
        days = sorted(p.stem for p in (pit.FREE / SOURCE / t).glob("????-??-??.parquet"))
        df = stored(t, days[-1]) if days else stored(t)
        missing = [c for c in [*SCHEMA[t], *pit.PIT] if c not in df.columns]
        tables[t] = {"rows": df.height, "last_ts_us": df["ts_us"].max(), "missing": missing, "schema_ok": not missing}
    tables["reads"]["trade_gaps"] = int(df["gap"].sum() or 0)
    tables["books"]["live"] = len(live)
    return pit.write_health(SOURCE, tables, errors, dry, notes)


# ---------------------------------------------------------------- the report

def daily_report(now: int) -> None:
    """The report once a UTC day, on its first run after REPORT_HOUR (at once while there is none)."""
    p = report.REPORTS / SOURCE / "latest.json"
    if p.exists() and (datetime.fromtimestamp(now / 1e6, pit.UTC).hour < REPORT_HOUR or
                       json.loads(p.read_text(encoding="utf-8")).get("written") == str(pit.day_of(now))):
        return
    write_report(now)


def contract_rows(now: int) -> list[dict]:
    """Per stored contract its counts: snapshots of the quarter hours it lived (up to now), trades, reads, gaps, spread."""
    done, out = set(stored("outcomes")["outcome"]), []
    for (end,), group in stored("contracts").sort("expiry_us", "outcome").group_by("expiry_us", maintain_order=True):
        day = str(pit.day_of(end))
        books, reads, tr = stored("books", day), stored("reads", day), stored("trades", day)
        slots = (min(end, now + SLOT_US) - (end - pit.DAY_US)) // SLOT_US
        both = books.filter((pl.col("bid_px").list.len() > 0) & (pl.col("ask_px").list.len() > 0)).select(
            "outcome", cents=(pl.col("ask_px").list.first() - pl.col("bid_px").list.first()) * 100)
        for c in group.to_dicts():
            mine = pl.col("outcome") == c["outcome"]
            r = reads.filter(mine)
            out.append({"day": day, "coin": c["coin"], "live": end > now, "settled": c["outcome"] in done,
                        "snapshots": books.filter(mine & pl.col("mark").is_not_null()).height, "slots": slots,
                        "trades": tr.filter(mine).height, "reads": r.height, "gaps": int(r["gap"].sum() or 0),
                        "cents": both.filter(mine)["cents"].to_list()})
    return out


def summed(rows: list[dict], **first) -> dict:
    cents = pl.Series(sum((r["cents"] for r in rows), []), dtype=pl.Float64)
    return {**first, "contracts": len(rows), "settled": sum(r["settled"] for r in rows),
            **{k: sum(r[k] for r in rows) for k in ("snapshots", "slots", "trades", "reads", "gaps")},
            "spread, cents": "-" if cents.is_empty() else f"{cents.median():.2f}"}


def input_rows(now: int) -> list[dict]:
    """One row per input of a later fair value: what is stored, what is missing between the first and the newest, and the
    newest one's age. An hour of volatility counts with an expiry at most 24 hours ahead."""
    out = []
    p, m = pit.path("deribit", "short"), pit.path("hl_candles", "m1")
    vols = pl.read_parquet(p, columns=["currency", "ts_us", "hours_left"]) if p.exists() else pl.DataFrame(
        schema={"currency": pl.Utf8, "ts_us": pl.Int64, "hours_left": pl.Float64})
    mins = pl.scan_parquet(m).filter(pl.col("coin") == "HYPE").select("ts_us").collect() if m.exists() else pl.DataFrame(
        schema={"ts_us": pl.Int64})
    for name, unit, step, df in (
            *((f"{c} one-day volatility", "hours", pit.HOUR_US,
               vols.filter((pl.col("currency") == c) & (pl.col("hours_left") <= 24))) for c in ("BTC", "ETH", "SOL")),
            ("HYPE candles", "minutes", MIN_US, mins)):
        steps = (df["ts_us"] // step).unique()
        n = steps.len()
        out.append({"input": name, "since": str(pit.day_of(df["ts_us"].min())) if n else "-", "stored": f"{n} {unit}",
                    "missing": f"{steps.max() - steps.min() + 1 - n} {unit}" if n else "-",
                    "newest": f"{(now - df['ts_us'].max()) // MIN_US} minutes old" if n else "nothing stored yet"})
    return out


def usable(r: dict) -> bool:
    return r["settled"] and r["snapshots"] >= MIN_SHARE * r["slots"]


def write_report(now: int) -> dict:
    today, rows = str(pit.day_of(now)), contract_rows(now)
    live, over = [r for r in rows if r["live"]], [r for r in rows if not r["live"]]
    good = [r for r in over if usable(r)]
    days = sorted({r["day"] for r in rows}, reverse=True)
    by_day = [{**summed([r for r in rows if r["day"] == d], day=d), "mb": f"{day_mb(d):.2f}"} for d in days[:15]]
    by_coin = [summed([r for r in rows if r["coin"] == c], coin=c) for c in COINS]
    full = len({r["day"] for r in good})
    last = [r for r in over if r["day"] == max(x["day"] for x in over)] if over else []
    a, inputs = summed(rows), input_rows(now)
    lead = summed(last or live)
    ok = len(live) == len(COINS) and all(map(usable, last)) and all(float(r["mb"]) <= BUDGET_MB for r in by_day)
    head = (f"{len(live)} contracts live, {a['settled']} of {len(over)} expired ones settled; {a['snapshots']} snapshots, "
            f"{a['trades']} trades, {a['gaps']} gaps in {a['reads']} reads.")
    cols = ["contracts", "settled", "snapshots", "slots", "trades", "reads", "gaps", "spread, cents"]
    text = "\n".join([
        "# Hyperliquid's daily outcome markets", "", f"{today}. {head}", "",
        "Counts only (results/hip4_collector_prereg.md): no price, target or outcome. The protocol's own daily price "
        "binaries on BTC, ETH, SOL and HYPE. A snapshot is the book with the perp's mark, every 15 minutes; a gap is a read "
        f"of the trades that does not reach back to the one before (an answer holds the newest {NEWEST}). The spread is the "
        "median best ask minus best bid of the Yes side.", "",
        f"Usable for a study (settled, {MIN_SHARE * 100:.0f} % of the snapshots): {len(good)} contracts on {full} days. A "
        f"study needs {NEED_CONTRACTS} on {NEED_DAYS} days.", "",
        "## By settlement day", "", report.table(by_day, ["day", *cols, "mb"]),
        "## By coin, all days", "", report.table(by_coin, ["coin", *cols]),
        "## Inputs of a later fair value", "", report.table(inputs, ["input", "since", "stored", "missing", "newest"]),
        "Counts only (results/hip4_inputs_prereg.md). An hour counts when it holds an option expiry at most 24 hours ahead; "
        "Deribit's daily options end at 08:00 UTC, these contracts at 06:00. Missing: between the first and the newest.", "",
        "Trades after a contract's last read, normally a minute before its settlement, are not in the record. The venue "
        "keeps no history of books and trades. The folder is not in the backup; the line for it in jobs.yaml is "
        f"`{BACKUP_LINE}`, the owner decides.", ""])
    items = [{"label": "Contracts live", "value": str(len(live)), "status": "ok" if len(live) == len(COINS) else "bad"},
             {"label": "Usable for a study", "value": f"{len(good)} of {NEED_CONTRACTS}"},
             {"label": "Settled days", "value": f"{full} of {NEED_DAYS}"},
             {"label": "Trade gaps", "value": f"{lead['gaps']} in {lead['reads']} reads"},
             {"label": "Median spread", "value": f"{lead['spread, cents']} cents"}]
    data = {**report.feed_header("Hyperliquid's daily outcome markets", "ok" if ok else "watch", head, items, now // 1000),
            "written": today, "usable": len(good), "full_days": full, "days": by_day, "coins": by_coin, "inputs": inputs}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    if a.what == "report":
        write_report(pit.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    doc = run(a.dry_run, api)
    print(f"  {doc['read']} of {doc['asked']} answers read", flush=True)
    for k, v in {**({} if a.dry_run else doc["errors"]), **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["read"] or not doc["asked"] else 1


if __name__ == "__main__":
    sys.exit(main())
