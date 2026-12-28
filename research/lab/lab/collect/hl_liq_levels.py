"""Where the large Hyperliquid accounts would be liquidated, every hour, public endpoints only
(results/hl_liq_levels_prereg.md). Data only.

    python -m lab.collect.hl_liq_levels            one run (the job free-hl-liq-levels, :55), health.json, the day's report
    python -m lab.collect.hl_liq_levels list       the day's accounts (the job free-hl-liq-list, :18; asks only while the
                                                   day has no list)
    python -m lab.collect.hl_liq_levels report     the report only (reports/hl_liq_levels/latest.md)
    python -m lab.collect.hl_liq_levels --dry-run  fetch and print counts, write nothing (also with list)

The list, once a day and never by profit: the CANDIDATES accounts with the largest account value on the public leaderboard
(vaults kept and marked) are asked for their positions, the FOLLOWED with the largest open notional are followed.
A run: `metaAndAssetCtxs`, then `clearinghouseState` of each account of the newest list, on the client of
lab.collect.hl_perps_1d paced by weight: under 300 in any 60 s of the 1,200 the address has. A 429 waits, the third one
stops the run, and so does its end. What was read is stored.

Under $PYTHIA_FREE/hl_liq_levels/ (lab.collect.pit; a stored row is never overwritten), one file per table and UTC day, every
row with ts_us (the venue's time of the state; for lists and marks the time it was read), collected_us, known_us, backfilled:
  addresses.parquet  address, account: the running number. The only file with an address
  lists      account, day, rank, board_value (the leaderboard's account value), notional, vault
  accounts   slot_us (the hour the run started in), account, list_day, account_value; positions, notional and with_liq of
             all its positions; stored, stored_notional of those kept. 0 positions: it holds nothing
  positions  slot_us, account, coin, size (signed, in coins), entry, notional (USD at the mark, unsigned), leverage, margin
             (cross or isolated), liq (null: the venue names none). Only those over MIN_USD, the MAX_ROWS largest of a run
  marks      slot_us, coin, mark, oi (in coins, one side)
  health.json  the feeds row hl-liq-levels

A cross-margin liquidation price moves with the whole account, an isolated one with its own margin: never read them as one.
The report, the health file and the log hold counts and shares only, never an address, a price or an account's size. No
book, bot or engine reads it.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date
from typing import Callable

import polars as pl

from .. import report
from . import hl_leaders as L
from . import hl_perps_1d as D
from . import pit
from .hlp_positions import _num

SOURCE = "hl_liq_levels"
SLOT_US = pit.HOUR_US
CANDIDATES, FOLLOWED = 2000, 500
WEIGHT_MIN = 250.0                           # with the dearest answer (20) under 300 in any 60 s
WEIGHT = {"metaAndAssetCtxs": 20, "clearinghouseState": 2}
RUN_MAX_S = 9 * 60                           # from :55 it ends before free-hlp-positions at :08
LIST_MAX_S = 26 * 60                         # from :18 it ends before the next run at :55
MIN_SHARE = 0.90
MIN_USD = 50_000.0
MAX_ROWS = 8000                              # positions stored a run: the worst day stays under BUDGET_MB
BUDGET_MB = 5.0                              # stored a day
BACKUP_LINE = "- free/hl_liq_levels"
KEYS = {"lists": ["account"], "marks": ["slot_us", "coin"], "positions": ["slot_us", "account", "coin"],
        "accounts": ["slot_us", "account"]}
_KEY = {"ts_us": pl.Int64, "slot_us": pl.Int64}
SCHEMA = {
    "addresses": {"ts_us": pl.Int64, "address": pl.Utf8, "account": pl.Int32},
    "lists": {"ts_us": pl.Int64, "day": pl.Utf8, "account": pl.Int32, "rank": pl.Int32, "board_value": pl.Float64,
              "notional": pl.Float64, "vault": pl.Boolean},
    "accounts": {**_KEY, "account": pl.Int32, "list_day": pl.Utf8, "account_value": pl.Float64, "positions": pl.Int32,
                 "notional": pl.Float64, "with_liq": pl.Int32, "stored": pl.Int32, "stored_notional": pl.Float64},
    "positions": {**_KEY, "account": pl.Int32, "coin": pl.Utf8, "size": pl.Float64, "entry": pl.Float64,
                  "notional": pl.Float32, "leverage": pl.Float64, "margin": pl.Utf8, "liq": pl.Float32},
    "marks": {**_KEY, "coin": pl.Utf8, "mark": pl.Float64, "oi": pl.Float64}}


class Api(D.Api):
    """hl_perps_1d's client, paced by weight: every request, a repeated one too, blocks the next for what it weighs."""

    def __init__(self, opener=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time, max_s: float = RUN_MAX_S):
        super().__init__(opener, sleep, clock)
        self.open, self.opener = self.opener, self._paced
        self.ready, self.max_s, self.end = -1e18, max_s, clock() + max_s

    def _wait(self, s: float) -> None:
        if self.clock() + s >= self.end:
            raise D.Stopped(f"the run's {self.max_s // 60:.0f} minutes are up")
        if s > 0:
            self.sleep(s)

    def _paced(self, req, timeout):
        self._wait(max(0.0, self.ready - self.clock()))
        self.ready = self.clock() + WEIGHT[json.loads(req.data)["type"]] * 60 / WEIGHT_MIN
        return self.open(req, timeout=timeout)

    def __call__(self, url: str, body: dict) -> object:
        self.last = -1e18                                    # the weight sets the pace, not PACE_S
        return super().__call__(url, body)

    def file(self, url: str) -> object:
        """A file of the stats host (no weight): tried 3 times, a refusal (4xx) is the next hour's."""
        for k in range(3):
            self._wait(2.0 ** k if k else 0.0)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": D.UA, "Accept": "application/json"})
                with self.open(req, timeout=60) as r:
                    return json.loads(r.read().decode("utf-8"))
            except D.FAILURES as e:
                if k == 2 or isinstance(e, urllib.error.HTTPError) and e.code < 500:
                    raise


# ---------------------------------------------------------------- the answers (an error's text never holds a value)

def candidates(board, vaults: set[str]) -> list[dict]:
    """The CANDIDATES largest accounts of the leaderboard by account value alone: address, value, vault."""
    try:
        rows = {r["address"]: r["account"] for r in map(L.flat, board["leaderboardRows"])}
    except (LookupError, TypeError, ValueError, AttributeError):
        raise ValueError("a leaderboard in another form") from None
    rows = {a: v for a, v in rows.items() if a.startswith("0x") and len(a) == 42 and v > 0}
    if len(rows) < CANDIDATES:
        raise ValueError(f"a leaderboard of {len(rows)} accounts, refused")
    return [{"address": a, "value": v, "vault": a in vaults}
            for a, v in sorted(rows.items(), key=lambda x: -x[1])[:CANDIDATES]]


def state(doc) -> tuple[int, float, list[dict]]:
    """(the venue's time in us, the account's value, its positions) of one clearinghouseState answer."""
    try:
        pos = []
        for a in doc["assetPositions"]:
            p = a["position"]
            liq, mode = p["liquidationPx"], p["leverage"]["type"]
            if mode not in ("cross", "isolated"):
                raise ValueError
            pos.append({"coin": str(p["coin"]), "size": _num(p["szi"]), "entry": _num(p["entryPx"]),
                        "notional": abs(_num(p["positionValue"])), "leverage": _num(p["leverage"]["value"]),
                        "margin": mode, "liq": None if liq is None else _num(liq)})
        return int(doc["time"]) * 1000, _num(doc["marginSummary"]["accountValue"]), pos
    except (LookupError, TypeError, ValueError):
        raise ValueError("an account without its fields") from None


def marks(doc) -> list[dict]:
    """Mark and open interest of the listed perps."""
    try:
        meta, ctx = doc
        if len(meta["universe"]) != len(ctx):
            raise ValueError
        out = [{"coin": str(u["name"]), "mark": _num(c["markPx"]), "oi": _num(c["openInterest"])}
               for u, c in zip(meta["universe"], ctx) if not u.get("isDelisted")]
    except (LookupError, TypeError, ValueError):
        raise ValueError("marks in another form") from None
    if not out:
        raise ValueError("no mark of a perp")
    return out


# ---------------------------------------------------------------- storage: one file per table and UTC day

def days(table: str) -> list[str]:
    return sorted(p.stem for p in (pit.FREE / SOURCE / table).glob("????-??-??.parquet"))


def stored(table: str, day: str) -> pl.DataFrame:
    df = pit.read(SOURCE, f"{table}/{day}")
    return pl.DataFrame(schema=SCHEMA[table]) if df is None else df


def addresses() -> dict[str, int]:
    """{address: its running number}."""
    df = pit.read(SOURCE, "addresses")
    return {} if df is None else dict(df.select("address", "account").iter_rows())


def list_day(day: str) -> str | None:
    """The newest day up to `day` with a list."""
    return max((d for d in days("lists") if d <= day), default=None)


def day_mb(day: str) -> float:
    return sum(p.stat().st_size for t in KEYS if (p := pit.path(SOURCE, f"{t}/{day}")).exists()) / 1e6


def ask_all(fetch: pit.Fetch, todo: list[str], got: Callable[[str, tuple], None]) -> dict[str, str]:
    """clearinghouseState of every address, each answer to `got`; {failed, stopped}: counts, never an address."""
    failed: Counter = Counter()
    notes: dict[str, str] = {}
    for i, a in enumerate(todo):
        try:
            got(a, state(fetch(D.API, {"type": "clearinghouseState", "user": a})))
        except D.Stopped as e:
            notes["stopped"] = f"{e}; {len(todo) - i} of {len(todo)} accounts not read"
            break
        except D.FAILURES as e:
            failed[f"{type(e).__name__}: {e}"[:80]] += 1
    if failed:
        notes["failed"] = f"{failed.total()} accounts: " + "; ".join(f"{n} {e}" for e, n in failed.most_common(3))
    return notes


# ---------------------------------------------------------------- the day's list

def make_list(dry: bool = False, fetch: Api | None = None, now: int | None = None) -> int:
    """Stores the day's list; does nothing when it is there. The exit code."""
    fetch = fetch or Api(max_s=LIST_MAX_S)
    clock = pit.now_us if now is None else lambda: now
    day = str(pit.day_of(clock()))
    if not stored("lists", day).is_empty():
        print(f"  the list of {day} is there", flush=True)
        return 0
    read: dict[str, float] = {}
    try:
        board, vaults = fetch.file(L.BOARD_URL), L.vault_addresses(fetch.file(L.VAULTS_URL))
        if not vaults:
            raise ValueError("no vault in the vault list")
        cand = candidates(board, vaults)
    except (*D.FAILURES, D.Stopped, AttributeError, TypeError) as e:
        print(f"  list: FAILED {type(e).__name__}: {e}"[:200], flush=True)
        return 1
    notes = ask_all(fetch, [c["address"] for c in cand],
                    lambda a, s: read.update({a: sum(p["notional"] for p in s[2])}))
    for k, v in notes.items():
        print(f"  {k}: {v}", flush=True)
    if len(read) < MIN_SHARE * len(cand):
        print(f"  list: FAILED {len(read)} of {len(cand)} candidates answered (under {MIN_SHARE * 100:.0f} %)", flush=True)
        return 1
    top = sorted((c for c in cand if read.get(c["address"], 0.0) > 0), key=lambda c: -read[c["address"]])[:FOLLOWED]
    if not top:
        print("  list: FAILED no candidate holds a position", flush=True)
        return 1
    at, number = clock(), addresses()
    fresh = [c["address"] for c in top if c["address"] not in number]
    number |= {a: n for n, a in enumerate(fresh, max(number.values(), default=0) + 1)}
    # the numbers first: a run killed in between leaves numbers without a list, never a list without its numbers
    pit.append(SOURCE, "addresses", pit.stamp(pl.DataFrame(
        [{"ts_us": at, "address": a, "account": number[a]} for a in fresh], schema=SCHEMA["addresses"]), at), ["address"], dry)
    pit.append(SOURCE, f"lists/{day}", pit.stamp(pl.DataFrame(
        [{"ts_us": at, "day": day, "account": number[c["address"]], "rank": k, "board_value": c["value"],
          "notional": read[c["address"]], "vault": c["vault"]} for k, c in enumerate(top, 1)],
        schema=SCHEMA["lists"]), at), KEYS["lists"], dry)
    print(f"  {day}: {len(read)} of {len(cand)} candidates answered, {sum(v > 0 for v in read.values())} hold a position, "
          f"{len(top)} followed, {sum(c['vault'] for c in top)} of them vaults, {len(fresh)} new", flush=True)
    return 0


# ---------------------------------------------------------------- one run

def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or Api()
    clock = pit.now_us if now is None else lambda: now
    start = clock()
    slot = start - start % SLOT_US
    day = str(pit.day_of(slot))
    errors: dict[str, str] = {}
    notes: dict[str, str] = {}
    of = list_day(day)
    if of != day:
        errors["list"] = f"no list of {day}, " + (f"the one of {of} is used" if of else "and none before it")
    followed = stored("lists", of).sort("rank")["account"].to_list() if of else []
    had = stored("accounts", day).filter(pl.col("slot_us") == slot)
    have = set(had["account"])
    address = {n: a for a, n in addresses().items()}
    number = {address[n]: n for n in followed if n not in have}
    mark_rows: list[dict] = []
    read: dict[int, tuple] = {}
    got_us: dict[int, int] = {}

    def got(a: str, s: tuple) -> None:
        read[number[a]], got_us[number[a]] = s, clock()

    marks_there = not stored("marks", day).filter(pl.col("slot_us") == slot).is_empty()
    marks_us = start
    try:
        if followed and not marks_there:
            try:
                mark_rows = marks(fetch(D.API, {"type": "metaAndAssetCtxs"}))
                marks_us = clock()
            except D.FAILURES as e:
                errors["marks"] = f"{type(e).__name__}: {e}"[:120]
        notes |= ask_all(fetch, list(number), got)
    except D.Stopped as e:                                   # while the marks were asked
        errors["marks"] = "not read"
        notes["stopped"] = f"{e}; {len(number)} of {len(number)} accounts not read"
    finally:
        store(slot, day, of, read, got_us, mark_rows, marks_us, MAX_ROWS - int(had["stored"].sum()), dry)
    answered = len(have) + len(read)
    if followed and answered < MIN_SHARE * len(followed):
        errors["accounts"] = (f"{answered} of {len(followed)} accounts answered (under {MIN_SHARE * 100:.0f} %)"
                              + (f"; {notes['stopped']}" if "stopped" in notes else ""))
    doc = health(errors, notes, start, dry)
    if not dry:
        pit.step(errors, "report", lambda: daily_report(start))
        if "report" in errors:
            doc = health(errors, notes, start, dry)
    return {**doc, "answered": answered}


def store(slot: int, day: str, of: str | None, read: dict[int, tuple], got_us: dict[int, int], mark_rows: list[dict],
          marks_us: int, room: int, dry: bool) -> None:
    """Marks, the positions that are kept, then the accounts: a run killed in between leaves no account, so the next run of
    the hour reads it again."""
    def put(table: str, rows: list[dict], got: list[int]) -> None:
        if rows:
            at = pl.Series(got, dtype=pl.Int64)
            df = pit.stamp(pl.DataFrame(rows, schema=SCHEMA[table]), 0, at).with_columns(collected_us=at)
            pit.append(SOURCE, f"{table}/{day}", df, KEYS[table], dry)

    def at(rows: list[dict]) -> list[int]:
        return [got_us[r["account"]] for r in rows]

    put("marks", [{"ts_us": marks_us, "slot_us": slot, **m} for m in mark_rows], [marks_us] * len(mark_rows))
    large = [{"ts_us": ts, "slot_us": slot, "account": n, **p} for n, (ts, _, pos) in read.items() for p in pos
             if p["notional"] > MIN_USD]
    kept = sorted(large, key=lambda r: -r["notional"])[:max(0, room)]
    put("positions", kept, at(kept))
    count, usd = Counter(), Counter()
    for r in kept:
        count[r["account"]] += 1
        usd[r["account"]] += r["notional"]
    acc = [{"ts_us": ts, "slot_us": slot, "account": n, "list_day": of, "account_value": value, "positions": len(pos),
            "notional": sum(p["notional"] for p in pos), "with_liq": sum(p["liq"] is not None for p in pos),
            "stored": count[n], "stored_notional": float(usd[n])} for n, (ts, value, pos) in read.items()]
    put("accounts", acc, at(acc))


# ---------------------------------------------------------------- hours and health

def full_hours(day: str) -> set[int]:
    """The hours of a day that are there: MIN_SHARE of the list and the marks stored."""
    acc = stored("accounts", day)
    size = {d: stored("lists", d).height for d in acc["list_day"].unique()}
    n = acc.group_by("slot_us").agg(pl.len(), pl.col("list_day").first())
    return {s for s, k, d in n.iter_rows() if size[d] and k >= MIN_SHARE * size[d]} & set(stored("marks", day)["slot_us"])


def first_slot() -> int | None:
    """The first hour anything was stored in."""
    return min((int(stored(t, d[0])["slot_us"].min()) for t in ("accounts", "marks") if (d := days(t))), default=None)


def hours(day: str, first: int | None, until: int | None = None) -> tuple[int, int]:
    """(hours that are there, hours expected) of a day, from the first stored one on, up to `until`."""
    lo = pit.us_of(date.fromisoformat(day))
    hi = lo + pit.DAY_US if until is None else min(lo + pit.DAY_US, until)
    return sum(s < hi for s in full_hours(day)), 0 if first is None else max(0, (hi - max(lo, first)) // SLOT_US)


def health(errors: dict[str, str], notes: dict[str, str], now: int, dry: bool = False) -> dict:
    """health.json: the run's errors and the newest stored account."""
    yesterday = str(pit.day_of(now - pit.DAY_US))
    if (mb := day_mb(yesterday)) > BUDGET_MB:
        notes["disk"] = f"{yesterday} took {mb:.1f} MB, over the {BUDGET_MB:.0f} MB a day allowed"
    d = days("accounts")
    df = stored("accounts", d[-1]) if d else None
    missing = [] if df is None else [c for c in [*SCHEMA["accounts"], *pit.PIT] if c not in df.columns]
    h = {"rows": 0 if df is None else df.height, "last_ts_us": None if df is None else int(df["ts_us"].max()),
         "missing": missing, "schema_ok": not missing}
    return pit.write_health(SOURCE, {"accounts": h}, errors, dry, notes)


# ---------------------------------------------------------------- the report

def daily_report(now: int) -> None:
    """The report once a UTC day, on its first run."""
    p = report.REPORTS / SOURCE / "latest.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")).get("written") == str(pit.day_of(now)):
        return
    write_report(now)


def _pct(a: float, b: float) -> str:
    return f"{a / b * 100:.1f} %" if b else "none"


def day_row(day: str, first: int | None, until: int | None = None) -> dict:
    """A day's counts and shares: positions a run, and over all its runs the shares of positions, open interest and notional."""
    n, want = hours(day, first, until)
    acc, m = stored("accounts", day), stored("marks", day)
    runs = acc["slot_us"].n_unique()
    oi = m.group_by("slot_us").agg(oi=(pl.col("mark") * pl.col("oi")).sum())
    held = acc.group_by("slot_us").agg(pl.col("notional").sum()).join(oi, on="slot_us")
    pos, usd = int(acc["positions"].sum()), float(acc["notional"].sum())
    return {"day": day, "hours": n, "expected": want,
            "followed": stored("lists", of).height if (of := list_day(day)) else 0,
            "answered a run": round(acc.height / runs) if runs else 0, "positions a run": round(pos / runs) if runs else 0,
            "with a liquidation price": _pct(int(acc["with_liq"].sum()), pos),
            # every open contract has a long and a short
            "open interest covered": _pct(float(held["notional"].sum()), 2 * float(held["oi"].sum())),
            "positions left out": _pct(pos - int(acc["stored"].sum()), pos),
            "notional left out": _pct(usd - float(acc["stored_notional"].sum()), usd), "mb": round(day_mb(day), 2)}


def write_report(now: int) -> dict:
    """The last finished day (today's hours so far while there is none), and the 14 days up to it."""
    today, first, seen = str(pit.day_of(now)), first_slot(), days("accounts")
    until = now - now % SLOT_US + SLOT_US
    done = any(d < today for d in seen)
    span = [str(pit.day_of(now - k * pit.DAY_US)) for k in range(1, 15)] if done else [today]
    rows = [day_row(d, first, until) for d in span if first is None or pit.day_of(first) <= date.fromisoformat(d)]
    lead = rows[0]
    good = bool(lead["expected"]) and lead["hours"] >= MIN_SHARE * lead["expected"] and lead["mb"] <= BUDGET_MB
    head = (f"{lead['day']}: {lead['hours']} of {lead['expected']} hours, {lead['followed']} accounts followed, "
            f"{lead['positions a run']} positions a run, {lead['with a liquidation price']} with a liquidation price, "
            f"{lead['open interest covered']} of the open interest, {lead['mb']:.2f} MB.")
    full = sum(d < today and len(full_hours(d)) >= MIN_SHARE * 24 for d in seen)
    of = list_day(today)
    vaults = int(stored("lists", of)["vault"].sum()) if of else 0
    over = [r["day"] for r in rows if r["mb"] > BUDGET_MB]
    text = "\n".join([
        "# Where the large Hyperliquid accounts would be liquidated", "", f"{today}. {head}", "",
        "Counts and shares only (results/hl_liq_levels_prereg.md): no address, price level or return. An hour is there when "
        f"{MIN_SHARE * 100:.0f} % of the day's list and the marks were stored. The open interest covered is the notional "
        "read over twice the venue's open interest, since every contract has a long and a short.", "",
        f"Days with at least {MIN_SHARE * 100:.0f} % of their 24 hours: {full}. A study needs 90 and at least 10 separate "
        "cascades.", "",
        f"The newest list ({of or 'none yet'}): {stored('lists', of).height if of else 0} accounts, {vaults} of them vaults; "
        f"{len(addresses())} accounts followed since the start.", "",
        "## By day", "", report.table(rows, list(rows[0])),
        f"Left out are positions of up to {MIN_USD:,.0f} USD and what is beyond the {MAX_ROWS:,} largest of a run; their "
        "count and notional are kept per account.", "",
        *([f"Over the {BUDGET_MB:.0f} MB a day allowed: {', '.join(over)}.", ""] if over else []),
        f"The venue keeps no history of this. The folder is not in the backup; the line for it in jobs.yaml is "
        f"`{BACKUP_LINE}`, the owner decides.", ""])
    items = [{"label": "Hours", "value": f"{lead['hours']} of {lead['expected']}", "status": "ok" if good else "bad"},
             {"label": "Accounts", "value": str(lead["followed"])},
             {"label": "Positions a run", "value": str(lead["positions a run"])},
             {"label": "Open interest covered", "value": lead["open interest covered"]},
             {"label": "MB a day", "value": f"{lead['mb']:.2f}"}]
    data = {**report.feed_header("Hyperliquid liquidation levels", "ok" if good else "watch", head, items, now // 1000),
            "written": today, "full_days": full, "days": rows}
    report.write(SOURCE, text, data)
    return data


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", nargs="?", choices=["run", "list", "report"], default="run")
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    if a.what == "report":
        write_report(pit.now_us())
        return 0
    print(f"{SOURCE} -> {pit.FREE / SOURCE}", flush=True)
    if a.what == "list":
        return make_list(a.dry_run, api)
    doc = run(a.dry_run, api)
    for k, v in {**doc["errors"], **doc.get("notes", {})}.items():
        print(f"{k}: {v}", flush=True)
    return 0 if doc["answered"] else 1


if __name__ == "__main__":
    sys.exit(main())
